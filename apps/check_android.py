#!/usr/bin/env python3
"""Open the installed debug app on a connected Android device and check it from the inside.

Usage: python3 apps/check_android.py SCREENSHOT_FOLDER
"""

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import websocket  # pip install websocket-client

APP = 'org.crosscheck.app.debug'
SCRIPT = (Path(__file__).parent / 'shared' / 'check-app.js').read_text()


def adb(*args, **options):
    return subprocess.run(['adb', *args], check=True, capture_output=True, timeout=120, **options).stdout


def screenshot(name):
    (Path(sys.argv[1]) / name).write_bytes(adb('exec-out', 'screencap', '-p'))


Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
adb('shell', 'am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
time.sleep(8)
pid = adb('shell', 'pidof', APP, text=True).strip()
adb('forward', 'tcp:9222', f'localabstract:webview_devtools_remote_{pid}')
with urllib.request.urlopen('http://127.0.0.1:9222/json') as response:
    address = next(page['webSocketDebuggerUrl'] for page in json.load(response) if page['type'] == 'page')
page = websocket.create_connection(address, timeout=90, suppress_origin=True)


def evaluate(script):
    page.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                          'params': {'expression': script, 'awaitPromise': True, 'returnByValue': True}}))
    answer = json.loads(page.recv())['result']
    if 'exceptionDetails' in answer:
        raise SystemExit(f"The page reported: {answer['exceptionDetails']}")
    return answer['result'].get('value')


print('APP CHECK', evaluate('(async () => {' + SCRIPT + '})()'))
screenshot('android-start.png')
# The real NYT page, to see that it opens in the app. Nobody signs in.
evaluate("document.getElementById('appNytButton').click()")
time.sleep(15)
screenshot('android-nyt-sign-in.png')
adb('shell', 'input', 'keyevent', 'BACK')
time.sleep(2)
print('AFTER CLOSING:', evaluate("document.getElementById('connectionState').textContent"))
screenshot('android-closed.png')
