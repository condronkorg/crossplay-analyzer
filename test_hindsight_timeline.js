const {test} = require('node:test');
const assert = require('node:assert/strict');
const H = require('./hindsight-timeline.js');
const grid = Array(15).fill('.'.repeat(15));
const first = {grid, rack:'CATERS?', opponent_rack:'DEFINOU', mine:true,
  mover_score:0, other_score:0, bag_count:86, final_turns_remaining:0,
  action:'CAT 8G 10', score:10, rack_after:'ERS?ING'};
test('known states separate physical move, unknown refill and observed draw',()=>{
  const states=H.turnStates({turns:[first]},0);
  assert.equal(states.before.toMove,0);
  assert.equal(states.move.toMove,1);
  assert.deepEqual(states.move.pendingDraw,{player:0,count:3,returnedTiles:''});
  assert.equal(states.move.racks[0],'?ERS');
  assert.equal(states.move.bagCount,86);
  assert.equal(states.draw.bagCount,83);
  assert.equal(states.draw.racks[0],'?EGINRS');
  assert.equal(states.draw.pendingDraw,undefined);
});
test('after draw and next before share identity, independent of future actions',()=>{
  const prior=H.turnStates({turns:[first]},0);
  const next={...first,grid:prior.draw.grid,rack:'DEFINOU',opponent_rack:'ERS?ING',
    mine:false,mover_score:0,other_score:10,bag_count:83,score:0,action:'PASS 0',rack_after:'DEFINOU'};
  assert.equal(H.stateId(prior.draw),H.stateId(H.turnStates({turns:[first,next]},1).before));
  assert.equal(H.seed(prior.draw),H.seed(H.turnStates({turns:[first,{...next,action:'swap -- 0',swapped_tiles:'DE'}]},1).before));
  assert.equal(H.stateId(H.turnStates({turns:[first,next]},1).move),H.stateId(H.turnStates({turns:[first,next]},1).draw));
});
test('both players of a game get the same states',()=>{
  const next={...first,grid:H.turnStates({turns:[first]},0).draw.grid,rack:'DEFINOU',opponent_rack:'ERS?ING',
    mine:false,mover_score:0,other_score:10,bag_count:83,score:0,action:'PASS 0',rack_after:'DEFINOU'};
  const review={turns:[first,next]},other={turns:review.turns.map(turn=>({...turn,mine:!turn.mine}))};
  assert.deepEqual([H.viewerIndex(review),H.viewerIndex(other)],[0,1]);
  for(const index of [0,1])assert.deepEqual(H.turnStates(other,index),H.turnStates(review,index));
});
test('unknown actual refill does not erase the known pending-move state',()=>{
  const states=H.turnStates({turns:[{...first,rack_after:null}]},0);
  assert.ok(states.before);assert.ok(states.move);assert.equal(states.draw,null);
  assert.equal(H.turnStates({turns:[{...first,opponent_rack:null}]},0).before,null);
});
test('exchange escrow stays outside the bag until refill',()=>{
  const states=H.turnStates({turns:[{...first,score:0,action:'swap -- 0',swapped_tiles:'CA',rack_after:'TERS?IN'}]},0);
  assert.deepEqual(states.move.pendingDraw,{player:0,count:2,returnedTiles:'AC'});
  assert.equal(states.move.racks[0],'?ERST');assert.equal(states.draw.bagCount,86);
  assert.throws(()=>H.canonical({...states.move,pendingDraw:{...states.move.pendingDraw,count:87}}));
  assert.equal(H.turnStates({turns:[{...first,action:'swap -- 0',swapped_tiles:null}]},0).move,null);
});
test('canonical keys retain both racks and model, but not sample-dependent seeds',()=>{
  const state=H.turnStates({turns:[first]},0).before;
  assert.equal(H.stateId(state),H.stateId({...state,racks:['?SRE TAC'.replace(' ',''),'UONIFED']}));
  assert.notEqual(H.key(state,64),H.key(state,277));
  assert.equal(JSON.parse(H.key(state,64))[0],H.MODEL);
  assert.throws(()=>H.canonical({...state,racks:['ZZZZZZZ','DEFINOU']}));
});
test('explicit unknown rack and conflicting adjacent evidence stay unavailable',()=>{
  const next={...first,mine:false,rack:'DEFINOU'};
  assert.equal(H.opponentRack({turns:[{...first,opponent_rack:null},next]},0),null);
  const legacy={...first};delete legacy.opponent_rack;
  assert.equal(H.opponentRack({turns:[legacy,next]},0),'DEFINOU');
  assert.equal(H.opponentRack({turns:[{...next,rack_after:'AAAAAAA'},legacy,next]},1),null);
});

