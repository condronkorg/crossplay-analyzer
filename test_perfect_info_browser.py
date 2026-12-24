"""Selected-turn known-hand candidate estimates preserve private analysis."""
import unittest

from crossplay_server import Handler
from playwright.sync_api import expect
import test_review_browser as review_browser
import test_hindsight_simulation as hindsight_simulation
from test_hindsight_browser import SCHEDULED_WORKER_JS


class PerfectInfoBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    open_game = review_browser.ReviewBrowserTest.open_game
    start_review = review_browser.ReviewBrowserTest.start_review

    def install_review(self, iterations=277):
        self.open_game()
        self.page.evaluate("""iterations => {
          const c=contextFor(currentReview),grid=Array(15).fill('.'.repeat(15));
          const first={grid,rack:'CATERS?',opponent_rack:'DEFINOU',mine:true,
            mover_score:0,other_score:0,bag_count:86,final_turns_remaining:0,
            action:'CAT 8G 10',score:10,rack_after:'ERS?ING'};
          const other={...first,mine:false,rack:'DEFINOU',opponent_rack:'CATERS?',
            action:'DINE 8G 10',rack_after:'FOUABCD'};
          currentReview={...currentReview,turns:[first,other]};c.review=currentReview;
          c.cache.results={};c.cache.errors.clear();c.cache.shared=true;c.states=['done','done'];
          c.quality={state:'done',points:[0,1].map(turnIndex=>({turnIndex,playedWin:.4,bestWin:.8,
            category:'blunder',loss:40,samples:iterations}))};
          c.trend={state:'done',points:[]};window.piContext=c;
          for(const t of currentReview.turns){
            const moves=[{action:'place',position:'8G',tiles:t.mine?'CAT':'DINE',score:10,
              leave:'ERS?',win:.4,equity:22},{action:'pass',position:'',tiles:'',score:0,
              leave:t.rack,win:.8,equity:18}].map(m=>({...m,staticEquity:m.equity,samples:iterations}));
            c.cache.results[c.cache.key(t,iterations===64?'preview':'review')]={
              simulated:true,iterationsRequested:iterations,iterationsCompleted:iterations,moves,selected:moves[0],best:moves[1],
              seed:c.cache.seed(t),samplingVersion:'paired-review-v1',plies:2,playToEnd:false,simulationMode:'2-ply',
              winModel:'bogowin',bagCount:86,finalTurnsRemaining:0,candidateCount:2,totalPlayaheads:2*iterations,
              bestStaticEquity:22,staticMoves:moves.map(m=>({...m,equity:m.staticEquity}))};
          }
          window.piPrivateBefore=JSON.stringify({results:c.cache.results,quality:c.quality,trend:c.trend});
          currentTurnIndex=0;positionCache=c.cache;moveQualityResults=c.quality;trendResults=c.trend;
          window.piCalls=[];window.piMode='immediate';window.piPending=[];
          workerRequest=(type,p,options={})=>{
            if(type!=='simulatePerfectInfo')throw Error('Unexpected fair or timeline work: '+type);
            piCalls.push(structuredClone(p));
            const result={error:'',informationModel:'perfect-info-move-v1',policyVersion:'crossplay-endgame-v3',
              actor:p.state.toMove,seed:p.seed,iterationsRequested:p.iterations,iterationsCompleted:p.iterations,
              offset:0,samples:p.iterations,completed:p.iterations,bagCount:p.state.bagCount,
              finalTurnsRemaining:p.state.finalTurnsRemaining,plies:2,playToEnd:false,simulationMode:'2-ply',
              winModel:'bogowin',simulated:true,candidateCount:p.moves.length,totalPlayaheads:p.moves.length*p.iterations,
              moves:p.moves.map(m=>({move:{action:m.action,position:m.position||'',tiles:m.tiles||'',score:m.score},
                winSum:(m.action==='pass'?.875:/[a-z]/.test(m.tiles)?.375:.125)*p.iterations,
                win:m.action==='pass'?.875:/[a-z]/.test(m.tiles)?.375:.125,
                samples:p.iterations,terminalSamples:0})).reverse()};
            if(piMode==='error')return Promise.reject(Error('Synthetic perfect info failure.'));
            if(piMode.startsWith('hold'))return new Promise((resolve,reject)=>{
              piPending.push({resolve:()=>resolve(result),signal:options.signal});
              if(piMode!=='hold-late')options.signal?.addEventListener('abort',()=>reject(Object.assign(Error('cancelled'),{name:'AbortError'})),{once:true});
            });
            return Promise.resolve(result);
          };
          renderReview();
        }""", iterations)

    def wait_complete(self):
        expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('12.5%')

    def test_newly_selected_turn_and_perfect_info_fill_before_private_backlog(self):
        self.install_review()
        self.wait_complete()
        for workers in (1,3):
            self.page.evaluate("""()=>{
              const first=currentReview.turns[0],saved=positionCache.get(first,'review');
              currentReview.turns=Array.from({length:8},(_,i)=>({...first,mover_score:i*10}));
              positionCache.results={};piContext.paused=false;piContext.states=Array(8).fill('done');
              for(const turn of currentReview.turns)positionCache.results[positionCache.key(turn,'review')]=saved;
              currentTurnIndex=0;reviewView='summary';renderReview();
            }""")
            self.page.evaluate(SCHEDULED_WORKER_JS,workers)
            self.page.evaluate("""()=>{
              void runHindsightTimeline(piContext);
              prepareViewedTurn=automaticViewedTurn;
              selectTurn(7);
            }""")
            self.assertTrue(self.page.evaluate('''()=>{
              const policy=timelinePolicyInput(piContext).policy,graph=policyStateGraph(currentReview,policy);
              const selected=graph.representative(graph.turns[7].before);
              const first=graph.representative(graph.turns[0].before);
              return positionCache.pending.has(CrossplayPolicy.key(selected,64,policy)) &&
                !positionCache.results[CrossplayPolicy.key(first,64,policy)] &&
                completedMessages.length===0;
            }'''))
            self.page.evaluate('completeScheduled(55)')
            expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('12.5%')
            self.assertTrue(self.page.evaluate('["before","move","draw"].every(phase=>Number.isFinite(trendResults.turns[7][phase].mine))'))
            expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(3)).to_have_text('40.0%')
            self.assertTrue(self.page.evaluate('''()=>{
              const batches=completedMessages.filter(m=>m.type==='evaluatePolicyStateBatch');
              return new Set(batches.map(m=>JSON.stringify([m.payload.state,m.payload.iterations,m.payload.offset]))).size===batches.length;
            }'''))
            self.assertLess(self.page.evaluate('completedMessages.filter(m=>m.type==="unrelated-private").length'),75)
            self.page.evaluate('backlogController.abort();pauseReviewAnalysis(currentReview);quacklePool.stop();prepareViewedTurn=()=>{}')
            self.page.wait_for_function('!piContext.hindsightRunning')

    def test_column_identity_actor_and_private_results(self):
        self.install_review()
        self.wait_complete()
        expect(self.page.locator('.moves-table th')).to_have_text(['Move','Score','Leave','Win% own rack','Win% both racks','Equity'])
        for index in (0,1):
            self.page.evaluate('i=>selectTurn(i)', index)
            self.wait_complete()
            expect(self.page.locator('.moves-table tbody tr').nth(1).locator('td').nth(4)).to_have_text('87.5%')
            expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(3)).to_have_text('40.0%')
            expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(5)).to_have_text('22.0')
            expect(self.page.locator('.moves-table tbody tr').first).to_have_class(__import__('re').compile('played-move'))
        self.assertEqual(self.page.evaluate('piCalls.map(c=>c.state.toMove)'), [0,1])
        self.assertTrue(self.page.evaluate('JSON.stringify({results:Object.fromEntries(Object.entries(piContext.cache.results).filter(([k])=>!k.includes("perfect-info-move-v1"))),quality:piContext.quality,trend:piContext.trend})===piPrivateBefore'))

    def test_preview_profile_future_draw_independence_and_cache_reuse(self):
        self.install_review(64)
        self.wait_complete()
        result=self.page.evaluate("""()=>{
          const before=JSON.stringify(piCalls[0].state);currentReview.turns[0].rack_after='AAAAAAA';
          renderReview();return {before,after:JSON.stringify(CrossplayHindsight.turnStates(currentReview,0).before),
            iterations:piCalls.map(c=>c.iterations),pending:piContext.cache.pending.size};
        }""")
        self.assertEqual(result['before'],result['after'])
        self.assertEqual(result['iterations'],[64])
        self.wait_complete()
        self.assertEqual(self.page.evaluate('piCalls.length'),1)

    def test_missing_rack_and_static_candidates_do_not_compute(self):
        self.install_review()
        self.wait_complete()
        for source in ('missing','static'):
            self.page.evaluate("""source=>{
              piContext.cache.results={};piCalls=[];
              currentReview.turns[0].opponent_rack=source==='missing'?null:'DEFINOU';
              const result={moves:[{action:'pass',position:'',tiles:'',score:0,win:.5}]};
              if(source==='missing'){result.simulated=true;result.iterationsCompleted=277;}
              positionCache.results[positionCache.key(currentReview.turns[0],source==='missing'?'review':'candidates')]=result;
              renderReview();
            }""",source)
            expect(self.page.locator('.moves-table tbody td').nth(4)).to_have_text('—')
            self.assertEqual(self.page.evaluate('piCalls.length'),0)

    def test_pending_navigation_pause_and_retry(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          for(const key of Object.keys(positionCache.results))if(key.includes('perfect-info-move-v1'))delete positionCache.results[key];
          piMode='hold';renderReview();
        }""")
        expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('…')
        self.page.evaluate('selectTurn(1)')
        self.page.wait_for_function('piCalls.length===3')
        self.assertTrue(self.page.evaluate('piPending[0].signal.aborted'))
        self.page.evaluate('pauseReviewAnalysis(currentReview)')
        self.assertTrue(self.page.evaluate('piPending[1].signal.aborted'))
        self.page.evaluate("piContext.paused=false;piMode='error';refreshPositionPanel()")
        expect(self.page.locator('#engineStatus')).to_contain_text('Synthetic perfect info failure')
        self.page.evaluate("piMode='immediate'")
        self.page.get_by_role('button',name='Retry this turn',exact=True).click()
        self.wait_complete()
        expect(self.page.get_by_role('button',name='Retry this turn',exact=True)).to_be_hidden()

    def test_saved_reload_reuses_valid_perfect_info_and_rejects_stale_cache(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          const old=piContext,review=structuredClone({...currentReview,stored_analysis:{
            version:ANALYSIS_VERSION,turn_analyses:old.cache.results}});
          const restored=makeReviewContext(review,analysisOwner(),true);
          reviewQueue.contexts.set(review.id,restored);currentReview=review;piContext=restored;
          positionCache=restored.cache;moveQualityResults=restored.quality;trendResults=restored.trend;
          piCalls=[];renderReview();
        }""")
        self.wait_complete()
        self.assertEqual(self.page.evaluate('piCalls.length'),0)
        self.page.evaluate("""()=>{
          const input=perfectInfoInput(currentReview.turns[0]);
          positionCache.results[input.key].seed++;renderReview();
        }""")
        self.wait_complete()
        self.assertEqual(self.page.evaluate('piCalls.length'),1)

    def test_upgrade_profile_and_changed_candidate_set_use_independent_keys(self):
        self.install_review(64)
        self.wait_complete()
        self.page.evaluate("""()=>{
          const turn=currentReview.turns[0],old=positionCache.get(turn,'preview');
          positionCache.results[positionCache.key(turn,'review')]={...old,iterationsCompleted:277};
          renderReview();
        }""")
        self.wait_complete()
        self.page.evaluate("""()=>{
          const turn=currentReview.turns[0],result=positionCache.get(turn,'review');
          result.moves=result.moves.slice(0,1);renderReview();
        }""")
        self.wait_complete()
        self.assertEqual(self.page.evaluate('piCalls.map(c=>[c.iterations,c.moves.length])'),[[64,2],[277,2],[277,1]])
        self.assertEqual(self.page.evaluate('new Set(piCalls.map(c=>c.seed)).size'),1)

    def test_late_navigation_result_cannot_update_rows_or_cache(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          for(const key of Object.keys(positionCache.results))if(key.includes('perfect-info-move-v1'))delete positionCache.results[key];
          piMode='hold-late';renderReview();window.oldPIKey=perfectInfoRequest.key;
        }""")
        self.page.wait_for_function('piPending.length===1')
        self.page.evaluate('selectTurn(1)')
        self.page.wait_for_function('piPending.length===2')
        self.page.evaluate('piPending[0].resolve()')
        expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('…')
        self.assertFalse(self.page.evaluate('Boolean(positionCache.results[oldPIKey])'))
        self.page.locator('.move-preview-button').first.focus()
        self.page.evaluate('piPending[1].resolve()')
        self.wait_complete()
        expect(self.page.locator('.move-preview-button').first).to_be_focused()

    def test_refresh_and_account_reset_abort_old_work(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          for(const key of Object.keys(positionCache.results))if(key.includes('perfect-info-move-v1'))delete positionCache.results[key];
          piContext.openingInput={unavailable:true};piContext.openingState='unavailable';
          piMode='hold-late';renderReview();
        }""")
        self.page.wait_for_function('piPending.length===1')
        self.page.evaluate("""()=>{
          const original=getReviewQueue;getReviewQueue=()=>{const q=original();q.concurrency=0;return q;};
          runHindsightTimeline=()=>Promise.resolve();
          const snapshot=suspendAnalysisForRefresh();resumeAnalysisAfterRefresh(snapshot);
          piContext=contextFor(currentReview);
        }""")
        self.page.wait_for_function('piPending.length===2')
        self.assertTrue(self.page.evaluate('piPending[0].signal.aborted'))
        self.page.evaluate('piPending[0].resolve()')
        expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('…')
        self.page.evaluate("""()=>{
          window.resetPICache=positionCache;resetBackgroundAnalysis();
          currentReview=null;renderReview();piPending[1].resolve();
        }""")
        self.assertTrue(self.page.evaluate('piPending[1].signal.aborted'))
        expect(self.page.locator('.review-placeholder')).to_have_text('This game has no turns to review.')
        self.assertEqual(self.page.evaluate('Object.keys(resetPICache.results).filter(k=>k.includes("perfect-info-move-v1"))'),[])

    def test_blank_identity_is_distinct_and_played_row_stays_exact(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          const turn=currentReview.turns[0],result=positionCache.get(turn,'review');
          result.moves=[{...result.moves[0],tiles:'CAt'},result.moves[0]];renderReview();
        }""")
        expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('37.5%')
        expect(self.page.locator('.moves-table tbody tr').nth(1).locator('td').nth(4)).to_have_text('12.5%')
        expect(self.page.locator('.moves-table tbody tr').nth(1)).to_have_class(__import__('re').compile('played-move'))
        self.assertEqual(self.page.evaluate('piCalls.length'),2)

    def test_shared_view_computes_without_writes(self):
        self.install_review()
        self.wait_complete()
        self.page.evaluate("""()=>{
          window.piWrites=[];api=(path,options)=>{piWrites.push({path,options});return Promise.resolve({});};
          viewingSharedGame=true;piContext.shared=true;piContext.cache.shared=true;
          selectTurn(1);
        }""")
        self.wait_complete()
        self.page.evaluate('flushAnalysisSave(currentReview,positionCache)')
        self.assertEqual(self.page.evaluate('piWrites'),[])
        self.assertEqual(self.page.evaluate('piCalls.length'),2)

    def test_real_worker_and_pool_show_forced_terminal_values_for_both_actors(self):
        self.install_review()
        self.wait_complete()
        state=hindsight_simulation.HindsightSimulationTests.state(self)
        self.page.evaluate("""async state=>{
          window.piNativePool=new QuackleWorkerPool({size:1,createWorker:()=>new Worker('quackle-worker.js')});
          const generated=await piNativePool.run('kibitz',{gridJson:JSON.stringify(state.grid),rack:state.racks[0],
            playerScore:state.scores[0],opponentScore:state.scores[1],numMoves:1});
          if(generated.error)throw Error(generated.error);
          const candidate=generated.moves[0],pass={action:'pass',position:'',tiles:'',score:0};
          currentReview.turns=[true,false].map(mine=>({mine,grid:state.grid,rack:state.racks[0],
            opponent_rack:state.racks[1],mover_score:state.scores[0],other_score:state.scores[1],
            action:'PASS 0',score:0,rack_after:state.racks[0],bag_count:0,final_turns_remaining:1}));
          positionCache.results={};piCalls=[];
          for(const turn of currentReview.turns)positionCache.results[positionCache.key(turn,'preview')]={
            simulated:true,iterationsCompleted:64,moves:[{...candidate,win:.4},{...pass,win:.8,equity:0}]};
          workerRequest=(type,p,options)=>{
            if(type!=='simulatePerfectInfo')throw Error('Unexpected private work: '+type);
            piCalls.push(structuredClone(p));return piNativePool.run(type,p,options);
          };
          currentTurnIndex=0;renderReview();
        }""",state)
        try:
            for index in (0,1):
                self.page.evaluate('i=>selectTurn(i)',index)
                # The pass is Best on the mover's view (80%); the play wins with both racks known, so it sits
                # under Best as the full-info best.
                expect(self.page.locator('.moves-table tbody tr').first.locator('td').nth(4)).to_have_text('0.0%')
                expect(self.page.locator('.moves-table tbody tr').nth(1).locator('td').nth(4)).to_have_text('100.0%')
                expect(self.page.locator('.moves-table tbody tr').nth(1).locator('td').nth(3)).to_have_text('40.0%')
                expect(self.page.locator('.moves-table tbody tr').nth(1).locator('.fullinfo-label')).to_have_text('Full-info best')
                self.assertTrue(self.page.evaluate('''()=>{
                  const input=perfectInfoInput(currentReview.turns[currentTurnIndex]);
                  return CrossplayPerfectInfo.validResult(positionCache.results[input.key],input.state,input.moves,64);
                }'''))
                saved=self.page.evaluate('''()=>{
                  const input=perfectInfoInput(currentReview.turns[currentTurnIndex]);
                  return {analysis_version:ANALYSIS_VERSION,turn_analyses:{[input.key]:positionCache.results[input.key]}};
                }''')
                self.assertEqual(Handler.validate_game_analysis(saved)['turn_analyses'],saved['turn_analyses'])
            self.assertEqual(self.page.evaluate('piCalls.map(c=>[c.state.toMove,c.iterations])'),[[0,64],[1,64]])
        finally:
            self.page.evaluate('piNativePool.stop()')

    def test_phone_overflow_and_preview_focus(self):
        self.install_review()
        self.wait_complete()
        for width in (320,390,1366):
            self.page.set_viewport_size({'width':width,'height':900})
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            self.assertTrue(self.page.locator('.position-output').evaluate('n=>n.getBoundingClientRect().right<=innerWidth'))
            self.assertTrue(self.page.locator('.moves-table tbody').evaluate('''n=>[...n.rows].every(r=>{
              const range=document.createRange();range.selectNodeContents(r.cells[4]);
              return range.getClientRects().length===1;
            })'''))
        button=self.page.locator('.move-preview-button').first
        button.click()
        expect(self.page.locator('.move-preview-button').first).to_be_focused()
        self.assertEqual(self.page.evaluate('piCalls.length'),1)
        self.page.evaluate('refreshPositionPanel()')
        expect(self.page.locator('.move-preview-button').first).to_be_focused()
