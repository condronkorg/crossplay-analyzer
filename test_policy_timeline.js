const {test} = require('node:test');
const assert = require('node:assert/strict');
const H = require('./hindsight-timeline.js');
const P = require('./policy-timeline.js');
const grid = Array(15).fill('.'.repeat(15));
const turn = {grid, rack:'CATERS?', opponent_rack:'DEFINOU', mine:true,
  mover_score:0, other_score:0, bag_count:86, final_turns_remaining:0,
  action:'CAT 8G 10', score:10, rack_after:'ERS?ING'};
const state = H.turnStates({turns:[turn]},0).before;
const play = {action:'place',position:'8G',tiles:'CAT',score:10};
const pass = {action:'pass',position:'',tiles:'',score:0};
const changedOpponent = {...state,racks:[state.racks[0],'ADEFIOU']};
const entry = (s=state,move=play) => ({state:s,move});
function result(s,policy,iterations=64,offset=0,count=iterations) {
  return {error:'',informationModel:P.MODEL,policyVersion:P.POLICY,policyId:policy.id,
    seed:P.seed(s,policy),iterationsRequested:iterations,iterationsCompleted:count,
    offset,samples:count,completed:count,terminalSamples:count,winSum:count/2,win:.5,
    bagCount:s.bagCount,settledBagCount:H.settledBag(s),finalTurnsRemaining:s.finalTurnsRemaining,
    plies:-1,playToEnd:true,simulationMode:'play-to-end',simulated:true};
}

