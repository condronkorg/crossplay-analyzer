const test = require('node:test');
const assert = require('node:assert/strict');
const { topOptionIndices, mostStrategic, gameTakeaway, baseForms, rarestWords, withEasterEgg } = require('./review-stats.js');

const move = (word, win, score, equity = 0, extra = {}) => ({ action: 'place', word, win, score, equity, ...extra });

test('Best is the top win chance, then equity, then score', () => {
  const turn = { bag_count: 40 };
  assert.deepEqual(topOptionIndices([move('A', .50, 30), move('B', .55, 10), move('C', .54, 60)], turn), [1]);
  assert.deepEqual(topOptionIndices([move('A', .55, 30, 1), move('B', .55, 10, 4)], turn), [1]);
  assert.deepEqual(topOptionIndices([move('A', .55, 30, 4), move('B', .55, 31, 4)], turn), [1]);
});

test('options that tie the top one on every key are all Best', () => {
  const moves = [move('A', .6, 20, 3), move('B', .6, 20, 3), move('C', .59, 40, 3)];
  assert.deepEqual(topOptionIndices(moves, { bag_count: 30 }), [0, 1]);
});

test('in a decided game the highest score within half a point of the top win chance is Best', () => {
  const moves = [move('SAFE', .999, 12, 9), move('BIG', .996, 40, 2), move('FAR', .98, 90, 1)];
  assert.deepEqual(topOptionIndices(moves, { bag_count: 20 }), [1]);
  const losing = [move('A', .004, 10, 1), move('B', .001, 25, 0)];
  assert.deepEqual(topOptionIndices(losing, { bag_count: 20 }), [1]);
});

test('with an empty bag a decided game ranks the final net (equity) before score', () => {
  const moves = [move('SCORE', 1, 40, 12), move('NET', 1, 20, 30), move('TIE', 1, 25, 30)];
  assert.deepEqual(topOptionIndices(moves, { bag_count: 0 }), [2]);
  const exactTie = [move('A', 1, 20, 30), move('B', 1, 20, 30)];
  assert.deepEqual(topOptionIndices(exactTie, { bag_count: '0' }), [0, 1]);
});

test('options without win chances fall back to the first, and no options give none', () => {
  assert.deepEqual(topOptionIndices([{ score: 5 }, { score: 9 }], {}), [0]);
  assert.deepEqual(topOptionIndices([], {}), []);
});

test('Most strategic play is the Best option that gave up 5+ points for the most win chance', () => {
  const entries = [
    { turn: { n: 1 }, index: 0, moves: [move('LEAVE', .60, 20), move('BIG', .55, 30)] },        // +5 pp for 10 pts
    { turn: { n: 2 }, index: 1, moves: [move('KEEP', .70, 26), move('TOP', .62, 34)] },         // +8 pp for 8 pts
    { turn: { n: 3 }, index: 2, moves: [move('NEAR', .50, 30), move('TOP', .40, 33)] },         // only 3 pts given up
  ];
  const pick = mostStrategic(entries);
  assert.equal(pick.index, 1);
  assert.equal(pick.best.word, 'KEEP');
  assert.equal(pick.scorer.word, 'TOP');
  assert.equal(pick.points, 8);
  assert.ok(Math.abs(pick.gain - 8) < 1e-9);
});

test('Most strategic play leaves out gains under 1 pp and turns without two rated options', () => {
  assert.equal(mostStrategic([{ turn: {}, index: 0, moves: [move('A', .505, 10), move('B', .5, 30)] }]), null);
  assert.equal(mostStrategic([{ turn: {}, index: 0, moves: [move('A', .9, 10)] }]), null);
  assert.equal(mostStrategic([{ turn: {}, index: 0, moves: [move('A', .9, 10), { word: 'B', score: 30 }] }]), null);
  assert.equal(mostStrategic([{ turn: {}, index: 0 }]), null);
});

test('the top scorer is the highest score, with win chance breaking a score tie', () => {
  const pick = mostStrategic([{ turn: {}, index: 4, moves: [move('BEST', .8, 10), move('LOW', .5, 30), move('HIGH', .6, 30)] }]);
  assert.equal(pick.scorer.word, 'HIGH');
  assert.equal(pick.index, 4);
});

