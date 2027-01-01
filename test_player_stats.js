const test = require('node:test');
const assert = require('node:assert/strict');
const { boxOf, cloudOf, gameTimes, gameStats, summarize, rolling, progress, ratingHistory, rate, chance, ratingStep } = require('./player-stats.js');

const grid = Array(15).fill('.'.repeat(15));
const turn = (mine, action, score, extra = {}) => ({ mine, action, score, grid, rack: 'ABCDEFG', bag_count: 50, ...extra });
const side = (values = {}) => ({ turns: 0, points: 0, rated: 0, lost: 0, drawTotal: 0, draws: 0, sweeps: 0, missed: 0,
  grades: { best: 0, excellent: 0, inaccuracy: 0, mistake: 0, blunder: 0 }, ...values });
const entry = (id, timestamp, mine, theirs, stats = null) => ({
  game: { id, timestamp, my_score: mine, opponent_score: theirs, opponent: id },
  result: mine > theirs ? 'win' : mine < theirs ? 'loss' : 'draw', stats });
const analyzed = (mine, low = { value: 40, index: 0 }, word = null) => ({ analyzed: true, word, low, sides: [side(mine), side()] });

test('the best word is yours, never a swap, a pass or the opponent\'s', () => {
  const stats = gameStats({ turns: [turn(false, 'QUARTZ 8H 99', 99), turn(true, 'SWAP 0', 0), turn(true, 'C(A)B 8H 20', 20), turn(true, 'PASS', 0)] });
  assert.deepEqual(stats, { word: { word: 'CAB', score: 20, index: 2 }, analyzed: false });
  assert.equal(gameStats({ turns: [turn(true, 'SWAP 0', 0)] }).word, null);
});

test('grades, losses and the low point come from the finished analysis', () => {
  const review = { turns: [turn(true, 'CAB 8H 20', 20), turn(false, 'FED 9H 18', 18), turn(true, 'BAD 10H 12', 12)] };
  const point = (turnIndex, category, loss) => ({ turnIndex, category, loss });
  const stats = gameStats(review, {
    quality: { points: [point(0, 'best', 0), point(1, 'blunder', 12), point(2, 'best', 1.5)] },
    trend: { turns: [{ before: { mine: 50 }, move: { mine: 55 }, draw: { mine: 61 }, hasDraw: true },
      { before: { mine: 61 }, move: { mine: 22 } }, { before: { mine: 30 }, move: { mine: 48 } }] },
    movesFor: () => [], isTop: item => item.loss === 0 });
  const [you, them] = stats.sides;
  assert.equal(you.grades.best, 1);
  assert.equal(you.grades.excellent, 1);
  assert.equal(them.grades.blunder, 1);
  assert.equal(you.lost, 1.5);
  assert.equal(you.points, 32);
  assert.deepEqual(stats.low, { value: 22, index: 1 });
});

test('record, streak and averages use every finished game', () => {
  const { record, analyzed: count, finished } = summarize([entry('old', 1, 300, 400), entry('new', 3, 420, 380), entry('mid', 2, 390, 360),
    { game: { id: 'x', timestamp: 4 }, result: 'complete', stats: null }]);
  assert.deepEqual([record.win, record.loss, record.draw, record.scored], [2, 1, 0, 3]);
  assert.deepEqual(record.streak, { kind: 'win', count: 2 });
  assert.equal(record.myAverage, 370);
  assert.equal(count, 0);
  assert.equal(finished, 4);
});

test('blowout grades do not inflate win chance lost in player statistics', () => {
  const review = { turns: [turn(true, 'CAB 8H 20', 20)] };
  const stats = gameStats(review, { quality: { points: [{
    turnIndex: 0, category: 'blunder', loss: 12, scoreLoss: 30, winLoss: 0,
    playedMove: { word: 'CAB', score: 20 }, bestMove: { word: 'BAKE', score: 50 },
  }] }, movesFor: () => [] });
  assert.equal(stats.sides[0].grades.blunder, 1);
  assert.equal(stats.sides[0].lost, 0);
  assert.deepEqual(stats.causes, {}, 'not a way of losing win chance');
});

