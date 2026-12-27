"""The Grading lab page. The grading rules have node tests in test_move_grading.js."""
import functools
import http.server
import json
import threading
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
GRID = ['.' * 15] * 7 + ['......CAT......'] + ['.' * 15] * 7
TURN = {'mine': True, 'grid': GRID, 'rack': 'AEINRST', 'mover_score': 300, 'other_score': 180, 'bag_count': 10,
        'final_turns_remaining': 0, 'action': '(T)IN I8 12', 'swapped_tiles': ''}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def option(tiles, position, score, equity):
    return {'action': 'place', 'tiles': tiles, 'position': position, 'score': score, 'win': 1, 'equity': 0, 'staticEquity': equity}


class GradingLabTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT)))
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 390, 'height': 844})
        self.context.grant_permissions(['clipboard-read', 'clipboard-write'])
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.url = f'http://127.0.0.1:{self.server.server_port}/grading.html'

    def tearDown(self):
        self.context.close()
        self.assertEqual(self.errors, [])

    def slide(self, name, value):
        self.page.locator('#set-' + name).evaluate("(input, value) => { input.value = value; input.dispatchEvent(new Event('input')); }", value)

    def test_sliders_change_the_new_grades_only_and_are_remembered(self):
        self.page.goto(self.url)
        line = self.page.locator('#decidedLine')
        expect(line).to_contain_text('1 now, 5 new')
        now = self.page.locator('#counts tbody tr').first.inner_text()
        self.slide('pointsWeight', '0')
        expect(line).to_contain_text('1 now, 4 new')  # points still count for the player behind
        self.slide('weightBehind', '0')
        expect(line).to_contain_text('1 now, 1 new')
        self.assertEqual(self.page.locator('#counts tbody tr').first.inner_text(), now)
        self.page.reload()
        expect(self.page.locator('#set-pointsWeight')).to_have_value('0')
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 390)

    def test_the_graph_stays_in_view_and_follows_the_sliders(self):
        self.page.goto(self.url)
        line = self.page.locator('#curve polyline')
        for name, value in (('pointsStart', '70'), ('pointsPerPp', '5'), ('gapEarly', '6')):
            before = line.get_attribute('points')
            self.page.locator('#set-' + name).evaluate("input => input.scrollIntoView({ block: 'end' })")
            self.slide(name, value)
            expect(line).not_to_have_attribute('points', before)
            expect(self.page.locator('#curve')).to_be_in_viewport(ratio=1)

    def test_show_current_lays_the_default_grading_over_the_graph(self):
        self.page.goto(self.url)
        was, button = self.page.locator('#curve .was'), self.page.locator('#compare')
        self.slide('blunder', '12')
        expect(self.page.locator('#json')).to_contain_text('"blunder": 12')  # drawn
        settings = self.page.locator('#json').inner_text()
        new_line = self.page.locator('#curve > polyline').get_attribute('points')
        expect(was).to_have_count(0)
        button.click()
        expect(button).to_have_text('Hide current')
        expect(self.page.locator('#curveNote')).to_contain_text('current (default) grades')
        # Every move whose loss changed has a ring where it was, and the sliders keep their settings.
        self.assertGreater(was.locator('.ring').count(), 0)
        expect(was.locator('polyline')).to_have_count(1)
        expect(was.locator('line[stroke-dasharray]')).to_have_count(1)  # only the Blunder limit differs
        self.assertEqual(self.page.locator('#curve > polyline').get_attribute('points'), new_line)
        self.assertEqual(self.page.locator('#json').inner_text(), settings)
        # It stays on while the sliders move, and has nothing to add once they match.
        self.slide('blunder', '10')
        expect(was.locator('line[stroke-dasharray]')).to_have_count(0)
        self.page.get_by_role('button', name='Match current grades').click()
        expect(was.locator('.ring')).to_have_count(0)
        button.click()
        expect(was).to_have_count(0)
        expect(button).to_have_text('Show current')

    def test_the_matching_button_changes_no_grades(self):
        self.page.goto(self.url)
        self.page.get_by_role('button', name='Match current grades').click()
        expect(self.page.locator('#moves')).to_have_text('No grades change with these settings.')
        now, fresh = (self.page.locator('#counts tbody tr').nth(at).locator('td').all_inner_texts() for at in (0, 1))
        self.assertEqual(now, fresh)

    def test_a_swipe_up_the_page_never_moves_a_slider(self):
        context = self.browser.new_context(viewport={'width': 390, 'height': 700}, has_touch=True, is_mobile=True)
        page = context.new_page()
        page.goto(self.url)
        slider = page.locator('#set-pointsPerPp')
        slider.scroll_into_view_if_needed()
        page.evaluate("document.querySelector('#set-pointsPerPp').scrollIntoView({ block: 'end' }); scrollBy(0, 60)")
        page.wait_for_timeout(100)
        cdp = context.new_cdp_session(page)

        def swipe(dx, dy, at=.7, steps=12):
            box = slider.bounding_box()
            x, y = box['x'] + box['width'] * at, box['y'] + box['height'] / 2
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
            for step in range(1, steps + 1):
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + dx * step / steps, 'y': y + dy * step / steps}]})
                page.wait_for_timeout(16)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            page.wait_for_timeout(100)
        expect(slider).to_have_value('2.5')
        swipe(0, 0, steps=1)  # a tap
        expect(slider).to_have_value('2.5')
        for dx, dy in ((0, -120), (25, 120), (-30, -120)):
            before = page.evaluate('scrollY')
            swipe(dx, dy)
            expect(slider).to_have_value('2.5')
            self.assertGreater(abs(page.evaluate('scrollY') - before), 40)  # the page scrolled instead
        # Sideways, the knob goes as far as the finger does, wherever the finger started.
        width = slider.bounding_box()['width'] - 16
        swipe(width / 7 * 2 + 8, 6, at=.2, steps=30)
        self.assertAlmostEqual(float(slider.input_value()), 4.5, delta=.5)
        context.close()
        # A mouse press still goes straight to its place, and the keys still work.
        self.page.goto(self.url)
        slider = self.page.locator('#set-pointsWeight')
        slider.evaluate("input => input.scrollIntoView({ block: 'end' })")
        box = slider.bounding_box()
        self.page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        expect(slider).to_have_value('50')
        self.page.keyboard.press('ArrowRight')
        expect(slider).to_have_value('55')

    def test_settings_copy_and_load_as_json(self):
        self.page.goto(self.url)
        self.slide('pointsPerPp', '4')
        self.page.fill('#settingsName', 'Kinder')
        self.page.click('#copySettings')
        expect(self.page.locator('#shareNote')).to_contain_text('Copied')
        text = self.page.evaluate('navigator.clipboard.readText()')
        self.assertEqual((json.loads(text)['name'], json.loads(text)['settings']['pointsPerPp']), ('Kinder', 4))
        with self.page.expect_download() as download:
            self.page.click('#downloadSettings')
        self.assertEqual(download.value.suggested_filename, 'crosscheck-grading-kinder.json')
        self.page.locator('[data-preset="points"]').click()
        self.page.click('#openImport')
        self.page.fill('#importText', '{}')
        self.page.click('#importSettings')
        expect(self.page.locator('#shareNote')).to_contain_text('not a Crosscheck grading file')
        self.page.fill('#importText', text)
        self.page.click('#importSettings')
        expect(self.page.locator('#set-pointsPerPp')).to_have_value('4')

    def test_your_finished_games_are_graded_and_exact_points_fill_in(self):
        self.page.goto(self.url)
        key = self.page.evaluate("turn => new AnalysisCache().key(turn, 'review')", TURN)
        moves = [option('.RAINS', 'I8', 30, 60), option('.IN', 'I8', 12, 20)]
        review = {'id': 'abc123', 'turns': [TURN], 'stored_analysis': {'turn_analyses': {key: {'moves': moves, 'selected': moves[1]}}}}
        asked = []

        def answer(route):
            path = route.request.url.split('/api/crossplay/')[1]
            asked.append(path)
            game = {'opponent': 'riverbend', 'my_score': 400, 'opponent_score': 300, 'timestamp': 1}
            route.fulfill(json={'status': {'configured': True},
                                'games': {'games': [{**game, 'id': 'abc123', 'status': 'completed'}, {**game, 'id': 'live01', 'status': 'active'}]},
                                'games/abc123/review': review}[path])
        self.page.route('**/api/crossplay/**', answer)
        self.page.evaluate('window.CrossplayAuth.initialize = async () => null; window.CrossplayAuth.accessToken = async () => null')
        self.page.locator('[data-source="mine"]').click()
        row = self.page.locator('.move')
        expect(row).to_have_count(1)
        expect(row).to_contain_text('TIN 12')
        expect(row.locator('.grade')).to_have_text(['Excellent', 'Mistake'])
        self.assertNotIn('games/live01/review', asked)
        row.locator('summary').click()
        expect(row).to_contain_text('≈ 40.0 points − 20 for a tie')
        # The engine is stubbed: only its final margins are new.
        self.page.evaluate("""moves => { QuackleWorkerPool.forBrowser = () => ({ run: async () => ({ moves: moves.map((move, i) => ({ ...move, margin: [30, 18][i] })) }) }); }""", moves)
        self.page.click('#exactPoints')
        expect(row.locator('.grade')).to_have_text(['Excellent', 'Inaccuracy'])
        expect(row).to_contain_text('12.0 points − 6 for a tie')
        expect(self.page.locator('#exactPoints')).to_be_hidden()


if __name__ == '__main__':
    unittest.main()
