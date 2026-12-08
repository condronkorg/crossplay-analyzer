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

    def open_draw_history(self):
        self.open_game()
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
        self.page.evaluate('CrossplayLayouts.showPage(2, "game")')
        return self.page.locator('.game-chart')

    def test_both_timelines_plot_move_and_refill_position_odds(self):
        self.open_draw_history()
        for selector in ('.game-chart', '.move-timeline'):
            chart = self.page.locator(selector)
            for index, phase, top in [(0, 'before-draw', '69%'), (0, 'after-draw', '27%'),
                                      (1, 'before-draw', '54%'), (1, 'after-draw', '42%')]:
                with self.subTest(chart=selector, turn=index, phase=phase):
                    marker = self.marker(chart, index, phase)
                    self.assertEqual(marker.evaluate('node => node.style.top'), top)

    def test_draw_card_uses_actual_tiles_and_large_phase_controls(self):
        self.open_draw_history()
        chart = self.show_chart()
        self.marker(chart, 0, 'after-draw').click()
        card = chart.locator('.chart-pick')
        expect(card).to_have_attribute('data-phase', 'after-draw')
        expect(card).to_contain_text('Rack draw')
        expect(card.locator('.chart-pick-win-values')).to_have_text('31% → 73%')
        expect(card.locator('.draw-new .rack-tile')).to_have_text(['I', 'N', 'G'])
        expect(card.locator('.draw-kept .rack-tile')).to_have_text(['E', 'R', 'S', '?'])
        for name in ('Inspect recorded move', 'Inspect rack draw'):
            button = chart.get_by_role('button', name=name, exact=True)
            expect(button).to_be_visible()
            box = button.bounding_box()
            self.assertGreaterEqual(box['width'], 44)
            self.assertGreaterEqual(box['height'], 44)
        chart.get_by_role('button', name='Inspect recorded move', exact=True).click()
        expect(card).to_have_attribute('data-phase', 'before-draw')
        expect(card.locator('.chart-pick-win-values')).to_have_text('54% → 31%')
        chart.get_by_role('button', name='Inspect rack draw', exact=True).click()
        expect(card).to_have_attribute('data-phase', 'after-draw')

    def test_board_draw_selection_pins_phase_and_survives_refresh(self):
        self.open_draw_history()
        self.page.get_by_role('tab', name='Board', exact=True).click()
        chart = self.page.locator('.move-timeline')
        self.marker(chart, 1, 'after-draw').click()
        self.assertEqual(self.page.evaluate('currentTurnIndex'), 1)
        self.assertEqual(self.page.evaluate('reviewChartPins.get(currentReview)'), {'x': 1, 'phase': 'after-draw'})
        expect(chart.locator('.mt-point.current')).to_have_attribute('data-phase', 'after-draw')
        expect(self.page.locator('.board-winbar')).to_have_attribute('aria-label', re.compile(r'Win chance for You: 58%'))
        self.page.evaluate('refreshMoveQualityPanel(); refreshTrendPanel(); renderReview()')
        expect(chart.locator('.mt-point.current')).to_have_attribute('data-phase', 'after-draw')
        expect(self.page.locator('.board-winbar')).to_have_attribute('aria-label', re.compile(r'Win chance for You: 58%'))

    def test_pending_physical_refills_never_reuse_move_or_private_odds(self):
        self.open_draw_history()
        chart = self.show_chart()
        for index in (3, 4):
            with self.subTest(turn=index):
                for selector in ('.game-chart', '.move-timeline'):
                    expect(self.marker(self.page.locator(selector), index, 'after-draw')).to_have_class(re.compile(r'\bmt-unknown\b'))
                self.marker(chart, index, 'after-draw').click()
                card = chart.locator('.chart-pick')
                expect(card).to_have_attribute('data-phase', 'after-draw')
                expect(card.locator('.chart-pick-win-values')).not_to_contain_text('%')

    def test_passes_have_no_refill_marker_despite_private_or_stale_metadata(self):
        self.open_draw_history()
        for selector in ('.game-chart', '.move-timeline'):
            chart = self.page.locator(selector)
            for index in (2, 5):
                with self.subTest(chart=selector, turn=index):
                    self.marker(chart, index, 'before-draw')
                    expect(chart.locator('.mt-point[data-turn-index="%s"][data-phase="after-draw"]' % index)).to_have_count(0)

    def test_chart_text_hides_inaccuracy_but_keeps_other_grades_and_colors(self):
        self.open_draw_history()
        chart = self.show_chart()
        for selector in ('.game-chart', '.move-timeline'):
            legend = self.page.locator(selector + ' .mt-legend')
            for label in ('Best', 'Mistake', 'Blunder'):
                expect(legend).to_contain_text(label)
            expect(legend).not_to_contain_text('Inaccuracy')
            point = self.marker(self.page.locator(selector), 3, 'before-draw')
            expect(point).to_have_class(re.compile(r'\bgrade-inaccuracy\b'))
            self.assertNotIn('Inaccuracy', point.get_attribute('title') or '')
            self.assertNotIn('Inaccuracy', point.get_attribute('aria-label') or '')
        self.marker(chart, 3, 'before-draw').click()
        expect(chart.locator('.chart-pick')).not_to_contain_text('Inaccuracy')
        for index, label in [(0, 'Best'), (1, 'Blunder'), (2, 'Mistake')]:
            self.marker(chart, index, 'before-draw').click()
            expect(chart.locator('.chart-pick-grade')).to_have_text(label)

    def test_initial_draw_and_same_turn_scrubbing_keep_the_board_phase(self):
        self.open_draw_history()
        chart = self.show_chart()
        self.marker(chart, 0, 'opening').click()
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'opening')
        expect(chart.locator('.chart-pick-win-values')).to_have_text('— → 54%')
        chart.locator('.chart-pick-open').click()
        expect(self.page.locator('.board-winbar')).to_have_attribute('aria-label', re.compile(r'Win chance for You: 54%'))
        expect(self.page.locator('.turn-panel .cp-board .tile')).to_have_count(0)
        self.page.wait_for_function("Math.abs(document.querySelector('.reel-track').scrollLeft - document.querySelector('.reel-track').clientWidth) < 1")
        box = self.page.locator('.move-timeline .mt-plot').bounding_box()
        y = box['y'] + box['height'] / 2
        self.page.mouse.move(box['x'] + box['width'] * .1 / 6, y)
        self.page.mouse.down()
        self.page.mouse.move(box['x'] + box['width'] * .5 / 6, y, steps=8)
        self.page.wait_for_function("reviewChartPins.get(currentReview)?.phase === 'before-draw'")
        self.assertGreater(self.page.locator('.turn-panel .cp-board .tile').count(), 0,
                           'The board must follow a same-turn opening-to-move drag before release')
        self.page.mouse.up()

    def test_keyboard_selection_works_after_drag_and_draw_selection_survives_redraw(self):
        self.open_draw_history()
        chart = self.show_chart()
        box = chart.locator('.mt-plot').bounding_box()
        y = box['y'] + box['height'] / 2
        self.page.mouse.move(box['x'] + box['width'] * .5 / 6, y)
        self.page.mouse.down()
        self.page.mouse.move(box['x'] + box['width'] * 1.85 / 6, y, steps=10)
        self.page.mouse.up()
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'after-draw')
        self.marker(chart, 0, 'before-draw').press('Enter')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', '0')
        chart.get_by_role('button', name='Inspect rack draw', exact=True).click()
        self.page.evaluate('refreshMoveQualityPanel(); refreshTrendPanel(); renderReview()')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'after-draw')
        expect(chart.locator('.chart-pick-win-values')).to_have_text('31% → 73%')

    def test_alternative_preview_overrides_draw_labels_then_restores_the_draw(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate("selectTimelineTurn(2, 'after-draw'); CrossplayLayouts.showPage(1, 'move')")
        self.page.locator('.reel-page[data-page="detail"] .preview-best-move').click()
        levels = self.page.locator('.win-change')
        expect(levels.locator('.level-after small')).to_have_text('Preview')
        expect(levels.locator('.level-best')).to_contain_text('On board')
        self.page.locator('.preview-best-move').click()
        expect(levels.locator('.level-after small')).to_have_text('After draw')

    def test_chart_turn_arrows_reach_the_initial_draw_and_first_move(self):
        self.open_draw_history()
        chart = self.show_chart()
        selector = chart.get_by_role('combobox', name='Chart turn', exact=True)
        selector.select_option('opening')
        chart.get_by_role('button', name='Next chart turn', exact=True).click()
        expect(selector).to_have_value('0')
        expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', 'before-draw')
        chart.get_by_role('button', name='Previous chart turn', exact=True).click()
        expect(selector).to_have_value('opening')
        expect(chart.get_by_role('button', name='Previous chart turn', exact=True)).to_be_disabled()

    def test_phase_control_focus_survives_an_analysis_update(self):
        self.open_draw_history()
        chart = self.show_chart()
        self.marker(chart, 0, 'before-draw').click()
        control = chart.get_by_role('button', name='Inspect rack draw', exact=True)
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
        chart = self.show_chart()
        for index in (20, 40, 60):
            for phase in ('before-draw', 'after-draw'):
                with self.subTest(turn=index, phase=phase):
                    box = self.marker(chart, index, phase).bounding_box()
                    self.page.mouse.click(box['x'] + box['width']/2, box['y'] + box['height']/2)
                    expect(chart.locator('.chart-pick')).to_have_attribute('data-turn-index', str(index))
                    expect(chart.locator('.chart-pick')).to_have_attribute('data-phase', phase)

    def test_same_turn_drag_leaves_the_manual_before_view_before_release(self):
        self.open_draw_history()
        self.page.evaluate("selectTimelineTurn(0); CrossplayLayouts.showTab('move')")
        self.page.locator('.turn-controls .board-view-button').click()
        expect(self.page.locator('.turn-panel .cp-board .tile')).to_have_count(0)
        box = self.page.locator('.move-timeline .mt-plot').bounding_box()
        y = box['y'] + box['height']/2
        self.page.mouse.move(box['x'] + box['width'] * .35/6, y)
        self.page.mouse.down()
        self.page.mouse.move(box['x'] + box['width'] * .6/6, y, steps=8)
        self.page.wait_for_function("timelineDrag?.selection?.phase === 'before-draw' && timelineDrag.frame === 0")
        self.assertGreater(self.page.locator('.turn-panel .cp-board .tile').count(), 0)
        self.page.mouse.up()

    def test_chart_arrow_boundaries_keep_focus_on_the_turn_selector(self):
        self.open_draw_history()
        chart = self.show_chart()
        selector = chart.get_by_role('combobox', name='Chart turn', exact=True)
        selector.select_option('0')
        chart.get_by_role('button', name='Previous chart turn', exact=True).focus()
        self.page.keyboard.press('Enter')
        expect(selector).to_have_value('opening')
        expect(selector).to_be_focused()
        selector.select_option('4')
        chart.get_by_role('button', name='Next chart turn', exact=True).focus()
        self.page.keyboard.press('Enter')
        expect(selector).to_have_value('5')
        expect(selector).to_be_focused()


if __name__ == '__main__':
    unittest.main()
