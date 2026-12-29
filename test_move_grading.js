const test = require('node:test');
const assert = require('node:assert/strict');
const G = require('./move-grading.js');
const samples = require('./grading-samples.json');
const Review = require('./review-analysis.js');
const Bag = require('./bag-emptying-analysis.js');

const option = (win, points, score = points) => ({ win, points, score, equity: points });
const defaults = G.preset('points');

test('default blowout needs a lead above 80 and 100% win chance for the pre-move leader', () => {
  const settings = G.REVIEW;
  for (const turn of [{ mine: true, mover_score: 301, other_score: 220 },
    { mine: false, mover_score: 220, other_score: 301 }]) {
    assert.equal(G.isBlowout(G.reviewPosition(turn, { mine: 100 }), settings), true);
    assert.equal(G.isBlowout(G.reviewPosition(turn, { mine: 99.99 }), settings), false);
    assert.equal(G.isBlowout(G.reviewPosition(turn, { mine: 0 }), settings), false);
    assert.equal(G.isBlowout(G.reviewPosition(turn, { mine: 100, unavailable: true }), settings), false);
    assert.equal(G.isBlowout(G.reviewPosition(turn, null), settings), false);
  }
  const atLimit = G.reviewPosition({ mine: true, mover_score: 300, other_score: 220 }, { mine: 100 });
  assert.equal(G.isBlowout(atLimit, settings), false);
  const opponent = G.reviewPosition({ mine: true, mover_score: 220, other_score: 301 }, { mine: 1 });
  assert.equal(G.isBlowout(opponent, { ...settings, blowoutWin: 99 }), true);
  assert.equal(G.isBlowout(opponent, { ...settings, blowoutWin: 99, blowout: 'off' }), false);
  assert.equal(G.isBlowout(opponent, { ...settings, blowoutWin: 99, blowoutLead: 81 }), false);
});

test('only a provisional estimate that could switch the grade makes a high-lead turn pending', () => {
  const turn = { mine: true, mover_score: 301, other_score: 220 };
  const before = { mine: 99.99, provisional: true };
  assert.equal(G.blowoutPending(turn, before, G.REVIEW), true);
  assert.equal(G.blowoutPending(turn, { ...before, provisional: false }, G.REVIEW), false);
  assert.equal(G.blowoutPending(turn, { ...before, unavailable: true }, G.REVIEW), false);
  assert.equal(G.blowoutPending(turn, { ...before, retryable: true }, G.REVIEW), false);
  assert.equal(G.blowoutPending(turn, before, { ...G.REVIEW, blowoutLead: 81 }), false);
});

test('default evaluation changes from win probability to immediate score only in blowouts', () => {
  const moves = [option(1, 111, 7), option(.997, 25, 42), option(.95, 88, 42)];
  const standard = G.gradeToday(moves, 1, 0, { spread: 80, leaderWin: 100 });
  assert.deepEqual(standard.best, [0]);
  assert.ok(Math.abs(standard.loss - .3) < 1e-9);

  const blowout = G.gradeToday(moves, 0, 0, { spread: -81, leaderWin: 100 });
  assert.deepEqual(blowout.best, [1, 2]);
  assert.equal(blowout.scoreLoss, 35);
  assert.equal(blowout.loss, 14);
  assert.equal(blowout.category, 'blunder');
  assert.equal(G.grade(moves, 0, { ...G.REVIEW, pointsPerPp: 5 }, 0,
    { spread: -81, leaderWin: 100 }).category, 'mistake');
});

test('close games keep the win chance grade', () => {
  const result = G.grade([option(.60, 10), option(.54, 40)], 1, defaults);
  assert.equal(result.weight, 0);
  assert.ok(Math.abs(result.loss - 6) < 1e-9);
  assert.equal(result.category, 'mistake');
  assert.deepEqual(result.best, [0]);
});

test('a decided game grades the points given up, the same when winning or losing', () => {
  for (const win of [.99, .01]) {
    const result = G.grade([option(win, 40), option(win, 30)], 1, defaults);
    assert.equal(result.weight, 1);
    assert.equal(result.loss, 3.2);  // 10 points, less the 2 that count as a tie
    assert.equal(G.label(result), 'Inaccuracy');
    assert.equal(G.grade([option(win, 40), option(win, 30)], 1, defaults, 0).loss, 4);  // exact with an empty bag
  }
});

