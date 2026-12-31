"""Checks for the V3 review features: crowns, skins, All options grade dots, Highlights and the HIARNETS egg.

Runs the phone layout with the synthetic Demo Cedar game. The rules themselves have node tests in
test_review_stats.js; these check that the page shows them.
"""
import datetime
import re
import unittest

from PIL import Image
from playwright.sync_api import expect

import test_layouts_browser as layouts
import test_review_browser as review_browser


class V3FeaturesBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    use_saved_analysis = review_browser.ReviewBrowserTest.use_saved_analysis
    open_game = layouts.ReviewLayoutsTest.open_game
    review_layout = 'auto'

    def set_options(self, turn_index, moves):
        """Give one turn a finished set of analyzed options and redraw."""
        self.page.evaluate('''([index, moves]) => {
          const turn = currentReview.turns[index];
          positionCache.results[positionCache.key(turn, 'review')] = {simulated: true, iterationsCompleted: 277, moves};
          selectTurn(index); renderReview();
        }''', [turn_index, moves])

    def test_the_winner_wears_the_crown_on_the_summary_and_the_board(self):
        self.use_saved_analysis()
        self.open_game()
        summary = self.page.locator('.reel-page[data-page="summary"]')
        expect(summary.locator('.score-crown')).to_have_count(1)
        expect(summary.locator('.score-side.player-mine.player-winner .score-crown')).to_have_count(1)
        expect(summary.locator('.score-side.player-theirs .score-crown')).to_have_count(0)
        board = self.page.locator('.reel-page[data-page="board"]')
        expect(board.locator('.rack-crown')).to_have_count(1)
        expect(board.locator('.board-rack.rack-mine .rack-crown')).to_have_count(1)

    def assert_crowns(self, mine, theirs):
        summary = self.page.locator('.reel-page[data-page="summary"]')
        expect(summary.locator('.score-side.player-mine .score-crown')).to_have_count(mine)
        expect(summary.locator('.score-side.player-theirs .score-crown')).to_have_count(theirs)

    def test_the_crown_goes_to_the_opponent_after_a_loss(self):
        self.use_saved_analysis(my_score=10, opponent_score=20)
        self.open_game()
        self.assert_crowns(0, 1)

    def test_nobody_wears_the_crown_after_a_tie(self):
        self.use_saved_analysis(my_score=14, opponent_score=14)
        self.open_game()
        self.assert_crowns(0, 0)

    def test_every_skin_and_mode_colors_the_page_and_the_crown(self):
        self.use_saved_analysis()
        self.open_game()
        skins = self.page.evaluate('CrossplaySkins.list')
        self.assertIn('classic', skins)
        self.assertIn('deluxe', skins)
        crown = self.page.locator('.reel-page[data-page="summary"] .score-crown')
        looks = {}
        for theme in ('light', 'dark'):
            for skin in skins:
                self.page.evaluate('([skin, theme]) => { CrossplaySkins.set(skin); CrossplaySkins.setTheme(theme); }', [skin, theme])
                expect(self.page.locator('html')).to_have_attribute('data-skin', skin)
                expect(self.page.locator('html')).to_have_attribute('data-theme', theme)
                looks[skin, theme] = self.page.evaluate('''crown => {
                  const css = getComputedStyle(document.body);
                  return {paper: getComputedStyle(document.body).backgroundColor, crownVar: css.getPropertyValue('--crown').trim(),
                          crown: getComputedStyle(crown).backgroundImage};
                }''', crown.element_handle())
        for theme in ('light', 'dark'):
            papers = [looks[skin, theme]['paper'] for skin in skins]
            self.assertEqual(len(set(papers)), len(skins), 'Each %s skin has its own page color: %s' % (theme, papers))
            crowns = [looks[skin, theme]['crownVar'] for skin in skins]
            self.assertEqual(len(set(crowns)), len(skins), 'Each %s skin has its own crown color: %s' % (theme, crowns))
        for key, look in looks.items():
            self.assertTrue(look['crownVar'], 'Skin %s sets --crown' % (key,))
        # The crown is painted with a gradient in the skin's crown color, so it changes with the skin.
        self.assertNotEqual(looks['sage', 'light']['crown'], looks['deluxe', 'light']['crown'])
        self.assertIn('gradient', looks['deluxe', 'dark']['crown'])
        self.page.evaluate("CrossplaySkins.set('sage'); CrossplaySkins.setTheme('light')")

    def reload_on(self, year, month, day):
        self.page.clock.set_fixed_time(datetime.datetime(year, month, day, 12))
        self.page.reload()
        return self.page.locator('#entry .skin-menu')

    def saved(self, key):
        return self.page.evaluate('key => localStorage.getItem("crossplay." + key)', key)

    def test_the_holiday_skin_is_offered_only_in_december(self):
        html = self.page.locator('html')
        holiday = '[data-skin-choice="holiday"]'
        for year, month, day, count in [(2026, 11, 30, 0), (2026, 12, 1, 1), (2026, 12, 31, 1), (2027, 1, 1, 0)]:
            menu = self.reload_on(year, month, day)
            expect(menu).to_have_count(1)
            expect(menu.locator(holiday)).to_have_count(count)
        # Someone still on it when the season ends goes back to the skin they had before.
        menu = self.reload_on(2026, 12, 20)
        self.page.evaluate("CrossplaySkins.set('wood')")
        menu.locator('summary').click()
        menu.locator(holiday).click()
        expect(html).to_have_attribute('data-skin', 'holiday')
        self.reload_on(2026, 12, 31)
        expect(html).to_have_attribute('data-skin', 'holiday')
        self.reload_on(2027, 1, 1)
        expect(html).to_have_attribute('data-skin', 'wood')
        self.assertEqual(self.saved('skin'), 'wood')
        # Without an earlier skin it goes back to the default.
        self.page.evaluate("localStorage.clear(); localStorage.setItem('crossplay.skin', 'holiday')")
        self.reload_on(2027, 1, 1)
        expect(html).to_have_attribute('data-skin', 'sage')
        # The preview address works all year and saves nothing.
        self.page.goto(self.page.url.split('?')[0] + '?skin=holiday')
        expect(html).to_have_attribute('data-skin', 'holiday')
        expect(self.page.locator('.masthead .skin-menu').locator(holiday)).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.saved('skin'), 'sage')

    def test_the_fourth_of_july_skin_is_offered_from_mid_june_to_mid_july(self):
        fourth = '[data-skin-choice="fourth"]'
        for month, day, count in [(6, 14, 0), (6, 15, 1), (7, 15, 1), (7, 16, 0)]:
            expect(self.reload_on(2027, month, day).locator(fourth)).to_have_count(count)
        # Someone still on it when the season ends goes back to the skin they had before.
        menu = self.reload_on(2027, 7, 4)
        self.page.evaluate("CrossplaySkins.set('deluxe')")
        menu.locator('summary').click()
        menu.locator(fourth).click()
        expect(self.page.locator('html')).to_have_attribute('data-skin', 'fourth')
        self.reload_on(2027, 7, 16)
        expect(self.page.locator('html')).to_have_attribute('data-skin', 'deluxe')

    def test_the_other_seasonal_skins_are_offered_only_on_their_dates(self):
        seasons = {'newyear': [(12, 30, 0), (12, 31, 1), (1, 1, 1), (1, 7, 1), (1, 8, 0)],
                   'valentine': [(1, 31, 0), (2, 1, 1), (2, 14, 1), (2, 15, 0)],
                   'stpatrick': [(3, 9, 0), (3, 10, 1), (3, 17, 1), (3, 18, 0)],
                   'halloween': [(9, 30, 0), (10, 1, 1), (10, 31, 1), (11, 1, 0)]}
        for skin, days in seasons.items():
            for month, day, count in days:
                with self.subTest(skin=skin, month=month, day=day):
                    expect(self.reload_on(2027, month, day).locator(f'[data-skin-choice="{skin}"]')).to_have_count(count)

    def test_a_page_left_open_overnight_offers_the_new_season(self):
        menu, newyear = self.reload_on(2026, 12, 30), '[data-skin-choice="newyear"]'
        menu.locator('summary').click()
        menu.locator('summary').click()
        expect(menu).not_to_have_class(re.compile(r'\bhas-new-skin\b'))
        self.page.clock.set_fixed_time(datetime.datetime(2026, 12, 31, 9))
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(menu).to_have_class(re.compile(r'\bhas-new-skin\b'))
        menu.locator('summary').click()
        expect(menu.locator(newyear)).to_contain_text('New')
        menu.locator(newyear).click()
        expect(self.page.locator('html')).to_have_attribute('data-skin', 'newyear')

    def test_new_years_runs_over_midnight_as_one_season(self):
        html, dotted = self.page.locator('html'), re.compile(r'\bhas-new-skin\b')
        holiday, newyear = '[data-skin-choice="holiday"]', '[data-skin-choice="newyear"]'
        self.reload_on(2026, 12, 20)
        self.page.evaluate("CrossplaySkins.set('wood')")
        self.page.evaluate("CrossplaySkins.set('holiday')")
        # The score box shows the year being welcomed on both sides of midnight.
        year = lambda: self.page.evaluate("document.documentElement.style.getPropertyValue('--new-year')")
        # Both are offered on December 31, and New Year's arrives with a dot without changing the skin in use.
        menu = self.reload_on(2026, 12, 31)
        expect(menu).to_have_class(dotted)
        self.assertEqual(year(), '"2027"')
        expect(html).to_have_attribute('data-skin', 'holiday')
        menu.locator('summary').click()
        expect(menu.locator(holiday)).to_be_visible()
        expect(menu.locator(newyear)).to_be_visible()
        # At midnight Holiday gives way to the skin before it, and the dot stays cleared.
        menu = self.reload_on(2027, 1, 1)
        expect(html).to_have_attribute('data-skin', 'wood')
        self.assertEqual(year(), '"2027"')
        expect(menu).not_to_have_class(dotted)
        # Going from Holiday to New Year's still remembers the everyday skin; next December 31 the dot is back.
        self.reload_on(2027, 12, 31)
        self.page.evaluate("CrossplaySkins.set('holiday')")
        self.page.evaluate("CrossplaySkins.set('newyear')")
        self.reload_on(2028, 1, 7)
        expect(html).to_have_attribute('data-skin', 'newyear')
        self.reload_on(2028, 1, 8)
        expect(html).to_have_attribute('data-skin', 'wood')
        expect(self.reload_on(2028, 12, 31)).to_have_class(dotted)

    def test_a_dot_marks_a_seasonal_skin_until_the_menu_is_opened(self):
        dotted = re.compile(r'\bhas-new-skin\b')
        menu = self.reload_on(2026, 11, 30)
        expect(menu).not_to_have_class(dotted)
        menu = self.reload_on(2026, 12, 1)
        summary, tag = menu.locator('summary'), menu.locator('.skin-new')
        expect(menu).to_have_class(dotted)
        expect(summary).to_have_attribute('aria-label', 'Colors and dark mode: new look available')
        # Opening the menu clears the dot; the tag stays readable until it closes.
        summary.click()
        expect(tag).to_be_visible()
        expect(menu).not_to_have_class(dotted)
        summary.click()
        summary.click()
        expect(menu.locator('[data-skin-choice="holiday"]')).to_be_visible()
        expect(tag).to_be_hidden()
        expect(self.reload_on(2026, 12, 2)).not_to_have_class(dotted)
        # It comes back with the next season.
        expect(self.reload_on(2027, 12, 1)).to_have_class(dotted)

    def test_all_options_show_the_grade_each_option_would_earn(self):
        self.use_saved_analysis()
        self.open_game()
        self.set_options(2, [
            {'action': 'place', 'position': '8G', 'tiles': '...s', 'score': 6, 'win': .62, 'equity': 3},
            {'action': 'place', 'position': '8F', 'tiles': 's...', 'score': 6, 'win': .62, 'equity': 3},
            {'action': 'place', 'position': 'H8', 'tiles': '.T', 'score': 4, 'win': .605, 'equity': 1},
            {'action': 'place', 'position': 'I8', 'tiles': 'A', 'score': 2, 'win': .58, 'equity': 0},
            {'action': 'pass', 'position': '', 'tiles': '', 'score': 0, 'win': .55},
            {'action': 'exchange', 'position': '', 'tiles': 'E', 'score': 0, 'win': .40},
        ])
        dots = self.page.locator('.moves-table tbody tr .option-dot')
        expect(dots).to_have_count(6)
        # Two options tie the top one on every key, so both are Best.
        self.assertEqual([dots.nth(i).get_attribute('title') for i in range(6)],
                         ['Best', 'Best', 'Excellent', 'Inaccuracy', 'Mistake', 'Blunder'])
        expect(dots.first).to_have_class(re.compile(r'\bgrade-top\b'))
        expect(dots.nth(2)).not_to_have_class(re.compile(r'\bgrade-top\b'))
        # The dots take the mover's shape: turn 3 is yours, so circles.
        expect(dots.first).not_to_have_class(re.compile(r'\btheirs\b'))

    def test_hiarnets_is_the_second_option_whenever_hairnets_is_listed(self):
        self.use_saved_analysis()
        self.open_game()
        self.set_options(2, [
            {'action': 'place', 'position': '8G', 'tiles': '...s', 'score': 6, 'win': .62},
            {'action': 'place', 'position': '8F', 'tiles': 's...', 'score': 5, 'win': .43},
            {'action': 'place', 'position': 'A1', 'tiles': 'HAIRNETS', 'word': 'HAIRNETS', 'score': 70, 'win': .41},
        ])
        rows = self.page.locator('.moves-table tbody tr')
        expect(rows).to_have_count(4)
        expect(rows.nth(1)).to_contain_text('HIARNETS')
        expect(rows.nth(3)).to_contain_text('HAIRNETS')

    def test_game_image_download_contains_the_same_snapshot_as_the_preview(self):
        self.use_saved_analysis()
        self.open_game()
        summary = self.page.locator('.summary-panel')
        expect(summary.get_by_role('region', name='Takeaway')).to_have_count(0)
        summary.get_by_role('button', name='Share image').click()
        image = self.page.get_by_role('dialog', name='Share game image')
        preview = image.get_by_role('img', name='Game summary image')
        expect(preview).to_be_visible()
        preview_bytes = preview.evaluate('async img => Array.from(new Uint8Array(await (await fetch(img.src)).arrayBuffer()))')

        with self.page.expect_download() as download:
            image.get_by_role('link', name='Download PNG').click()
        self.assertEqual(download.value.suggested_filename, 'crossplay-game.png')
        self.assertEqual(download.value.path().read_bytes(), bytes(preview_bytes))
        with Image.open(download.value.path()) as png:
            self.assertEqual(png.format, 'PNG')
            self.assertGreaterEqual(png.width, 1200)
            self.assertGreaterEqual(png.height, 1000)
            self.assertGreater(len(png.getcolors(20_000)), 100)
        self.page.keyboard.press('Escape')
        expect(image).to_have_count(0)
        expect(summary.get_by_role('button', name='Share image')).to_be_focused()

    def test_game_image_can_be_shared_as_a_png_file(self):
        self.use_saved_analysis()
        self.open_game(layouts.DESKTOP)
        self.page.evaluate("""() => {
          const isPNG = data => data.files.length === 1 && data.files[0].type === 'image/png';
          Object.defineProperty(navigator, 'canShare', {value: isPNG});
          Object.defineProperty(navigator, 'share', {value: async data => {
            window.sharedPng = isPNG(data) && Array.from(
              new Uint8Array(await data.files[0].arrayBuffer()).slice(0, 8));
          }});
          document.querySelector('.reel-pane').scrollTop =
            document.querySelector('.reel-page[data-page="game"]').offsetTop;
        }""")
        self.page.get_by_role('button', name='Share image').click()
        image = self.page.get_by_role('dialog', name='Share game image')
        image.get_by_role('button', name='Share PNG').click()
        self.page.wait_for_function('window.sharedPng')
        self.assertEqual(self.page.evaluate('window.sharedPng'), [137, 80, 78, 71, 13, 10, 26, 10])

    def test_the_opponents_name_can_be_left_off_the_game_image(self):
        self.use_saved_analysis()
        self.open_game()
        # Every text the image draws, so the name can be checked for without reading pixels.
        self.page.evaluate('''() => {
          const draw = CanvasRenderingContext2D.prototype.fillText;
          window.drawn = [];
          CanvasRenderingContext2D.prototype.fillText = function (text, ...rest) { drawn.push(text); return draw.call(this, text, ...rest); };
        }''')
        name, mine = self.page.evaluate('[currentReview.opponent, currentReview.my_name || "Player"]')
        read = 'async src => Array.from(new Uint8Array(await (await fetch(src)).arrayBuffer()))'

        def drawn():
            return self.page.evaluate('drawn.splice(0).join("|")')

        self.page.get_by_role('button', name='Share image').click()
        image = self.page.get_by_role('dialog', name='Share game image')
        preview = image.get_by_role('img', name='Game summary image')
        hide = image.get_by_role('checkbox', name='Hide opponent’s name')
        expect(hide).not_to_be_checked()
        self.assertIn(name, drawn())
        shown = preview.get_attribute('src')

        # The actions are off from the tap until the new image is there.
        self.assertTrue(hide.evaluate('box => { box.click(); return document.querySelector(".game-image-actions").inert; }'))
        expect(preview).not_to_have_attribute('src', shown)
        self.assertFalse(image.locator('.game-image-actions').evaluate('node => node.inert'))
        text = drawn()
        self.assertNotIn(name, text)
        self.assertIn('Opponent', text)
        self.assertIn(mine, text)
        with self.page.expect_download() as download:
            image.get_by_role('link', name='Download PNG').click()
        self.assertEqual(download.value.path().read_bytes(), bytes(self.page.evaluate(read, preview.get_attribute('src'))))

        # The choice is kept for the next image, also after a reload.
        self.page.keyboard.press('Escape')
        self.page.get_by_role('button', name='Share image').click()
        expect(hide).to_be_checked()
        self.assertNotIn(name, drawn())
        self.assertEqual(self.page.evaluate('localStorage.getItem("crossplay.hideOpponentInImage")'), 'true')
        hide.uncheck()
        self.page.wait_for_function('name => drawn.join("|").includes(name)', arg=name)

    def test_highlights_name_the_rarest_word_and_the_most_strategic_play(self):
        self.use_saved_analysis()
        self.open_game()
        fun = self.page.locator('.reel-page[data-page="fun"] .fun-panel')
        strategic = fun.locator('.fun-feature').filter(has_text='Most strategic play')
        expect(strategic).to_contain_text('None this game')
        rare = fun.locator('.fun-feature').filter(has_text='Rarest word played')
        # Two- and three-letter words never count, so the four-letter SCAT is the rarest word.
        expect(rare.locator('.fun-word')).to_have_text('SCAT')
        expect(rare).to_contain_text('turn 3, You')
        # Turn 3's Best option keeps 10 pp of win chance by scoring 20 fewer points than the top scorer.
        self.set_options(2, [
            {'action': 'place', 'position': '8G', 'tiles': '...s', 'score': 6, 'win': .70},
            {'action': 'place', 'position': '8F', 'tiles': 's...', 'score': 26, 'win': .60},
        ])
        expect(strategic).to_contain_text('+10.0 pp for 20 fewer pts')
        expect(strategic).to_contain_text('t3, You')


if __name__ == '__main__':
    unittest.main()