test('known-drain policy replaces only hindsight keys, seeds and restored values',()=>{
  const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
  const PI=require('./perfect-info-analysis.js'),AnalysisCache=require('./analysis-cache.js');
  const legacy='hindsight-state-v1/crossplay-endgame-v3',policy=legacy+'/known-drain-v1';
  const state=H.turnStates({turns:[first]},0).before;
  const key=JSON.stringify([H.MODEL,state,64,legacy]);
  const result={error:'',informationModel:H.MODEL,policyVersion:legacy,seed:2612938553,
    iterationsRequested:64,iterationsCompleted:64,offset:0,samples:64,completed:64,
    terminalSamples:0,winSum:32,win:.5,bagCount:86,settledBagCount:86,
    finalTurnsRemaining:0,plies:2,playToEnd:false,simulationMode:'2-ply',simulated:true};
  assert.equal(H.MODEL,'hindsight-state-v1');assert.equal(H.POLICY,policy);
  assert.equal(H.stateId(state),JSON.stringify(state));
  assert.notEqual(H.key(state,64),key);assert.notEqual(H.seed(state),result.seed);
  assert.equal(H.validResult(result,state,64),false);
  const hash=x=>crypto.createHash('sha256').update(x).digest('hex');
  const moves=[{action:'pass',position:'',tiles:'',score:0}];
  assert.equal(PI.seed(state),2676041882);
  assert.equal(hash(PI.key(state,moves,64)),'b44a6252c6e7a71fd1e098172cd4ab93bd8d08f13021086e41c2c736a0dbcc50');
  assert.equal(hash(new AnalysisCache().key(first,'review')),'b99634a1f1b7c3646eda9c3788cc4dd4e715f6408726d22ef597ec4d10d51c29');
  const current={...result,policyVersion:policy,seed:H.seed(state)};
  assert.equal(H.validResult(current,state,64),true);
  const perfect={error:'',informationModel:PI.MODEL,policyVersion:PI.POLICY,actor:0,
    seed:PI.seed(state),iterationsRequested:64,iterationsCompleted:64,offset:0,samples:64,
    completed:64,bagCount:86,finalTurnsRemaining:0,plies:2,playToEnd:false,
    simulationMode:'2-ply',winModel:'bogowin',simulated:true,candidateCount:1,totalPlayaheads:64,
    moves:[{move:moves[0],winSum:16,win:.25,samples:64,terminalSamples:0}]};
  const source=fs.readFileSync(require.resolve('./index.html'),'utf8');
  const read=name=>{
    const start=source.indexOf('function '+name+'('),end=source.indexOf('\nfunction ',start+1);
    assert.ok(start>=0&&end>start);return source.slice(start,end);
  };
  const scope={CrossplayHindsight:H,CrossplayPolicy:require('./policy-timeline.js'),CrossplayStats:require('./review-stats.js'),CrossplayPerfectInfo:PI,AnalysisCache,
    CrossplayOpening:{describe:()=>({unavailable:true})},POSITION_PARAMETERS:{},
    ANALYSIS_VERSION:'quackle-crossplay-v2',MOVE_QUALITY_EVALUATION:'win-probability-v1'};
  vm.runInNewContext(['cachedOpeningPoint','makeReviewContext','hindsightSummarySignature',
    'timelinePolicyInput','timelinePolicyFailure','policyStateGraph','hindsightTimeline','deriveWinTrend'].map(read).join('\n'),scope);
  const oldSummary={informationModel:H.MODEL,evaluation:legacy,state:'done',points:[{mine:100}]};
  const stored={version:scope.ANALYSIS_VERSION,win_trend:oldSummary,
    turn_analyses:{[key]:result,[H.key(state,64)]:current,[PI.key(state,moves,64)]:perfect}};
  const restored=scope.makeReviewContext({turns:[],stored_analysis:stored},'owner',true);
  assert.equal(restored.cache.results[key],undefined);
  assert.equal(restored.cache.results[H.key(state,64)],current);
  assert.equal(restored.cache.results[PI.key(state,moves,64)],perfect);
  assert.equal(restored.cache.savedHindsightSignature,null);
  assert.equal(scope.hindsightSummarySignature(oldSummary),null);
  assert.equal(scope.hindsightSummarySignature({...oldSummary,evaluation:policy}),null);
  const P=require('./policy-timeline.js');
  assert.ok(scope.hindsightSummarySignature({...oldSummary,informationModel:P.MODEL,evaluation:P.POLICY,policyId:P.makePolicy([]).id}));
  assert.equal(restored.trend.evaluation,P.POLICY);
  assert.equal(restored.trend.points.length,0);
});
