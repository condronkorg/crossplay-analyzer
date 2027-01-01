const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const H=require('./hindsight-timeline.js');
const P=require('./policy-timeline.js');
const Review=require('./review-analysis.js');
const source=fs.readFileSync(require.resolve('./index.html'),'utf8');
const grid=Array(15).fill('.'.repeat(15));
const best={action:'place',position:'8G',tiles:'CAT',score:10};
function fixture(played=best,mine=true) {
  const turn={grid,rack:'CATERS?',opponent_rack:'DEFINOU',mine,mover_score:0,other_score:0,
    bag_count:86,final_turns_remaining:0,action:`${played.tiles} ${played.position} 10`,score:10,rack_after:null};
  const review={turns:[turn]}, states=H.turnStates(review,0), privateResult={best,selected:played,iterationsCompleted:277};
  const policy=P.makePolicy([{state:states.before,move:best}]);
  const cache={results:{},errors:new Map(),key:(_,kind)=>'private-'+kind,get:(_,kind)=>kind==='review'?privateResult:null};
  const answer=(state,win,model=P)=>({error:'',informationModel:model.MODEL,policyVersion:model.POLICY,
    policyId:policy.id,seed:model===P?P.seed(state,policy):H.seed(state),iterationsRequested:277,
    iterationsCompleted:277,offset:0,samples:277,completed:277,terminalSamples:277,
    winSum:win*277,win,bagCount:state.bagCount,settledBagCount:H.settledBag(state),
    finalTurnsRemaining:state.finalTurnsRemaining,plies:model===P?-1:2,playToEnd:model===P,
    simulationMode:model===P?'play-to-end':'2-ply',simulated:true});
  cache.results[P.key(states.before,277,policy)]=answer(states.before,.6);
  cache.results[P.key(states.move,277,policy)]=answer(states.move,.8);
  cache.results[H.key(states.before,277)]=answer(states.before,.17,H);
  cache.results[H.key(states.move,277)]=answer(states.move,.71,H);
  const scope={CrossplayHindsight:H,CrossplayPolicy:P,CrossplayReview:Review,CrossplayStats:require('./review-stats.js')};
  for(const name of ['timelinePolicyInput','timelinePolicyFailure','policyStateGraph','hindsightTimeline','deriveWinTrend']) {
    const start=source.indexOf('function '+name+'(');
    if(start<0)continue;
    const end=source.indexOf('\nfunction ',start+1);
    vm.runInNewContext(source.slice(start,end),scope);
  }
  return {scope,context:{review,cache,quality:{points:[]}},states,policy,privateResult};
}
test('a privately best move shares its actual-rack value with the existing baseline',()=>{
  const {scope,context}=fixture();
  const t=scope.hindsightTimeline(context).turns[0];
  assert.equal(t.before.mine,60);
  assert.equal(t.move.mine,60);
});
test('a private mistake may improve actual-rack WP without changing its private result',()=>{
  const {scope,context,privateResult}=fixture({action:'place',position:'8F',tiles:'CARE',score:10});
  const before=JSON.stringify(privateResult),t=scope.hindsightTimeline(context).turns[0];
  assert.equal(t.before.mine,60);
  assert.equal(t.move.mine,80);
  assert.equal(JSON.stringify(privateResult),before);
});
test('the policy baseline uses private Best rather than the largest known-rack value',()=>{
  const {scope,context}=fixture({action:'place',position:'8F',tiles:'CARE',score:10},false);
  const t=scope.hindsightTimeline(context).turns[0];
  assert.equal(Math.round(t.before.mine),40);
  assert.equal(Math.round(t.move.mine),20);
});
test('both players share keys and seeds and see opposite win chances',()=>{
  const move={action:'place',position:'8F',tiles:'CARE',score:10};
  const first=fixture(move,true),second=fixture(move,false);
  assert.deepEqual(Object.keys(second.context.cache.results),Object.keys(first.context.cache.results));
  assert.equal(second.policy.id,first.policy.id);
  const [a,b]=[first,second].map(({scope,context})=>scope.hindsightTimeline(context).turns[0]);
  for(const phase of ['before','move']){
    assert.ok(Math.abs(a[phase].mine-b[phase].theirs)<1e-9);
    assert.ok(Math.abs(a[phase].theirs-b[phase].mine)<1e-9);
  }
});
test('missing private analysis never falls back to the old static timeline cache',()=>{
  const {scope,context}=fixture();context.cache.get=()=>null;
  const t=scope.hindsightTimeline(context);
  assert.equal(t.turns[0].before.mine,null);
  assert.equal(t.state,'running');
});
test('a permanently unrated root is unavailable instead of using a static policy baseline',()=>{
  const {scope,context}=fixture();context.cache.get=()=>null;
  context.quality.points=[{turnIndex:0,category:'unrated',retryable:false}];
  assert.equal(scope.hindsightTimeline(context).turns[0].before.unavailable,true);
});
test('a failed private policy dependency exposes Retry instead of waiting forever',()=>{
  const {scope,context}=fixture();context.cache.get=()=>null;
  context.cache.errors.set('private-review','Private simulation timed out.');
  const trend=scope.hindsightTimeline(context);
  assert.equal(trend.state,'error');
  assert.equal(trend.turns[0].before.retryable,true);
  assert.equal(trend.turns[0].before.reason,'Private simulation timed out.');
});
test('the baseline uses the same decided-game Best choice as the displayed options',()=>{
  const {scope,context,privateResult,states}=fixture();
  privateResult.moves=[{...best,win:1,equity:20},
    {action:'place',position:'8F',tiles:'CARE',score:30,win:.996,equity:30}];
  const input=scope.timelinePolicyInput(context);
  assert.equal(P.policyMove(states.before,input.policy).tiles,'CARE');
});
test('a played move tied for the displayed Best defines the private policy tie choice',()=>{
  const {scope,context,privateResult,states}=fixture({action:'place',position:'8F',tiles:'CARE',score:10});
  privateResult.moves=[{...best,win:.7,equity:20},
    {...privateResult.selected,win:.7,equity:20}];
  assert.equal(P.policyMove(states.before,scope.timelinePolicyInput(context).policy).tiles,'CARE');
});
test('repeated private information uses one policy choice instead of conflicting tied choices',()=>{
  const {scope,context}=fixture();
  const pass={action:'pass',position:'',tiles:'',score:0,win:.5,equity:0};
  const swap={action:'exchange',position:'',tiles:'CA',score:0,win:.5,equity:0};
  const first={...context.review.turns[0],action:'PASS 0',score:0,rack_after:'CATERS?'};
  const second={...first,action:'swap -- 0',swapped_tiles:'CA'};
  context.review.turns=[first,second];
  context.cache.get=(turn,kind)=>kind==='review'?{best:pass,selected:turn===first?pass:swap,
    moves:[pass,swap],iterationsCompleted:277}:null;
  const input=scope.timelinePolicyInput(context);
  assert.ok(input);
  assert.equal(input.policy.entries.length,1);
  assert.equal(P.policyMove(H.turnStates(context.review,0).before,input.policy).action,'pass');
});
