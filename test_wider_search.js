const test = require('node:test');
const assert = require('node:assert/strict');
const Wider = require('./wider-search.js');
const AnalysisCache = require('./analysis-cache.js');

const grid = Array(15).fill('.'.repeat(15));
const place = (column, score, equity, extra = {}) => ({ action: 'place', position: '8' + column, tiles: 'CAT', score, equity, ...extra });
const turn = { grid, rack: 'CATERSU', mover_score: 0, other_score: 0, bag_count: 60, final_turns_remaining: 0, action: 'CAT 8A 10', swapped_tiles: '' };
const full = (move, win, equity = move.equity) => ({ ...move, win, equity, staticEquity: move.equity, samples: 277, terminalSamples: 0 });
function review(moves) {
  return { simulated: true, moves, best: moves[0], selected: moves.at(-1), staticMoves: moves.map(move => ({ ...move, equity: move.staticEquity })),
    bestStaticEquity: Math.max(...moves.map(move => move.staticEquity)), seed: 7, bagCount: 60, playToEnd: false, iterationsRequested: 277,
    iterationsCompleted: 277, candidateCount: moves.length, totalPlayaheads: 277 * moves.length };
}
const look = (moves, over = {}) => ({ model: Wider.MODEL, simulated: true, moves, checked: 40, generated: 300, seed: 7, bagCount: 60,
  iterationsRequested: 277, iterationsCompleted: 277, ...over });

test('the look takes the next plays by rank and every top scorer, without the known ones', () => {
  const all = Array.from({ length: 11 }, (_, at) => place('ABCDEFGHIJK'[at], at === 10 ? 90 : 20 - at, 50 - at));
  const plays = Wider.pick(all, all.slice(0, 3), grid, 60, { static: 6, scorers: 2, sure: 1 }).plays;
  assert.deepEqual(plays.map(play => [play.move.position, play.sure]), [['8D', false], ['8E', false], ['8F', false], ['8K', true]]);
});

test('one play listed in both directions counts once, and swaps are kept apart', () => {
  const across = { action: 'place', position: '8H', tiles: 'S', score: 9, equity: 9 }, down = { ...across, position: 'H8' };
  const swap = tiles => ({ action: 'exchange', position: '', tiles, score: 0, equity: 1 });
  const plays = Wider.pick([across, down, swap('AB'), swap('BA'), swap('AC')], [down], grid, 60, { static: 9, scorers: 1, sure: 1 }).plays;
  assert.deepEqual(plays.map(play => play.move.tiles), ['AB', 'AC']);
});

test('few tiles left: the look goes further down the order', () => {
  const all = Array.from({ length: 100 }, (_, at) => ({ ...place('A', 9, 50 - at), position: (at % 10 + 1) + 'ABCDEFGHIJ'[Math.floor(at / 10)], score: 9 }));
  assert.equal(Wider.pick(all, all.slice(0, 1), grid, 60).plays.length, 69);
  assert.equal(Wider.pick(all, all.slice(0, 1), grid, 7).plays.length, 99);
});

test('spellings of one blank play count once, and the unseen ones are kept to try', () => {
  const spelled = tiles => ({ action: 'place', position: '8H', tiles, score: 12, equity: 5 });
  const all = ['CaT', 'CoT', 'CuT'].map(spelled).concat({ ...spelled('CAT'), score: 20 }, { ...spelled('bIT'), position: '3C' }, { ...spelled('sIT'), position: '3C' });
  const plan = Wider.pick(all, [all[1]], grid, 60);
  assert.deepEqual(plan.best.others.map(move => move.tiles), ['CaT', 'CuT']);
  assert.deepEqual(plan.plays.map(play => [play.move.tiles, play.others.map(move => move.tiles)]), [['CAT', []], ['bIT', ['sIT']]]);
  assert.notEqual(plan.plays[1].form, plan.best.form);
  const entries = [{ win: .5, form: 1 }, { win: .6, form: 1 }, { win: .4, form: 2 }];
  assert.deepEqual(Wider.goOn(entries, .5, .2), [1, 0, 2], 'every spelling while there is no limit');
  assert.deepEqual(Wider.goOn(entries, .5, .2, 8), [1, 2], 'then the best one of each play');
});

test('plays go on when they keep up with the best option; the surest scorers always do', () => {
  const entries = [{ win: .2, sure: true }, { win: .5 }, { win: .47 }, { win: .44 }, { win: .6 }];
  assert.deepEqual(Wider.goOn(entries, .5, .04), [4, 1, 2, 0]);
  assert.deepEqual(Wider.goOn(entries, .5, .04, 1), [4, 0]);
});

test('a review shows the added plays in its own order, and its saved result stays as it was', () => {
  const base = review([full(place('A', 30, 40), .5), full(place('B', 10, 20), .4)]);
  const better = full(place('C', 44, 5), .55), worse = full(place('D', 50, 4), .45);
  const cache = new AnalysisCache();
  const copy = JSON.stringify(base);
  cache.results[cache.key(turn, 'review')] = base;
  assert.equal(cache.get(turn, 'review'), base);
  cache.results[cache.widerKey(turn)] = look([worse, better]);
  const shown = cache.get(turn, 'review');
  assert.deepEqual(shown.moves.map(move => move.position), ['8C', '8A', '8D', '8B']);
  assert.equal(shown.best, better);
  assert.equal(shown.selected, base.selected);
  assert.equal(shown.candidateCount, 4);
  assert.equal(shown.bestStaticEquity, 40);
  assert.deepEqual(shown.equityMoves, base.staticMoves);
  assert.deepEqual(shown.parts.map(part => part.moves.length), [2, 2]);
  assert.equal(cache.get(turn, 'review'), shown, 'the same object while nothing changes');
  assert.equal(JSON.stringify(base), copy);
});

test('a look with nothing to add leaves the review alone', () => {
  const base = review([full(place('A', 30, 40), .5)]);
  assert.equal(Wider.merge(base, look([])), base);
  assert.equal(Wider.merge(base, undefined), base);
  assert.equal(Wider.merge(null, look([])), null);
});

test('only a complete look at the same draws is used', () => {
  const base = review([full(place('A', 30, 40), .5)]), extra = full(place('C', 44, 5), .55);
  assert.equal(Wider.validResult(look([extra]), turn, base), true);
  assert.equal(Wider.validResult(look([]), turn, base), true);
  for (const wrong of [look([extra], { seed: 8 }), look([extra], { iterationsCompleted: 64 }), look([extra], { bagCount: 59 }), look([extra], { model: 'x' }),
    look([extra, extra]), look([full(place('A', 30, 40), .5)]), look([{ ...extra, samples: 64 }]), look([{ ...extra, win: 2 }]),
    look([extra], { checked: 0 }), look(Array.from({ length: Wider.MOST_ADDED + 1 }, (_, at) => full(place('BCDEFGHIJKLM'[at], 9, 9), .1)))])
    assert.equal(Wider.validResult(wrong, turn, base), false);
});

test('an empty bag is solved already, and early estimates are not widened', () => {
  assert.equal(Wider.applies({ bag_count: 0 }, 277), false);
  assert.equal(Wider.applies({ bag_count: 5 }, 192), true);
  assert.equal(Wider.applies({ bag_count: 50 }, 64), false);
});
