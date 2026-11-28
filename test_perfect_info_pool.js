const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Pool = require('./quackle-pool.js');
const PI = require('./perfect-info-analysis.js');
const H = require('./hindsight-timeline.js');
const state={grid:Array(15).fill('.'.repeat(15)),racks:['?ACERST','DEFINOU'],scores:[0,0],
  toMove:1,bagCount:86,finalTurnsRemaining:0};
const moves=[{action:'pass',position:'',tiles:'',score:0},
  ...['8F','8G','8H','8I','8J'].map(position=>({action:'place',position,tiles:'DEN',score:4}))];
const settle=()=>new Promise(resolve=>setTimeout(resolve,0));
function answer(p) {
  const n=p.count;
  return {informationModel:PI.MODEL,policyVersion:PI.POLICY,actor:p.state.toMove,
    bagCount:p.state.bagCount,finalTurnsRemaining:p.state.finalTurnsRemaining,seed:p.seed,
    iterationsRequested:p.iterations,iterationsCompleted:n,offset:p.offset,samples:n,completed:n,
    candidateCount:p.moves.length,totalPlayaheads:n*p.moves.length,simulated:true,plies:2,
    playToEnd:false,simulationMode:'2-ply',winModel:'bogowin',error:'',
    moves:p.moves.map(move=>({move,winSum:n*.75,win:.75,samples:n,terminalSamples:0}))};
}
function fixture(size=3) {
  const log=[];
  class Worker {
    constructor(){this.listeners={message:[],error:[],messageerror:[]};}
    addEventListener(type,fn){this.listeners[type].push(fn);}
    postMessage(message){if(message.type==='init')queueMicrotask(()=>this.emit({id:message.id,result:true}));
      else log.push({...message,worker:this});}
    emit(data){this.listeners.message.forEach(fn=>fn({data}));}
    terminate(){}
  }
  return {pool:new Pool({size,createWorker:()=>new Worker()}),log};
}
function reply(log,request,result=answer(request.payload)) {
  log.splice(log.indexOf(request),1);request.worker.emit({id:request.id,result});
}
async function drain(promise,log) {
  let done=false;promise.then(()=>{done=true;},()=>{done=true;});
  for(let i=0;i<100&&!done;i++){
    await settle();
    for(const request of log.slice().reverse()) {
      assert.equal(request.type,'simulateKnownCandidateBatch');
      assert.ok(request.payload.moves.length<=4 && request.payload.count<=16);
      reply(log,request);
    }
  }
  assert.equal(done,true);return promise;
}
test('Perfect Info groups and offsets use bounded parallel workers with complete row coverage',async()=>{
  const {pool,log}=fixture();
  try {
    const payload={state,moves,iterations:33,seed:PI.seed(state)};
    const result=await drain(pool.run('simulatePerfectInfo',payload),log);
    assert.equal(PI.validResult(result,state,moves,33),true);
    assert.ok(result.moves.every(item=>item.win===.75 && item.samples===33));
    assert.equal(result.actor,1);
    assert.equal(log.length,0);
  }finally{pool.stop();}
});
test('reordered identical requests coalesce and completed results need no worker calls',async()=>{
  const {pool,log}=fixture();let starts=0;
  try {
    const p={state,moves,iterations:17};
    const first=pool.run('simulatePerfectInfo',p,{onStart:()=>starts++});
    const second=pool.run('simulatePerfectInfo',{...p,moves:moves.slice().reverse()});
    const result=await drain(first,log);
    assert.deepEqual(await second,result);assert.equal(starts,1);
    assert.deepEqual(await pool.run('simulatePerfectInfo',p),result);assert.equal(log.length,0);
  }finally{pool.stop();}
});
test('failed batches retain completed offsets and retry only missing samples',async()=>{
  const {pool,log}=fixture(1);const p={state,moves:[moves[0]],iterations:32};
  try {
    const first=pool.run('simulatePerfectInfo',p);await settle();reply(log,log[0]);await settle();
    assert.equal(log[0].payload.offset,16);
    const failed=log.shift();failed.worker.emit({id:failed.id,error:'temporary PI failure'});
    await assert.rejects(first,/temporary PI failure/);
    const retry=pool.run('simulatePerfectInfo',p);await settle();assert.equal(log[0].payload.offset,16);
    const result=await drain(retry,log);assert.equal(result.moves[0].samples,32);
  }finally{pool.stop();}
});
test('cancelled jobs checkpoint started batches while stop discards their generation',async()=>{
  const {pool,log}=fixture(1);const p={state,moves:[moves[0]],iterations:32};
  try {
    const c=new AbortController(),first=pool.run('simulatePerfectInfo',p,{signal:c.signal});
    const rejected=assert.rejects(first,{name:'AbortError'});await settle();c.abort();reply(log,log[0]);await rejected;
    const retry=pool.run('simulatePerfectInfo',p);await settle();assert.equal(log[0].payload.offset,16);
    await drain(retry,log);
    const fresh=pool.run('simulatePerfectInfo',{...p,iterations:31});
    const stopped=assert.rejects(fresh,{name:'AbortError'});await settle();const late=log.shift();
    pool.stop();late.worker.emit({id:late.id,result:answer(late.payload)});await stopped;
    assert.equal(pool.partial.size,0);assert.equal(pool.batchJobs.size,0);
  }finally{pool.stop();}
});
test('wrong seed and incomplete native batches never become cached Perfect Info results',async()=>{
  const {pool,log}=fixture(1);const p={state,moves:[moves[0]],iterations:16};
  try {
    await assert.rejects(pool.run('simulatePerfectInfo',{...p,seed:PI.seed(state)^1}),/seed/i);
    assert.equal(log.length,0);
    const first=pool.run('simulatePerfectInfo',p);await settle();
    const bad=answer(log[0].payload);bad.moves[0].samples=15;reply(log,log[0],bad);
    await assert.rejects(first,/incomplete|invalid/i);
    assert.ok([...pool.partial.values()].every(value=>!value.result));
  }finally{pool.stop();}
});
test('worker dispatches the exact known candidate request and validates its metadata',async()=>{
  let listener,posted,args;
  const module={initEngine:()=>true,simulateKnownCandidateBatch:(...input)=>{
    args=input;return answer({state:JSON.parse(input[0]),moves:input[1],iterations:input[2],seed:input[3],offset:input[4],count:input[5]});}};
  const scope={QuackleModule:async()=>module,CrossplayHindsight:H,CrossplayPerfectInfo:PI,
    importScripts:()=>{},self:{addEventListener:(name,fn)=>{listener=fn;},postMessage:data=>{posted=data;}}};
  vm.runInNewContext(fs.readFileSync(require.resolve('./quackle-worker.js'),'utf8'),scope);
  const payload={state,moves:[moves[0]],iterations:32,seed:PI.seed(state),offset:16,count:16};
  await listener({data:{id:7,type:'simulateKnownCandidateBatch',payload}});
  assert.equal(posted.error,undefined);assert.equal(posted.result.actor,1);
  assert.equal(args[2],32);assert.equal(args[4],16);assert.equal(args[5],16);
  await listener({data:{id:8,type:'simulateKnownCandidateBatch',payload:{...payload,seed:0}}});
  assert.match(posted.error,/invalid|seed/i);
});
