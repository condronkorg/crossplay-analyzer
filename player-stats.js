/* Stats: averages and records across games, with no DOM or page state, so the node tests in
   test_player_stats.js can check them directly. index.html draws the result beside the games list. */
(function(root) {
  'use strict';
  const node = typeof module !== 'undefined' && module.exports;
  const Review = node ? require('./review-analysis.js') : root.CrossplayReview;
  const GRADES = ['best', 'inaccuracy', 'mistake', 'blunder'];

  // Stages by the tiles left in the bag before the move. From 21 down the analysis plays games out to the end.
  const STAGES = ['opening', 'middle', 'late', 'empty'];
  const stageOf = turn => {
    const bag = Number(turn.bag_count);
    return bag > 60 ? 'opening' : bag > 21 ? 'middle' : bag > 0 ? 'late' : 'empty';
  };
  // With the bag empty the rest of the game is known, so a move loses win chance only if it changes the winner.
  // The points it gave up say more: how much better the final margin could have been, after the best reply.
  function pointsLeft(turn, point, moves) {
    const played = point.playedMove?.equity;
    if (stageOf(turn) !== 'empty' || !Number.isFinite(played)) return null;
    const margins = [...moves, point.bestMove].map(move => move?.equity).filter(Number.isFinite);
    return Math.max(0, ...margins.map(margin => margin - played));
  }
  // What the Best option had that the move played didn't, for moves graded below Excellent. Each move counts once.
  // Moves graded by points in a blowout are left out: these patterns are about win chance lost.
  const CAUSES = ['sweep', 'swap', 'score', 'position', 'similar'];
  const POINTS_APART = 5;
  function causeOf(turn, point) {
    const { bestMove: best, playedMove: played } = point;
    if (!best || !played) return null;
    if (Review.sweepEvent(turn, [best]) === 'missed') return 'sweep';
    if (best.action === 'exchange' && played.action !== 'exchange') return 'swap';
    const more = Number(best.score || 0) - Number(played.score || 0);
    return more >= POINTS_APART ? 'score' : more <= -POINTS_APART ? 'position' : 'similar';
  }

  // The spread of a list of scores, as a box and whiskers: the box holds the middle half, each whisker runs to the
  // last score within one and a half boxes of it, and the scores beyond are `far`. null under BOX_MOVES scores.
  const BOX_MOVES = 5;
  function boxOf(scores) {
    if (scores.length < BOX_MOVES) return null;
    const list = [...scores].sort((a, b) => a - b), count = list.length;
    const at = part => {
      const place = (count - 1) * part, below = Math.floor(place);
      return list[below] + (list[Math.min(count - 1, below + 1)] - list[below]) * (place - below);
    };
    const low = at(.25), high = at(.75), reach = 1.5 * (high - low);
    const near = list.filter(score => score >= low - reach && score <= high + reach);
    const average = list.reduce((sum, score) => sum + score, 0) / count;
    return { count, average, median: at(.5), low, high, from: near[0], to: near.at(-1),
      deviation: Math.sqrt(list.reduce((sum, score) => sum + (score - average) ** 2, 0) / (count - 1)),
      far: [...new Set(list.filter(score => score < low - reach || score > high + reach))] };
  }
  // How common each score from 0 to `end` is, smoothed, as [score, height] with the tallest at 1: the cloud over the
  // box. What would spill below 0 is folded back, since no move scores less.
  function cloudOf(scores, end, steps = 100) {
    const box = boxOf(scores);
    if (!box) return [];
    const spread = Math.min(box.deviation, (box.high - box.low) / 1.34) || box.deviation, width = Math.max(1.5, .9 * spread * scores.length ** -.2);
    const bell = gap => Math.exp(-.5 * (gap / width) ** 2);
    const from = Math.max(0, Math.min(...scores) - 3 * width), to = Math.min(end, Math.max(...scores) + 3 * width);
    const points = Array.from({ length: steps + 1 }, (_, step) => {
      const at = from + (to - from) * step / steps;
      return [at, scores.reduce((sum, score) => sum + bell(at - score) + bell(at + score), 0)];
    });
    const top = Math.max(...points.map(([, height]) => height));
    return points.map(([at, height]) => [at, height / top]);
  }
  const BIG_MOVE = 40, SMALL_MOVE = 15;

  const emptySide = () => ({ turns: 0, points: 0, rated: 0, lost: 0, drawTotal: 0, draws: 0, sweeps: 0, missed: 0,
    grades: { best: 0, excellent: 0, inaccuracy: 0, mistake: 0, blunder: 0 } });
  const playedWord = action => {
    const word = String(action || '').trim().split(/\s+/)[0];
    return /^[A-Za-z()]+$/.test(word) && !/^(PASS|SWAP|EXCHANGE)$/i.test(word) ? word.replace(/[()]/g, '').toUpperCase() : '';
  };

  // One game. analysis is null until the game is fully analyzed; then { quality, trend, movesFor(turn),
  // isTop(point, turn, moves) } adds the grades, luck and win chance low point.
  // The sums match the game's own Summary page: same grades, same draw luck total (opening rack included).
  function gameStats(review, analysis = null) {
    const turns = review?.turns || [];
    let word = null;
    turns.forEach((turn, index) => {
      const text = turn.mine && playedWord(turn.action), score = Number(turn.score);
      if (text && Number.isFinite(score) && (!word || score > word.score)) word = { word: text, score, index };
    });
    const stats = { word, analyzed: false };
    if (!analysis) return stats;
    const { quality, trend, movesFor, isTop } = analysis;
    const points = new Map((quality?.points || []).map(point => [point.turnIndex, point]));
    const breakdown = Review.wpaBreakdown(review, quality, trend);
    const sides = [emptySide(), emptySide()];
    const stages = sides.map(() => Object.fromEntries(STAGES.map(stage => [stage, { moves: 0, lost: 0, left: 0, leftMoves: 0 }])));
    const causes = {};  // yours only
    const scores = [];  // every move's points, a swap or a pass being 0; for yours also what the Best option scored
    let low = null;
    turns.forEach((turn, index) => {
      const side = sides[turn.mine ? 0 : 1], point = points.get(index), moves = movesFor(turn);
      side.turns++;
      side.points += Number(turn.score) || 0;
      if (point && Number.isFinite(point.loss) && GRADES.includes(point.category)) {
        const winLoss = Math.max(0, point.winLoss ?? point.loss);
        side.rated++;
        side.lost += winLoss;
        const stage = stages[turn.mine ? 0 : 1][stageOf(turn)];
        stage.moves++;
        stage.lost += winLoss;
        const left = pointsLeft(turn, point, moves);
        if (left !== null) {
          stage.leftMoves++;
          stage.left += left;
        }
        const cause = turn.mine && point.category !== 'best' && point.scoreLoss === undefined && causeOf(turn, point);
        if (cause) {
          const entry = causes[cause] ||= { moves: 0, lost: 0, worst: null };
          entry.moves++;
          entry.lost += winLoss;
          if (!entry.worst || winLoss > entry.worst.value) entry.worst = { value: winLoss, index,
            played: point.playedMove.word, best: point.bestMove.word };
        }
        side.grades[point.category === 'best' && !isTop(point, turn, moves) ? 'excellent' : point.category]++;
      }
      const sweep = Review.sweepEvent(turn, point?.bestMove ? [...moves, point.bestMove] : moves);
      if (sweep === 'played') side.sweeps++;
      if (sweep === 'missed') side.missed++;
      // On its own, without the move played, the Best option counts as missed when it is a sweep.
      const best = turn.mine && point?.bestMove ? { score: Number(point.bestMove.score) || 0,
        sweep: point.bestMove === point.playedMove ? sweep === 'played' : Review.sweepEvent({ ...turn, action: 'SWAP 0' }, [point.bestMove]) === 'missed' } : null;
      scores.push({ mine: Boolean(turn.mine), score: Number(turn.score) || 0, sweep: sweep === 'played', best, stage: stageOf(turn) });
      const position = trend?.turns?.[index];
      for (const value of [position?.before?.mine, position?.move?.mine, position?.draw?.mine]) {
        if (Number.isFinite(value) && (!low || value < low.value)) low = { value, index };
      }
    });
    breakdown.players.forEach((player, at) => {
      sides[at].draws = player.draws.length;
      sides[at].drawTotal = player.drawWpa?.total || 0;
    });
    return { ...stats, analyzed: true, sides, low, stages, causes, scores };
  }

  // NYT rates games in the order they finish: rating + K * (result - expected), against the opponent's rating when
  // the game started. K is 200 for a player's first 10 games, 100 for the next 10 and 50 after that. NYT doesn't
  // publish this; it was worked out from its numbers and matches them to the second decimal.
  const ratingStep = index => index < 10 ? 200 : index < 20 ? 100 : 50;
  const chance = (rating, opponent) => 1 / (1 + 10 ** ((opponent - rating) / 400));  // of winning, by the ratings alone
  const rate = (rating, opponent, result, step) => rating + step * (result - chance(rating, opponent));
  function ratingBefore(after, opponent, result, step) {
    let low = after - step, high = after + step;  // rate() only rises with the rating, so halve the range
    for (let i = 0; i < 60; i++) {
      const middle = (low + high) / 2;
      if (rate(middle, opponent, result, step) < after) low = middle; else high = middle;
    }
    return (low + high) / 2;
  }
  // [{ game, before, after }], oldest first: your rating around each finished game, worked back from the current one.
  // It goes back only as far as NYT's own numbers confirm it: a rating noted after a game (my_elo), or one
  // that a game started at (start_elo). nyt: { elo, games } as NYT last sent them.
  function ratingHistory(games, nyt = null) {
    const list = games.filter(game => game.status === undefined || game.status === 'completed')
      .sort((a, b) => Number(a.timestamp || 0) - Number(b.timestamp || 0));
    const starts = games.map(game => game.start_elo).filter(Number.isFinite);  // games in progress count too
    const confirmed = rating => starts.some(start => Math.abs(start - rating) < .02);
    const earlier = Math.max(0, (nyt?.games || 0) - list.length), history = [];
    let after = nyt?.elo ?? null, trusted = 0;
    for (let at = list.length - 1; at >= 0; at--) {
      const game = list[at], noted = Number.isFinite(game.my_elo);
      if (noted) after = game.my_elo;
      if (after === null) break;
      const margin = Number(game.my_score) - Number(game.opponent_score);
      if (!Number.isFinite(game.opponent_elo) || !Number.isFinite(margin)) {
        if (noted || confirmed(after)) { history.push({ game, before: null, after }); trusted = history.length; }
        after = null;
        continue;
      }
      const before = ratingBefore(after, game.opponent_elo, margin > 0 ? 1 : margin < 0 ? 0 : .5, ratingStep(earlier + at));
      history.push({ game, before, after });
      if (confirmed(before)) trusted = history.length;
      else if (noted || confirmed(after)) { trusted = history.length; history.at(-1).unsure = true; }
      after = before;
    }
    const kept = history.slice(0, trusted).reverse();
    // The oldest one kept is confirmed after its game; before it only if NYT shows that number too.
    if (kept[0]?.unsure) kept[0].before = null;
    kept.forEach(item => delete item.unsure);
    return kept;
  }

  // What moved one analyzed game from even to its result, in points of win chance for you. Skill is what the
  // opponent's moves gave up less what yours did; luck is all the rest: both players' draws, who went first and
  // the tiles nobody could see. They add up to +50 in a win and -50 in a loss, and the one that brought more than
  // half of that decided the game.
  function swing({ result, stats }) {
    if (!stats?.analyzed || !stats.sides.every(side => side.rated) || !['win', 'loss', 'draw'].includes(result)) return null;
    const total = result === 'win' ? 50 : result === 'loss' ? -50 : 0, skill = stats.sides[1].lost - stats.sides[0].lost;
    return { skill, luck: total - skill, by: total ? skill / total > .5 ? 'skill' : 'luck' : null };
  }

  // The average at each game over it and the ones before it, `span` in all, or as many as there are. Every move counts
  // the same: `sum` and `over` name what to divide. games: oldest first.
  const share = (games, sum, over) => games.reduce((n, game) => n + game[sum], 0) / games.reduce((n, game) => n + game[over], 0);
  const rolling = (games, sum, over, span) => games.map((_, at) => share(games.slice(Math.max(0, at + 1 - span), at + 1), sum, over));
  // The last `span` games against all the earlier ones, and the best `span` in a row (the latest, if they tie).
  // sign turns the values so that higher is better. clear: the change is over twice its standard error, going by how
  // much single games differ, so it is more than their usual ups and downs.
  function progress(games, sum, over, span, sign = 1) {
    const cut = Math.max(0, games.length - span), late = games.slice(cut), early = games.slice(0, cut);
    const recent = sign * share(late, sum, over), earlier = early.length ? sign * share(early, sum, over) : null;
    const error = list => {  // squared, of the average of a list whose games weigh as much as their moves
      const middle = share(list, sum, over), all = list.reduce((n, game) => n + game[over], 0);
      return list.length < 2 ? Infinity : list.reduce((n, game) => n + (game[sum] - middle * game[over]) ** 2, 0) / all ** 2 * list.length / (list.length - 1);
    };
    let best = null;
    rolling(games, sum, over, span).forEach((value, at) => {
      if (at < Math.min(span, games.length) - 1) return;
      if (!best || value * sign >= best.value) best = { value: value * sign, from: Math.max(0, at + 1 - span), to: at };
    });
    return { recent, earlier, best, clear: earlier !== null && Math.abs(recent - earlier) > 2 * Math.abs(sign) * Math.sqrt(error(late) + error(early)) };
  }

  const STRENGTH_GAP = 100;  // rated this far above or below you: a stronger or weaker opponent
  const PACE_GAMES = 8;      // fewer than this say nothing about pace

  // entries: [{ game, result: 'win' | 'loss' | 'draw' | 'complete', stats: gameStats() or null }].
  // Record and score records use every finished game; skill and luck use the analyzed ones.
  // Ties go to the more recent game.
  // nyt: { elo, turn_seconds } as NYT last sent them. Past ratings are on the games they were noted after.
  // only: which games to sum up, such as those against one opponent. Ratings are still worked out over all of them.
  function summarize(entries, nyt = null, today = Date.now() / 1000, only = null) {
    const everyGame = entries.map(entry => entry.game);
    if (only) entries = entries.filter(entry => only(entry.game));
    const recent = [...entries].sort((a, b) => Number(b.game.timestamp || 0) - Number(a.game.timestamp || 0));
    const scored = recent.filter(entry => ['win', 'loss', 'draw'].includes(entry.result));
    const analyzed = recent.filter(entry => entry.stats?.analyzed);
    const count = kind => scored.filter(entry => entry.result === kind).length;
    const mean = key => scored.length ? scored.reduce((sum, entry) => sum + Number(entry.game[key]), 0) / scored.length : null;
    let run = 0;
    while (run < scored.length && scored[run].result === scored[0].result) run++;

    const sides = [emptySide(), emptySide()];
    for (const { stats } of analyzed) stats.sides.forEach((side, at) => {
      for (const key of Object.keys(side)) if (key !== 'grades') sides[at][key] += side[key];
      for (const grade of Object.keys(side.grades)) sides[at].grades[grade] += side.grades[grade];
    });

    const stages = STAGES.map(stage => ({ stage, sides: [0, 1].map(at => analyzed.reduce((sum, { stats }) => {
      const found = stats.stages?.[at][stage];
      return found ? { moves: sum.moves + found.moves, lost: sum.lost + found.lost,
        left: sum.left + found.left, leftMoves: sum.leftMoves + found.leftMoves } : sum;
    }, { moves: 0, lost: 0, left: 0, leftMoves: 0 })) }));
    const causes = CAUSES.map(cause => {
      const total = { cause, moves: 0, lost: 0, worst: null };
      for (const { game, stats } of analyzed) {
        const found = stats.causes?.[cause];
        if (!found) continue;
        total.moves += found.moves;
        total.lost += found.lost;
        if (!total.worst || found.worst.value > total.worst.value) total.worst = { game, ...found.worst };
      }
      return total;
    }).filter(item => item.lost > 0).sort((a, b) => b.lost - a.lost);

    // Points per move, over the same analyzed games as the rest of the skill numbers.
    const everyMove = analyzed.flatMap(({ result, stats }) => (stats.scores || []).map(move => ({ ...move, result })));
    const mine = everyMove.filter(move => move.mine), theirs = everyMove.filter(move => !move.mine);
    // The box of a list of moves, with the moves themselves in order of score, and the shares of them that were sweeps, others of 40 or more, and under 15.
    const spread = list => {
      const box = boxOf(list.map(move => move.score)), share = fits => list.filter(fits).length / list.length;
      return box && { ...box, moves: list.map(({ score, sweep }) => ({ score, sweep: Boolean(sweep) })).sort((a, b) => a.score - b.score),
        sweeps: share(move => move.sweep), big: share(move => !move.sweep && move.score >= BIG_MOVE), small: share(move => !move.sweep && move.score < SMALL_MOVE) };
    };
    const points = {
      you: spread(mine), opponents: spread(theirs), best: spread(mine.map(move => move.best).filter(Boolean)),
      win: spread(mine.filter(move => move.result === 'win')), loss: spread(mine.filter(move => move.result === 'loss')),
      stages: STAGES.map(stage => ({ stage, box: spread(mine.filter(move => move.stage === stage)) }))
    };

    // The entry with the highest measure, and in `ties` every entry that shares it, newest first; measure returns
    // null to leave a game out.
    const top = (list, measure, sign = 1) => {
      let pick = null;
      for (const entry of list) {
        const found = measure(entry);
        if (!found || !Number.isFinite(found.value)) continue;
        const item = { game: entry.game, ...found };
        if (!pick || found.value * sign > pick.value * sign) pick = { ...item, ties: [item] };
        else if (found.value === pick.value) pick.ties.push(item);
      }
      return pick;
    };
    const margin = entry => Number(entry.game.my_score) - Number(entry.game.opponent_score);
    // The highest and the lowest of a measure; there is no lowest until two games differ. A game someone left
    // before its end has a cut-short score, time and number of moves, so `whole` games alone count wherever that could win.
    const whole = scored.filter(({ game }) => game.left !== 'me' && game.left !== 'opponent');
    const combined = ({ game }) => ({ value: Number(game.my_score) + Number(game.opponent_score) });
    const seconds = ({ game }) => { const { total } = gameTimes(game, []) || {}; return total ? { value: total } : null; };
    const moves = ({ game }) => game.turn_count > 0 ? { value: game.turn_count } : null;  // both players' turns
    const lowest = (list, measure) => {
      const low = top(list, measure, -1);
      return low && low.value !== top(list, measure).value ? low : null;
    };
    const luck = entry => entry.stats.sides[0].draws ? { value: entry.stats.sides[0].drawTotal } : null;
    const lucky = top(analyzed, luck), unlucky = top(analyzed, luck, -1);
    const swings = new Map(analyzed.map(entry => [entry.game.id, swing(entry)]));
    const ratings = ratingHistory(everyGame, nyt), last = ratings.at(-1);
    const history = ratings.filter(item => !only || only(item.game)).map(item => ({ ...item, ...swings.get(item.game.id) }));
    const before = new Map(history.map(item => [item.game.id, item.before]));
    const ratingOf = game => before.get(game.id) ?? game.start_elo;  // yours going in
    // How far above you the opponent was rated going in, from the whole numbers on screen.
    const gapOf = game => Math.round(game.opponent_elo) - Math.round(ratingOf(game));
    const tally = list => {
      const mine = list.filter(entry => entry.stats?.analyzed).map(entry => entry.stats.sides[0]), sum = key => mine.reduce((n, side) => n + side[key], 0);
      return { games: list.length, win: list.filter(entry => entry.result === 'win').length, loss: list.filter(entry => entry.result === 'loss').length,
        draw: list.filter(entry => entry.result === 'draw').length, rated: sum('rated'), lost: sum('lost') };
    };
    const matched = scored.filter(({ game }) => Number.isFinite(game.opponent_elo) && Number.isFinite(ratingOf(game)));
    const strength = [['higher', gap => gap >= STRENGTH_GAP], ['even', gap => Math.abs(gap) < STRENGTH_GAP], ['lower', gap => gap <= -STRENGTH_GAP]]
      .map(([kind, fits]) => ({ kind, ...tally(matched.filter(({ game }) => fits(gapOf(game)))) })).filter(group => group.games);
    // Your analyzed games in two halves by the time you took per turn; an odd one out goes with the slower half.
    // NYT leaves a player's first turn out of a game's time, so the averages leave it out too.
    const paceOf = ({ game, stats }) => game.my_turn_time / (stats.sides[0].turns - 1);
    const paced = analyzed.filter(entry => entry.stats.sides[0].rated && Number.isFinite(paceOf(entry))).sort((a, b) => paceOf(a) - paceOf(b));
    const middle = Math.floor(paced.length / 2);
    const pace = paced.length < PACE_GAMES || paceOf(paced[0]) === paceOf(paced.at(-1)) ? null
      : { split: paceOf(paced[middle]), faster: tally(paced.slice(0, middle)), slower: tally(paced.slice(middle)) };
    const rated = analyzed.filter(({ stats }) => stats.sides[0].rated);
    const best = {
      word: top(recent, ({ stats }) => stats?.word ? { value: stats.word.score, ...stats.word } : null),
      score: top(scored, entry => ({ value: Number(entry.game.my_score) })),
      highest: top(scored, combined),
      lowest: lowest(whole, combined),
      fastest: lowest(whole, seconds),
      slowest: top(whole, seconds),
      longest: top(whole, moves),
      shortest: lowest(whole, moves),
      lucky,
      // With one game, or every game equal, there is no separate unluckiest one.
      unlucky: unlucky && unlucky.game !== lucky.game ? unlucky : null,
      bests: top(analyzed, ({ stats: { sides: [mine] } }) => mine.grades.best ? { value: mine.grades.best, moves: mine.rated } : null),
      clean: rated.length ? { games: rated.length, ties: rated.filter(({ stats }) => !stats.sides[0].grades.blunder).map(({ game }) => ({ game })) } : null,
      played: top(analyzed, ({ stats: { sides: [mine] } }) => mine.rated ? { value: -mine.lost / mine.rated } : null),
      comeback: top(analyzed, ({ result, stats }) => result === 'win' && stats.low?.value < 50 ? { ...stats.low } : null, -1),
      // The win over the opponent rated furthest above you going in.
      upset: top(scored, ({ game, result }) => {
        const value = gapOf(game);
        return result === 'win' && value > 0 ? { value, rating: game.opponent_elo, chance: chance(ratingOf(game), game.opponent_elo) } : null;
      }),
      margin: top(scored, entry => entry.result === 'win' ? { value: margin(entry) } : null),
      close: scored.length > 1 ? top(scored, entry => ({ value: Math.abs(margin(entry)) }), -1) : null
    };
    // Finished games a player left before the end, out of those where NYT's data shows how the game ended.
    const known = recent.filter(({ game }) => ['none', 'me', 'opponent'].includes(game.left)), leftBy = who => known.filter(({ game }) => game.left === who).length;
    const now = last?.after ?? nyt?.elo ?? null;
    const timed = recent.filter(({ game }) => Number.isFinite(game.opponent_turn_time) && game.turn_count > 2);
    const total = (list, value) => list.reduce((sum, { game }) => sum + value(game), 0);
    // Average ratings over the games since a time: yours after each game, and the opponents' when theirs started.
    const averages = since => {
      const mine = history.filter(({ game }) => game.timestamp >= since);
      const theirs = scored.filter(({ game }) => game.timestamp >= since && Number.isFinite(game.opponent_elo));
      return { you: mine.length ? mine.reduce((sum, item) => sum + item.after, 0) / mine.length : null,
        opponents: theirs.length ? total(theirs, game => game.opponent_elo) / theirs.length : null };
    };
    return {
      // The players alternate, so each has half of a game's turns, less the first, as in NYT's figure for you.
      opponentTurnSeconds: timed.length ? total(timed, game => game.opponent_turn_time) / total(timed, game => game.turn_count / 2 - 1) : null,
      rating: { now, history, week: averages(today - 7 * 86400), all: averages(-Infinity),
        // The highest-rated opponent of a finished game, by the rating they started it with.
        opponentPeak: scored.reduce((most, { game }) => Number.isFinite(game.opponent_elo) ? Math.max(most ?? 0, game.opponent_elo) : most, null), peak: now === null ? null
        : Math.max(now, ...history.map(item => item.after), ...recent.map(({ game }) => game.start_elo).filter(Number.isFinite)) }, turnSeconds: nyt?.turn_seconds ?? null,
      finished: recent.length, loaded: recent.filter(entry => entry.stats).length, analyzed: analyzed.length,
      record: { win: count('win'), loss: count('loss'), draw: count('draw'), scored: scored.length,
        streak: scored.length ? { kind: scored[0].result, count: run } : null,
        myAverage: mean('my_score'), opponentAverage: mean('opponent_score') },
      left: known.length ? { games: known.length, you: leftBy('me'), opponents: leftBy('opponent') } : null,
      // Your analyzed games one by one, oldest first, for rolling() and progress().
      progress: rated.map(({ game, result, stats: { sides: [mine] } }) => ({ game, result, rated: mine.rated, lost: mine.lost,
        good: mine.grades.best + mine.grades.excellent, points: mine.points, turns: mine.turns })).reverse(),
      sides, stages, causes, points, strength, pace, best
    };
  }

  // Seconds each player took over a finished game, and both together. NYT's total leaves out a player's
  // first turn (its own average is the total over turns minus games started), so the average does too.
  function gameTimes(game, turns) {
    const side = (value, mine) => {
      const total = Number.isFinite(value) && value > 0 ? value : null, counted = turns.filter(turn => Boolean(turn.mine) === mine).length - 1;
      return { total, perTurn: total !== null && counted > 0 ? total / counted : null };
    };
    const mine = side(game.my_turn_time, true), theirs = side(game.opponent_turn_time, false);
    if (mine.total === null && theirs.total === null) return null;
    return { mine, theirs, total: mine.total !== null && theirs.total !== null ? mine.total + theirs.total : null };
  }

  const api = { BIG_MOVE, SMALL_MOVE, boxOf, cloudOf, gameTimes, gameStats, summarize, rolling, progress, ratingHistory, rate, chance, ratingStep };
  if (node) module.exports = api;
  else root.CrossplayPlayerStats = api;
})(typeof window !== 'undefined' ? window : globalThis);
