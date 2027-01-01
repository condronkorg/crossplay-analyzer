const test = require('node:test');
const assert = require('node:assert/strict');
const { playedMove, playedCandidateIndex, sweepEvent, qualityBand, ReviewQueue } = require('./review-analysis.js');

test('played sweeps use seven new tiles, including blanks, without analysis', () => {
  const grid = Array(15).fill('.'.repeat(15));
  for (const action of ['CURATES 8G 80', 'CuRATES G8 80']) {
    const turn = { action, grid };
    assert.equal(sweepEvent(turn), 'played');
    assert.equal(sweepEvent(turn, [{action: 'place', position: '8G', tiles: 'CURATES'}]), 'played');
  }
  assert.equal(sweepEvent({action: 'CANTER 8G 12', rack: 'ACENRT', grid}), null);
});

test('sweeps count new cells rather than the length of a word', () => {
  const grid = Array(15).fill('.'.repeat(15));
  grid[7] = '....CAT........';
  assert.equal(sweepEvent({action: 'RE(CAT)aLOGS 8C 80', grid}), 'played');
  assert.equal(sweepEvent({action: '(C)ATTERS 8E 14', grid}), null);
  const turn = {action: 'PASS 0', grid};
  for (const tiles of ['RE...aLOGS', 'RECATaLOGS']) {
    assert.equal(sweepEvent(turn, [{action: 'place', position: '8C', tiles}]), 'missed');
  }
  assert.equal(sweepEvent(turn, [{action: 'place', position: '8E', tiles: 'CATTERS'}]), null);
});

test('a sweep in any candidate is missed even if the best move is not a sweep', () => {
  const grid = Array(15).fill('.'.repeat(15));
  const turn = {action: 'CATER 8G 12', rack: 'ACERSTU', grid};
  const moves = [
    {action: 'place', position: '8G', tiles: 'CATER', win: .8},
    {action: 'place', position: 'G8', tiles: 'CURATES', win: .7}
  ];
  assert.equal(sweepEvent(turn, moves), 'missed');
  assert.equal(sweepEvent(turn, moves.slice(0, 1)), null);
});

test('known passes and swaps can miss sweeps without exchanged tile details', () => {
  const grid = Array(15).fill('.'.repeat(15));
  const sweep = {action: 'place', position: '8G', tiles: 'CuRATES'};
  for (const action of ['PASS', 'pass 0', 'pass -- 0', 'SWAP', 'swap -- 0', 'EXCHANGE -5']) {
    assert.equal(sweepEvent({action, grid}, [sweep]), 'missed');
    assert.equal(sweepEvent({action, grid}), null);
  }
});

test('unknown or invalid recorded moves cannot become missed sweeps', () => {
  const grid = Array(15).fill('.'.repeat(15));
  const sweep = {action: 'place', position: '8G', tiles: 'CURATES'};
  for (const action of ['', 'UNKNOWN 0', 'SWAP --', 'SWAP AB 0', 'SWAP -- 0 extra',
    '(CAT 8G 5', 'C)AT 8G 5', 'CAT() 8G 5', '()CAT 8G 5', '(C)AT 8G 5',
    'CAT 15O 5', 'CAT 0G 5', 'ABCDEFGH 8G 80']) {
    assert.equal(sweepEvent({action, grid}, [sweep]), null, action);
  }
  assert.equal(sweepEvent(null, [sweep]), null);
  assert.equal(sweepEvent({}, [sweep]), null);
});

test('missing boards or malformed candidates do not create sweep markers', () => {
  const grid = Array(15).fill('.'.repeat(15));
  const sweep = {action: 'place', position: '8G', tiles: 'CURATES'};
  for (const board of [undefined, null, [], Array(15), ['...............'], Array(15).fill('..............!')]) {
    assert.equal(sweepEvent({action: 'CURATES 8G 80', grid: board}, [sweep]), null);
  }
  const turn = {action: 'PASS 0', grid};
  for (const candidates of [null, {}, [], [null, {}, {tiles: 'CURATES'}],
    [{...sweep, action: 'exchange'}], [{...sweep, position: '15O'}],
    [{...sweep, tiles: 'CURATE?'}], [{...sweep, tiles: '.CURATES'}]]) {
    assert.equal(sweepEvent(turn, candidates), null);
  }
  const occupied = grid.slice();
  occupied[7] = '......X........';
  assert.equal(sweepEvent({action: 'PASS 0', grid: occupied}, [sweep]), null);
});

test('played candidate follows the recorded placement rather than rank, word or score', () => {
  const turn = { action: 'OAKY 5G 20', score: 20, grid: Array(15).fill('.'.repeat(15)) };
  const best = { action: 'place', position: '8G', tiles: 'LEUKON', score: 30 };
  const otherWord = { action: 'place', position: '5G', tiles: 'OKAY', score: 20 };
  const otherPosition = { action: 'place', position: '6G', tiles: 'OAKY', score: 20 };
  const played = { action: 'place', position: '5G', tiles: 'OAKY', score: 20 };
  assert.equal(playedCandidateIndex(turn, [best, otherWord, otherPosition, played]), 3);
  assert.equal(playedCandidateIndex(turn, [played, best]), 0);
  assert.equal(playedCandidateIndex(turn, [best, otherWord, otherPosition]), -1);
  // Tile placement identifies the play even if an imported score differs.
  assert.equal(playedCandidateIndex({ ...turn, score: 21 }, [best, played]), 1);
});