test('luck, skill and comebacks use analyzed games; sums run over all their moves', () => {
  const { best, sides } = summarize([
    entry('a', 1, 400, 300, analyzed({ rated: 10, lost: 20, draws: 10, drawTotal: 30 }, { value: 8, index: 4 })),
    entry('b', 2, 310, 390, analyzed({ rated: 30, lost: 30, draws: 8, drawTotal: -25 }, { value: 1, index: 9 })),
    entry('c', 3, 500, 499)]);
  assert.equal(best.lucky.game.id, 'a');
  assert.equal(best.unlucky.game.id, 'b');
  assert.equal(best.played.game.id, 'b');
  assert.equal(best.comeback.game.id, 'a', 'a loss is no comeback');
  assert.equal(best.comeback.index, 4);
  assert.equal(best.score.game.id, 'c');
  assert.equal(best.margin.game.id, 'a');
  assert.equal(best.close.game.id, 'c');
  assert.equal(sides[0].lost / sides[0].rated, 50 / 40);
});

test('one analyzed game is not both luckiest and unluckiest', () => {
  const { best } = summarize([entry('a', 1, 400, 300, analyzed({ draws: 5, drawTotal: 3 }))]);
  assert.equal(best.lucky.game.id, 'a');
  assert.equal(best.unlucky, null);
  assert.equal(best.close, null);
  assert.deepEqual(Object.values(summarize([]).best).filter(Boolean), []);
});

test('weak moves are grouped once by what Best had, and stages by the bag', () => {
  const move = (word, score, action = 'place', tiles = word, position = '8H') => ({ word, score, action, tiles, position });
  const point = (turnIndex, loss, playedMove, bestMove) => ({ turnIndex, loss, category: loss < 2 ? 'best' : loss < 5 ? 'inaccuracy' : loss < 10 ? 'mistake' : 'blunder', playedMove, bestMove });
  const played = move('CAB', 20);
  const review = { turns: [90, 61, 60, 22, 21, 0].map(bag => turn(true, 'CAB 8H 20', 20, { bag_count: bag })) };
  const stats = gameStats(review, { trend: null, movesFor: () => [], isTop: () => true, quality: { points: [
    point(0, 12, played, move('RETAINS', 70)),
    point(1, 3, played, move('Swap QV', 0, 'exchange', 'QV', '')),
    point(2, 6, played, move('BIG', 25)),
    point(3, 7, played, move('AB', 15)),
    point(4, 2, played, move('CAD', 24)),
    point(5, 1, played, move('BIG', 40))] } });
  assert.deepEqual(Object.fromEntries(Object.entries(stats.causes).map(([key, item]) => [key, [item.moves, item.lost, item.worst.index]])),
    { sweep: [1, 12, 0], swap: [1, 3, 1], score: [1, 6, 2], position: [1, 7, 3], similar: [1, 2, 4] });
  const none = { left: 0, leftMoves: 0 };
  assert.deepEqual(stats.stages[0], { opening: { moves: 2, lost: 15, ...none }, middle: { moves: 2, lost: 13, ...none },
    late: { moves: 1, lost: 2, ...none }, empty: { moves: 1, lost: 1, ...none } });
  const both = summarize([entry('a', 1, 400, 300, stats), entry('b', 2, 400, 300, stats)]);
  assert.deepEqual(both.causes.map(item => item.cause), ['sweep', 'position', 'score', 'swap', 'similar']);
  assert.equal(both.causes[0].lost, 24);
  assert.equal(both.causes[0].worst.game.id, 'b', 'ties go to the newer game');
  assert.deepEqual(both.stages[0].sides[0], { moves: 4, lost: 30, ...none });
});

