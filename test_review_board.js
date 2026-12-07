const test = require('node:test');
const assert = require('node:assert/strict');
const board = require('./review-board.js');

const empty = Array(15).fill('.'.repeat(15));
const place = (grid, row, col, word) => grid.map((line, index) => index !== row ? line
  : line.slice(0, col) + word + line.slice(col + word.length));

test('tile values follow the Crossplay set and blanks score zero', () => {
  assert.equal(board.tileValue('A'), 1);
  assert.equal(board.tileValue('K'), 6);
  assert.equal(board.tileValue('V'), 6);
  assert.equal(board.tileValue('W'), 5);
  assert.equal(board.tileValue('Q'), 10);
  assert.equal(board.tileValue('s'), 0);
  assert.equal(board.tileValue('.'), null);
});

test('each tile belongs to the turn that placed it', () => {
  const afterFirst = place(empty, 7, 6, 'CAT');
  const afterSecond = place(afterFirst, 7, 5, 's');
  const turns = [
    { grid: empty, grid_after: afterFirst },
    { grid: afterFirst, grid_after: afterFirst },
    { grid: afterFirst, grid_after: afterSecond }
  ];
  const owners = board.tileOwners(turns);
  assert.equal(owners.get('7,6'), 0);
  assert.equal(owners.get('7,8'), 0);
  assert.equal(owners.get('7,5'), 2);
  assert.equal(owners.size, 4);
});

test('turns without both boards are skipped', () => {
  const owners = board.tileOwners([{ grid: empty }, null]);
  assert.equal(owners.size, 0);
});

test('premium squares match the Crossplay board', () => {
  assert.equal(board.PREMIUMS.get('A1'), '3L');
  assert.equal(board.PREMIUMS.get('D1'), '3W');
  assert.equal(board.PREMIUMS.get('H4'), '2W');
  assert.equal(board.PREMIUMS.get('H8'), undefined);
});
