"""Unfinished games pick up what the phone app or another tab saved to the same account."""

import unittest

import test_review_browser as review_browser


class SharedAnalysisBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request

    def test_unfinished_games_take_over_newer_saved_results(self):
        result = self.page.evaluate('''async () => {
          persistenceEnabled = true;
          const queue = getReviewQueue(); queue.concurrency = 0;
          const make = (id, results, cache = {}) => ({id, paused: false, openingState: 'pending-preview', owner: analysisOwner(),
            review: {id, opponent: id, turns: [{}]}, states: ['pending'],
            cache: {results, pending: new Map(), errors: new Map(), owner: analysisOwner(), ...cache}, quality: {points: []}, trend: null});
          analysisProgress = countAnalysisProgress = context => ({refined: context.id === 'refined', busy: false});
          updateBackgroundStatus = () => {};
          makeReviewContext = review => ({...make(review.id, {...review.stored_analysis.turn_analyses}), review});
          const shown = [], saves = [];
          syncVisibleContext = context => shown.push(context.id);
          runHindsightTimeline = async () => {};
          queue.contexts.clear(); queue.ids = [];
          const one = {a: 1}, two = {a: 1, b: 1};
          const before = {newer: make('newer', one), same: make('same', two), refined: make('refined', one),
            unsaved: make('unsaved', {a: 1, c: 1}, {unsaved: {c: 1}}), failed: make('failed', one, {saveError: 'Offline'}), open: make('open', one)};
          for (const [id, context] of Object.entries(before)) queue.contexts.set(id, context);
          const openReview = currentReview = before.open.review;
          const loaded = [];
          api = async (route, options) => {
            const id = route.split('/')[1];
            if (options.method === 'PUT') { saves.push([id, JSON.parse(options.body).turn_analyses]); return {}; }
            loaded.push(id);
            return {stored_analysis: {version: ANALYSIS_VERSION, turn_analyses: two}};
          };
          await pickUpSavedAnalysis();
          await analysisSaveQueue;
          const same = currentReview === openReview && queue.contexts.get('open').review === openReview;
          currentReview = null;
          return {loaded: loaded.sort(), same, shown, saves, results: Object.keys(queue.contexts.get('unsaved').cache.results).sort(),
            replaced: Object.keys(before).filter(id => queue.contexts.get(id) !== before[id]).sort(),
            stopped: Object.keys(before).filter(id => before[id].cancelled).sort()};
        }''')
        self.assertEqual(result, {
            'loaded': ['failed', 'newer', 'open', 'same', 'unsaved'], 'same': True, 'shown': ['open'],
            'saves': [['unsaved', {'c': 1}]], 'results': ['a', 'b', 'c'],
            'replaced': ['newer', 'open', 'unsaved'], 'stopped': ['newer', 'open', 'unsaved']})


if __name__ == '__main__':
    unittest.main()
