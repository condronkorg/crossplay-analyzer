"""The games screen on phones, and the movement between it and a game."""
import unittest

from playwright.sync_api import expect

import test_layouts_browser as layouts
import test_player_stats_browser as player_stats
import test_review_browser as review_browser

MANY_GAMES = """() => {
  const source = games.find(game => game.status === 'completed');
  games = [...Array.from({length: 20}, (_, index) => ({...source, id: 'synthetic-' + index,
    opponent: 'Player ' + index, timestamp: 9e9 - index})), source];
  getReviewQueue().pump = () => {};
  renderGames();
}"""


class GamesScreenBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    open_list = player_stats.PlayerStatsBrowserTest.open_list
    review_layout = 'auto'

    def test_phone_keeps_refresh_and_tabs_in_view_while_the_list_scrolls(self):
        self.open_list()
        self.page.evaluate(MANY_GAMES)
        self.page.evaluate('gamesPage.scrollTop = 900')
        for selector in ('#refreshButton', '#gamesTabs'):
            expect(self.page.locator(selector)).to_be_in_viewport(ratio=1)
        self.assertEqual(self.page.evaluate('scrollY'), 0)
        self.assertLess(self.page.locator('.panel.account').bounding_box()['height'], 70)
        # A redraw of the list, as analysis moves on, must not lose the place.
        self.page.evaluate('renderGames()')
        self.assertEqual(self.page.evaluate('gamesPage.scrollTop'), 900)

    def test_the_list_fades_only_where_it_goes_on_past_an_edge(self):
        self.open_list()
        self.page.evaluate(MANY_GAMES)
        edges = "() => ['--fade-above', '--fade-below'].map(name => getComputedStyle(gamesPage).getPropertyValue(name)).join()"
        for top, expected in ((0, '0px,28px'), (400, '28px,28px'), (99999, '28px,0px')):
            self.page.evaluate('top => { gamesPage.scrollTop = top; }', top)
            self.page.wait_for_function('expected => (%s)() === expected' % edges, arg=expected)
        # Changing what is shown fades the cards in, and must not end the edge fade with it.
        self.page.evaluate("setGamesView({ sort: 'oldest' })")
        self.page.wait_for_function('expected => (%s)() === expected' % edges, arg='0px,28px')

    def test_a_game_card_is_three_short_lines_with_nothing_over_the_heart(self):
        self.open_list()
        self.page.evaluate(MANY_GAMES)
        for width in (390, 360, 1280):
            self.page.set_viewport_size({'width': width, 'height': 800})
            result = self.page.evaluate("""() => {
              const card = document.querySelector('.game-card'), label = card.querySelector('.game-progress-label');
              card.querySelector('.game-progress').hidden = false;
              label.textContent = '9 grades changed';
              const box = node => node.getBoundingClientRect(), heart = box(card.parentElement.querySelector('.favorite-mark'));
              return {height: box(card).height, gap: heart.left - box(label).right, below: heart.top - box(card.querySelector('.game-result')).bottom, text: card.textContent};
            }""")
            self.assertLess(result['height'], 105)
            self.assertGreater(result['gap'], 0)
            self.assertGreater(result['below'], 0)
            self.assertNotIn('turns', result['text'])
            self.assertNotIn('Your score', result['text'])

    def test_the_analysis_mark_is_in_every_game_page_heading_and_opens_the_steps(self):
        self.open_list()
        self.page.locator('.game-card').first.click()
        chips = self.page.locator('.reel-pane[data-pane="game"] .analysis-chip')
        expect(chips.first).to_be_visible()
        self.assertEqual(chips.count(), self.page.locator('.reel-pane[data-pane="game"] .reel-page-head').count())
        self.assertEqual(self.page.evaluate("[...document.querySelectorAll('.reel-page-head')].filter(head => head.scrollWidth > head.clientWidth).length"), 0)
        expect(self.page.locator('.review-topbar .analysis-chip')).to_be_hidden()
        chips.first.click()
        expect(self.page.locator('.analysis-steps-live li')).to_have_count(4)
        self.page.locator('.analysis-sheet .define-close').click()
        expect(self.page.locator('.analysis-sheet')).to_have_count(0)
        self.page.set_viewport_size({'width': 1280, 'height': 800})
        expect(self.page.locator('.review-topbar .analysis-chip')).to_be_visible()

    def sort_games(self):
        """Four games with known results: Ash twice, Birch, Cedar."""
        self.open_list()
        self.page.evaluate("""() => {
          getReviewQueue().pump = () => {};
          const real = games.find(game => game.status === 'completed');
          games = [['Ash', 400, 350], ['Birch', 300, 301], ['Ash', 350, 410], ['Cedar', 380, 370]].map(([opponent, my_score, opponent_score], i) =>
            ({ ...real, id: 'made' + i, opponent, my_score, opponent_score, timestamp: 1792000000 - i * 90000 }));
          renderGames();
        }""")

    def expect_games(self, *order):
        self.page.wait_for_function("order => [...document.querySelectorAll('.game-card')].map(card => card.dataset.gameId.slice(4)).join() === order", arg=','.join(map(str, order)))

    def pick(self, name):
        self.page.locator('#gamesSort').click()
        self.page.locator('.pick-sheet').get_by_role('button', name=name, exact=True).click()
        expect(self.page.locator('.pick-sheet')).to_have_count(0)

    def test_the_games_sort_and_filter(self):
        self.sort_games()
        self.expect_games(0, 1, 2, 3)
        for name, order in (('Oldest first', (3, 2, 1, 0)), ('Biggest win first', (0, 3, 1, 2)), ('Closest first', (1, 3, 0, 2)), ('Your highest score first', (0, 3, 2, 1))):
            self.pick(name)
            self.expect_games(*order)
        self.pick('Lost')
        self.expect_games(2, 1)
        colors = self.page.evaluate("[gamesSort.querySelector('b'), document.querySelector('.result-loss')].map(node => getComputedStyle(node).color)")
        self.assertEqual(colors[0], colors[1])
        self.pick('Won')
        self.expect_games(0, 3)
        expect(self.page.locator('#gamesSort')).to_have_text('Top scoreWon')
        # The choice outlives a reload, which is what the browser's Back button does after a game.
        self.assertEqual(self.page.evaluate('JSON.parse(sessionStorage.getItem(GAMES_VIEW_KEY))'), {'opponent': None, 'result': 'win', 'sort': 'score'})
        self.page.evaluate("setGamesView({ opponent: 'Birch' })")
        expect(self.page.locator('#gameList')).to_have_text('No wins against Birch.Show all results')
        self.page.get_by_role('button', name='Show all results').click()
        self.expect_games(1)

    def test_sorting_by_opponent_elo_shows_it_on_the_cards(self):
        self.sort_games()
        elo = self.page.locator('.game-card-elo')
        self.page.evaluate("[1204.4, null, 1388, 1204.4].forEach((rating, i) => { games[i].opponent_elo = rating ?? undefined; })")
        expect(elo).to_have_count(0)
        self.pick('Highest opponent Elo first')
        self.expect_games(2, 0, 3, 1)  # the newer of two equals first, and a game without one last
        expect(elo).to_have_text(['Elo 1388', 'Elo 1204', 'Elo 1204', 'No Elo'])
        expect(self.page.locator('#gamesSort')).to_have_text('Opponent Elo')
        self.pick('Newest first')
        expect(elo).to_have_count(0)

    def heart(self, number):
        return self.page.locator(f'.favorite-button[data-favorite="made{number}"]')

    def test_favorites_sort_and_filter(self):
        self.sort_games()
        self.pick('Favorites')
        expect(self.page.locator('#gameList')).to_have_text('No favorites yet. Tap the heart on a game to add it.Show all games')
        self.page.get_by_role('button', name='Show all games').click()
        for number in (3, 1):
            self.heart(number).click()
            expect(self.heart(number)).to_have_attribute('aria-pressed', 'true')
        self.expect_games(0, 1, 2, 3)
        expect(self.page.locator('body')).not_to_have_class('game-open')
        self.pick('Favorites first')
        self.expect_games(1, 3, 0, 2)
        # The list follows a moment after the heart.
        self.heart(2).click()
        self.assertEqual(self.page.evaluate("document.querySelector('.game-card').dataset.gameId"), 'made1')
        self.expect_games(1, 2, 3, 0)
        self.pick('Favorites')
        self.expect_games(1, 2, 3)
        expect(self.page.locator('#gamesSort')).to_have_attribute('aria-label', 'Sort and filter games: Favorites first, favorites only')
        self.heart(2).click()
        self.expect_games(1, 3)
        self.page.evaluate("favorites = null; setGamesView({ result: 'all' })")  # as after a reload
        self.expect_games(1, 3, 0, 2)

    def test_special_themes_have_their_own_favorite_mark(self):
        self.sort_games()
        self.heart(0).click()
        self.pick('Favorites')
        self.heart(0).click()
        self.page.wait_for_function("document.querySelector('.favorite-name')")
        looks = self.page.evaluate("""() => {
          const looks = {};
          for (const skin of CrossplaySkins.list) {
            CrossplaySkins.set(skin);
            looks[skin] = [document.querySelector('#gamesSort .favorite-mark').innerHTML, document.querySelector('.favorite-name').textContent];
          }
          return looks;
        }""")
        plain = looks['sage']
        self.assertEqual(plain[1], 'heart')
        special = [look for look in looks.values() if look != plain]
        self.assertEqual({skin for skin, look in looks.items() if look == plain}, {'sage', 'pastel', 'wood', 'mono', 'classic', 'deluxe'})
        self.assertEqual((len(special), len({mark for mark, _ in special}), len({name for _, name in special})), (7, 7, 7))
        # The buttons on the cards follow the theme too, and a mark shows its details only once it is on.
        self.page.evaluate("CrossplaySkins.set('halloween'); setGamesView({ result: 'all' })")
        face = self.page.locator('.favorite-button[data-favorite="made1"] .mark-hole')
        expect(face).to_have_css('opacity', '0')
        self.heart(1).click()
        expect(face).to_have_css('opacity', '1')

    def test_a_game_can_be_a_favorite_from_its_review(self):
        self.open_list()
        self.page.locator('.game-card').first.click()
        heart = self.page.locator('.reel-page-head .favorite-button')
        expect(heart).to_have_attribute('aria-pressed', 'false')
        heart.click()
        expect(heart).to_have_attribute('aria-pressed', 'true')
        expect(self.page.locator('.review-topbar .favorite-button')).to_be_hidden()
        self.page.set_viewport_size({'width': 1200, 'height': 800})
        expect(self.page.locator('.review-topbar .favorite-button')).to_have_attribute('aria-pressed', 'true')
        self.page.evaluate('closeGame()')
        expect(self.page.locator('.favorite-button').first).to_have_attribute('aria-pressed', 'true')

    def test_favorites_follow_the_account(self):
        self.sort_games()
        self.heart(0).click()  # before signing in
        sent = self.page.evaluate("""async () => {
          persistenceEnabled = true;
          signedInUser = {id: 'synthetic-owner'};
          CrossplayAuth.getSession = () => ({user: signedInUser});
          CrossplayAuth.accessToken = async () => null;
          const sent = [], real = window.fetch;
          window.fetch = (input, options) => {
            const id = String(input).match(/games.(\\w+).favorite$/)?.[1];
            if (!id) return real(input, options);
            const mark = JSON.parse(options.body);
            sent.push([id, mark.on]);
            return Promise.resolve(new Response(JSON.stringify({favorite: mark}), {status: 200}));
          };
          games[1].favorite = {on: true, at: 5};
          games[2].favorite = {on: true, at: 5};
          favoriteMarks().made2 = {on: false, at: 9};
          matchFavorites();
          renderGames();
          await favoriteSaves;
          return sent;
        }""")
        self.assertEqual(sent, [['made0', True], ['made2', False]])
        self.assertEqual([self.heart(number).get_attribute('aria-pressed') for number in range(4)], ['true', 'true', 'false', 'false'])

    def test_games_by_opponent_are_grouped_and_lead_to_the_head_to_head(self):
        self.sort_games()
        self.pick('By opponent')
        self.expect_games(0, 2, 1, 3)
        expect(self.page.locator('.opponent-heading strong')).to_have_text(['Ash', 'Birch', 'Cedar'])
        expect(self.page.locator('.opponent-heading span').first).to_have_text('1\u20131')
        self.page.get_by_role('button', name='Head to head with Ash').click()
        expect(self.page.locator('#statsTab')).to_have_attribute('aria-selected', 'true')
        expect(self.page.locator('.ps-rival .score-big')).to_have_text(['1', '1'])

    def test_an_opponent_of_another_account_is_forgotten(self):
        self.sort_games()
        self.page.evaluate("setGamesView({ opponent: 'Ash' })")
        self.expect_games(0, 2)
        self.page.evaluate("games = games.filter(game => game.opponent !== 'Ash'); renderGames()")
        self.expect_games(1, 3)
        expect(self.page.locator('#opponentClear')).to_be_hidden()

    def test_manage_shows_the_account_actions_on_a_phone(self):
        self.open_list()
        forget = self.page.locator('#forgetButton')
        expect(forget).to_be_hidden()
        self.page.get_by_role('button', name='Manage connection', exact=True).click()
        expect(forget).to_be_visible()
        expect(self.page.locator('#accountHelp').get_by_role('link', name='Manual board')).to_be_visible()

    def test_refresh_says_whether_there_is_anything_new(self):
        self.open_list()
        self.page.locator('#refreshButton').click()
        expect(self.page.locator('.look-result')).to_have_text('No new')
        expect(self.page.locator('.look-result')).to_be_visible()
        expect(self.page.locator('.look-refresh')).to_be_visible()
        expect(self.page.locator('#refreshButton')).not_to_have_attribute('aria-busy', 'true')

    def test_the_bar_holds_only_the_name_refresh_and_the_menu(self):
        self.open_list()
        for size in ({'width': 390, 'height': 844}, {'width': 1200, 'height': 800}):
            self.page.set_viewport_size(size)
            self.assertEqual(self.page.locator('.panel.account').evaluate("node => node.innerText.split('\\n').map(line => line.trim()).filter(Boolean)"),
                             ['Signed in as', 'Demo Player', 'Refresh'])
            expect(self.page.get_by_role('button', name='Manage connection', exact=True)).to_be_visible()

    def test_the_bar_keeps_its_size_through_a_refresh_and_a_failure(self):
        self.open_list()
        boxes = '''() => ['.panel.account', '#refreshButton', '#gamesTabs'].map(selector => {
          const {x, y, width, height} = document.querySelector(selector).getBoundingClientRect();
          return [x, y, width, height].map(Math.round).join(' ');
        })'''
        for size in ({'width': 390, 'height': 844}, {'width': 1200, 'height': 800}):
            self.page.set_viewport_size(size)
            self.page.evaluate('() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))')  # the layout follows a frame later
            before = self.page.evaluate(boxes)
            for change in ("byId('refreshButton').setAttribute('aria-busy', 'true')", "showRefreshResult('12 new')",
                           "showRefreshResult('')", "setFailedGames(1, 'Quackle error in 1 game')", 'setFailedGames(0)'):
                self.page.evaluate('() => { %s; }' % change)
                self.assertEqual(self.page.evaluate(boxes), before, change)

    def test_a_failed_game_turns_refresh_into_recalculate(self):
        self.open_list()
        self.page.evaluate('''() => {
          const queue = getReviewQueue(); queue.pump = () => {};
          const context = {review: {id: 'failed', opponent: 'Opponent', turns: []}, states: ['error'], error: 'Engine stopped',
            cache: {pending: new Map()}, quality: {points: []}};
          queue.ids.push('failed'); queue.contexts.set('failed', context);
          updateBackgroundStatus();
        }''')
        button = self.page.get_by_role('button', name='Recalculate', exact=True)
        bubble = self.page.locator('#refreshBubble')
        expect(button).to_be_visible()
        expect(bubble).to_have_text('Quackle error in 1 game')
        expect(bubble).to_be_visible()
        # The reason is in the menu, and the note makes way for it.
        self.page.get_by_role('button', name='Manage connection', exact=True).click()
        expect(self.page.locator('#backgroundStatus')).to_contain_text('Engine stopped')
        expect(self.page.locator('#backgroundStatus li')).to_be_visible()
        expect(bubble).to_be_hidden()
        self.page.get_by_role('button', name='Manage connection', exact=True).click()
        with self.page.expect_request('**/api/crossplay/games*'):  # it checks NYT as well
            button.click()

    def test_the_list_stays_until_the_game_is_ready_and_comes_back_in_place(self):
        self.open_list()
        self.page.evaluate(MANY_GAMES)
        self.page.evaluate("""() => {
          const queue = getReviewQueue(), get = queue.get.bind(queue);
          queue.get = async id => { await new Promise(done => { window.letItLoad = done; }); return get(id); };
        }""")
        card = self.page.locator('.game-card').last
        card.scroll_into_view_if_needed()
        place = self.page.evaluate('gamesPage.scrollTop')
        self.assertGreater(place, 0)
        card.click()
        expect(card).to_have_class('game-card selected opening')
        # The outline is even: the same border on every side, and no bar down one of them.
        look = card.evaluate("el => { const s = getComputedStyle(el); return [s.borderWidth, s.borderStyle, s.boxShadow]; }")
        self.assertEqual(look, ['2px', 'solid', 'none'])
        self.assertEqual(card.bounding_box()['height'], self.page.locator('.game-card').first.bounding_box()['height'])
        expect(self.page.locator('#reviewPanel')).to_be_hidden()
        self.page.evaluate('letItLoad()')
        expect(self.page.locator('#reviewPanel.reel-shell')).to_be_visible()
        self.page.locator('.back-to-games').click()
        expect(card).to_be_focused()
        self.assertAlmostEqual(self.page.evaluate('gamesPage.scrollTop'), place, delta=20)
        expect(self.page.locator('.opening')).to_have_count(0)
        self.page.wait_for_function('!document.documentElement.dataset.screenChange')

    def test_a_game_that_fails_to_load_says_so_and_leads_back(self):
        self.open_list()
        self.page.evaluate("() => { getReviewQueue().get = async () => { throw new Error('Synthetic load failure'); }; }")
        self.page.locator('.game-card').first.click()
        expect(self.page.locator('#reviewPanel')).to_contain_text('Synthetic load failure')
        self.page.locator('.back-to-games').click()
        expect(self.page.locator('.game-card').first).to_be_visible()
        expect(self.page.locator('.opening')).to_have_count(0)

    def test_the_fade_between_screens_keeps_the_theme_color(self):
        self.open_list()
        self.page.evaluate("CrossplaySkins.set('wood'); CrossplaySkins.setTheme('dark'); getReviewQueue().pump = () => {}")
        behind = """() => new Promise(done => {
          const look = () => document.getAnimations().some(item => item.effect?.pseudoElement?.includes('view-transition'))
            ? done(getComputedStyle(document.documentElement, '::view-transition').backgroundColor) : requestAnimationFrame(look);
          look();
          %s
        })"""
        paper = self.page.evaluate('getComputedStyle(document.body).backgroundColor')
        self.assertEqual(self.page.evaluate(behind % "document.querySelector('.game-card').click();"), paper)
        review_browser.settle_screen(self.page)
        self.assertEqual(self.page.evaluate(behind % 'closeGame();'), paper)

    def test_the_summary_opens_at_its_final_size(self):
        self.open_list()
        self.page.evaluate("""() => {
          const queue = getReviewQueue(), get = queue.get.bind(queue);
          queue.pump = () => {};
          queue.get = async id => { const context = await get(id); Object.assign(context.review, changes); return context; };
          window.sizes = new Set();
          const watch = () => {
            const head = document.querySelector('.reel-shell .score-head'), body = head?.closest('.reel-body');
            if (head) sizes.add(head.offsetHeight + ' ' + body.style.zoom);
            requestAnimationFrame(watch);
          };
          watch();
        }""")
        # The result takes two lines between the scores, or goes underneath when even that is too wide.
        for opponent, layout in (('Condronk', 'score-head-wrapped'), ('A very long player name', 'score-head-stacked')):
            with self.subTest(layout):
                self.page.evaluate("opponent => { window.changes = { my_score: 395, opponent_score: 418, opponent }; }", opponent)
                self.page.locator('.game-card').first.click()
                expect(self.page.locator(f'.reel-shell .{layout}')).to_have_count(1)
                self.page.wait_for_timeout(700)
                self.page.evaluate('renderReview()')
                self.page.wait_for_timeout(200)
                self.assertEqual(self.page.evaluate('sizes.size'), 1, self.page.evaluate('[...sizes]'))
                self.page.evaluate('closeGame()')
                review_browser.settle_screen(self.page)
                self.page.evaluate('sizes.clear()')

    def test_the_result_never_touches_the_scores(self):
        self.open_list()
        self.page.evaluate('getReviewQueue().pump = () => {}')
        self.page.locator('.game-card').first.click()
        review_browser.settle_screen(self.page)
        for width in (320, 360, 412):
            self.page.set_viewport_size({'width': width, 'height': 780})
            for mine, theirs in ((418, 395), (395, 418), (400, 400)):
                overlap = self.page.evaluate("""([mine, theirs]) => {
                  Object.assign(currentReview, { my_score: mine, opponent_score: theirs, opponent: 'Condronk' });
                  renderReview();
                  return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => {
                    const row = document.querySelector('.reel-shell .score-head-row'), pill = row.querySelector('.score-verdict').getBoundingClientRect();
                    const text = [...row.querySelectorAll('.score-text')].map(node => node.getBoundingClientRect());
                    done(text.some(box => box.bottom > pill.top && box.top < pill.bottom && box.right > pill.left && box.left < pill.right));
                  })));
                }""", [mine, theirs])
                self.assertFalse(overlap, (width, mine, theirs))

    def test_nothing_overflows_from_small_phones_to_desktop(self):
        self.open_list()
        for size in ({'width': 320, 'height': 568}, {'width': 360, 'height': 740}, layouts.PHONE, layouts.DESKTOP):
            self.page.set_viewport_size(size)
            self.page.wait_for_timeout(100)
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth - innerWidth'), 0, size)


if __name__ == '__main__':
    unittest.main()
