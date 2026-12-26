"""Stats, the page beside the games list. The sums have node tests in test_player_stats.js."""
import unittest

from playwright.sync_api import expect

import test_layouts_browser as layouts
import test_review_browser as review_browser


class PlayerStatsBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    swipe = layouts.ReviewLayoutsTest.swipe
    review_layout = 'auto'

    def open_list(self, size=layouts.PHONE):
        self.page.set_viewport_size(size)
        self.connect()
        expect(self.page.locator('.game-card').first).to_be_visible()

    def expect_page(self, name):
        for tab in ('games', 'stats'):
            expect(self.page.locator('#%sTab' % tab)).to_have_attribute('aria-selected', 'true' if tab == name else 'false')
        left = self.page.evaluate('gamesTrack.clientWidth') if name == 'stats' else 0
        self.page.wait_for_function('left => Math.abs(gamesTrack.scrollLeft - left) < 2', arg=left)

    def test_tabs_appear_only_with_finished_games(self):
        expect(self.page.locator('#gamesTabs')).to_be_hidden()
        self.open_list()
        expect(self.page.locator('#gamesTabs')).to_be_visible()
        self.expect_page('games')

    def test_swiping_the_list_sideways_shows_the_stats_and_back(self):
        self.open_list()
        y = self.page.locator('.game-card').first.bounding_box()['y'] + 20
        self.swipe((350, y), (40, y))
        self.expect_page('stats')
        expect(self.page.locator('.ps-hero')).to_contain_text('Won–lost')
        self.swipe((40, y), (350, y))
        self.expect_page('games')

    def test_rating_and_pace_show_beside_the_record(self):
        self.open_list()
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        rating, pace = (self.page.locator('.ps-tile', has_text=name) for name in ('NYT rating', 'Pace'))
        expect(rating.locator('.ps-big')).to_have_text('1235')
        expect(rating.locator('.fun-sub')).to_have_text('opponents 1251')
        expect(pace.locator('.ps-big')).to_have_text('3.5 h')
        expect(pace.locator('.fun-sub')).to_have_text('per turn opponents 58 min')

    def test_the_rating_graph_reads_out_the_game_you_pick(self):
        self.open_list()
        self.page.evaluate("""() => {
          const [first, second] = games.filter(game => game.status === 'completed');
          Object.assign(first, { timestamp: 1792000000, my_elo: 1250.2, opponent_elo: 1300.4, my_score: 400, opponent_score: 350 });
          Object.assign(second, { timestamp: 1792400000, my_elo: 1234.6, opponent_elo: 1310.7, my_score: 340, opponent_score: 350 });
          renderPlayerStats();
        }""")
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        graph, note = self.page.locator('.ps-rating-graph'), self.page.locator('.ps-rating-note')
        expect(note).to_contain_text('1235')
        expect(note).to_contain_text('lost to')
        expect(note.locator('.rating-change')).to_have_class('rating-change change-down')
        graph.focus()
        self.page.keyboard.press('ArrowLeft')
        expect(note).to_contain_text('1250')
        expect(note).to_contain_text('beat')
        expect(note).to_contain_text('rated 1300')
        # The pick stays when the page redraws as analysis comes in.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        expect(self.page.locator('.ps-rating-note')).to_contain_text('1250')
        box = self.page.locator('.ps-rating-graph').bounding_box()
        self.page.mouse.click(box['x'] + box['width'] - 12, box['y'] + 40)
        expect(self.page.locator('.ps-rating-note')).to_contain_text('1235')

    def test_a_game_shows_both_ratings_and_the_change(self):
        self.open_list()
        self.page.evaluate("""() => {
          const game = games.find(game => game.id === 'mockgame01');
          // A first game, won from 1250 against 1290: 200 x (1 - 0.443) = +111.
          games = [Object.assign(game, { start_elo: 1250, my_elo: CrossplayPlayerStats.rate(1250, 1290, 1, 200), opponent_elo: 1290 })];
        }""")
        self.page.locator('[data-game-id="mockgame01"]').click()
        head = self.page.locator('.score-head').first
        expect(head.locator('.player-theirs .score-elo')).to_have_text('Elo 1290')
        expect(head.locator('.player-mine .score-elo')).to_have_text('Elo 1250 +111')
        expect(head.locator('.player-mine .rating-change')).to_have_class('rating-change change-up')

    def test_a_record_opens_its_game_at_the_play_and_back_returns_to_the_stats(self):
        self.open_list()
        # The shared setUp turns background analysis off; load the games without running the engine.
        self.page.evaluate('getReviewQueue().pump = () => {}')
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        record = self.page.locator('[data-record="word"]')
        expect(record).to_be_visible()
        turn = self.page.evaluate('JSON.parse(playerStatsShown).best.word.index')
        record.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        self.page.wait_for_function('turn => currentReview && currentTurnIndex === turn && CrossplayLayouts.tab === "move"', arg=turn)
        self.page.locator('.back-to-games').click()
        self.expect_page('stats')
        expect(record).to_be_focused()

    def test_browser_back_from_a_game_shows_the_page_its_tab_says(self):
        self.go_back_from_a_record(layouts.PHONE)

    def test_browser_back_on_a_desktop_shows_the_page_its_tab_says(self):
        self.go_back_from_a_record(layouts.DESKTOP)

    def go_back_from_a_record(self, size):
        self.open_list(size)
        self.page.evaluate('getReviewQueue().pump = () => {}')
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        self.page.locator('[data-record="word"]').click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        self.page.go_back()  # reloads the games screen
        expect(self.page.locator('.ps-hero')).to_be_visible()
        self.expect_page('stats')
        self.page.locator('#gamesTab').click()
        self.expect_page('games')

    def test_a_record_tapped_before_the_swipe_settles_still_leads_back_to_the_stats(self):
        self.open_list()
        self.page.evaluate('getReviewQueue().pump = () => {}')
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        self.page.locator('#gamesTab').click()
        self.expect_page('games')
        self.page.evaluate('''() => {
          gamesTrack.scrollTo({left: gamesTrack.clientWidth, behavior: 'instant'});
          gamesTrack.dispatchEvent(new Event('scroll'));
          document.querySelector('[data-record="word"]').click();
        }''')
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        review_browser.settle_screen(self.page)
        self.page.locator('.back-to-games').click()
        self.expect_page('stats')

    def test_nothing_overflows_on_a_narrow_phone_or_a_desktop(self):
        self.open_list({'width': 360, 'height': 740})
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        for size in ({'width': 360, 'height': 740}, layouts.DESKTOP):
            self.page.set_viewport_size(size)
            self.expect_page('stats')
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
            self.assertLessEqual(self.page.evaluate('statsPage.scrollWidth - statsPage.clientWidth'), 0)


if __name__ == '__main__':
    unittest.main()