test('endgame moves count the points left even when no win chance was lost', () => {
  const move = (word, score, equity) => ({ word, score, equity, action: 'place', tiles: word, position: '8H' });
  const point = (turnIndex, playedMove, bestMove) => ({ turnIndex, loss: 0, category: 'best', playedMove, bestMove });
  // Equity is the final margin the move leads to: its points less the opponent's best reply.
  const juba = move('JUBA', 36, 1), jube = move('JUBE', 45, 10), free = move('FREE', 35, 35);
  const turns = [turn(true, 'CAB 8H 20', 20, { bag_count: 3 }), turn(true, 'JUBA 8H 36', 36, { bag_count: 0 }), turn(false, 'FREE 8H 35', 35, { bag_count: 0 })];
  const stats = gameStats({ turns }, { trend: null, isTop: () => true, movesFor: item => item === turns[1] ? [jube, juba] : [free],
    quality: { points: [point(0, move('CAB', 20, 4), move('BIG', 25, 9)), point(1, juba, juba), point(2, free, free)] } });
  assert.deepEqual(stats.stages[0].empty, { moves: 1, lost: 0, left: 9, leftMoves: 1 });
  assert.deepEqual(stats.stages[1].empty, { moves: 1, lost: 0, left: 0, leftMoves: 1 });
  assert.deepEqual(stats.stages[0].late, { moves: 1, lost: 0, left: 0, leftMoves: 0 });
  const empty = summarize([entry('a', 1, 400, 300, stats), entry('b', 2, 400, 300, stats)]).stages.at(-1);
  assert.deepEqual(empty.sides[0], { moves: 2, lost: 0, left: 18, leftMoves: 2 });
});

// Twenty-five games rated the way NYT does it, from the first one at 1000.
function ratedGames() {
  let rating = 1000;
  const after = [], games = Array.from({ length: 25 }, (_, index) => {
    const won = index % 3 !== 1, opponent_elo = 1100 + index * 17 % 250, start_elo = index < 2 ? 1000 : after[index - 2];
    after.push(rating = rate(rating, opponent_elo, won ? 1 : 0, ratingStep(index)));
    return { id: 'g' + index, status: 'completed', timestamp: index + 1, my_score: won ? 400 : 300, opponent_score: 350, opponent_elo, start_elo };
  });
  return { games, after };
}
const close = (found, wanted) => assert.ok(Math.abs(found - wanted) < .01, found + ' is not ' + wanted);

test('every past rating is worked back from the current one', () => {
  const { games, after } = ratedGames();
  const history = ratingHistory([...games].reverse(), { elo: after.at(-1), games: 25 });
  assert.equal(history.length, 25);
  close(history[0].before, 1000);
  history.forEach((item, index) => { assert.equal(item.game.id, 'g' + index); close(item.after, after[index]); });
  // A list that starts later still knows how many games came first.
  const recent = ratingHistory(games.slice(8), { elo: after.at(-1), games: 25 });
  close(recent[0].after, after[Number(recent[0].game.id.slice(1))]);
  assert.ok(recent.length >= 16);
});

test('ratings NYT does not confirm are left out, and noted ones are always kept', () => {
  const { games, after } = ratedGames();
  assert.deepEqual(ratingHistory(games, { elo: 2000, games: 25 }), []);
  assert.deepEqual(ratingHistory(games), []);
  const noted = games.map((game, index) => ({ ...game, start_elo: undefined, ...(index > 22 ? { my_elo: after[index] } : {}) }));
  assert.deepEqual(ratingHistory(noted, { elo: 2000, games: 25 }).map(item => item.after), after.slice(23));
  assert.deepEqual(ratingHistory([], { elo: 1200 }), []);
});

test('games left early are counted by who left, and only where NYT shows how they ended', () => {
  const ended = (id, left) => { const item = entry(id, 1, 300, 200); if (left) item.game.left = left; return item; };
  assert.deepEqual(summarize([ended('a', 'none'), ended('b', 'opponent'), ended('c', 'me'), ended('d', 'opponent'), ended('e')]).left,
    { games: 4, you: 1, opponents: 2 });
  assert.equal(summarize([ended('a')]).left, null);
});