test('base forms cover plurals, -men, -ed, -ing, -er/-est and -ly', () => {
  assert.ok(baseForms('cats').includes('cat'));
  assert.ok(baseForms('boxes').includes('box'));
  assert.ok(baseForms('ponies').includes('pony'));
  assert.ok(baseForms('firemen').includes('fireman'));
  assert.ok(baseForms('stopped').includes('stop'));
  assert.ok(baseForms('baked').includes('bake'));
  assert.ok(baseForms('carried').includes('carry'));
  assert.ok(baseForms('making').includes('make'));
  assert.ok(baseForms('runnings').includes('run'));
  assert.ok(baseForms('biggest').includes('big'));
  assert.ok(baseForms('happier').includes('happy'));
  assert.ok(baseForms('happiest').includes('happy'));
  assert.ok(baseForms('quickly').includes('quick'));
  assert.deepEqual(baseForms('glass'), []);
  assert.ok(!baseForms('cat').includes('cat'));
});

const played = (...words) => words.map(([word, score = 10], index) => ({ word, index, turn: { score } }));

test('rarest word skips two- and three-letter words and returns none without longer ones', () => {
  assert.deepEqual(rarestWords(played(['QI'], ['ZAX']), () => undefined), { pick: null, ties: [] });
  const { pick } = rarestWords(played(['ZA'], ['HOUSE']), key => ({ house: 5 })[key]);
  assert.equal(pick.word, 'HOUSE');
});

test('an inflected word is as common as its listed base form', () => {
  const zipf = { goat: 5, goats: 2, frog: 4.5 };
  // GOATS on its own list is rare (2), but its base GOAT is common (5); FROGS takes FROG's 4.5.
  const { pick } = rarestWords(played(['GOATS'], ['FROGS']), key => zipf[key]);
  assert.equal(pick.word, 'FROGS');
  assert.equal(pick.zipf, 4.5);
});

test('plurals of three-letter words (SUQS) never count, but four-letter words ending in SS do', () => {
  assert.deepEqual(rarestWords(played(['SUQS'], ['CATS']), () => undefined), { pick: null, ties: [] });
  const { pick } = rarestWords(played(['SUQS'], ['FOSS']), () => undefined);
  assert.equal(pick.word, 'FOSS');
});

test('unlisted words are rarest; ties go to the longer word, then the higher score, and list in game order', () => {
  const zipf = { home: 5 };
  const { pick, ties } = rarestWords(played(['QOPH', 30], ['HOME'], ['ZOEAE', 12], ['JIAO', 40]), key => zipf[key]);
  assert.equal(pick.word, 'ZOEAE');
  assert.equal(pick.zipf, null);
  assert.deepEqual(ties.map(item => item.word), ['QOPH', 'ZOEAE', 'JIAO']);
  const sameLength = rarestWords(played(['QOPH', 30], ['JIAO', 40]), () => undefined);
  assert.equal(sameLength.pick.word, 'JIAO');
});

test('a single rarest word has no ties besides itself', () => {
  const { pick, ties } = rarestWords(played(['HOME'], ['ABSCOND']), key => ({ home: 5, abscond: 1.8 })[key]);
  assert.equal(pick.word, 'ABSCOND');
  assert.deepEqual(ties.map(item => item.word), ['ABSCOND']);
});

const words = move => move.word;
const onBoard = () => true;

test('HIARNETS shows up as the #2 option whenever HAIRNETS is listed, with I and A swapped', () => {
  const real = move('HAIRNETS', .7, 74, 0, { position: '8D', tiles: 'HAIRNETS' });
  const list = [move('TOP', .8, 30), move('NEXT', .75, 20), real];
  const { moves, shift } = withEasterEgg(list, words, onBoard);
  assert.deepEqual(moves.map(m => m.word), ['TOP', 'HIARNETS', 'NEXT', 'HAIRNETS']);
  const egg = moves[1];
  assert.equal(egg.tiles, 'HIARNETS');
  assert.equal(egg.easter, true);
  assert.equal(egg.real, real);
  assert.equal(egg.score, 74);
  assert.equal(egg.win, .7);
  assert.deepEqual([0, 1, 2, -1].map(shift), [0, 2, 3, -1]);
});

