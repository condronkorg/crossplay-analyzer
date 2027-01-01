#!/usr/bin/env python3
"""Check on a connected Android device that finished games are found, analyzed and announced while the app is closed.

Usage: python3 apps/check_background.py SCREENSHOT_FOLDER

Needs the debug app built with CROSSCHECK_TEST_NYT=http://127.0.0.1:8130. This script answers there with synthetic
games instead of NYT, and as the website for a synced account. Games finish while Android still has the app and after it
has closed the app, once while only the website's NYT session still works, and while the app is open.
"""

import copy
import json
import re
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import imageio_ffmpeg  # pip install websocket-client numpy imageio-ffmpeg
import numpy
import websocket

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from crossplay_server import game_review, summarize_game  # noqa: E402
from tools.mock_nyt import MOCK_COOKIE, MockCrossplayClient  # noqa: E402

APP = 'org.crosscheck.app.debug'
PORT = 8130
REGULAR_CHECK, ANALYSIS = '1', '2'  # Background.CHECK and CONTINUE
nyt = MockCrossplayClient(MOCK_COOKIE)
first = next(game for game in nyt.recent_games() if game.get('game_status') == 'completed')
# Two moves are enough here, and an emulator is slow to analyze.
for player in first['game_data']['players']:
    player['tray'] = player['plays'][1]['tray']
    player['plays'] = player['plays'][:1]
listed = [first['id']]
requests = []
failing = []  # answers to the next requests for the list: True fails
session_ended = False  # NYT then answers the phone as it answers a stranger: no error, no player and no games
GOOGLE_USER = {'id': '00000000-0000-4000-8000-000000000001', 'email': 'player@example.com'}


def with_id(game, name):
    return {**copy.deepcopy(game), 'id': name, 'timestamp': first['timestamp'] if name == first['id'] else int(time.time())}


def website(path):
    """What the website answers for a synced account. Its own NYT session keeps working."""
    me, games = nyt.me(), [with_id(first, name) for name in listed]
    if path == 'status':
        return {'configured': True, 'auth_required': True, 'authenticated': True, 'email': GOOGLE_USER['email']}
    if path == 'me':
        return me
    if path in ('games', 'games/refresh'):
        return {'games': [summarize_game(game, me['user_id']) for game in games], 'refresh': {'status': 'refreshed'}}
    if path.endswith('/review'):
        game = next(game for game in games if game['id'] == path.split('/')[1])
        return {**game_review(game, me['user_id']), 'share_token': 'x' * 43, 'stored_analysis': None}
    return {'saved': True}


class Nyt(BaseHTTPRequestHandler):
    def do_PUT(self):
        self.rfile.read(int(self.headers.get('Content-Length') or 0))
        self.do_GET()

    do_POST = do_PUT

    def do_GET(self):
        path = self.path.split('?')[0]
        requests.append((round(time.time()), path))
        if path == '/login':
            body, kind = b'<h1>Signed in</h1>', 'text/html'
        elif path.startswith('/api/crossplay/'):
            body, kind = json.dumps(website(path.removeprefix('/api/crossplay/'))).encode(), 'application/json'
        elif session_ended and path.endswith(('/fallback', '/player')):
            body, kind = json.dumps({'msgs': [{'recent-games': {'games': []}}], 'player': {}}).encode(), 'application/json'
        elif path.endswith('/fallback') and failing and failing.pop(0):
            return self.send_error(503)
        elif path.endswith('/fallback'):
            games = [with_id(first, name) for name in listed]
            body, kind = json.dumps({'msgs': [{'recent-games': {'games': games}}]}).encode(), 'application/json'
        elif '/mp/game/' in path:
            body, kind = json.dumps(with_id(first, path.split('/')[-1])).encode(), 'application/json'
        elif path == '/svc/games/player':
            body, kind = json.dumps(nyt.get(path)).encode(), 'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        if path == '/login':
            self.send_header('Set-Cookie', f'NYT-S={MOCK_COOKIE}; Path=/; Max-Age=86400')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def adb(*args):
    return subprocess.run(['adb', *args], check=True, capture_output=True, timeout=120).stdout


def shell(*args):
    return adb('shell', *args).decode()


def screenshot(name):
    (Path(sys.argv[1]) / name).write_bytes(adb('exec-out', 'screencap', '-p'))


