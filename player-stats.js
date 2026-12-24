/* Your stats: averages and records across games, with no DOM or page state, so the node tests in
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
  // What the Best option had that the move played didn't, for moves graded below Excellent. Each move counts once.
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
    const stages = sides.map(() => Object.fromEntries(STAGES.map(stage => [stage, { moves: 0, lost: 0 }])));
    const causes = {};  // yours only
    let low = null;
    turns.forEach((turn, index) => {
      const side = sides[turn.mine ? 0 : 1], point = points.get(index), moves = movesFor(turn);
      side.turns++;
      side.points += Number(turn.score) || 0;
      if (point && Number.isFinite(point.loss) && GRADES.includes(point.category)) {
        side.rated++;
        side.lost += Math.max(0, point.loss);
        const stage = stages[turn.mine ? 0 : 1][stageOf(turn)];
        stage.moves++;
        stage.lost += Math.max(0, point.loss);
        const cause = turn.mine && point.category !== 'best' && causeOf(turn, point);
        if (cause) {
          const entry = causes[cause] ||= { moves: 0, lost: 0, worst: null };
          entry.moves++;
          entry.lost += point.loss;
          if (!entry.worst || point.loss > entry.worst.value) entry.worst = { value: point.loss, index,
            played: point.playedMove.word, best: point.bestMove.word };
        }
        side.grades[point.category === 'best' && !isTop(point, turn, moves) ? 'excellent' : point.category]++;
      }
      const sweep = Review.sweepEvent(turn, point?.bestMove ? [...moves, point.bestMove] : moves);
      if (sweep === 'played') side.sweeps++;
      if (sweep === 'missed') side.missed++;
      const position = trend?.turns?.[index];
      for (const value of [position?.before?.mine, position?.move?.mine, position?.draw?.mine]) {
        if (Number.isFinite(value) && (!low || value < low.value)) low = { value, index };
      }
    });
    breakdown.players.forEach((player, at) => {
      sides[at].draws = player.draws.length;
      sides[at].drawTotal = player.drawWpa?.total || 0;
    });
    return { ...stats, analyzed: true, sides, low, stages, causes };
  }

  // entries: [{ game, result: 'win' | 'loss' | 'draw' | 'complete', stats: gameStats() or null }].
  // Record and score records use every finished game; skill and luck use the analyzed ones.
  // Ties go to the more recent game.
  function summarize(entries) {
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
      return found ? { moves: sum.moves + found.moves, lost: sum.lost + found.lost } : sum;
    }, { moves: 0, lost: 0 })) }));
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
    }).filter(item => item.moves).sort((a, b) => b.lost - a.lost);

    // The entry with the highest measure; measure returns null to leave a game out.
    const top = (list, measure, sign = 1) => {
      let pick = null;
      for (const entry of list) {
        const found = measure(entry);
        if (!found || !Number.isFinite(found.value)) continue;
        if (!pick || found.value * sign > pick.value * sign) pick = { game: entry.game, ...found };
      }
      return pick;
    };
    const margin = entry => Number(entry.game.my_score) - Number(entry.game.opponent_score);
    const luck = entry => entry.stats.sides[0].draws ? { value: entry.stats.sides[0].drawTotal } : null;
    const lucky = top(analyzed, luck), unlucky = top(analyzed, luck, -1);
    const best = {
      word: top(recent, ({ stats }) => stats?.word ? { value: stats.word.score, ...stats.word } : null),
      score: top(scored, entry => ({ value: Number(entry.game.my_score) })),
      lucky,
      // With one game, or every game equal, there is no separate unluckiest one.
      unlucky: unlucky && unlucky.game !== lucky.game ? unlucky : null,
      played: top(analyzed, ({ stats: { sides: [mine] } }) => mine.rated ? { value: -mine.lost / mine.rated } : null),
      comeback: top(analyzed, ({ result, stats }) => result === 'win' && stats.low?.value < 50 ? { ...stats.low } : null, -1),
      margin: top(scored, entry => entry.result === 'win' ? { value: margin(entry) } : null),
      close: scored.length > 1 ? top(scored, entry => ({ value: Math.abs(margin(entry)) }), -1) : null
    };
    return {
      finished: recent.length, loaded: recent.filter(entry => entry.stats).length, analyzed: analyzed.length,
      record: { win: count('win'), loss: count('loss'), draw: count('draw'), scored: scored.length,
        streak: scored.length ? { kind: scored[0].result, count: run } : null,
        myAverage: mean('my_score'), opponentAverage: mean('opponent_score') },
      sides, stages, causes, best
    };
  }

  const api = { gameStats, summarize };
  if (node) module.exports = api;
  else root.CrossplayPlayerStats = api;
})(typeof window !== 'undefined' ? window : globalThis);