test('played candidate preserves blanks and recognizes perpendicular single-tile plays', () => {
  const grid = Array(15).fill('.'.repeat(15));
  grid[7] = '......CAT......';
  const turn = { action: 's(CAT) 8F 5', score: 5, grid };
  const normal = { action: 'place', position: '8F', tiles: 'S...', score: 5 };
  const blank = { ...normal, tiles: 's...' };
  assert.equal(playedCandidateIndex(turn, [normal, blank]), 1);
  assert.equal(playedCandidateIndex(turn, [normal]), -1);
  assert.equal(playedCandidateIndex({ ...turn, action: 'S J8 5' }, [blank,
    { action: 'place', position: '8G', tiles: '...S', score: 5 }]), 1);
});

test('played candidate identifies passes and exact exchanges, without guessing missing actions', () => {
  const grid = Array(15).fill('.'.repeat(15));
  const moves = [
    { action: 'exchange', position: '', tiles: 'UV' },
    { action: 'pass', position: '', tiles: '' },
    { action: 'exchange', position: '', tiles: 'U?' }
  ];
  assert.equal(playedCandidateIndex({ action: 'PASS 0', grid }, moves), 1);
  assert.equal(playedCandidateIndex({ action: 'SWAP 0', swapped_tiles: '?U', grid }, moves), 2);
  assert.equal(playedCandidateIndex({ action: 'SWAP 0', grid }, moves), -1);
  assert.equal(playedCandidateIndex({ action: 'UNKNOWN', grid }, moves), -1);
});

test('recorded actions preserve physical blanks, existing tiles, pass and exchange', () => {
  assert.deepEqual(playedMove({ action: 's(CAT) 8F 5' }), { action: 'place', position: '8F', tiles: 's...' });
  assert.deepEqual(playedMove({ action: 'PASS 0' }), { action: 'pass', position: '', tiles: '' });
  assert.deepEqual(playedMove({ action: 'SWAP 0', swapped_tiles: 'U?' }), { action: 'exchange', position: '', tiles: 'U?' });
  assert.deepEqual(playedMove({ action: 'SWAP 0', swapped_tiles: 'U*_a ' }), { action: 'exchange', position: '', tiles: 'U????' });
  assert.throws(() => playedMove({ action: 'SWAP 0' }), /exchanged tiles/);
  assert.throws(() => playedMove({ action: 'UNKNOWN 0' }), /recorded move/);
});

test('non-placement notation accepts the same numeric suffixes as the API validator', () => {
  for (const action of ['SWAP', 'SWAP 0', 'SWAP 3', ' exchange -5 ', 'swap\t0']) {
    assert.deepEqual(playedMove({ action, swapped_tiles: 'U?' }), { action: 'exchange', position: '', tiles: 'U?' });
  }
  for (const action of ['PASS', 'PASS 0', 'pass -5']) {
    assert.deepEqual(playedMove({ action }), { action: 'pass', position: '', tiles: '' });
  }
  for (const action of ['SWAP UV 0', 'SWAP 0 extra', 'EXCHANGE 1.5']) {
    assert.throws(() => playedMove({ action, swapped_tiles: 'UV' }), /recorded move/);
  }
});

test('pass position markers preserve the recorded action and have no draw', () => {
  const { rackDraw } = require('./review-analysis.js');
  const grid = Array(15).fill('.'.repeat(15));
  const candidates = [
    {action: 'place', position: '8G', tiles: 'CAT'},
    {action: 'pass', position: '', tiles: ''}
  ];
  for (const action of ['pass -- 0', ' PASS\t--\t-5 ', 'PASS', 'pass 0']) {
    const turn = {action, grid, rack: 'CATERS?', bag_count: 86};
    assert.deepEqual(playedMove(turn), {action: 'pass', position: '', tiles: ''});
    assert.equal(playedCandidateIndex(turn, candidates), 1);
    assert.deepEqual(rackDraw(turn), {rackAfter: 'CATERS?', drawCount: 0, drawn: '', retained: 'CATERS?'});
  }
  for (const action of ['PASS --', 'PASS -- -- 0', 'PASS -- 0 extra', 'PASS AB 0', 'PASS -- 1.5']) {
    assert.throws(() => playedMove({action}), /recorded move/);
  }
});

test('exchanges without usable tile details cannot become passes or guessed swaps', () => {
  for (const swapped_tiles of [undefined, null, '', 3, 'ABCDEFGH', 'AB!']) {
    assert.throws(() => playedMove({ action: 'SWAP 0', swapped_tiles }),
      { code: 'MISSING_EXCHANGE_TILES', message: 'The recorded exchanged tiles are missing.' });
  }
});

test('exchange position markers do not block the recorded swap or replace its tile list', () => {
  for (const action of ['swap -- 0', ' EXCHANGE\t--\t-5 ']) {
    assert.deepEqual(playedMove({ action, swapped_tiles: 'A?' }),
      { action: 'exchange', position: '', tiles: 'A?' });
    assert.throws(() => playedMove({ action }), { code: 'MISSING_EXCHANGE_TILES' });
  }
  for (const action of ['SWAP --', 'SWAP -- -- 0', 'SWAP -- 0 extra', 'SWAP AB 0']) {
    assert.throws(() => playedMove({ action, swapped_tiles: 'A?' }), /recorded move/);
  }
  assert.deepEqual(playedMove({ action: 'SWAP 8H 19', swapped_tiles: 'A?' }),
    { action: 'place', position: '8H', tiles: 'SWAP' });
});

