#!/usr/bin/env python3
"""Measure complete browser analysis against the repository's synthetic NYT game.

Compare the same worker and viewport settings across revisions:
    python3 tools/benchmark-analysis.py --revision origin/main --mobile
    python3 tools/benchmark-analysis.py --mobile

Use --backlog 20 to measure a saved-game reopen with 20 older saved reviews.
The mobile setting emulates WebView geometry and one worker on this host.
Use actual phone runs to measure Android or iOS CPU and lifecycle behavior.
"""

import argparse
import hashlib
import io
import json
import os
import platform
import subprocess
import sys
import tarfile
import threading
import types
from collections import defaultdict
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import TimeoutError as BrowserTimeout, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
GAME_ID = 'mockgame01'
BACKLOG_PREFIX = 'benchold'


class Site:
    def __init__(self, revision):
        self.commit = self.git('rev-parse', '--verify', '--end-of-options', revision or 'HEAD').decode().strip()
        if revision:
            with tarfile.open(fileobj=io.BytesIO(self.git('archive', self.commit))) as archive:
                self.files = {member.name: archive.extractfile(member).read()
                              for member in archive if member.isfile()}
            return
        # Take one local snapshot before timing so a later edit cannot mix assets.
        names = self.git('ls-files', '-z', '--cached', '--others', '--exclude-standard')
        self.files = {}
        for name in set(os.fsdecode(names).split('\0')) - {''}:
            file = ROOT / name
            if file.is_file() and file.resolve().is_relative_to(ROOT):
                self.files[name] = file.read_bytes()

    @staticmethod
    def git(*args):
        return subprocess.check_output(['git', '-C', str(ROOT), *args])

    def read(self, name):
        return self.files[name]

    def module(self, name, path):
        module = types.ModuleType(name)
        module.__file__ = str(ROOT / path)
        sys.modules[name] = module
        exec(compile(self.read(path), module.__file__, 'exec'), module.__dict__)
        return module


class ServerState:
    def __init__(self, backlog_size):
        self.backlog_size = backlog_size
        self.saved = None
        self.phase = 'cold'
        self.lock = threading.Lock()
        self.traffic = defaultdict(lambda: defaultdict(lambda: {
            'requests': 0, 'request_body_bytes': 0, 'response_body_bytes': 0,
        }))

    def record(self, phase, group, sent, received):
        with self.lock:
            counts = self.traffic[phase][group]
            counts['requests'] += 1
            counts['request_body_bytes'] += sent
            counts['response_body_bytes'] += received

    def totals(self):
        with self.lock:
            return {group: counts.copy() for group, counts in self.traffic[self.phase].items()}


def restrict_mock_catalog(fixture, state):
    """Expose the selected game and add already-saved older games on reopen."""
    for message in fixture['subscription']['msgs']:
        if 'recent-games' not in message:
            continue
        recent = message['recent-games']
        selected = next(game for game in recent['games'] if game['id'] == GAME_ID)
        recent['games'] = [selected]
        if state.saved is not None and state.phase == 'backlog':
            recent['games'] += [
                {**selected, 'id': f'{BACKLOG_PREFIX}{index:04d}',
                 'timestamp': selected['timestamp'] - (index + 1) * 86400}
                for index in range(state.backlog_size)
            ]
    return fixture