test('private policy helpers are available',()=>{
  for(const name of ['makePolicy','policyId','policyKey','policyMove','sameMove','key','seed','validResult','fullIterations'])
    assert.equal(typeof P[name],'function',name);
});
test('policy identity omits the opponent rack and keeps the actor-visible state',()=>{
  assert.equal(P.policyKey(state),P.policyKey(changedOpponent));
  assert.notEqual(P.policyKey(state),P.policyKey({...state,scores:[1,0]}));
  assert.notEqual(P.policyKey(state),P.policyKey({...state,scores:[0,1]}));
  assert.notEqual(P.policyKey(state),P.policyKey({...state,toMove:1}));
  const moved=H.turnStates({turns:[turn]},0).draw;
  assert.notEqual(P.policyKey(state),P.policyKey(moved));
  assert.throws(()=>P.policyKey({...state,bagCount:85}));
  assert.deepEqual(JSON.parse(P.policyKey(state)),[grid,'?ACERST',0,0,0,86,0]);
});
test('same observed state and move has one policy identity for either opponent rack',()=>{
  const left=P.makePolicy([entry()]),right=P.makePolicy([entry(changedOpponent)]);
  assert.equal(left.id,right.id);
  assert.equal(P.policyId(left.entries),left.id);
  assert.match(left.id,/^[0-9a-f]{32}$/);
  assert.equal(P.makePolicy([entry(),entry(changedOpponent)]).entries.length,1);
  assert.deepEqual(P.policyMove(changedOpponent,left),play);
  assert.equal(P.policyMove({...state,scores:[1,0]},left),null);
});
test('a policy snapshot cannot change its action after its identity is assigned',()=>{
  const policy=P.makePolicy([entry()]),id=policy.id;
  // Assignment to frozen objects is ignored outside strict mode.
  policy.entries[0].move.tiles='CARE';
  policy.entries[0].state.scores[0]=99;
  policy.id='0'.repeat(32);
  assert.deepEqual(P.policyMove(state,policy),play);
  assert.equal(policy.id,id);
  assert.equal(P.policyId(policy.entries),id);
  assert.throws(()=>policy.entries.push(entry(state,pass)),TypeError);
});
test('policy order and harmless move metadata do not affect its digest',()=>{
  const other=entry({...state,scores:[0,10]},pass);
  const left=P.makePolicy([entry(),other]);
  const right=P.makePolicy([other,entry(state,{...play,win:.9,equity:20})]);
  assert.equal(left.id,right.id);
  assert.deepEqual(left.entries,right.entries);
  assert.notEqual(left.id,P.makePolicy([entry()]).id);
  assert.notEqual(left.id,P.makePolicy([entry(state,pass),other]).id);
  // Independent FNV-1a 128 vector over the literal ASCII payload "[]".
  assert.equal(P.makePolicy([]).id,'0880950eb2ab1be95aa0733055956c75');
  // These vectors are also checked by the Python cache validator.
  const passPolicy=P.makePolicy([entry(state,pass)]);
  assert.equal(passPolicy.id,'45d4525bb4618287932e29d99e6b46d3');
  assert.equal(P.seed(state,passPolicy),3581393293);
});
test('conflicting private choices for the same observation are rejected',()=>{
  assert.throws(()=>P.makePolicy([entry(),entry(changedOpponent,pass)]),/conflict/i);
  assert.throws(()=>P.makePolicy([entry(),entry(state,{...play,score:11})]),/conflict/i);
  assert.throws(()=>P.makePolicy([entry(H.turnStates({turns:[turn]},0).move)]));
  assert.throws(()=>P.makePolicy(null));
});
test('physical move identity handles perpendicular placement, exchange order and blanks',()=>{
  const across={action:'place',position:'8H',tiles:'A',score:2};
  const down={...across,position:'H8'};
  assert.equal(P.sameMove(turn,across,down),true);
  assert.equal(P.sameMove(turn,across,{...down,tiles:'a'}),false);
  assert.equal(P.sameMove(turn,{action:'exchange',tiles:'CA'},{action:'exchange',tiles:'AC'}),true);
  assert.equal(P.sameMove(turn,pass,pass),true);
  assert.equal(P.sameMove(turn,{},{}),false);
  assert.equal(P.makePolicy([entry(state,across)]).id,P.makePolicy([entry(state,down)]).id);
});
test('state cache keeps both racks and policy while seeds omit the sample profile',()=>{
  const policy=P.makePolicy([entry()]),different=P.makePolicy([entry(state,pass)]);
  assert.notEqual(P.key(state,64,policy),P.key(state,277,policy));
  assert.notEqual(P.key(state,64,policy),P.key(changedOpponent,64,policy));
  assert.notEqual(P.key(state,64,policy),P.key(state,64,different));
  assert.notEqual(P.seed(state,policy),P.seed(state,different));
  assert.deepEqual(JSON.parse(P.key(state,64,policy)),[P.MODEL,H.canonical(state),64,P.POLICY,policy.id]);
  assert.equal(result(state,policy,64).seed,result(state,policy,277).seed);
  assert.throws(()=>P.key(state,0,policy));
  assert.equal(P.fullIterations(state),H.fullIterations(state));
  assert.equal(P.key(state,64,{id:policy.id}),P.key(state,64,policy));
  assert.equal(P.seed(state,{id:policy.id}),P.seed(state,policy));
  assert.throws(()=>P.key(state,64,{id:'bad'}));
  assert.throws(()=>P.seed(state,{id:'F'.repeat(32)}));
});
test('all bags require terminal rollouts, including the opening bag of 86',()=>{
  const policy=P.makePolicy([entry()]),r=result(state,policy);
  assert.equal(P.validResult(r,state,64,policy),true);
  assert.equal(P.validResult(r,state,64,{id:policy.id}),true);
  assert.equal(P.validResult(r,state,64,{id:'bad'}),false);
  for(const change of [{terminalSamples:63},{plies:2},{playToEnd:false},{simulationMode:'2-ply'},
    {policyId:'0'.repeat(32)},{informationModel:H.MODEL},{policyVersion:H.POLICY},
    {winSum:65},{win:.6},{seed:r.seed^1},{iterationsRequested:277},{samples:63},
    {offset:1},{completed:63},{settledBagCount:85},{bagCount:85},{error:'failed'}])
    assert.equal(P.validResult({...r,...change},state,64,policy),false,JSON.stringify(change));
});
test('batch validation checks requested coverage and pending-refill metadata',()=>{
  const policy=P.makePolicy([entry()]),pending=H.turnStates({turns:[turn]},0).move;
  const r=result(pending,policy,64,16,16);
  assert.equal(P.validResult(r,pending,64,policy,16,16),true);
  assert.equal(P.validResult(r,pending,64,policy,16,17),false);
  assert.equal(P.validResult(r,pending,64,policy,60,16),false);
  assert.equal(P.validResult(r,pending,64,policy,-1,16),false);
  assert.equal(P.validResult(r,pending,64,policy,16,0),false);
  assert.equal(P.validResult(r,{...pending,bagCount:85},64,policy,16,16),false);
});
