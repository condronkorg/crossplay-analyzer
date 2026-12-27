/* Pure review rules (grades, Highlights picks, the HIARNETS egg) with no DOM or page state, so the
   node tests in test_review_stats.js can check them directly. index.html calls these through thin
   wrappers of the same names. */
(function(root) {
  'use strict';

  // Best covers every move within 2 pp of Quackle's top option. Only the top option itself is called Best;
  // the rest of that green band is Excellent.
  // Options are ranked by win chance, then by equity (Quackle's expected spread), then by score.
  // In a decided game (top option at 99%+ or 1%-) win chance can't tell the options apart, so among
  // options within half a point of the top win chance the highest score is the top move, then equity.
  // With an empty bag the analysis is exact and leftover tiles cost nothing in Crossplay, so equity is
  // the final net margin (this play minus the opponent's best reply); it outranks score there.
  // Options that tie the top one on every key are all Best: nothing in the game tells them apart, and
  // Quackle's listing order between them is arbitrary.
  const DECIDED_WIN = .99, DECIDED_TIE = .005, SAME = 1e-9;
  function topOptionIndices(moves, turn) {
    const wins = moves.map(move => Number.isFinite(move?.win) ? move.win : -Infinity);
    const max = Math.max(...wins);
    if (!Number.isFinite(max)) return moves.length ? [0] : [];
    const decided = max >= DECIDED_WIN || max <= 1 - DECIDED_WIN;
    const exact = Number(turn?.bag_count) === 0;
    const num = value => Number.isFinite(Number(value)) ? Number(value) : -Infinity;
    const keys = moves.map((move, at) => decided
      ? (exact ? [num(move.equity), num(move.score)] : [num(move.score), num(move.equity)])
      : [wins[at], num(move.equity), num(move.score)]);
    const compare = (a, b) => { for (let i = 0; i < a.length; i++) if (Math.abs(a[i] - b[i]) > SAME) return a[i] - b[i]; return 0; };
    const pool = moves.map((_, at) => at).filter(at => wins[at] >= max - (decided ? DECIDED_TIE : SAME));
    const top = pool.reduce((best, at) => compare(keys[at], keys[best]) > 0 ? at : best, pool[0]);
    return pool.filter(at => compare(keys[at], keys[top]) === 0);
  }

  // Most strategic play: the turn whose Best option gained the most win chance over that turn's
  // highest-scoring option while scoring at least 5 points less (gains under 1 pp are left out as noise).
  // entries: [{ turn, index, moves }] with each turn's analyzed options.
  // topOf picks a turn's best options, for a review with its own tuning.
  function mostStrategic(entries, topOf = topOptionIndices) {
    let strategic = null;
    for (const { turn, index, moves: options } of entries) {
      const moves = (options || []).filter(move => Number.isFinite(move.win) && Number.isFinite(move.score));
      if (moves.length < 2) continue;
      const best = moves[topOf(moves, turn)[0] ?? 0];
      const scorer = moves.reduce((top, move) => move.score > top.score || (move.score === top.score && move.win > top.win) ? move : top, moves[0]);
      const points = scorer.score - best.score, gain = (best.win - scorer.win) * 100;
      if (points < 5 || gain < 1) continue;
      if (!strategic || gain > strategic.gain) strategic = { turn, index, best, scorer, points, gain };
    }
    return strategic;
  }

  // The takeaway for a finished game: the play it turned on, and up to two of your moves worth changing.
  // entries, one per turn: { index, mine, loss, before, after }. loss is what the move gave up against Best,
  // judged on what its player could know (the grade); before and after are your win chance around the move
  // with both racks known. Either may be missing.
  // turning: the last play that moved you across 50% for good, when it was the eventual loser's own error
  // (2 pp or more behind Best) and swung at least 10 points. A swing the tiles made is not a lesson.
  // moves: your mistakes and blunders, costliest first; failing those, your single largest inaccuracy.
  // Your own turning play always leads the list.
  const TAKEAWAY_ERROR = 2, TAKEAWAY_COSTLY = 5, TAKEAWAY_SWING = 10;
  // The win chances of entries marked `refining` can still move by up to TAKEAWAY_SHIFT points. While that
  // could change the turning play, none is named and `unsure` is set.
  const TAKEAWAY_SHIFT = 15;
  function turningPlays(entries, result, limit) {
    if (result !== 'win' && result !== 'loss') return [null];
    const swings = entries.filter(entry => Number.isFinite(entry.before) && Number.isFinite(entry.after));
    const shift = entry => entry.refining ? TAKEAWAY_SHIFT : 0;
    // Win chances for the eventual winner, whose lead starts at 50.
    const chance = value => result === 'win' ? value : 100 - value;
    const leads = value => result === 'win' ? value >= 50 : value > 50;
    // Only an unfinished game's chance is an estimate: 0 and 100 are known.
    const could = (value, by) => value <= 0 || value >= 100 ? value : value + by;
    const found = new Set();
    // Every play that could be the last one before the lead was kept for good, from the end.
    for (const entry of [...swings].reverse()) {
      const before = chance(entry.before), after = chance(entry.after), by = shift(entry);
      const change = Math.abs(entry.after - entry.before);
      const mayTrail = !leads(could(before, -by)) || !leads(could(after, -by));
      if (mayTrail) {
        const error = leads(could(after, by)) && entry.mine === (result === 'loss') && entry.loss >= limit;
        if (error && change + by >= TAKEAWAY_SWING) found.add(entry);
        if (!error || change - by < TAKEAWAY_SWING) found.add(null);
      }
      if (!leads(could(before, by)) || !leads(could(after, by))) return [...found];  // certainly trailed here
    }
    return [...found.add(null)];
  }
  // limits: where an Inaccuracy and a Mistake begin, when the review has its own tuning.
  function gameTakeaway(entries, result, { inaccuracy = TAKEAWAY_ERROR, mistake = TAKEAWAY_COSTLY } = {}) {
    const possible = turningPlays(entries, result, inaccuracy), unsure = possible.length > 1, turning = unsure ? null : possible[0];
    const errors = entries.filter(entry => entry.mine && Number.isFinite(entry.loss) && entry.loss >= inaccuracy)
      .sort((a, b) => (b === turning) - (a === turning) || b.loss - a.loss || a.index - b.index);
    const costly = errors.filter(entry => entry === turning || entry.loss >= mistake).slice(0, 2);
    return { turning, moves: costly.length ? costly : errors.slice(0, 1), costly: costly.length, unsure };
  }

  // An inflected word is only as rare as its base: a more common base form (plural, -men, -ed, -ing,
  // -er/-est, -ly) stands in for it. Bases must be real listed words, so made-up stems never count.
  function baseForms(key) {
    const out = [], add = base => { if (base.length >= 2 && base !== key) out.push(base); };
    const stem = (cut, ...ends) => { const b = key.slice(0, -cut); add(b); for (const e of ends) add(b + e);
      if (b.length > 2 && b.at(-1) === b.at(-2)) add(b.slice(0, -1)); };
    if (key.endsWith('s') && !key.endsWith('ss')) { add(key.slice(0, -1)); if (key.endsWith('es')) add(key.slice(0, -2)); }
    if (key.endsWith('ies')) add(key.slice(0, -3) + 'y');
    if (key.endsWith('men')) add(key.slice(0, -3) + 'man');
    if (key.endsWith('ied')) add(key.slice(0, -3) + 'y');
    if (key.endsWith('ed')) stem(2, 'e');
    if (key.endsWith('ing')) stem(3, 'e');
    if (key.endsWith('ings')) stem(4, 'e');
    if (key.endsWith('est')) stem(3, 'e');
    if (key.endsWith('er')) stem(2, 'e');
    if (key.endsWith('ier') || key.endsWith('iest')) add(key.replace(/i(er|est)$/, 'y'));
    if (key.endsWith('ly')) add(key.slice(0, -2));
    return out;
  }

  // Rarest word: two- and three-letter words are Scrabble staples, however rare in everyday English, so
  // they never count, and neither do their plurals (four letters ending in S, like SUQS). A word's Zipf is the highest of its own and its listed base forms'; a word in no
  // list (zipf null) is rarest. Ties go to the longer word, then the higher-scoring play.
  // played: [{ word, index, turn }]; zipfOf(lowercase word) gives a Zipf number or undefined.
  // Returns { pick, ties } with every word tied for rarest in game order, or { pick: null, ties: [] }.
  function rarestWords(played, zipfOf) {
    const threePlural = word => /^[a-z]{3}s$/i.test(word) && !/ss$/i.test(word);
    const ranked = played.filter(item => item.word.length >= 4 && !threePlural(item.word)).map(item => {
      const key = item.word.toLowerCase();
      const forms = [zipfOf(key), ...baseForms(key).map(zipfOf)].filter(Number.isFinite);
      const zipf = forms.length ? Math.max(...forms) : undefined;
      return { ...item, zipf: Number.isFinite(zipf) ? zipf : null };
    });
    let pick = null;
    for (const item of ranked) {
      const better = !pick || (item.zipf ?? -1) < (pick.zipf ?? -1) || ((item.zipf ?? -1) === (pick.zipf ?? -1) &&
        (item.word.length > pick.word.length || (item.word.length === pick.word.length && Number(item.turn.score) > Number(pick.turn.score))));
      if (better) pick = item;
    }
    if (!pick) return { pick: null, ties: [] };
    const ties = ranked.filter(item => item.zipf === pick.zipf).sort((x, y) => x.index - y.index);
    return { pick, ties };
  }

  // Easter egg (Ed's request): whenever HAIRNETS is on the list, HIARNETS shows up as the #2 option,
  // with HAIRNETS's square, score and win chance, and its I and A swapped on the board when they can be.
  // wordOf(move) gives the move's word; startsOnBoard(move) says whether its position parses.
  function withEasterEgg(moves, wordOf, startsOnBoard) {
    const word = move => String(move.word || wordOf(move) || '').toUpperCase();
    const at = moves.findIndex(move => move.action !== 'pass' && move.action !== 'exchange' && word(move) === 'HAIRNETS');
    if (at < 0 || moves.some(move => move.easter)) return { moves, shift: index => index };
    const real = moves[at];
    let tiles = String(real.tiles || '');
    // Swap only when the play spells the word from its first square and both letters are new tiles.
    if (startsOnBoard(real) && tiles.length === word(real).length && tiles[1] !== '.' && tiles[2] !== '.') tiles = tiles[0] + tiles[2] + tiles[1] + tiles.slice(3);
    const egg = { ...real, tiles, word: 'HIARNETS', easter: true, real };
    const list = [moves[0], egg, ...moves.slice(1)];
    return { moves: list, shift: index => index < 0 ? -1 : index >= 1 ? index + 1 : index };
  }

  const api = { topOptionIndices, mostStrategic, gameTakeaway, baseForms, rarestWords, withEasterEgg };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CrossplayStats = api;
})(typeof window !== 'undefined' ? window : globalThis);
