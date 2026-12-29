const {test} = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Pool = require('./quackle-pool.js');
const P = require('./policy-timeline.js');
const H = require('./hindsight-timeline.js');
const PI = require('./perfect-info-analysis.js');
const state={grid:Array(15).fill('.'.repeat(15)),racks:['?ACERST','DEFINOU'],scores:[0,0],
  toMove:0,bagCount:86,finalTurnsRemaining:0};
const pass={action:'pass',position:'',tiles:'',score:0};
const policy=P.makePolicy([{state,move:pass}]);
const payload={state,policy,iterations:33,seed:P.seed(state,policy)};
const settle=()=>new Promise(resolve=>setTimeout(resolve,0));
function answer(p) {
  return {error:'',informationModel:P.MODEL,policyVersion:P.POLICY,policyId:p.policy.id,
    seed:p.seed,iterationsRequested:p.iterations,iterationsCompleted:p.count,offset:p.offset,
    samples:p.count,completed:p.count,terminalSamples:p.count,winSum:p.count*.75,win:.75,
    bagCount:p.state.bagCount,settledBagCount:H.settledBag(p.state),
    finalTurnsRemaining:p.state.finalTurnsRemaining,plies:-1,playToEnd:true,
    simulationMode:'play-to-end',simulated:true};
}
function fixture(size = 1) {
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
  const offsets=[];
  for(let i=0;i<100&&!done;i++){
    await settle();
    for(const request of log.slice()) {
      assert.equal(request.type,'evaluatePolicyStateBatch');
      assert.ok(request.payload.count<=16);
      offsets.push([request.payload.offset,request.payload.count]);
      reply(log,request);
    }
  }
  assert.equal(done,true);
  return {result:await promise,offsets};
}
test('policy states use terminal batches of at most16 and aggregate complete coverage',async()=>{
  const {pool,log}=fixture();let starts=0;
  try {
    const {result,offsets}=await drain(pool.run('evaluatePolicyState',payload,{onStart:()=>starts++}),log);
    assert.deepEqual(offsets,[[0,16],[16,16],[32,1]]);
    assert.equal(P.validResult(result,state,33,policy),true);
    assert.equal(result.iterationsCompleted,33);assert.equal(result.win,.75);
    assert.equal(starts,1);
    assert.deepEqual(await pool.run('evaluatePolicyState',payload),result);
    assert.equal(log.length,0);
  }finally{pool.stop();}
});
test('full policy uses the matching saved 64-trial result',async()=>{
  const {pool,log}=fixture();
  const prefix=answer({...payload,iterations:64,offset:0,count:64});
  try {
    const {result,offsets}=await drain(pool.run('evaluatePolicyState',{...payload,iterations:82,prefix}),log);
    assert.deepEqual(offsets,[[64,16],[80,2]]);
    assert.equal(P.validResult(result,state,82,policy),true);
    assert.equal(result.winSum,61.5);
  }finally{pool.stop();}
});
test('full policy ignores a saved preview for a different policy',async()=>{
  const {pool,log}=fixture();
  const prefix=answer({...payload,iterations:64,offset:0,count:64});
  const nextPolicy=P.makePolicy([{state,move:{action:'exchange',position:'',tiles:'AT',score:0}}]);
  try {
    const {offsets}=await drain(pool.run('evaluatePolicyState',
      {...payload,policy:nextPolicy,seed:P.seed(state,nextPolicy),iterations:80,prefix}),log);
    assert.deepEqual(offsets,[[0,16],[16,16],[32,16],[48,16],[64,16]]);
  }finally{pool.stop();}
});
test('one position uses multiple workers and accepts out-of-order batches',async()=>{
  const {pool,log}=fixture(3);
  try {
    const result=pool.run('evaluatePolicyState',payload);
    await settle();
    assert.deepEqual(log.map(request=>request.payload.offset),[0,16,32]);
    assert.equal(new Set(log.map(request=>request.worker)).size,3);
    for(const request of log.slice().reverse())reply(log,request);
    assert.equal(P.validResult(await result,state,33,policy),true);
  }finally{pool.stop();}
});
test('wrong private policy identity and seed never reach a worker',async()=>{
  const {pool,log}=fixture();
  try {
    await assert.rejects(pool.run('evaluatePolicyState',{...payload,seed:payload.seed^1}),/seed/i);
    await assert.rejects(pool.run('evaluatePolicyState',{...payload,policy:{...policy,id:'0'.repeat(32)}}),/policy/i);
    assert.equal(log.length,0);
  }finally{pool.stop();}
});
test('failed policy batches retain complete offsets and reject incomplete trials',async()=>{
  const {pool,log}=fixture();
  try {
    const first=pool.run('evaluatePolicyState',payload),rejected=assert.rejects(first,/incomplete|invalid/i);
    await settle();reply(log,log[0]);await settle();
    const bad=answer(log[0].payload);bad.terminalSamples=15;reply(log,log[0],bad);await rejected;
    const retry=pool.run('evaluatePolicyState',payload);await settle();
    assert.equal(log[0].payload.offset,16);
    assert.equal((await drain(retry,log)).result.samples,33);
  }finally{pool.stop();}
});
test('cancel keeps a completed running batch while stop clears its generation',async()=>{
  const {pool,log}=fixture();
  try {
    const controller=new AbortController();
    const first=pool.run('evaluatePolicyState',payload,{signal:controller.signal});
    const rejected=assert.rejects(first,{name:'AbortError'});
    await settle();controller.abort();reply(log,log[0]);await rejected;
    const retry=pool.run('evaluatePolicyState',payload);await settle();assert.equal(log[0].payload.offset,16);
    await drain(retry,log);
    const fresh=pool.run('evaluatePolicyState',{...payload,iterations:32});
    const stopped=assert.rejects(fresh);await settle();const late=log.shift();
    pool.stop();late.worker.emit({id:late.id,result:answer(late.payload)});await stopped;
    assert.equal(pool.partial.size,0);
  }finally{pool.stop();}
});
test('a changed private action gets a separate state job and sample cache',async()=>{
  const {pool,log}=fixture();
  try {
    await drain(pool.run('evaluatePolicyState',payload),log);
    const changed=P.makePolicy([{state,move:{action:'exchange',position:'',tiles:'AT',score:0}}]);
    const second=pool.run('evaluatePolicyState',{...payload,policy:changed,seed:P.seed(state,changed)});
    await settle();assert.equal(log[0].payload.offset,0);
    const {result}=await drain(second,log);assert.equal(result.policyId,changed.id);
    assert.equal(pool.partial.size,2);
  }finally{pool.stop();}
});
test('worker passes normalized policy to native code and validates before adding policyId',async()=>{
  let listener,posted,args,calls=0,change={};
  const native={initEngine:()=>true,evaluatePolicyStateBatch:(...input)=>{
    calls++;args=input;
    const r=answer({state:JSON.parse(input[0]),policy,iterations:input[2],seed:input[3],offset:input[4],count:input[5]});
    delete r.policyId;return {...r,...change};
  }};
  const scope={QuackleModule:async()=>native,CrossplayPolicy:P,CrossplayHindsight:H,CrossplayPerfectInfo:PI,
    importScripts:()=>{},self:{addEventListener:(name,fn)=>{listener=fn;},postMessage:data=>{posted=data;}}};
  vm.runInNewContext(fs.readFileSync(require.resolve('./quackle-worker.js'),'utf8'),scope);
  const p={...payload,offset:16,count:16};
  await listener({data:{id:7,type:'evaluatePolicyStateBatch',payload:p}});
  assert.equal(posted.error,undefined);assert.equal(posted.result.policyId,policy.id);
  assert.deepEqual(JSON.parse(args[0]),H.canonical(state));assert.deepEqual(JSON.parse(args[1]),policy.entries);
  assert.deepEqual(args.slice(2),[33,payload.seed,16,16]);
  for(const bad of [{...p,seed:0},{...p,policy:{...policy,id:'0'.repeat(32)}},{...p,count:17}]) {
    const before=calls;await listener({data:{id:8,type:'evaluatePolicyStateBatch',payload:bad}});
    assert.match(posted.error,/invalid|seed|policy/i);assert.equal(calls,before);
  }
  change={policyVersion:H.POLICY};
  await listener({data:{id:9,type:'evaluatePolicyStateBatch',payload:p}});
  assert.match(posted.error,/incomplete|invalid/i);
  assert.equal(posted.result,undefined);
});
