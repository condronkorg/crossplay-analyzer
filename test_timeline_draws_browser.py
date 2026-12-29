"""Move and physical rack-draw inspection on the unified timelines. Synthetic games only."""
import re
import unittest

from playwright.sync_api import expect

import test_layouts_browser as layouts


class TimelineDrawsBrowserTest(unittest.TestCase):
    setUpClass = classmethod(layouts.ReviewLayoutsTest.setUpClass.__func__)
    setUp = layouts.ReviewLayoutsTest.setUp
    tearDown = layouts.ReviewLayoutsTest.tearDown
    route_request = layouts.ReviewLayoutsTest.route_request
    use_saved_analysis = layouts.ReviewLayoutsTest.use_saved_analysis
    connect = layouts.ReviewLayoutsTest.connect
    open_game = layouts.ReviewLayoutsTest.open_game
    review_layout = 'auto'

    def open_draw_history(self, size=layouts.PHONE):
        self.open_game(size)
        self.page.evaluate('''() => {
          currentReview.turns = currentReview.turns.map((turn, index) => ({...turn,
            action: [0, 3, 4].includes(index) ? 'CAT 8G 10' : index === 1 ? 'swap -- 0' : 'PASS 0',
            rack: [0, 3, 4].includes(index) ? 'CATERS?' : 'AEIRST?',
            rack_after: [0, 3, 4].includes(index) ? 'ERS?ING' : index === 1 ? 'AEIRSTZ' : 'AEIRST?',
            swapped_tiles: index === 1 ? '?' : null,
            bag_count: 86, grid: Array(15).fill('.'.repeat(15))
          }));
          // Private mover odds deliberately disagree with the both-racks position odds.
          moveQualityResults = {state:'running', points:[
            {turnIndex:0, category:'best', loss:0, playedWin:.91, bestWin:.91,
              draw:{beforeWin:.91, afterWin:.96, drawCount:3}},
            {turnIndex:1, category:'blunder', loss:15, playedWin:.20, bestWin:.35,
              draw:{beforeWin:.20, afterWin:.90, drawCount:1}},
            {turnIndex:2, category:'mistake', loss:6, playedWin:.40, bestWin:.46,
              draw:{beforeWin:.40, afterWin:.99, drawCount:7}},
            {turnIndex:3, category:'inaccuracy', loss:3, playedWin:.60, bestWin:.63,
              draw:{beforeWin:.60, afterWin:.95, drawCount:3}},
            {turnIndex:4, category:'best', loss:0, playedWin:.70, bestWin:.70,
              draw:{beforeWin:.70, afterWin:.98, drawCount:3}},
            {turnIndex:5, category:'unrated', reason:'Pass'}
          ]};
          trendResults = syntheticTrendFromPoints(currentReview, {state:'running', points:[
            {x:0, phase:'before-draw', mine:31}, {x:0, phase:'after-draw', mine:73},
            {x:1, phase:'before-draw', mine:46}, {x:1, phase:'after-draw', mine:58},
            {x:2, phase:'before-draw', mine:52}, {x:3, phase:'before-draw', mine:61},
            {x:4, phase:'before-draw', mine:77}, {x:5, phase:'before-draw', mine:81}
          ]}, {firstMine:true, afterWin:.54});
          // Both pending forms occur in saved/in-flight timelines. Neither is a measurement.
          trendResults.turns[3].hasDraw = true;
          trendResults.turns[3].draw = {mine:null};
          trendResults.turns[4].hasDraw = false;
          trendResults.turns[4].draw = trendResults.turns[4].move;
          // Stale metadata must not invent a physical refill after a pass.
          trendResults.turns[5].hasDraw = true;
          trendResults.turns[5].draw = {mine:99};
          renderReview();
        }''')

    def marker(self, chart, index, phase):
        marker = chart.locator('.mt-point[data-turn-index="%s"][data-phase="%s"]' % (index, phase))
        self.assertEqual(marker.count(), 1, 'Missing %s marker for turn %s' % (phase, index))
        return marker

    def show_chart(self):
        self.page.evaluate('CrossplayLayouts.showPage(1, "game")')
        return self.page.locator('.game-chart')

    def test_game_chart_opens_the_selected_move_with_its_starting_rack(self):
        self.open_draw_history()
        chart = self.show_chart()
        marker = self.marker(chart, 0, 'before-draw')
        marker.click()
        expect(self.page.get_by_role('tab', name='Board')).to_have_attribute('aria-selected', 'true')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('0')
        expect(self.page.locator('.cp-board')).to_have_attribute('aria-label', 'Board after turn 1')
        expect(self.page.locator('.board-rack.rack-mine .rack-tile2 b')).to_have_text(list('CATERS') + [''])
        expect(self.page.get_by_text('Open on board', exact=True)).to_have_count(0)

        chart = self.show_chart()
        self.marker(chart, 1, 'before-draw').press('Enter')
        expect(self.page.get_by_role('tab', name='Board')).to_have_attribute('aria-selected', 'true')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('1')
        expect(self.page.locator('.board-rack.rack-theirs .rack-tile2 b')).to_have_text(list('AEIRST') + [''])

    def test_board_move_and_explicit_draw_show_their_respective_racks(self):
        self.open_draw_history(layouts.DESKTOP)
        chart = self.page.locator('.move-timeline')
        rack = self.page.locator('.board-rack.rack-mine .rack-tile2 b')
        self.page.evaluate('CrossplayLayouts.showPage(1, "desk")')
        self.marker(self.page.locator('.game-chart'), 0, 'before-draw').click()
        self.page.wait_for_function("""document.querySelector('.reel-pane[data-pane="desk"]').scrollTop <= 1""")
        expect(rack).to_have_text(list('CATERS') + [''])
        self.marker(chart, 0, 'after-draw').click()
        expect(rack).to_have_text(list('ERS') + [''] + list('ING'))

        # While dragging back to the move, the rack follows the preview before release.
        start = self.marker(chart, 0, 'after-draw').bounding_box()
        end = self.marker(chart, 0, 'before-draw').bounding_box()
        self.page.mouse.move(start['x'] + start['width'] / 2, start['y'] + start['height'] / 2)
        self.page.mouse.down()
        self.page.mouse.move(end['x'] + end['width'] / 2, end['y'] + end['height'] / 2, steps=5)
        expect(rack).to_have_text(list('CATERS') + [''])
        self.page.mouse.up()

    def test_both_timelines_plot_move_and_refill_position_odds(self):
        self.open_draw_history()
        for selector in ('.game-chart', '.move-timeline'):
            chart = self.page.locator(selector)
            for index, phase, top in [(0, 'before-draw', '69%'), (0, 'after-draw', '27%'),
                                      (1, 'before-draw', '54%'), (1, 'after-draw', '42%')]:
                with self.subTest(chart=selector, turn=index, phase=phase):
                    marker = self.marker(chart, index, phase)
                    # A value that has just arrived glides into place, so wait for it to settle.
                    marker.evaluate('''(node, top) => new Promise((resolve, reject) => {
                      const end = performance.now() + 3000;
                      const check = () => node.style.top === top ? resolve() : performance.now() > end ? reject(new Error(node.style.top)) : requestAnimationFrame(check);
                      check(); })''', top)
                    self.assertEqual(marker.evaluate('node => node.style.top'), top)

    def test_move_card_shows_the_refill_and_draw_markers_are_passive(self):
        self.open_draw_history()
        chart = self.show_chart()
        self.marker(chart, 0, 'before-draw').click()
        card = chart.locator('.chart-pick')
        expect(card).to_have_attribute('data-turn-index', '0')
        expect(card).to_have_attribute('data-phase', 'before-draw')
        expect(card.locator('.chart-pick-win-values').first).to_have_text('54% → 31%')
        # The card shows what the player drew next, from the actual rack.
        expect(card.locator('.chart-pick-draw')).to_contain_text('Then drew')
        expect(card.locator('.draw-new .rack-tile')).to_have_text(['I', 'N', 'G'])
        expect(card.locator('.draw-kept .rack-tile')).to_have_text(['E', 'R', 'S', '?'])
        # Refill markers are drawn but cannot be picked.
        draw = self.marker(chart, 1, 'after-draw')
        expect(draw).to_have_class(re.compile(r'\bmt-passive\b'))
        for name in ('Previous chart turn', 'Next chart turn'):
            box = chart.get_by_role('button', name=name, exact=True).bounding_box()
            self.assertGreaterEqual(box['width'], 36)
            self.assertGreaterEqual(box['height'], 36)
    def test_pending_physical_refills_never_reuse_move_or_private_odds(self):
        self.open_draw_history()
        chart = self.show_chart()
        for index in (3, 4):
            with self.subTest(turn=index):
                for selector in ('.game-chart', '.move-timeline'):
                    expect(self.marker(self.page.locator(selector), index, 'after-draw')).to_have_class(re.compile(r'\bmt-unknown\b'))

    def test_passes_have_no_refill_marker_despite_private_or_stale_metadata(self):
        self.open_draw_history()
        for selector in ('.game-chart', '.move-timeline'):
            chart = self.page.locator(selector)
            for index in (2, 5):
                with self.subTest(chart=selector, turn=index):
                    self.marker(chart, index, 'before-draw')
                    expect(chart.locator('.mt-point[data-turn-index="%s"][data-phase="after-draw"]' % index)).to_have_count(0)

    def test_chart_names_every_grade_including_inaccuracy(self):
        self.open_draw_history()
        chart = self.show_chart()
        legend = self.page.locator('.game-chart .mt-legend')
        expect(legend.locator('.mt-legend-grades .mt-key')).to_have_text(['Best', 'Excellent', 'Inaccuracy', 'Mistake', 'Blunder', 'Early estimate'])
        expect(self.marker(chart, 3, 'before-draw')).to_have_class(re.compile(r'\bgrade-inaccuracy\b'))
        for index, label in [(0, 'Best'), (1, 'Blunder'), (2, 'Mistake'), (3, 'Inaccuracy')]:
            self.show_chart()
            self.marker(chart, index, 'before-draw').click()
            expect(chart.locator('.chart-pick-grade')).to_have_text(label)

    def test_keyboard_selection_works_after_drag_and_the_pick_survives_redraw(self):
        self.open_draw_history()
        chart = self.show_chart()
        box = chart.locator('.mt-plot').bounding_box()
        y = box['y'] + box['height'] / 2
        self.page.mouse.move(box['x'] + box['width'] * .5 / 6, y)
        self.page.mouse.down()
        self.page.mouse.move(box['x'] + box['width'] * 1.85 / 6, y, steps=10)
        self.page.mouse.up()
        # Drags pick moves only, never the refill between them.
        expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', '1')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'before-draw')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('1')
        self.show_chart()
        self.marker(chart, 0, 'before-draw').press('Enter')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', '0')
        self.page.evaluate('refreshMoveQualityPanel(); refreshTrendPanel(); renderReview()')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', '0')
        expect(chart.locator('.chart-pick-win-values').first).to_have_text('54% → 31%')
    def test_alternative_preview_overrides_draw_labels_then_restores_the_draw(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate("selectTimelineTurn(2, 'after-draw'); CrossplayLayouts.showPage(1, 'move')")
        rack = self.page.locator('.board-rack.rack-mine .rack-tile2 b')
        expect(rack).to_have_text(list('EINRSUA'))
        self.page.locator('.reel-page[data-page="detail"] .preview-best-move').click()
        levels = self.page.locator('.win-change')
        expect(levels.locator('.level-after small')).to_have_text('Preview')
        expect(levels.locator('.level-best')).to_contain_text('On board')
        expect(rack).to_have_text([''] + list('EINRSU'))
        self.page.locator('.preview-best-move').click()
        expect(levels.locator('.level-after small')).to_have_text('After draw')
        expect(rack).to_have_text(list('EINRSUA'))

    def test_chart_turn_arrows_step_through_moves(self):
        self.open_draw_history()
        chart = self.show_chart()
        selector = chart.get_by_role('combobox', name='Chart turn', exact=True)
        selector.select_option('0')
        expect(self.page.get_by_role('tab', name='Board')).to_have_attribute('aria-selected', 'true')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('0')
        self.show_chart()
        expect(chart.get_by_role('button', name='Previous chart turn', exact=True)).to_be_disabled()
        chart.get_by_role('button', name='Next chart turn', exact=True).click()
        expect(selector).to_have_value('1')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'before-draw')
        expect(self.page.get_by_role('combobox', name='Select game turn')).to_have_value('1')
        self.show_chart()
        chart.get_by_role('button', name='Previous chart turn', exact=True).click()
        expect(selector).to_have_value('0')

    def test_chart_control_focus_survives_an_analysis_update(self):
        self.open_draw_history()
        chart = self.show_chart()
        self.page.evaluate('pickChartTurn(0)')
        control = chart.get_by_role('button', name='Next chart turn', exact=True)
        control.focus()
        self.page.evaluate("moveQualityResults.points[0].category = 'inaccuracy'; refreshMoveQualityPanel()")
        expect(control).to_be_focused()
    def test_dense_timeline_center_clicks_select_the_nearest_turn_and_phase(self):
        self.open_draw_history()
        self.page.set_viewport_size({'width': 320, 'height': 900})
        self.page.evaluate("""() => {
          const turn = currentReview.turns[0];
          currentReview.turns = Array.from({length:80}, (_,index) => ({...turn, mine:index%2===0}));
          moveQualityResults.points = currentReview.turns.map((_,turnIndex) => ({...moveQualityResults.points[0],turnIndex}));
          trendResults = syntheticTrendFromPoints(currentReview, {state:'done',points:
            currentReview.turns.flatMap((_,x)=>[{x,phase:'before-draw',mine:31},{x,phase:'after-draw',mine:73}])});
          renderReview();
        }""")
        for index in (20, 40, 60):
            for phase in ('before-draw',):
                with self.subTest(turn=index, phase=phase):
                    chart = self.show_chart()
                    box = self.marker(chart, index, phase).bounding_box()
                    self.page.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2)
                    expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', str(index))
                    expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', phase)

    def test_chart_arrows_move_keyboard_focus_to_the_board_controls(self):
        self.open_draw_history()
        chart = self.show_chart()
        selector = chart.get_by_role('combobox', name='Chart turn', exact=True)
        selector.select_option('1')
        self.show_chart()
        chart.get_by_role('button', name='Previous chart turn', exact=True).focus()
        self.page.keyboard.press('Enter')
        expect(selector).to_have_value('0')
        expect(self.page.locator('.turn-controls')).to_be_focused()
        self.show_chart()
        selector.select_option('4')
        self.show_chart()
        chart.get_by_role('button', name='Next chart turn', exact=True).focus()
        self.page.keyboard.press('Enter')
        expect(selector).to_have_value('5')
        expect(self.page.locator('.turn-controls')).to_be_focused()

if __name__ == '__main__':
    unittest.main()
