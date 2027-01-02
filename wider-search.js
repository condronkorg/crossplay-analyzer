/* The wider look: plays outside the first 15 options, so a strong or high-scoring play is never left out.
   The first options are picked by score plus the value of the tiles kept. That estimate can rank a good play far
   down, so every turn also gets a quick look at the next plays and the top scorers. Those that keep up with the
   best option are simulated in full, on the same draws, and join the options. The result is saved beside the
   review result, which stays as it was. No DOM. */
(function(root) {
  'use strict';
  const MODEL = 'wider-search-v1';
  // static: how far down the engine's own order it looks, and how far with few tiles left, when the order says
  // least and a look costs least. scorers: how many of the highest scores it always looks at.
  // rounds: [simulations so far, how far behind the best option a play may be to go on].
  // most: how many go on to the full count. sure: top scorers that always do, so their win chance is known.
  // blanks: the letters of a blank count as one play at first. For this many of the best plays, this many other
  // spellings are tried after the first round, because a letter can open or close a spot.
  const LOOK = { static: 70, late: { bag: 7, static: 250 }, scorers: 10, rounds: [[16, .12], [48, .04]], most: 8, sure: 3,
    blanks: { plays: 3, spellings: 16 } };
  const MOST_ADDED = LOOK.most + LOOK.sure;
  const node = typeof module !== 'undefined' && module.exports;
  const reviewRules = () => node ? require('./review-analysis.js') : root.CrossplayReview;
  const finite = Number.isFinite;
  const same = (a, b) => ['action', 'position', 'tiles'].every(field => a?.[field] === b?.[field]);
  const reach = (look, bag) => bag <= look.late?.bag ? look.late.static : look.static;
  const samplesOf = result => result?.iterationsCompleted;

  // An empty bag is solved exactly and its options are already the top scorers.
  const applies = (turn, iterations) => Number(turn?.bag_count) > 0 && iterations >= 128;
  // Asked for with every look at a saved review, so each one is made once.
  const keys = new Map();
  const key = reviewKey => {
    let made = keys.get(reviewKey);
    if (made === undefined) {
      made = JSON.stringify([MODEL, ...JSON.parse(reviewKey)]);
      if (keys.size > 5000) keys.clear();
      keys.set(reviewKey, made);
    }
    return made;
  };

  // What a play does apart from the letters its blanks stand for: the squares and tiles it uses and its score. With
  // two blanks the first options can be one play spelled fifteen ways (SpUE, SlUE, SUrE).
  function shape(move, id) {
    if (move.action !== 'place') return id;
    const cells = id.split('|').map(cell => cell.split(':'));
    return JSON.stringify([cells.map(cell => cell[0]), cells.map(([, tile]) => tile === tile.toLowerCase() ? '?' : tile).sort(), move.score]);
  }

  // all: every legal play in the engine's order. known: the options already simulated. One play can be listed twice
  // (a one-tile play reads both ways), so plays are told apart by the tiles they place. Spellings of one play count
  // once, and not at all when an option already has that shape.
  // Returns { plays: [{ move, sure, form, others }], best: { form, others } }, best being the first known option. The
  // form numbers the play apart from its spelling; others are its unseen spellings.
  function pick(all, known, grid, bag, look = LOOK) {
    const { placementKey } = reviewRules(), seen = new Set(), listed = new Map(), plays = [];
    const scores = new Map(all.map(move => [placementKey(move, grid), move.score]));
    for (const move of known) {
      const id = placementKey(move, grid);
      seen.add(id).add(shape({ ...move, score: scores.get(id) ?? move.score }, id));
    }
    for (const move of all) {
      const id = placementKey(move, grid);
      if (id === null) continue;
      const form = shape(move, id);
      if (listed.has(form)) {
        const others = listed.get(form).others;
        if (!seen.has(id) && others.length < (look.blanks?.spellings ?? 0)) others.push(move);
        seen.add(id);
        continue;
      }
      const play = { move, known: seen.has(id) || seen.has(form), rank: plays.length, form: plays.length, others: [] };
      if (play.known && !seen.has(id) && look.blanks) play.others.push(move);
      seen.add(id);
      listed.set(form, play);
      plays.push(play);
    }
    const scorers = plays.filter(play => play.move.action === 'place').sort((a, b) => b.move.score - a.move.score || a.rank - b.rank)
      .slice(0, look.scorers);
    const sure = new Set(scorers.slice(0, look.sure));
    const first = known[0], firstId = first && placementKey(first, grid);
    const best = first && listed.get(shape({ ...first, score: scores.get(firstId) ?? first.score }, firstId));
    return { plays: plays.filter(play => !play.known && (play.rank < reach(look, bag) || scorers.includes(play)))
      .map(play => ({ move: play.move, sure: sure.has(play), form: play.form, others: play.others })),
    best: { form: best?.form ?? -1, others: best?.others || [] } };
  }

  // entries: [{ win, sure, form }] after a round, a play's spellings sharing a form; best: the best known option's win chance on the same draws.
  // Returns the indices that go on, the best first.
  // With a limit, only the best spelling of each play goes on.
  function goOn(entries, best, margin, most = Infinity) {
    const ranked = entries.map((_, at) => at).sort((a, b) => entries[b].win - entries[a].win || a - b), forms = new Set();
    let left = most;
    return ranked.filter(at => {
      const { win, sure, form } = entries[at];
      if (most < Infinity && form !== undefined) {
        if (forms.has(form)) return false;
        forms.add(form);
      }
      return sure || (win >= best - margin && left-- > 0);
    });
  }

  function validMove(move, iterations, end) {
    return Boolean(move && ['place', 'exchange', 'pass'].includes(move.action) && typeof move.position === 'string' &&
      typeof move.tiles === 'string' && finite(move.score) && finite(move.win) && move.win >= 0 && move.win <= 1 &&
      finite(move.equity) && finite(move.staticEquity) && move.samples === iterations && (!end || move.terminalSamples === iterations));
  }
  // base: the review result it belongs to. Both must come from the same draws and the same number of them.
  function validResult(result, turn, base) {
    const grid = turn?.grid, { placementKey } = reviewRules();
    if (!result || result.error || !base?.moves || result.model !== MODEL || !Array.isArray(result.moves) ||
        result.moves.length > MOST_ADDED || !Number.isInteger(result.checked) || result.checked < result.moves.length ||
        result.seed !== base.seed || samplesOf(result) !== samplesOf(base) || result.bagCount !== base.bagCount) return false;
    const ids = new Set(base.moves.map(move => placementKey(move, grid)));
    return result.moves.every(move => {
      const id = placementKey(move, grid), fresh = id !== null && !ids.has(id);
      ids.add(id);
      return fresh && validMove(move, samplesOf(base), base.playToEnd);
    });
  }

  // The options of both, as one result. The same object comes back while neither part changes.
  const merged = new WeakMap();
  function merge(base, wider) {
    if (!base || !wider || !wider.moves?.length) return base;
    const known = merged.get(base);
    if (known?.wider === wider) return known.value;
    const moves = [...base.moves, ...wider.moves].map((move, at) => ({ move, at }))
      .sort((a, b) => b.move.win - a.move.win || b.move.equity - a.move.equity || a.at - b.at).map(item => item.move);
    const value = { ...base, moves, best: moves[0],
      staticMoves: [...base.staticMoves, ...wider.moves.map(move => ({ ...move, equity: move.staticEquity }))],
      // Word statistics keep comparing with the engine's own first options.
      equityMoves: base.equityMoves || base.staticMoves,
      candidateCount: moves.length, totalPlayaheads: samplesOf(base) * moves.length,
      ...(base.searchedCandidateCount === undefined ? {} : { searchedCandidateCount: moves.length }),
      parts: [base, { ...base, moves: wider.moves }] };
    merged.set(base, { wider, value });
    return value;
  }

  const api = { MODEL, LOOK, MOST_ADDED, applies, key, pick, goOn, same, validResult, merge };
  if (node) module.exports = api;
  else root.CrosscheckWider = api;
})(typeof self !== 'undefined' ? self : globalThis);
