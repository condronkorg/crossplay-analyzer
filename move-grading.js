/* Move grades with tunable settings, for Analysis tuning in the review and for grading.html.
   Defaults grade win chance, switching to immediate scores once the pre-move leader meets both blowout limits.

   A tuning works in this order:
   1. Win chance. Moves within `tie` of the top one are as likely to win.
   2. Points pick Best among those, but only by a gap too big to be chance (pointsGap, by tiles in the bag).
      Moves closer than that share Best. With an empty bag points are exact, so every one counts.
   3. The loss is the win chance given up, plus the points given up beyond that gap once the game is decided.
   Ahead and behind have their own tie, points and share (sideOf): a leader has win chance to throw away, while
   someone far behind has almost none, so points say more there.

   An option is { win, points, score, equity, exact }: win is 0-1, and points is what it is worth against the
   other options (see optionPoints). Losses are in percentage points of win chance (pp). */
(function(root) {
  'use strict';
  const Stats = typeof module !== 'undefined' && module.exports ? require('./review-stats.js') : root.CrossplayStats;
  const FORMAT = 'crosscheck-grading', VERSION = 3, SAME = 1e-9;

  // Every setting, its range, and its starting value. Order and wording belong to the page.
  const FIELDS = {
    blowout: { options: ['on', 'off'], value: 'on' },
    blowoutWin: { min: 50, max: 100, step: .1, value: 100 },
    blowoutLead: { min: 0, max: 500, step: 1, value: 80 },
    order: { options: ['points', 'current'], value: 'points' },  // Best by the steps above, or by the review's own rules
    tie: { min: 0, max: 5, step: .25, value: 1 },              // win chances this close (pp) count as a tie, when ahead
    tieBehind: { min: 0, max: 5, step: .25, value: 1 },        // and when behind
    gapEarly: { min: 0, max: 20, step: .5, value: 2 },         // points this close are a tie: over 21 tiles in the bag,
    gapMiddle: { min: 0, max: 20, step: .5, value: 6 },        // 8 to 21,
    gapLate: { min: 0, max: 20, step: .5, value: 2 },          // and 1 to 7
    pointsWeight: { min: 0, max: 100, step: 5, value: 100 },   // how much points count once a game is decided, %, when ahead
    weightBehind: { min: 0, max: 100, step: 5, value: 100 },   // and when behind
    pointsStart: { min: 50, max: 98, step: 1, value: 85 },     // win chance where points begin to count (and 100 minus it)
    pointsFull: { min: 51, max: 99, step: 1, value: 97 },      // win chance where they count in full
    pointsPerPp: { min: 1, max: 8, step: .25, value: 2.5 },    // points that weigh the same as 1 pp
    pointsCap: { options: ['inaccuracy', 'mistake', 'blunder'], value: 'mistake' },  // worst grade points can cause
    share: { min: 0, max: 100, step: 5, value: 0 },            // how much of the win chance loss is judged as a share of the chances, when ahead
    shareBehind: { min: 0, max: 100, step: 5, value: 0 },      // and when behind
    shareFloor: { min: .5, max: 10, step: .5, value: 2 },      // chances below this % are too noisy to compare as a share
    inaccuracy: { min: .5, max: 10, step: .5, value: 2 },
    mistake: { min: 1, max: 20, step: .5, value: 5 },
    blunder: { min: 2, max: 40, step: .5, value: 10 }
  };
  const DEFAULTS = Object.freeze(Object.fromEntries(Object.entries(FIELDS).map(([key, field]) => [key, field.value])));
  const PRESETS = {
    today: { name: 'Match current grades', settings: { order: 'current', pointsWeight: 0, weightBehind: 0 } },
    sides: { name: 'Ahead and behind', settings: { pointsWeight: 50, share: 30, shareFloor: 3, tieBehind: .5 } },
    points: { name: 'Points when decided', settings: {} },
    gentle: { name: 'Gentle points', settings: { pointsStart: 90, pointsFull: 99, pointsPerPp: 4 } },
    share: { name: 'Share of chances', settings: { pointsWeight: 0, weightBehind: 0, share: 50, shareBehind: 50, shareFloor: 3 } }
  };
  const preset = id => ({ ...DEFAULTS, ...PRESETS[id].settings });
  // What the review uses until a tuning is saved: today's grades.
  // A setting for behind, and the one for ahead that it follows in settings from before the two were split.
  const BEHIND = { tieBehind: 'tie', weightBehind: 'pointsWeight', shareBehind: 'share' };
  const REVIEW = Object.freeze(preset('today'));
  const isReview = settings => JSON.stringify(normalize(settings)) === JSON.stringify(REVIEW);

  const clamp = (value, low, high) => Math.min(high, Math.max(low, value));
  const finite = value => typeof value === 'number' && Number.isFinite(value);

  // Any object in, valid settings out: unknown keys are dropped, bad values fall back, order is kept.
  function normalize(input) {
    const out = {};
    for (const [key, field] of Object.entries(FIELDS)) {
      const value = input?.[key];
      out[key] = field.options ? (field.options.includes(value) ? value : field.value)
        : finite(value) ? clamp(value, field.min, field.max) : field.value;
    }
    for (const [key, ahead] of Object.entries(BEHIND)) if (input?.[key] === undefined) out[key] = out[ahead];
    // Before version 2, points at 0% meant the review's own Best.
    if (input && input.order === undefined && input.pointsWeight === 0) out.order = 'current';
    out.pointsFull = Math.max(out.pointsFull, out.pointsStart + 1);
    out.mistake = Math.max(out.mistake, out.inaccuracy + .5);
    out.blunder = Math.max(out.blunder, out.mistake + .5);
    return out;
  }

  function exportSettings(settings, name = '') {
    return JSON.stringify({ format: FORMAT, version: VERSION, name: String(name).trim().slice(0, 60), settings: normalize(settings) }, null, 2);
  }
  function importSettings(text) {
    let data;
    try { data = JSON.parse(text); } catch (_) { throw new Error('That is not valid JSON.'); }
    if (data?.format !== FORMAT || typeof data.settings !== 'object' || !data.settings) throw new Error('That is not a Crosscheck grading file.');
    if (![1, 2, VERSION].includes(data.version)) throw new Error('That file is from a different version of this page.');
    return { name: typeof data.name === 'string' ? data.name.slice(0, 60) : '', settings: normalize(data.settings) };
  }

  // What an option is worth in points. Empty bag: its exact final margin (the play minus the best reply). Over 21
  // tiles in the bag: Quackle's simulated equity, which looks two turns ahead. From 1 to 21 the simulation plays to
  // the end, and `margin` is its average final margin. Results saved before `margin` existed fall back to static equity (score plus tiles
  // kept), because their simulated equity averages turns that only some of the sampled games reached.
  function optionPoints(move, bag) {
    if (bag === 0 || bag > 21) return { points: move.equity, exact: true };
    return finite(move.margin) ? { points: move.margin, exact: true } : { points: move.staticEquity, exact: false };
  }

  const band = (loss, s) => loss < s.inaccuracy ? 'best' : loss < s.mistake ? 'inaccuracy' : loss < s.blunder ? 'mistake' : 'blunder';

  const scoreSpread = turn => finite(turn?.mover_score) && finite(turn?.other_score) ? turn.mover_score - turn.other_score : null;

  function reviewPosition(turn, before) {
    const mine = before?.mine, spread = scoreSpread(turn);
    if (before?.unavailable || !finite(mine) || mine < 0 || mine > 100 ||
        typeof turn?.mine !== 'boolean' || spread === null) return null;
    return { spread, leaderWin: turn.mine === (spread > 0) ? mine : 100 - mine };
  }

  function qualifyingLead(spread, settings) {
    return settings.blowout === 'on' && finite(spread) && Math.abs(spread) > settings.blowoutLead;
  }

  function isBlowout(position, settings) {
    return qualifyingLead(position?.spread, settings) && position.leaderWin >= settings.blowoutWin;
  }

  function blowoutPending(turn, before, settings) {
    return Boolean(before?.provisional && !before.unavailable && !before.retryable &&
      typeof turn?.mine === 'boolean' && qualifyingLead(scoreSpread(turn), settings));
  }

  const winBest = moves => Stats.topOptionIndices(moves, null, true);

  function gradeByScore(moves, played, settings) {
    const order = moves.map((_, at) => at).sort((a, b) => moves[b].score - moves[a].score);
    const highest = moves[order[0]].score;
    const best = order.filter(at => moves[at].score === highest);
    const losses = moves.map(move => {
      const scoreLoss = highest - move.score;
      const loss = scoreLoss / settings.pointsPerPp;
      return { scoreLoss, win: 0, points: loss, given: scoreLoss, loss };
    });
    const own = losses[played] || losses[best[0]];
    return { ...own, scoreBased: true, best, order, losses, category: band(own.loss, settings), isBest: best.includes(played) };
  }

  // 0 while the game is open, 1 once it is decided, on a smooth curve between the two settings.
  // It is the same for 95% and 5%.
  function decided(win, s) {
    const sure = Math.max(win, 1 - win) * 100;
    const x = clamp((sure - s.pointsStart) / (s.pointsFull - s.pointsStart), 0, 1);
    return x * x * (3 - 2 * x);
  }

  // The tie, points weight and share for a top win chance. The settings for behind take over from 50% down to 25%,
  // on a smooth curve, so a grade never jumps as a game tips from one side to the other.
  function sideOf(win, s) {
    const x = clamp((.5 - win) / .25, 0, 1), behind = x * x * (3 - 2 * x);
    const mix = key => { const ahead = s[BEHIND[key]]; return ahead + behind * (s[key] - ahead); };
    return { tie: mix('tieBehind'), weight: mix('weightBehind'), share: mix('shareBehind') };
  }

  // Win chance loss in pp. With `share` it moves toward the change in log-odds, scaled to equal plain pp at 50%.
  // The part of a drop inside the tie could be chance, so it adds nothing extra.
  function winLoss(best, played, s, side = sideOf(best, s)) {
    const plain = Math.max(0, best - played) * 100, real = plain - side.tie;
    if (!side.share || real <= 0) return plain;
    const floor = s.shareFloor / 100;
    const odds = win => { const w = clamp(win, floor, 1 - floor); return Math.log(w / (1 - w)); };
    const share = 25 * Math.max(0, odds(played + real / 100) - odds(played));
    return plain + side.share / 100 * Math.max(0, share - real);
  }

  // How far apart two options must be in points before the difference is real. The gap between two moves came out about
  // 1 point different from run to run with over 21 tiles in the bag, 3 with 8 to 21 and 1 with 1 to 7; the defaults are
  // twice that. Estimates (see optionPoints) are about 10 off, so they need twice that too.
  const ESTIMATE_GAP = 20;
  function pointsGap(s, bag, exact = true) {
    if (bag === 0) return 0;
    const gap = bag <= 7 ? s.gapLate : bag <= 21 ? s.gapMiddle : s.gapEarly;
    return exact ? gap : Math.max(gap, ESTIMATE_GAP);
  }

  // Grade one option of a turn against the rest. With the 'today' preset, Best is the review's own pick and the
  // loss is from the top win chance, so the usual limits give exactly the review's grades.
  function grade(moves, played, settings, bag, position) {
    if (isBlowout(position, settings) && moves.length && moves.every(move => finite(move.score))) {
      return gradeByScore(moves, played, settings);
    }
    const s = settings, top = Math.max(...moves.map(move => move.win));
    const side = sideOf(top, s), weight = side.weight / 100 * decided(top, s);
    const gap = s.ignorePoints ? Infinity : pointsGap(s, bag, moves.every(move => move.exact !== false));
    const tied = at => (top - moves[at].win) * 100 <= side.tie + SAME;
    const compare = (a, b) => { for (const key of ['win', 'points', 'score']) if (Math.abs(moves[a][key] - moves[b][key]) > SAME) return moves[b][key] - moves[a][key]; return a - b; };
    let best;
    if (s.order === 'current') best = winBest(moves);
    else {
      const even = moves.map((_, at) => at).filter(tied), most = Math.max(...even.map(at => moves[at].points));
      best = even.filter(at => s.ignorePoints || most - moves[at].points <= gap + SAME).sort(compare);
    }
    // Losses are against the first Best, the likeliest of them to win.
    const first = moves[best[0]], bar = s.order === 'current' && !s.pointsWeight && !s.weightBehind ? top : first.win;
    const lossOf = at => {
      if (best.includes(at)) return { win: 0, points: 0, given: 0, loss: 0 };
      const win = winLoss(bar, moves[at].win, s, side), given = Math.max(0, first.points - moves[at].points);
      const points = weight ? weight * Math.max(0, given - gap) / s.pointsPerPp : 0;
      // Points can lower a grade only as far as pointsCap. Win chance alone can go all the way.
      const cap = s.pointsCap === 'blunder' ? Infinity : (s.pointsCap === 'mistake' ? s.blunder : s.mistake) - .1;
      return { win, points, given, loss: Math.max(win, Math.min(cap, win + points)) };
    };
    const losses = moves.map((_, at) => lossOf(at));
    const order = moves.map((_, at) => at).sort((a, b) => best.includes(b) - best.includes(a) || losses[a].loss - losses[b].loss || compare(a, b));
    const own = losses[played] || { win: 0, points: 0, given: 0, loss: 0 };
    return { ...own, side, weight, gap, best, order, losses, category: band(own.loss, s), isBest: best.includes(played), tied: played in moves && tied(played) };
  }

  // What points did to a grade: 'changed' it, 'counted' without changing it, or 'none' (win chance alone).
  function pointsRole(moves, played, settings, bag, result = grade(moves, played, settings, bag)) {
    if (label(grade(moves, played, { ...settings, pointsWeight: 0, weightBehind: 0, ignorePoints: true }, bag)) !== label(result)) return 'changed';
    return result.loss - result.win >= .05 ? 'counted' : 'none';
  }

  // What the whole tuning did to a grade, whichever rule did it: 'changed' it from the defaults' one (today, from
  // gradeToday), 'counted' without changing it, or 'none' (the same grade and the same loss).
  function tuningRole(result, today) {
    if (label(result) !== label(today)) return 'changed';
    return Math.abs(result.loss - today.loss) >= .05 ? 'counted' : 'none';
  }

  // What the review shows now.
  function gradeToday(moves, played, bag, position) {
    if (isBlowout(position, REVIEW) && moves.length && moves.every(move => finite(move.score))) {
      return gradeByScore(moves, played, REVIEW);
    }
    const best = winBest(moves);
    const loss = Math.max(0, Math.max(...moves.map(move => move.win)) - moves[played].win) * 100;
    const category = loss < 2 ? 'best' : loss < 5 ? 'inaccuracy' : loss < 10 ? 'mistake' : 'blunder';
    return { loss, best, category, isBest: category === 'best' && best.includes(played) };
  }

  // The word an option makes, read off the board with its tiles placed. '' when it does not fit.
  function wordOf(grid, move) {
    const across = /^(1[0-5]|[1-9])([A-O])$/.exec(move.position), down = /^([A-O])(1[0-5]|[1-9])$/.exec(move.position);
    if ((!across && !down) || !Array.isArray(grid)) return '';
    const [dr, dc] = across ? [0, 1] : [1, 0];
    let row = Number(across ? across[1] : down[2]) - 1, col = 'ABCDEFGHIJKLMNO'.indexOf(across ? across[2] : down[1]);
    const at = (r, c) => grid[r]?.[c] && grid[r][c] !== '.' ? grid[r][c].toUpperCase() : '';
    let word = '';
    for (let r = row - dr, c = col - dc; at(r, c); r -= dr, c -= dc) word = at(r, c) + word;
    for (const tile of String(move.tiles || '')) {
      if (!grid[row] || col > 14) return '';
      const letter = tile === '.' ? at(row, col) : tile.toUpperCase();
      if (!letter) return '';
      word += letter;
      row += dr; col += dc;
    }
    for (; at(row, col); row += dr, col += dc) word += at(row, col);
    return word;
  }

  // One turn of a review and its full engine result, in the shape grade() reads. Null when they don't match.
  // margins, when given, holds each option's average final margin in the result's order.
  function fromReview(turn, result, margins, before) {
    const selected = result?.selected, same = move => ['action', 'position', 'tiles'].every(key => move[key] === selected[key]);
    if (!selected || !Array.isArray(result.moves)) return null;
    const played = result.moves.findIndex(same);
    if (played < 0 || !result.moves.every(move => finite(move.win) && finite(move.equity) && finite(move.staticEquity))) return null;
    const bag = Number(turn.bag_count);
    return {
      mine: Boolean(turn.mine), bag, action: String(turn.action || ''),
      spread: (Number(turn.mover_score) || 0) - (Number(turn.other_score) || 0), played,
      position: reviewPosition(turn, before),
      moves: result.moves.map((move, at) => ({
        name: move.action === 'exchange' ? 'Swap ' + move.tiles : move.action === 'pass' ? 'Pass' : wordOf(turn.grid, move) || move.tiles,
        position: String(move.position || ''), score: Number(move.score) || 0, win: move.win, equity: move.equity,
        ...optionPoints(margins ? { ...move, margin: margins[at] } : move, bag)
      }))
    };
  }

  const label = result => result.category === 'best' ? (result.isBest ? 'Best' : 'Excellent')
    : { inaccuracy: 'Inaccuracy', mistake: 'Mistake', blunder: 'Blunder' }[result.category];

  const api = { FORMAT, VERSION, FIELDS, DEFAULTS, PRESETS, REVIEW, band, isReview, pointsRole, tuningRole, preset, normalize, exportSettings, importSettings,
    optionPoints, pointsGap, wordOf, fromReview, decided, sideOf, winLoss, reviewPosition, isBlowout, blowoutPending, winBest, grade, gradeToday, label };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CrosscheckGrading = api;
})(typeof window !== 'undefined' ? window : globalThis);
