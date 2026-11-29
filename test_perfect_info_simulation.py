"""Real WASM checks of forced candidate estimates with both current racks fixed."""
import unittest

import test_hindsight_simulation as hindsight_tests
import test_rack_draw_simulation as draw_tests


class PerfectInfoSimulationTests(unittest.TestCase):
    setUpClass = classmethod(draw_tests.RackDrawSimulationTests.setUpClass.__func__)
    tearDownClass = classmethod(draw_tests.RackDrawSimulationTests.tearDownClass.__func__)
    state = hindsight_tests.HindsightSimulationTests.state
    PASS = dict(action='pass', position='', tiles='', score=0)

    def estimate(self, state, candidates=None, iterations=8, offset=0, count=8, seed=123456789):
        return self.page.evaluate('''([s,m,n,seed,o,c]) => {
          if(typeof testEngine.simulateKnownCandidateBatch !== 'function')return {error:'Perfect Info API missing'};
          return testEngine.simulateKnownCandidateBatch(JSON.stringify(s),m,n,seed,o,c);
        }''', [state, candidates if candidates is not None else [self.PASS], iterations, seed, offset, count])

    def candidates(self, state, count=3):
        return self.page.evaluate('''([s,n]) => {
          const r=testEngine.kibitz(JSON.stringify(s.grid),s.racks[s.toMove],
            s.scores[s.toMove],s.scores[1-s.toMove],n);
          if(r.error)throw Error(r.error);
          return r.moves.map(({action,position,tiles,score})=>({action,position,tiles,score}));
        }''', [state, count])

    def valid(self, result, state, candidates, iterations=8, offset=0, count=8):
        self.assertFalse(result.get('error'), result)
        expected = dict(informationModel='perfect-info-move-v1', policyVersion='crossplay-endgame-v3',
                        actor=state['toMove'], bagCount=state['bagCount'],
                        finalTurnsRemaining=state['finalTurnsRemaining'],seed=123456789,
                        iterationsRequested=iterations,iterationsCompleted=count,offset=offset,
                        completed=count,samples=count,simulated=True,candidateCount=len(candidates),
                        totalPlayaheads=count*len(candidates),playToEnd=state['bagCount']<=21,
                        plies=-1 if state['bagCount']<=21 else 2,
                        simulationMode='play-to-end' if state['bagCount']<=21 else '2-ply',
                        winModel='terminal' if state['bagCount']<=21 else 'bogowin')
        for key, value in expected.items(): self.assertEqual(result.get(key),value,(key,result))
        self.assertEqual(len(result['moves']),len(candidates))
        for item, move in zip(result['moves'],candidates):
            self.assertEqual(item['move'],move)
            self.assertEqual(item['samples'],count)
            self.assertEqual(item['win'],item['winSum']/count)
            self.assertTrue(0<=item['win']<=1,item)
            if state['bagCount']<=21: self.assertEqual(item['terminalSamples'],count)
        return result

    def test_forces_each_candidate_instead_of_selecting_the_policy_root(self):
        state = self.state()
        moves = self.candidates(state,1)+[self.PASS]
        result = self.valid(self.estimate(state,moves),state,moves)
        self.assertEqual(result['moves'][0]['win'],1)
        self.assertEqual(result['moves'][1]['win'],0)

    def test_both_actor_orientations_keep_mover_probability(self):
        state=self.state()
        moves=self.candidates(state,1)+[self.PASS]
        first=self.valid(self.estimate(state,moves),state,moves)
        swapped={**state,'racks':state['racks'][::-1], 'scores':state['scores'][::-1], 'toMove':1}
        second=self.valid(self.estimate(swapped,moves),swapped,moves)
        self.assertEqual(first['moves'],second['moves'])

    def test_pre_move_horizon_and_official_final_countdown(self):
        for bag in (0,1,7,8,21,22):
            for finals in ((1,2) if bag==0 else (0,)):
                with self.subTest(bag=bag,finals=finals):
                    state=self.state(bag); state['finalTurnsRemaining']=finals
                    moves=self.candidates(state,1)+[self.PASS]
                    if bag: moves.append(dict(action='exchange',position='',tiles='W',score=0))
                    self.valid(self.estimate(state,moves,iterations=2,count=2),state,moves,iterations=2,count=2)

    def test_paired_offsets_candidate_order_and_rack_order_are_stable(self):
        state=self.state(8); moves=self.candidates(state,2)+[self.PASS]
        full=self.valid(self.estimate(state,moves),state,moves)
        a=self.valid(self.estimate(state,moves,count=3),state,moves,count=3)
        b=self.valid(self.estimate(state,moves,offset=3,count=5),state,moves,offset=3,count=5)
        for whole,x,y in zip(full['moves'],a['moves'],b['moves']):
            self.assertEqual(whole['winSum'],x['winSum']+y['winSum'])
        state['racks']=[r[::-1] for r in state['racks']]
        reversed_result=self.valid(self.estimate(state,moves[::-1]),state,moves[::-1])
        self.assertEqual(full['moves'],reversed_result['moves'][::-1])
        alone=self.estimate(state,[moves[0]])
        self.assertEqual(full['moves'][0],alone['moves'][0])

    def test_assigned_blank_pass_and_exchange_keep_physical_identity(self):
        state=dict(grid=['.'*15]*15,racks=['AEIRST?','BCDLNOU'],scores=[30,25],
                   toMove=0,bagCount=86,finalTurnsRemaining=0)
        blank=self.page.evaluate('''s => {
          const r=testEngine.simulateReviewMove(JSON.stringify(s.grid),s.racks[0],30,25,1,1,86,0,
            {action:'place',position:'8G',tiles:'At'},123456789);
          if(r.error)throw Error(r.error);
          return {action:'place',position:'8G',tiles:'At',score:r.selected.score};
        }''',state)
        moves=[blank,self.PASS,dict(action='exchange',position='',tiles='?A',score=0)]
        first=self.valid(self.estimate(state,moves),state,moves)
        state['futureDraws']=['ZZZZZZZ']; state['rackAfter']='ZZZZZZZ'
        self.assertEqual(first,self.estimate(state,moves))

    def test_current_opponent_rack_is_fixed_and_preview_is_a_sample_prefix(self):
        state=dict(grid=['.'*15]*15,racks=['AEIRST?','BCDLNOU'],scores=[30,25],
                   toMove=0,bagCount=86,finalTurnsRemaining=0)
        first=self.valid(self.estimate(state),state,[self.PASS])
        state['racks'][1]='JKQVXYZ'
        second=self.valid(self.estimate(state),state,[self.PASS])
        self.assertNotEqual(first['moves'][0]['winSum'],second['moves'][0]['winSum'])
        preview=self.estimate(state,iterations=64)
        full=self.estimate(state,iterations=277)
        self.assertEqual(preview['moves'],full['moves'])
        final_sample=self.estimate(state,iterations=277,offset=276,count=1)
        self.valid(final_sample,state,[self.PASS],iterations=277,offset=276,count=1)

    def test_maximum_batch_is_complete_and_empty_rack_ties_have_half_credit(self):
        state=self.state()
        moves=[self.PASS]*8
        result=self.estimate(state,moves,iterations=277,offset=261,count=16)
        self.valid(result,state,moves,iterations=277,offset=261,count=16)
        grid=[list(row) for row in state['grid']]
        tiles=list(state['racks'][0])
        for row in grid:
            for col in range(15):
                if row[col]=='.' and tiles: row[col]=tiles.pop()
        state.update(grid=[''.join(row) for row in grid],racks=['',state['racks'][1]],scores=[100,100])
        tied=self.valid(self.estimate(state),state,[self.PASS])
        self.assertEqual(tied['moves'][0]['win'],.5)

    def test_rejects_bad_states_moves_scores_and_batch_ranges_atomically(self):
        state=self.state(1)
        bad_states=[{**state,'pendingDraw':dict(player=1,count=1,returnedTiles='')},
                    {**state,'pendingDraw':None}, {**state,'racks':['???????','???????']},
                    {**state,'finalTurnsRemaining':1}, {**self.state(),'finalTurnsRemaining':0}]
        for invalid in bad_states: self.assertTrue(self.estimate(invalid).get('error'),invalid)
        bad_moves=[[],[None],[self.PASS]*9,[{**self.PASS,'score':1}],
                   [self.PASS,dict(action='place',position='1A',tiles='ZZZZZZZ',score=0)],
                   [{**self.PASS,'score':None}], [{**self.PASS,'score':False}],
                   [dict(action='exchange',position='',tiles='WE',score=0)],{}]
        for moves in bad_moves:
            result=self.estimate(state,moves)
            self.assertTrue(result.get('error'),result)
            self.assertNotIn('moves',result)
        for changes in [dict(iterations=0),dict(iterations=278),dict(count=0),dict(count=17),
                        dict(offset=-1),dict(offset=1,count=8),dict(seed=-1),dict(seed=1.5)]:
            self.assertTrue(self.estimate(state,**changes).get('error'),changes)
        bad=self.page.evaluate("() => typeof testEngine.simulateKnownCandidateBatch==='function' ? testEngine.simulateKnownCandidateBatch('{bad',[],8,0,0,8) : {error:'missing'}")
        self.assertTrue(bad.get('error'),bad)
        self.valid(self.estimate(state),state,[self.PASS])

    def legacy_outputs(self):
        return self.page.evaluate('''s => ({
          review:testEngine.simulateReviewMove(JSON.stringify(Array(15).fill('.'.repeat(15))),
            'AEIRST?',30,25,2,8,86,0,{action:'place',position:'8G',tiles:'AT'},123456789),
          draw:testEngine.simulateReviewDraw(JSON.stringify(Array(15).fill('.'.repeat(15))),
            'AEIRST?',30,25,1,8,86,0,{action:'place',position:'8G',tiles:'AT'},123456789,'AEEIRS?'),
          hindsight:testEngine.evaluateKnownStateBatch(JSON.stringify(s),8,123456789,0,8)
        })''',self.state(8))

    def test_same_module_preserves_private_review_draw_and_hindsight(self):
        before=self.legacy_outputs()
        state=self.state(8); moves=self.candidates(state,2)+[self.PASS]
        self.valid(self.estimate(state,moves),state,moves)
        self.assertEqual(before,self.legacy_outputs())
