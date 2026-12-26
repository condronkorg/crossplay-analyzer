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
        # The track has no width while a game covers it, so measure it anew on every check.
        self.page.wait_for_function("""name => gamesTrack.clientWidth
          && Math.abs(gamesTrack.scrollLeft - (name === 'stats' ? gamesTrack.clientWidth : 0)) < 2""", arg=name)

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
        rating = self.page.locator('.ps-tile', has_text='NYT rating')
        expect(rating.locator('.ps-big')).to_have_text('1235')
        expect(rating.locator('.ps-averages tbody tr').nth(0)).to_contain_text('7-day avg')
        expect(rating.locator('.ps-averages tbody tr').nth(1).locator('td').nth(1)).to_have_text('1251')
        expect(rating.locator('.fun-sub')).to_have_text('current Elo')
        most = self.page.evaluate("Math.round(Math.max(...games.filter(game => game.status === 'completed').map(game => game.opponent_elo)))")
        expect(rating.locator('.ps-averages tbody tr').nth(2)).to_contain_text(f'{most}highest faced')
        # Pace is one of the skill rows, which need an analyzed game.
        self.page.evaluate("""() => {
          const summarize = CrossplayPlayerStats.summarize;
          const stats = summarize(games.filter(game => game.status === 'completed').map(game => ({ game, result: 'win', stats: null })), nytStats);
          byId('statsPage').replaceChildren(...makePlayerStats({ ...stats, analyzed: 1 }));
        }""")
        pace = self.page.locator('.ps-table tr', has_text='Pace')
        expect(pace.locator('td')).to_have_text(['3.5 h', '58 min'])

    def test_games_left_early_show_by_who_left(self):
        self.open_list()
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        tile = self.page.locator('.ps-left')
        expect(tile).to_have_count(0)  # nothing to show until NYT's data says how a game ended
        self.page.evaluate("""() => {
          games.filter(game => game.status === 'completed').forEach((game, i) => { game.left = i ? 'none' : 'opponent'; });
          renderPlayerStats();
        }""")
        expect(tile).to_contain_text('Ghosted or quit')
        expect(tile.locator('tr').nth(0).locator('td').first).to_have_text('0')
        expect(tile.locator('tr').nth(1).locator('td').first).to_have_text('1')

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
        expect(note).to_contain_text('Lost to')
        expect(note.locator('.rating-change')).to_have_class('rating-change change-down')
        graph.focus()
        self.page.keyboard.press('ArrowLeft')
        expect(note).to_contain_text('1250')
        expect(note).to_contain_text('Beat')
        expect(note).to_contain_text('rated 1300')
        # The pick stays when the page redraws as analysis comes in.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        expect(self.page.locator('.ps-rating-note')).to_contain_text('1250')
        box = self.page.locator('.ps-rating-graph').bounding_box()
        self.page.mouse.click(box['x'] + box['width'] - 12, box['y'] + 40)
        expect(self.page.locator('.ps-rating-note')).to_contain_text('1235')

    def test_the_rating_dot_follows_the_finger_along_the_line_and_lands_on_a_game(self):
        self.page.emulate_media(reduced_motion='no-preference')
        self.open_list()
        self.page.evaluate("""() => {
          const game = games.find(game => game.status === 'completed');
          games = [1250, 1300, 1280].map((my_elo, i) => ({ ...game, id: 'rated' + i, timestamp: 1792000000 + i * 90000, my_elo, opponent_elo: 1300 }));
          renderPlayerStats();
        }""")
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        graph = self.page.locator('.ps-rating-graph')
        dot = "() => { const c = document.querySelector('.ps-rating-graph circle'); return [+c.getAttribute('cx'), +c.getAttribute('cy'), +c.getAttribute('r')]; }"
        line = self.page.evaluate("document.querySelector('.ps-rating-graph polyline').getAttribute('points').split(' ').map(p => p.split(',').map(Number))")
        self.assertEqual(self.page.evaluate(dot), [*line[-1], 6])
        graph.scroll_into_view_if_needed()
        box = graph.bounding_box()
        across = lambda at: box['x'] + at / 340 * box['width']
        (x0, y0), (x1, y1) = line[-3], line[-2]
        between = x0 + (x1 - x0) * .7
        # Drawn towards the nearer game: .3 of the way back from it becomes .3 x .6 x .6.
        rests = x1 - (x1 - x0) * .108
        self.page.mouse.move(across(line[-1][0]), box['y'] + 40)
        self.page.mouse.down()
        self.page.mouse.move(across(between), box['y'] + 40, steps=8)
        # Held between two games: the dot waits under the finger, on the line, swollen.
        self.page.wait_for_function(f"at => Math.abs(({dot})()[0] - at) < .5 && ({dot})()[2] > 7.5", arg=rests)
        x, y, _ = self.page.evaluate(dot)
        self.assertAlmostEqual(y, y0 + (y1 - y0) * (x - x0) / (x1 - x0), delta=.1)
        expect(self.page.locator('.ps-rating-note')).to_contain_text('1300')
        self.page.mouse.up()
        self.page.wait_for_function(f"([x, y]) => {{ const d = ({dot})(); return Math.abs(d[0] - x) < .01 && Math.abs(d[1] - y) < .06 && d[2] === 6; }}", arg=[x1, y1])
        self.expect_page('stats')
        self.assertEqual(graph.evaluate("node => [document.activeElement === node, getComputedStyle(node).outlineStyle]"), [True, 'none'])

    def test_skill_and_luck_bars_and_the_open_button_follow_the_picked_game(self):
        self.open_list()
        # Lost by a little more skill, won on luck, and one game not analyzed yet.
        self.page.evaluate("""() => {
          getReviewQueue().pump = () => {};
          const { rate, summarize } = CrossplayPlayerStats, real = games.filter(game => game.status === 'completed');
          let rating = 1250;
          const rated = [[300, 340, 45, 10], [400, 340, 30, 20], [380, 340, null, null]].map(([mine, theirs, lost, lostTheirs], i) => {
            const start_elo = rating, side = lost => ({ turns: 10, rated: 10, lost, points: 0, draws: 0, drawTotal: 0, sweeps: 0, missed: 0, grades: { best: 10, excellent: 0, inaccuracy: 0, mistake: 0, blunder: 0 } });
            rating = rate(rating, 1300, mine > theirs ? 1 : 0, 200);
            const game = { ...real[0], id: i === 1 ? real[0].id : 'rated' + i, opponent: 'rival' + i, timestamp: 1792000000 + i * 90000, my_score: mine, opponent_score: theirs, start_elo, my_elo: rating, opponent_elo: 1300 };
            return { game, result: mine > theirs ? 'win' : 'loss', stats: lost === null ? null : { analyzed: true, word: null, low: null, sides: [side(lost), side(lostTheirs)] } };
          });
          const stats = summarize(rated);
          renderPlayerStats = () => {};
          byId('statsPage').replaceChildren(...makePlayerStats(stats));
        }""")
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        graph, story, button = (self.page.locator(at) for at in ('.ps-rating-graph', '.ps-rating-story .explain > span:first-child', '.ps-rating-open'))
        # Skill above and luck below: the game lost on skill, then the one won on luck despite worse moves.
        self.assertEqual(self.page.locator('.ps-swing').evaluate_all("bars => bars.map(bar => bar.getAttribute('class'))"),
                         ['ps-swing swing-skill', 'ps-swing swing-skill swing-minor', 'ps-swing swing-luck swing-minor', 'ps-swing swing-luck'])
        expect(self.page.locator('.ps-decided-side')).to_have_text(['Skill 1won 0, lost 1', 'Luck 1won 1, lost 0'])
        expect(story).to_have_text('Not fully analyzed yet')
        place = button.bounding_box()
        graph.focus()
        self.page.keyboard.press('ArrowLeft')
        expect(story).to_have_text('Skill \u221210 Luck +60 pp')
        self.page.keyboard.press('ArrowLeft')
        expect(story).to_have_text('Skill \u221235 Luck \u221215 pp')
        self.page.keyboard.press('ArrowLeft')  # where the graph starts, before any game
        expect(button).to_be_disabled()
        expect(story).to_be_hidden()
        self.page.keyboard.press('ArrowRight')
        self.page.keyboard.press('ArrowRight')
        self.assertEqual(button.bounding_box(), place)
        self.page.locator('.ps-rating-story .explain').click()
        expect(self.page.locator('.explain-text').first).to_contain_text('Skill is the win chance')
        self.page.keyboard.press('Escape')
        button.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        self.assertEqual(self.page.evaluate('currentReview.id'), self.page.evaluate("games.find(game => game.status === 'completed').id"))
        self.page.locator('.back-to-games').click()
        self.expect_page('stats')
        expect(button).to_be_focused()

    def test_a_long_name_leaves_room_for_the_result_on_a_games_card(self):
        self.open_list()
        self.page.evaluate("""() => {
          games = [{ ...games.find(game => game.status === 'completed'), opponent: 'a_very_long_player_name_for_a_card' }];
          renderGames();
        }""")
        self.assertTrue(self.page.locator('.game-card').evaluate("card => card.querySelector('.game-result').getBoundingClientRect().right < card.getBoundingClientRect().right"))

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

    def test_a_game_shows_its_total_time_and_each_players_response_time(self):
        self.open_list()
        self.page.evaluate("games = [Object.assign(games.find(game => game.id === 'mockgame01'), { my_turn_time: 21600, opponent_turn_time: 3600 })]")
        self.page.locator('[data-game-id="mockgame01"]').click()
        expect(self.page.locator('.score-head-meta').first).to_contain_text('6 turns · 7.0 h')
        row = self.page.locator('.fun-stats tr', has_text='Response time').first
        # Three turns each; the first one isn't counted in the average.
        expect(row.locator('td')).to_have_text(['3.0 h · 6.0 h', '30 min · 1.0 h'])
        # Share links carry no times.
        self.assertIsNone(self.page.evaluate("(viewingSharedGame = true, gameTimes(currentReview))"))

    def test_games_that_tie_for_a_record_open_from_a_list(self):
        self.open_list()
        self.page.evaluate("""() => {
          getReviewQueue().pump = () => {};
          games.filter(game => game.status === 'completed').forEach((game, i) => Object.assign(game, { my_score: 300 + i, opponent_score: 299 + i }));
          renderPlayerStats();
        }""")
        count = self.page.evaluate("games.filter(game => game.status === 'completed').length")
        self.assertGreater(count, 1)
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        record = self.page.locator('[data-record="close"]')
        links = self.page.locator('.ps-record', has=record).locator('.ps-tie')
        expect(record).to_contain_text(f'By 1in {count} games')
        expect(links).to_have_count(count)
        expect(links.first).to_be_hidden()
        record.click()
        expect(record).to_have_attribute('aria-expanded', 'true')
        # A redraw as analysis comes in keeps the list open.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        expect(links.last).to_be_visible()
        links.last.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        self.page.locator('.back-to-games').click()
        self.expect_page('stats')
        expect(links.last).to_be_focused()
        record.click()
        expect(links.last).to_be_hidden()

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
