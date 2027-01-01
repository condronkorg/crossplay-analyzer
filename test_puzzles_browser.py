"""Puzzles, the page beside Games and Stats. The rules have node tests in test_puzzles.js."""
import re
import unittest

from playwright.sync_api import expect

import test_layouts_browser as layouts
import test_player_stats_browser as player_stats
import test_review_browser as review_browser

# One analyzed game with one mistake: CAT (45%) where CRATE wins 60%. Few samples, so the engine checks quickly.
ANALYZED = """async () => {
  const queue = getReviewQueue();
  queue.pump = () => {};
  const review = await api('games/mockgame01/review');
  const context = makeReviewContext(review, analysisOwner()), turn = review.turns[0];
  const move = (tiles, score, win) => ({action: 'place', position: '8G', tiles, score, win, equity: score, staticEquity: score, samples: 16, leave: ''});
  const result = {seed: 7, iterationsCompleted: 16, bagCount: 86, moves: [move('CRATE', 9, .6), move('CAT', 5, .45)], staticMoves: []};
  const read = context.cache.get.bind(context.cache);
  context.cache.get = (asked, kind) => asked === turn && kind === 'review' ? result : read(asked, kind);
  queue.contexts.set('mockgame01', context);
  const progress = gameAnalysisProgress;
  gameAnalysisProgress = id => id === 'mockgame01' ? {kind: 'done', label: 'Analyzed', fraction: 1} : progress(id);
  renderPlayerStats();
}"""


class PuzzlesBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    open_list = player_stats.PlayerStatsBrowserTest.open_list
    review_layout = 'auto'

    def open_puzzles(self, size=layouts.PHONE):
        self.open_list(size)
        self.page.locator('#puzzlesTab').click()
        self.page.wait_for_function('gamesPager.page === "puzzles"')

    def open_puzzle(self, size=layouts.PHONE):
        self.open_puzzles(size)
        self.page.evaluate(ANALYZED)
        self.page.locator('.pz-row').click()
        expect(self.page.locator('.pz-screen')).to_be_visible()
        expect(self.page.locator('.pz-beat')).to_have_text('Beat CAT · 5 · 45.0% to win')

    def place_word(self, word, column=7):
        before = self.page.locator('.pz-loose').count()
        for index, letter in enumerate(word):
            self.page.locator('.pz-rack [data-tile]', has_text=letter).first.click()
            self.page.locator(f'.pz-board [data-coord="{chr(64 + column + index)}8"]').click()
            expect(self.page.locator('.pz-loose')).to_have_count(before + index + 1)

    def test_mistakes_appear_once_a_game_is_analyzed(self):
        self.open_puzzles()
        expect(self.page.locator('.pz-row')).to_have_count(0)
        expect(self.page.locator('#puzzlesPage')).to_contain_text('2 games still to analyze')
        self.page.evaluate(ANALYZED)
        expect(self.page.locator('.pz-row')).to_have_count(1)
        expect(self.page.locator('.pz-loss')).to_have_text('−15.0')
        expect(self.page.locator('#puzzlesPage')).to_contain_text('1 game still to analyze')
        self.page.evaluate("gamesView.opponent = 'Demo River'; renderGames()")
        expect(self.page.locator('.pz-row')).to_have_count(0)

    def test_the_best_play_solves_a_puzzle_and_stays_solved_after_a_reload(self):
        self.open_puzzle()
        self.place_word('CRATE')
        self.page.locator('.pz-keys .pz-play').click()
        expect(self.page.locator('.pz-result')).to_contain_text('Best')
        expect(self.page.locator('.pz-result')).to_contain_text('+15.0 pp on CAT')
        self.assertTrue(self.page.evaluate('CrossplayPuzzlePage.back()'))
        expect(self.page.locator('.pz-screen')).to_be_hidden()
        expect(self.page.locator('.pz-row')).to_have_class('pz-row pz-solved')
        self.assertFalse(self.page.evaluate('CrossplayPuzzlePage.back()'))
        self.page.reload()
        expect(self.page.locator('.game-card').first).to_be_visible()
        self.page.evaluate(ANALYZED)
        expect(self.page.locator('.pz-row')).to_have_class('pz-row pz-solved')

    def test_the_engine_checks_plays_the_review_did_not_try(self):
        self.open_puzzle(layouts.DESKTOP)
        self.place_word('RCT')
        self.page.locator('.pz-keys .pz-play').click()
        expect(self.page.locator('.pz-beat')).to_have_text('RCT isn’t a word', timeout=60000)
        self.page.locator('.pz-keys', has_text='Recall').get_by_text('Recall').click()
        self.place_word('CRUST')
        self.page.locator('.pz-keys .pz-play').click()
        expect(self.page.locator('.pz-result')).to_contain_text('CRUST', timeout=60000)
        tried = self.page.evaluate("CrossplayPuzzlePage.puzzles[0].options.find(item => item.word === 'CRUST')")
        self.assertEqual(tried['position'], '8G')
        self.assertTrue(0 < tried['win'] < 100)
        # It is remembered with the puzzle.
        self.assertEqual(self.page.evaluate("JSON.parse(localStorage['crossplay.puzzles'])['mockgame01-0'].more.map(item => item.word)"), ['CRUST'])

    def test_a_swap_is_checked_too(self):
        self.open_puzzle()
        self.page.locator('.pz-keys').get_by_text('Swap').click()
        self.page.locator('.pz-rack [data-tile]', has_text='U').click()
        self.page.locator('.pz-keys .pz-play').click()
        expect(self.page.locator('.pz-result')).to_contain_text('Swap U', timeout=60000)

    def test_random_opens_another_puzzle_still_to_solve(self):
        self.open_puzzles()
        # Three puzzles, the middle one solved.
        self.page.evaluate("localStorage['crossplay.puzzles'] = JSON.stringify({two: {tries: 1, hints: 0, solved: true, solvedOn: 1, win: 60}})")
        self.page.reload()
        expect(self.page.locator('.game-card').first).to_be_visible()
        self.page.evaluate('''() => {
          const made = CrossplayPuzzles.fromGame;
          CrossplayPuzzles.fromGame = (...args) => made(...args).flatMap(puzzle => ['one', 'two', 'three'].map(id => ({...puzzle, id})));
        }''')
        self.page.evaluate(ANALYZED)
        self.page.locator('#puzzlesTab').click()
        expect(self.page.locator('.pz-row')).to_have_count(3)
        self.page.locator('.pz-random').click()
        title = self.page.locator('.pz-title strong')
        expect(title).to_have_text(re.compile('Puzzle [13] of 3'))
        for _ in range(4):
            other = 'Puzzle 3 of 3' if title.inner_text() == 'Puzzle 1 of 3' else 'Puzzle 1 of 3'
            self.page.locator('.pz-top [aria-label="Random puzzle"]').click()
            expect(title).to_have_text(other)

    def test_one_puzzle_has_no_random_button(self):
        self.open_puzzle()
        expect(self.page.locator('.pz-top [aria-label="Random puzzle"]')).to_be_disabled()
        self.page.evaluate('CrossplayPuzzlePage.back()')
        expect(self.page.locator('.pz-go')).to_be_visible()
        expect(self.page.locator('.pz-random')).to_have_count(0)

    def test_opening_a_game_closes_the_puzzle(self):
        self.open_puzzle()
        self.page.evaluate("void openGame('mockgame02')")
        expect(self.page.locator('body.game-open')).to_have_count(1)
        expect(self.page.locator('.pz-screen')).to_be_hidden()


if __name__ == '__main__':
    unittest.main()
