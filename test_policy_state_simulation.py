"""Real WASM checks for a fixed private-information policy over known states."""
from collections import Counter
import copy
import time
import unittest

import test_hindsight_simulation as hindsight_tests
import test_rack_draw_simulation as draw_tests
from crossplay_server import TILE_COUNTS


class PolicyStateSimulationTests(unittest.TestCase):
    setUpClass = classmethod(draw_tests.RackDrawSimulationTests.setUpClass.__func__)
    tearDownClass = classmethod(draw_tests.RackDrawSimulationTests.tearDownClass.__func__)
    state = hindsight_tests.HindsightSimulationTests.state
    PASS = dict(action='pass', position='', tiles='', score=0)

    def evaluate(self, state, policy=None, iterations=8, offset=0, count=8, seed=123456789):
        return self.page.evaluate('''([s,p,n,seed,o,c]) => {
          if(typeof testEngine.evaluatePolicyStateBatch !== 'function')return {error:'Policy API missing'};
          return testEngine.evaluatePolicyStateBatch(JSON.stringify(s),JSON.stringify(p),n,seed,o,c);
        }''', [state, [] if policy is None else policy, iterations, seed, offset, count])

    def valid(self, result, state, iterations=8, offset=0, count=8):
        self.assertFalse(result.get('error'), result)
        expected = dict(informationModel='private-best-state-v1',
                        policyVersion='private-best-state-v1/crossplay-endgame-v3/terminal-v1',
                        samples=count, completed=count, terminalSamples=count,
                        offset=offset, seed=123456789, iterationsRequested=iterations,
                        bagCount=state['bagCount'], finalTurnsRemaining=state['finalTurnsRemaining'],
                        plies=-1, playToEnd=True, simulationMode='play-to-end', simulated=True)
        for key, value in expected.items(): self.assertEqual(result.get(key), value, (key,result))
        self.assertEqual(result['win'], result['winSum']/count)
        self.assertTrue(0 <= result['win'] <= 1)
        return result

    def test_root_action_obeys_table_instead_of_hindsight_winner(self):
        state = self.state()
        result = self.valid(self.evaluate(state,[dict(state=state,move=self.PASS)]),state)
        self.assertEqual(result['win'],0)
        self.assertEqual(self.valid(self.evaluate(state),state)['win'],1)

    def test_table_applies_to_future_decisions_and_both_owner_orientations(self):
        state=self.state(); state.update(scores=[100,90],finalTurnsRemaining=2)
        reply={**state,'toMove':1,'finalTurnsRemaining':1}
        root_only=[dict(state=state,move=self.PASS)]
        both=root_only+[dict(state=reply,move=self.PASS)]
        self.assertEqual(self.valid(self.evaluate(state,root_only),state)['win'],0)
        self.assertEqual(self.valid(self.evaluate(state,both),state)['win'],1)
        def swap(s): return {**s,'racks':s['racks'][::-1],'scores':s['scores'][::-1],'toMove':1-s['toMove']}
        other=swap(state)
        policy=[dict(state=swap(p['state']),move=p['move']) for p in both]
        self.assertEqual(self.valid(self.evaluate(other,policy),other)['win'],0)

    def test_policy_activation_excludes_hidden_rack_and_duplicates_are_canonical(self):
        state=self.state(2)
        state['grid'][0]='..........G....'
        state.update(racks=['WEAFTUO','CDEIIKQ'],scores=[60,100])
        # The known root override wins here; the ordinary static root loses.
        drainer=dict(action='place',position='1N',tiles='OW',score=36)
        policy=[dict(state=state,move=drainer)]
        self.assertEqual(self.valid(self.evaluate(state),state)['win'],0)
        other={**state,'racks':[state['racks'][0],'CDEIKQZ']}
        expected=self.page.evaluate('''([s,m]) => testEngine.simulateKnownCandidateBatch(
          JSON.stringify(s),[m],8,123456789,0,8)''',[other,drainer])
        self.assertFalse(expected.get('error'),expected)
        result=self.valid(self.evaluate(other,policy),other)
        self.assertEqual(result['win'],1)
        self.assertEqual(self.valid(self.evaluate(other),other)['win'],0)
        self.assertEqual(result['win'],expected['moves'][0]['win'])
        duplicate={**other,'racks':[r[::-1] for r in other['racks']]}
        self.assertEqual(result,self.evaluate(other,policy+[dict(state=duplicate,move=drainer)]))
        conflict=self.evaluate(other,policy+[dict(state=duplicate,move=self.PASS)])
        self.assertTrue(conflict.get('error'),conflict)

    def test_pending_last_refill_matches_settled_state_with_same_policy(self):
        state=self.state(4)
        used,retained=state['racks'][0][:4],state['racks'][0][4:]
        grid=[list(row) for row in state['grid']]
        tiles=list(used)
        for row in grid:
            for col in range(15):
                if row[col]=='.' and tiles: row[col]=tiles.pop()
        state.update(grid=[''.join(row) for row in grid],racks=[retained,state['racks'][1]],toMove=1,
                     pendingDraw=dict(player=0,count=4,returnedTiles=''))
        available=Counter(TILE_COUNTS)
        available.subtract('?' if c.islower() else c for row in state['grid'] for c in row if c!='.')
        for rack in state['racks']: available.subtract(rack)
        settled={**state,'racks':[retained+''.join(sorted(available.elements())),state['racks'][1]],
                 'bagCount':0,'finalTurnsRemaining':2}
        del settled['pendingDraw']
        reply={**settled,'toMove':0,'finalTurnsRemaining':1}
        policy=[dict(state=settled,move=self.PASS),dict(state=reply,move=self.PASS)]
        pending=self.valid(self.evaluate(state,policy),state)
        fixed=self.valid(self.evaluate(settled,policy),settled)
        self.assertEqual(pending['settledBagCount'],0)
        self.assertEqual(pending['winSum'],fixed['winSum'])

    def test_split_offsets_policy_order_and_rack_order_are_deterministic(self):
        state=self.state(8)
        policy=[dict(state=state,move=self.PASS)]
        full=self.valid(self.evaluate(state,policy),state)
        a=self.valid(self.evaluate(state,policy,count=3),state,count=3)
        b=self.valid(self.evaluate(state,policy,offset=3,count=5),state,offset=3,count=5)
        self.assertEqual(full['winSum'],a['winSum']+b['winSum'])
        reordered=copy.deepcopy(state); reordered['racks']=[r[::-1] for r in state['racks']]
        self.assertEqual(full,self.evaluate(reordered,policy))

    def test_pending_exchange_draws_before_returning_tiles(self):
        state=self.state(1)
        available=Counter(TILE_COUNTS)
        available.subtract('?' if c.islower() else c for row in state['grid'] for c in row if c!='.')
        for rack in state['racks']: available.subtract(rack)
        drawn=''.join(available.elements())
        self.assertEqual(len(drawn),1)
        returned=state['racks'][0][-1]
        retained=state['racks'][0][:-1]
        pending={**state,'racks':[retained,state['racks'][1]],'toMove':1,
                 'pendingDraw':dict(player=0,count=1,returnedTiles=returned)}
        settled={**state,'racks':[retained+drawn,state['racks'][1]],'toMove':1}
        a=self.valid(self.evaluate(pending),pending)
        b=self.valid(self.evaluate(settled),settled)
        self.assertEqual(a['settledBagCount'],1)
        self.assertEqual(a['winSum'],b['winSum'])

    def test_rejects_invalid_entries_before_returning_results(self):
        state=self.state()
        for policy in ({},[None],[{}],[dict(state=state,move={**self.PASS,'score':1})],
                       [dict(state={**state,'racks':['???????','???????']},move=self.PASS)],
                       [dict(state={**state,'pendingDraw':None},move=self.PASS)]):
            with self.subTest(policy=policy): self.assertTrue(self.evaluate(state,policy).get('error'))
        for change in (dict(iterations=0),dict(count=0),dict(count=17),dict(offset=1,count=8),dict(seed=-1)):
            self.assertTrue(self.evaluate(state,**change).get('error'))
        result=self.page.evaluate('''s => typeof testEngine.evaluatePolicyStateBatch !== 'function'
          ? {error:'Policy API missing'} : testEngine.evaluatePolicyStateBatch(JSON.stringify(s),'{bad',8,1,0,8)''',state)
        self.assertTrue(result.get('error'),result)
        self.valid(self.evaluate(state),state)

    def test_legacy_apis_keep_identical_results(self):
        legacy=lambda: self.page.evaluate('''s => ({
          h:testEngine.evaluateKnownStateBatch(JSON.stringify(s),8,123456789,0,8),
          pi:testEngine.simulateKnownCandidateBatch(JSON.stringify(s),[{action:'pass',position:'',tiles:'',score:0}],8,123456789,0,8),
          private:testEngine.simulateReviewDraw(JSON.stringify(Array(15).fill('.'.repeat(15))),
            'AEIRST?',30,25,1,8,86,0,{action:'place',position:'8G',tiles:'AT'},123456789,'AEEIRS?')
        })''',self.state(8))
        before=legacy()
        self.valid(self.evaluate(self.state(8)),self.state(8))
        self.assertEqual(before,legacy())

    def test_full_bag_is_terminal_and_runtime_is_reported(self):
        state=dict(grid=['.'*15]*15,racks=['AEIRST?','BCDLNOU'],scores=[0,0],toMove=0,
                   bagCount=86,finalTurnsRemaining=0)
        started=time.perf_counter()
        result=self.valid(self.evaluate(state,iterations=8,count=8),state)
        elapsed=time.perf_counter()-started
        print(f'\nPOLICY_RUNTIME full-bag samples=8 seconds={elapsed:.3f} win={result["win"]}',flush=True)


if __name__=='__main__': unittest.main()