test('pace and opponents are averaged over the games that have them', () => {
  const rated = (id, timestamp, extra) => { const item = entry(id, timestamp, 300, 200); Object.assign(item.game, extra); return item; };
  const entries = [rated('b', 2, { opponent_elo: 1300, opponent_turn_time: 1080, turn_count: 20 }),
    rated('a', 1, { opponent_elo: 1100, opponent_turn_time: 480, turn_count: 10 }), rated('c', 3, { start_elo: 1452 })];
  const stats = summarize(entries, { elo: 1234.6, turn_seconds: 90 });
  assert.equal(stats.rating.now, 1234.6);
  assert.equal(stats.rating.peak, 1452);
  assert.equal(stats.rating.opponentPeak, Math.max(...entries.map(({ game }) => game.opponent_elo).filter(Number.isFinite)));
  assert.equal(stats.rating.all.opponents, 1200);
  assert.equal(stats.opponentTurnSeconds, 120);  // over 9 and 4 turns: NYT doesn't time the first
  assert.equal(stats.turnSeconds, 90);
  const none = { you: null, opponents: null };
  assert.deepEqual(summarize([entry('x', 1, 3, 2)]).rating, { now: null, peak: null, opponentPeak: null, history: [], week: none, all: none });
});

test('the biggest upset is the win over the opponent rated furthest above you', () => {
  const game = (id, timestamp, mine, theirs, start_elo, opponent_elo) => {
    const item = entry(id, timestamp, mine, theirs);
    Object.assign(item.game, { start_elo, opponent_elo });
    return item;
  };
  const entries = [game('even', 1, 300, 200, 1500, 1520), game('upset', 2, 300, 290, 1200, 1410), game('lost', 3, 200, 300, 1000, 1600)];
  const { upset } = summarize(entries).best;
  assert.deepEqual([upset.game.id, upset.value, upset.rating], ['upset', 210, 1410]);
  assert.equal(upset.chance.toFixed(3), '0.230');
  assert.equal(summarize([game('x', 1, 300, 200, 1500, 1400), entry('y', 2, 300, 200)]).best.upset, null);
});

test('games that tie for a record are all kept, newest first', () => {
  const graded = (id, timestamp, mine, theirs, best, blunder) => {
    const item = entry(id, timestamp, mine, theirs);
    const grades = { best, excellent: 2, inaccuracy: 0, mistake: 0, blunder };
    const side = { turns: 12, points: 0, rated: 12, lost: 10, drawTotal: 0, draws: 0, sweeps: 0, missed: 0, grades };
    return { ...item, stats: { word: null, analyzed: true, sides: [side, side] } };
  };
  const { best } = summarize([graded('old', 1, 300, 299, 7, 0), graded('mid', 2, 280, 281, 9, 1), graded('new', 3, 300, 200, 4, 0)]);
  const ids = pick => pick.ties.map(item => item.game.id);
  assert.deepEqual([best.clean.games, ids(best.clean)], [3, ['new', 'old']]);
  assert.deepEqual([best.bests.value, best.bests.moves, ids(best.bests)], [9, 12, ['mid']]);
  assert.deepEqual([best.close.value, ids(best.close)], [1, ['mid', 'old']]);
  assert.deepEqual([best.score.value, ids(best.score)], [300, ['new', 'old']]);
});

test('combined scores and game times have a highest and a lowest, without games that were left early', () => {
  const played = (id, timestamp, mine, theirs, hours, left = 'none') => {
    const item = entry(id, timestamp, mine, theirs);
    Object.assign(item.game, { left }, hours && { my_turn_time: hours * 1800, opponent_turn_time: hours * 1800 });
    return item;
  };
  const ids = pick => pick && [pick.value, ...pick.ties.map(item => item.game.id)];
  const games = [played('a', 1, 400, 380, 5), played('b', 2, 300, 310, 2), played('c', 3, 310, 300, 9), played('untimed', 4, 390, 350, 0),
    played('quit', 5, 40, 20, .1, 'opponent'), played('ghosted', 6, 60, 50, 300, 'me')];
  const { best } = summarize(games);
  assert.deepEqual(ids(best.highest), [780, 'a']);
  assert.deepEqual(ids(best.lowest), [610, 'c', 'b']);
  assert.deepEqual(ids(best.fastest), [7200, 'b']);
  assert.deepEqual(ids(best.slowest), [32400, 'c']);
  // Against one opponent, only those games count.
  assert.deepEqual(ids(summarize(games, null, 0, game => game.id !== 'a').best.highest), [740, 'untimed']);
  // One game, or every game equal, has no separate lowest.
  const alone = summarize(games.slice(0, 1)).best;
  assert.deepEqual([ids(alone.highest), alone.lowest, alone.fastest, ids(alone.slowest)], [[780, 'a'], null, null, [18000, 'a']]);
  assert.equal(summarize([entry('x', 1, 300, 200)]).best.slowest, null);
});

