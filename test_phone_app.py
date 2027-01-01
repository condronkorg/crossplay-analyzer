"""The phone apps' web layer: replays match the server, and the page works with no server at all."""

import json
import re
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

import crossplay_server
from apps.build_web import build
from tools.mock_nyt import FIXTURE, MOCK_COOKIE, MockCrossplayClient

ROOT = Path(__file__).resolve().parent
WEB = 'https://crosscheck.example'
GOOGLE_USER = {'id': 'synthetic-google-user', 'email': 'synthetic@example.com'}


class GameDataTest(unittest.TestCase):
    def test_reviews_match_the_server(self):
        client = MockCrossplayClient(MOCK_COOKIE)
        me = client.me()['user_id']
        recent = client.recent_games()
        games = [client.game(game['id'].lower()) for game in recent if game.get('game_status') == 'completed']
        self.assertGreaterEqual(len(games), 2)
        expected = {
            'summaries': [crossplay_server.list_game(game, me) for game in recent],
            'stats': client.me()['stats'],
            'rated': crossplay_server.record_ratings([crossplay_server.list_game(game, me) for game in recent], [], client.me()['stats']),
            'reviews': [crossplay_server.game_review(game, me) for game in games],
        }
        script = '''const D = require('./apps/shared/game-data.js');
          const {subscription, games, me, player} = JSON.parse(require('fs').readFileSync(0, 'utf8'));
          console.log(JSON.stringify({summaries: D.recentGames(subscription).map(g => D.listGame(g, me)),
            stats: D.playerStats(player), rated: D.recordRatings(D.recentGames(subscription).map(g => D.listGame(g, me)), [], D.playerStats(player)),
            reviews: games.map(g => D.review(g, me))}));'''
        run = subprocess.run(['node', '-e', script], cwd=ROOT, text=True, capture_output=True, check=True, input=json.dumps(
            {'subscription': json.loads(FIXTURE.read_text())['subscription'], 'games': games, 'me': me, 'player': json.loads(FIXTURE.read_text())['player']['player']}))
        self.assertEqual(json.loads(run.stdout), expected)

    def test_who_left_early_matches_the_server(self):
        def game(rounds, winner=1, status='completed', outcome='won'):
            return {'id': 'g', 'game_status': status, 'game_outcome': outcome, 'winner': winner,
                    'players': [{'id': 1}, {'id': 2}], 'game_data': {'players': [{'id': 1, 'final_round': rounds[0]}, {'id': 2, 'final_round': rounds[1]}]}}
        games = [game([True, True]), game([False, False]), game([True, False], winner=2, outcome='other'),
                 game([False, False], winner=None), game([None, None]), game([False, False], status='in-progress')]
        expected = [{'left': 'none'}, {'left': 'opponent', 'outcome': 'won'}, {'left': 'me', 'outcome': 'other'}, {}, {}, {}]
        fields = lambda item: {key: item[key] for key in ('left', 'outcome') if key in item}
        self.assertEqual([fields(crossplay_server.list_game(item, 1)) for item in games], expected)
        script = """const D = require('./apps/shared/game-data.js');
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(g => D.listGame(g, 1))));"""
        run = subprocess.run(['node', '-e', script], cwd=ROOT, text=True, capture_output=True, check=True, input=json.dumps(games))
        self.assertEqual([fields(item) for item in json.loads(run.stdout)], expected)

    def test_unfinished_games_and_incomplete_lists_are_refused(self):
        script = '''const D = require('./apps/shared/game-data.js');
          const errors = [() => D.review({game_status: 'active'}, 1), () => D.recentGames({msgs: []}), () => D.recentGames({})]
            .map(run => { try { run(); return null; } catch (error) { return error.status; } });
          console.log(JSON.stringify(errors));'''
        run = subprocess.run(['node', '-e', script], cwd=ROOT, text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(run.stdout), [403, 502, 502])


