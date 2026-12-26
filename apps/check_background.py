#!/usr/bin/env python3
"""Check on a connected Android device that finished games are found, analyzed and announced while the app is closed.

Usage: python3 apps/check_background.py SCREENSHOT_FOLDER

Needs the debug app built with CROSSCHECK_TEST_NYT=http://127.0.0.1:8130. This script answers there with synthetic
games instead of NYT. One game finishes while Android still has the app, and one after it has closed the app.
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

import websocket  # pip install websocket-client

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.mock_nyt import MOCK_COOKIE, MockCrossplayClient  # noqa: E402

APP = 'org.crosscheck.app.debug'
PORT = 8130
REGULAR_CHECK = '1'  # Background.CHECK
nyt = MockCrossplayClient(MOCK_COOKIE)
first = next(game for game in nyt.recent_games() if game.get('game_status') == 'completed')
# Two moves are enough here, and an emulator is slow to analyze.
for player in first['game_data']['players']:
    player['tray'] = player['plays'][1]['tray']
    player['plays'] = player['plays'][:1]
listed = [first['id']]
requests = []


def with_id(game, name):
    return {**copy.deepcopy(game), 'id': name, 'timestamp': first['timestamp'] if name == first['id'] else int(time.time())}


class Nyt(BaseHTTPRequestHandler):
    def do_GET(self):
        path = self.path.split('?')[0]
        requests.append((round(time.time()), path))
        if path == '/login':
            body, kind = b'<h1>Signed in</h1>', 'text/html'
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
    print('REQUESTS', requests[-20:])
    print('IN FRONT', [line.strip() for line in shell('dumpsys', 'window').splitlines() if 'mCurrentFocus' in line])
    print('JOBS', [line.strip() for line in shell('dumpsys', 'jobscheduler').splitlines() if APP in line][-20:])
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


def notices():
    # Each notification's title and text, from the notifications Android shows now.
    dump = shell('dumpsys', 'notification', '--noredact').split('Notification List:')[-1].split('mArchive')[0]
    return re.findall(r'android\.title=String \((Your game with [^)]*)\)', dump), re.findall(r'android\.text=String \(((?:You|Draw)[^)]*)\)', dump)


def finish_a_game(name, count):
    """A game finishes, Android runs the regular check, and the notification must follow."""
    listed.append(name)
    began = time.time()
    print(name, 'check:', shell('cmd', 'jobscheduler', 'run', '-f', APP, REGULAR_CHECK).strip())
    titles, texts = wait(f'the notification of {name}', lambda: len(notices()[0]) == count and notices(), 300)
    print(name, 'announced after', round(time.time() - began), 's:', titles, texts)
    wait('the check to end', lambda: 'active' not in shell('cmd', 'jobscheduler', 'get-job-state', APP, REGULAR_CHECK), 60)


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
wait('the regular check to be planned', lambda: 'waiting' in shell('cmd', 'jobscheduler', 'get-job-state', APP, REGULAR_CHECK))
if notices()[0]:
    raise SystemExit('A game that was already there was announced')

shell('input', 'keyevent', 'KEYCODE_HOME')
time.sleep(2)
finish_a_game('late1game', 1)

old = process()
shell('am', 'kill', APP)
wait('Android to close the app', lambda: process() != old)
finish_a_game('late2game', 2)

shell('cmd', 'statusbar', 'expand-notifications')
time.sleep(3)
screenshot('android-notifications.png')
shell('uiautomator', 'dump', '/sdcard/screen.xml')
screen = shell('cat', '/sdcard/screen.xml')
place = re.search(r'text="Your game with [^"]*"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', screen)
if not place:
    raise SystemExit('The notification is not on the screen')
left, top, right, bottom = map(int, place.groups())
shell('input', 'tap', str((left + right) // 2), str((top + bottom) // 2))
opened = wait('the tapped game', lambda: evaluate("document.querySelector('#reviewPanel.reel-shell') && activeGameId"))
if opened not in ('late1game', 'late2game'):
    raise SystemExit(f'The notification opened {opened}')
time.sleep(2)
screenshot('android-opened-from-notification.png')
evaluate('CrosscheckBridge.back()')
time.sleep(2)
tags = evaluate("[...document.querySelectorAll('.game-tag:not([hidden])')].map(tag => tag.textContent)")
print('Tags after opening one of the two:', tags)
screenshot('android-ready-tag.png')
if tags != ['Ready']:
    raise SystemExit('The other new game is not tagged Ready')
print('BACKGROUND CHECK passed')