test('quality bands use percentage points', () => {
  assert.deepEqual([0, 1.999, 2, 4.999, 5, 9.999, 10].map(qualityBand),
    ['best', 'best', 'inaccuracy', 'inaccuracy', 'mistake', 'mistake', 'blunder']);
});

const tick = () => new Promise(resolve => setImmediate(resolve));
test('queue gives selected game priority between turns and does not load unfinished games', async () => {
  const calls = [], releases = [];
  const queue = new ReviewQueue({ concurrency: 1,
    load: async id => ({ review: { id, turns: [{}, {}] } }),
    run: async (context, index) => { calls.push([context.review.id, index]); await new Promise(resolve => releases.push(resolve)); }
  });
  queue.add([{ id: 'one', status: 'completed' }, { id: 'two', status: 'completed' }, { id: 'live', status: 'active' }]);
  await tick();
  queue.select('two');
  releases.shift()(); await tick();
  assert.deepEqual(calls, [['one', 0], ['two', 0]]);
  queue.close(); releases.shift()(); await tick();
  assert.equal(calls.length, 2);
});

test('saved analysis of every game is read while the first one is still being analyzed', async () => {
  const loads = [], calls = [];
  const make = readAhead => new ReviewQueue({ concurrency: 1, readAhead,
    load: async id => { loads.push(id); return { review: { id, turns: [{}] }, states: [id === 'new' ? 'pending' : 'done'] }; },
    run: async context => { calls.push(context.review.id); await new Promise(() => {}); }
  });
  const games = ['new', 'older', 'oldest'].map(id => ({ id, status: 'completed' }));
  const queue = make(true);
  queue.add(games); await tick(); await tick();
  assert.deepEqual(calls, ['new']);
  assert.deepEqual([...queue.contexts.keys()].sort(), ['new', 'older', 'oldest']);
  assert.equal(loads.length, 3);
  queue.close();
  const stopped = make(true);
  stopped.concurrency = 0; loads.length = 0;
  stopped.add(games); await tick();
  assert.deepEqual(loads, []);
  stopped.close();
});

test('failed review loads do not loop and retry can resume them', async () => {
  let loads = 0;
  const queue = new ReviewQueue({ concurrency: 1, load: async () => { loads++; throw new Error('Connect NYT to import'); }, run: async () => {} });
  queue.add([{ id: 'one', status: 'completed' }]); await tick();
  assert.equal(loads, 1);
  assert.match(queue.errors.get('one'), /Connect NYT/);
  queue.retry(); await tick();
  assert.equal(loads, 2);
  queue.close();
});

test('saved simulation validation rejects old units, incomplete samples, and the wrong physical blank', () => {
  const { validResult } = require('./review-analysis.js');
  const grid = Array(15).fill('.'.repeat(15));
  const turn = { action: 'cAT 8G 5', rack: '?ATERSU', grid, bag_count: 86, final_turns_remaining: 0 };
  const selected = { action: 'place', position: '8G', tiles: 'cAT', win: .4, equity: 1, staticEquity: 2, samples: 277 };
  const best = { action: 'pass', position: '', tiles: '', win: .6, equity: 3, staticEquity: 4, samples: 277 };
  const result = { simulated: true, plies: 2, playToEnd: false, simulationMode: '2-ply', winModel: 'bogowin',
    bagCount: 86, finalTurnsRemaining: 0, samplingVersion: 'paired-review-v1', seed: 42,
    iterationsRequested: 277, iterationsCompleted: 277, candidateCount: 2, totalPlayaheads: 554,
    selected, best, moves: [selected, best], staticMoves: [selected, best].map(move => ({ ...move, equity: move.staticEquity })), bestStaticEquity: 4 };
  assert.equal(validResult(result, turn, 42), true);
  for (const bad of [
    { ...result, samplingVersion: 'legacy' },
    { ...result, iterationsCompleted: 80 },
    { ...result, seed: 41 },
    { ...result, staticMoves: [] },
    { ...result, bestStaticEquity: 20 },
    { ...result, staticMoves: result.staticMoves.map(move => ({ ...move, tiles: 'BAD' })) },
    { ...result, best: selected },
    { ...result, selected: { ...selected, tiles: 'CAT' } },
    { ...result, selected: { ...selected, win: 40 } },
  ]) assert.equal(validResult(bad, turn, 42), false);
  const preview = JSON.parse(JSON.stringify(result));
  preview.iterationsRequested = preview.iterationsCompleted = 64;
  preview.totalPlayaheads = 128;
  for (const move of [...preview.moves, preview.selected, preview.best]) move.samples = 64;
  assert.equal(validResult(preview, turn, 42, 64, 5), true);
  assert.equal(validResult(preview, turn, 42), false);
  assert.equal(validResult(result, turn, 42, 64, 5), false);
});