class QuietFiles(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class PhoneAppBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        with unittest.mock.patch.dict('os.environ', {'CROSSCHECK_WEB_ORIGIN': WEB}):
            build(cls.folder.name)
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietFiles, directory=cls.folder.name))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.playwright = sync_playwright().start()
        try:
            cls.browser = cls.playwright.chromium.launch()
        except Exception:
            cls.browser = cls.playwright.chromium.launch(channel='chrome')

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.folder.cleanup()

    def setUp(self):
        self.connected = self.offline = self.expired = False
        self.notices = True
        self.last_check = {}
        self.calls = []
        self.web = {'configured': False, 'analysis': {}, 'stored': {}, 'saves': []}
        self.nyt = MockCrossplayClient(MOCK_COOKIE)
        self.context = self.browser.new_context(viewport={'width': 412, 'height': 860}, has_touch=True, is_mobile=True)
        self.context.expose_binding('nativeCall', self.native_call)
        self.context.add_init_script('''window.CrosscheckNative = {post(text) {
          const call = JSON.parse(text);
          nativeCall(call).then(result => CrosscheckBridge.settle(call.id, result.ok, result.value));
        }};''')
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [])

    def native_call(self, _source, call):
        name, args = call['name'], call['args']
        self.calls.append((name, args))
        ok = lambda value=None: {'ok': True, 'value': value}
        if self.offline and name in ('nyt.get', 'web.request'):
            return {'ok': False, 'value': {'code': 'offline', 'message': 'offline'}}
        if name == 'nyt.status':
            return ok({'connected': self.connected})
        if name == 'nyt.signIn':
            self.connected, self.expired = True, False
            return ok({'connected': True})
        if name == 'nyt.signOut':
            self.connected = False
            return ok()
        if name == 'nyt.get':
            if self.expired or not self.connected:
                return ok({'status': 401, 'body': ''})
            return ok({'status': 200, 'body': json.dumps(self.nyt.get(args['path']))})
        if name == 'web.request':
            status, body = self.website(args)
            return ok({'status': status, 'body': json.dumps(body)})
        if name == 'app.notices':
            self.notices = args.get('on', self.notices)
            return ok({'on': self.notices, **self.last_check})
        return ok()

    def website(self, args):
        self.assertEqual(args['origin'], WEB)
        method, route = args['method'], args['path'].removeprefix('/api/crossplay/')
        me = self.nyt.me()['user_id']
        if route == 'status':
            return 200, {'configured': self.web['configured'], 'auth_required': True, 'authenticated': True, 'email': GOOGLE_USER['email']}
        if route == 'token' and method == 'PUT':
            self.assertTrue(args['nytSession'])
            self.web['configured'] = True
            return 200, {'configured': True, 'remembered': True, **self.nyt.me()}
        if route == 'token':
            self.web['configured'] = False
            return 200, {'configured': False}
        if route == 'me':
            return 200, self.nyt.me()
        if route.split('?')[0] in ('games', 'games/refresh'):
            games = [crossplay_server.summarize_game(game, me) for game in self.nyt.recent_games()]
            return 200, {'games': games, 'refresh': {'status': 'refreshed'}, 'next_cursor': None}
        _, game_id, kind = route.split('/')
        if kind.startswith('analysis-job?'):
            return 200, {'state': 'complete', 'sequence': 2, 'stored_analysis': self.web['stored'].get(game_id)}
        if kind == 'analysis':
            if method == 'DELETE':
                self.web['analysis'].pop(game_id, None)
                self.web['stored'].pop(game_id, None)
                return 200, {'cleared': True}
            body = json.loads(args['body'])
            self.assertLess(len(args['body']), 2097152)
            self.web['saves'].append((game_id, body))
            self.web['analysis'].setdefault(game_id, {}).update(body['turn_analyses'])
            return 200, {'saved': True}
        review = crossplay_server.game_review(self.nyt.game(game_id), me)
        return 200, {**review, 'share_token': 'x' * 43, 'stored_analysis': self.web['stored'].get(game_id)}

    def open(self):
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/')

    def count(self, name):
        return sum(call[0] == name for call in self.calls)

    def sign_in(self, games=2):
        self.open()
        self.page.get_by_role('button', name='Sign in to NYT').click()
        expect(self.page.locator('.game-card')).to_have_count(games)

    def use_website_account(self):
        self.context.add_init_script('''localStorage.setItem('crossplay.supabase.session', JSON.stringify(
          {access_token: 'synthetic', refresh_token: 'synthetic', expires_at: 4102444800, user: %s}));''' % json.dumps(GOOGLE_USER))

    # The game that finishes while the app is closed, and an engine that has every game analyzed as soon as `ready` says so.
    def hold_back_a_game(self):
        subscription = self.nyt.get('/svc/games/mp/subscribe/fallback')
        games = subscription['msgs'][0]['recent-games']['games']
        late = next(game for game in games if game.get('game_status') == 'completed')
        late['timestamp'] = int(time.time())
        real = self.nyt.get
        self.nyt.get = lambda path: {'msgs': [{'recent-games': {'games': [game for game in games if self.finished or game is not late]}}]} \
            if path.endswith('/fallback') else real(path)
        self.finished = False
        self.context.add_init_script('''addEventListener('DOMContentLoaded', () => {
          if (!document.getElementById('gameList')) return;
          getReviewQueue().concurrency = 0;
          gameAnalysisProgress = id => window.ready ? {kind: 'done', label: 'Analyzed', fraction: 1} : {kind: 'queued', label: 'Waiting to analyze', fraction: 0};
        })''')
        return late['id']

    def named(self, name):
        return [args for call, args in self.calls if call == name]

    def test_a_game_that_finishes_later_is_tagged_until_it_is_opened(self):
        late = self.hold_back_a_game()
        self.sign_in(1)
        expect(self.page.locator('.game-tag:visible')).to_have_count(0)
        self.finished = True
        self.page.get_by_role('button', name='Refresh', exact=True).click()
        tag = self.page.locator(f'.game-card[data-game-id="{late}"] .game-tag')
        expect(tag).to_have_text('New')
        self.page.evaluate('ready = true; refreshGameProgress()')
        expect(tag).to_have_text('Ready')
        expect(self.page.locator('.game-tag:visible')).to_have_count(1)
        self.open()
        expect(tag).to_have_text('New')
        self.page.locator(f'.game-card[data-game-id="{late}"]').click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.page.evaluate('CrosscheckBridge.back()')
        expect(self.page.locator('.game-card')).to_have_count(2)
        expect(self.page.locator('.game-tag:visible')).to_have_count(0)

    def test_background_check_finds_a_finished_game_and_tells_once_it_is_analyzed(self):
        late = self.hold_back_a_game()
        self.sign_in(1)
        self.finished = True
        self.page.goto('about:blank')
        self.calls.clear()
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#background')
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.page.wait_for_function("gameIsNew(games.find(game => game.id === '%s'))" % late)
        self.page.wait_for_timeout(1000)
        self.assertEqual(self.named('app.notify'), [])
        # The finished game is reported before its analysis, and the one that was there already isn't news.
        listed = self.named('app.listed')[-1]['games']
        self.assertEqual([game['id'] for game in listed if game['fresh']], [late])
        self.assertTrue(all(game['opponent'] for game in listed))
        self.assertEqual(len(listed), 2)
        self.assertFalse(any(report['done'] for report in self.named('app.checked')))
        self.page.evaluate('ready = true')
        for _ in range(80):
            if any(report['refined'] for report in self.named('app.checked')):
                break
            self.page.wait_for_timeout(100)
        self.assertTrue(self.named('app.checked')[-1]['refined'])
        notices = self.named('app.notify')
        self.assertEqual([notice['id'] for notice in notices], [late])
        self.assertRegex(notices[0]['title'], '^Analysis ready: .+$')
        self.assertRegex(notices[0]['text'], r'^(You won|You lost|Draw) \d+–\d+$')
        # The next check has nothing new to tell.
        self.page.evaluate('CrosscheckBridge.check()')
        self.page.wait_for_timeout(1000)
        self.assertEqual(len(self.named('app.notify')), 1)
        self.assertFalse(any(game['fresh'] for game in self.named('app.listed')[-1]['games']))

    def test_a_game_found_while_the_app_is_open_is_announced(self):
        late = self.hold_back_a_game()
        self.sign_in(1)
        self.page.wait_for_timeout(5500)
        self.assertEqual([game['fresh'] for game in self.named('app.listed')[-1]['games']], [False])
        self.finished = True
        self.page.get_by_role('button', name='Refresh', exact=True).click()
        self.page.evaluate('ready = true')
        for _ in range(200):
            if self.named('app.notify'):
                break
            self.page.wait_for_timeout(100)
        listed = {game['id']: game for game in self.named('app.listed')[-1]['games']}
        self.assertEqual([listed[late]['fresh'], listed[late]['analyzed']], [True, True])
        self.assertEqual(sum(game['fresh'] for game in listed.values()), 1)
        self.assertEqual([notice['id'] for notice in self.named('app.notify')], [late])
        # Opening it takes the notification away.
        self.page.locator(f'.game-card[data-game-id="{late}"]').click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.assertEqual(self.named('app.opened')[-1], {'id': late})

    def test_open_app_looks_for_games_every_15_minutes(self):
        self.page.clock.install()
        self.sign_in()
        asked = lambda: sum(args['path'].endswith('/fallback') for args in self.named('nyt.get'))
        self.page.clock.run_for(6 * 60 * 1000)
        self.page.wait_for_timeout(300)
        before = asked()
        self.page.clock.run_for(10 * 60 * 1000)
        self.assertEqual(asked(), before)
        self.page.clock.run_for(11 * 60 * 1000)
        self.page.wait_for_timeout(300)
        self.assertEqual(asked(), before + 1)

    def test_background_check_stops_when_nothing_moves_or_the_session_ended(self):
        self.hold_back_a_game()
        self.sign_in(1)
        self.expired = True
        self.page.clock.install()
        self.page.evaluate('Object.assign(reviewQueue, {concurrency: 0, running: 0}); CrosscheckBridge.check()')
        for _ in range(20):
            self.page.clock.run_for(3000)
            self.page.wait_for_timeout(50)
        self.assertTrue(self.named('app.checked')[-1]['refined'])

    def reports(self, count=1):
        for _ in range(100):
            ended = [report for report in self.named('app.checked') if report['refined']]
            if len(ended) >= count:
                return ended
            self.page.wait_for_timeout(100)
        self.fail('The check did not end')

    def test_background_check_asks_to_be_repeated_when_the_list_does_not_load(self):
        self.hold_back_a_game()
        self.sign_in(1)
        # Let started work end by itself: it counts itself off, so a count set to 0 too early would go below it.
        self.page.evaluate('ready = true; reviewQueue.concurrency = 0')
        self.page.wait_for_function('reviewQueue.running === 0')
        self.finished = self.offline = True
        self.page.evaluate('CrosscheckBridge.check()')
        self.assertEqual(self.reports()[0]['failed'], 'list')
        self.assertEqual(self.named('app.notify'), [])
        self.offline = False
        self.page.evaluate('CrosscheckBridge.check()')
        self.assertIsNone(self.reports(2)[1]['failed'])
        self.assertEqual(len(self.named('app.notify')), 1)

    def test_background_check_retries_a_failed_analysis_before_it_gives_up(self):
        late = self.hold_back_a_game()
        self.sign_in(1)
        self.page.evaluate('''id => {
          Object.assign(reviewQueue, {concurrency: 0, running: 0});
          window.retries = 0;
          recalculateFailedGames = async () => { retries++; };
          gameAnalysisProgress = game => ({kind: game === id && retries < need ? 'error' : 'done', label: '', fraction: 1});
          window.need = 9;
        }''', late)
        self.finished = True
        self.page.evaluate('CrosscheckBridge.check()')
        self.assertEqual(self.reports()[0]['failed'], 'analysis')
        self.assertEqual(self.page.evaluate('retries'), 2)
        self.assertEqual(self.named('app.notify'), [])
        self.page.evaluate('need = 3; CrosscheckBridge.check()')
        self.assertIsNone(self.reports(2)[1]['failed'])
        self.assertEqual([notice['id'] for notice in self.named('app.notify')], [late])

    def test_menu_shows_the_last_background_check(self):
        self.sign_in()
        self.page.wait_for_timeout(1500)
        self.page.locator('#accountSettingsButton').click()
        detail = self.page.locator('#appNoticesDetail')
        expect(detail).to_have_text('No background check yet')
        self.last_check = {'checked': int(time.time() * 1000), 'note': 'offline'}
        self.page.locator('#accountSettingsButton').click()
        self.page.locator('#accountSettingsButton').click()
        expect(detail).to_have_text(re.compile(r'^Last check \d+:\d\d.[AP]M · no connection$'))
        self.last_check = {'checked': int(time.time() * 1000) - 3 * 86400000, 'note': ''}
        self.page.locator('#accountSettingsButton').click()
        self.page.locator('#accountSettingsButton').click()
        expect(detail).to_have_text(re.compile(r'^Last check \w+ \d+, \d+:\d\d.[AP]M$'))

    def test_menu_lists_what_the_recent_checks_found_and_sends_a_test(self):
        now = int(time.time() * 1000)
        check = lambda note='', games=-1, fresh=0: {'at': now, 'by': 'check', 'note': note, 'games': games, 'fresh': fresh}
        self.last_check = {'checked': now, 'note': '', 'log': [check(games=12), {**check(fresh=1), 'by': 'sent'}, check(games=12, fresh=1),
                                                              check('offline'), check('session'), check()]}
        self.sign_in()
        self.page.wait_for_timeout(1500)
        self.page.locator('#accountSettingsButton').click()
        expect(self.page.locator('#appNoticesDetail')).to_have_text(re.compile(' · no new games$'))
        self.page.get_by_text('Recent checks').click()
        lines = [line.split(' · ')[1] for line in self.page.locator('#appNoticesRecord li').all_inner_texts()]
        self.assertEqual(lines, ['12 finished games, none new', 'notified about 1 game', '12 finished games, 1 new', 'no connection',
                                 'NYT sign-in on this phone ended', 'asked the website'])
        self.page.get_by_role('button', name='Test notification').click()
        self.page.wait_for_timeout(200)
        self.assertEqual(self.named('app.notices')[-1], {'test': True})

    def test_an_empty_list_from_an_ended_session_is_not_taken_as_no_games(self):
        self.sign_in()
        real = self.nyt.get
        self.nyt.get = lambda path: {'msgs': [{'recent-games': {'games': []}}]} if path.endswith('/fallback') else {'player': {}} if path.endswith('/player') else real(path)
        self.page.get_by_role('button', name='Refresh', exact=True).click()
        expect(self.page.locator('#connectionState')).to_contain_text('NYT session ended')
        expect(self.page.locator('.game-card')).to_have_count(2)

    def test_website_account_asks_nyt_again_in_a_background_check(self):
        self.connected = True
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.calls.clear()
        self.page.evaluate('CrosscheckBridge.check()')
        self.page.wait_for_timeout(1000)
        asked = [json.loads(args['body']) for args in self.named('web.request') if args['path'].endswith('/games/refresh')]
        self.assertEqual(asked, [{'if_stale': False}])

    def refreshes(self):
        return [json.loads(args['body']) for args in self.named('web.request') if args['path'].endswith('/games/refresh')]

    def test_opening_the_app_asks_nyt_for_finished_games(self):
        self.connected = True
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.page.clock.install()
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.page.wait_for_function('lastDailyRefreshCheck > 0')
        self.assertEqual(self.refreshes(), [{'if_stale': False}])
        come_back = "document.dispatchEvent(new Event('visibilitychange'))"
        self.page.evaluate(come_back)
        self.page.wait_for_timeout(300)
        self.assertEqual(len(self.refreshes()), 1)
        # Soon and long after the last check: one request each time, and nothing takes it back.
        for minutes, count in ((2, 2), (90, 3)):
            before = self.page.evaluate('lastDailyRefreshCheck')
            self.page.clock.set_system_time(self.page.evaluate('Date.now()') / 1000 + minutes * 60)
            self.page.evaluate(come_back)
            self.page.wait_for_function('before => lastDailyRefreshCheck > before', arg=before)
            self.assertEqual(self.refreshes(), [{'if_stale': False}] * count)

    def test_a_new_game_does_not_wait_until_an_older_one_is_refined(self):
        self.sign_in()
        self.page.evaluate("""() => {
          window.steps = [];
          const game = name => ({review: {}, states: ['done'], progress: {done: false, refined: false}, name});
          reviewQueue.close();
          reviewQueue = {closed: false, running: 0, loading: new Map(), errors: new Map(), contexts: new Map([['older', game('older')]]),
            orderedIds() { return [...this.contexts.keys()]; }, openingPending: () => false, close() {}, controller: new AbortController()};
          updateBackgroundStatus = refreshGameProgress = () => {};
          analysisFailed = () => false;
          analysisProgress = context => context.progress;
          runHindsightTimeline = async (context, {quick}) => {
            steps.push(context.name + (quick ? ' chart' : ' refine'));
            if (!quick) await new Promise(() => {});
            context.progress.done = true;
          };
          window.arrive = () => { reviewQueue.contexts.set('newer', game('newer')); finishBackgroundGames(); };
          finishBackgroundGames();
        }""")
        self.page.wait_for_function('steps.length === 2')
        self.page.evaluate('arrive()')
        self.page.wait_for_function('steps.length === 3')
        self.assertEqual(self.page.evaluate('steps'), ['older chart', 'older refine', 'newer chart'])

    def test_the_newest_game_is_analyzed_first(self):
        late = self.hold_back_a_game()
        self.sign_in(1)
        self.finished = True
        self.page.evaluate('loadGames({refresh: true, background: true, recheck: true})')
        self.assertEqual(self.page.evaluate('reviewQueue.ids')[0], late)
        self.assertEqual(self.page.evaluate('reviewQueue.ids.length'), 2)

    def test_a_report_says_which_request_it_answers(self):
        self.hold_back_a_game()
        self.sign_in(1)
        self.page.evaluate('ready = true; reviewQueue.concurrency = 0')
        self.page.wait_for_function('reviewQueue.running === 0')
        self.finished = True
        self.page.evaluate('CrosscheckBridge.check(4); CrosscheckBridge.check(5)')
        self.assertEqual([report['ask'] for report in self.reports(2)], [4, 5])

    def test_notifications_can_be_turned_off_in_the_menu(self):
        self.sign_in()
        self.page.wait_for_timeout(1500)
        self.assertEqual(self.named('app.notices'), [{}, {'ask': True}])
        self.page.locator('#accountSettingsButton').click()
        switch = self.page.locator('#appNoticesButton')
        expect(switch).to_have_text('Notifications: on')
        switch.click()
        expect(switch).to_have_text('Notifications: off')
        self.assertFalse(self.notices)

    def test_a_tapped_notification_opens_its_game(self):
        self.sign_in()
        game = self.page.evaluate("games.find(game => game.status === 'completed').id")
        # The loading screen covers what was open at once, and the game is drawn behind it.
        seen = self.page.evaluate('''async id => {
          const root = document.documentElement, panel = document.getElementById('reviewPanel'), entry = document.getElementById('entry');
          const frame = () => new Promise(requestAnimationFrame), bare = [];
          openSheet('Sort and filter', document.createElement('p'));
          openTuning();
          CrosscheckBridge.open(id);
          const covered = root.dataset.entry, words = document.getElementById('entryStatus').textContent, began = performance.now();
          while (root.dataset.entry || entryLeaving) {
            if (panel.textContent.startsWith('Loading') && getComputedStyle(entry).opacity !== '1') bare.push(performance.now() - began);
            await frame();
          }
          return {covered, words, bare, time: performance.now() - began, drawn: panel.classList.contains('reel-shell'),
            left: document.querySelectorAll('.define-sheet, .tuning-screen:not([hidden])').length};
        }''', game)
        self.assertEqual([seen['covered'], seen['words'], seen['bare'], seen['drawn'], seen['left']], ['loading', 'Loading game review', [], True, 0])
        self.assertGreater(seen['time'], 1600)
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        # A game that can't be opened still says so, and the loading screen goes.
        self.offline = True
        self.page.evaluate("CrosscheckBridge.open('unknowngame')")
        expect(self.page.locator('.review-placeholder .back-to-games')).to_be_visible()
        expect(self.page.locator('html:not([data-entry])')).to_have_count(1)
        self.offline = False
        self.page.goto('about:blank')
        # Android can hand over the tap while the page is still starting.
        self.context.add_init_script("if (location.hash === '#tapped') addEventListener('DOMContentLoaded', () => CrosscheckBridge.open('%s'))" % game)
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#tapped')
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/?review={game}#launch')
        self.page.evaluate('entryLaunchDone()')
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()

    def test_first_sync_sends_the_phones_analysis_and_keeps_the_websites(self):
        self.sign_in()
        self.page.evaluate('getReviewQueue().concurrency = 0')
        ids = self.page.evaluate("games.filter(game => game.status === 'completed').map(game => game.id)")
        version = self.page.evaluate('ANALYSIS_VERSION')
        self.page.evaluate('''async ids => {
          const done = source => ({state: 'done', points: [], source});
          for (const id of ids) {
            await api('games/' + id + '/review');
            await api('games/' + id + '/analysis', {method: 'PUT', body: JSON.stringify({analysis_version: ANALYSIS_VERSION,
              turn_analyses: {shared: {from: 'phone'}, big: {from: 'phone', fill: 'x'.repeat(900000)}, other: {from: 'phone', fill: 'x'.repeat(900000)}},
              win_trend: done('phone'), move_quality: done('phone')})});
          }
        }''', ids)
        self.web['stored'][ids[0]] = {'version': version, 'win_trend': None, 'move_quality': {'state': 'done', 'points': [], 'source': 'web'},
                                      'turn_analyses': {'shared': {'from': 'web'}, 'webOnly': {'from': 'web'}}}
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        for _ in range(100):
            summaries = {game: body for game, body in self.web['saves'] if 'win_trend' in body}
            if len(summaries) == 2:
                break
            self.page.wait_for_timeout(100)
        self.assertEqual(set(summaries), set(ids))
        self.assertEqual(set(self.web['analysis'][ids[0]]), {'big', 'other'})
        self.assertNotIn('move_quality', summaries[ids[0]])
        self.assertEqual(set(self.web['analysis'][ids[1]]), {'shared', 'big', 'other'})
        self.assertEqual(summaries[ids[1]]['move_quality']['source'], 'phone')
        stored = self.page.evaluate("async id => (await api('games/' + id + '/review')).stored_analysis", ids[0])
        self.assertEqual(stored['turn_analyses']['shared']['from'], 'web')
        self.assertEqual(set(stored['turn_analyses']), {'shared', 'webOnly', 'big', 'other'})
        self.assertEqual((stored['win_trend']['source'], stored['move_quality']['source']), ('phone', 'web'))
        # It is sent once, and clearing it on the website account does not bring it back.
        self.page.wait_for_timeout(300)
        sent = len(self.web['saves'])
        self.page.evaluate("id => api('games/' + id + '/analysis', {method: 'DELETE'})", ids[0])
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.assertIsNone(self.page.evaluate("async id => (await api('games/' + id + '/review')).stored_analysis", ids[0]))
        self.page.wait_for_timeout(500)
        self.assertEqual(len(self.web['saves']), sent)

    def test_username_comes_from_the_games_when_nyt_leaves_it_out(self):
        self.connected = True
        self.use_website_account()
        me = self.nyt.me()
        me['username'] = None
        self.open()
        state = self.page.locator('#connectionState')
        expect(state).to_have_text('Signed in as Demo Player')
        # The next visit knows it before any game loads.
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { makeReviewContext = () => new Promise(() => {}); })")
        self.open()
        expect(state).to_have_text('Signed in as Demo Player')
        self.page.evaluate("document.getElementById('forgetButton').click()")
        expect(state).to_contain_text('Signed out of NYT')
        self.assertIsNone(self.page.evaluate("localStorage.getItem('crossplay.username')"))

    def test_a_saved_game_opens_at_once_and_then_gets_the_websites_analysis(self):
        self.connected = True
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        game = self.page.evaluate("games.find(game => game.status === 'completed').id")
        self.page.evaluate("id => api('games/' + id + '/review')", game)
        version = self.page.evaluate('ANALYSIS_VERSION')
        self.web['stored'][game] = {'version': version, 'win_trend': None, 'move_quality': None, 'turn_analyses': {'webTurn': {'from': 'web'}}}
        result = self.page.evaluate('''async id => {
          const newer = new Promise(resolve => { takeOverAnalysis = async (game, stored) => resolve([game, Object.keys(stored.turn_analyses)]); });
          const opened = (await api('games/' + id + '/review')).stored_analysis;
          return {opened, newer: await newer};
        }''', game)
        self.assertEqual(result, {'opened': None, 'newer': [game, ['webTurn']]})
        stored = self.page.evaluate("async id => (await api('games/' + id + '/review')).stored_analysis", game)
        self.assertIn('webTurn', stored['turn_analyses'])

    def test_a_finished_game_can_still_take_what_the_website_added(self):
        self.connected = True
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        game = self.page.evaluate("games.find(game => game.status === 'completed').id")
        done = {'version': self.page.evaluate('ANALYSIS_VERSION'), 'win_trend': {'state': 'done'}, 'move_quality': {'state': 'done'}}
        self.web['stored'][game] = {**done, 'turn_analyses': {'turn': {'from': 'web'}}}
        self.page.evaluate("id => api('games/' + id + '/review')", game)
        self.web['stored'][game] = {**done, 'turn_analyses': {'turn': {'from': 'web'}, 'wider': {'from': 'web'}}}
        result = self.page.evaluate("""async id => {
          const taken = new Promise(resolve => { takeOverAnalysis = async (game, stored) => resolve([game, Object.keys(stored.turn_analyses)]); });
          const saved = Object.keys((await api('games/' + id + '/review')).stored_analysis.turn_analyses);
          await takeWebsitesLook({review: {id}, owner: analysisOwner()});
          return {saved, taken: await taken};
        }""", game)
        self.assertEqual(result, {'saved': ['turn'], 'taken': [game, ['turn', 'wider']]})

    def test_a_hosted_checkpoint_remains_available_offline(self):
        self.connected = True
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        game = self.page.evaluate("games.find(game => game.status === 'completed').id")
        self.page.evaluate("id => api('games/' + id + '/review')", game)
        self.web['stored'][game] = {'version': self.page.evaluate('ANALYSIS_VERSION'),
                                    'turn_analyses': {'hostedTurn': {'from': 'hosted'}}}
        self.page.evaluate("id => api('games/' + id + '/analysis-job?after=-1')", game)
        self.offline = True
        reopened = self.page.evaluate("id => api('games/' + id + '/review')", game)
        self.assertEqual(reopened['stored_analysis']['turn_analyses']['hostedTurn'], {'from': 'hosted'})

    def test_analysis_from_another_side_of_the_game_is_not_sent(self):
        self.sign_in()
        self.page.evaluate('getReviewQueue().concurrency = 0')
        game = self.page.evaluate('''async () => {
          const id = games.find(game => game.status === 'completed').id;
          await api('games/' + id + '/review');
          await api('games/' + id + '/analysis', {method: 'PUT', body: JSON.stringify(
            {analysis_version: ANALYSIS_VERSION, turn_analyses: {turn: {from: 'phone'}}})});
          const db = await new Promise(resolve => { const open = indexedDB.open('crosscheck', 1); open.onsuccess = () => resolve(open.result); });
          await new Promise(resolve => {
            const work = db.transaction('data', 'readwrite'), data = work.objectStore('data');
            work.oncomplete = resolve;
            data.getAllKeys().onsuccess = event => {
              const key = event.target.result.find(key => key.endsWith('/review/' + id));
              data.get(key).onsuccess = found => {
                for (const turn of found.target.result.turns) turn.mine = !turn.mine;
                data.put(found.target.result, key);
              };
            };
          });
          return id;
        }''')
        self.use_website_account()
        self.context.add_init_script("addEventListener('DOMContentLoaded', () => { getReviewQueue().concurrency = 0; })")
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.assertIsNone(self.page.evaluate("async id => (await api('games/' + id + '/review')).stored_analysis", game))
        self.page.wait_for_timeout(500)
        self.assertEqual(self.web['saves'], [])

    def test_sign_in_needs_no_cookie_and_games_open_offline(self):
        self.sign_in()
        expect(self.page.locator('#cookieForm')).to_be_hidden()
        expect(self.page.locator('#connectionState')).to_contain_text('Signed in as Demo Player')
        self.page.locator('.game-card').first.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        # A real engine result is saved on the phone.
        self.page.wait_for_function('Object.keys(positionCache.results).length > 0', timeout=90000)
        self.page.evaluate('flushAnalysisSave(currentReview, positionCache)')
        self.offline = True
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.page.locator('.game-card').first.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.assertGreater(self.page.evaluate('Object.keys(currentReview.stored_analysis.turn_analyses).length'), 0)
        expect(self.page.locator('.share-details')).to_be_hidden()

    def test_launch_tile_waits_in_the_middle_then_glides_up(self):
        tile = "(() => { const box = document.querySelector('.entry-tile').getBoundingClientRect(); return (box.top + box.bottom) / 2; })()"
        opacity = "Number(getComputedStyle(document.querySelector('.entry-name')).opacity)"
        for connected, screen in ((True, None), (False, 'sign-in')):
            with self.subTest(connected=connected):
                self.connected = connected
                self.page.goto('about:blank')
                self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#launch')
                self.page.wait_for_function('!entryStarting')
                self.page.wait_for_timeout(300)
                self.assertAlmostEqual(self.page.evaluate(tile), 430, delta=1)
                self.assertEqual(self.page.evaluate(opacity), 0)
                self.assertEqual(self.page.evaluate('location.hash'), '')
                first = self.page.evaluate('(() => { entryLaunchDone(); return ' + tile + '; })()')
                self.assertAlmostEqual(first, 430, delta=1)
                if screen:
                    expect(self.page.locator('html')).to_have_attribute('data-entry', screen)
                    continue
                self.page.wait_for_timeout(800)
                self.assertAlmostEqual(self.page.evaluate(tile), 860 * .46 - 108.5 + 56, delta=6)
                self.assertEqual(self.page.evaluate(opacity), 1)
                expect(self.page.locator('.entry.leaving')).to_have_count(0)
                expect(self.page.locator('html:not([data-entry])')).to_have_count(1)

    def test_launch_that_ends_before_the_page_is_ready_is_not_missed(self):
        self.connected = True
        self.page.add_init_script('window.entryLaunchOver = true')
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#launch')
        expect(self.page.locator('html:not([data-launch])')).to_have_count(1, timeout=3000)
        expect(self.page.locator('html:not([data-entry])')).to_have_count(1)

    def test_launch_tile_is_in_place_from_the_first_paint(self):
        self.page.add_init_script("""addEventListener('DOMContentLoaded', () => {
          const box = document.querySelector('.entry-tile').getBoundingClientRect();
          window.firstMiddle = (box.top + box.bottom) / 2;
        })""")
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#launch=-14.50')
        self.assertAlmostEqual(self.page.evaluate('firstMiddle'), 430 - 14.5, delta=1)
        self.assertEqual(self.page.evaluate('location.hash'), '')

    def test_sign_in_glide_goes_on_from_where_the_launch_glide_is(self):
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/#launch')
        self.page.wait_for_function('!entryStarting')
        before, after = self.page.evaluate("""async () => {
          const frame = () => new Promise(requestAnimationFrame);
          const middle = () => { const box = document.querySelector('.entry-tile').getBoundingClientRect(); return (box.top + box.bottom) / 2; };
          entryStarting = true;
          entryLaunchDone();
          await frame(); await frame();
          const before = middle(), began = performance.now();
          while (performance.now() - began < 200);
          entryStarting = false;
          syncEntry();
          while (document.documentElement.dataset.entry !== 'sign-in') await frame();
          return [before, middle()];
        }""")
        self.assertLess(after, before - 30)

    def test_about_page_shows_the_app_build(self):
        self.sign_in()
        self.page.locator('#accountSettingsButton').click()
        self.page.locator('#accountHelp').get_by_role('link', name='About').click()
        expect(self.page.locator('#appVersion')).to_have_text('App build test')

    def test_text_can_be_selected_only_where_it_is_useful(self):
        self.sign_in()

        def select(selector):
            # Chrome on a computer doesn't select on a long press, but a double click selects a word by the same rules.
            self.page.evaluate('getSelection().removeAllRanges()')
            box = self.page.locator(selector).first.bounding_box()
            self.page.mouse.dblclick(box['x'] + 25, box['y'] + 10)
            return self.page.evaluate('getSelection().toString()')

        # The tapped word, without what a tap does there.
        self.page.evaluate("addEventListener('click', event => event.stopImmediatePropagation(), true)")
        self.assertEqual(select('.game-card-top span'), '')
        self.assertEqual(select('#connectionState'), '')
        self.page.evaluate("openGame(games.find(game => game.status === 'completed').id)")
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.assertEqual(select('#reviewPanel .reel-page[data-page="summary"] .summary-stats th:not(:empty)'), '')
        self.assertEqual(self.page.evaluate("getComputedStyle(document.getElementById('cookieInput')).userSelect"), 'text')
        self.page.goto(f'http://127.0.0.1:{self.server.server_port}/about.html')
        self.assertNotEqual(select('article p:nth-of-type(2)'), '')

    def test_back_leaves_the_game_then_the_app(self):
        self.sign_in()
        self.page.locator('.game-card').first.click()
        expect(self.page.locator('body.game-open')).to_have_count(1)
        self.assertTrue(self.page.evaluate('CrosscheckBridge.back()'))
        expect(self.page.locator('body.game-open')).to_have_count(0)
        self.assertFalse(self.page.evaluate('CrosscheckBridge.back()'))
        # A puzzle closes first.
        self.page.evaluate('CrossplayPuzzlePage.back = () => window.closedPuzzle = true')
        self.assertTrue(self.page.evaluate('CrosscheckBridge.back()'))
        self.assertTrue(self.page.evaluate('closedPuzzle'))

    def test_expired_session_shows_nyt_sign_in_and_continues(self):
        self.sign_in()
        self.expired = True
        self.page.get_by_role('button', name='Refresh', exact=True).click()
        expect(self.page.locator('#refreshStatus')).to_contain_text('Refresh completed')
        self.assertEqual(self.count('nyt.signIn'), 2)

    def test_retry_asks_to_sign_in_again_when_the_session_has_ended(self):
        self.sign_in()
        self.expired = True
        self.page.evaluate("api('games').catch(() => {})")
        self.assertEqual(self.count('nyt.signIn'), 2)
        self.expired = True
        # Background work must not keep opening NYT's page.
        self.page.evaluate("api('games').catch(() => {})")
        self.assertEqual(self.count('nyt.signIn'), 2)
        self.page.evaluate("document.getElementById('refreshButton').click()")
        self.page.evaluate("api('games').catch(() => {})")
        self.assertEqual(self.count('nyt.signIn'), 3)

    def test_signing_out_keeps_games_for_the_next_sign_in(self):
        self.sign_in()
        self.page.evaluate("document.getElementById('forgetButton').click()")
        expect(self.page.locator('#connectionState')).to_contain_text('Signed out of NYT')
        expect(self.page.locator('.game-card')).to_have_count(0)
        self.assertFalse(self.connected)

    def test_website_account_gets_the_nyt_session_and_waits_out_offline_saves(self):
        self.connected = True
        self.use_website_account()
        self.open()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.assertTrue(self.web['configured'])
        # The player's name, not the Google address. How it is connected is in the menu.
        expect(self.page.locator('#connectionState')).to_have_text('Signed in as Demo Player')
        detail = self.page.locator('#connectionDetail')
        expect(detail).to_be_hidden()
        self.page.locator('#accountSettingsButton').click()
        expect(detail).to_have_text('NYT connected · Google account connected')
        expect(detail).to_be_visible()
        self.page.locator('#accountSettingsButton').click()
        requests = [args for name, args in self.calls if name == 'web.request']
        self.assertTrue(all(args['headers']['Authorization'] == 'Bearer synthetic' for args in requests))
        self.assertNotIn(MOCK_COOKIE, json.dumps(self.calls))
        self.page.evaluate('getReviewQueue().concurrency = 0')
        game_id = self.page.evaluate('games[0].id')
        save = '''id => api('games/' + id + '/analysis', {method: 'PUT',
          body: JSON.stringify({analysis_version: ANALYSIS_VERSION, turn_analyses: {offlineTurn: {saved: 1}}})})'''
        self.offline = True
        self.assertTrue(self.page.evaluate(save, game_id)['saved'])
        self.assertNotIn('offlineTurn', self.web['analysis'].get(game_id, {}))
        self.offline = False
        self.page.evaluate("api('status')")
        self.page.wait_for_timeout(500)
        self.assertIn('offlineTurn', self.web['analysis'][game_id])
        self.page.evaluate("id => openGame(id)", game_id)
        expect(self.page.locator('.share-url')).to_have_value(WEB + '/?game=' + 'x' * 43)


if __name__ == '__main__':
    unittest.main()
