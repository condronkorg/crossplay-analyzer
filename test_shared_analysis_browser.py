"""Unfinished games pick up what the phone app or another tab saved to the same account."""

import unittest

import test_review_browser as review_browser


class SharedAnalysisBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request

    def test_only_idle_unfinished_games_take_newer_saved_results(self):
        result = self.page.evaluate('''async () => {
          persistenceEnabled = true;
          const queue = getReviewQueue(); queue.concurrency = 0;
          const make = (id, results, state = 'pending', cache = {}) => ({id, paused: false, openingState: 'pending-preview',
            review: {id, opponent: id, turns: [{}]}, states: [state],
            cache: {results, pending: new Map(), errors: new Map(), ...cache}, quality: {points: []}, trend: null});
          countAnalysisProgress = context => ({refined: false, busy: context.states[0] === 'running'});
          analysisProgress = countAnalysisProgress;
          updateBackgroundStatus = () => {};
          queue.contexts.clear(); queue.ids = [];
          const one = {a: 1}, two = {a: 1, b: 1};
          const before = {newer: make('newer', one), same: make('same', two), working: make('working', one, 'running'),
            unsaved: make('unsaved', one, 'pending', {unsaved: {c: 1}}), open: make('open', one)};
          for (const [id, context] of Object.entries(before)) queue.contexts.set(id, context);
          currentReview = before.open.review;
          const loaded = [];
          queue.load = async id => { loaded.push(id); return make(id, two); };
          await pickUpSavedAnalysis();
          currentReview = null;
          return {loaded, replaced: Object.keys(before).filter(id => queue.contexts.get(id) !== before[id]),
            stopped: Object.keys(before).filter(id => before[id].cancelled)};
        }''')
        self.assertEqual(result, {'loaded': ['newer', 'same'], 'replaced': ['newer'], 'stopped': ['newer']})


if __name__ == '__main__':
    unittest.main()
