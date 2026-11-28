/* Candidate values with both current racks fixed and the private-review horizon. */
(function(root) {
  'use strict';
  const H = typeof module !== 'undefined' && module.exports
    ? require('./hindsight-timeline.js') : root.CrossplayHindsight;
  const MODEL = 'perfect-info-move-v1', POLICY = 'crossplay-endgame-v3';
  function beforeState(input) {
    const state = H.canonical(input);
    if (state.pendingDraw || (state.bagCount === 0 && state.finalTurnsRemaining === 0))
      throw Error('Perfect Info needs the position before the move.');
    return state;
  }
  function normalizeMove(input) {
    const action = input?.action || 'place';
    const score = input?.score;
    if (!Number.isInteger(score) || score < 0 || score > 100000)
      throw Error('The candidate score is unavailable.');
    let position = input.position || '', tiles = input.tiles || '';
    if (typeof position !== 'string' || typeof tiles !== 'string') throw Error('Invalid candidate.');
    if (action === 'place') {
      position = position.toUpperCase();
      if (!/^(?:(?:1[0-5]|[1-9])[A-O]|[A-O](?:1[0-5]|[1-9]))$/.test(position) ||
          !/^[A-Za-z.]{1,15}$/.test(tiles) || !/[A-Za-z]/.test(tiles)) throw Error('Invalid placement.');
    } else if (action === 'exchange') {
      if (position || !/^[A-Z?]{1,7}$/.test(tiles) || score !== 0) throw Error('Invalid exchange.');
      tiles = [...tiles].sort().join('');
    } else if (action !== 'pass' || position || tiles || score !== 0) throw Error('Invalid candidate action.');
    return {action, position, tiles, score};
  }
  const tuple = move => [move.action, move.position, move.tiles, move.score];
  function moveKey(move) { return JSON.stringify(tuple(normalizeMove(move))); }
  function normalizeMoves(input) {
    if (!Array.isArray(input) || input.length < 1 || input.length > 32) throw Error('Invalid candidate count.');
    const moves = input.map(normalizeMove), seen = new Set();
    for (const move of moves) {
      const id = moveKey(move);
      if (seen.has(id)) throw Error('Duplicate candidate.');
      seen.add(id);
    }
    return moves.sort((a,b) => moveKey(a) < moveKey(b) ? -1 : moveKey(a) > moveKey(b) ? 1 : 0);
  }
  function profile(iterations, offset = 0, count = iterations) {
    if (![iterations,offset,count].every(Number.isInteger) || iterations < 1 || iterations > 277 ||
        offset < 0 || count < 1 || offset + count > iterations) throw Error('Invalid sample profile.');
  }
  function key(state, moves, iterations) {
    profile(iterations);
    return JSON.stringify([MODEL,beforeState(state),normalizeMoves(moves).map(tuple),iterations,POLICY]);
  }
  function seed(state) {
    let hash = 2166136261;
    for (const character of JSON.stringify([MODEL,beforeState(state),POLICY])) {
      hash ^= character.charCodeAt(0); hash = Math.imul(hash,16777619);
    }
    return hash >>> 0;
  }
  function metadata(state, moves, iterations, offset, count) {
    const terminal = state.bagCount <= 21;
    return {informationModel:MODEL,policyVersion:POLICY,actor:state.toMove,
      bagCount:state.bagCount,finalTurnsRemaining:state.finalTurnsRemaining,seed:seed(state),
      iterationsRequested:iterations,iterationsCompleted:count,offset,samples:count,completed:count,
      candidateCount:moves.length,totalPlayaheads:count*moves.length,simulated:true,
      plies:terminal?-1:2,playToEnd:terminal,simulationMode:terminal?'play-to-end':'2-ply',
      winModel:terminal?'terminal':'bogowin',error:''};
  }
  function validResult(result, inputState, inputMoves, iterations, offset = 0, count = iterations) {
    try {
      profile(iterations,offset,count);
      const state = beforeState(inputState), moves = normalizeMoves(inputMoves);
      const expected = metadata(state,moves,iterations,offset,count);
      if (!result || Object.entries(expected).some(([name,value]) => result[name] !== value) ||
          !Array.isArray(result.moves) || result.moves.length !== moves.length) return false;
      const remaining = new Set(moves.map(moveKey));
      for (const item of result.moves) {
        if (!remaining.delete(moveKey(item.move)) || item.samples !== count ||
            !Number.isFinite(item.winSum) || item.winSum < 0 || item.winSum > count ||
            item.win !== item.winSum/count || !Number.isInteger(item.terminalSamples) ||
            item.terminalSamples < 0 || item.terminalSamples > count ||
            (state.bagCount <= 21 && item.terminalSamples !== count)) return false;
      }
      return remaining.size === 0;
    } catch (_) { return false; }
  }
  function combine(inputState, inputMoves, iterations, chunks) {
    profile(iterations);
    const state = beforeState(inputState), moves = normalizeMoves(inputMoves);
    const sums = new Map(moves.map(move => [moveKey(move),
      {move,winSum:0,terminalSamples:0,coverage:new Uint8Array(iterations)}]));
    const ordered = [...chunks].sort((a,b) => {
      const left=JSON.stringify(a.moves.map(x=>moveKey(x.move))), right=JSON.stringify(b.moves.map(x=>moveKey(x.move)));
      return a.offset-b.offset || (left<right?-1:left>right?1:0);
    });
    for (const chunk of ordered) {
      if (!validResult(chunk,state,chunk.moves?.map(item=>item.move),iterations,chunk.offset,chunk.completed))
        throw Error('Incomplete Perfect Info batch.');
      for (const item of chunk.moves) {
        const sum = sums.get(moveKey(item.move));
        if (!sum) throw Error('Unexpected candidate in batch.');
        for (let i=chunk.offset;i<chunk.offset+chunk.completed;i++) {
          if (sum.coverage[i]) throw Error('Duplicate or overlapping Perfect Info samples.');
          sum.coverage[i] = 1;
        }
        sum.winSum += item.winSum; sum.terminalSamples += item.terminalSamples;
      }
    }
    const result = {...metadata(state,moves,iterations,0,iterations),moves:moves.map(move => {
      const sum = sums.get(moveKey(move));
      if (sum.coverage.some(value=>value!==1)) throw Error('Missing Perfect Info sample coverage.');
      return {move,winSum:sum.winSum,win:sum.winSum/iterations,samples:iterations,terminalSamples:sum.terminalSamples};
    })};
    if (!validResult(result,state,moves,iterations)) throw Error('Incomplete Perfect Info result.');
    return result;
  }
  const api = {MODEL,POLICY,beforeState,normalizeMoves,moveKey,key,seed,validResult,combine};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CrossplayPerfectInfo = api;
})(globalThis);