def wait(what, look, seconds=60):
    until = time.time() + seconds
    while time.time() < until:
        found = look()
        if found:
            return found
        time.sleep(1)
    screenshot('android-stuck.png')
    print('PAGE', evaluate("JSON.stringify([location.href, document.getElementById('connectionState')?.textContent, "
                           "document.getElementById('refreshStatus')?.textContent, typeof games === 'undefined' ? null : games.map(game => [game.id, gameAnalysisProgress(game.id)])])"))
    print('REQUESTS', requests[-30:])
    print('IN FRONT', [line.strip() for line in shell('dumpsys', 'window').splitlines() if 'mCurrentFocus' in line])
    jobs = shell('dumpsys', 'jobscheduler')
    print('JOB HISTORY', '\n'.join(line for line in jobs.split('Job history:')[-1].splitlines() if APP in line)[-3000:])
    print('JOB STATE', '\n'.join(jobs.split('Service: ' + APP)[1].splitlines()[:45]) if 'Service: ' + APP in jobs else None)
    print('CHECKS', shell('run-as', APP, 'cat', f'/data/data/{APP}/shared_prefs/background.xml'))
    log = adb('logcat', '-d').decode(errors='replace').splitlines()
    print('CRASHES', '\n'.join(line for line in log if 'AndroidRuntime:' in line)[-4000:])
    print('LOG', '\n'.join(line for line in log if re.search(r'crosscheck|chromium', line))[-4000:])
    raise SystemExit(f'Waited {seconds} s for {what}')


def evaluate(script):
    """Run a script in the app's page. None while there is no page to ask."""
    try:
        adb('forward', 'tcp:9223', f'localabstract:webview_devtools_remote_{process()}')
        with urllib.request.urlopen('http://127.0.0.1:9223/json', timeout=5) as response:
            address = next(page['webSocketDebuggerUrl'] for page in json.load(response) if 'appassets' in page['url'])
        page = websocket.create_connection(address, timeout=20, suppress_origin=True)
        page.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate', 'params': {'expression': script, 'awaitPromise': True, 'returnByValue': True}}))
        answer = json.loads(page.recv())['result']
        page.close()
        return answer['result'].get('value')
    except (subprocess.CalledProcessError, OSError, StopIteration, websocket.WebSocketException):
        return None


def process():
    return subprocess.run(['adb', 'shell', 'pidof', APP], capture_output=True, text=True).stdout.strip()


def shown_notices():
    return shell('dumpsys', 'notification', '--noredact').split('Notification List:')[-1].split('mArchive')[0]


def finished_notices():
    # The games that Android shows as finished but not analyzed yet: title and text of each.
    return re.findall(r'android\.title=String \((Game finished[^)]*)\).*?android\.text=String \(([^)]*)\)', shown_notices(), re.S)


def notices():
    # Title and text of each notification about a game that is ready.
    dump = shown_notices()
    return re.findall(r'android\.title=String \((Analysis ready[^)]*)\)', dump), re.findall(r'android\.text=String \(((?:You|Draw)[^)]*)\)', dump)


def job_state(job):
    # The command fails when there is no such job.
    return subprocess.run(['adb', 'shell', 'cmd', 'jobscheduler', 'get-job-state', APP, job], capture_output=True, text=True).stdout


def analysis_ended():
    return 'active' not in job_state(ANALYSIS)


def run_the_check():
    print('  regular check:', shell('cmd', 'jobscheduler', 'run', '-f', APP, REGULAR_CHECK).strip())


def finish_a_game(name):
    """A game finishes, Android runs the regular check, and the notification must follow."""
    listed.append(name)
    began = time.time()
    run_the_check()
    print('  finished:', wait(f'word that {name} finished', finished_notices, 30), 'after', round(time.time() - began), 's')
    print('  then:', wait('the analysis to start', lambda: [found for found in finished_notices() if found[1] == 'Analyzing now'], 30))
    if name == 'late1game':
        shell('cmd', 'statusbar', 'expand-notifications')
        time.sleep(3)
        screenshot('android-notification-finished.png')
        shell('cmd', 'statusbar', 'collapse')
    time.sleep(5)
    # How much of the processor Android gives the work. A process can end while it is being read.
    look = ("for p in $(pgrep -f 'crosscheck|webview:sandboxed'); do echo $(tr '\\0' ' ' < /proc/$p/cmdline) "
            "$(cat /proc/$p/cpuset /proc/$p/oom_score_adj); done 2>/dev/null; true")
    print('  processes', shell(look).splitlines())
    titles, texts = wait(f'the notification of {name}', lambda: notices()[0] and notices(), 300)
    print(name, 'announced after', round(time.time() - began), 's:', titles, texts)
    if len(titles) != 1:
        raise SystemExit('Other games were announced too')
    if finished_notices():
        raise SystemExit('The game is still shown as finished beside its ready analysis')
    wait('the check to end', analysis_ended)