test('points alone stop below the capped grade, win chance does not', () => {
  assert.equal(G.grade([option(1, 100), option(1, 0)], 1, defaults).category, 'mistake');
  assert.equal(G.grade([option(1, 100), option(1, 0)], 1, { ...defaults, pointsCap: 'inaccuracy' }).category, 'inaccuracy');
  assert.equal(G.grade([option(1, 100), option(1, 0)], 1, { ...defaults, pointsCap: 'blunder' }).category, 'blunder');
  assert.equal(G.grade([option(.98, 0), option(.80, 0)], 1, defaults).category, 'blunder');
});

test('a riskier high scorer is never Best, and the safe play is not marked down', () => {
  const result = G.grade([option(.98, 10), option(.95, 60)], 0, defaults);
  assert.deepEqual(result.best, [0]);
  assert.equal(G.label(result), 'Best');
});

test('points decide only among moves tied on win chance, by a gap too big to be chance', () => {
  const best = (moves, bag, settings = defaults) => G.grade(moves, 0, settings, bag).best;
  // In a close game too: half a point of win chance is a tie, two points is not.
  assert.deepEqual(best([option(.55, 10), option(.545, 20), option(.53, 60)], 40), [1]);
  // BOINK and KNOB: 1.1 points apart is too close to call, so they share Best, the likeliest to win first.
  assert.deepEqual(best([option(.0468, 20.3), option(.0471, 19.1), option(.04, 12)], 32), [1, 0]);
  // The same 4 points settle it with few tiles left, or many, but not in between.
  assert.deepEqual([40, 22, 21, 8, 7, 1].map(bag => best([option(.5, 14), option(.5, 10)], bag).length), [1, 1, 2, 2, 1, 1]);
  // An empty bag is exact, so any difference counts.
  assert.deepEqual(best([option(1, 14), option(1, 13.9), option(1, 14, 3)], 0), [0, 2]);
  // Estimates are rough, so they need a wide gap.
  const rough = [{ ...option(.5, 24), exact: false }, { ...option(.5, 10), exact: false }];
  assert.deepEqual(best(rough, 5), [0, 1]);
  assert.deepEqual(best([{ ...rough[0], points: 31 }, rough[1]], 5), [0]);
  assert.deepEqual(best([option(.55, 10), option(.545, 20)], 40, { ...defaults, order: 'current' }), [0]);
});

test('a tie in points costs nothing, and the loss starts from its edge', () => {
  const loss = points => G.grade([option(.99, 40), option(.97, points)], 1, { ...defaults, pointsFull: 95 }, 40).loss;
  assert.ok(Math.abs(loss(38) - 2) < 1e-9);
  assert.ok(Math.abs(loss(37.9) - 2.04) < 1e-9);
});

test('exact ties are all Best', () => {
  assert.deepEqual(G.grade([option(1, 20), option(1, 20), option(1, 10)], 0, defaults).best, [0, 1]);
});

test('points phase in without a jump', () => {
  let last = null;
  for (let win = .5; win <= 1; win += .0005) {
    const { loss } = G.grade([option(win, 30), option(win, 10)], 1, defaults);
    if (last !== null) assert.ok(loss >= last && loss - last < .1, String(win));
    last = loss;
  }
});

test('share of chances matches plain loss near 50% and grows at the ends', () => {
  const share = { ...G.preset('share'), share: 100, shareBehind: 100, tie: 0, tieBehind: 0 };
  assert.ok(Math.abs(G.winLoss(.505, .495, share) - 1) < .01);
  assert.ok(G.winLoss(.06, .03, share) > 15);
  assert.equal(G.winLoss(.01, .005, share) < 1, true);
});

test('a drop inside the tie adds nothing extra, and the extra starts from its edge', () => {
  const share = { ...G.preset('share'), share: 100, shareBehind: 100 };
  assert.ok(Math.abs(G.winLoss(.97, .96, share) - 1) < 1e-9);
  const past = G.winLoss(.97, .959, share);
  assert.ok(past > 1.1 && past < 2, String(past));
  assert.ok(Math.abs(G.winLoss(.05, .04, share) - 1) < 1e-9);
});

