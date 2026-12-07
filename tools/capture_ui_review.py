"""Regenerate the docs/ui-review screenshots from the mock server with synthetic games.

Run from anywhere: python3 tools/capture_ui_review.py
The grades and win chances are illustrative values, not engine results. No NYT data is used.
"""
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import test_layouts_browser as layouts  # noqa: E402

OUT = ROOT / 'docs' / 'ui-review'


class Capture(layouts.ReviewLayoutsTest):
    def settle(self):
        time.sleep(1.2)

    def test_capture(self):
        self.open_game(layouts.DESKTOP)

        # A coherent story for the six synthetic turns: win chances move the way the grades say.
        def point(index, loss, category, played):
            return {'turnIndex': index, 'turn': index + 1, 'mine': index % 2 == 0, 'playedWin': played, 'bestWin': played + loss / 100,
                    'loss': loss, 'category': category, 'provisional': False, 'samples': 277,
                    'draw': {'drawCount': 1, 'beforeWin': played, 'afterWin': played + .02, 'provisional': False}}
        self.set_points([point(0, 0.4, 'best', .55), point(1, 12.4, 'blunder', .31), point(2, 5.6, 'mistake', .62),
                         point(3, 3.0, 'inaccuracy', .36), point(4, 1.0, 'best', .70), point(5, 0.0, 'best', .22)])
        self.page.evaluate('selectTurn(2)')
        self.settle()
        self.page.screenshot(path=str(OUT / 'desktop.png'))
        self.page.evaluate('CrossplayLayouts.showPage(1)')
        self.settle()
        self.page.screenshot(path=str(OUT / 'desktop-game.png'))
        self.page.set_viewport_size(layouts.PHONE)
        self.page.evaluate('CrossplayLayouts.showPage(0, "game")')
        self.settle()
        self.page.screenshot(path=str(OUT / 'mobile-game.png'))
        self.page.evaluate('CrossplayLayouts.showPage(2, "game")')
        self.settle()
        self.page.screenshot(path=str(OUT / 'mobile-chart.png'))
        self.page.evaluate('CrossplayLayouts.showPage(0, "move")')
        self.settle()
        self.page.screenshot(path=str(OUT / 'mobile.png'))

    def test_before_analysis(self):
        self.open_game(layouts.PHONE)
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        time.sleep(.5)
        self.page.screenshot(path=str(OUT / 'before-analysis.png'))


if __name__ == '__main__':
    unittest.main(argv=['capture', 'Capture.test_capture', 'Capture.test_before_analysis'])
