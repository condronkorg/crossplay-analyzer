"""Background failures explain the affected work and preserve successful moves."""

import unittest

from playwright.sync_api import expect

import test_review_browser as review_browser


class BackgroundRetryBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request

    def test_completed_analysis_shows_reasons_without_claiming_work_is_running(self):
        result = self.page.evaluate('''() => {
          const q = getReviewQueue(); q.concurrency = 0;
          q.ids = ['unrated', 'save', 'load'];
          q.contexts.set('unrated', {review:{id:'unrated',opponent:'<b>Opponent</b>'},
            states:['done','done'], cache:{}, quality:{points:[
              {turnIndex:0,category:'unrated',retryable:false,reason:'Missing recorded swap tiles.'},
              {turnIndex:1,category:'unrated',retryable:true,reason:'Worker failed <script>bad()</script>'}]}});
          q.contexts.set('save', {review:{id:'save',opponent:'Save Opponent'},
            states:['done'],cache:{saveError:'Save permission denied'},quality:{points:[]}});
          q.errors.set('load', 'Saved review could not load');
          updateBackgroundStatus();
          return {text:byId('backgroundStatus').textContent,
            unsafe:byId('backgroundStatus').querySelectorAll('script,b').length,
            retryVisible:byId('refreshButton').dataset.look === 'recalculate'};
        }''')
        self.assertIn('2 unrated', result['text'])
        self.assertIn('3 games need recalculating', result['text'])
        self.assertIn('Unrated moves have no win estimate', result['text'])
        self.assertIn('Turn 1', result['text'])
        self.assertIn('Missing recorded swap tiles.', result['text'])
        self.assertIn('Turn 2', result['text'])
        self.assertIn('Worker failed <script>bad()</script>', result['text'])
        self.assertIn('Save permission denied', result['text'])
        self.assertIn('Saved review could not load', result['text'])
        self.assertNotIn('Keep this page open to continue', result['text'])
        self.assertEqual(result['unsafe'], 0)
        self.assertTrue(result['retryVisible'])

    def test_save_only_retry_saves_without_restarting_successful_turns(self):
        result = self.page.evaluate('''async () => {
          const q = getReviewQueue(); q.concurrency = 0;
          const context = {review:{id:'saved',opponent:'Saved Opponent',turns:[]},
            states:['done'],cache:{saveError:'Offline'},quality:{points:[{turnIndex:0,playedWin:.7}]}};
          q.ids=['saved'];q.contexts.set('saved',context);
          let saved=0;
          flushAnalysisSave=async()=>{saved++;context.cache.saveError=null;};
          updateBackgroundStatus();
          void recalculateFailedGames();
          await Promise.resolve();
          return {saved,state:context.states[0],win:context.quality.points[0].playedWin,
            retryVisible:byId('refreshButton').dataset.look === 'recalculate'};
        }''')
        self.assertEqual(result['saved'], 1)
        self.assertEqual(result['state'], 'done')
        self.assertEqual(result['win'], .7)
        self.assertFalse(result['retryVisible'])

    def test_paused_work_is_not_reported_as_a_finished_pass(self):
        text = self.page.evaluate('''() => {
          const q=getReviewQueue(); q.concurrency=0; q.ids=['paused'];
          q.contexts.set('paused',{review:{id:'paused'},states:['pending'],paused:true,cache:{}});
          updateBackgroundStatus(); return byId('backgroundStatus').textContent;
        }''')
        self.assertIn('Analysis paused', text)
        self.assertNotIn('Analysis pass finished', text)
        self.assertNotIn('Keep this page open to continue', text)

    # Opens the games list with every engine request failing until `window.engineWorks` is set.
    LOAD_FAILING = '''async ({fail, turns}) => {
      window.engineWorks = false;
      window.requests = [];
      const real = workerRequest;
      workerRequest = async (type, ...rest) => {
        if (type !== 'evaluatePolicyState' && type !== 'simulatePerfectInfo') requests.push(type);
        if (!engineWorks && fail.includes(type)) throw new Error('Engine stopped');
        return real(type, ...rest);
      };
      const id = games[0].id, load = api;
      api = async (path, options) => {
        const value = await load(path, options);
        if (Array.isArray(value.games)) value.games = value.games.filter(game => game.id === id);  // Recalculate also lists the games again
        if (path.endsWith('/review')) { value.stored_analysis = null; value.turns = value.turns.slice(-turns); }
        return value;
      };
      games = [games[0]];
      resetBackgroundAnalysis();
      getReviewQueue().add(games);
      return id;
    }'''

    def failing_game(self, fail, turns=1):
        self.page.goto(self.base_url)
        self.connect()
        self.page.wait_for_function('games.length > 0')
        return self.page.evaluate(self.LOAD_FAILING, {'fail': fail, 'turns': turns})

    connect = review_browser.ReviewBrowserTest.connect

    def recalculate(self):
        return self.page.get_by_role('button', name='Recalculate', exact=True)

    def test_retry_hides_the_failure_while_the_turn_runs_again(self):
        result = self.page.evaluate('''() => {
          const q = getReviewQueue(); q.concurrency = 0; q.ids = ['game'];
          q.contexts.set('game', {review:{id:'game',opponent:'Opponent',turns:[]}, states:['error','done'], error:'Engine stopped',
            cache:{}, quality:{points:[{turnIndex:0,category:'unrated',retryable:true,reason:'Engine stopped'},{turnIndex:1,playedWin:.5}]}});
          updateBackgroundStatus();
          const read = () => ({text:byId('backgroundStatus').textContent, card:gameAnalysisProgress('game').kind,
            shown:byId('refreshButton').dataset.look === 'recalculate'});
          const before = read();
          void recalculateFailedGames();
          return {before, after:read()};
        }''')
        self.assertTrue(result['before']['shown'])
        self.assertIn('1 game needs recalculating', result['before']['text'])
        self.assertEqual(result['before']['card'], 'error')
        self.assertFalse(result['after']['shown'])
        self.assertNotIn('need', result['after']['text'])
        self.assertNotEqual(result['after']['card'], 'error')

    def test_retry_that_fails_again_says_so(self):
        result = self.page.evaluate('''async () => {
          const q = getReviewQueue(); q.ids = ['old']; q.load = async () => { throw new Error('Game not found'); };
          q.pump();
          const settled = async () => { while (q.running || !q.errors.size) await new Promise(r => setTimeout(r, 5)); };
          await settled();
          const before = byId('backgroundStatus').textContent;
          void recalculateFailedGames();
          await settled();
          return {before, after:byId('backgroundStatus').textContent};
        }''')
        self.assertNotIn('did not fix this', result['before'])
        self.assertIn('did not fix this', result['after'])
        self.assertIn('Game not found', result['after'])

    def test_old_error_is_cleared_when_every_turn_is_done(self):
        result = self.page.evaluate('''() => {
          const q = getReviewQueue(); q.concurrency = 0; q.ids = ['game'];
          q.contexts.set('game', {review:{id:'game',opponent:'Opponent',turns:[]}, states:['done'], error:'Engine stopped',
            cache:{}, quality:{points:[{turnIndex:0,playedWin:.5}]}});
          updateBackgroundStatus();
          const shown = () => byId('refreshButton').dataset.look === 'recalculate';
          const before = shown();
          void recalculateFailedGames();
          return {before, after:shown()};
        }''')
        self.assertEqual(result, {'before': True, 'after': False})

    def test_refresh_drops_the_error_of_turns_it_runs_again(self):
        result = self.page.evaluate('''() => {
          const q = getReviewQueue(); q.concurrency = 0; q.ids = ['game'];
          q.contexts.set('game', {review:{id:'game',opponent:'Opponent',turns:[{bag_count:50}]}, states:['error'], error:'Engine stopped',
            cache:{pending:new Map()}, quality:{points:[]}});
          const kept = suspendAnalysisForRefresh().contexts.get('game');
          return {error:kept.error, state:kept.states[0]};
        }''')
        self.assertEqual(result, {'error': None, 'state': 'pending-preview'})

    def test_failed_win_chart_is_offered_and_retried(self):
        self.failing_game(['evaluatePolicyState'])
        self.page.wait_for_function("[...getReviewQueue().contexts.values()][0]?.trend?.state === 'error'", timeout=90000)
        expect(self.recalculate()).to_be_visible()
        expect(self.page.locator('#backgroundStatus')).to_contain_text('Win chance chart failed: Engine stopped')
        graded = self.page.evaluate('requests.length')
        self.page.evaluate('engineWorks = true')
        self.recalculate().click()
        self.page.wait_for_function("[...getReviewQueue().contexts.values()][0].trend.state === 'done'", timeout=90000)
        expect(self.recalculate()).to_have_count(0)
        self.assertEqual(self.page.evaluate('requests.length'), graded)

    def test_failed_moves_finish_after_a_retry(self):
        self.failing_game(['simulateReview'])
        expect(self.recalculate()).to_be_visible(timeout=90000)
        self.page.evaluate('engineWorks = true')
        self.recalculate().click()
        self.page.wait_for_function("analysisProgress([...getReviewQueue().contexts.values()][0]).done", timeout=90000)
        expect(self.recalculate()).to_have_count(0)
