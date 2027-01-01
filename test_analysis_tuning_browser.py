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

    def test_blowout_regrades_cached_moves_when_before_win_probability_arrives(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate("""index => {
          const context = contextFor(currentReview), turn = currentReview.turns[index];
          Object.assign(turn, {mover_score: 301, other_score: 220});
          window.blowoutFixture = (mine, provisional = false) => {
            const turns = [...(context.trend?.turns || [])];
            turns[index] = {...turns[index], before: {mine, provisional}};
            context.trend = {...context.trend, turns};
            syncVisibleContext(context);
          };
        }""", TURN)
        self.page.evaluate(DECIDED.replace("score: 5", "score: points").replace("tiles: 'TEA'}, .99,", "tiles: 'TEA'}, .95,"), TURN)
        self.page.evaluate("blowoutFixture(99.99, true)")
        self.assertTrue(self.page.evaluate('index => qualityPointForTurn(index).provisional', TURN))
        self.page.evaluate("blowoutFixture(99.99)")
        self.assertEqual(self.grade(), ['Best', 0])
        self.assertFalse(self.page.evaluate('index => qualityPointForTurn(index).provisional', TURN))
        wpa = self.page.evaluate("""() => makeGameOverview(currentReview)
          .querySelector('.overview-wpa-average').textContent""")
        self.page.evaluate("blowoutFixture(100)")
        self.assertEqual(self.grade(), ['Inaccuracy', 4])
        expect(self.page.locator('.moves-table tbody tr').first).to_contain_text('TEA')
        expect(self.page.locator('.move-stats')).to_contain_text('Move score')
        self.assertIn('10 points more', self.page.evaluate("""index =>
          makeChartPick(currentReview, index).querySelector('.chart-pick-best').textContent""", TURN))
        self.assertEqual(self.page.evaluate("""() => makeGameOverview(currentReview)
          .querySelector('.overview-wpa-average').textContent"""), wpa)
        self.assertEqual(self.page.evaluate('index => qualityPointForTurn(index).winLoss', TURN), 0)
        self.assertTrue(self.page.evaluate('index => JSON.stringify(contextFor(currentReview).quality.points.find(p => p.turnIndex === index)) === savedPoint', TURN))
        self.page.evaluate("openTuning()")
        expect(self.page.locator('#set-blowoutLead')).to_have_value('80')
        self.page.locator('#set-blowoutLead').fill('81')
        self.assertEqual(self.grade(), ['Inaccuracy', 4])
        self.page.locator('#tuningSave').click()
        self.assertEqual(self.grade(), ['Best', 0])
        self.page.locator('#tuningReset').click()
        self.assertEqual(self.grade(), ['Inaccuracy', 4])

    def test_blowout_grades_leave_win_chance_displays_alone(self):
        self.use_saved_analysis()
        self.open_game()
        self.page.evaluate('index => { Object.assign(currentReview.turns[index], {mover_score: 301, other_score: 220}); }', TURN)
        # Yours, 81 ahead. TEA scores 30, the move played and EAT 10 each, and a pass 0.
        self.page.evaluate(DECIDED.replace("score: 5", "score: move.tiles === 'TEA' ? 30 : move.action === 'pass' ? 0 : 10")
                           .replace("option({action: 'place', position: 'A1', tiles: 'TEA'}, .99, 40)]",
                                    "option({action: 'place', position: 'A1', tiles: 'TEA'}, .97, 40), option({action: 'place', position: 'A1', tiles: 'EAT'}, .98, 20)]"), TURN)
        # With both racks known EAT does best.
        self.page.evaluate("""() => { window.perfectWinOf = (turn, move) => !move ? null : move.tiles === 'EAT' ? 1 : .98; renderReview(); }""")
        shown = """index => {
          const turn = currentReview.turns[index], {moves} = altCandidates(turn), name = move => move.tiles || move.action;
          return {ranks: Object.fromEntries(moves.map((move, at) => [name(move), optionRank(turn, moves, at)])),
            fullInfo: fullInfoTopIndex(turn, moves, topOptionIndex(moves, turn)) >= 0,
            tags: document.querySelectorAll('.alt-fullinfo, .fullinfo-label').length > 0,
            unit: document.querySelector('.move-cell[data-turn-index="' + index + '"] .move-cell-lost small')?.textContent ?? '',
            lost: gameStatsFor(games.find(game => game.id === currentReview.id))?.stages?.[0],
            decision: summaryPlayers(currentReview)[0].lost};
        }"""
        before = self.page.evaluate(shown, TURN)
        self.assertEqual((before['fullInfo'], before['tags'], before['unit']), (True, True, ''))
        self.page.evaluate("""index => {
          const context = contextFor(currentReview), turns = [...context.trend.turns];  // and now certain to win
          turns[index] = {...turns[index], before: {mine: 100}};
          context.trend = {...context.trend, turns};
          syncVisibleContext(context); renderReview();
        }""", TURN)
        self.assertEqual(self.grade(), ['Mistake', 8])
        after = self.page.evaluate(shown, TURN)
        played = self.page.evaluate('index => CrossplayReview.playedMove(currentReview.turns[index]).tiles', TURN)
        self.assertEqual(after['ranks'], {'TEA': 1, played: 2, 'EAT': 2, 'pass': 4})
        self.assertEqual((after['fullInfo'], after['tags'], after['unit']), (False, False, 'pt'))
        self.assertEqual((after['lost'], after['decision']), (before['lost'], before['decision']))
        expect(self.page.locator('.md-compare')).to_contain_text('−20')

    def test_a_saved_tuning_regrades_the_review_and_reset_brings_the_defaults_back(self):
        self.open_decided()
        start = self.grade()
        self.assertEqual(start, ['Excellent', 0])
        tune = self.page.locator('.tuning-open')
        expect(tune).to_have_text('Tune')
        expect(self.page.locator('.tuning-key')).to_have_count(0)
        tune.click()
        expect(self.page.locator('#tuningSave')).to_be_disabled()
        self.page.locator('[data-preset="points"]').click()
        expect(self.page.locator('#tuningState')).to_have_text('Changes not saved yet')
        self.assertEqual(self.grade(), start)  # nothing changes until it is saved
        self.page.locator('#tuningSave').click()
        expect(self.page.locator('#tuningState')).to_have_text('Your tuning is in use')
        self.assertEqual(self.grade(), ['Inaccuracy', 3.2])
        self.page.locator('#tuningClose').click()
        expect(self.page.locator('#tuningScreen')).to_be_hidden()
        expect(tune).to_have_text('Custom tuning')
        # The diamond is beside the grade, never on the chart's or the turn slider's marks.
        expect(self.page.locator('.move-cell[data-turn-index="%d"] .tuning-pip' % TURN)).to_have_class(re.compile(r'\btuning-changed\b'))
        expect(self.page.locator(':is(.mt-point, .player-mark, .mt-legend):is(.tuning-changed, .tuning-counted, :has(.tuning-changed))')).to_have_count(0)
        # The options are listed in the tuned order, and Move details shows the sum.
        rows = self.page.locator('.moves-table tbody tr')
        self.assertEqual([rows.nth(at).locator('td').last.inner_text() for at in range(3)], ['0.0', '3.2', '9.9'])
        expect(rows.first).to_contain_text('TEA')
        expect(rows.nth(1)).to_contain_text('Played')
        expect(self.page.locator('.move-stats')).to_contain_text('(10.0 − 2) pts × 100% ÷ 2.5')
        expect(self.page.locator('.md-section:has([data-explain="grade-sum"]) .md-row').last).to_have_text('Grade changedExcellent→Inaccuracy')
        # What is saved with the game keeps the default grade.
        self.assertTrue(self.page.evaluate('index => JSON.stringify(contextFor(currentReview).quality.points.find(p => p.turnIndex === index)) === savedPoint', TURN))
        self.assertIsNotNone(self.page.evaluate("localStorage.getItem('crosscheck.grading')"))
        tune.click()
        self.page.locator('#tuningReset').click()
        self.assertEqual(self.grade(), start)
        self.assertIsNone(self.page.evaluate("localStorage.getItem('crosscheck.grading')"))
        self.page.locator('.tuning-undo').click()
        self.assertEqual(self.grade(), ['Inaccuracy', 3.2])

    def test_move_details_show_points_by_default_and_the_low_chance_sum_when_tuned(self):
        self.open_decided()
        details = self.page.locator('.move-stats')
        expect(details.locator('.md-compare')).to_contain_text('Points')
        expect(details).not_to_contain_text('How it was graded')
        self.page.evaluate("useTuning({...CrosscheckGrading.REVIEW, share: 50})")
        expect(details).to_contain_text('How it was graded')
        expect(details).not_to_contain_text('Extra near 0% or 100%')  # no win chance lost
        expect(details).not_to_contain_text('Points lost')
        expect(details).not_to_contain_text('Grade changed')  # the same grade as the defaults
        # The same turn with the move played at 95.5%.
        self.page.evaluate(DECIDED.replace('playedMove(turn), .99,', 'playedMove(turn), .955,').replace('best: moves[1]', 'best: moves[2]'), TURN)
        expect(details).to_contain_text('Extra near 0% or 100%')
        expect(details).to_contain_text('4.5× the losses')
        expect(self.page.locator('.md-regrade')).to_contain_text('Inaccuracy→Blunder')  # 3.5, and 9.2 more for the share
        details.locator('[data-explain="grade-share"]').click()
        expect(self.page.locator('.explain-sheet')).to_contain_text('half of your chance to win')

    def test_move_details_mark_a_loss_with_the_grade_it_would_earn(self):
        self.open_decided()
        def boxes():
            return self.page.evaluate("""() => [...document.querySelectorAll('.md-compare tbody .md-diff > *')].map(box =>
              box.textContent + ' ' + [...box.classList].filter(name => /^(grade|change)-(?!value)/.test(name)).join(' '))""")
        def lose(win):  # the move played wins this often instead of 99%
            self.page.evaluate(DECIDED.replace('playedMove(turn), .99,', 'playedMove(turn), %s,' % win).replace('best: moves[1]', 'best: moves[2]'), TURN)
        # The move played was Best: the same columns, both cards, and every difference in Best's purple.
        self.page.evaluate(DECIDED.replace("tiles: 'TEA'}, .99,", "tiles: 'TEA'}, .989,")
                           .replace('bestStaticEquity: 40', 'bestStaticEquity: 30'), TURN)
        self.assertEqual(boxes(), ['0.0 pp grade-best grade-top'] + ['0.0 grade-best grade-top'] * 2)
        expect(self.page.locator('.md-move-best')).to_contain_text('Same move')
        # The points gap is 10, less 2 for noise, at 2.5 points per pp: an Inaccuracy. Equity is read the same way.
        self.page.evaluate(DECIDED.replace('best: moves[1]', 'best: moves[2]'), TURN)
        self.assertEqual(boxes(), ['0.0 pp grade-best grade-top', '−10.0 grade-inaccuracy', '−10.0 grade-inaccuracy'])
        for win, expected in (('.98', '−1.0 pp grade-best'), ('.96', '−3.0 pp grade-inaccuracy'), ('.93', '−6.0 pp grade-mistake'), ('.8', '−19.0 pp grade-blunder')):
            lose(win)
            self.assertEqual(boxes()[0], expected)
        # A saved tuning's own limits move the grades, in the table and in the sum.
        lose('.96')
        self.page.evaluate("useTuning({...CrosscheckGrading.REVIEW, inaccuracy: 1, mistake: 2.5, blunder: 20})")
        self.assertEqual(boxes()[0], '−3.0 pp grade-mistake')
        expect(self.page.locator('.md-sum .chart-pick-grade')).to_have_text('Mistake')
        expect(self.page.locator('.md-sum .md-box')).to_have_class(re.compile('grade-mistake'))
        # A lead in points is a swing, not a loss, and a gap either way inside the noise is no grade.
        self.assertEqual(self.page.evaluate('[pointsGrade(5, 2), pointsGrade(1, 2), pointsGrade(-1.1, 2), pointsGrade(-200)]'),
                         ['change-up', 'change-flat', 'change-flat', 'grade-mistake'])

    def test_ahead_and_behind_are_judged_by_their_own_settings(self):
        self.open_decided()
        details = self.page.locator('.move-stats')
        self.page.evaluate("useTuning(CrosscheckGrading.preset('points'))")
        expect(details).to_contain_text('Custom tuning')
        expect(details).not_to_contain_text('· ahead')  # the same on both sides
        self.page.evaluate("useTuning(CrosscheckGrading.preset('sides'))")
        expect(details).to_contain_text('Custom tuning · ahead')
        expect(details).to_contain_text('(10.0 − 2) pts × 50% ÷ 2.5')
        self.assertEqual(self.grade(), ['Excellent', 1.6])
        self.page.locator('.tuning-open').click()
        behind = self.page.get_by_role('slider', name='Points count when behind')
        expect(behind).to_have_value('100')
        expect(self.page.get_by_role('slider', name='Points count when ahead')).to_have_value('50')

    def test_equal_scores_on_the_last_move_share_a_rank(self):
        self.open_decided()
        for left, played in ((1, '#2'), (2, '#3')):
            self.page.evaluate("""index => {
              const context = contextFor(currentReview), turn = Object.assign(currentReview.turns[index], {bag_count: 0, final_turns_remaining: %d});
              const option = (move, score) => ({...move, score, win: 0, equity: score, staticEquity: score, leave: ''});
              const moves = [option({action: 'place', position: 'A1', tiles: 'TEA'}, 26), option({action: 'place', position: 'A1', tiles: 'EAT'}, 24),
                option(CrossplayReview.playedMove(turn), 24)];
              context.cache.results[context.cache.key(turn, 'review')] = {simulated: true, iterationsCompleted: 277, bagCount: 0, moves, selected: moves[2],
                best: moves[0], bestStaticEquity: 26};
              selectTurn(index); renderReview();
            }""" % left, TURN)
            expect(self.page.locator('.alt-played .alt-rank')).to_have_text('Played · ' + played)
            expect(self.page.locator('.alt-option .alt-rank').filter(has_text=re.compile('^#2$'))).to_have_count(1)

    def test_moves_too_close_to_call_share_best(self):
        self.open_decided()
        self.page.evaluate("""() => {
          const result = contextFor(currentReview).cache.results;
          for (const { moves } of Object.values(result)) for (const move of moves || []) if (move.equity === 40) move.equity = 31.1;
          useTuning(CrosscheckGrading.preset('points'));
        }""")
        self.assertEqual(self.grade(), ['Best', 0])
        expect(self.page.locator('.move-stats')).to_contain_text('shared with TEA, too close to call')
        expect(self.page.locator('.md-regrade')).to_contain_text('Excellent→Best')
        expect(self.page.locator('.move-cell[data-turn-index="%d"] .tuning-pip' % TURN)).to_have_class(re.compile(r'\btuning-changed\b'))

    def test_a_grade_changed_without_points_is_marked_too(self):
        self.open_decided()
        self.page.evaluate(DECIDED.replace('playedMove(turn), .99,', 'playedMove(turn), .955,'), TURN)
        cell = self.page.locator('.move-cell[data-turn-index="%d"] .tuning-pip' % TURN)
        expect(cell).to_have_count(0)
        for share, role in ((60, 'changed'), (5, 'counted')):
            self.page.evaluate('share => useTuning({...CrosscheckGrading.REVIEW, share, shareBehind: share})', share)
            for pip in (cell, self.page.locator('.md-sum .tuning-pip'), self.page.locator('.md-pair .tuning-pip')):
                expect(pip).to_have_class(re.compile(r'\btuning-%s\b' % role))
            expect(self.page.locator('.md-regrade')).to_have_count(1 if role == 'changed' else 0)
        expect(self.page.locator('.move-list-panel .tuning-key')).to_contain_text('Counted, same grade · 1')

    def test_every_turn_shows_a_best_option(self):
        # A won game: ten options within half a point of each other, so the score picks Best. It is seventh by win
        # chance, the move played is ninth, and the last one does best with both racks known.
        self.open_decided()
        self.page.evaluate("""index => {
          const context = contextFor(currentReview), turn = currentReview.turns[index], key = context.cache.key(turn, 'review');
          const option = (move, at) => ({...move, score: at === 6 ? 40 : 10, win: .998 - at * .0004, equity: 20, staticEquity: 20, margin: 20, leave: ''});
          const moves = Array.from({length: 10}, (_, at) => option(at === 8 ? CrossplayReview.playedMove(turn)
            : {action: 'place', position: 'ABCDEFGHIJ'[at] + '1', tiles: 'TEA'}, at));
          const result = {...context.cache.results[key], moves, selected: moves[8], best: moves[6]};
          context.cache.results[key] = result;
          window.perfectWinOf = (_, move) => !move ? null : .5 + (moves.findIndex(item => candidateKey(item) === candidateKey(move)) === 9 ? .1 : 0);
          renderReview();
        }""", TURN)
        shown = """() => ({
          cards: [...document.querySelectorAll('.alt-option .alt-rank')].map(label => label.textContent),
          rows: [...document.querySelectorAll('.moves-table tbody tr')].map(row => Boolean(row.querySelector('.best-label')) && Boolean(row.querySelector('.grade-top')))})"""
        for settings in ('CrosscheckGrading.REVIEW', "{...CrosscheckGrading.preset('points'), gapEarly: 0}", '{...CrosscheckGrading.REVIEW, share: 50, shareBehind: 50}'):
            self.page.evaluate('useTuning(%s)' % settings)
            now = self.page.evaluate(shown)
            self.assertIn('Best', now['cards'][1:3], settings)
            self.assertTrue(any('Full-info best' in label for label in now['cards']), settings)
            self.assertTrue(now['rows'][0], settings)

    def test_an_analysis_saved_before_final_margins_can_get_exact_points(self):
        self.open_decided()
        self.page.evaluate("""index => {
          const context = contextFor(currentReview), turn = currentReview.turns[index];
          turn.bag_count = 12;
          const result = Object.values(context.cache.results).find(item => item.bestStaticEquity === 40);
          for (const move of result.moves) delete move.margin;
          context.cache.results[context.cache.key(turn, 'review')] = result;
          const progress = analysisProgress;
          window.analysisProgress = item => ({ ...progress(item), graded: true });  // the other turns don't matter here
          window.workerRequest = async (type, payload) => ({ moves: result.moves.map(move => ({ ...move, margin: move.equity === 40 ? 44 : move.equity })) });
          useTuning(CrosscheckGrading.preset('points'));
        }""", TURN)
        # Estimates 10 apart are too rough to tell the two moves apart.
        self.assertEqual(self.grade(), ['Best', 0])
        saved = self.page.evaluate("JSON.stringify(contextFor(currentReview).cache.results)")
        self.page.locator('.tuning-open').click()
        self.page.locator('#exactPoints').click()
        expect(self.page.locator('#exactPoints')).to_be_hidden()
        self.assertEqual([self.grade()[0], round(self.grade()[1], 6)], ['Inaccuracy', 3.2])  # 14 apart, less 6
        expect(self.page.locator('.move-stats')).to_contain_text('(14.0 − 6) pts × 100% ÷ 2.5')
        self.assertEqual(self.page.evaluate("JSON.stringify(contextFor(currentReview).cache.results)"), saved)


if __name__ == '__main__':
    unittest.main()