test('the most and fewest moves count both players, without games that were left early', () => {
  const played = (id, timestamp, turn_count, left = 'none') => {
    const item = entry(id, timestamp, 300, 200);
    Object.assign(item.game, { turn_count, left });
    return item;
  };
  const ids = pick => pick && [pick.value, ...pick.ties.map(item => item.game.id)];
  const games = [played('a', 1, 23), played('b', 2, 31), played('c', 3, 23), played('unknown', 4, null), played('quit', 5, 4, 'opponent'), played('ghosted', 6, 40, 'me')];
  const { best } = summarize(games);
  assert.deepEqual(ids(best.longest), [31, 'b']);
  assert.deepEqual(ids(best.shortest), [23, 'c', 'a']);
  // One game, or every game equal, has no separate fewest.
  const alone = summarize(games.slice(0, 1)).best;
  assert.deepEqual([ids(alone.longest), alone.shortest], [[23, 'a'], null]);
  assert.equal(summarize([entry('x', 1, 300, 200)]).best.longest, null);
});

test('the last 7 days have their own average ratings', () => {
  const day = 86400, today = 100 * day;
  const entries = [[80, 1200, 1500], [94, 1300, 1400], [99, 1340, 1300]].map(([on, my_elo, opponent_elo]) => {
    const item = entry('d' + on, on * day, 300, 200);
    Object.assign(item.game, { my_elo, opponent_elo });
    return item;
  });
  const { week, all } = summarize(entries, null, today).rating;
  assert.deepEqual(week, { you: 1320, opponents: 1350 });
  assert.deepEqual(all, { you: 1280, opponents: 1400 });
  assert.deepEqual(summarize(entries, null, today + 30 * day).rating.week, { you: null, opponents: null });
});

// Rated games in finish order: [mine, theirs, your win chance lost, the opponent's, seconds you took, opponent's rating].
const ratedRun = rows => {
  let rating = 1000;
  return rows.map(([mine, theirs, lost, lostTheirs, seconds, opponent], index) => {
    const item = entry('g' + index, index + 1, mine, theirs, lost === null ? null
      : { ...analyzed({}), sides: [side({ turns: 11, rated: 10, lost }), side({ turns: 10, rated: 10, lost: lostTheirs })] });
    Object.assign(item.game, { start_elo: rating, opponent_elo: opponent, my_turn_time: seconds });
    rating = item.game.my_elo = rate(rating, opponent, mine > theirs ? 1 : mine < theirs ? 0 : .5, ratingStep(index));
    return item;
  });
};

test('skill and luck add up to the result, and the larger part decided it', () => {
  const { history } = summarize(ratedRun([[300, 200, 20, 60, 1, 1000], [300, 200, 50, 40, 1, 1000], [200, 300, 45, 15, 1, 1000],
    [200, 300, 10, 40, 1, 1000], [300, 300, 10, 40, 1, 1000], [300, 200, null, null, 1, 1000]])).rating;
  assert.deepEqual(history.map(({ skill, luck, by }) => [skill, luck, by]), [[40, 10, 'skill'], [-10, 60, 'luck'], [-30, -20, 'skill'],
    [30, -80, 'luck'], [30, -30, null], [undefined, undefined, undefined]]);
});

test('results by opponent strength go by the ratings when each game started', () => {
  const { strength } = summarize(ratedRun([[300, 200, 20, 0, 1, 1100], [200, 300, null, null, 1, 1600], [300, 200, 30, 0, 1, 900], [250, 250, 10, 0, 1, 1200]]));
  // Your ratings going in: 1000, 1128, 1116, 1156.
  assert.deepEqual(strength.map(group => [group.kind, group.win, group.loss, group.draw, group.lost, group.rated]),
    [['higher', 1, 1, 0, 20, 10], ['even', 0, 0, 1, 10, 10], ['lower', 1, 0, 0, 30, 10]]);
  assert.deepEqual(summarize([entry('unrated', 1, 300, 200)]).strength, []);
  assert.equal(chance(1200, 1200), .5);
});

