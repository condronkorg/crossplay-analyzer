/* Move grades with tunable settings, for Analysis tuning in the review and for grading.html. No DOM, so
   test_move_grading.js can check it directly. Until someone saves their own tuning the review grades by win
   chance alone (CrossplayReview.qualityBand and topOptionIndices); gradeToday reproduces that.

   An option is { win, points, score, equity }: win is 0-1, and points is the margin it is expected to add
   by the end of the game (see optionPoints). Losses are in percentage points of win chance (pp). */
(function(root) {
  'use strict';
  const Stats = typeof module !== 'undefined' && module.exports ? require('./review-stats.js') : root.CrossplayStats;
  const FORMAT = 'crosscheck-grading', VERSION = 1, SAME = 1e-9;

  // Every setting, its range, and its starting value. Order and wording belong to the page.
  const FIELDS = {
    pointsWeight: { min: 0, max: 100, step: 5, value: 100 },   // how much points count once a game is decided, %
    pointsStart: { min: 50, max: 98, step: 1, value: 85 },     // win chance where points begin to count (and 100 minus it)
    pointsFull: { min: 51, max: 99, step: 1, value: 97 },      // win chance where they count in full
    pointsPerPp: { min: 1, max: 8, step: .25, value: 2.5 },    // points that weigh the same as 1 pp
    pointsFree: { min: 0, max: 15, step: 1, value: 0 },        // points that can be given up at no cost
    pointsCap: { options: ['inaccuracy', 'mistake', 'blunder'], value: 'mistake' },  // worst grade points can cause
    tie: { min: 0, max: 5, step: .25, value: 1 },              // options this close in win chance (pp) count as equally safe
    share: { min: 0, max: 100, step: 5, value: 0 },            // how much of the win chance loss is judged as a share of the chances
    shareFloor: { min: .5, max: 10, step: .5, value: 2 },      // chances below this % are too noisy to compare as a share
    inaccuracy: { min: .5, max: 10, step: .5, value: 2 },
    mistake: { min: 1, max: 20, step: .5, value: 5 },
    blunder: { min: 2, max: 40, step: .5, value: 10 }
  };
  const DEFAULTS = Object.freeze(Object.fromEntries(Object.entries(FIELDS).map(([key, field]) => [key, field.value])));
  const PRESETS = {
    today: { name: 'Match current grades', settings: { pointsWeight: 0 } },
    points: { name: 'Points when decided', settings: {} },
    gentle: { name: 'Gentle points', settings: { pointsStart: 90, pointsFull: 99, pointsPerPp: 4, pointsFree: 3 } },
    share: { name: 'Share of chances', settings: { pointsWeight: 0, share: 50, shareFloor: 3 } }
  };
  const preset = id => ({ ...DEFAULTS, ...PRESETS[id].settings });
  // What the review uses until a tuning is saved: today's grades.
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
    if (data.version !== VERSION) throw new Error('That file is from a different version of this page.');
    return { name: typeof data.name === 'string' ? data.name.slice(0, 60) : '', settings: normalize(data.settings) };
  }

  // The margin an option is expected to add. Empty bag: exact (the play minus the best reply). Over 21 tiles
  // in the bag: Quackle's simulated equity. From 1 to 21 the simulation plays to the end, and `margin` is its
  // average final margin. Results saved before `margin` existed fall back to static equity (score plus tiles
  // kept), because their simulated equity averages turns that only some of the sampled games reached.
  function optionPoints(move, bag) {
    if (bag === 0 || bag > 21) return { points: move.equity, exact: true };
    return finite(move.margin) ? { points: move.margin, exact: true } : { points: move.staticEquity, exact: false };
  }

  const band = (loss, s) => loss < s.inaccuracy ? 'best' : loss < s.mistake ? 'inaccuracy' : loss < s.blunder ? 'mistake' : 'blunder';

  // 0 while the game is open, 1 once it is decided, on a smooth curve between the two settings.
  // It is the same for 95% and 5%.
  function decided(win, s) {
    const sure = Math.max(win, 1 - win) * 100;
    const x = clamp((sure - s.pointsStart) / (s.pointsFull - s.pointsStart), 0, 1);
    return x * x * (3 - 2 * x);
  }

  // Win chance loss in pp. With `share` it moves toward the change in log-odds, scaled to equal plain pp at 50%.
  function winLoss(best, played, s) {
    const plain = Math.max(0, best - played) * 100;
    if (!s.share || !plain) return plain;
    const floor = s.shareFloor / 100;
    const odds = win => { const w = clamp(win, floor, 1 - floor); return Math.log(w / (1 - w)); };
    const share = 25 * Math.max(0, odds(best) - odds(played));
    return plain + s.share / 100 * (Math.max(share, plain) - plain);
  }

  // Grade one option of a turn against the rest. With pointsWeight at 0, Best is the review's own pick and the
  // loss is from the top win chance, so the usual limits give exactly the review's grades.
  function grade(moves, played, settings, bag) {
    const s = settings, top = Math.max(...moves.map(move => move.win));
    const weight = s.pointsWeight / 100 * decided(top, s);
    // Best: among the options as safe as the safest one, the highest win chance plus weighted points.
    const value = move => move.win * 100 + weight * move.points / s.pointsPerPp;
    const safe = moves.map((_, at) => at).filter(at => (top - moves[at].win) * 100 <= s.tie + SAME);
    const keys = at => [value(moves[at]), moves[at].points, moves[at].score];
    const compare = (a, b) => { const x = keys(a), y = keys(b); for (let i = 0; i < 3; i++) if (Math.abs(x[i] - y[i]) > SAME) return x[i] - y[i]; return 0; };
    const lead = safe.reduce((best, at) => compare(at, best) > 0 ? at : best, safe[0]);
    const best = s.pointsWeight ? safe.filter(at => compare(at, lead) === 0) : Stats.topOptionIndices(moves, { bag_count: bag });
    const first = best[0], bar = s.pointsWeight ? moves[first].win : top;
    const lossOf = at => {
      if (best.includes(at)) return { win: 0, points: 0, given: 0, loss: 0 };
      const win = winLoss(bar, moves[at].win, s);
      const given = Math.max(0, moves[first].points - moves[at].points);
      const points = weight * Math.max(0, given - s.pointsFree) / s.pointsPerPp;
      // Points can lower a grade only as far as pointsCap. Win chance alone can go all the way.
      const cap = s.pointsCap === 'blunder' ? Infinity : (s.pointsCap === 'mistake' ? s.blunder : s.mistake) - .1;
      return { win, points, given, loss: Math.max(win, Math.min(cap, win + points)) };
    };
    const losses = moves.map((_, at) => lossOf(at));
    const order = moves.map((_, at) => at).sort((a, b) => best.includes(b) - best.includes(a) || losses[a].loss - losses[b].loss || compare(b, a) || a - b);
    const own = losses[played] || { win: 0, points: 0, given: 0, loss: 0 };
    return { ...own, weight, best, order, losses, category: band(own.loss, s), isBest: best.includes(played) };
  }

  // What points did to a grade: 'changed' it, 'counted' without changing it, or 'none' (win chance alone).
  function pointsRole(moves, played, settings, bag, result = grade(moves, played, settings, bag)) {
    if (!result.weight) return 'none';
    if (label(grade(moves, played, { ...settings, pointsWeight: 0 }, bag)) !== label(result)) return 'changed';
    return result.loss - result.win >= .05 ? 'counted' : 'none';
  }

  // What the review shows now.
  function gradeToday(moves, played, bag) {
    const best = Stats.topOptionIndices(moves, { bag_count: bag });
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
  function fromReview(turn, result, margins) {
    const selected = result?.selected, same = move => ['action', 'position', 'tiles'].every(key => move[key] === selected[key]);
    if (!selected || !Array.isArray(result.moves)) return null;
    const played = result.moves.findIndex(same);
    if (played < 0 || !result.moves.every(move => finite(move.win) && finite(move.equity) && finite(move.staticEquity))) return null;
    const bag = Number(turn.bag_count);
    return {
      mine: Boolean(turn.mine), bag, action: String(turn.action || ''),
      spread: (Number(turn.mover_score) || 0) - (Number(turn.other_score) || 0), played,
      moves: result.moves.map((move, at) => ({
        name: move.action === 'exchange' ? 'Swap ' + move.tiles : move.action === 'pass' ? 'Pass' : wordOf(turn.grid, move) || move.tiles,
        position: String(move.position || ''), score: Number(move.score) || 0, win: move.win, equity: move.equity,
        ...optionPoints(margins ? { ...move, margin: margins[at] } : move, bag)
      }))
    };
  }

  const label = result => result.category === 'best' ? (result.isBest ? 'Best' : 'Excellent')
    : { inaccuracy: 'Inaccuracy', mistake: 'Mistake', blunder: 'Blunder' }[result.category];

  const api = { FORMAT, VERSION, FIELDS, DEFAULTS, PRESETS, REVIEW, band, isReview, pointsRole, preset, normalize, exportSettings, importSettings,
    optionPoints, wordOf, fromReview, decided, winLoss, grade, gradeToday, label };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CrosscheckGrading = api;
})(typeof window !== 'undefined' ? window : globalThis);
