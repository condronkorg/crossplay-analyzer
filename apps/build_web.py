#!/usr/bin/env python3
"""Copy the website into a folder that the phone apps bundle.

Usage: python3 apps/build_web.py OUTPUT_FOLDER

The web files are the same ones Vercel serves. index.html, screenshot.html and manual.html each get three
script tags that connect the page to the phone (see apps/shared/app.js). about.html gets the build number.
"""

import json
import os
import re
import shutil
import sys
from pathlib import Path

APPS = Path(__file__).resolve().parent
ROOT = APPS.parent
PAGES = ('index.html', 'screenshot.html', 'manual.html')
KEEP = ('*.html', '*.js', '*.css', '*.json', '*.txt', 'quackle.wasm', 'quackle.data', 'favicon.ico')
SKIP = re.compile(r'^(test_.*|package.*|requirements.*|vercel.*|app-sign-in\.html|grading\.html|grading-samples\.json)$')


def build(target):
    target = Path(target)
    if target.exists():
        shutil.rmtree(target)
    (target / 'app').mkdir(parents=True)
    for pattern in KEEP:
        for source in ROOT.glob(pattern):
            if not SKIP.match(source.name):
                shutil.copy2(source, target / source.name)
    shutil.copytree(ROOT / 'icons', target / 'icons')
    for name in ('game-data.js', 'app.js'):
        shutil.copy2(APPS / 'shared' / name, target / 'app' / name)
    config = json.loads((APPS / 'config.json').read_text())
    config['webOrigin'] = os.environ.get('CROSSCHECK_WEB_ORIGIN', config['webOrigin']).rstrip('/')
    config['build'] = os.environ.get('CROSSCHECK_BUILD', 'test')
    (target / 'app' / 'config.js').write_text('window.CROSSCHECK_APP_CONFIG = ' + json.dumps(config) + ';\n')
    tags = ''.join(f'<script src="app/{name}"></script>\n' for name in ('config.js', 'game-data.js', 'app.js'))
    for page in PAGES:
        path = target / page
        html = path.read_text()
        if html.count('</head>') < 1:
            raise SystemExit(f'{page} has no </head>')
        html = html.replace('</head>', tags + '</head>', 1)
        path.write_text(html)
    about = target / 'about.html'
    about.write_text(about.read_text().replace('</head>', '<script src="app/config.js"></script>\n</head>', 1))


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    build(sys.argv[1])
