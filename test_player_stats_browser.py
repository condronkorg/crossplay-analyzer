"""Stats, the page beside the games list. The sums have node tests in test_player_stats.js."""
import re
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
        expect(pace.locator('td')).to_have_text(['3.5 h', '1.5 h'])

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

    def test_performance_over_time_switches_measure_and_average_and_keeps_the_picked_game(self):
        self.open_list()
        self.page.locator('#statsTab').click()
        self.expect_page('stats')
        self.page.evaluate("""() => {
          const game = games.find(game => game.status === 'completed');
          const list = Array.from({ length: 12 }, (_, i) => ({ game: { ...game, id: 'played' + i, opponent: 'Rival' + i, timestamp: 1792000000 + i * 90000 },
            result: i % 2 ? 'win' : 'loss', rated: 10, lost: i < 7 ? 40 : 20, good: i < 7 ? 5 : 8, points: 250, turns: 10 }));
          const card = document.createElement('div');
          card.id = 'progressCard';
          card.style.cssText = 'position: fixed; inset: 0 auto auto 0; z-index: 99; width: 360px; background: #fff';
          card.append(makeProgress(list));
          document.body.prepend(card);
        }""")
        card = self.page.locator('#progressCard')
        graph, note, tiles = card.locator('.ps-progress-graph'), card.locator('.ps-progress-note'), card.locator('.ps-progress-tiles')
        expect(card.locator('.ps-game-mark')).to_have_count(12)
        expect(note).to_contain_text('−2.0 pp per move')
        expect(tiles).to_contain_text('2.0 better')
        expect(tiles.locator('.change-up')).to_have_count(1)
        graph.focus()
        for _ in range(8):
            self.page.keyboard.press('ArrowLeft')
        expect(note).to_contain_text('Beat Rival3')
        expect(note).to_contain_text('4-game average −4.0')
        card.get_by_role('button', name='Best moves').click()
        expect(note).to_contain_text('50% Best or Excellent')
        expect(note).to_contain_text('Beat Rival3')
        expect(tiles).to_contain_text('30 pp better')
        card.get_by_role('button', name='Points', exact=True).click()
        expect(tiles).to_contain_text('same')
        expect(card.locator('.ps-progress-axis')).to_have_count(1)
        # Twelve games are too few for an average of ten with others left to compare to.
        expect(card.get_by_role('group', name='Games in the rolling average')).to_have_count(0)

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
        graph.focus()
        place = button.bounding_box()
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
        links = self.page.locator('.pick-sheet .ps-tie')
        expect(record).to_contain_text(f'By 1in {count} games')
        record.click()
        expect(links).to_have_count(count)
        # A redraw as analysis comes in keeps the list open.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        expect(links.last).to_be_visible()
        links.last.click()
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        expect(links).to_have_count(0)
        self.page.locator('.back-to-games').click()
        self.expect_page('stats')
        expect(record).to_be_focused()

    def test_combined_scores_and_game_times_are_records(self):
        self.open_full_stats()
        self.page.evaluate("""() => {
          games.forEach((game, i) => { game.my_turn_time = 3600 * (i + 1); });
          playerStatsShown = '';
          renderPlayerStats();
        }""")
        # The first game was left early, so it can't be the fastest or the lowest.
        for key, text in (('highest', '854ptsAsh'), ('lowest', '781ptsBirch'), ('fastest', '3.0 hBirch'), ('slowest', '7.0 hBirch')):
            expect(self.page.locator(f'[data-record="{key}"]')).to_contain_text(text)

    def test_most_and_fewest_moves_are_records(self):
        self.open_full_stats()
        self.page.evaluate("""() => {
          games.forEach((game, i) => { game.turn_count = [5, 31, 24, 27, 22, 22][i]; });
          playerStatsShown = '';
          renderPlayerStats();
        }""")
        # The first game was left early, so it can't have the fewest; two others tie for it.
        for key, text in (('longest', 'Most moves31Birch'), ('shortest', 'Fewest moves22in 2 games')):
            expect(self.page.locator('.ps-record', has=self.page.locator(f'[data-record="{key}"]'))).to_contain_text(text)

    def test_blunder_free_games_are_counted_and_listed(self):
        self.open_full_stats()
        record = self.page.locator('[data-record="clean"]')
        expect(record).to_contain_text('0of 6 games')
        expect(record).to_be_disabled()
        self.page.evaluate("""() => {
          const real = gameStatsFor;
          gameStatsFor = game => { const stats = real(game); if (['Ash', 'Cedar'].includes(game.opponent)) stats.sides[0].grades.blunder = 0; return stats; };
          renderPlayerStats();
        }""")
        expect(record).to_contain_text('4of 6 games')
        self.page.evaluate("document.querySelector('[data-record=\"clean\"]').click()")
        expect(self.page.locator('.pick-sheet')).to_contain_text('Blunder-free games · 4')
        expect(self.page.locator('.pick-sheet .ps-tie')).to_have_count(4)

    CARDS = ['Summary', 'Rating', 'Skill', 'Performance over time', 'Points per move', 'Where you lose', 'Opponents', 'Records']

    def open_full_stats(self, size=layouts.PHONE):
        """Stats with every card, from three opponents and made-up grades."""
        self.open_list(size)
        self.page.evaluate("""() => {
          getReviewQueue().pump = () => {};
          const real = games.find(game => game.status === 'completed'), names = ['Ash', 'Birch', 'Ash', 'Cedar', 'Ash', 'Birch'];
          games = names.map((opponent, i) => ({ ...real, id: 'made' + i, opponent, left: i ? 'none' : 'opponent', timestamp: 1792000000 + i * 90000, my_score: 400 + i, opponent_score: i % 2 ? 380 : 410 + i * 10,
            start_elo: 1250, my_elo: 1250, opponent_elo: 1300, my_turn_time: 7200, opponent_turn_time: 3600 }));
          const side = lost => ({ turns: 10, points: 350, rated: 10, lost, drawTotal: 1, draws: 9, sweeps: 1, missed: 0, grades: { best: 5, excellent: 2, inaccuracy: 1, mistake: 1, blunder: 1 } });
          const stage = () => Object.fromEntries(['opening', 'middle', 'late', 'empty'].map(name => [name, { moves: 6, lost: 9, left: 4, leftMoves: 2 }]));
          const cause = value => ({ moves: 3, lost: value, worst: { value, index: 0, played: 'CAT', best: 'CATER' } });
          const stages = ['opening', 'middle', 'late', 'empty'], scores = [12, 0, 25, 31, 18, 95, 22, 40, 16, 27].flatMap((score, i) => [
            { mine: true, score, sweep: score === 95, best: { score: score + 5, sweep: score === 95 }, stage: stages[i % 4] }, { mine: false, score: score + 2, sweep: false, best: null, stage: stages[i % 4] }]);
          gameStatsFor = game => ({ analyzed: true, scores, word: { word: 'QUARTZ', score: 90, index: 1 }, low: { value: 20, index: 1 }, sides: [side(30), side(25)], stages: [stage(), stage()],
            causes: { sweep: cause(9), score: cause(12), position: cause(3), similar: cause(6) } });
          loadGamesForStats = () => {};
          renderGames();
        }""")
        self.page.locator('#statsTab').click()
        self.expect_page('stats')

    def expect_card(self, index):
        expect(self.page.locator('#statsDots button').nth(index)).to_have_attribute('aria-current', 'true')
        self.page.wait_for_function("""index => {
          const card = statsCards()[index].getBoundingClientRect(), page = statsPage.getBoundingClientRect();
          return Math.abs(card.top - page.top) < 2;
        }""", arg=index)

    def test_stats_cards_come_one_at_a_time_with_a_swipe_up(self):
        self.open_full_stats()
        self.assertEqual(self.page.evaluate('statsCards().map(card => card.dataset.title)'), self.CARDS)
        self.expect_card(0)
        x = 200
        for index in (1, 2):
            self.swipe((x, 740), (x, 260))
            self.expect_card(index)
        self.swipe((x, 300), (x, 780))
        self.expect_card(1)
        self.expect_page('stats')

    def test_a_dot_goes_straight_to_its_card_and_the_gaps_stay_even(self):
        self.page.emulate_media(reduced_motion='no-preference')
        self.open_full_stats()
        for index, name in ((6, 'Opponents'), (1, 'Rating'), (7, 'Records'), (0, 'Summary')):
            self.page.locator('#statsDots').get_by_role('button', name=name, exact=True).click()
            self.expect_card(index)
            gaps = self.page.evaluate("""() => { const dots = [...document.querySelectorAll('#statsDots rect')].map(dot => [+dot.getAttribute('x'), +dot.getAttribute('width')]);
              return dots.slice(1).map(([x], i) => +(x - dots[i][0] - dots[i][1]).toFixed(1)); }""")
            self.assertEqual(gaps, [11] * (len(self.CARDS) - 1), name)

    def test_every_stats_card_fits_a_phone_screen(self):
        self.open_full_stats()
        for size in (layouts.PHONE, {'width': 390, 'height': 760}, {'width': 360, 'height': 700}):
            self.page.set_viewport_size(size)
            for opponent in (None, 'Ash'):
                self.page.evaluate('opponent => setGamesView({ opponent })', opponent)
                self.page.wait_for_timeout(200)
                over = self.page.evaluate("statsCards().filter(card => card.offsetHeight > statsPage.clientHeight + 1).map(card => card.dataset.title + ' ' + card.offsetHeight + '/' + statsPage.clientHeight)")
                self.assertEqual(over, [], (size, opponent))

    def test_points_per_move_compares_players_results_and_stages(self):
        self.open_full_stats()
        self.page.locator('#statsDots').get_by_role('button', name='Points per move', exact=True).click()
        self.expect_card(self.CARDS.index('Points per move'))
        chart = self.page.locator('.ps-box-chart')
        names = self.page.locator('.ps-box-pane.shown .ps-box-label b')
        expect(names).to_have_text(['You', 'Opponents', 'Best option'])
        you = self.page.locator('.ps-box-pane.shown .ps-box-row').first
        expect(you.locator('.ps-box-numbers > b')).to_have_text(['28.6', '23.5', '24.6'])
        expect(you).to_have_attribute('aria-label', re.compile('middle half 16–31, from 0 to 95, 60 moves'))
        # A cloud, and a drop for every move with the sweeps marked.
        self.assertGreater(you.locator('.ps-cloud').bounding_box()['height'], 20)
        drops = you.locator('.ps-drops').evaluate("node => ['path', '.ps-drop-sweep'].map(cls => [...node.querySelectorAll(cls)].reduce((sum, path) => sum + path.getAttribute('d').split('M').length - 1, 0))")
        self.assertEqual(drops, [60, 6])
        # The bars under the chart split the same rows; a sweep counts only as a sweep.
        bars = self.page.locator('.ps-shares .ps-box-pane.shown .ps-share-row')
        expect(bars.first).to_have_attribute('aria-label', 'You: Under 15 20%, 15–39 60%, 40+ 10%, Sweep 10%')
        expect(bars.first.locator('.ps-share-bar i')).to_have_text(['20%', '60%', '10%', ''])
        expect(bars.first.locator('b')).to_have_text('10%')
        size = chart.bounding_box()
        choice = self.page.get_by_role('group', name='Compare points per move by')
        for name, rows in (('Won / lost', ['When you won', 'When you lost']), ('Stage', ['Opening', 'Middle game', 'Late game', 'Endgame'])):
            choice.get_by_role('button', name=name).click()
            expect(names).to_have_text(rows)
            expect(bars).to_have_count(len(rows))
            self.assertEqual(chart.bounding_box(), size, name)
        # A redraw keeps the view; against one opponent their name is on the chart.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        expect(names).to_have_count(4)
        choice.get_by_role('button', name='Players').click()
        self.page.evaluate("setGamesView({ opponent: 'Ash' })")
        expect(names).to_have_text(['You', 'Ash', 'Best option'])

    def test_records_scroll_inside_their_card_and_then_swipe_to_the_card_before(self):
        self.page.emulate_media(reduced_motion='no-preference')
        self.open_full_stats({'width': 390, 'height': 700})
        state = lambda: self.page.evaluate("[Math.round(recordsList().scrollTop), recordsList().scrollHeight - recordsList().clientHeight]")
        fades = lambda: self.page.evaluate("['--fade-above', '--fade-below'].map(name => getComputedStyle(recordsList()).getPropertyValue(name))")
        self.page.locator('#statsDots').get_by_role('button', name='Records', exact=True).click()
        self.expect_card(7)
        self.assertGreater(state()[1], 60)
        self.assertEqual(fades(), ['0px', '28px'])
        heading = self.page.locator('.ps-records .ps-heading').bounding_box()
        for _ in range(3):
            self.swipe((200, 640), (200, 360))
            self.page.wait_for_timeout(500)
        top, most = state()
        self.assertAlmostEqual(top, most, delta=1)
        self.assertEqual(fades(), ['28px', '0px'])
        self.expect_card(7)
        self.assertEqual(self.page.locator('.ps-records .ps-heading').bounding_box(), heading)
        # New results keep the place.
        self.page.evaluate("playerStatsShown = ''; renderPlayerStats()")
        self.assertAlmostEqual(state()[0], top, delta=1)
        # From further down a swipe only scrolls the list back; the next one, from its top, moves the cards.
        self.swipe((200, 360), (200, 660))
        self.page.wait_for_timeout(600)
        self.assertEqual(state()[0], 0)
        self.expect_card(7)
        self.swipe((200, 320), (200, 660))
        self.expect_card(6)

    def test_picking_an_opponent_turns_stats_into_a_head_to_head(self):
        self.open_full_stats()
        self.page.locator('#opponentFilter').click()
        rows = self.page.locator('.pick-sheet .opponent-row')
        expect(rows.locator('b')).to_have_text(['All opponents', 'Ash', 'Birch', 'Cedar'])
        self.page.get_by_role('searchbox', name='Find an opponent').fill('bir')
        expect(rows.locator('b')).to_have_text(['Birch'])
        self.page.get_by_role('searchbox', name='Find an opponent').fill('')
        rows.nth(1).click()
        expect(self.page.locator('.pick-sheet')).to_have_count(0)
        expect(self.page.locator('#statsTab')).to_have_text('Head to head')
        # Ash won all three.
        expect(self.page.locator('.ps-rival .score-big')).to_have_text(['0', '3'])
        expect(self.page.locator('.ps-rival .score-verdict')).to_have_text('Ash won last 3')
        expect(self.page.locator('.ps-margin')).to_have_count(3)
        expect(self.page.locator('.ps-skill .ps-table thead th').last).to_have_text('Ash')
        self.assertEqual(self.page.evaluate('statsCards().map(card => card.dataset.title)'), ['Head to head', 'Skill', 'Points per move', 'Where you lose', 'Records'])
        self.page.locator('#gamesTab').click()
        self.expect_page('games')
        expect(self.page.locator('.game-card')).to_have_count(3)
        self.page.locator('#opponentClear').click()
        expect(self.page.locator('.game-card')).to_have_count(6)
        expect(self.page.locator('#statsTab')).to_have_text('Stats')

    def test_holiday_skins_add_their_extras_and_other_skins_do_not(self):
        self.open_full_stats()
        self.assertEqual(self.page.locator('.ps-opponents .opponent-favorite b').all_text_contents(), ['Ash', 'Birch'])
        shown = '''skin => {
          document.documentElement.dataset.skin = skin;
          const after = selector => getComputedStyle(document.querySelector(selector), '::after').content !== 'none';
          return {clover: getComputedStyle(document.querySelector('.ps-clover')).display !== 'none',
            ghosts: after('.ps-left .ps-big'), heart: after('.opponent-favorite .game-card-avatar')};
        }'''
        for skin, extra in (('stpatrick', 'clover'), ('halloween', 'ghosts'), ('valentine', 'heart'), ('pastel', None)):
            self.assertEqual(self.page.evaluate(shown, skin), {name: name == extra for name in ('clover', 'ghosts', 'heart')}, skin)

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
