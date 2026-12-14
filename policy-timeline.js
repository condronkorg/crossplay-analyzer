/* Both racks stay fixed; private Best actions define the continuation policy. */
(function(root) {
  'use strict';
  const node = typeof module !== 'undefined' && module.exports;
  const H = node ? require('./hindsight-timeline.js') : root.CrossplayHindsight;
  const PI = node ? require('./perfect-info-analysis.js') : root.CrossplayPerfectInfo;
  const Review = node ? require('./review-analysis.js') : root.CrossplayReview;
  const MODEL = 'private-best-state-v1';
  const POLICY = MODEL + '/crossplay-endgame-v3/terminal-v1';
  const compiledPolicies = new WeakMap();

  function policyKey(input) {
    const state = H.canonical(input), actor = state.toMove;
    if (state.pendingDraw) throw Error('Private policy actions need a settled position.');
    return JSON.stringify([state.grid,state.racks[actor],state.scores[actor],state.scores[1-actor],
      actor,state.bagCount,state.finalTurnsRemaining]);
  }
  function sameMove(turn, left, right) {
    const key = Review.placementKey(left,turn.grid);
    return key !== null && key === Review.placementKey(right,turn.grid);
  }
  function normalizedEntries(input) {
    if (!Array.isArray(input)) throw Error('Private policy entries must be an array.');
    const choices = new Map();
    for (const entry of input) {
      const state = H.canonical(entry?.state), key = policyKey(state);
      if (state.bagCount === 0 && state.finalTurnsRemaining === 0)
        throw Error('A finished position has no private policy action.');
      const move = PI.normalizeMoves([entry.move])[0];
      const physical = Review.placementKey(move,state.grid);
      if (physical === null) throw Error('Invalid private policy action.');
      const identity = JSON.stringify([physical,move.score]), previous = choices.get(key);
      if (previous && previous.identity !== identity) throw Error('Conflicting private policy actions.');
      const value = {state,move}, representative = JSON.stringify(value);
      if (!previous || representative < previous.representative)
        choices.set(key,{key,identity,physical,value,representative});
    }
    return [...choices.values()].sort((left,right) => left.key < right.key ? -1 : left.key > right.key ? 1 : 0);
  }
  function digest(entries) {
    // FNV-1a 128 is a cache digest, not a security check. All input is ASCII.
    // Payload: sorted [observable-state JSON, physical-move key, score] tuples.
    const text = JSON.stringify(entries.map(entry => [entry.key,entry.physical,entry.value.move.score]));
    let hash = 0x6c62272e07bb014262b821756295c58dn;
    for (const character of text) {
      hash ^= BigInt(character.charCodeAt(0));
      hash = BigInt.asUintN(128,hash * 0x1000000000000000000013bn);
    }
    return hash.toString(16).padStart(32,'0');
  }
  function policyId(entries) { return digest(normalizedEntries(entries)); }
  function makePolicy(input) {
    const entries = normalizedEntries(input);
    // An immutable snapshot keeps its digest and compiled actions in agreement.
    const values = entries.map(({value}) => {
      Object.freeze(value.state.grid);Object.freeze(value.state.racks);Object.freeze(value.state.scores);
      Object.freeze(value.state);Object.freeze(value.move);
      return Object.freeze(value);
    });
    const policy = Object.freeze({entries:Object.freeze(values),id:digest(entries)});
    compiledPolicies.set(policy,new Map(entries.map(entry => [entry.key,entry.value.move])));
    return policy;
  }
  function checkedId(policy) {
    if (typeof policy?.id !== 'string' || !/^[0-9a-f]{32}$/.test(policy.id))
      throw Error('Invalid private policy identity.');
    return policy.id;
  }
  function policyMove(state, policy) {
    const key = policyKey(state);
    const compiled = compiledPolicies.get(policy);
    if (compiled) return compiled.get(key) || null;
    return policy.entries.find(entry => policyKey(entry.state) === key)?.move || null;
  }
  function profile(iterations, offset = 0, count = iterations) {
    if (![iterations,offset,count].every(Number.isInteger) || iterations < 1 || iterations > 277 ||
        offset < 0 || count < 1 || offset + count > iterations) throw Error('Invalid policy sample profile.');
  }
  function key(state, iterations, policy) {
    profile(iterations);
    return '['+JSON.stringify(MODEL)+','+H.json(state)+','+JSON.stringify(iterations)+','+JSON.stringify(POLICY)+','+JSON.stringify(checkedId(policy))+']';
  }
  const seeds = new WeakMap();
  function seed(state, policy) {
    const canonical = H.canonical(state);
    let known = seeds.get(policy);
    if (!known) { known = new WeakMap(); seeds.set(policy, known); }
    if (known.has(canonical)) return known.get(canonical);
    let hash = 2166136261;
    for (const character of '['+JSON.stringify(MODEL)+','+H.json(canonical)+','+JSON.stringify(POLICY)+','+JSON.stringify(checkedId(policy))+']') {
      hash ^= character.charCodeAt(0);
      hash = Math.imul(hash,16777619);
    }
    known.set(canonical, hash >>> 0);
    return hash >>> 0;
  }
  function validResult(result, input, iterations, policy, offset = 0, count = iterations) {
    try {
      profile(iterations,offset,count);
      const state = H.canonical(input);
      return Boolean(result && result.error === '' && result.informationModel === MODEL &&
        result.policyVersion === POLICY && result.policyId === checkedId(policy) && result.seed === seed(state,policy) &&
        result.iterationsRequested === iterations && result.offset === offset && result.samples === count &&
        result.completed === count && result.terminalSamples === count &&
        Number.isFinite(result.winSum) && result.winSum >= 0 && result.winSum <= count && result.win === result.winSum/count &&
        result.bagCount === state.bagCount && result.settledBagCount === H.settledBag(state) &&
        result.finalTurnsRemaining === state.finalTurnsRemaining && result.plies === -1 && result.playToEnd === true &&
        result.simulationMode === 'play-to-end' && result.simulated === true);
    } catch (_) { return false; }
  }
  const api = {MODEL,POLICY,canonical:H.canonical,turnStates:H.turnStates,stateId:H.stateId,
    settledBag:H.settledBag,fullIterations:H.fullIterations,
    policyKey,policyId,makePolicy,policyMove,sameMove,key,seed,validResult};
  if (node) module.exports = api;
  else root.CrossplayPolicy = api;
})(globalThis);