@contextmanager
def mock_server(site, state):
    # Never let the local benchmark select the persistent Vercel API or an explicit
    # secure-cookie setting inherited from a shell.
    os.environ.pop('VERCEL', None)
    os.environ.pop('CROSSPLAY_SECURE_COOKIE', None)
    site.module('crossplay_server', 'crossplay_server.py')
    mock = site.module('benchmark_mock_nyt', 'tools/mock_nyt.py')
    fixture = site.read('tools/fixtures/nyt.json')
    mock.FIXTURE = types.SimpleNamespace(read_text=lambda: json.dumps(
        restrict_mock_catalog(json.loads(fixture), state)))

    class BenchmarkClient(mock.MockCrossplayClient):
        loaded_backlog = False

        def recent_games(self):
            backlog = state.phase == 'backlog'
            with self._lock:
                if self.loaded_backlog != backlog:
                    self.loaded_backlog = backlog
                    self._games = (0, None)
            return super().recent_games()

    class BenchmarkHandler(mock.MockHandler):
        client_factory = BenchmarkClient

        def log_message(self, *args):
            pass

        def send_head(self):
            path = unquote(urlsplit(self.path).path).lstrip('/') or 'index.html'
            try:
                body = site.read(path)
            except KeyError:
                self.send_error(404)
                return None
            self.send_response(200)
            self.send_header('Content-Type', self.guess_type(path))
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            if path in ('quackle.data', 'quackle.wasm'):
                state.record(state.phase, path, 0, len(body))
            return io.BytesIO(body)

        def shared_game_review(self, token):
            review = super().shared_game_review(token)
            if review['id'].startswith(BACKLOG_PREFIX):
                return {**review, 'stored_analysis': state.saved}
            return review

        def handle_api(self, method, route):
            group = None
            if method == 'GET' and route == 'games':
                group = 'catalog'
            parts = (route or '').split('/')
            if len(parts) == 3 and parts[0] == 'games':
                _, game_id, endpoint = parts
                selected = 'selected' if game_id == GAME_ID else 'other'
                if method == 'GET' and endpoint == 'review':
                    group = f'review_{selected}'
                if method == 'PUT' and endpoint == 'analysis':
                    group = f'save_{selected}'
            phase = state.phase
            self.response_body_bytes = 0
            try:
                return super().handle_api(method, route)
            finally:
                if group:
                    state.record(phase, group, int(self.headers.get('Content-Length', '0')),
                                 self.response_body_bytes)

        def send_header(self, keyword, value):
            if keyword.lower() == 'content-length':
                self.response_body_bytes = int(value)
            super().send_header(keyword, value)

    with ThreadingHTTPServer(('127.0.0.1', 0), BenchmarkHandler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_port}', mock.MOCK_COOKIE
        finally:
            server.shutdown()
            thread.join()


TRACE = """
(() => {
  Object.defineProperty(navigator, 'hardwareConcurrency', {value: WORKERS === 6 ? 8 : WORKERS + 1});
  Object.defineProperty(navigator, 'deviceMemory', {value: MEMORY});
  const trace = window.benchmarkTrace = {
    started: 0, wallStarted: performance.timeOrigin, marks: {}, workers: 0,
    messages: {}, requestedBatchTrials: {},
  };
  const RealWorker = window.Worker;
  window.Worker = class extends RealWorker {
    constructor(...args) {
      super(...args);
      trace.workers++;
    }
    postMessage(message, ...args) {
      const {type, payload} = message;
      trace.messages[type] = (trace.messages[type] || 0) + 1;
      if (Number.isInteger(payload?.count)) {
        const roots = payload.candidates?.length ?? payload.moves?.length ?? 1;
        trace.requestedBatchTrials[type] = (trace.requestedBatchTrials[type] || 0) + payload.count * roots;
      }
      return super.postMessage(message, ...args);
    }
  };
})();
"""

OBSERVE = """
({id, stopAfter}) => {
  if (typeof reviewQueue === 'undefined') return false;
  const context = reviewQueue?.contexts.get(id);
  if (!context) return false;
  const progress = analysisProgress(context);
  const trace = window.benchmarkTrace;
  const record = (name, criterion) => {
    if (criterion && !(name in trace.marks)) {
      trace.marks[name] = (performance.now() - trace.started) / 1000;
    }
  };
  record('review_loaded', true);
  record('first_grade', context.quality?.points.some(point => Number.isFinite(point.playedWin)));
  record('grades_done', progress.graded);
  record('analysis_ready', progress.done);
  record('refined', progress.refined);
  return progress.failed || (stopAfter === 'preview' ? 'first_grade' in trace.marks : progress.refined);
}
"""

