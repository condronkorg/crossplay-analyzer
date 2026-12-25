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

import imageio_ffmpeg  # pip install websocket-client numpy imageio-ffmpeg
import numpy
import websocket

APP = 'org.crosscheck.app.debug'
SCRIPT = (Path(__file__).parent / 'shared' / 'check-app.js').read_text()


def adb(*args, **options):
    return subprocess.run(['adb', *args], check=True, capture_output=True, timeout=120, **options).stdout


def screenshot(name):
    (Path(sys.argv[1]) / name).write_bytes(adb('exec-out', 'screencap', '-p'))


def check_launch():
    """Android's launch screen and the page's loading screen must show the tile in the same place."""
    recording = subprocess.Popen(['adb', 'shell', 'screenrecord', '--time-limit', '25', '/sdcard/launch.mp4'])
    time.sleep(1.5)
    adb('shell', 'am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity')
    recording.wait(timeout=60)
    video = Path(sys.argv[1]) / 'android-launch.mp4'
    adb('pull', '/sdcard/launch.mp4', str(video))
    width, height = (int(side) for side in adb('shell', 'wm', 'size', text=True).split()[-1].split('x'))
    raw = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-i', str(video), '-r', '30', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         check=True, capture_output=True).stdout
    places = []
    for number, frame in enumerate(numpy.frombuffer(raw, numpy.uint8).reshape(-1, height, width, 3)):
        cream = numpy.abs(frame.astype(numpy.int16) - (243, 236, 216)).max(axis=2) < 7
        rows, columns = (numpy.flatnonzero(cream.sum(axis=axis) > 60) for axis in (1, 0))
        if len(rows) and len(columns):
            places.append((number, int(columns[0]), int(rows[0]), int(columns[-1]), int(rows[-1])))
    changes = [place for index, place in enumerate(places) if not index or place[1:] != places[index - 1][1:]]
    print('LAUNCH tile (frame, left, top, right, bottom)', changes, 'last seen', places[-1:], 'of', number + 1, 'frames')
    # Signed out, the tile then glides up. Until it does, it only breathes by a few pixels.
    middle = height / 2
    if not places or abs((places[0][2] + places[0][4]) / 2 - middle) > height * .02:
        raise SystemExit('The launch screen does not show the tile in the middle')
    # The page's tile takes over in the same place: on its way up it must not first drop.
    if max(place[4] for place in places) > places[0][4] + height * .005:
        raise SystemExit('The tile hops when the page takes over from the launch screen')


Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
check_launch()
time.sleep(2)
pid = adb('shell', 'pidof', APP, text=True).strip()
adb('forward', 'tcp:9222', f'localabstract:webview_devtools_remote_{pid}')
with urllib.request.urlopen('http://127.0.0.1:9222/json') as response:
    address = next(page['webSocketDebuggerUrl'] for page in json.load(response) if page['type'] == 'page')
page = websocket.create_connection(address, timeout=200, suppress_origin=True)


def evaluate(script):
    page.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                          'params': {'expression': script, 'awaitPromise': True, 'returnByValue': True}}))
    answer = json.loads(page.recv())['result']
    if 'exceptionDetails' in answer:
        raise SystemExit(f"The page reported: {answer['exceptionDetails']}")
    return answer['result'].get('value')


result = evaluate('(async () => {' + SCRIPT + '})()')
print('APP CHECK', result)
screenshot('android-start.png')