test('pace compares the faster and slower halves, once there are enough games', () => {
  const rows = [90, 10, 80, 20, 70, 30, 60, 40, 50].map((seconds, i) => [300 - i * 30, 200, seconds, 0, seconds * 100, 1000]);
  const { pace } = summarize(ratedRun(rows));
  assert.deepEqual([pace.split, pace.faster.games, pace.slower.games, pace.faster.lost, pace.slower.lost], [500, 4, 5, 100, 350]);
  assert.deepEqual([pace.faster.win, pace.slower.win], [2, 2]);
  assert.equal(summarize(ratedRun(rows.slice(0, 7))).pace, null);
});

test('a game\'s time is both totals together, with each average leaving out the first turn as NYT does', () => {
  const turns = [turn(true, 'CAT 8G 5', 5), turn(false, 'DOG 8G 5', 5), turn(true, 'PASS 0', 0), turn(false, 'PASS 0', 0), turn(true, 'PASS 0', 0)];
  assert.deepEqual(gameTimes({ my_turn_time: 7200, opponent_turn_time: 1800 }, turns),
    { mine: { total: 7200, perTurn: 3600 }, theirs: { total: 1800, perTurn: 1800 }, total: 9000 });
  // Without both times there is no game total; without either there is nothing to show.
  assert.deepEqual(gameTimes({ my_turn_time: 7200 }, turns.slice(0, 2)),
    { mine: { total: 7200, perTurn: null }, theirs: { total: null, perTurn: null }, total: null });
  assert.equal(gameTimes({}, turns), null);
});

test('one opponent\'s games are summed up on their own, with the ratings still worked out over every game', () => {
  const entries = ratedRun([[300, 200, 20, 0, 1, 1100], [200, 300, 10, 0, 1, 1600], [300, 200, 30, 0, 1, 900]]);
  entries.forEach((entry, i) => { entry.game.opponent = i === 1 ? 'Birch' : 'Ash'; });
  const every = summarize(entries), ash = summarize(entries, null, undefined, game => game.opponent === 'Ash');
  assert.deepEqual([ash.record.win, ash.record.loss, ash.finished, ash.sides[0].lost], [2, 0, 2, 50]);
  assert.equal(ash.rating.now, every.rating.now);
  assert.deepEqual(ash.rating.history, every.rating.history.filter(item => item.game.opponent === 'Ash'));
  assert.equal(ash.rating.history.length, 2);
});

test('points per move are boxed up with quartiles, whiskers and the far scores', () => {
  const box = boxOf([30, 10, 20, 40, 100, 20]);
  assert.deepEqual([box.count, box.median, box.low, box.high, box.from, box.to, box.far], [6, 25, 20, 37.5, 10, 40, [100]]);
  assert.equal(box.average.toFixed(2), '36.67');
  assert.equal(box.deviation.toFixed(2), '32.66');
  assert.equal(boxOf([1, 2, 3, 4]), null);
});

test('the cloud peaks at the most common score, stays on the scale and has none under five moves', () => {
  const cloud = cloudOf([0, 18, 19, 20, 20, 21, 22, 80], 90);
  const peak = cloud.reduce((top, point) => point[1] > top[1] ? point : top);
  assert.equal(peak[1], 1);
  assert.ok(Math.abs(peak[0] - 20) < 1.5, String(peak[0]));
  assert.ok(cloud.every(([score, height]) => score >= 0 && score <= 90 && height >= 0 && height <= 1));
  const near = at => cloud.reduce((best, point) => Math.abs(point[0] - at) < Math.abs(best[0] - at) ? point : best)[1];
  assert.ok(near(80) > near(60) && near(0) > near(8), 'one far move is a hill of its own');
  assert.deepEqual(cloudOf([1, 2, 3, 4], 20), []);
  assert.ok(cloudOf([0, 0, 0, 0, 0], 20).every(([, height]) => Number.isFinite(height)));
});