FINAL_RESULTS = """
id => {
  const context = reviewQueue.contexts.get(id);
  const {review, cache} = context;
  const errors = [...cache.errors.values()].map(value => value?.message || String(value));
  const points = context.quality?.points || [];
  const coverage = {turns: review.turns.length, full_move_candidates: 0, full_move_trials: 0,
    rack_draw_trials: 0, opening_trials: 0, chart_states: 0, chart_trials: 0,
    chart_terminal_trials: 0, perfect_info_candidates: 0, perfect_info_trials: 0};
  const results = {};
  for (const [index, turn] of review.turns.entries()) {
    // The options as the engine returned them; the plays the wider look added are checked below.
    const full = cache.results[cache.key(turn, 'review')], point = points.find(value => value.turnIndex === index);
    if (!point) errors.push('Missing grade ' + index);
    if (point?.provisional || point?.draw?.provisional) errors.push('Provisional turn ' + index);
    if (point?.category === 'unrated' && !point?.retryable) continue;
    if (!Number.isFinite(point?.playedWin) || !Number.isFinite(point?.bestWin)) {
      errors.push('Incomplete grade ' + index);
    }
    if (!CrossplayReview.validResult(full, turn, cache.seed(turn))) {
      errors.push('Incomplete review ' + index);
      continue;
    }
    results[cache.key(turn, 'review')] = full;
    coverage.full_move_candidates += full.searchedCandidateCount ?? full.candidateCount;
    coverage.full_move_trials += full.totalPlayaheads;
    if (typeof CrosscheckWider !== 'undefined' && CrosscheckWider.applies(turn, full.iterationsCompleted)) {
      const key = cache.widerKey(turn), wider = cache.results[key];
      if (!CrosscheckWider.validResult(wider, turn, full)) errors.push('Incomplete wider look ' + index);
      else results[key] = wider;
    }
    const draw = cache.get(turn, 'draw');
    if (point?.draw && !point.draw.unavailable && point.draw.drawCount) {
      if (!CrossplayReview.validDrawResult(draw, turn, cache.seed(turn))) errors.push('Incomplete draw ' + index);
      else {
        results[cache.key(turn, 'draw')] = draw;
        coverage.rack_draw_trials += draw.iterationsCompleted;
      }
    }
    const shown = cache.get(turn, 'review');
    for (const perfect of typeof perfectInfoInputs === 'function' ? perfectInfoInputs(turn, shown, review) : [perfectInfoInput(turn, full, review)]) {
      if (!perfect) continue;
      const {key, state, moves, iterations} = perfect, value = cache.results[key];
      if (!CrossplayPerfectInfo.validResult(value, state, moves, iterations)) {
        errors.push('Incomplete Perfect Info ' + index);
      } else {
        results[key] = value;
        coverage.perfect_info_candidates += value.candidateCount;
        coverage.perfect_info_trials += value.totalPlayaheads;
      }
    }
  }
  const opening = context.openingInput;
  if (!opening.unavailable) {
    const key = CrossplayOpening.key(opening, SIMULATION_ITERATIONS), value = cache.results[key];
    if (!CrossplayOpening.validResult(value, opening, SIMULATION_ITERATIONS)) errors.push('Incomplete opening');
    else {
      results[key] = value;
      coverage.opening_trials = SIMULATION_ITERATIONS;
    }
  }
  const input = timelinePolicyInput(context, true);
  if (!input) errors.push('No final timeline policy');
  else {
    const P = CrossplayPolicy, {policy} = input;
    for (const state of policyStateGraph(review, policy).states) {
      if (state.bagCount === 0 && state.finalTurnsRemaining === 0) continue;
      const iterations = P.fullIterations(state), key = P.key(state, iterations, policy);
      const chart = cache.results[key];
      if (!P.validResult(chart, state, iterations, policy)) errors.push('Incomplete chart for bag ' + state.bagCount);
      else {
        results[key] = chart;
        coverage.chart_states++;
        coverage.chart_trials += chart.iterationsCompleted;
        coverage.chart_terminal_trials += chart.terminalSamples;
      }
    }
  }
  return {results, points, coverage, errors};
}
"""


