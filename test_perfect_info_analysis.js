const {test} = require('node:test');
const assert = require('node:assert/strict');
const PI = require('./perfect-info-analysis.js');
const H = require('./hindsight-timeline.js');
const {TILE_COUNTS} = require('./luck-analysis.js');

function stateForBag(bagCount = 86, toMove = 0) {
  const racks = ['?ACERST', 'DEFINOU'];
  const pool = Object.entries(TILE_COUNTS).flatMap(([tile,n]) => Array(n).fill(tile));
  for (const tile of racks.join('')) pool.splice(pool.indexOf(tile),1);
  const cells = Array(225).fill('.');
  pool.slice(0,86-bagCount).forEach((tile,i) => { cells[i]=tile==='?'?'a':tile; });
  return H.canonical({grid:Array.from({length:15},(_,i)=>cells.slice(i*15,i*15+15).join('')),
    racks,scores:[10,20],toMove,bagCount,finalTurnsRemaining:bagCount===0?1:0});
}
const pass = {action:'pass',position:'',tiles:'',score:0};
const cat = {action:'place',position:'8G',tiles:'CAT',score:5};
function batch(state,moves,n=32,offset=0,count=16) {
  const terminal=state.bagCount<=21;
  return {informationModel:PI.MODEL,policyVersion:PI.POLICY,actor:state.toMove,
    bagCount:state.bagCount,finalTurnsRemaining:state.finalTurnsRemaining,
    seed:PI.seed(state),iterationsRequested:n,iterationsCompleted:count,offset,
    samples:count,completed:count,candidateCount:moves.length,totalPlayaheads:count*moves.length,
    simulated:true,plies:terminal?-1:2,playToEnd:terminal,
    simulationMode:terminal?'play-to-end':'2-ply',winModel:terminal?'terminal':'bogowin',error:'',
    moves:moves.map(move=>({move,winSum:count/2,win:.5,samples:count,terminalSamples:terminal?count:0}))};
}

test('candidate identity preserves physical blanks and ignores private estimates',()=>{
  const state=stateForBag(),blank={...cat,tiles:'CaT'};
  assert.notEqual(PI.moveKey(cat),PI.moveKey(blank));
  assert.equal(PI.moveKey({...cat,win:.1,equity:9}),PI.moveKey({...cat,win:.9,equity:12}));
  assert.deepEqual(PI.normalizeMoves([{action:'exchange',position:'',tiles:'CA?',score:0}]),
    [{action:'exchange',position:'',tiles:'?AC',score:0}]);
  assert.notEqual(PI.key(state,[cat],64),H.key(state,64));
});
test('candidate cache and trial worlds survive row reorder and preview changes',()=>{
  const state=stateForBag();
  assert.equal(PI.key(state,[cat,pass],64),PI.key({...state,racks:['TSRECA?','UONIFED']},[pass,cat],64));
  assert.notEqual(PI.key(state,[cat,pass],64),PI.key(state,[cat,pass],277));
  assert.equal(PI.seed(state),PI.seed({...state,racks:['TSRECA?','UONIFED']}));
  assert.notEqual(PI.seed(state),PI.seed({...state,racks:[state.racks[0],'AEFINOU']}));
  assert.notEqual(PI.key(state,[cat],64),PI.key(state,[pass],64));
});
test('Win% stays in the mover perspective for either player',()=>{
  for(const actor of [0,1]) {
    const state=stateForBag(86,actor),result=batch(state,[cat],16,0,16);
    result.moves[0].win=.75;result.moves[0].winSum=12;
    assert.equal(PI.validResult(result,state,[cat],16),true);
    assert.equal(PI.combine(state,[cat],16,[result]).moves[0].win,.75);
    assert.equal(PI.validResult({...result,actor:1-actor},state,[cat],16),false);
  }
});
test('the original bag selects the horizon on both sides of 21',()=>{
  for(const bag of [0,1,7,8,21,22,86]) {
    const state=stateForBag(bag),result=batch(state,[pass],16,0,16);
    assert.equal(PI.validResult(result,state,[pass],16),true,String(bag));
    assert.equal(PI.validResult({...result,plies:bag<=21?2:-1},state,[pass],16),false);
    if(bag<=21) {
      const incomplete=structuredClone(result);incomplete.moves[0].terminalSamples=15;
      assert.equal(PI.validResult(incomplete,state,[pass],16),false);
    }
  }
});
test('metadata, candidate identity and full sample coverage are independently checked',()=>{
  const state=stateForBag(),result=batch(state,[cat,pass],32,16,16);
  assert.equal(PI.validResult(result,state,[pass,cat],32,16,16),true);
  for(const change of [{seed:0},{informationModel:H.MODEL},{policyVersion:'old'},{samples:true},
    {offset:0},{completed:15},{iterationsCompleted:15},{simulated:false},{candidateCount:1},{totalPlayaheads:1}])
    assert.equal(PI.validResult({...result,...change},state,[cat,pass],32,16,16),false,JSON.stringify(change));
  for(const mutate of [r=>r.moves.pop(),r=>r.moves[1]=r.moves[0],r=>r.moves[0].move.tiles='CaT',
    r=>r.moves[0].win=.9,r=>r.moves[0].winSum=17,r=>r.moves[0].samples=15]) {
    const bad=structuredClone(result);mutate(bad);
    assert.equal(PI.validResult(bad,state,[cat,pass],32,16,16),false);
  }
});
test('out-of-order groups and offsets combine once in deterministic candidate order',()=>{
  const state=stateForBag(),chunks=[batch(state,[cat],32,16),batch(state,[pass],32,0),
    batch(state,[cat],32,0),batch(state,[pass],32,16)];
  chunks[0].moves[0].win=.75;chunks[0].moves[0].winSum=12;
  const combined=PI.combine(state,[cat,pass],32,chunks);
  assert.equal(PI.validResult(combined,state,[cat,pass],32),true);
  assert.deepEqual(combined,PI.combine(state,[pass,cat],32,chunks.slice().reverse()));
  assert.equal(combined.moves.find(r=>PI.moveKey(r.move)===PI.moveKey(cat)).win,.625);
  assert.equal(combined.totalPlayaheads,64);
  assert.throws(()=>PI.combine(state,[cat,pass],32,chunks.slice(1)),/complete|coverage|missing/i);
  assert.throws(()=>PI.combine(state,[cat,pass],32,[...chunks,chunks[0]]),/duplicate|overlap/i);
});
test('only settled legal decision states and unambiguous candidates get cache identities',()=>{
  const state=stateForBag();
  for(const moves of [[],[pass,pass],[{...cat,position:'08G'}],[{...cat,score:true}],
    [{...pass,score:1}],[{action:'exchange',position:'',tiles:'a',score:0}]])
    assert.throws(()=>PI.key(state,moves,64));
  assert.throws(()=>PI.key({...state,pendingDraw:{player:1,count:1,returnedTiles:''}},[pass],64));
  assert.throws(()=>PI.key({...stateForBag(0),finalTurnsRemaining:0},[pass],64));
});