def tap_the_notice(name, running=False):
    shell('cmd', 'statusbar', 'expand-notifications')
    time.sleep(3)
    screenshot(f'android-notification-{name}.png')
    shell('uiautomator', 'dump', '/sdcard/screen.xml')
    place = re.search(r'text="Analysis ready[^"]*"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', shell('cat', '/sdcard/screen.xml'))
    if not place:
        raise SystemExit('The notification is not on the screen')
    left, top, right, bottom = map(int, place.groups())
    recording = subprocess.Popen(['adb', 'shell', 'screenrecord', '--time-limit', '12', '/sdcard/tap.mp4'])
    time.sleep(2)
    shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
    opened = wait('the tapped game', lambda: evaluate("document.querySelector('#reviewPanel.reel-shell') && activeGameId"))
    print('The notification of', name, 'opened', opened)
    if opened != name:
        raise SystemExit('That is another game')
    recording.wait(timeout=60)
    screenshot(f'android-opened-{name}.png')
    check_the_intro(name, running)


def check_the_intro(name, running):
    """The loading screen must come before the game, and the screen that was left open must not show at all."""
    video = Path(sys.argv[1]) / f'android-tap-{name}.mp4'
    adb('pull', '/sdcard/tap.mp4', str(video))
    width, height = (int(side) for side in shell('wm', 'size').split()[-1].split('x'))
    frames = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-i', str(video), '-r', '30', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                              stdout=subprocess.PIPE)
    tile, old, number = [], [], -1
    while len(raw := frames.stdout.read(height * width * 3)) == height * width * 3:
        number += 1
        frame = numpy.frombuffer(raw, numpy.uint8).reshape(height, width, 3).astype(numpy.int16)
        cream = (numpy.abs(frame - (243, 236, 216)).max(axis=2) < 7).sum()
        # The games screen was painted in this color before the app was left.
        marked = ((frame[..., 0] > 200) & (frame[..., 1] < 90) & (frame[..., 2] > 200)).sum()
        if cream > (width * .15) ** 2: tile.append(number)
        if marked > width * height * .02: old.append(number)
    frames.wait()
    print('  frames with the tile', tile[:1], tile[-1:], len(tile), 'with the old screen', old, 'of', number + 1)
    if running and old:
        raise SystemExit('The old screen shows before the loading screen')
    if len(tile) < 15:
        raise SystemExit('The loading screen does not show')


def leave(close=False):
    shell('input', 'keyevent', 'KEYCODE_HOME')
    time.sleep(2)
    if close:
        old = process()
        # Android refuses while a job still finishes an analysis.
        wait('Android to close the app', lambda: [shell('am', 'kill', APP), process() != old][1])


Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
threading.Thread(target=ThreadingHTTPServer(('127.0.0.1', PORT), Nyt).serve_forever, daemon=True).start()
adb('reverse', f'tcp:{PORT}', f'tcp:{PORT}')
shell('dumpsys', 'battery', 'unplug')
shell('pm', 'grant', APP, 'android.permission.POST_NOTIFICATIONS')
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
wait('the sign-in button', lambda: evaluate("typeof entryStarting !== 'undefined' && !entryStarting && Boolean(document.getElementById('appNytButton'))"))
evaluate(f"CROSSCHECK_APP_CONFIG.nytSignInUrl = 'http://127.0.0.1:{PORT}/login'; document.getElementById('appNytButton').click()")
wait('the first game', lambda: evaluate("games.length === 1 && Boolean(localStorage.getItem('crossplay.arrivals'))"))
wait('its analysis', lambda: evaluate("gameAnalysisProgress(games[0].id)?.kind === 'done'"), 300)
wait('the regular check to be planned', lambda: 'waiting' in job_state(REGULAR_CHECK))
if notices()[0]:
    raise SystemExit('A game that was already there was announced')

# The games screen in a color of its own, to see whether it shows when the notification brings the app back.
evaluate("document.querySelector('.games-panel').style.background = '#ff00ff'")
leave()
finish_a_game('late1game')
tap_the_notice('late1game', running=True)
leave(close=True)
finish_a_game('late2game')
tap_the_notice('late2game')
evaluate('CrosscheckBridge.back()')
leave(close=True)
# Android's own request gets the list, and then the connection drops for the page: it must come back by itself.
failing[:] = [False, True, True]
finish_a_game('late3game')
if failing:
    raise SystemExit('The page did not ask for the list, so the dropped connection was not checked')