test('opening a completed cached context does not run engine work again', async () => {
  let runs = 0;
  const queue = new ReviewQueue({
    load: async id => ({ review: { id, turns: [{}] }, states: ['done'] }),
    run: async () => { runs++; }
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  queue.select('saved'); await tick();
  assert.equal(runs, 0);
  queue.close();
});

test('an auth abort on an open queue stops retrying until an explicit retry', async () => {
  let loads = 0;
  const queue = new ReviewQueue({
    load: async () => {
      loads++;
      if (loads === 10) queue.close(); // Bound this regression if the queue spins.
      throw Object.assign(new Error('Account session expired.'), { name: 'AbortError' });
    },
    run: async () => {}
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  assert.equal(loads, 1);
  assert.match(queue.errors.get('saved'), /session expired/);
  queue.retry(); await tick();
  assert.equal(loads, 2);
  queue.close();
});

test('a turn abort on an open queue is an error and cannot complete a game', async () => {
  let completed = 0;
  const queue = new ReviewQueue({ load: async id => ({ review: { id, turns: [{}] } }),
    run: async () => { throw Object.assign(new Error('Unexpected cancellation'), { name: 'AbortError' }); },
    complete: () => { completed++; }
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  assert.equal(completed, 0);
  assert.equal(queue.contexts.get('saved').states[0], 'error');
  assert.match(queue.contexts.get('saved').error, /cancellation/);
  queue.close();
});

test('a returned failure blocks completion until explicit retry', async () => {
  let attempted = 0, completed = 0;
  const queue = new ReviewQueue({ load: async id => ({ review: { id, turns: [{}] } }),
    run: async () => ({failed: ++attempted === 1}),
    complete: () => { completed++; }
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  assert.equal(queue.contexts.get('saved').states[0], 'error');
  assert.equal(attempted, 1);
  assert.equal(completed, 0);
  queue.retryTurn('saved', 0); await tick();
  assert.equal(queue.contexts.get('saved').states[0], 'done');
  assert.equal(completed, 1);
  queue.close();
});

test('a paused full job that returns incomplete stays pending until resumed', async () => {
  let attempted = 0, completed = 0;
  const queue = new ReviewQueue({ load: async id => ({ review: { id, turns: [{}] } }),
    run: async context => {
      if (++attempted === 1) {
        context.paused = true;
        return {complete: false};
      }
    },
    complete: () => { completed++; }
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  const context = queue.contexts.get('saved');
  assert.equal(context.states[0], 'pending');
  assert.equal(attempted, 1);
  assert.equal(completed, 0);
  context.paused = false;
  queue.pump(); await tick();
  assert.equal(context.states[0], 'done');
  assert.equal(attempted, 2);
  assert.equal(completed, 1);
  queue.close();
});

test('a directly opened game remains queued when another game is selected', async () => {
  const calls = [];
  const queue = new ReviewQueue({ concurrency: 1,
    load: async id => ({ review: { id, turns: [{}] } }),
    run: async context => { calls.push(context.review.id); }
  });
  await queue.get('first');
  await queue.get('second');
  queue.select('second');
  await tick();
  assert.deepEqual(calls, ['second', 'first']);
  queue.close();
});

test('preview queue estimates every pending turn before full refinement and completes only at the end', async () => {
  const calls = [], releases = [], completed = [];
  const queue = new ReviewQueue({ preview: true, concurrency: 1,
    load: async id => ({ review: { id, turns: [{}, {}, {}] }, states: ['done', 'pending', 'pending-preview'] }),
    run: async (context, index, phase) => {
      calls.push([index, phase]);
      await new Promise(resolve => releases.push(resolve));
    },
    complete: context => completed.push(context.review.id)
  });
  queue.add([{ id: 'one', status: 'completed' }]); await tick();
  assert.deepEqual(calls, [[1, 'preview']]);
  assert.deepEqual(queue.contexts.get('one').states, ['done', 'running-preview', 'pending-preview']);
  releases.shift()(); await tick();
  assert.deepEqual(calls, [[1, 'preview'], [2, 'preview']]);
  assert.equal(completed.length, 0);
  releases.shift()(); await tick();
  assert.deepEqual(calls[2], [1, 'review']);
  assert.equal(completed.length, 0);
  releases.shift()(); await tick();
  assert.deepEqual(calls[3], [2, 'review']);
  assert.equal(completed.length, 0);
  releases.shift()(); await tick();
  assert.deepEqual(completed, ['one']);
  assert.deepEqual(queue.contexts.get('one').states, ['done', 'done', 'done']);
  queue.close();
});

test('preview queue skips refinement when a final result is reused or the turn is permanently unrated', async () => {
  const calls = [];
  let completed = 0;
  const queue = new ReviewQueue({ preview: true, concurrency: 1,
    load: async id => ({ review: { id, turns: [{ cached: true }, { unrated: true }] } }),
    run: async (context, index, phase) => { calls.push([index, phase]); return { complete: true }; },
    complete: () => { completed++; }
  });
  queue.add([{ id: 'saved', status: 'completed' }]); await tick();
  assert.deepEqual(calls, [[0, 'preview'], [1, 'preview']]);
  assert.equal(completed, 1);
  queue.close();
});

test('preview retry preserves running work and resumes failed turns from the preview phase', async () => {
  const calls = [], releases = [];
  const queue = new ReviewQueue({ preview: true, concurrency: 1,
    load: async id => ({ review: { id, turns: [{}] } }),
    run: async (context, index, phase) => {
      calls.push(phase);
      await new Promise((resolve, reject) => releases.push({ resolve, reject }));
    }
  });
  queue.add([{ id: 'one', status: 'completed' }]); await tick();
  queue.retry('one'); queue.retryTurn('one', 0); await tick();
  assert.deepEqual(calls, ['preview']);
  assert.equal(queue.contexts.get('one').states[0], 'running-preview');
  releases.shift().reject(Object.assign(new Error('Session expired'), { name: 'AbortError' })); await tick();
  assert.equal(queue.contexts.get('one').states[0], 'error');
  assert.match(queue.contexts.get('one').error, /Session expired/);
  await tick(); assert.equal(calls.length, 1);
  queue.retryTurn('one', 0); await tick();
  assert.deepEqual(calls, ['preview', 'preview']);
  releases.shift().resolve(); await tick();
  assert.deepEqual(calls, ['preview', 'preview', 'review']);
  queue.retry('one'); queue.retryTurn('one', 0); await tick();
  assert.equal(calls.length, 3);
  assert.equal(queue.contexts.get('one').states[0], 'running');
  releases.shift().reject(new Error('Engine failed')); await tick();
  queue.retry('one'); await tick();
  assert.deepEqual(calls, ['preview', 'preview', 'review', 'preview']);
  queue.close(); releases.shift().resolve(); await tick();
  assert.equal(calls.length, 4);
});

test('preview navigation keeps selected game priority and retains directly loaded games', async () => {
  const calls = [], releases = [];
  const queue = new ReviewQueue({ preview: true, concurrency: 1,
    load: async id => ({ review: { id, turns: [{}] } }),
    run: async (context, index, phase) => {
      calls.push([context.review.id, phase]);
      await new Promise(resolve => releases.push(resolve));
    }
  });
  await queue.get('first'); await queue.get('second');
  queue.select('first'); await tick();
  queue.select('second'); releases.shift()(); await tick();
  assert.deepEqual(calls, [['first', 'preview'], ['second', 'preview']]);
  releases.shift()(); await tick();
  assert.deepEqual(calls[2], ['second', 'review']);
  releases.shift()(); await tick();
  assert.deepEqual(calls[3], ['first', 'review']);
  releases.shift()(); await tick();
  queue.close();
});


const drawTurn = {grid: Array(15).fill('.'.repeat(15)), rack: 'CATERS?', action: 'CAT 8G 10',
  mover_score: 0, other_score: 0, bag_count: 86, rack_after: 'ERS?AEI'};

test('rack draw metadata removes only played physical tiles and preserves retained blanks', () => {
  const { rackDraw } = require('./review-analysis.js');
  assert.deepEqual(rackDraw(drawTurn), {rackAfter: 'ERS?AEI', drawCount: 3, drawn: 'AEI', retained: 'ERS?'});
  assert.deepEqual(rackDraw({...drawTurn, action: 'cAT 8G 10', rack_after: 'CERSAEI'}),
    {rackAfter: 'CERSAEI', drawCount: 3, drawn: 'AEI', retained: 'CERS'});
  assert.throws(() => rackDraw({...drawTurn, rack_after: 'ERSAEIO'}), /retained/);
  assert.throws(() => rackDraw({...drawTurn, rack_after: null}), /recorded rack/);
  assert.throws(() => rackDraw({...drawTurn, rack_after: 'ERS?ZZZ'}), /tiles|draw/);
});

test('draws handle pass, explicit exchange, partial bags and missing swap details', () => {
  const { rackDraw } = require('./review-analysis.js');
  assert.equal(rackDraw({...drawTurn, action: 'PASS 0', rack_after: undefined}).drawCount, 0);
  assert.throws(() => rackDraw({...drawTurn, action: 'swap -- 0'}), /exchanged tiles/);
  assert.equal(rackDraw({...drawTurn, action: 'swap -- 0', swapped_tiles: 'CA', rack_after: 'TERS?AE'}).drawCount, 2);
  // Inventory is intentionally sparse but the three-tile partial refill is explicit.
  const grid = drawTurn.grid.slice();
  grid[0] = 'EEEEEEEEEEEE...';
  assert.throws(() => rackDraw({...drawTurn, grid}), /tiles/);
});

test('draw result validation rejects wrong rack, action, probabilities, profile and horizon', () => {
  const { validDrawResult } = require('./review-analysis.js');
  const result = {simulated: true, samplingVersion: 'rack-draw-v1', seed: 123, rackAfter: 'ERS?AEI',
    beforeWin: .4, afterWin: .55, iterationsRequested: 277, iterationsCompleted: 277,
    bagCount: 86, finalTurnsRemaining: 0, playToEnd: false, simulationMode: '2-ply', winModel: 'bogowin',
    plies: 2, selected: {action: 'place',position: '8G',tiles: 'CAT'},drawCount: 3};
  assert.equal(validDrawResult(result, drawTurn, 123), true);
  for (const change of [{beforeWin: NaN},{afterWin: 1.01},{rackAfter: 'ERS?ZZZ'},
    {drawCount: 2},{seed: 124},{iterationsCompleted: 64},{samplingVersion: 'old'},
    {plies: -1},{selected: {...result.selected,tiles: 'cAT'}}]) {
    assert.equal(validDrawResult({...result,...change},drawTurn,123), false, JSON.stringify(change));
  }
  assert.equal(validDrawResult({...result,iterationsCompleted:64,iterationsRequested:64},drawTurn,123,64),true);
});

test('recorded low-bag swaps draw only available physical tiles', () => {
  const { rackDraw } = require('./review-analysis.js');
  const { TILE_COUNTS } = require('./luck-analysis.js');
  const rack = 'AAEIRT?', other = 'EINORST', bag = 'BCDEFG';
  const pool = Object.entries(TILE_COUNTS).flatMap(([tile,count])=>Array(count).fill(tile));
  for (const tile of rack + other + bag) pool.splice(pool.indexOf(tile), 1);
  const board = pool.map(tile=>tile === '?' ? 'a' : tile).join('').padEnd(225,'.');
  const grid = Array.from({length:15},(_,i)=>board.slice(i*15,i*15+15));
  const turn = {grid,rack,bag_count:6,action:'swap -- 0',swapped_tiles:'AA?',rack_after:'EIRTBCD'};
  assert.deepEqual(rackDraw(turn), {rackAfter:'EIRTBCD',drawCount:3,drawn:'BCD',retained:'EIRT'});
  assert.throws(()=>rackDraw({...turn,swapped_tiles:'AAEIRT?'}),/bag/);
  assert.throws(()=>rackDraw({...turn,bag_count:0}),/bag/);
});

test('low-bag move and draw validation requires the current endgame policy', () => {
  const {validResult, validDrawResult} = require('./review-analysis.js');
  const {TILE_COUNTS} = require('./luck-analysis.js');
  const rack = 'AAEIRT?', other = 'EINORST', bag = 'BCDEFG';
  const pool = Object.entries(TILE_COUNTS).flatMap(([tile, count]) => Array(count).fill(tile));
  for (const tile of rack + other + bag) pool.splice(pool.indexOf(tile), 1);
  const cells = pool.map(tile => tile === '?' ? 'a' : tile).join('').padEnd(225, '.');
  const turn = {grid: Array.from({length:15}, (_, i) => cells.slice(i*15, i*15+15)),
    rack, bag_count:6, final_turns_remaining:0, action:'PASS 0', rack_after:rack};
  const move = {action:'pass', position:'', tiles:'', win:.4, equity:0, staticEquity:0,
    samples:192, terminalSamples:192};
  const common = {simulated:true, seed:123, iterationsRequested:192, iterationsCompleted:192,
    bagCount:6, finalTurnsRemaining:0, playToEnd:true, plies:-1, simulationMode:'play-to-end', winModel:'terminal'};
  const review = {...common, samplingVersion:'paired-review-v1', moves:[move], selected:move, best:move,
    staticMoves:[move], bestStaticEquity:0, candidateCount:1, totalPlayaheads:192,
    generatedCandidateCount:10,totalBagEmptyingCount:5,equityMoves:[move],candidatePolicy:'crossplay-low-bag-equity-v2',searchedCandidateCount:1,requiredBagEmptyingCount:0,evaluatedBagEmptyingCount:0};
  const draw = {...common, samplingVersion:'rack-draw-v1', rackAfter:rack, drawCount:0,
    beforeWin:.4, afterWin:.4, selected:move};
  assert.equal(validResult({...review,endgamePolicy:'crossplay-endgame-v3',
    equityMoves:[{...move,equity:99}]},turn,123),false);
  for (const [result, validate] of [[review, validResult], [draw, validDrawResult]]) {
    assert.equal(validate(result, turn, 123), false);
    assert.equal(validate({...result, endgamePolicy:'old-policy'}, turn, 123), false);
    assert.equal(validate({...result, endgamePolicy:'crossplay-endgame-v3'}, turn, 123), true);
  }
});

test('background retry keeps successful moves and retries only failed move and draw work', async () => {
  const calls = [];
  const points = [
    { turnIndex: 0, playedWin: .8 },
    { turnIndex: 1, retryable: true },
    { turnIndex: 2, playedWin: .5, draw: { retryable: true } },
    { turnIndex: 3, category: 'unrated', retryable: false }
  ];
  const queue = new ReviewQueue({ preview: true, concurrency: 1,
    load: async () => { throw new Error('Already loaded'); },
    run: async (context, index) => { calls.push(index); return { complete: true }; }
  });
  queue.ids = ['mixed', 'saved'];
  queue.contexts.set('mixed', { review: { turns: [{}, {}, {}, {}, {}] },
    states: ['done', 'done', 'done', 'done', 'error'], quality: { points }, error: 'Worker stopped' });
  queue.contexts.set('saved', { review: { turns: [{}] }, states: ['done'], cache: { saveError: 'Offline' } });
  queue.retry(); await tick();
  assert.deepEqual(calls, [1, 2, 4]);
  assert.equal(queue.contexts.get('mixed').states[0], 'done');
  assert.equal(queue.contexts.get('mixed').states[3], 'done');
  assert.equal(queue.contexts.get('saved').states[0], 'done');
  assert.equal(queue.contexts.get('mixed').quality.points[0], points[0]);
  queue.close();
});

test('background save retry does not resume other deliberately paused games', async () => {
  let calls = 0;
  const queue = new ReviewQueue({ load: async () => {}, run: async () => { calls++; } });
  queue.ids = ['paused', 'save'];
  queue.contexts.set('paused', { review: { turns: [{}] }, states: ['pending'], paused: true });
  queue.contexts.set('save', { review: { turns: [{}] }, states: ['done'], cache: { saveError: 'Offline' } });
  queue.retry(); await tick();
  assert.equal(calls, 0);
  assert.equal(queue.contexts.get('paused').paused, true);
  queue.close();
});

test('missing opening estimates complete without recomputing saved moves', async () => {
  const events = [];
  const context = {review: {id: 'one', turns: [{}, {}]}, states: ['done', 'done'], openingState: 'pending-preview'};
  const queue = new ReviewQueue({preview: true, concurrency: 1, load: async () => context,
    run: async () => events.push('move'), runOpening: async (_, phase) => events.push('opening:' + phase),
    complete: () => events.push('complete')});
  queue.add([{id:'one',status:'completed'}]); await tick(); await tick();
  assert.deepEqual(events, ['opening:preview','opening:review','complete']);
  assert.deepEqual(context.states, ['done','done']);
  assert.equal(context.openingState, 'done');
  queue.close();
});

test('opening retry leaves completed moves intact and does not loop on failure', async () => {
  const context = {review: {id:'one',turns:[{}]},states:['done'],openingState:'pending-preview'};
  let attempts = 0, moves = 0;
  const queue = new ReviewQueue({preview:true,concurrency:1,load:async()=>context,
    run:async()=>moves++,runOpening:async()=>{attempts++;if(attempts===1)throw new Error('opening failed');return {complete:true};}});
  queue.add([{id:'one',status:'completed'}]); await tick(); await tick();
  assert.equal(attempts,1); assert.equal(context.openingState,'error');
  queue.retry(); await tick(); await tick();
  assert.equal(attempts,2); assert.equal(context.openingState,'done');
  assert.equal(moves,0); assert.deepEqual(context.states,['done']);
  queue.close();
});

test('opening work respects pause and cancelled work cannot complete a review', async () => {
  let release, completes=0, calls=0;
  const context={review:{id:'one',turns:[{}]},states:['done'],openingState:'pending-preview',paused:true};
  const queue=new ReviewQueue({preview:true,concurrency:1,load:async()=>context,run:async()=>{},
    runOpening:async()=>{calls++;await new Promise(resolve=>release=resolve);},complete:()=>completes++});
  queue.contexts.set('one',context);queue.add([{id:'one',status:'completed'}]);await tick();
  assert.equal(calls,0);
  queue.retry('one');await tick();assert.equal(calls,1);
  queue.close();release();await tick();assert.equal(completes,0);
});


test('late full result defaults to192 while explicit diagnostic277 remains supported', () => {
  const {validResult}=require('./review-analysis.js');
  const turn={grid:Array(15).fill('.'.repeat(15)),rack:'AEIRST?',action:'PASS 0',bag_count:21,final_turns_remaining:0};
  const resultFor=n=>{const move={action:'pass',position:'',tiles:'',score:0,equity:0,staticEquity:0,
    win:.5,samples:n,terminalSamples:n};return{simulated:true,plies:-1,playToEnd:true,simulationMode:'play-to-end',
    winModel:'terminal',endgamePolicy:'crossplay-endgame-v3',bagCount:21,finalTurnsRemaining:0,
    samplingVersion:'paired-review-v1',seed:42,iterationsRequested:n,iterationsCompleted:n,
    candidateCount:1,totalPlayaheads:n,selected:move,best:move,moves:[move],staticMoves:[move],bestStaticEquity:0};};
  assert.equal(validResult(resultFor(192),turn,42),true);
  assert.equal(validResult(resultFor(277),turn,42),false);
  assert.equal(validResult(resultFor(277),turn,42,277),true);
  const incomplete=resultFor(192);incomplete.moves[0].terminalSamples=191;
  assert.equal(validResult(incomplete,turn,42),false);
});

const { wpaBreakdown } = require('./review-analysis.js');
const wpaReview = mine => ({turns: [{mine, action:'CAT 8G 10', grid:Array(15).fill('.'.repeat(15)), rack:'CATERS?', rack_after:'ERS?ING', bag_count:86}]});
test('WPA components use actual states, both perspectives and no double count', () => {
  for (const mine of [true,false]) {
    const owner = n => mine?n:100-n;
    const r=wpaBreakdown(wpaReview(mine), {points:[{turnIndex:0,category:'inaccuracy',loss:5}]},
      {turns:[{before:{mine:owner(60)},move:{mine:owner(38)},draw:{mine:owner(42)}}]});
    assert.equal(r.turns[0].decision.wpa,-5);
    assert.equal(r.turns[0].hidden.wpa,-17);
    assert.equal(r.turns[0].draw.wpa,4);
    assert.equal(r.turns[0].decision.wpa+r.turns[0].hidden.wpa+r.turns[0].draw.wpa,-18);
  }
});
test('WPA components preserve missing and early input and nonzero hidden impact with best play', () => {
  const review=wpaReview(true), quality={points:[{turnIndex:0,category:'best',loss:0,provisional:true}]};
  const trend={turns:[{before:{mine:60},move:{mine:40},draw:{mine:45,provisional:true}}]};
  let r=wpaBreakdown(review,quality,trend);
  assert.equal(r.turns[0].hidden.wpa,-20); assert.equal(r.turns[0].hidden.provisional,true);
  assert.equal(r.turns[0].draw.provisional,true);
  trend.turns[0].before={mine:null}; r=wpaBreakdown(review,quality,trend);
  assert.equal(r.turns[0].hidden,null); assert.equal(r.turns[0].draw.wpa,5);
  trend.turns[0].move={mine:null}; r=wpaBreakdown(review,quality,trend);
  assert.equal(r.turns[0].draw,null); assert.equal(r.players[0].drawWpa,null);
});
test('opening credits count once and their independent estimator difference stays separate', () => {
  const review=wpaReview(false); review.turns.push({...review.turns[0],mine:true,action:'PASS 0'});
  const opening={firstMine:false,afterWin:.6,beforeWin:.5,firstWpa:12,secondWpa:2};
  const r=wpaBreakdown(review,{opening,points:[]},{opening:{mine:38},turns:[]});
  assert.equal(r.players[0].drawWpa.total,2); assert.equal(r.players[1].drawWpa.total,12);
  assert.equal(r.players[0].drawTotal,1); assert.equal(r.players[1].drawTotal,2);
  assert.equal(r.openingDifference.wpa,-2);
});

test('known-state draw values do not use private draws and exclude no-refill actions', () => {
  const review=wpaReview(true);
  const quality={points:[{turnIndex:0, category:'best',loss:0,draw:{drawCount:3,beforeWin:.1,afterWin:.9}}]};
  assert.equal(wpaBreakdown(review,quality,{turns:[]}).turns[0].draw,null);
  for (const action of ['PASS 0','pass -- 0']) {
    const pass={turns:[{...review.turns[0],action}]};
    const r=wpaBreakdown(pass,quality,{turns:[{move:{mine:40},draw:{mine:50}}]});
    assert.equal(r.turns[0].hasDraw,false); assert.equal(r.players[0].drawTotal,1);
  }
  const empty={turns:[{...review.turns[0],bag_count:0}]};
  assert.equal(wpaBreakdown(empty,quality,{}).turns[0].draw,null);
  review.turns[0].rack_after=null;
  const unavailable=wpaBreakdown(review,quality,{turns:[{move:{mine:40},draw:{mine:50}}]});
  assert.equal(unavailable.turns[0].draw,null); assert.equal(unavailable.players[0].drawUnavailable,1);
});
test('complete WPA accounting retains the opening estimate difference outside luck', () => {
  const review=wpaReview(true);
  review.turns.push({...wpaReview(false).turns[0]});
  const opening={firstMine:true,beforeWin:.55,afterWin:.6,firstWpa:8,secondWpa:3};
  const quality={opening,points:[{turnIndex:0,category:'inaccuracy',loss:5},{turnIndex:1,category:'best',loss:0}]};
  const trend={opening:{mine:58},turns:[
    {before:{mine:58},move:{mine:36},draw:{mine:40}},
    {before:{mine:40},move:{mine:50},draw:{mine:45}}]};
  const r=wpaBreakdown(review,quality,trend);
  let net=0;
  for (const turn of r.turns) net+=(turn.mine?1:-1)*(turn.decision.wpa+turn.hidden.wpa);
  net+=r.players[0].drawWpa.total-r.players[1].drawWpa.total;
  assert.ok(Math.abs(55+net+r.openingDifference.wpa-45)<1e-10);
});

test('local review queue waits for a hosted job and can fall back after it stops', async () => {
  const calls = [];
  const hosted = {review:{id:'first',turns:[{}]}, hostedAnalysis:true};
  const local = {review:{id:'second',turns:[{}]}};
  const queue = new ReviewQueue({concurrency:1,
    load:async id=>id==='first' ? hosted : local,
    run:async context=>{calls.push(context.review.id); return {complete:true};}});
  try {
    await queue.get('first');
    await queue.get('second');
    queue.select('first');
    await tick();
    assert.deepEqual(calls,['second']);
    hosted.hostedAnalysis=false;
    queue.pump();
    await tick();
    assert.deepEqual(calls,['second','first']);
  } finally {queue.close();}
});

test('opened and newly finished games are finished before the rest', () => {
  const queue = new ReviewQueue({load: () => new Promise(() => {}), run: async () => ({}), concurrency: 0});
  const game = (id, timestamp) => ({id, timestamp, status: 'completed'});
  queue.add([game('new', 30), game('middle', 20), game('old', 10)]);
  assert.deepEqual(queue.orderedIds(), ['new', 'middle', 'old']);
  queue.select('old');
  queue.activeId = null;  // the game was closed again
  assert.deepEqual(queue.orderedIds(), ['old', 'new', 'middle']);
  queue.select('middle');
  assert.deepEqual(queue.orderedIds(), ['middle', 'old', 'new']);
  queue.activeId = null;
  // Two games finished since. One that is older than the known ones takes its usual place.
  queue.add([game('latest', 50), game('later', 40), game('new', 30), game('middle', 20), game('old', 10), game('oldest', 5),
    {id: 'unfinished', timestamp: 60, status: 'active'}]);
  assert.deepEqual(queue.orderedIds(), ['latest', 'later', 'middle', 'old', 'new', 'oldest']);
});