def signatures(results, points):
    def exact_digest(value):
        encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False).encode()
        return hashlib.sha256(encoded).hexdigest()

    def rounded(value):
        if isinstance(value, float):
            return round(value, 12)
        if isinstance(value, dict):
            return {key: rounded(item) for key, item in value.items()}
        if isinstance(value, list):
            return [rounded(item) for item in value]
        return value

    properties = {
        'turnIndex', 'category', 'playedWin', 'bestWin', 'loss', 'bestMove', 'playedMove',
        'samples', 'draw', 'opportunity',
    }
    values = [results, [{key: value for key, value in point.items() if key in properties}
                        for point in points]]
    return {'exact_sha256': exact_digest(values), 'rounded_12_sha256': exact_digest(rounded(values))}


def measure(page, state, args, phase):
    page.wait_for_function(OBSERVE, arg={'id': GAME_ID, 'stopAfter': args.stop_after},
                           polling=100, timeout=args.timeout * 1000)
    progress = page.evaluate('id => analysisProgress(reviewQueue.contexts.get(id))', GAME_ID)
    if progress['failed']:
        details = page.evaluate("""id => {
          const {error, cache} = reviewQueue.contexts.get(id);
          return error || cache.saveError || JSON.stringify([...cache.errors.values()]);
        }""", GAME_ID)
        raise RuntimeError(f'{phase} review failed: {details}')

    run = {'phase': phase, 'progress': progress}
    if args.stop_after == 'refined':
        page.wait_for_function('id => currentReview?.id === id', arg=GAME_ID)
        error = page.evaluate('async () => await flushAnalysisSave(currentReview, positionCache)')
        if error:
            raise RuntimeError(f'{phase} save failed: {error}')
        result = page.evaluate(FINAL_RESULTS, GAME_ID)
        if result['errors']:
            raise RuntimeError(f"{phase} produced incomplete results: {result['errors']}")
        run.update(coverage=result['coverage'],
                   signatures=signatures(result['results'], result['points']))
    if phase == 'backlog':
        try:
            page.wait_for_function("""count => reviewQueue?.errors.size ||
                                     (games.filter(game => game.status === 'completed').length === count + 1 &&
                                      reviewQueue && !reviewQueue.reading && reviewQueue.loading.size === 0)""",
                                   arg=args.backlog, polling=100, timeout=args.timeout * 1000)
        except BrowserTimeout as error:
            loaded = page.evaluate("games.filter(game => game.status === 'completed').length")
            raise RuntimeError(f'Backlog has {loaded} of {args.backlog + 1} catalog entries') from error
        errors = page.evaluate('Array.from(reviewQueue.errors.values())')
        if errors:
            raise RuntimeError(f'Backlog review reads failed: {errors}')
    run['browser'] = page.evaluate("""() => ({
        ...benchmarkTrace, activeWorkerBudget: QuackleWorkerPool.browserSize(),
        elapsedSeconds: (performance.now() - benchmarkTrace.started) / 1000,
        elapsedWallSeconds: (Date.now() - benchmarkTrace.wallStarted) / 1000,
    })""")
    if abs(run['browser']['elapsedSeconds'] - run['browser']['elapsedWallSeconds']) > 1:
        raise RuntimeError(f'The browser clock and wall clock differ by more than one second during {phase}.')
    run['http'] = state.totals()
    return run