test('the egg keeps the tiles when the I or A is already on the board, and is added only once', () => {
  const through = move('HAIRNETS', .7, 60, 0, { position: '8D', tiles: 'H.IRNETS' });
  const { moves } = withEasterEgg([move('TOP', .8, 30), through], words, onBoard);
  assert.equal(moves[1].tiles, 'H.IRNETS');
  const again = withEasterEgg(moves, words, onBoard);
  assert.equal(again.moves, moves);
  const offBoard = withEasterEgg([move('TOP', .8, 30), move('HAIRNETS', .7, 60, 0, { tiles: 'HAIRNETS' })], words, () => false);
  assert.equal(offBoard.moves[1].tiles, 'HAIRNETS');
});

test('no HAIRNETS, or only a swap of those letters, leaves the list alone', () => {
  const list = [move('TOP', .8, 30), { action: 'exchange', word: 'HAIRNETS', tiles: 'HAIRNETS' }];
  const result = withEasterEgg(list, words, onBoard);
  assert.equal(result.moves, list);
  assert.equal(result.shift(1), 1);
  const named = withEasterEgg([move('TOP', .8, 30), { action: 'place', tiles: 'HAIRNETS', position: '8D' }], () => 'hairnets', onBoard);
  assert.equal(named.moves[1].word, 'HIARNETS');
});

const entry = (index, mine, loss, before, after) => ({ index, mine, loss, before, after });

test('takeaway: a loss turns on your last error that dropped you below 50% for good', () => {
  const entries = [entry(0, true, 7, 60, 40), entry(1, false, 0, 40, 55), entry(2, true, 3, 70, 10), entry(3, false, 0, 10, 0)];
  const { turning, moves, costly } = gameTakeaway(entries, 'loss');
  assert.equal(turning.index, 2);
  assert.deepEqual(moves.map(item => item.index), [2, 0], 'the turning play leads even when another cost more');
  assert.equal(costly, 2);
});

test('takeaway: a win turns on the opponent’s error, and a swing nobody misplayed is not a turning play', () => {
  const entries = [entry(0, true, 9, 50, 20), entry(1, false, 12, 20, 90), entry(2, true, 0, 90, 100)];
  assert.equal(gameTakeaway(entries, 'win').turning.index, 1);
  assert.equal(gameTakeaway([entries[0], entry(1, false, .5, 20, 90)], 'win').turning, null);
  assert.equal(gameTakeaway([entry(0, true, 6, 20, 90)], 'win').turning, null, 'your own play cannot be the loser’s error');
  assert.equal(gameTakeaway([...entries, entry(3, true, 0, 100, 30)], 'win').turning, null, 'the lead must be kept');
});

test('takeaway: the turning play is named early only when refining cannot change it', () => {
  const early = (...values) => ({ ...entry(...values), refining: true });
  const clear = gameTakeaway([early(0, true, 9, 90, 20), early(1, false, 0, 20, 18)], 'loss');
  assert.deepEqual([clear.turning.index, clear.unsure], [0, false]);
  // Turn 2 dips close enough to 50 that it may be where the game really got away.
  const close = gameTakeaway([early(0, true, 9, 90, 20), early(1, true, 6, 40, 30)], 'loss');
  assert.deepEqual([close.turning, close.unsure], [null, true]);
  assert.deepEqual(close.moves.map(item => item.index), [0, 1], 'the moves to work on do not wait');
  const final = gameTakeaway([entry(0, true, 9, 90, 20), entry(1, true, 6, 40, 30)], 'loss');
  assert.deepEqual([final.turning.index, final.unsure], [0, false]);
});

test('takeaway: at most two mistakes, else one inaccuracy, else nothing', () => {
  const four = [5, 9, 30, 6].map((loss, index) => entry(index, true, loss, 60, 60));
  assert.deepEqual(gameTakeaway(four, 'draw').moves.map(item => item.index), [2, 1]);
  const small = gameTakeaway([entry(0, true, 2.5, 60, 60), entry(1, true, 4, 60, 60), entry(2, false, 20, 60, 60)], 'win');
  assert.deepEqual([small.moves.map(item => item.index), small.costly], [[1], 0]);
  assert.deepEqual(gameTakeaway([entry(0, true, 1.9, 60, 60), entry(1, true, null, 60, 60)], 'loss').moves, []);
});

test('the takeaway follows a tuning’s own limits', () => {
  const entries = [{ index: 0, mine: true, loss: 4, before: 80, after: 80 }, { index: 1, mine: true, loss: 3, before: 80, after: 80 }];
  assert.equal(gameTakeaway(entries, 'win').costly, 0);
  assert.equal(gameTakeaway(entries, 'win', { inaccuracy: 1, mistake: 3 }).costly, 2);
});
