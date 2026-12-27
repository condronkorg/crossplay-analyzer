"""Analysis tuning: your own grading rules used across the review. The rules have node tests in test_move_grading.js."""
import re
import unittest

from playwright.sync_api import expect

import test_layouts_browser as layouts
import test_review_browser as review_browser

TURN = 2  # yours

# Best and the move played both win 99% of the time, and Best ends 10 points further ahead.
DECIDED = '''index => {
  const context = contextFor(currentReview), turn = currentReview.turns[index];
  const option = (move, win, points) => ({...move, score: 5, win, equity: points, staticEquity: points, margin: points, leave: ''});
  const moves = [option({action: 'pass', position: '', tiles: ''}, .99, 5), option(CrossplayReview.playedMove(turn), .99, 30),
    option({action: 'place', position: 'A1', tiles: 'TEA'}, .99, 40)];
  const result = {simulated: true, iterationsCompleted: 277, bagCount: turn.bag_count, moves, selected: moves[1], best: moves[1], bestStaticEquity: 40};
  context.cache.results[context.cache.key(turn, 'review')] = result;
  const point = {...qualityPointFromResult(index, turn, result), provisional: false};
  context.quality = {...context.quality, points: context.quality.points.filter(item => item.turnIndex !== index).concat(point).sort((a, b) => a.turnIndex - b.turnIndex)};
  syncVisibleContext(context);
  window.savedPoint = JSON.stringify(point);
  selectTurn(index); renderReview();
}'''


class AnalysisTuningTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    use_saved_analysis = review_browser.ReviewBrowserTest.use_saved_analysis
    open_game = layouts.ReviewLayoutsTest.open_game
    review_layout = 'auto'

    def grade(self):
        return self.page.evaluate('index => [gradeLabel(qualityPointForTurn(index)), qualityPointForTurn(index).loss]', TURN)

    def open_decided(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate(DECIDED, TURN)

    def test_a_saved_tuning_regrades_the_review_and_reset_brings_the_defaults_back(self):
        self.open_decided()
        start = self.grade()
        self.assertEqual(start, ['Excellent', 0])
        tune = self.page.locator('.tuning-open')
        expect(tune).to_have_text('Tune')
        expect(self.page.locator('.points-key')).to_have_count(0)
        tune.click()
        expect(self.page.locator('#tuningSave')).to_be_disabled()
        self.page.locator('[data-preset="points"]').click()
        expect(self.page.locator('#tuningState')).to_have_text('Changes not saved yet')
        self.assertEqual(self.grade(), start)  # nothing changes until it is saved
        self.page.locator('#tuningSave').click()
        expect(self.page.locator('#tuningState')).to_have_text('Your tuning is in use')
        self.assertEqual(self.grade(), ['Inaccuracy', 4])
        self.page.locator('#tuningClose').click()
        expect(self.page.locator('#tuningScreen')).to_be_hidden()
        expect(tune).to_have_text('Custom tuning')
        # The diamond is beside the grade, never on the chart's or the turn slider's marks.
        expect(self.page.locator('.move-cell[data-turn-index="%d"] .pts-pip' % TURN)).to_have_class(re.compile(r'\bpts-changed\b'))
        expect(self.page.locator(':is(.mt-point, .player-mark, .mt-legend):is(.pts-changed, .pts-counted, :has(.pts-changed))')).to_have_count(0)
        # The options are listed in the tuned order, and Move details shows the sum.
        rows = self.page.locator('.moves-table tbody tr')
        self.assertEqual([rows.nth(at).locator('td').last.inner_text() for at in range(3)], ['0.0', '4.0', '9.9'])
        expect(rows.first).to_contain_text('TEA')
        expect(rows.nth(1)).to_contain_text('Played')
        expect(self.page.locator('.move-stats')).to_contain_text('10.0 pts × 100% ÷ 2.5')
        expect(self.page.locator('.md-section:has([data-explain="grade-sum"]) .md-row').last).to_have_text('Grade changedExcellent→Inaccuracy')
        # What is saved with the game keeps the default grade.
        self.assertTrue(self.page.evaluate('index => JSON.stringify(contextFor(currentReview).quality.points.find(p => p.turnIndex === index)) === savedPoint', TURN))
        self.assertIsNotNone(self.page.evaluate("localStorage.getItem('crosscheck.grading')"))
        tune.click()
        self.page.locator('#tuningReset').click()
        self.assertEqual(self.grade(), start)
        self.assertIsNone(self.page.evaluate("localStorage.getItem('crosscheck.grading')"))
        self.page.locator('.tuning-undo').click()
        self.assertEqual(self.grade(), ['Inaccuracy', 4])

    def test_move_details_show_points_by_default_and_the_low_chance_sum_when_tuned(self):
        self.open_decided()
        details = self.page.locator('.move-stats')
        expect(details.locator('.md-compare')).to_contain_text('Points')
        expect(details).not_to_contain_text('How it was graded')
        self.page.evaluate("useTuning({...CrosscheckGrading.REVIEW, share: 50})")
        expect(details).to_contain_text('Extra near 0% or 100%')
        expect(details).not_to_contain_text('Points lost')
        expect(details).not_to_contain_text('Grade changed')  # the same grade as the defaults
        details.locator('[data-explain="grade-share"]').click()
        expect(self.page.locator('.explain-sheet')).to_contain_text('half of your chance to win')

    def test_an_analysis_saved_before_final_margins_is_graded_on_estimated_points(self):
        self.open_decided()
        self.page.evaluate('''index => {
          const context = contextFor(currentReview), turn = currentReview.turns[index];
          turn.bag_count = 12;
          const result = context.cache.get(turn, 'review') || context.cache.results[Object.keys(context.cache.results).at(-1)];
          for (const move of result.moves) delete move.margin;
          context.cache.results[context.cache.key(turn, 'review')] = result;
          useTuning(CrosscheckGrading.preset('points'));
        }''', TURN)
        self.assertEqual(self.grade(), ['Inaccuracy', 4])
        expect(self.page.locator('.move-stats')).to_contain_text('≈10.0 pts × 100% ÷ 2.5')


if __name__ == '__main__':
    unittest.main()