test('points per move compare you, opponents, the Best option, results and stages', () => {
  const turns = [20, 0, 30, 50, 10].flatMap((score, i) => [turn(true, 'CAB 8H', score, { bag_count: 80 }), turn(false, 'FED 9H', 40 + i)]);
  const stats = gameStats({ turns }, { quality: { points: turns.map((_, turnIndex) => ({ turnIndex, category: 'best', loss: 0, bestMove: { score: 60 } })) },
    trend: { turns: [] }, movesFor: () => [], isTop: () => true });
  const { points } = summarize([{ ...entry('a', 1, 400, 300), stats }]);
  assert.deepEqual([points.you.average, points.opponents.average, points.best.average], [22, 42, 60]);
  assert.deepEqual(points.you.moves.map(move => move.score), [0, 10, 20, 30, 50]);
  assert.deepEqual([points.win.count, points.loss], [5, null]);
  assert.deepEqual(points.stages.map(({ box }) => box?.count ?? 0), [5, 0, 0, 0]);
  assert.deepEqual([points.you.big, points.you.small, points.you.sweeps], [.2, .4, 0]);
  assert.deepEqual([points.opponents.big, points.opponents.small], [1, 0]);
});

test('a sweep counts for the move played and for the Best option on their own', () => {
  const sweep = { action: 'place', position: '8A', tiles: 'ABCDEFG', score: 80 }, short = { action: 'place', position: '8H', tiles: 'CAB', score: 20 };
  const scoresOf = (action, score, bestMove) => gameStats({ turns: [turn(true, action, score)] }, { quality: { points: [{ turnIndex: 0, category: 'best', loss: 0, bestMove }] },
    trend: { turns: [] }, movesFor: () => [], isTop: () => true }).scores[0];
  assert.deepEqual([scoresOf('CAB 8H 20', 20, sweep)].map(move => [move.sweep, move.best]), [[false, { score: 80, sweep: true }]]);
  assert.deepEqual([scoresOf('ABCDEFG 8A 80', 80, short)].map(move => [move.sweep, move.best]), [[true, { score: 20, sweep: false }]]);
});

test('the rolling average weighs every move the same and starts with the games there are', () => {
  const games = [{ lost: 10, rated: 10 }, { lost: 90, rated: 30 }, { lost: 0, rated: 10 }];
  assert.deepEqual(rolling(games, 'lost', 'rated', 2), [1, 2.5, 2.25]);
});

test('progress compares the last games with all before them and finds the best run', () => {
  const games = [40, 42, 38, 41, 20, 10, 12, 11, 10].map(lost => ({ lost, rated: 10 }));
  const { recent, earlier, best, clear } = progress(games, 'lost', 'rated', 4, -1);
  assert.deepEqual([recent, earlier, clear], [-1.075, -3.62, true]);
  assert.deepEqual(best, { value: -1.075, from: 5, to: 8 });
  // Within the usual ups and downs, and with nothing earlier to compare to.
  assert.equal(progress([10, 40, 12, 38, 11, 36].map(lost => ({ lost, rated: 10 })), 'lost', 'rated', 3, -1).clear, false);
  assert.deepEqual([progress(games, 'lost', 'rated', 20, -1)].map(item => [item.earlier, item.clear, item.best.from]), [[null, false, 0]]);
});

test('progress lists your analyzed games oldest first', () => {
  const mine = { rated: 4, lost: 8, turns: 5, points: 100, grades: { best: 2, excellent: 1, inaccuracy: 1, mistake: 0, blunder: 0 } };
  const list = summarize([entry('new', 3, 400, 300), { ...entry('late', 2, 300, 400), stats: analyzed(mine) }, { ...entry('early', 1, 400, 300), stats: analyzed(mine) },
    { ...entry('unrated', 0, 400, 300), stats: analyzed({}) }]).progress;
  assert.deepEqual(list.map(({ game, ...rest }) => [game.id, rest]), [['early', { result: 'win', rated: 4, lost: 8, good: 3, points: 100, turns: 5 }],
    ['late', { result: 'loss', rated: 4, lost: 8, good: 3, points: 100, turns: 5 }]]);
});
