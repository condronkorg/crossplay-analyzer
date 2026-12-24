#!/usr/bin/env python3
"""Open the installed debug app on a connected Android device and check it from the inside.

Usage: python3 apps/check_android.py SCREENSHOT_FOLDER
"""

import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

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
with sync_playwright() as playwright:
    page = playwright.chromium.connect_over_cdp('http://127.0.0.1:9222').contexts[0].pages[0]
    print('APP CHECK', page.evaluate('async () => {' + SCRIPT + '}'))
    screenshot('android-start.png')
    # The real NYT page, to see that it opens in the app. Nobody signs in.
    page.evaluate("document.getElementById('appNytButton').click()")
    time.sleep(15)
    screenshot('android-nyt-sign-in.png')
    adb('shell', 'input', 'keyevent', 'BACK')
    time.sleep(2)
    print('AFTER CLOSING:', page.evaluate("document.getElementById('connectionState').textContent"))
    screenshot('android-closed.png')