test('ahead and behind have their own settings', () => {
  const sides = G.preset('sides');
  const loss = (best, played, settings = sides) => G.grade([option(...best), option(...played)], 1, settings, 40).loss;
  // The same points given up cost the player behind more.
  assert.equal(loss([.99, 40], [.99, 20]), 3.6);
  assert.equal(loss([.01, 40], [.01, 20]), 7.2);
  // The same win chance thrown away costs the leader more.
  assert.ok(loss([.97, 10], [.94, 10]) > 5);
  assert.ok(Math.abs(loss([.06, 10], [.03, 10]) - 3) < 1e-9);
  // A gamble with better odds stays Best when behind, though the safe play scores far more. Ahead, that is a tie.
  assert.deepEqual(G.grade([option(.04, 5), option(.032, 30)], 0, sides, 40).best, [0]);
  assert.deepEqual(G.grade([option(.968, 5), option(.96, 30)], 0, sides, 40).best, [1]);
});

test('crossing from ahead to behind never jumps', () => {
  const sides = { ...G.preset('sides'), pointsStart: 50, pointsFull: 60, tieBehind: 0 };
  let last = null;
  for (let win = .2; win <= .8; win += .0005) {
    const loss = G.grade([option(win, 30), option(win - .06, 10)], 1, sides, 40).loss;
    if (last !== null) assert.ok(Math.abs(loss - last) < .15, win + ': ' + last + ' to ' + loss);
    last = loss;
  }
});

test('settings from before the split use the same values on both sides', () => {
  const old = G.normalize({ tie: 2, pointsWeight: 40, share: 30 });
  assert.deepEqual([old.tieBehind, old.weightBehind, old.shareBehind], [2, 40, 30]);
  assert.deepEqual(G.sideOf(.1, old), G.sideOf(.9, old));
});

test('the matching preset gives the current grade and Best on every option', () => {
  const settings = G.importSettings(G.exportSettings(G.preset('today'))).settings;
  const check = (moves, bag) => moves.forEach((_, at) => {
    const now = G.gradeToday(moves, at, bag), fresh = G.grade(moves, at, settings, bag);
    assert.equal(G.label(fresh), G.label(now));
    assert.deepEqual(fresh.best, now.best);
  });
  for (const game of samples) for (const turn of game.turns)
    check(turn.moves.map(([name, score, win, equity, points]) => ({ name, score, win, equity, points })), turn.bag);
  // Near ties at every win chance, where the review picks Best by score or by margin.
  let seed = 7;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  for (let round = 0; round < 4000; round++) {
    const top = [0, .004, .01, .03, .5, .97, .99, .996, 1][round % 9], spread = [.004, .02, .12][round % 3];
    check(Array.from({ length: 6 }, () => ({ win: Math.min(1, Math.max(0, top - spread * Math.round(random() * 8) / 8)),
      score: Math.round(random() * 5), equity: Math.round(random() * 5), points: random() * 40 })), [0, 10, 40][round % 4 % 3]);
  }
});

test('settings survive export and import, and bad files are refused', () => {
  const picked = { ...defaults, pointsStart: 90, pointsCap: 'blunder' };
  const file = G.importSettings(G.exportSettings(picked, ' Ed '));
  assert.deepEqual(file, { name: 'Ed', settings: picked });
  assert.throws(() => G.importSettings('nope'), /JSON/);
  assert.throws(() => G.importSettings('{"settings":{}}'), /grading file/);
  const odd = G.normalize({ pointsStart: 98, pointsFull: 60, inaccuracy: 9, mistake: 2, blunder: 'x', extra: 1 });
  assert.equal(odd.pointsFull, 99);
  assert.ok(odd.inaccuracy < odd.mistake && odd.mistake < odd.blunder);
  assert.equal('extra' in odd, false);
  // Files from before the tie rules still load, and one that matched the review still does.
  const old = settings => G.importSettings(JSON.stringify({ format: G.FORMAT, version: 1, settings })).settings;
  assert.deepEqual([old({ pointsPerPp: 3, pointsFree: 2 }).order, old({ pointsPerPp: 3 }).pointsPerPp], ['points', 3]);
  assert.ok(G.isReview(old({ pointsWeight: 0, tie: 1 })));
});

test('points come from the final margin when it is known', () => {
  const move = { equity: 1, staticEquity: 2, margin: 3 };
  assert.deepEqual([0, 10, 40].map(bag => G.optionPoints(move, bag).points), [1, 3, 1]);
  assert.deepEqual(G.optionPoints({ equity: 1, staticEquity: 2 }, 10), { points: 2, exact: false });
});