print('LAST CHECK', shell('run-as', APP, 'cat', f'/data/data/{APP}/shared_prefs/background.xml'))
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
wait('the ready tag', lambda: evaluate("[...document.querySelectorAll('.game-tag:not([hidden])')].map(tag => tag.textContent + ' ' + tag.closest('.game-card').dataset.gameId).join()") == 'Ready late3game')
screenshot('android-ready-tag.png')
if notices()[0]:
    raise SystemExit('Opening the app left its notifications')

# Android holds back the regular job after a long analysis. The alarm must find the game without it.
leave(close=True)
shell('cmd', 'jobscheduler', 'cancel', APP, REGULAR_CHECK)
listed.append('late4game')
began = time.time()
print('late4game announced by the alarm after', wait('the alarm to find late4game', lambda: notices()[0] and round(time.time() - began), 400), 's')
wait('the check to end', analysis_ended)
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
wait('the regular check to be planned again', lambda: 'waiting' in job_state(REGULAR_CHECK))
wait('the notification to go', lambda: not notices()[0])

# Another game finishes while one is being analyzed. Both must be announced.
leave(close=True)
wait('earlier work to end', analysis_ended)
listed.append('late5game')
run_the_check()
wait('the analysis of late5game', lambda: not analysis_ended())
time.sleep(8)
listed.append('late6game')
run_the_check()
time.sleep(3)
if analysis_ended() or notices()[0]:
    raise SystemExit('The analysis of late5game ended too early to check this')
print('Announced', wait('both notifications', lambda: len(notices()[0]) == 2 and notices(), 400))
wait('the check to end', analysis_ended)

# A game that turns up as the app opens, or while it is open, is announced too, until the person opens it.
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
wait('the page', lambda: evaluate("!entryStarting && games.length > 0"))
wait('the earlier notifications to go', lambda: not notices()[0] and not finished_notices())
time.sleep(6)
listed.append('late8game')
began = time.time()
evaluate("document.getElementById('refreshButton').click()")
print('late8game, app open:', wait('word that late8game finished', finished_notices, 60), 'after', round(time.time() - began), 's')
screenshot('android-app-open.png')
print('  then:', wait('the notification of late8game', lambda: len(notices()[0]) == 1 and not finished_notices() and notices(), 300))
evaluate("openGame('late8game')")
wait('the notification of the opened game to go', lambda: not notices()[0])
evaluate('CrosscheckBridge.back()')
leave(close=True)
wait('earlier work to end', analysis_ended, 400)
listed.append('late9game')
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
print('late9game, app opening:', wait('late9game', lambda: [finished_notices(), notices()] if finished_notices() or notices()[0] else None, 90))
wait('its analysis', lambda: len(notices()[0]) == 1 and not finished_notices(), 300)

# The phone is synced and only the website's NYT session still works. The phone must not take NYT's empty list as no news.
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
session = {'access_token': 'synthetic', 'refresh_token': 'synthetic', 'expires_at': 4102444800, 'user': GOOGLE_USER}
wait('the page', lambda: evaluate("!entryStarting && games.length > 0"))
evaluate(f"localStorage.setItem('crossplay.supabase.session', {json.dumps(json.dumps(session))}); location.reload()")
wait('the synced games', lambda: evaluate(f"!entryStarting && signedInUser?.id === '{GOOGLE_USER['id']}' && games.length === {len(listed)} && arrivalRecord()?.owner === signedInUser.id"))
session_ended = True
leave(close=True)
wait('earlier work to end', analysis_ended, 400)
listed.append('late7game')
began = time.time()
print('late7game found through the website:', wait('word that late7game finished', finished_notices, 400), 'after', round(time.time() - began), 's')
titles, texts = wait('the notification of late7game', lambda: notices()[0] and notices(), 400)
print('late7game announced after', round(time.time() - began), 's:', titles, texts)
channels = shell('dumpsys', 'notification', '--noredact')
print('CHANNELS', sorted(set(re.findall(r"mId='(ready|finished\w*)'.*?mImportance=(\d)", channels))))
print('RECORD', shell('run-as', APP, 'cat', f'/data/data/{APP}/shared_prefs/background.xml'))
shell('am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
wait('the page', lambda: evaluate("!entryStarting && games.length > 0"))
evaluate("document.getElementById('accountSettingsButton').click(); document.querySelector('#appNoticesRecord summary').click(); document.getElementById('appNoticesTest').click()")
wait('the test notification', lambda: any('test' in text for _, text in finished_notices()))
time.sleep(2)
screenshot('android-recent-checks.png')
print('BACKGROUND CHECK passed')
