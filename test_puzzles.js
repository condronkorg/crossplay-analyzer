const test = require('node:test');
const assert = require('node:assert/strict');
globalThis.CrossplayBoard = require('./review-board.js');
const { play, optionOf, fromGame, rate, swapKey, keyOf } = require('./puzzles.js');

const empty = Array(15).fill('.'.repeat(15));
const withCat = empty.map((row, index) => index === 7 ? '......CAT......' : row);
const tiles = text => text.split(' ').map(item => ({ coord: item.slice(0, -1), letter: item.at(-1) }));

test('a play needs one connected line, through the center first', () => {
  assert.equal(play(empty, tiles('A1C A2A')), null);
  assert.equal(play(empty, tiles('H8C H10A')), null, 'a gap');
  assert.equal(play(withCat, tiles('A1O B1X')), null, 'away from the tiles');
  assert.equal(play(withCat, tiles('J8S J9O I7X')), null, 'not one line');
  assert.equal(play(withCat, []), null);
});

test('words, points and position of a play', () => {
  const first = play(empty, tiles('G8C H8A I8T'));
  assert.deepEqual([first.word, first.position, first.score], ['CAT', '8G', 5]);
  const hook = play(withCat, tiles('J8s J9O'));
  assert.deepEqual(hook.words, ['sO', 'CATs']);
  assert.equal(hook.position, 'J8');
  assert.equal(play(withCat, tiles('J8S')).word, 'CATS', 'one tile reads along the longer word');
  const sweep = play(empty, tiles('C8C D8U E8R F8A G8T H8E I8S'));
  const six = play(empty, tiles('D8U E8R F8A G8T H8E I8S'));
  assert.ok(sweep.score > six.score + 40, 'seven tiles add the sweep bonus');
});

test('an engine move becomes an option by the tiles it places', () => {
  const across = optionOf({ action: 'place', position: '8G', tiles: '...S', score: 6, win: .5, equity: 99, staticEquity: 8, leave: 'TA' }, withCat);
  assert.deepEqual([across.key, across.word, across.keep, across.win, across.leave], ['J8S', 'CATS', 2, 50, 'AT']);
  assert.equal(optionOf({ action: 'exchange', position: '', tiles: 'UI', score: 0, win: .4, equity: 1 }, withCat).key, swapKey('IU'));
  assert.equal(optionOf({ action: 'pass', position: '', tiles: '', score: 0, win: .4, equity: 0 }, withCat), null);
  assert.equal(keyOf(tiles('J9O J8s')), 'J8s J9O');
});

const turn = (extra = {}) => ({ mine: true, grid: empty, rack: 'ACERSTU', bag_count: 86, mover_score: 0, other_score: 0, action: 'CAT 8G 5', swapped_tiles: null, ...extra });
const move = (position, text, win) => ({ action: 'place', position, tiles: text, score: 5, win, equity: 5, staticEquity: 5, leave: '' });
const result = (best, played = .5) => ({ seed: 7, iterationsCompleted: 277, moves: [move('8G', 'CRATE', best), move('8G', 'CAT', played)] });

test('only your own costly turns with tiles in the bag become puzzles', () => {
  const made = (one, value) => fromGame({ id: 'g', turns: [one] }, () => value);
  assert.equal(made(turn(), result(.56)).length, 1);
  assert.equal(made(turn(), result(.54)).length, 0, 'under 5 points');
  assert.equal(made(turn({ mine: false }), result(.9)).length, 0);
  assert.equal(made(turn({ bag_count: 0 }), result(.9)).length, 0);
  assert.equal(made(turn(), null).length, 0, 'not analyzed');
  assert.equal(made(turn({ action: 'TACT 8G 9' }), result(.9)).length, 0, 'the played move has no win chance');
});

test('plays tried before stay in the list while the draws are the same, and can be the best', () => {
  const tried = { ...optionOf(move('8G', 'CURATES', .8), empty) }, review = { id: 'g', turns: [turn()] };
  const [puzzle] = fromGame(review, () => result(.6), { 'g-0': { seed: 7, more: [tried] } });
  assert.deepEqual(puzzle.options.map(item => item.word), ['CURATES', 'CRATE', 'CAT']);
  assert.equal(puzzle.best.word, 'CURATES');
  assert.equal(Math.round(puzzle.loss), 30);
  assert.equal(fromGame(review, () => result(.6), { 'g-0': { seed: 8, more: [tried] } })[0].best.word, 'CRATE');
  rate(puzzle, [...puzzle.options, puzzle.options[0]]);
  assert.equal(puzzle.options.length, 3, 'a play counts once');
});