test('the current grade matches the review rules on every sample move', () => {
  for (const game of samples) for (const turn of game.turns) {
    const moves = turn.moves.map(([name, score, win, equity, points]) => ({ name, score, win, equity, points }));
    const now = G.gradeToday(moves, turn.played, turn.bag);
    assert.equal(now.category, Review.qualityBand(now.loss));
    const fresh = G.grade(moves, turn.played, defaults);
    assert.ok(fresh.loss >= 0 && fresh.order.length === moves.length && fresh.best.includes(fresh.order[0]));
  }
});

test('the final margin divides every turn by every sampled game', () => {
  const state = Bag.create({ moves: [{ action: 'place', position: '8H', tiles: 'CAT', score: 10, equity: 10 }], actualIndex: 0,
    bagEmptyingIndices: [], bagCount: 10, finalTurnsRemaining: 0, seed: 1 });
  // Two games: the play for 10, a reply for 20 in both, and a third turn for 30 that only one game reached.
  Bag.incorporate(state, { start: 0, offset: 0, completed: 2, moves: [{ samples: 2, terminalSamples: 2, win: .5, winSum: 1, equity: 0,
    residualSum: 0, equityStatistics: [[0, 0, 20, 2], [0, 1, 40, 2], [1, 0, 30, 1]] }] });
  const [move] = Bag.finish(state, 2, false).moves;
  assert.equal(move.margin, 5);
  assert.equal(move.equity, 20);
});

test('the review starts from today’s grades, and any change is a custom tuning', () => {
  assert.ok(G.isReview(G.REVIEW) && G.isReview({ ...G.REVIEW }));
  assert.equal(G.isReview({ ...G.REVIEW, inaccuracy: 3 }), false);
  assert.equal(G.isReview(defaults), false);
});

test('the tuning is marked whichever rule changed the grade', () => {
  const role = (moves, settings, bag = 18) => G.tuningRole(G.grade(moves, 1, settings, bag), G.gradeToday(moves, 1, bag));
  const share = { ...G.REVIEW, share: 80, shareBehind: 80 };
  // 8.9% to 4.7% loses 4.2, but nearly half of the wins. Points have no part in it.
  const behind = [option(.089, 59.5), option(.047, 32.2)];
  assert.equal(G.pointsRole(behind, 1, share, 18), 'none');
  assert.equal(role(behind, share), 'changed');
  assert.equal(role([option(.30, 40), option(.27, 40)], share), 'counted');
  assert.equal(role([option(.60, 40), option(.54, 10)], { ...G.REVIEW, mistake: 7 }), 'changed');  // limits alone
  assert.equal(role(behind, G.REVIEW), 'none');
});

test('every turn has a Best, whatever the settings', () => {
  let seed = 7;
  const random = () => (seed = seed * 48271 % 2147483647) / 2147483647, pick = list => list[Math.floor(random() * list.length)];
  for (let round = 0; round < 4000; round++) {
    const settings = G.normalize(Object.fromEntries(Object.entries(G.FIELDS).map(([key, field]) =>
      [key, field.options ? pick(field.options) : field.min + random() * (field.max - field.min)])));
    const bag = pick([0, 1, 7, 8, 21, 22, 80]), base = random(), spread = pick([0, .001, .02, .5]);
    const moves = Array.from({ length: 1 + Math.floor(random() * 15) }, () => ({ ...option(Math.max(0, Math.min(1, base - random() * spread)), Math.round(random() * 60 - 30)), exact: random() < .8 }));
    const result = G.grade(moves, 0, settings, bag);
    assert.ok(result.best.length && result.best.every(at => moves[at]), JSON.stringify({ settings, bag, moves }));
    assert.deepEqual(result.order.slice(0, result.best.length).sort(), [...result.best].sort());
    assert.ok(result.best.every(at => result.losses[at].loss === 0));
  }
});

test('points are told apart: they changed the grade, only counted, or did not count', () => {
  const role = (moves, settings = defaults) => G.pointsRole(moves, 1, settings, 30);
  assert.equal(role([option(.99, 40), option(.99, 30)]), 'changed');
  assert.equal(role([option(.99, 40), option(.975, 37)]), 'counted');
  assert.equal(role([option(.99, 40), option(.99, 39)]), 'none');       // shares Best
  assert.equal(role([option(.55, 40), option(.55, 30)]), 'changed');    // not Best, even in a close game
  assert.equal(role([option(.60, 40), option(.54, 10)]), 'none');
  assert.equal(role([option(.99, 40), option(.99, 30)], G.REVIEW), 'none');
});
