"""The skin colors in review-skins.css come from tools/skins/palettes.py. Keep the two in step and every
skin readable: check.py tests contrast and color-blind separation, gen.py writes the CSS."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKINS = ROOT / 'tools' / 'skins'


class SkinsToolsTest(unittest.TestCase):
    def test_every_skin_passes_the_contrast_and_color_blind_checks(self):
        result = subprocess.run([sys.executable, str(SKINS / 'check.py')], capture_output=True, text=True, cwd=ROOT)
        lines = [line for line in result.stdout.splitlines() if ' | ' in line]
        self.assertTrue(lines, result.stdout + result.stderr)
        failing = [line for line in lines if not line.endswith('| ok')]
        self.assertEqual(failing, [], 'Skins that need a fix (tools/skins/palettes.py)')

    def test_review_skins_css_matches_the_palettes(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory) / 'review-skins.css'
            subprocess.run([sys.executable, str(SKINS / 'gen.py')], check=True, capture_output=True, cwd=ROOT,
                           env={**os.environ, 'SKINS_CSS': str(out)})
            self.assertEqual(out.read_text(), (ROOT / 'review-skins.css').read_text(),
                             'review-skins.css is out of date: run python3 tools/skins/gen.py and commit the result')


if __name__ == '__main__':
    unittest.main()