def run_cases(browser, base_url, cookie, state, args):
    browser_context = browser.new_context(
        viewport={'width': 390, 'height': 844} if args.mobile else {'width': 1366, 'height': 768},
        is_mobile=args.mobile, has_touch=args.mobile, service_workers='block',
    )
    try:
        browser_context.route('**/*', lambda route: route.continue_()
                              if route.request.url.startswith(base_url + '/') else route.abort())
        browser_context.add_init_script(TRACE.replace('WORKERS', str(args.workers))
                                        .replace('MEMORY', '2' if args.mobile else '8'))
        page = browser_context.new_page()
        page.goto(base_url, wait_until='domcontentloaded')
        page.get_by_role('textbox', name='NYT-S cookie').fill(cookie)
        page.evaluate("""() => {
          benchmarkTrace.started = performance.now();
          benchmarkTrace.wallStarted = Date.now();
        }""")
        page.get_by_role('button', name='Connect', exact=True).click()
        page.wait_for_function('id => games.some(game => game.id === id)', arg=GAME_ID)
        page.evaluate('id => { void openGame(id) }', GAME_ID)
        cold = measure(page, state, args, 'cold')
        yield cold
        if args.stop_after == 'preview':
            return

        if args.backlog:
            api = browser_context.request.get(f'{base_url}/api/crossplay/games/{GAME_ID}/review')
            if not api.ok:
                raise RuntimeError(f'Cannot seed backlog from the saved mock review: HTTP {api.status}')
            state.saved = api.json().get('stored_analysis')
            if not state.saved:
                raise RuntimeError('The synthetic review was not saved before starting the backlog case.')
        page.close()

        for phase in ('restored', 'backlog') if args.backlog else ('restored',):
            state.phase = phase
            page = browser_context.new_page()
            page.goto(f'{base_url}/?review={GAME_ID}', wait_until='domcontentloaded')
            restored = measure(page, state, args, phase)
            if restored['signatures'] != cold['signatures']:
                raise RuntimeError(f'{phase} result differs from the fresh analysis.')
            if restored['browser']['messages'] or restored['http'].get('save_selected'):
                raise RuntimeError(f'{phase} repeated engine work or saved the selected analysis.')
            yield restored
            page.close()
    finally:
        browser_context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--revision', help='Read a Git commit without changing the worktree.')
    parser.add_argument('--workers', type=int, choices=(1, 2, 3, 6),
                        help='Six needs a revision that allows it on computers with eight cores.')
    parser.add_argument('--mobile', action='store_true', help='Use a constrained mobile browser profile.')
    parser.add_argument('--backlog', type=int, default=0, metavar='GAMES',
                        help='Measure a reopen with this many older saved games.')
    parser.add_argument('--stop-after', choices=('preview', 'refined'), default='refined')
    parser.add_argument('--timeout', type=int, default=600, metavar='SECONDS')
    args = parser.parse_args()
    if not 0 <= args.backlog <= 200:
        parser.error('--backlog must be between 0 and 200 games')
    if args.mobile and (args.workers or 0) > 2:
        parser.error('The mobile profile permits at most two engine workers')
    if args.backlog and args.stop_after == 'preview':
        parser.error('--backlog requires full analysis')
    if args.timeout < 1:
        parser.error('--timeout must be positive')
    args.workers = args.workers or (1 if args.mobile else 3)
    site = Site(args.revision)
    state = ServerState(args.backlog)
    with mock_server(site, state) as (base_url, cookie), sync_playwright() as playwright:
        with playwright.chromium.launch() as browser:
            print(json.dumps({
                'commit': site.commit, 'working_tree': args.revision is None,
                'artifacts': {path: hashlib.sha256(site.read(path)).hexdigest() for path in (
                    'index.html', 'crossplay_server.py', 'analysis-cache.js', 'review-analysis.js',
                    'quackle-pool.js', 'quackle-worker.js', 'quackle.js', 'quackle.wasm', 'quackle.data')},
                'profile': 'emulated mobile' if args.mobile else 'desktop',
                'workers': args.workers, 'browser': browser.version, 'stop_after': args.stop_after,
                'backlog_games': args.backlog,
                'host': {'architecture': platform.machine(), 'system': platform.system(),
                         'logical_cpus': os.cpu_count()},
                'harness_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            }), flush=True)
            for result in run_cases(browser, base_url, cookie, state, args):
                print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
