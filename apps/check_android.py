#!/usr/bin/env python3
"""Open the installed debug app on a connected Android device and check it from the inside.

Usage: python3 apps/check_android.py SCREENSHOT_FOLDER
"""

import json
import re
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


def record_launch():
    """Open the app from scratch and return where the tile is in each frame that shows it, and the screen's height."""
    adb('shell', 'am', 'force-stop', APP)
    # A busy emulator can say that its home screen stopped responding, on top of the app. Closing that app closes the message.
    stuck = re.search(r'mCurrentFocus=.*Application Not Responding: ([\w.]+)', adb('shell', 'dumpsys', 'window', text=True))
    if stuck:
        print('CLOSED', stuck[1])
        adb('shell', 'am', 'force-stop', stuck[1])
        time.sleep(5)
    recording = subprocess.Popen(['adb', 'shell', 'screenrecord', '--time-limit', '25', '/sdcard/launch.mp4'])
    time.sleep(1.5)
    print('START', adb('shell', 'am', 'start', '-W', '-n', f'{APP}/org.crosscheck.app.MainActivity', text=True).split())
    recording.wait(timeout=60)
    video = Path(sys.argv[1]) / 'android-launch.mp4'
    adb('pull', '/sdcard/launch.mp4', str(video))
    width, height = (int(side) for side in adb('shell', 'wm', 'size', text=True).split()[-1].split('x'))
    # One frame at a time: a whole recording takes more memory than the computer has beside the emulator.
    frames = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-i', str(video), '-r', '30', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                              stdout=subprocess.PIPE)
    places, number = [], -1
    while len(raw := frames.stdout.read(height * width * 3)) == height * width * 3:
        number += 1
        frame = numpy.frombuffer(raw, numpy.uint8).reshape(height, width, 3)
        cream = numpy.abs(frame.astype(numpy.int16) - (243, 236, 216)).max(axis=2) < 7
        rows, columns = (numpy.flatnonzero(cream.sum(axis=axis) > 60) for axis in (1, 0))
        # The home screen's own small icon of the app can be in the first frames.
        if len(rows) and len(columns) and columns[-1] - columns[0] > width * .15:
            places.append((number, int(columns[0]), int(rows[0]), int(columns[-1]), int(rows[-1])))
    if frames.wait():
        raise SystemExit('The recording of the launch could not be read')
    changes = [place for index, place in enumerate(places) if not index or place[1:] != places[index - 1][1:]]
    print('LAUNCH tile (frame, left, top, right, bottom)', changes, 'last seen', places[-1:], 'of', number + 1, 'frames')
    if not places:
        print('IN FRONT', [line.strip() for line in adb('shell', 'dumpsys', 'window', text=True).splitlines() if 'mCurrentFocus' in line])
    return places, height


def check_launch():
    """Android's launch screen and the page's loading screen must show the tile in the same place."""
    # The emulator runner turns animations off, and the page then skips its glide.
    for scale in ('window_animation_scale', 'transition_animation_scale', 'animator_duration_scale'):
        adb('shell', 'settings', 'put', 'global', scale, '1')
    # Right after it starts, the emulator can be too busy to show the app while the screen is recorded.
    for _ in range(3):
        places, height = record_launch()
        if places:
            break
    # Android opens its launch screen with a short movement of its own, so start where the tile first rests.
    spots = [place[1:] for place in places]
    places = places[next((index for index, spot in enumerate(spots) if spots[index:index + 5] == [spot] * 5), 0):]
    # Signed out, the tile then glides up. Until it does, it only breathes by a few pixels.
    middle = height / 2
    if not places or abs((places[0][2] + places[0][4]) / 2 - middle) > height * .02:
        raise SystemExit('The launch screen does not show the tile in the middle')
    # The page's tile takes over in the same place: on its way up it must not first drop.
    if max(place[4] for place in places) > places[0][4] + height * .005:
        raise SystemExit('The tile hops when the page takes over from the launch screen')


Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)
check_launch()


def connect():
    pid = adb('shell', 'pidof', APP, text=True).strip()
    adb('forward', 'tcp:9222', f'localabstract:webview_devtools_remote_{pid}')
    with urllib.request.urlopen('http://127.0.0.1:9222/json', timeout=5) as response:
        address = next(page['webSocketDebuggerUrl'] for page in json.load(response) if page['type'] == 'page')
    return websocket.create_connection(address, timeout=200, suppress_origin=True)


def evaluate(script):
    page.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                          'params': {'expression': script, 'awaitPromise': True, 'returnByValue': True}}))
    answer = json.loads(page.recv())['result']
    if 'exceptionDetails' in answer:
        raise SystemExit(f"The page reported: {answer['exceptionDetails']}")
    return answer['result'].get('value')


GLIDE = """new Promise(resolve => {
  const places = [], began = performance.now(), root = document.documentElement;
  const look = () => {
    const tile = document.querySelector('.entry-tile')?.getBoundingClientRect(), now = Math.round(performance.now() - began);
    if (tile) places.push([now, 'launch' in root.dataset, Math.round((tile.top + tile.bottom) / 2)]);
    if (now < 9000) requestAnimationFrame(look);
    else resolve({ calm: matchMedia('(prefers-reduced-motion: reduce)').matches, height: innerHeight,
      places: places.filter((place, index) => !index || place[1] !== places[index - 1][1] || place[2] !== places[index - 1][2]) });
  };
  look();
})"""


def check_glide():
    """Open the app again and follow the tile from inside the page: it must glide up, not cut to its new place."""
    global page
    adb('shell', 'am', 'force-stop', APP)
    adb('shell', 'am', 'start', '-n', f'{APP}/org.crosscheck.app.MainActivity')
    for _ in range(100):
        try:
            page = connect()
            break
        except (subprocess.CalledProcessError, OSError, StopIteration, websocket.WebSocketException):
            time.sleep(.1)
    # The app's page replaces an empty one: a question to that one would never be answered.
    while not evaluate("Boolean(document.querySelector('.entry-tile'))"):
        time.sleep(.05)
    glide = evaluate(GLIDE)
    print('GLIDE (ms, behind the launch screen, tile middle)', glide)
    if glide['calm']:
        raise SystemExit('Animations are off, so the glide was not checked')
    waited = [place for place in glide['places'] if place[1]]
    if not waited:
        raise SystemExit('The page was followed too late to see the tile behind the launch screen')
    start, end = waited[-1][2], glide['places'][-1][2]
    if not any(min(start, end) + 5 < place[2] < max(start, end) - 5 for place in glide['places']):
        raise SystemExit('The tile cuts to its new place')


time.sleep(2)
check_glide()
result = evaluate('(async () => {' + SCRIPT + '})()')
print('APP CHECK', result)
screenshot('android-start.png')

# Turning the phone must not turn the app.
adb('shell', 'settings', 'put', 'system', 'accelerometer_rotation', '0')
adb('shell', 'settings', 'put', 'system', 'user_rotation', '1')
time.sleep(3)
turned = evaluate('[innerWidth, innerHeight]')
screenshot('android-turned.png')
adb('shell', 'settings', 'put', 'system', 'user_rotation', '0')
print('TURNED SIDEWAYS (width, height)', turned)
if turned[0] >= turned[1]:
    raise SystemExit('The app turned sideways with the phone')
