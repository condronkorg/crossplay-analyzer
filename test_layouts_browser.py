"""Phone Game/Board tabs with stacked full-screen pages, and the desktop layout. Synthetic games only."""
import re
import time
import unittest

from playwright.sync_api import expect

import test_review_browser as review_browser

PHONE = {'width': 390, 'height': 844}
DESKTOP = {'width': 1440, 'height': 900}
GAME_PAGES = {'summary': ['.summary-panel'], 'chart': ['.game-chart'], 'moves': ['.move-list-panel'], 'luck': ['.luck-page'],
              'fun': ['.fun-panel']}
MOVE_PAGES = {'board': ['.turn-panel', '.alt-card'], 'detail': ['.turn-meta', '.move-stats', '.walkthrough-tools'],
              'options': ['.analysis-panel']}


class ReviewLayoutsTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    use_saved_analysis = review_browser.ReviewBrowserTest.use_saved_analysis
    review_layout = 'auto'

    def open_game(self, size=PHONE):
        self.page.set_viewport_size(size)
        self.connect()
        review_browser.choose_game(self.page, 'Demo Cedar')
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)
        expect(self.page.locator('.reel-pane .cp-board')).to_have_count(1)
        review_browser.settle_screen(self.page)

    def set_points(self, points):
        self.page.evaluate('''points => {
          moveQualityResults = {state: 'done', points};
          trendResults = syntheticPositionTrend(currentReview, moveQualityResults);
          renderReview();
        }''', points)

    def point(self, index, loss, category):
        played = .5 - loss / 100 if index % 2 == 0 else .5 + loss / 100
        return {'turnIndex': index, 'turn': index + 1, 'mine': index % 2 == 0, 'playedWin': played, 'bestWin': .5,
                'loss': loss, 'category': category, 'provisional': False, 'samples': 277,
                'draw': {'drawCount': 1, 'beforeWin': played, 'afterWin': played + .02, 'provisional': False}}

    def state(self):
        return self.page.evaluate('''() => {
          const pageOf = pane => {
            const pages = [...pane.querySelectorAll(':scope > .reel-page')];
            let top = 0, index = 0;
            pages.forEach((page, at) => { if (top <= pane.scrollTop + pane.clientHeight * .4) index = at; top += page.offsetHeight; });
            return index;
          };
          return {tab: CrossplayLayouts.tab, panes: Object.fromEntries([...document.querySelectorAll('.reel-pane')]
            .map(pane => [pane.dataset.pane, pageOf(pane)]))};
        }''')

    def swipe(self, start, end, steps=10):
        cdp = self.context.new_cdp_session(self.page)
        try:
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': start[0], 'y': start[1]}]})
            for step in range(1, steps + 1):
                time.sleep(.016)
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{
                    'x': start[0] + (end[0] - start[0]) * step / steps, 'y': start[1] + (end[1] - start[1]) * step / steps}]})
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        finally:
            cdp.detach()

    def swipe_to(self, direction, page):
        seen = []
        for _ in range(4):
            self.swipe((200, 700), (200, 250)) if direction == 'up' else self.swipe((200, 250), (200, 700))
            time.sleep(1)
            seen.append(self.state()['panes']['game'])
            if seen[-1] == page:
                return
            self.assertIn(seen[-1], (page - 1, page + 1), 'A swipe must never skip a page: %s' % seen)
        self.fail('Did not reach page %d: %s' % (page, seen))

    def wait_for(self, expected, timeout=3):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.state() == expected:
                return
            time.sleep(.1)
        self.assertEqual(self.state(), expected)

    def assert_tab_lit(self, name):
        """The selected tab's label is white: the highlight covers that tab and its white copy of the label sits over it."""
        time.sleep(.5)
        boxes = self.page.evaluate('''() => {
          const rect = node => { const box = node.getBoundingClientRect(); return [box.left, box.top, box.right, box.bottom]; };
          const tabs = [...document.querySelectorAll('.reel-tabs [role="tab"]')];
          const lit = [...document.querySelectorAll('.reel-tab-lit > span')];
          return {names: tabs.map(tab => tab.textContent), selected: tabs.map(tab => tab.getAttribute('aria-selected')),
                  tabs: tabs.map(rect), lit: lit.map(rect), litText: lit.map(span => span.textContent),
                  litColor: getComputedStyle(lit[0]).color, highlight: rect(document.querySelector('.reel-tab-indicator'))};
        }''')
        index = boxes['names'].index(name)
        self.assertEqual(boxes['selected'][index], 'true')
        self.assertEqual(boxes['litText'], boxes['names'])
        self.assertEqual(boxes['litColor'], 'rgb(245, 247, 243)')
        for tab, lit in zip(boxes['tabs'], boxes['lit']):
            for a, b in zip(tab, lit):
                self.assertAlmostEqual(a, b, delta=1, msg='White labels line up with the tabs: %s' % boxes)
        tab, highlight = boxes['tabs'][index], boxes['highlight']
        for a, b in zip(tab, highlight):
            self.assertAlmostEqual(a, b, delta=1, msg='The highlight covers the selected tab: %s' % boxes)

    def test_phone_tabs_hold_full_screen_pages(self):
        self.open_game()
        tabs = self.page.get_by_role('tab')
        expect(tabs).to_have_text(['Game', 'Board'])
        expect(self.page.get_by_role('tab', name='Game')).to_have_attribute('aria-selected', 'true')
        for pane, pages in (('game', GAME_PAGES), ('move', MOVE_PAGES)):
            locator = self.page.locator('.reel-pane[data-pane="%s"] > .reel-page' % pane)
            self.assertEqual([page.get_attribute('data-page') for page in locator.all()], list(pages))
            for page, selectors in pages.items():
                for selector in selectors:
                    with self.subTest(pane=pane, page=page, section=selector):
                        expect(self.page.locator('.reel-page[data-page="%s"] %s' % (page, selector))).to_have_count(1)
        geometry = self.page.evaluate('''() => [...document.querySelectorAll('.reel-pane')].map(pane => ({
          pane: pane.dataset.pane, height: pane.clientHeight, sideways: pane.scrollWidth > pane.clientWidth,
          pages: [...pane.querySelectorAll(':scope > .reel-page')].map(page => [page.dataset.page, page.offsetHeight])}))''')
        for pane in geometry:
            self.assertFalse(pane['sideways'], pane['pane'] + ' must not scroll sideways')
            for page, height in pane['pages']:
                self.assertGreaterEqual(height, pane['height'] - 1, page + ' must fill the screen')
        board = next(height for page, height in geometry[1]['pages'] if page == 'board')
        self.assertLessEqual(board, geometry[1]['height'] + 1, 'The board page fits on a 390 by 844 phone')
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        # Sections the pages replace stay out of sight.
        # The turn scrubber sits under your rack on the Board page, one player mark per turn, and nowhere else.
        expect(self.page.locator('#reviewPanel .reel-page[data-page="board"] .turn-panel > .rack-mine + .turn-scrubber, '
                                 '#reviewPanel .reel-page[data-page="board"] .turn-panel > .rack-mine + * + .turn-scrubber')).to_have_count(1)
        expect(self.page.locator('#reviewPanel .turn-scrubber:visible')).to_have_count(1)
        self.assertEqual(self.page.locator('#reviewPanel .turn-scrubber .scrub-notch .player-mark').count(),
                         self.page.locator('#reviewPanel .turn-scrubber .scrub-notch').count())
        for selector in ['.board-key', '.stats-strip', '.trend-panel', '.turn-list-panel', '.start-review', '.overview-chart',
                         '.insights-panel']:
            with self.subTest(hidden=selector):
                expect(self.page.locator('#reviewPanel ' + selector).first).to_be_hidden()

    def test_phone_game_opens_with_the_summary(self):
        self.open_game()
        pages = self.page.locator('.reel-pane[data-pane="game"] > .reel-page')
        self.assertEqual([page.get_attribute('data-page') for page in pages.all()][:2], ['summary', 'chart'])
        expect(pages.nth(0).locator('.summary-panel')).to_be_in_viewport()
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        expect(pages.nth(1).locator('.game-chart')).to_be_in_viewport()
    def test_pages_stack_one_per_swipe_without_fading(self):
        self.open_game()
        # One swipe per page; a page taller than the screen takes a swipe or two inside it first.
        for page in (1, 2):
            self.swipe_to('up', page)
        self.swipe_to('down', 1)
        styles = self.page.evaluate('''() => [...document.querySelectorAll('.reel-pane[data-pane="game"] > .reel-page')].map(page => {
          const card = getComputedStyle(page.querySelector('.reel-card'));
          return [getComputedStyle(page).position, card.transform, card.filter, card.opacity];
        })''')
        for position, transform, filter_, opacity in styles:
            self.assertEqual(position, 'sticky')
            self.assertEqual((transform, filter_, opacity), ('none', 'none', '1'), 'Covered pages are not faded or scaled')

    def test_swiping_sideways_flips_tabs_and_moves_the_highlight(self):
        self.open_game()
        highlight = self.page.locator('.reel-tabs')
        expect(highlight).to_have_css('--tab-progress', '0.0000')
        self.assert_tab_lit('Game')
        self.swipe((340, 420), (60, 425), steps=8)
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 0}})
        expect(highlight).to_have_css('--tab-progress', '1.0000')
        self.assert_tab_lit('Board')
        self.swipe((60, 420), (340, 425), steps=8)
        self.wait_for({'tab': 'game', 'panes': {'game': 0, 'move': 0}})
        expect(highlight).to_have_css('--tab-progress', '0.0000')
        self.assert_tab_lit('Game')
        # Tabs respond to taps too. An unselected tab looks the same whichever it is, even while the
        # pointer still rests on it (touch screens keep :hover on the last tab tapped).
        self.page.get_by_role('tab', name='Board').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 0}})
        self.assert_tab_lit('Board')
        game = self.page.get_by_role('tab', name='Game')
        game.click()
        self.wait_for({'tab': 'game', 'panes': {'game': 0, 'move': 0}})
        self.assert_tab_lit('Game')
        move_background = self.page.get_by_role('tab', name='Board').evaluate('tab => getComputedStyle(tab).backgroundColor')
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        self.assertTrue(game.evaluate('tab => tab.matches(":hover")'))
        self.assertEqual(game.evaluate('tab => getComputedStyle(tab).backgroundColor'), move_background)
        self.assertEqual(move_background, 'rgba(0, 0, 0, 0)')

    def test_tab_bar_is_kept_across_redraws(self):
        self.open_game()
        self.page.evaluate('window.__tabs = document.querySelector(".reel-tabs")')
        self.page.evaluate('selectTurn(1); renderReview()')
        self.assertTrue(self.page.evaluate('document.querySelector(".reel-tabs") === window.__tabs'))
        expect(self.page.get_by_role('tab', name='Game')).to_have_attribute('aria-selected', 'true')

    def test_moves_list_picks_a_move_and_opens_it_on_the_board(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showPage(2, "game")')
        cells = self.page.locator('.move-list .move-cell')
        expect(cells).to_have_count(6)
        # The column labels sit over their numbers: vs Best centered on its chip, pts flush with the points.
        offsets = self.page.evaluate('''() => [...document.querySelectorAll('.move-list-who')].map((head, column) => {
          const cell = document.querySelector('.move-list-row').children[column];
          const box = selector => (head.querySelector(selector) || cell.querySelector(selector)).getBoundingClientRect();
          const middle = rect => (rect.left + rect.right) / 2;
          return [middle(box('.move-list-col-lost')) - middle(box('.move-cell-lost')),
            box('.move-list-col-pts').right - box('.move-cell-pts').right];
        })''')
        for offset in sum(offsets, []):
            self.assertAlmostEqual(offset, 0, delta=1)
        cells.nth(2).click()
        pick = self.page.locator('.move-list-panel .move-pick')
        expect(pick).to_have_attribute('data-turn-index', '2')
        expect(cells.nth(2)).to_have_attribute('aria-pressed', 'true')
        # The tap stays on the page while the board follows out of sight.
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('2')
        time.sleep(.5)
        self.wait_for({'tab': 'game', 'panes': {'game': 2, 'move': 0}})
        # Open on board goes there.
        pick.get_by_role('button', name='Open turn 3 on the board').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 2, 'move': 0}})
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('2')

    def test_board_tab_and_game_picks_follow_each_other(self):
        self.use_saved_analysis()
        self.open_game()
        # Leave the Board tab on a side page at turn 1.
        self.page.evaluate('selectTurn(0)')
        self.page.evaluate('CrossplayLayouts.showPage(1, "move")')
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 1}})
        # Pick a move on the Moves page, then tap the Board tab: the same Board page, at that turn.
        self.page.evaluate('CrossplayLayouts.showPage(2, "game")')
        self.page.locator('.move-list .move-cell').nth(3).click()
        self.page.locator('.reel-tabs [role="tab"][data-tab="move"]').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 2, 'move': 1}})
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('3')
        # Swiping from the chart keeps the last Board page and follows the chart selection.
        self.page.evaluate('CrossplayLayouts.showPage(1, "move")')
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.page.evaluate('pickChartTurn(1)')
        self.page.evaluate('(() => { const track = document.querySelector(".reel-track"); track.scrollLeft = track.clientWidth; })()')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('1')
        self.wait_for({'tab': 'move', 'panes': {'game': 1, 'move': 1}})
        # The other way: a turn picked on the Board shows on Win chance and Moves.
        self.page.evaluate('selectTurn(5)')
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        expect(self.page.locator('.game-chart .chart-pick')).to_have_attribute('data-turn-index', '5')
        expect(self.page.locator('.move-list .move-cell.current')).to_have_attribute('data-turn-index', '5')
        # The Summary page leaves the board where it was.
        self.page.evaluate('CrossplayLayouts.showPage(0, "game")')
        self.page.locator('.reel-tabs [role="tab"][data-tab="move"]').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 1}})
        time.sleep(.4)
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('5')

    # The turn each synchronized page shows.
    SHOWN = '''() => {
      const turn = (selector, read) => Number(read(document.querySelector(selector)));
      return {chart: turn('.game-chart .chart-pick', node => node.dataset.turnIndex),
        chartMark: turn('.game-chart .mt-point.current', node => node.dataset.turnIndex),
        moves: turn('.move-list .move-cell.current', node => node.dataset.turnIndex),
        movesCard: turn('.move-list-panel .move-pick', node => node.dataset.turnIndex),
        board: turn('.cp-board', node => /turn (\\d+)$/.exec(node.getAttribute('aria-label'))[1] - 1),
        slider: turn('.turn-scrubber .scrub-notch.current', node => node.dataset.turnIndex),
        options: turn('.alt-card', node => node.dataset.turnIndex),
        details: turn('.turn-meta .turn-action', node => /Turn (\\d+)/.exec(node.textContent)[1] - 1)};
    }'''

    def test_the_page_sliding_in_already_shows_the_picked_turn(self):
        self.use_saved_analysis()
        self.open_game()
        # Move details is under the board, out of sight in a swipe between the tabs, so it may follow a moment later.
        in_view = ['chart', 'chartMark', 'moves', 'movesCard', 'board', 'slider', 'options']
        shown = lambda result: [result[0], {name: result[1][name] for name in in_view}]
        every = lambda turn: dict.fromkeys(in_view, turn)
        details = '(%s)().details' % self.SHOWN
        # Read every page in the first frame in which the tabs have moved, straight after the pick.
        slide = '''([pick, to]) => new Promise(resolve => {
          const track = document.querySelector('.reel-track');
          eval(pick);
          track.classList.add('reel-moving');
          track.scrollLeft += to * 12;
          requestAnimationFrame(() => requestAnimationFrame(() => {
            const shown = (%s)(), moved = CrossplayLayouts.tab;
            track.scrollLeft -= to * 12;
            track.classList.remove('reel-moving');
            setTimeout(() => resolve([moved, shown]), 250);
          }));
        })''' % self.SHOWN
        for page, pick in ((1, "document.querySelector('.game-chart .mt-point[data-turn-index=\"2\"][data-phase=\"before-draw\"]').click()"),
                           (2, "document.querySelectorAll('.move-list .move-cell')[3].click()")):
            self.page.evaluate('page => CrossplayLayouts.showPage(page, "game")', page)
            with self.subTest(page=page):
                self.assertEqual(shown(self.page.evaluate(slide, [pick, 1])), ['game', every(page + 1)])
                self.page.wait_for_function('turn => %s === turn' % details, arg=page + 1)
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        for pick, turn in (("document.querySelector('.turn-controls .previous-turn').click()", 2),
                           ("document.querySelector('.turn-scrubber .scrub-notch[data-turn-index=\"5\"]').click()", 5)):
            with self.subTest(turn=turn):
                self.assertEqual(shown(self.page.evaluate(slide, [pick, -1])), ['move', every(turn)])
                self.page.wait_for_function('turn => %s === turn' % details, arg=turn)

    def test_the_board_waits_on_the_turn_win_chance_opens_on(self):
        self.open_game()
        self.set_points([self.point(0, 0.4, 'best'), self.point(1, 12.4, 'blunder'), self.point(2, 5.6, 'mistake'), self.point(3, 3.0, 'inaccuracy')])
        swing = self.page.evaluate('biggestSwing(currentReview).index')
        self.assertNotEqual(swing, self.page.evaluate('currentTurnIndex'))
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.page.wait_for_function('swing => currentTurnIndex === swing && !turnBehind.size', arg=swing)
        self.assertEqual(set(self.page.evaluate(self.SHOWN).values()), {swing})
        # Nothing was picked, so a later estimate can still change the turn it opens on, and the board follows.
        self.assertIsNone(self.page.evaluate('pickedTurn(currentReview)'))
        other = 2 if swing != 2 else 1
        self.page.evaluate('''index => {
          trendResults.turns.forEach((turn, at) => { turn.before = {...turn.before, mine: 50}; turn.move = {...turn.move, mine: at === index ? 90 : 50}; });
          refreshVisiblePanels();
        }''', other)
        self.page.wait_for_function('turn => currentTurnIndex === turn && !turnBehind.size', arg=other)
        self.assertEqual(set(self.page.evaluate(self.SHOWN).values()), {other})
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})

    def test_win_chance_page_describes_the_move_you_pick(self):
        self.open_game()
        mistake = self.point(2, 5.6, 'mistake')
        mistake.update(bestMove={'word': 'QUA', 'position': '8C', 'tiles': 'QUA', 'score': 32},
                       playedMove={'word': 'CAT', 'position': '8G', 'tiles': 'CAT', 'score': 5})
        self.set_points([self.point(0, 0.4, 'best'), self.point(1, 12.4, 'blunder'), mistake, self.point(3, 3.0, 'inaccuracy')])
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        chart = self.page.locator('.reel-page[data-page="chart"] .game-chart')
        expect(chart.locator('.mt-ylabel')).to_have_text(['100%', '50%', '0%'])
        card = chart.locator('.chart-pick')
        # It starts on the biggest swing in the game.
        swing = self.page.evaluate('biggestSwing(currentReview).index')
        expect(card).to_have_attribute('data-turn-index', str(swing))
        expect(chart.locator('.mt-point.current')).to_have_attribute('data-turn-index', str(swing))
        height = card.bounding_box()['height']
        # Tapping a move describes it under the chart without leaving the page; the board quietly follows.
        chart.locator('.mt-point[data-turn-index="2"][data-phase="before-draw"]').click()
        expect(card).to_have_attribute('data-turn-index', '2')
        expect(card).to_contain_text('Turn 3 · You')
        expect(card.locator('.chart-pick-grade')).to_have_text('Mistake')
        expect(card.locator('.chart-pick-best')).to_have_text('Best: QUA 8C for 32 · 5.6 pp better')
        expect(card.locator('.chart-pick-win-values').first).to_contain_text('→')
        expect(card.locator('.player-mark')).to_have_class(re.compile(r'\bmine\b'))
        expect(chart.locator('.mt-point.current')).to_have_attribute('data-turn-index', '2')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('2')
        time.sleep(.5)
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        expect(card).to_have_attribute('data-turn-index', '2')
        self.assertAlmostEqual(card.bounding_box()['height'], height, delta=.5)
        # Dragging across the chart moves the card along, and letting go stays there too.
        box = chart.locator('.mt-plot').bounding_box()
        y = box['y'] + box['height'] / 2
        self.swipe((box['x'] + 4, y), (box['x'] + box['width'] - 4, y), steps=12)
        expect(card).to_have_attribute('data-turn-index', '5')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('5')
        time.sleep(.5)
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        # Open on board takes you to it.
        chart.locator('.mt-point[data-turn-index="3"][data-phase="before-draw"]').click()
        expect(card.locator('.player-mark')).to_have_class(re.compile(r'\btheirs\b'))
        card.get_by_role('button', name='Open turn 4 on the board').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 1, 'move': 0}})
        self.assert_tab_lit('Board')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('3')

    def test_win_chance_explanations_are_never_cut_off(self):
        cut = '''() => {
          const card = document.querySelector('.game-chart .chart-pick'), page = card.closest('.reel-card');
          const right = card.getBoundingClientRect().right;
          return {
            clipped: [...card.querySelectorAll('.chart-pick-best, .chart-pick-define, .chart-pick-grade, .inspector-draw, .inspector-draw *')]
              .filter(node => node.scrollWidth - node.clientWidth > 1 && getComputedStyle(node).overflow !== 'visible'
                || node.scrollHeight - node.clientHeight > 1 && getComputedStyle(node).overflow !== 'visible'
                || node.getBoundingClientRect().right > right + 1).map(node => node.className),
            over: page.scrollHeight - page.clientHeight, height: card.offsetHeight};
        }'''
        self.page.set_viewport_size({'width': 427, 'height': 870})
        self.open_game()
        self.page.evaluate('''() => {
          currentReview.opponent = 'wordsmith_magnolia';
          Object.assign(currentReview.turns[2], {action: 'QUIZZERS 10B 131', score: 131});
        }''')
        long = self.point(2, 11.6, 'inaccuracy')
        long.update(bestMove={'word': 'CHARACTERISTICS', 'position': '10B', 'tiles': 'CHARACTERISTICS', 'score': 132},
                    playedMove={'word': 'QUIZZERS', 'position': '10B', 'tiles': 'QUIZZERS', 'score': 131})
        self.set_points([self.point(0, 0.4, 'best'), self.point(1, 12.4, 'blunder'), long])
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        for width, height in ((427, 870), (360, 740)):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': height})
                self.page.wait_for_timeout(600)
                heights = set()
                for turn in range(self.page.evaluate('currentReview.turns.length')):
                    self.page.evaluate('turn => pickChartTurn(turn)', turn)
                    state = self.page.evaluate(cut)
                    self.assertEqual(state['clipped'], [], turn)
                    self.assertLessEqual(state['over'], 1, turn)
                    heights.add(state['height'])
                self.assertLessEqual(max(heights) - min(heights), 2 if width > 400 else 14, 'the card keeps its height')
                # The info note opens tall enough to show all of its text.
                self.page.evaluate('openExplain("win-chance")')
                self.assertLessEqual(self.page.evaluate('(() => { const card = document.querySelector(".explain-sheet .define-card"); return card.scrollHeight - card.clientHeight; })()'), 1)
                self.page.evaluate('closeExplain()')

    def test_circles_are_you_and_squares_your_opponent_everywhere(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        shapes = self.page.evaluate('''() => {
          const pairs = {
            hero: ['.score-head .player-mine .player-avatar', '.score-head .player-theirs .player-avatar'],
            racks: ['.board-rack.rack-mine .rack-avatar', '.board-rack.rack-theirs .rack-avatar'],
            summary: ['.summary-stats th:nth-child(2) .player-mark', '.summary-stats th:nth-child(3) .player-mark'],
            gameChart: ['.game-chart .mt-point.mt-mine', '.game-chart .mt-point.mt-theirs'],
            legend: ['.game-chart .mt-key-mine .player-mark', '.game-chart .mt-key-theirs .player-mark'],
            moves: ['.move-cell.mine .player-mark', '.move-cell.theirs .player-mark']};
          const look = selector => {
            const node = document.querySelector(selector);
            if (!node) return null;
            const style = getComputedStyle(node);
            return [style.borderTopLeftRadius, style.borderTopColor];
          };
          return Object.fromEntries(Object.entries(pairs).map(([name, [mine, theirs]]) => [name, [look(mine), look(theirs)]]));
        }''')
        for name, (mine, theirs) in shapes.items():
            with self.subTest(name):
                self.assertIsNotNone(mine)
                self.assertIsNotNone(theirs)
                self.assertEqual(mine[0], '50%', 'Yours is round')
                self.assertNotEqual(theirs[0], '50%', "Your opponent's is square")
                self.assertLessEqual(float(theirs[0].rstrip('px')), 11)
        # On the marks the ring is light for you and dark for your opponent, like the letters on the tiles.
        for name in ('gameChart', 'moves'):
            with self.subTest(name):
                self.assertEqual(shapes[name][0][1], 'rgb(255, 255, 255)')
                self.assertEqual(shapes[name][1][1], 'rgb(24, 34, 30)')
        # Selecting a marker enlarges it on a soft shadow (like the Board scrubber) and keeps the player's own edge, even on hover.
        for index, edge in ((2, 'rgb(255, 255, 255)'), (3, 'rgb(24, 34, 30)')):
            for chart in ('.game-chart',):
                with self.subTest(chart=chart, turn=index):
                    self.page.evaluate('index => selectTurn(index)', index)
                    if chart == '.game-chart':
                        self.page.evaluate('index => pickChartTurn(index)', index)
                    point = self.page.locator(chart + ' .mt-point.current')
                    expect(point).to_have_attribute('data-turn-index', str(index))
                    point.hover(force=True)
                    look = point.evaluate('node => { const style = getComputedStyle(node); return [style.borderTopColor, style.filter, node.getBoundingClientRect().width]; }')
                    self.assertEqual(look[0], edge)
                    self.assertIn('drop-shadow', look[1])
                    self.assertGreater(look[2], 15)

    def test_previewing_a_move_shows_it_on_the_board(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('selectTurn(2); CrossplayLayouts.showPage(1, "move")')
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 1}})
        self.page.locator('.reel-page[data-page="detail"] .preview-best-move').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 0}})
        expect(self.page.get_by_role('button', name='Return to played move')).to_have_count(1)

    def test_board_stays_put_while_an_alternative_is_played_out(self):
        self.open_game()
        for size in [PHONE, {'width': 360, 'height': 640}]:
            with self.subTest(size=size):
                self.page.set_viewport_size(size)
                review_browser.settle_screen(self.page)
                self.page.evaluate("""() => {
                  CrossplayLayouts.showTab('move');
                  // Answers wait until the test lets them through, so the board is measured while each one loads.
                  window.answer = null;
                  window.workerRequest = (type, payload) => new Promise(resolve => {
                    const run = () => {
                      const grid = JSON.parse(payload.gridJson || JSON.stringify(payload.turn.grid));
                      const word = (tiles, square, score) => ({action: 'place', position: square, tiles, score, win: .4, equity: 1, staticEquity: 1});
                      const row = grid.findIndex((line, at) => /^\\.+$/.test(line) && at > 0) + 1;
                      const tile = String(payload.rack || '').replace(/[^A-Z]/g, '');
                      const moves = [word(tile.slice(0, 2), row + 'A', 12), word(tile.slice(0, 1), row + 'H', 5)];
                      resolve(payload.numMoves === 1 ? {moves: [{...payload.played, win: .4}]} : type !== 'sampleFollowUps' ? {moves} : {finished: false, certain: false,
                        samples: Array.from({length: payload.draws}, (_, i) => ({rack: payload.turn.rack.slice(1) + 'AEI'[i % 3], move: word(payload.turn.rack[0], '15O', 9)}))});
                    };
                    window.answer = run;
                  });
                  const turn = currentReview.turns[currentTurnIndex];
                  previewCandidate = {action: 'place', position: '15A', tiles: turn.rack.slice(0, 2), score: 4};
                  renderReview();
                  window.testTurn = turn;
                }""")
                review_browser.settle_screen(self.page)
                board = self.page.locator('.turn-panel .cp-board')
                before = board.bounding_box()

                def steady(step):
                    review_browser.settle_screen(self.page)
                    now = board.bounding_box()
                    for key in before:
                        self.assertAlmostEqual(now[key], before[key], delta=.6, msg=step + ' ' + key)

                self.page.evaluate("startPlayLine(testTurn, previewCandidate)")
                expect(self.page.locator('.line-bar')).to_have_count(1)
                steady('waiting for replies')
                for _ in range(3):
                    self.page.evaluate("async () => { const run = answer; answer = null; run?.(); await new Promise(done => setTimeout(done, 60)); }")
                expect(self.page.locator('.line-card .alt-option').first).to_be_visible()
                steady('replies')
                self.page.evaluate("document.querySelector('.line-card .alt-option').click()")
                steady('waiting for draws')
                self.page.evaluate("() => { const run = answer; answer = null; run(); }")
                expect(self.page.locator('.line-heat-button')).to_have_count(1)
                steady('next plays')
                expect(self.page.locator('.line-say')).to_contain_text('over 40 possible draws so far')
                for _ in range(10):
                    self.page.wait_for_function('() => Boolean(window.answer)')
                    self.page.evaluate("() => { const run = answer; answer = null; run(); }")
                expect(self.page.locator('.line-say')).to_contain_text('over 1,000 possible draws.')
                steady('more draws')
                expect(self.page.locator('.line-card .alt-option[data-play] .alt-win')).to_have_text('Win …')
                self.page.wait_for_function('() => Boolean(window.answer)')
                self.page.evaluate("() => { const run = answer; answer = null; run(); }")
                expect(self.page.locator('.line-card .alt-option[data-play] .alt-win')).to_have_text('Win 40%')
                self.page.get_by_role('button', name='Highest win chance first').click()
                expect(self.page.get_by_role('button', name='Highest win chance first')).to_have_attribute('aria-pressed', 'true')
                steady('win chances')
                self.page.evaluate("lineSort = 'likely'")
                self.page.evaluate("document.querySelector('.line-done').click()")
                expect(self.page.locator('.line-bar')).to_have_count(0)
                steady('done')

    def test_a_scrolled_page_stays_put_while_analysis_refreshes_it(self):
        self.use_saved_analysis()
        self.open_game({'width': 390, 'height': 480})
        for tab, index, key in (('move', 1, 'detail'), ('game', 4, 'fun')):
            with self.subTest(key):
                self.page.evaluate('([index, tab]) => CrossplayLayouts.showPage(index, tab)', [index, tab])
                before, after = self.page.evaluate('''async key => {
                  const body = document.querySelector('.reel-page[data-page="' + key + '"] .reel-body');
                  const frame = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
                  await frame();
                  body.scrollTop = 40;
                  const before = body.scrollTop;
                  for (let at = 0; at < 12; at++) {
                    refreshMoveQualityPanel(); refreshTrendPanel(); CrossplayLayouts.refit();
                    await frame();
                  }
                  return [before, body.scrollTop];
                }''', key)
                self.assertGreater(before, 20, key + ' does not scroll')
                self.assertAlmostEqual(before, after, delta=1)

    def test_pages_fade_only_while_one_slides_over_another(self):
        self.use_saved_analysis()
        self.open_game()
        look = '''top => {
          const pane = document.querySelector('.reel-pane[data-pane="game"]');
          pane.classList.add('reel-moving');
          pane.scrollTop = pane.clientHeight * top;
          return new Promise(done => setTimeout(() => done([getComputedStyle(document.querySelector('.reel-viewport'), '::after').opacity,
            getComputedStyle(pane.querySelectorAll('.reel-page')[1]).boxShadow]), 400));
        }'''
        self.assertEqual(self.page.evaluate(look, 0), ['0', 'none'])
        opacity, shadow = self.page.evaluate(look, .5)
        self.assertEqual(opacity, '1')
        self.assertNotEqual(shadow, 'none')
        self.assertEqual(self.page.evaluate(look, 1), ['0', 'none'])

    def test_pages_survive_background_refreshes_and_turn_changes(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showPage(2, "game")')
        self.page.evaluate('refreshMoveQualityPanel(); refreshTrendPanel(); refreshGameOverview()')
        self.wait_for({'tab': 'game', 'panes': {'game': 2, 'move': 0}})
        for page, selectors in GAME_PAGES.items():
            for selector in selectors:
                expect(self.page.locator('.reel-page[data-page="%s"] %s' % (page, selector))).to_have_count(1)
        expect(self.page.locator('.summary-panel')).to_have_count(1)
        expect(self.page.locator('.game-chart')).to_have_count(1)
        self.page.evaluate('CrossplayLayouts.showPage(1, "move")')
        self.page.evaluate('selectTurn(1)')
        self.wait_for({'tab': 'move', 'panes': {'game': 2, 'move': 1}})
        expect(self.page.locator('.reel-page[data-page="detail"] .turn-meta')).to_contain_text('Turn 2')

    def test_levels_show_before_after_and_best_and_the_bar_marks_the_change(self):
        self.open_game()
        self.set_points([self.point(0, 0.4, 'best'), self.point(1, 12.4, 'blunder'), self.point(2, 5.6, 'mistake')])
        # Turn 1 starts from the opening estimate, which these synthetic points leave out.
        for index in (1, 2):
            with self.subTest(turn=index + 1):
                self.page.evaluate('index => selectTurn(index)', index)
                expected = self.page.evaluate('''() => {
                  const position = trendResults.turns[currentTurnIndex], quality = qualityPointForTurn(currentTurnIndex);
                  const after = position.move.mine, before = position.before.mine;
                  const best = Math.max(0, Math.min(100, after + (currentReview.turns[currentTurnIndex].mine ? 1 : -1) * quality.loss));
                  const mine = currentReview.turns[currentTurnIndex].mine, drew = quality.draw.afterWin * 100;
                  const drawn = mine ? drew : 100 - drew;
                  return {before, after, best, drawn};
                }''')
                levels = self.page.locator('.win-levels')
                expect(levels.locator('.level-before strong')).to_have_text('%.1f%%' % expected['before'])
                expect(levels.locator('.level-after strong')).to_have_text('%.1f%%' % expected['after'])
                expect(levels.locator('.level-best strong')).to_have_text('%.1f%%' % expected['best'])
                # The bar: white fill for your chance after the move, a green or red band for the change.
                bar = self.page.locator('.board-winbar')
                # The bar settles at the after-draw level once the play has landed.
                self.page.wait_for_function('value => Math.abs(parseFloat(document.querySelector(".board-winbar-fill").style.height) - value) < .001',
                                            arg=expected['drawn'], timeout=4000)
                marks = bar.evaluate('''bar => {
                  const band = bar.querySelector('.board-winbar-change');
                  return {fill: parseFloat(bar.querySelector('.board-winbar-fill').style.height), up: band.classList.contains('change-up'),
                    bottom: parseFloat(band.style.bottom), height: parseFloat(band.style.height)};
                }''')
                # At rest the bar shows the position after the refill; the move's band stays solid and the draw's is hatched.
                self.assertAlmostEqual(marks['fill'], expected['drawn'], places=3)
                self.assertEqual(marks['up'], expected['after'] > expected['before'])
                self.assertAlmostEqual(marks['bottom'], min(expected['before'], expected['after']), places=3)
                self.assertAlmostEqual(marks['height'], abs(expected['after'] - expected['before']), places=3)
                draw = bar.locator('.board-winbar-draw')
                expect(draw).to_have_count(1)
                self.assertAlmostEqual(float(draw.evaluate('node => parseFloat(node.style.height)')), abs(expected['drawn'] - expected['after']), places=3)
                expect(bar.locator('.board-winbar-before, .board-winbar-best, .board-winbar-missed')).to_have_count(0)

    def test_charts_color_each_move_by_grade(self):
        self.open_game()
        self.set_points([self.point(0, 0.4, 'best'), self.point(1, 12.4, 'blunder'), self.point(2, 5.6, 'mistake'),
                         self.point(3, 3.0, 'inaccuracy')])
        for chart in ('.game-chart',):
            points = self.page.locator(chart + ' .mt-point[data-phase="before-draw"]')
            expect(points).to_have_count(6)
            for index, grade in enumerate(['best', 'blunder', 'mistake', 'inaccuracy', 'none', 'none']):
                expect(points.nth(index)).to_have_class(re.compile(r'\bgrade-' + grade + r'\b'))
            expect(self.page.locator(chart + ' .mt-legend')).to_contain_text('Missed sweep')
        # The key has two fixed rows: grades and early estimates, then players and sweeps side by side.
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        legend = self.page.locator('.game-chart .mt-legend')
        expect(legend.locator('.mt-legend-row').nth(0).locator('.mt-key')).to_have_text(['Best', 'Excellent', 'Inaccuracy', 'Mistake', 'Blunder', 'Early estimate'])
        expect(legend.locator('.mt-legend-row').nth(1).locator('.mt-key')).to_have_text(['You', 'Demo Cedar', 'Sweep', 'Missed sweep', 'Draw'])
        tops = legend.locator('.mt-key').evaluate_all('keys => keys.map(key => Math.round(key.getBoundingClientRect().top))')
        self.assertEqual(len(set(tops[:6])), 1, 'Fills share the first line')
        self.assertEqual(len(set(tops[6:])), 1, 'Players and sweeps share the second line')
        self.assertGreater(tops[6], tops[0])
        # The board page has no chart of its own; the bar beside the board carries the win chance.
        expect(self.page.locator('.reel-page[data-page="board"] .move-timeline')).to_be_hidden()

    def test_sweep_stars_sit_on_their_own_moves(self):
        self.open_game()
        # Sweeps on back-to-back turns are the crowded case.
        self.page.evaluate('''() => {
          window.sweepForTurn = (review, index) => ({1: 'played', 2: 'missed', 3: 'played', 5: 'played'})[index] || null;
          renderReview();
        }''')
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        for chart in ('.game-chart',):
            with self.subTest(chart=chart):
                stars = self.page.locator(chart + ' .mt-sweep')
                expect(stars).to_have_count(4)
                expect(self.page.locator(chart + ' .mt-events')).to_have_count(0)
                expect(stars.locator('svg.sweep-icon')).to_have_count(4)
                expect(stars.locator('svg.sweep-missed')).to_have_count(1)
                # Let the selected point's pop animation settle before measuring.
                self.page.evaluate('Promise.all(document.getAnimations().map(a => a.finished.catch(() => null)))')
                found = stars.evaluate_all('''stars => stars.map(star => {
                  const point = star.closest('.mt-point'), box = star.getBoundingClientRect(), dot = point.getBoundingClientRect();
                  return {turn: Number(point.dataset.turnIndex), box: [box.left, box.top, box.right, box.bottom],
                          dx: (box.left + box.right) / 2 - (dot.left + dot.right) / 2, dy: (box.top + box.bottom) / 2 - (dot.top + dot.bottom) / 2};
                })''')
                self.assertEqual([star['turn'] for star in found], [1, 2, 3, 5], 'Each star is on its own move')
                for star in found:
                    self.assertTrue(0 < star['dx'] < 14 and -14 < star['dy'] < 0, 'The star sits on the top-right of its marker: %s' % star)
                sizes = {(round(b[2] - b[0], 1), round(b[3] - b[1], 1)) for b in (star['box'] for star in found)}
                self.assertEqual(len(sizes), 1, 'Every star is the same size: %s' % sizes)
                boxes = [star['box'] for star in found]
                for first in range(len(boxes)):
                    for second in range(first + 1, len(boxes)):
                        a, b = boxes[first], boxes[second]
                        overlap = min(a[2], b[2]) - max(a[0], b[0]) > .5 and min(a[3], b[3]) - max(a[1], b[1]) > .5
                        self.assertFalse(overlap, 'Stars %d and %d overlap' % (first, second))

    def test_summary_page_is_light(self):
        self.open_game()
        colors = self.page.evaluate('''() => {
          const card = document.querySelector('.reel-page[data-page="summary"] .reel-card');
          const cell = card.querySelector('.summary-stats td');
          return [getComputedStyle(card).backgroundColor, getComputedStyle(cell).color];
        }''')
        self.assertEqual(colors[0], 'rgb(255, 255, 255)')
        self.assertEqual(colors[1], 'rgb(32, 51, 45)')
    def test_desktop_shows_the_log_board_and_move_side_by_side(self):
        self.use_saved_analysis()
        self.open_game(DESKTOP)
        expect(self.page.locator('body')).to_have_attribute('data-review-layout', 'desktop')
        expect(self.page.locator('.reel-tabs')).to_have_count(0)
        pages = self.page.locator('.reel-pane > .reel-page')
        self.assertEqual([page.get_attribute('data-page') for page in pages.all()], ['review', 'game', 'fun', 'stats'])
        columns = self.page.evaluate('''() => Object.fromEntries(['log', 'center', 'side'].map(name => {
          const box = document.querySelector('.reel-col-' + name).getBoundingClientRect();
          return [name, [box.left, box.right, box.width]];
        }))''')
        self.assertLessEqual(columns['log'][1], columns['center'][0])
        self.assertLessEqual(columns['center'][1], columns['side'][0])
        expect(self.page.locator('.reel-col-log .move-list .move-cell')).to_have_count(6)
        expect(self.page.locator('.reel-col-center .board-stage')).to_be_visible()
        expect(self.page.locator('.reel-col-side .turn-meta')).to_be_visible()
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))
        # The game page puts the summary beside the chart.
        self.page.evaluate('CrossplayLayouts.showPage(1)')
        expect(self.page.locator('.reel-page[data-page="game"] .reel-col-left .summary-panel')).to_be_in_viewport()
        expect(self.page.locator('.reel-page[data-page="game"] .reel-col-right .game-chart')).to_be_in_viewport()

    def test_score_badge_stays_on_the_board_at_every_edge(self):
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        # Plays whose last tile is on row 15, column O, row 1, and column A, drawn into the real board slot.
        cases = {'row 15': ['14,3', '14,4', '14,5'], 'column O': ['3,14', '4,14', '5,14'], 'row 1': ['0,6', '0,7', '0,8'],
                 'column A': ['6,0', '7,0', '8,0'], 'corner O15': ['14,12', '14,13', '14,14']}
        for name, cells in cases.items():
            with self.subTest(name):
                result = self.page.evaluate('''cells => {
                  const grid = Array.from({length: 15}, () => Array(15).fill('.'));
                  for (const cell of cells) { const [row, col] = cell.split(',').map(Number); grid[row][col] = 'A'; }
                  const slot = document.querySelector('.turn-panel .board-stage .board-scroll');
                  const board = CrossplayBoard.render({grid: grid.map(row => row.join('')), marked: new Set(cells), score: 12});
                  slot.replaceWith(board);
                  const box = board.querySelector('.cp-board').getBoundingClientRect();
                  const badge = board.querySelector('.score-badge').getBoundingClientRect();
                  return {inside: badge.left >= box.left - .5 && badge.right <= box.right + .5 && badge.top >= box.top - .5 && badge.bottom <= box.bottom + .5,
                          scrolls: board.scrollHeight > board.clientHeight + 1 || board.scrollWidth > board.clientWidth + 1,
                          overflow: getComputedStyle(board).overflow};
                }''', cells)
                self.assertTrue(result['inside'], result)
                self.assertFalse(result['scrolls'], result)
                self.assertEqual(result['overflow'], 'visible')

    def test_board_stays_put_between_before_after_and_turns(self):
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showTab("move")')
        result = self.page.evaluate("""() => {
          currentReview.opponent = 'a-very-very-long-opponent-name-2024';
          const offsets = new Set(), wrapped = [], cards = new Set();
          for (let index = 0; index < currentReview.turns.length; index++) {
            for (const [view, preview] of [['after', false], ['before', false], ['after', true]]) {
              currentTurnIndex = index; boardView = view; previewBestMove = preview; renderReview();
              const header = document.querySelector('.reel-shell .player-header').getBoundingClientRect();
              const stage = document.querySelector('.reel-shell .board-stage').getBoundingClientRect();
              offsets.add(Math.round(stage.top - header.top));
              const text = document.querySelector('.reel-shell .play-line-text');
              if (text.getBoundingClientRect().height > parseFloat(getComputedStyle(text).fontSize) * 2) wrapped.push(index + view);
              cards.add(document.querySelectorAll('.reel-shell .win-levels .win-level').length);
            }
          }
          previewBestMove = false; boardView = 'before'; renderReview();
          const lit = document.querySelector('.reel-shell .win-levels.levels-board-before .level-before');
          return {offsets: [...offsets], wrapped, cards: [...cards], lit: Boolean(lit),
                  caption: document.querySelector('.reel-shell .play-line-text').textContent};
        }""")
        self.assertEqual(len(result['offsets']), 1, result)
        self.assertEqual(result['wrapped'], [])
        self.assertEqual(result['cards'], [3])
        self.assertTrue(result['lit'])
        self.assertNotIn('before this move', result['caption'])

    def test_a_play_keeps_dropping_when_results_arrive(self):
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showTab("move"); selectTurn(0)')
        result = self.page.evaluate("""async () => {
          selectTurn(1);
          const board = document.querySelector('.reel-shell .turn-panel .cp-board');
          const dropping = () => board.getAnimations({subtree: true}).some(animation => animation.playState !== 'finished');
          const wasDropping = board.classList.contains('animate') && dropping();
          refreshMoveQualityPanel();
          refreshVisiblePanels();
          const kept = board.isConnected && dropping();
          const deferred = deferredPanelRefresh !== 0;
          await new Promise(resolve => setTimeout(resolve, 2000));
          return {wasDropping, kept, deferred, landed: !dropping(), caughtUp: deferredPanelRefresh === 0};
        }""")
        self.assertEqual(result, {'wasDropping': True, 'kept': True, 'deferred': True, 'landed': True, 'caughtUp': True})

    def test_win_chance_page_holds_still_while_pages_above_it_grow(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        # Read the page after each frame is painted: before the fix, the frame after a page above grew
        # showed the chart pushed down, and the scroll caught up a frame later (a shake).
        moved = self.page.evaluate("""async () => {
          const painted = () => new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve)));
          const chartTop = () => document.querySelector('.reel-shell .game-chart').getBoundingClientRect().top;
          await painted();
          const start = chartTop(), moved = [];
          for (const page of ['summary']) {
            const filler = Object.assign(document.createElement('div'), {className: 'test-filler'});
            filler.style.height = '900px';
            document.querySelector('.reel-page[data-page="' + page + '"] .reel-body').append(filler);
            await painted();
            moved.push(chartTop() - start);
            filler.remove();
            await painted();
            moved.push(chartTop() - start);
          }
          return moved;
        }""")
        # Mandatory snap offsets are integer pixels; anchors can be fractional.
        self.assertTrue(all(abs(delta) < 1 for delta in moved), moved)
        self.assertEqual(moved[1::2], [0], 'Shrinking pages must return exactly to the original position')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})

    def test_analysis_redraws_are_batched_and_charts_change_in_place(self):
        self.open_game()
        self.set_points([self.point(index, 1, 'best') for index in range(4)])
        result = self.page.evaluate("""async () => {
          const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
          const chart = document.querySelector('.reel-shell .game-chart');
          const marker = chart.querySelector('.mt-point[data-turn-index="0"][data-phase="before-draw"]');
          const card = chart.querySelector('.chart-pick');
          await wait(PANEL_REFRESH_MS + 50);
          moveQualityResults.points[0].category = 'blunder';
          refreshVisiblePanels();
          const ranAtOnce = deferredPanelRefresh === 0;
          refreshVisiblePanels(); refreshVisiblePanels();
          const queued = deferredPanelRefresh !== 0;
          await wait(PANEL_REFRESH_MS + 150);
          return {ranAtOnce, queued, caughtUp: deferredPanelRefresh === 0,
                  sameNodes: chart.isConnected && marker.isConnected && card.isConnected,
                  recolored: marker.classList.contains('grade-blunder')};
        }""")
        self.assertEqual(result, {'ranAtOnce': True, 'queued': True, 'caughtUp': True, 'sameNodes': True, 'recolored': True})

    def test_sliding_through_turns_has_the_page_to_itself(self):
        self.open_game()
        self.page.get_by_role('tab', name='Board').click()
        self.wait_for({'tab': 'move', 'panes': {'game': 0, 'move': 0}})
        self.page.evaluate("""() => {
          selectTurn(0);
          quacklePool = {hold() { window.held = true; }, release() { window.held = false; }, stop() {}};
          window.redraws = 0;
          const refresh = refreshMoveQualityPanel;
          refreshMoveQualityPanel = () => { window.redraws++; refresh(); };
          // The board on screen, square by square, against one drawn from scratch.
          window.sameBoard = () => {
            const shown = document.querySelector('.turn-panel .cp-board');
            const fresh = makeTurnBoard(currentReview.turns[currentTurnIndex], qualityPointForTurn(currentTurnIndex))[0].querySelector('.cp-board');
            return shown.isEqualNode(fresh);
          };
        }""")
        self.page.wait_for_timeout(700)  # the tab switch glides
        box = self.page.locator('#reviewPanel .turn-scrubber:visible').bounding_box()
        turns = self.page.evaluate('currentReview.turns.length')
        y, x = box['y'] + box['height'] / 2, lambda turn: box['x'] + box['width'] * (turn + .5) / turns
        cdp = self.context.new_cdp_session(self.page)
        touch = lambda kind, *points: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': px, 'y': y} for px in points]})
        touch('touchStart', x(0))
        for turn in (*range(1, turns), *range(turns - 2, -1, -1), turns - 1):
            touch('touchMove', x(turn))
            self.page.wait_for_function('turn => currentTurnIndex === turn', arg=turn)
            self.assertTrue(self.page.evaluate('sameBoard()'), 'turn %d' % (turn + 1))
        self.assertTrue(self.page.evaluate('held'), 'The engine starts nothing new during a slide')
        # Results that arrive wait for the finger to lift, however long the slide lasts.
        self.page.evaluate('refreshVisiblePanels()')
        self.page.wait_for_timeout(1800)
        self.assertEqual(self.page.evaluate('redraws'), 0)
        touch('touchEnd')
        self.page.wait_for_function('redraws > 0 && held === false')
        self.assertEqual(self.page.evaluate('currentTurnIndex'), turns - 1)
        self.assertTrue(self.page.evaluate('sameBoard()'))
        # Letting go mid-swipe keeps what is on screen: a new scrubber or card would cut the glide and blink.
        parts = "['.turn-scrubber', '.cp-board', '.alt-card'].map(part => document.querySelector('.reel-page[data-page=\"board\"] ' + part))"
        touch('touchStart', x(turns - 1))
        touch('touchMove', x(1))
        # On a slow phone the option cards come along once the finger pauses.
        self.page.wait_for_function("currentTurnIndex === 1 && document.querySelector('.alt-card').dataset.turnIndex === '1'")
        self.page.evaluate('window.shown = ' + parts)
        touch('touchEnd')
        self.page.wait_for_timeout(600)
        self.assertEqual(self.page.evaluate(parts + '.map((node, at) => node === shown[at])'), [True, True, True])
        self.assertEqual(self.page.locator('.turn-scrubber:visible .current').get_attribute('data-turn-index'), '1')
        # A last step that was never drawn is still part of the slide: no play drops in.
        touch('touchStart', x(1))
        self.page.evaluate('window.requestAnimationFrame = () => 0')
        touch('touchMove', x(2))
        touch('touchEnd')
        self.page.wait_for_function('currentTurnIndex === 2')
        self.assertTrue(self.page.evaluate('sameBoard()'))
        cdp.detach()

    def test_pages_out_of_sight_wait_until_the_turns_come_to_rest(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.get_by_role('tab', name='Board').click()
        self.page.wait_for_timeout(700)
        self.page.evaluate('selectTurn(0)')
        self.page.wait_for_function('!turnBehind.size')
        shown = lambda: self.page.evaluate('(%s)()' % self.SHOWN)
        # Nothing but the board moves in the same task as a tap on a later turn.
        taps = self.page.evaluate("""shown => { document.querySelector('.turn-scrubber .scrub-notch[data-turn-index="3"]').click(); return eval(shown)(); }""", '(%s)' % self.SHOWN)
        self.assertEqual([taps[part] for part in ('board', 'slider', 'options')], [3, 3, 3])
        self.assertEqual([taps[part] for part in ('chart', 'moves', 'details')], [0, 0, 0])
        self.page.wait_for_function('!turnBehind.size')
        self.assertEqual(set(shown().values()), {3})
        # The same in a slide, for as long as it lasts.
        cdp = self.context.new_cdp_session(self.page)
        box = self.page.locator('#reviewPanel .turn-scrubber:visible').bounding_box()
        turns = self.page.evaluate('currentReview.turns.length')
        point = lambda turn: [{'x': box['x'] + box['width'] * (turn + .5) / turns, 'y': box['y'] + box['height'] / 2}]
        touch = lambda kind, points: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': points})
        touch('touchStart', point(3))
        touch('touchMove', point(1))
        self.page.wait_for_function('currentTurnIndex === 1')
        self.page.wait_for_timeout(900)
        during = shown()
        self.assertEqual([during[part] for part in ('board', 'slider', 'options')], [1, 1, 1])
        self.assertEqual([during[part] for part in ('chart', 'moves', 'details')], [3, 3, 3])
        touch('touchEnd', [])
        self.page.wait_for_function('!sliding && !turnBehind.size')
        self.assertEqual(set(shown().values()), {1})
        # Move details is on the turn before it slides in from under the board.
        self.page.evaluate('selectTurn(4)')
        self.assertEqual(shown()['details'], 1)
        self.assertEqual(self.page.evaluate("""shown => new Promise(resolve => {
          const pane = document.querySelector('.reel-pane[data-pane="move"]');
          pane.classList.add('reel-moving');  // no snapping back
          pane.scrollTop += 12;
          requestAnimationFrame(() => requestAnimationFrame(() => resolve(eval(shown)().details)));
        })""", '(%s)' % self.SHOWN), 4)
        cdp.detach()

    def test_drags_follow_a_finger_while_another_rests_on_the_screen(self):
        self.open_game()
        cdp = self.context.new_cdp_session(self.page)
        rest = {'x': 200, 'y': 90, 'id': 1}
        touch = lambda kind, *points: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': list(points)})
        turns = self.page.evaluate('currentReview.turns.length')

        def slide(selector, turn_shown):
            box = self.page.locator(selector).bounding_box()
            finger = lambda turn, lift=0: {'x': box['x'] + box['width'] * (turn + .5) / turns, 'y': box['y'] + box['height'] / 2 + lift, 'id': 2}
            touch('touchStart', rest)
            touch('touchStart', rest, finger(0))
            for turn in range(1, turns):
                touch('touchMove', rest, finger(turn))
                self.page.wait_for_function('turn => (%s) === turn' % turn_shown, arg=turn)
            touch('touchEnd', rest)
            touch('touchEnd')
            self.page.wait_for_function('!sliding')
            self.assertEqual(self.page.evaluate(turn_shown), turns - 1)

        self.page.evaluate("document.querySelector('.reel-page[data-page=chart]').scrollIntoView()")
        self.page.wait_for_timeout(700)
        slide('.game-chart .mt-plot', "Number(document.querySelector('.game-chart .chart-pick').dataset.turnIndex)")
        self.page.get_by_role('tab', name='Board').click()
        self.page.wait_for_timeout(1200)
        self.page.evaluate('selectTurn(0)')
        slide('#reviewPanel .turn-scrubber:visible', 'currentTurnIndex')
        cdp.detach()

    def test_swiping_to_another_page_from_the_chart_keeps_the_picked_turn(self):
        self.open_game()
        cdp = self.context.new_cdp_session(self.page)
        self.page.evaluate("document.querySelector('.reel-page[data-page=chart]').scrollIntoView()")
        self.page.wait_for_timeout(700)
        picked = "document.querySelector('.game-chart .chart-pick').dataset.turnIndex"
        scrolled = "document.querySelector('.reel-pane.active').scrollTop"
        before, top = self.page.evaluate(picked), self.page.evaluate(scrolled)
        box = self.page.locator('.game-chart .mt-plot').bounding_box()
        for part in (.1, .9):  # one of the two is not the picked turn's own column
            x, y = box['x'] + box['width'] * part, box['y'] + box['height'] * .8
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
            for step in range(1, 13):
                cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x + step * 2, 'y': y - step * 20}]})
                self.page.wait_for_timeout(16)
            cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
            self.page.wait_for_function(f'top => {scrolled} > top + 100', arg=top)
            self.page.wait_for_timeout(700)
            self.assertEqual(self.page.evaluate(picked), before)
            self.page.evaluate("document.querySelector('.reel-page[data-page=chart]').scrollIntoView()")
            self.page.wait_for_timeout(900)
        cdp.detach()

    def test_swiping_back_from_all_options_follows_the_finger_and_holds_redraws(self):
        self.open_game()
        self.page.get_by_role('tab', name='Board').click()
        self.page.wait_for_timeout(1200)
        cdp = self.context.new_cdp_session(self.page)
        pane = "document.querySelector('.reel-pane[data-pane=move]')"
        touch = lambda kind, *points: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': list(points)})

        def open_options(scrolled):
            # A list longer than its page, so that it scrolls by itself.
            return self.page.evaluate("""([pane, scrolled]) => {
              const node = eval(pane), page = node.querySelector('.reel-page[data-page=options]');
              node.scrollTop = [...node.querySelectorAll(':scope > .reel-page')].slice(0, -1).reduce((sum, item) => sum + item.offsetHeight, 0);
              let list = page.querySelector('.moves-scroll');
              if (!list) { list = document.createElement('div'); list.className = 'moves-scroll'; page.querySelector('.reel-body').append(list); }
              list.style.cssText = 'flex:none;height:220px';
              if (!list.querySelector('.filler')) list.insertAdjacentHTML('beforeend', '<div class="filler" style="height:900px"></div>');
              list.scrollTop = scrolled;
              return new Promise(done => setTimeout(() => {
                const box = list.getBoundingClientRect();
                done({x: box.x + 80, y: box.y + 30, top: node.scrollTop, height: node.clientHeight});
              }, 700));
            }""", [pane, scrolled])

        at = open_options(0)
        touch('touchStart', {'x': at['x'], 'y': at['y']})
        for step in range(1, 11):
            touch('touchMove', {'x': at['x'], 'y': at['y'] + step * 12})
            self.page.wait_for_timeout(30)
        # The finger is still down: the page has moved with it, not ahead of it to the end.
        moved = at['top'] - self.page.evaluate(pane + '.scrollTop')
        self.assertGreater(moved, 60)
        self.assertLess(moved, 130)
        self.assertEqual(self.page.evaluate("""() => {
          const draw = refreshPositionPanel; let draws = 0;
          refreshPositionPanel = () => { draws++; };
          try { refreshVisiblePanels(); } finally { refreshPositionPanel = draw; }
          return draws;
        }"""), 0)
        touch('touchEnd')
        self.page.wait_for_timeout(1000)
        self.assertFalse(self.page.evaluate('pagesMoving()'))

        # In the middle of the list the same swipe scrolls the list, not the pages.
        at = open_options(400)
        # Both ends go on, so both fade; the top fade starts under the list's own header.
        self.assertEqual(self.page.evaluate("""() => {
          const list = document.querySelector('.moves-scroll'), style = getComputedStyle(list);
          return ['--fade-above', '--fade-below'].map(name => style.getPropertyValue(name)).concat(style.scrollbarWidth);
        }"""), ['28px', '28px', 'none'])
        touch('touchStart', {'x': at['x'], 'y': at['y']})
        for step in range(1, 11):
            touch('touchMove', {'x': at['x'], 'y': at['y'] + step * 12})
            self.page.wait_for_timeout(16)
        touch('touchEnd')
        self.page.wait_for_timeout(700)
        self.assertAlmostEqual(self.page.evaluate(pane + '.scrollTop'), at['top'], delta=1)
        cdp.detach()

    def test_board_speed_button_paces_the_drop_and_is_remembered(self):
        self.open_game({'width': 360, 'height': 740})
        self.page.evaluate('CrossplayLayouts.showTab("move"); selectTurn(0)')
        speed = self.page.locator('.reel-shell .turn-controls .speed-button')
        expect(speed).to_have_text('1×')
        tops = self.page.evaluate("""() => [...new Set([...document.querySelectorAll('.reel-shell .turn-controls > *')]
          .filter(item => getComputedStyle(item).display !== 'none').map(item => Math.round(item.getBoundingClientRect().top)))]""")
        self.assertEqual(len(tops), 1, tops)
        durations = {}
        for label in ['2×', '4×', '½×', '1×']:
            speed.click()
            expect(speed).to_have_text(label)
            durations[label] = self.page.evaluate("""() => {
              selectTurn(0); selectTurn(1);
              const tile = document.querySelector('.reel-shell .turn-panel .cp-board.animate .tile.last-play');
              return Math.round(parseFloat(getComputedStyle(tile).animationDuration) * 1000);
            }""")
        self.assertEqual(durations, {'2×': 255, '4×': 128, '½×': 1020, '1×': 510})
        speed.click()
        self.assertEqual(self.page.evaluate("localStorage.getItem('crossplay.boardSpeed')"), '2')
        # The page reopens the same review after a reload.
        self.page.reload()
        expect(self.page.locator('.reel-shell .turn-controls .speed-button')).to_have_text('2×', timeout=15000)
        self.assertEqual(self.page.evaluate('AUTOPLAY_DELAY / boardSpeed'), 1200)
        self.page.evaluate("setBoardSpeed(1)")

    def test_game_switcher_has_room_for_descenders(self):
        self.open_game()
        for width, height in ((390, 844), (1280, 800)):
            self.page.set_viewport_size({'width': width, 'height': height})
            size = self.page.locator('.reel-shell .game-switcher').evaluate("""select => {
              const style = getComputedStyle(select);
              return { room: select.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom),
                       font: parseFloat(style.fontSize) };
            }""")
            # The select clips its text to this room; a line needs about 1.2 times the font size.
            self.assertGreaterEqual(size['room'], size['font'] * 1.4, width)

    def test_skins_recolor_the_review_and_are_remembered(self):
        self.open_game()
        paper = lambda: self.page.evaluate('getComputedStyle(document.body).backgroundColor')
        html = self.page.locator('html')
        expect(html).to_have_attribute('data-skin', 'sage')
        expect(html).to_have_attribute('data-theme', 'light')
        default = paper()
        menu = self.page.locator('.reel-shell .review-topbar .skin-menu')
        menu.locator('summary').click()
        menu.locator('[data-skin-choice="wood"]').click()
        menu.locator('[data-theme-choice="dark"]').click()
        expect(html).to_have_attribute('data-skin', 'wood')
        expect(html).to_have_attribute('data-theme', 'dark')
        expect(menu.locator('[data-skin-choice="wood"]')).to_have_attribute('aria-pressed', 'true')
        expect(menu.locator('[data-theme-choice="dark"]')).to_have_attribute('aria-pressed', 'true')
        dark = paper()
        self.assertNotEqual(dark, default)
        self.assertEqual(self.page.evaluate("[localStorage.getItem('crossplay.skin'), localStorage.getItem('crossplay.theme')]"),
                         ['wood', 'dark'])
        self.page.evaluate('renderReview()')
        self.assertEqual(paper(), dark)
        # The classic layout keeps the default colors.
        self.page.evaluate("CrossplayLayouts.set('classic')")
        self.assertEqual(paper(), default)
        self.page.evaluate("CrossplayLayouts.set('auto'); CrossplaySkins.set('sage'); CrossplaySkins.setTheme('light')")
        self.assertEqual(paper(), default)

    def test_classic_layout_can_still_be_chosen(self):
        self.open_game()
        self.page.evaluate("CrossplayLayouts.set('classic')")
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(0)
        expect(self.page.locator('#reviewPanel > .review-body')).to_have_count(1)
        expect(self.page.locator('.game-hero')).to_be_hidden()
        self.page.evaluate("CrossplayLayouts.set('auto')")
        expect(self.page.locator('#reviewPanel.reel-shell')).to_have_count(1)

    def test_return_to_games_restores_scrolling_for_a_long_catalog(self):
        self.open_game()
        self.page.evaluate('''() => {
          const source = games.find(game => game.status === 'completed');
          games = Array.from({length: 30}, (_, index) => ({...source,
            id: 'synthetic-catalog-' + index, opponent: 'Synthetic Player ' + index}));
        }''')
        self.page.get_by_role('button', name='← All games').click()
        expect(self.page.locator('.game-card')).to_have_count(30)
        review_browser.settle_screen(self.page)
        self.page.mouse.move(200, 700)
        self.page.mouse.wheel(0, 1200)
        # On phones the list scrolls inside its own card; on a desktop the page does.
        self.page.wait_for_function('gamesPage.scrollTop > 0', timeout=2000)
        self.page.set_viewport_size(DESKTOP)
        expect(self.page.locator('body')).to_have_attribute('data-review-layout', 'desktop')
        self.assertNotEqual(self.page.evaluate('getComputedStyle(document.documentElement).overflowY'), 'hidden')
        self.page.mouse.wheel(0, 1200)
        self.page.wait_for_function('scrollY > 0', timeout=2000)

    def test_resizing_between_phone_and_desktop_keeps_page_navigation_active(self):
        self.open_game(DESKTOP)
        self.page.set_viewport_size(PHONE)
        expect(self.page.locator('body')).to_have_attribute('data-review-layout', 'phone')
        expect(self.page.get_by_role('tab', name='Game', exact=True)).to_have_attribute('aria-selected', 'true')
        # Phones have no page dots; Page Down steps to the next page.
        self.page.locator('.reel-page[data-page="summary"] .reel-card').click(position={'x': 5, 'y': 5})
        self.page.keyboard.press('PageDown')
        self.wait_for({'tab': 'game', 'panes': {'game': 1, 'move': 0}})
        self.page.set_viewport_size(DESKTOP)
        expect(self.page.locator('body')).to_have_attribute('data-review-layout', 'desktop')
        expect(self.page.locator('.reel-pane.active')).to_have_attribute('data-pane', 'desk')
        self.page.get_by_role('button', name='Page 2: Game', exact=True).click()
        self.wait_for({'tab': 'desk', 'panes': {'desk': 1}})

    def test_phone_tabs_support_keyboard_navigation(self):
        self.open_game()
        game = self.page.get_by_role('tab', name='Game', exact=True)
        board = self.page.get_by_role('tab', name='Board', exact=True)
        game.focus()
        for key, target in [('ArrowRight', board), ('ArrowRight', game), ('ArrowLeft', board),
                            ('Home', game), ('End', board)]:
            self.page.keyboard.press(key)
            expect(target).to_be_focused()
            expect(target).to_have_attribute('aria-selected', 'true')
        expect(board).to_have_attribute('tabindex', '0')
        expect(game).to_have_attribute('tabindex', '-1')

    def test_narrow_desktop_playback_controls_fit_their_labels(self):
        self.open_game({'width': 1366, 'height': 768})
        for view in ('after', 'before'):
            with self.subTest(view=view):
                self.page.evaluate('view => {boardView = view; renderReview()}', view)
                controls = self.page.locator('.turn-controls')
                for button in controls.locator('button').all():
                    label = button.text_content()
                    geometry = button.evaluate('''node => ({width: node.clientWidth, height: node.clientHeight,
                        scrollWidth: node.scrollWidth, scrollHeight: node.scrollHeight})''')
                    self.assertLessEqual(geometry['scrollWidth'], geometry['width'], label)
                    self.assertLessEqual(geometry['scrollHeight'], geometry['height'], label)


if __name__ == '__main__':
    unittest.main()
