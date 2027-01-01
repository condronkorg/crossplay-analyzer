/* Puzzles: your own mistakes as positions to solve again. The rules below (words, points, legal squares, which turns
   become puzzles) have no DOM; the page beside Games and Stats and the full-screen board follow. A puzzle's options are
   the review's own: { key, word, position, score, keep, win, leave, swap }, win (in %) being blind to the opponent's
   rack. Any other play you try is simulated on the review's draws, so the win chances compare exactly. */
const CrossplayPuzzles = (() => {
  const B = CrossplayBoard, SWEEP = 40;
  const at = (row, col) => B.COLUMNS[col] + (row + 1);
  const spot = coord => [Number(coord.slice(1)) - 1, B.COLUMNS.indexOf(coord[0])];
  const keyOf = tiles => tiles.map(({ coord, letter }) => [...spot(coord), coord + letter]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(item => item[2]).join(' ');
  const swapKey = letters => 'x:' + [...letters].sort().join('');
  // tiles: [{ coord, letter }], a blank's letter in lower case. null when they don't make one connected play.
  function play(grid, tiles) {
    if (!tiles.length) return null;
    const placed = new Map(tiles.map(tile => [tile.coord, tile.letter]));
    const letter = (row, col) => row < 0 || col < 0 || row > 14 || col > 14 ? '' : placed.get(at(row, col)) || (grid[row][col] === '.' ? '' : grid[row][col]);
    const spots = tiles.map(tile => spot(tile.coord)), rows = new Set(spots.map(s => s[0])), cols = new Set(spots.map(s => s[1]));
    if (rows.size > 1 && cols.size > 1) return null;
    const empty = grid.every(row => !/[A-Za-z]/.test(row));
    if (empty ? !placed.has('H8') : !spots.some(([r, c]) => [[r - 1, c], [r + 1, c], [r, c - 1], [r, c + 1]].some(([y, x]) => y >= 0 && x >= 0 && y < 15 && x < 15 && grid[y][x] !== '.'))) return null;
    const run = (row, col, down) => {
      const [y, x] = down ? [1, 0] : [0, 1];
      while (letter(row - y, col - x)) { row -= y; col -= x; }
      const cells = [];
      for (let r = row, c = col; letter(r, c); r += y, c += x) cells.push([r, c]);
      return cells;
    };
    const [r0, c0] = spots[0];
    let down = cols.size === 1;
    if (tiles.length === 1) down = run(r0, c0, false).length < 2;
    const main = run(r0, c0, down);
    if (main.length < 2 || !spots.every(([r, c]) => main.some(([y, x]) => y === r && x === c))) return null;
    const points = cells => {
      let sum = 0, times = 1;
      for (const [r, c] of cells) {
        const coord = at(r, c), fresh = placed.has(coord), premium = fresh ? B.PREMIUMS.get(coord) : '';
        sum += B.tileValue(letter(r, c)) * (premium === '3L' ? 3 : premium === '2L' ? 2 : 1);
        times *= premium === '3W' ? 3 : premium === '2W' ? 2 : 1;
      }
      return sum * times;
    };
    const lines = [main, ...spots.map(([r, c]) => run(r, c, !down)).filter(cells => cells.length > 1)];
    const words = lines.map(cells => cells.map(([r, c]) => letter(r, c)).join(''));
    return { words, word: words[0], position: down ? at(...main[0]) : main[0][0] + 1 + B.COLUMNS[main[0][1]], score: lines.reduce((sum, cells) => sum + points(cells), 0) + (tiles.length === 7 ? SWEEP : 0), key: keyOf(tiles) };
  }
  const gradeOf = loss => loss < 2 ? 'best' : loss < 5 ? 'inaccuracy' : loss < 10 ? 'mistake' : 'blunder';
  // An engine move as an option. null for a pass.
  function optionOf(move, grid) {
    const base = { score: move.score, keep: (Number.isFinite(move.staticEquity) ? move.staticEquity : move.equity) - move.score, win: move.win * 100, leave: [...(move.leave || '')].sort().join('') };
    if (move.action === 'exchange') return { ...base, key: swapKey(move.tiles), word: move.tiles, position: '', swap: true };
    const across = /^(\d{1,2})([A-O])$/.exec(move.position), down = /^([A-O])(\d{1,2})$/.exec(move.position);
    if (move.action !== 'place' || !across && !down) return null;
    const row = Number(across ? across[1] : down[2]) - 1, col = B.COLUMNS.indexOf(across ? across[2] : down[1]), tiles = [];
    [...move.tiles].forEach((letter, index) => {
      const [r, c] = across ? [row, col + index] : [row + index, col];
      if (letter !== '.' && grid[r]?.[c] === '.') tiles.push({ coord: at(r, c), letter });
    });
    const made = play(grid, tiles);
    return made && { ...base, key: made.key, word: made.word, position: made.position, swap: false };
  }
  // Best first. A one-tile play can be listed in both directions: it counts once.
  function ranked(options) {
    const seen = new Set();
    return options.filter(item => item && !seen.has(item.key) && seen.add(item.key)).sort((a, b) => b.win - a.win || b.keep + b.score - a.keep - a.score);
  }
  const COST = 5;  // what a mistake costs at least, in points of win chance
  // The turns of an analyzed game that cost you at least that much. resultOf: a turn's review result; tried: the plays
  // tried in a puzzle before, by puzzle id. With an empty bag everything is known, so those turns are left out.
  function fromGame(review, resultOf, tried = {}) {
    const puzzles = [];
    review.turns.forEach((turn, index) => {
      if (!turn.mine || !(Number(turn.bag_count) > 0) || !Array.isArray(turn.grid)) return;
      const result = resultOf(turn), at = result?.moves ? playedAt(turn, result.moves) : -1;
      if (at < 0) return;
      const played = optionOf(result.moves[at], turn.grid), id = review.id + '-' + index;
      if (!played || Math.max(...result.moves.map(move => move.win)) * 100 - played.win < COST) return;
      const more = tried[id]?.seed === result.seed ? tried[id].more || [] : [];
      const puzzle = { id, game: review.id, turn: index, grid: turn.grid, rack: turn.rack, me: Number(turn.mover_score) || 0, opp: Number(turn.other_score) || 0,
        bag: Number(turn.bag_count), seed: result.seed, iterations: result.iterationsCompleted, playedKey: played.key };
      puzzles.push(rate(puzzle, [...result.moves.map(move => optionOf(move, turn.grid)), ...more]));
    });
    return puzzles;
  }
  function rate(puzzle, options) {
    const list = ranked(options), played = list.find(item => item.key === puzzle.playedKey), best = list[0];
    return Object.assign(puzzle, { options: list, played, best, loss: best.win - played.win, good: list.filter(item => best.win - item.win < 2).length });
  }
  const playedAt = (turn, moves) => (typeof module === 'object' && module.exports ? require('./review-analysis.js') : window.CrossplayReview).playedCandidateIndex(turn, moves);
  return { play, keyOf, swapKey, spot, at, gradeOf, optionOf, fromGame, rate };
})();
if (typeof module === 'object' && module.exports) module.exports = CrossplayPuzzles;

if (typeof window !== 'undefined' && typeof gamesPager !== 'undefined') (() => {
  const P = CrossplayPuzzles, KEY = 'crossplay.puzzles', page = byId('puzzlesPage');
  let marks = {}, view = { sort: 'cost', show: 'all' };
  try { marks = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (_) { /* storage can be off */ }
  const mark = puzzle => marks[puzzle.id] ||= { tries: 0, hints: 0 };
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(marks)); } catch (_) { /* storage can be off */ } };
  const pct = value => value.toFixed(1) + '%';
  const signed = value => (value < 0 ? '−' : '+') + Math.abs(value).toFixed(1);
  const button = (className, text, run) => { const node = makeElement('button', className, text); node.type = 'button'; node.addEventListener('click', run); return node; };
  const stateOf = puzzle => marks[puzzle.id]?.solved ? 'solved' : marks[puzzle.id]?.shown ? 'shown' : marks[puzzle.id]?.tries ? 'tried' : 'new';
  const ICONS = {
    shuffle: ['M4 7h3.500c5 0 4.500 10 9.500 10h3', 'M4 17h3.500c1.700 0 2.700-1.200 3.500-2.700', 'M13 9.700C13.800 8.200 14.800 7 17 7h3', 'M17.500 4.500 20 7l-2.500 2.500', 'M17.500 14.500 20 17l-2.500 2.500'],
    recall: ['M5 9h9a5 5 0 0 1 0 10H8', 'M9 5 5 9l4 4'], swap: ['M4 8h14', 'M15 5l3 3-3 3', 'M20 16H6', 'M9 13l-3 3 3 3'],
    hint: ['M9.500 17.500h5', 'M10.500 20.500h3', 'M12 3.500a5.700 5.700 0 0 0-3.400 10.300c.6.500.9 1.200.9 1.900v.3h5v-.3c0-.7.3-1.400.9-1.900A5.700 5.700 0 0 0 12 3.500z'],
    check: ['M5 12.500l4.500 4.500L19 7.500'], eye: ['M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12z', 'M12 9.300a2.700 2.700 0 1 0 0 5.400 2.700 2.700 0 0 0 0-5.400z'], back: ['M19 12H5', 'M11 6l-6 6 6 6'], next: ['M9 6l6 6-6 6'],
    dice: ['M7.500 4h9A3.500 3.500 0 0 1 20 7.500v9a3.500 3.500 0 0 1-3.500 3.500h-9A3.500 3.500 0 0 1 4 16.500v-9A3.500 3.500 0 0 1 7.500 4z', 'M8.700 8.700h.01', 'M15.300 8.700h.01', 'M12 12h.01', 'M8.700 15.300h.01', 'M15.300 15.300h.01']
  };
  const icon = name => filterIcon(ICONS[name], 'pz-icon');
  const rackTile = letter => {
    const node = makeElement('span', 'rack-tile2' + (letter === '?' ? ' pz-blank' : ''));
    node.append(makeElement('b', '', letter === '?' ? '' : letter), makeElement('small', '', letter === '?' ? '' : CrossplayBoard.tileValue(letter)));
    return node;
  };
  const wordNode = (option, tag = 'strong') => {
    const node = makeElement(tag, 'pz-word');
    if (option.swap) node.textContent = 'Swap ' + [...option.word].sort().join('');
    else for (const letter of option.word) node.append(letter === letter.toLowerCase() ? makeElement('i', '', letter.toUpperCase()) : letter);
    return node;
  };

  /* ---------- Your mistakes, from the games analyzed on this device ---------- */
  const made = new WeakMap();  // game's analysis → its puzzles
  function puzzlesOf(game) {
    const context = reviewQueue?.contexts.get(game.id);
    if (!context || context.shared) return [];
    const known = made.get(context), quality = context.quality?.points, trend = context.trend?.turns;
    // While a game is analyzed again its puzzles stay as they were.
    if (known && known.quality === quality && known.trend === trend || gameAnalysisProgress(game.id)?.kind !== 'done') return known?.list || [];
    const list = P.fromGame(context.review, turn => context.cache.get(turn, 'review'), marks);
    for (const puzzle of list) Object.assign(puzzle, { opponent: opponentOf(game), timestamp: Number(game.timestamp) || 0 });
    made.set(context, { quality, trend, list });
    return list;
  }
  let puzzles = [], waiting = 0, painted = '';
  const finishedGames = () => viewingSharedGame ? [] : games.filter(game => game.status === 'completed');
  // Called whenever the games or their analysis may have changed. Redraws only for a real change, and never under a finger.
  function refresh(force = false) {
    const list = finishedGames();
    if (now && !list.length) leave();  // signed out
    if (now || document.body.classList.contains('game-open')) return;
    puzzles = list.flatMap(puzzlesOf);
    waiting = list.filter(game => (!gamesView.opponent || opponentOf(game) === gamesView.opponent) && !['done', 'error'].includes(gameAnalysisProgress(game.id)?.kind)).length;
    const signature = JSON.stringify([gamesView.opponent, waiting, list.length, puzzles.map(puzzle => [puzzle.id, puzzle.loss, puzzle.best.key, puzzle.opponent, marks[puzzle.id]?.tries])]);
    if (!force && (signature === painted || painted && pressing())) return;
    painted = signature;
    paintPage();
    gamesPager.resize();
  }

  /* ---------- The page beside Games and Stats ---------- */
  const ORDERS = { cost: 'Costliest', newest: 'Newest' };
  const ofOpponent = () => puzzles.filter(puzzle => !gamesView.opponent || puzzle.opponent === gamesView.opponent);
  function shown() {
    const list = ofOpponent().filter(puzzle => view.show === 'all' || (stateOf(puzzle) === 'solved') === (view.show === 'solved'));
    return list.sort(view.sort === 'newest' ? (a, b) => b.timestamp - a.timestamp || a.turn - b.turn : (a, b) => b.loss - a.loss);
  }
  // Any listed puzzle still to solve but the open one; once they are all done, any of them.
  function randomPuzzle() {
    const others = shown().filter(puzzle => puzzle.id !== now?.puzzle.id), fresh = others.filter(puzzle => !['solved', 'shown'].includes(stateOf(puzzle))), from = fresh.length ? fresh : others;
    return from[Math.floor(Math.random() * from.length)];
  }
  const lossChip = puzzle => makeElement('span', 'pz-loss grade-' + P.gradeOf(puzzle.loss), '−' + puzzle.loss.toFixed(1));
  function makeRow(puzzle) {
    const state = stateOf(puzzle), row = button('pz-row pz-' + state, null, () => open(puzzle, row));
    const rack = makeElement('span', 'pz-row-rack'), side = makeElement('span', 'pz-row-state');
    [...puzzle.rack].forEach(letter => rack.append(rackTile(letter)));
    if (state === 'solved') side.append(icon('check')); else if (state === 'shown') side.append(icon('eye')); else if (state === 'tried') side.textContent = '…'; else side.append(icon('next'));
    row.dataset.puzzle = puzzle.id;
    row.append(rack, lossChip(puzzle), side, makeElement('small', 'pz-row-note', puzzle.opponent + ' · ' + shortDate(puzzle.timestamp) + ' · ' + puzzle.me + '–' + puzzle.opp + ' · bag ' + puzzle.bag));
    row.setAttribute('aria-label', 'Puzzle against ' + puzzle.opponent + ', rack ' + puzzle.rack + ', cost ' + puzzle.loss.toFixed(1) + ' points of win chance, ' + state);
    return row;
  }
  function makeTile(label, value, note) {
    const node = makeElement('div', 'fun-feature ps-tile');
    node.append(makeElement('small', 'fun-label', label), makeElement('strong', 'pz-stat', value), makeElement('small', 'pz-note', note));
    return node;
  }
  function paintPage() {
    const all = ofOpponent(), solved = all.filter(puzzle => stateOf(puzzle) === 'solved'), list = shown();
    const first = solved.filter(puzzle => marks[puzzle.id].solvedOn === 1 && !marks[puzzle.id].hints).length;
    const back = solved.reduce((sum, puzzle) => sum + marks[puzzle.id].win - puzzle.played.win, 0), lost = all.reduce((sum, puzzle) => sum + puzzle.loss, 0);
    const hero = makeElement('div', 'pz-hero'), bar = makeElement('div', 'pz-bar'), fill = makeElement('span');
    fill.style.width = (all.length ? solved.length / all.length * 100 : 0) + '%';
    bar.append(fill);
    hero.append(makeTile('Solved', String(solved.length), 'of ' + all.length), makeTile('First try', String(first), 'no hints'), makeTile('Won back', back ? '+' + back.toFixed(0) : '0', 'of ' + lost.toFixed(0) + ' pp lost'), bar);
    const info = button('pz-info', 'i', explain);
    info.setAttribute('aria-label', 'How puzzles work');
    const head = makeElement('div', 'pz-head');
    head.append(makeElement('h3', 'ps-heading', 'Your mistakes'), info, button('filter-chip pz-sort', ORDERS[view.sort] + ({ all: '', open: ' · unsolved', solved: ' · solved' })[view.show], chooseOrder));
    const next = list.find(puzzle => stateOf(puzzle) !== 'solved' && stateOf(puzzle) !== 'shown');
    const rows = makeElement('div', 'pz-rows');
    rows.append(...list.map(makeRow));
    if (!list.length) rows.append(makeElement('div', 'empty-state', all.length ? 'Nothing here.' : waiting ? 'Your mistakes turn into puzzles as your games are analyzed.' : 'No mistakes' + (gamesView.opponent ? ' against ' + gamesView.opponent : '') + ' yet.'));
    if (waiting) rows.append(makeElement('small', 'pz-waiting', plural(waiting, 'game') + ' still to analyze'));
    const parts = [hero];
    if (next) {
      const go = button('pz-go', null, () => open(next, go));
      go.append(makeElement('span', '', solved.length ? 'Next puzzle' : 'Start'), icon('next'));
      parts.push(go);
    }
    if (list.length > 1) {
      const any = button('pz-key pz-random', null, () => open(randomPuzzle(), any)), row = makeElement('div', 'pz-start');
      any.append(icon('dice'), makeElement('span', '', 'Random'));
      any.setAttribute('aria-label', 'Random puzzle');
      row.append(...parts.splice(1), any);
      parts.push(row);
    }
    page.replaceChildren(...parts, head, rows);
  }
  function explain() {
    const text = makeElement('div', 'pz-explain');
    for (const line of ['Every mistake and blunder in your analyzed games becomes a puzzle: same board, same rack, same score.',
      'You see what you could see then, so the opponent’s rack stays hidden and the win chances don’t know it either.',
      'Solved means within 2 points of win chance of the best play. Best is the top one.',
      'Any legal play you try is simulated on the same draws as the review, so the win chances compare. A play the review missed can take over as Best.',
      'The number in color is the win chance your move cost. Under Keep is what Quackle thinks the tiles you hold on to are worth, in points.']) text.append(makeElement('p', '', line));
    openSheet('Puzzles', text);
  }
  function chooseOrder() {
    const set = change => { view = { ...view, ...change }; closeSheet(); refresh(true); };
    openSheet('Sort and filter', makeElement('small', 'fun-label', 'Show'), makeChoice('Puzzles', [['all', 'All'], ['open', 'Unsolved'], ['solved', 'Solved']], view.show, show => set({ show })),
      makeElement('small', 'fun-label', 'Order'), makeChoice('Order', Object.entries(ORDERS), view.sort, sort => set({ sort })));
  }

  /* ---------- One puzzle ---------- */
  const screen = makeElement('section', 'pz-screen');
  screen.hidden = true;
  screen.setAttribute('aria-label', 'Puzzle');
  document.body.append(screen);
  let now = null;  // { puzzle, tiles, cursor, swapping, result, hint, note }
  const indexIn = (list, puzzle) => list.findIndex(item => item.id === puzzle.id);
  const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  const parts = {};
  function build() {
    const top = makeElement('header', 'pz-top'), back = button('pz-round', null, close), skip = button('pz-round', null, () => step(1)), before = button('pz-round', null, () => step(-1)), any = button('pz-round', null, () => { const next = randomPuzzle(); if (next) swapTo(next); });
    back.append(icon('back')); back.setAttribute('aria-label', 'Back to puzzles');
    skip.append(icon('next')); skip.setAttribute('aria-label', 'Next puzzle');
    before.append(icon('next')); before.classList.add('pz-flip'); before.setAttribute('aria-label', 'Previous puzzle');
    any.append(icon('dice')); any.setAttribute('aria-label', 'Random puzzle');
    Object.assign(parts, { title: makeElement('div', 'pz-title'), scores: makeElement('div', 'pz-scores'), board: makeElement('div', 'pz-board'), beat: makeElement('div', 'pz-beat'), rack: makeElement('div', 'pz-rack'), keys: makeElement('div', 'pz-keys'), result: makeElement('div', 'pz-result'), hand: makeElement('div', 'pz-hand'), foot: makeElement('div', 'pz-foot'), before, skip, any });
    parts.beat.setAttribute('role', 'status');
    parts.hand.append(parts.beat, parts.rack, parts.keys);
    parts.foot.append(parts.hand, parts.result);
    top.append(back, parts.title, any, before, skip);
    const side = makeElement('div', 'pz-side');
    side.append(parts.scores, parts.foot);
    screen.replaceChildren(top, parts.board, side);
    parts.board.addEventListener('click', tapBoard);
  }
  function start(puzzle) {
    now?.checking?.abort();
    now = { puzzle, tiles: [...puzzle.rack].map((letter, id) => ({ id, letter, as: '', coord: null })), order: [...puzzle.rack].map((_, i) => i), cursor: null, swapping: null, result: null, looking: null, hint: 0, note: '' };
    const list = shown(), index = indexIn(list, puzzle);
    const title = makeElement('strong', '', index < 0 ? 'Puzzle' : 'Puzzle ' + (index + 1) + ' of ' + list.length);
    parts.title.replaceChildren(title, makeElement('small', '', shortDate(puzzle.timestamp) + ' · turn ' + (puzzle.turn + 1)));
    parts.before.disabled = index <= 0;
    parts.any.disabled = !list.some(item => item.id !== puzzle.id);
    parts.skip.disabled = index < 0 || index >= list.length - 1;
    const side = (name, score, mine) => {
      const node = makeElement('div', 'pz-score ' + (mine ? 'pz-mine' : 'pz-theirs')), who = makeElement('span', 'pz-avatar', mine ? 'You'[0] : name[0].toUpperCase());
      node.append(who, makeElement('b', '', score), makeElement('small', '', mine ? 'You' : name));
      return node;
    };
    const bag = makeElement('div', 'pz-bag');
    bag.append(makeElement('small', '', 'Bag'), makeElement('b', '', puzzle.bag));
    parts.scores.replaceChildren(side('You', puzzle.me, true), bag, side(puzzle.opponent, puzzle.opp, false));
    const wrap = CrossplayBoard.render({ grid: puzzle.grid, label: 'Puzzle board' });
    parts.grid = wrap.querySelector('.cp-board');
    parts.cells = new Map([...parts.grid.querySelectorAll('[data-coord]')].map(cell => [cell.dataset.coord, cell]));
    parts.board.replaceChildren(wrap);
    screen.classList.remove('pz-done');
    paint();
  }
  function open(puzzle, from) {
    if (!parts.title) build();
    setScreenOrigin(from);
    void changeScreen('open', () => { screen.hidden = false; document.body.classList.add('puzzle-open'); start(puzzle); });
  }
  function close() {
    closeSheet();
    void changeScreen('close', () => { leave(); refresh(true); });
  }
  // Off the screen at once: a game opens over it, or the account is gone.
  function leave() {
    now?.checking?.abort();
    now = null;
    screen.hidden = true;
    document.body.classList.remove('puzzle-open');
  }
  function step(by) {
    const list = shown(), index = indexIn(list, now.puzzle), next = list[index + by];
    if (next) swapTo(next);
  }
  function swapTo(next) { void changeScreen('switch', () => start(next)); }
  const following = () => {
    const list = shown(), from = indexIn(list, now.puzzle);
    return [...list.slice(from + 1), ...list.slice(0, Math.max(0, from))].find(puzzle => puzzle !== now.puzzle && !['solved', 'shown'].includes(stateOf(puzzle)));
  };

  const placed = () => now.tiles.filter(tile => tile.coord);
  const attempt = () => P.play(now.puzzle.grid, placed().map(tile => ({ coord: tile.coord, letter: tile.letter === '?' ? tile.as.toLowerCase() : tile.letter })));
  const free = coord => { const [row, col] = P.spot(coord); return now.puzzle.grid[row][col] === '.' && !now.tiles.some(tile => tile.coord === coord); };

  // Redraws the hand and the loose tiles; each tile glides from where it was.
  function paint({ from = null, glide = true } = {}) {
    const was = new Map([...screen.querySelectorAll('[data-tile]')].map(node => [node.dataset.tile, node.getBoundingClientRect()]));
    if (from) was.set(from.id, from.box);
    const { puzzle, result, cursor, looking } = now, done = Boolean(result);
    for (const node of parts.grid.querySelectorAll('.pz-loose, .score-badge, .pz-cursor, .pz-area')) node.remove();
    const put = (node, coord) => { const [row, col] = P.spot(coord); node.style.gridRow = String(row + 2); node.style.gridColumn = String(col + 2); parts.grid.append(node); return node; };
    const loose = (coord, letter, className) => {
      const node = put(makeElement('div', 'tile pz-loose ' + className + (letter === letter.toLowerCase() ? ' blank-tile' : ''), letter.toUpperCase()), coord);
      node.dataset.value = CrossplayBoard.tileValue(letter);
      return node;
    };
    let score = null, last = null;
    if (looking) {
      if (!looking.swap) {
        looking.key.split(' ').forEach((item, index) => { const coord = item.slice(0, -1); loose(coord, item.at(-1), 'pz-drop pz-graded ' + lookOf(puzzle.best.win - looking.win)).style.setProperty('--drop-index', index); last = coord; });
        score = looking.score;
      }
    } else {
      const play = attempt();
      for (const tile of placed()) {
        const node = loose(tile.coord, tile.letter === '?' ? tile.as.toLowerCase() : tile.letter, done ? 'pz-graded ' + result.look : 'pz-mine-tile');
        node.dataset.tile = tile.id;
        if (!done) grab(node, tile);
      }
      if (play) { score = play.score; last = play.key.split(' ').at(-1).slice(0, -1); }
    }
    if (last) {
      const [row, col] = P.spot(last), badge = put(makeElement('span', 'score-badge' + (row === 14 ? ' badge-up' : '') + (col === 14 ? ' badge-left' : ''), score), last);
      badge.style.zIndex = 4;
    }
    if (cursor && !done) put(makeElement('div', 'pz-cursor' + (cursor.down ? ' pz-down' : '')), cursor.coord);
    if (now.hint >= 3 && !done && !puzzle.best.swap) {
      const spots = puzzle.best.key.split(' ').map(item => P.spot(item.slice(0, -1))), rows = spots.map(s => s[0]), cols = spots.map(s => s[1]), area = makeElement('div', 'pz-area');
      area.style.gridRow = Math.min(...rows) + 2 + ' / ' + (Math.max(...rows) + 3);
      area.style.gridColumn = Math.min(...cols) + 2 + ' / ' + (Math.max(...cols) + 3);
      parts.grid.append(area);
    }
    paintHand();
    if (done) paintResult();
    screen.classList.toggle('pz-done', done);
    parts.hand.inert = done || Boolean(now.checking);
    parts.result.inert = !done;
    if (!glide || still()) return;
    for (const node of screen.querySelectorAll('[data-tile]')) {
      const old = was.get(node.dataset.tile) || was.get(Number(node.dataset.tile)), box = node.getBoundingClientRect();
      if (!old || !box.width || Math.abs(old.left - box.left) + Math.abs(old.top - box.top) < 2) continue;
      node.animate([{ transform: 'translate(' + (old.left + old.width / 2 - box.left - box.width / 2) + 'px,' + (old.top + old.height / 2 - box.top - box.height / 2) + 'px) scale(' + old.width / box.width + ')', zIndex: 9 }, { transform: 'none', zIndex: 9 }], { duration: 210, easing: 'cubic-bezier(.2,.8,.3,1)' });
    }
  }
  const option = play => now.puzzle.options.find(item => item.key === play);
  function paintHand() {
    const { puzzle, swapping, hint } = now, uses = hint >= 2 ? (puzzle.best.swap ? puzzle.best.word : puzzle.best.key.split(' ').map(item => item.at(-1)).map(letter => letter === letter.toLowerCase() ? '?' : letter).join('')).split('') : [];
    const beat = parts.beat;
    if (now.note) beat.replaceChildren(makeElement('span', 'pz-wrong', now.note));
    else if (swapping) beat.replaceChildren(makeElement('span', '', 'Tap the tiles to swap'));
    else if (hint) beat.replaceChildren(makeElement('span', '', puzzle.best.swap ? 'Best play: a swap' : 'Best scores '), ...(puzzle.best.swap ? [] : [makeElement('strong', '', puzzle.best.score)]), ...(hint > 1 ? [makeElement('span', '', ' with the marked tiles')] : []));
    else beat.replaceChildren(makeElement('span', '', 'Beat '), wordNode(puzzle.played), makeElement('span', '', (puzzle.played.swap ? '' : ' · ' + puzzle.played.score) + ' · ' + pct(puzzle.played.win) + ' to win'));
    parts.rack.replaceChildren(...now.order.map(id => {
      const tile = now.tiles[id], slot = makeElement('div', 'pz-slot');
      slot.dataset.slot = id;
      if (tile.coord) return slot;
      const node = rackTile(tile.letter);
      node.dataset.tile = id;
      node.tabIndex = -1;
      const at = uses.indexOf(tile.letter);
      if (at >= 0) { uses.splice(at, 1); node.classList.add('pz-used'); }
      if (swapping?.has(id) || now.picked === id) node.classList.add('pz-up');
      grab(node, tile);
      slot.append(node);
      return slot;
    }));
    const play = attempt(), out = placed().length;
    const key = (name, label, run, disabled) => { const node = button('pz-key', null, run); node.append(icon(name), makeElement('span', '', label)); node.disabled = Boolean(disabled); return node; };
    const go = swapping ? button('pz-play', swapping.size ? 'Swap ' + swapping.size : 'Swap', submitSwap) : button('pz-play', play ? 'Play · ' + play.score : 'Play', submit);
    go.disabled = swapping ? !swapping.size || swapping.size > puzzle.bag : !play;
    if (now.checking) { go.textContent = 'Checking…'; go.classList.add('pz-checking'); go.style.setProperty('--checked', now.checked); }
    parts.keys.replaceChildren(key('hint', hint ? 'Hint ' + hint + '/3' : 'Hint', giveHint, hint >= 3 || swapping), swapping ? key('recall', 'Cancel', () => { now.swapping = null; paint(); })
      : out ? key('recall', 'Recall', () => { for (const tile of now.tiles) { tile.coord = null; tile.as = ''; } now.note = ''; now.cursor = null; paint(); }) : key('shuffle', 'Shuffle', shuffle),
    key('swap', 'Swap', () => { for (const tile of now.tiles) { tile.coord = null; tile.as = ''; } now.swapping = new Set(); now.cursor = null; now.note = ''; paint(); }, swapping || !puzzle.bag), go);
  }
  function giveHint() { now.hint++; now.note = ''; mark(now.puzzle).hints = Math.max(mark(now.puzzle).hints, now.hint); keep(); if (now.hint === 3) { now.cursor = null; } paint(); }
  function shuffle() {
    const before = now.order.join();
    for (let tries = 0; tries < 5 && now.order.join() === before; tries++) for (let i = now.order.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [now.order[i], now.order[j]] = [now.order[j], now.order[i]]; }
    paint();
  }

  /* ---------- Moving tiles: drag, tap a tile then a square, or tap a square and type ---------- */
  function place(tile, coord, from) {
    now.note = '';
    now.picked = null;
    const finish = () => {
      tile.coord = coord;
      if (now.cursor) {
        let [row, col] = P.spot(now.cursor.coord);
        while (row < 15 && col < 15 && !free(P.at(row, col))) { if (now.cursor.down) row++; else col++; }
        now.cursor = row < 15 && col < 15 ? { ...now.cursor, coord: P.at(row, col) } : null;
      }
      paint({ from });
    };
    if (tile.letter !== '?' || tile.as) return finish();
    const keys = makeElement('div', 'pz-letters');
    for (const letter of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') keys.append(button('', letter, () => { tile.as = letter; closeSheet(); finish(); }));
    paint({ from });
    openSheet('Blank', keys);
  }
  const lift = tile => { tile.coord = null; tile.as = ''; };
  function tapTile(tile) {
    now.note = '';
    if (now.swapping) { now.swapping.has(tile.id) ? now.swapping.delete(tile.id) : now.swapping.add(tile.id); return paint(); }
    if (tile.coord) { now.cursor = now.cursor && { ...now.cursor, coord: tile.coord }; lift(tile); return paint(); }
    if (now.cursor) return place(tile, now.cursor.coord);
    now.picked = now.picked === tile.id ? null : tile.id;
    paint();
  }
  function tapBoard(event) {
    const coord = event.target.closest('[data-coord]')?.dataset.coord || (event.target.closest('.pz-cursor') && now.cursor?.coord);
    if (!now || now.result || now.swapping || now.checking || !coord || !free(coord)) return;
    now.note = '';
    if (Number.isInteger(now.picked)) return place(now.tiles[now.picked], coord);
    now.cursor = now.cursor?.coord !== coord ? { coord, down: false } : now.cursor.down ? null : { coord, down: true };
    paint();
  }
  function grab(node, tile) {
    node.addEventListener('click', event => event.stopPropagation());
    node.addEventListener('pointerdown', event => {
      if (event.button || now.result || now.checking) return;
      event.preventDefault();
      const box = node.getBoundingClientRect(), x0 = event.clientX, y0 = event.clientY, touch = event.pointerType !== 'mouse';
      let ghost = null, target = null, light = null;
      const size = Math.max(40, parts.cells.get('A1').offsetWidth * 1.35), rise = touch ? 44 : 0;
      const mid = e => [e.clientX, e.clientY - rise];
      const move = e => {
        if (e.pointerId !== event.pointerId) return;
        if (!ghost) {
          if (now.swapping || Math.hypot(e.clientX - x0, e.clientY - y0) < 6) return;
          ghost = rackTile(tile.letter === '?' && tile.as ? '?' : tile.letter);
          if (tile.as) ghost.querySelector('b').textContent = tile.as;
          ghost.classList.add('pz-ghost');
          ghost.style.width = ghost.style.height = size + 'px';
          screen.append(ghost);
          node.style.visibility = 'hidden';
          parts.grid.querySelector('.score-badge')?.remove();
          light = makeElement('div', 'pz-light');
        }
        const [x, y] = mid(e);
        ghost.style.transform = 'translate(' + (x - size / 2) + 'px,' + (y - size / 2) + 'px)';
        target = spotUnder(x, y, tile);
        light.remove();
        if (target) { const [row, col] = P.spot(target); light.style.gridRow = String(row + 2); light.style.gridColumn = String(col + 2); parts.grid.append(light); }
      };
      const up = e => {
        if (e.pointerId !== event.pointerId) return;
        for (const [type, run] of [['pointermove', move], ['pointerup', up], ['pointercancel', up]]) window.removeEventListener(type, run);
        if (!now) return;
        if (!ghost) { if (e.type === 'pointerup') tapTile(tile); return; }
        const held = ghost.getBoundingClientRect(), from = { id: tile.id, box: held };
        ghost.remove(); light.remove();
        now.cursor = null; now.picked = null;
        if (e.type === 'pointerup' && target) return place(tile, target, from);
        now.note = '';
        lift(tile);
        // Dropped along the rack: the tile takes that place.
        const slot = [...parts.rack.children].findIndex(item => { const b = item.getBoundingClientRect(); return e.clientX >= b.left - 3 && e.clientX <= b.right + 3 && e.clientY > b.top - 50; });
        if (slot >= 0) { now.order.splice(now.order.indexOf(tile.id), 1); now.order.splice(slot, 0, tile.id); }
        paint({ from });
      };
      for (const [type, run] of [['pointermove', move], ['pointerup', up], ['pointercancel', up]]) window.addEventListener(type, run);
    });
  }
  function spotUnder(x, y, tile) {
    const one = parts.cells.get('A1').getBoundingClientRect(), end = parts.cells.get('O15').getBoundingClientRect();
    if (x < one.left - 8 || y < one.top - 8 || x > end.right + 8 || y > end.bottom + 8) return null;
    const col = Math.max(0, Math.min(14, Math.floor((x - one.left) / (end.right - one.left) * 15))), row = Math.max(0, Math.min(14, Math.floor((y - one.top) / (end.bottom - one.top) * 15)));
    const coord = P.at(row, col);
    return free(coord) || tile.coord === coord ? coord : null;
  }
  document.addEventListener('keydown', event => {
    if (!now || event.ctrlKey || event.metaKey || event.altKey || document.querySelector('.pick-sheet:not(.closing)')) return;
    if (event.key === 'Escape') { event.preventDefault(); return now.cursor ? (now.cursor = null, paint()) : close(); }
    if (now.result || now.swapping || now.checking) return;
    if (event.key === 'Enter' && !event.target.closest?.('button')) { event.preventDefault(); return attempt() && submit(); }
    if (!now.cursor) return;
    const { coord, down } = now.cursor, [row, col] = P.spot(coord), arrows = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[event.key];
    if (arrows) {
      event.preventDefault();
      let [r, c] = [row + arrows[0], col + arrows[1]];
      while (r >= 0 && c >= 0 && r < 15 && c < 15 && !free(P.at(r, c))) { r += arrows[0]; c += arrows[1]; }
      if (r >= 0 && c >= 0 && r < 15 && c < 15) now.cursor = { coord: P.at(r, c), down: event.key === 'ArrowDown' || event.key === 'ArrowUp' ? true : false };
      return paint();
    }
    if (event.key === ' ') { event.preventDefault(); now.cursor = { coord, down: !down }; return paint(); }
    if (event.key === 'Backspace') {
      event.preventDefault();
      const last = placed().map(tile => [tile, ...P.spot(tile.coord)]).filter(([, r, c]) => down ? c === col && r < row : r === row && c < col).sort((a, b) => b[1] - a[1] || b[2] - a[2])[0];
      if (last) { now.cursor = { coord: last[0].coord, down }; lift(last[0]); paint(); }
      return;
    }
    if (!/^[a-z]$/i.test(event.key)) return;
    const letter = event.key.toUpperCase(), loose = now.order.map(id => now.tiles[id]).filter(tile => !tile.coord), tile = loose.find(item => item.letter === letter) || loose.find(item => item.letter === '?');
    if (!tile) return;
    event.preventDefault();
    if (tile.letter === '?') tile.as = letter;
    place(tile, coord);
  });

  /* ---------- Checking a play ---------- */
  function submit() {
    const play = attempt();
    if (play) void check({ word: play.word, position: play.position, score: play.score, key: play.key, swap: false }, play.words);
  }
  function submitSwap() {
    const letters = [...now.swapping].map(id => now.tiles[id].letter).join('');
    void check({ word: letters, position: '', score: 0, key: P.swapKey(letters), swap: true }, []);
  }
  async function check(play, words) {
    const known = option(play.key), turn = now;
    if (known) return grade(known);
    const stop = turn.checking = new AbortController();
    turn.checked = 0;
    paint({ glide: false });
    try {
      const found = await valueOf(turn.puzzle, play, words, stop.signal, done => {
        turn.checked = done;
        if (now === turn) parts.keys.querySelector('.pz-checking')?.style.setProperty('--checked', done);
      });
      if (now !== turn) return;
      turn.checking = null;
      const saved = mark(turn.puzzle);
      if (saved.seed !== turn.puzzle.seed) { saved.seed = turn.puzzle.seed; saved.more = []; }
      saved.more = [...(saved.more || []), found];
      P.rate(turn.puzzle, [...turn.puzzle.options, found]);
      grade(found);
    } catch (error) {
      if (now !== turn) return;
      turn.checking = null;
      turn.note = error.words ? error.words.join(', ') + (error.words.length > 1 ? ' aren’t words' : ' isn’t a word') : 'That couldn’t be checked. Try again.';
      paint({ glide: false });
      if (!still()) parts.beat.animate([0, -6, 6, -4, 4, 0].map(x => ({ transform: 'translateX(' + x + 'px)' })), { duration: 320 });
    }
  }
  // The engine's word list, asked one word at a time: with all but its last letter on a board, can that letter end it?
  const words = new Map();
  async function isWord(word, ask) {
    if (!words.has(word)) {
      const gridJson = JSON.stringify(Array.from({ length: 15 }, (_, row) => (row === 7 ? word.slice(0, -1) : '').padEnd(15, '.')));
      const result = await ask('kibitz', { gridJson, rack: word.at(-1), playerScore: 0, opponentScore: 0, numMoves: 1000 });
      if (result.error) throw new Error(result.error);
      const grid = JSON.parse(gridJson), key = P.at(7, word.length - 1) + word.at(-1);
      words.set(word, result.moves.some(move => move.action === 'place' && P.optionOf(move, grid)?.key === key));
    }
    return words.get(word);
  }
  // A play the review did not simulate: first whether it is legal, then its win chance on the review's own draws.
  async function valueOf(puzzle, play, formed, signal, progress) {
    const ask = (type, payload) => workerRequest(type, payload, { signal, priority: ANALYSIS_PRIORITY.view + ++viewRequestSequence });
    const wrong = [];
    for (const word of new Set(formed.map(item => item.toUpperCase()))) if (!await isWord(word, ask)) wrong.push(word);
    if (wrong.length) throw Object.assign(new Error('Not a word'), { words: wrong });
    const position = { gridJson: JSON.stringify(puzzle.grid), rack: puzzle.rack, playerScore: puzzle.me, opponentScore: puzzle.opp, bagCount: puzzle.bag, finalTurnsRemaining: 0 };
    const down = /^[A-O]/.test(play.position), [, col, row] = /([A-O])(\d+)/.exec(down ? play.position : play.position.replace(/(\d+)(.)/, '$2$1')) || [];
    const { selected: move } = await ask('evaluateMove', { ...position, customMove: play.swap ? { action: 'exchange', tiles: play.word } : { action: 'place', word: play.word, square: col + row, direction: down ? 'down' : 'across' } });
    const starts = [];
    for (let from = 0; from < puzzle.iterations; from += 16) starts.push(from);
    let wins = 0, done = 0;
    await Promise.all(starts.map(async from => {
      const end = Math.min(puzzle.iterations, from + 16);
      for (let offset = from; offset < end;) {
        const batch = await ask('simulateReviewBatch', { ...position, candidates: [move], seed: puzzle.seed, offset, count: end - offset });
        const [value] = batch.moves;
        wins += value.shortTrials ? value.shortTrials.reduce((sum, trial) => sum + trial[0], 0) : value.winSum ?? value.win * batch.completed;
        offset += batch.completed;
        done += batch.completed;
        progress(done / puzzle.iterations);
      }
    }));
    return P.optionOf({ ...move, staticEquity: move.equity, win: wins / puzzle.iterations }, puzzle.grid);
  }
  function grade(found) {
    const { puzzle } = now, saved = mark(puzzle), loss = puzzle.best.win - found.win, top = loss < .05, solved = loss < 2;
    saved.tries++;
    if (solved) { if (!saved.solved && !saved.shown) { saved.solved = true; saved.solvedOn = saved.tries; } saved.win = Math.max(saved.win || 0, found.win); }
    if (top) saved.best = true;
    keep();
    now.result = { option: found, loss, top, solved, look: lookOf(loss) };
    now.cursor = null; now.swapping = null;
    paint({ glide: false });
    if (top && !still()) burst();
  }
  function burst() {
    const tiles = [...parts.grid.querySelectorAll('.pz-loose')];
    tiles.forEach((node, index) => node.animate([{ transform: 'none' }, { transform: 'translateY(-38%) scale(1.14)' }, { transform: 'none' }], { duration: 420, delay: 70 * index, easing: 'ease-out' }));
  }
  function lookOf(loss) { return 'grade-final grade-' + P.gradeOf(loss) + (loss < .05 ? ' grade-top' : ''); }
  const NAMES = { best: 'Excellent', inaccuracy: 'Inaccuracy', mistake: 'Mistake', blunder: 'Blunder' };
  const gradeChip = (loss, top) => makeElement('span', 'chart-pick-grade grade-' + P.gradeOf(loss) + ' grade-final' + (top ? ' grade-top' : ''), top ? 'Best' : NAMES[P.gradeOf(loss)]);
  function makeStrip() {
    const { puzzle, result } = now, open = mark(puzzle).best || mark(puzzle).shown, mine = result.option;
    const low = Math.min(puzzle.played.win, mine.win), span = Math.max(8, puzzle.best.win - low), from = Math.max(0, low - span * .08), to = puzzle.best.win + span * .06;
    const x = win => (win - from) / (to - from) * 100;
    const strip = makeElement('div', 'pz-strip'), line = makeElement('div', 'pz-line');
    for (const item of puzzle.options) if (item.win >= from) { const dot = makeElement('i', 'pz-dot'); dot.style.left = x(item.win) + '%'; line.append(dot); }
    const point = (win, className, label, above) => {
      const node = makeElement('span', 'pz-point ' + className), text = makeElement('span', 'pz-label' + (above ? ' pz-above' : ''));
      node.style.left = x(win) + '%';
      text.append(makeElement('small', '', label), makeElement('b', '', pct(win)));
      text.style.setProperty('--shift', -Math.max(0, Math.min(100, x(win))) + '%');
      node.append(text);
      line.append(node);
    };
    point(puzzle.played.win, 'pz-was grade-' + P.gradeOf(puzzle.loss), 'In game', false);
    if (!result.top) point(puzzle.best.win, 'pz-top' + (open ? ' grade-top' : ' pz-hidden'), 'Best', false);
    if (mine.key !== puzzle.played.key) point(mine.win, 'pz-you ' + result.look, 'You', true);
    strip.append(line);
    strip.setAttribute('role', 'img');
    strip.setAttribute('aria-label', 'Win chance: in the game ' + pct(puzzle.played.win) + ', yours ' + pct(mine.win) + ', best ' + pct(puzzle.best.win));
    return strip;
  }
  function makeOptions() {
    const { puzzle, result } = now, list = makeElement('div', 'pz-options');
    const rows = puzzle.options.slice(0, 8);
    for (const extra of [puzzle.played, result.option]) if (!rows.includes(extra)) rows.push(extra);
    for (const item of rows) {
      const loss = puzzle.best.win - item.win, row = button('pz-option', null, () => { now.looking = item; paint({ glide: false }); }), name = makeElement('span', 'pz-option-name');
      row.setAttribute('aria-pressed', String(now.looking === item));
      name.append(wordNode(item), makeElement('small', '', [item.position, item === puzzle.played && 'in game', item === result.option && 'you'].filter(Boolean).join(' · ')));
      row.append(makeElement('span', 'pz-rank grade-' + P.gradeOf(loss) + (loss < .05 ? ' grade-top' : ''), puzzle.options.indexOf(item) + 1), name,
        makeElement('span', 'pz-num', item.swap ? '–' : item.score), leaveNode(item.leave, item.keep), makeElement('span', 'pz-num', pct(item.win)));
      list.append(row);
    }
    const head = makeElement('div', 'pz-option pz-option-head');
    head.append(makeElement('span'), makeElement('span', '', 'Play'), makeElement('span', 'pz-num', 'Pts'), makeElement('span', 'pz-keep', 'Keep'), makeElement('span', 'pz-num', 'Win'));
    const wrap = makeElement('div', 'pz-table');
    wrap.append(head, list);
    return wrap;
  }
  function leaveNode(leave, worth) {
    const node = makeElement('span', 'pz-keep');
    node.append(makeElement('b', '', leave || '–'), makeElement('small', '', leave ? signed(worth) : ''));
    return node;
  }
  function paintResult() {
    const { puzzle, result } = now, saved = mark(puzzle), open = saved.best || saved.shown, better = puzzle.options.filter(item => item.win > result.option.win + .05).length;
    const old = parts.result.querySelector('.pz-options')?.scrollTop || 0;
    const head = makeElement('div', 'pz-result-head'), name = makeElement('span', 'pz-result-name');
    if (result.gave) name.append(makeElement('span', 'pz-answer', 'Answer'), wordNode(puzzle.best), makeElement('small', '', [puzzle.best.position, !puzzle.best.swap && puzzle.best.score + ' pts'].filter(Boolean).join(' · ')));
    else name.append(wordNode(result.option), makeElement('small', '', [result.option.position, !result.option.swap && result.option.score + ' pts'].filter(Boolean).join(' · ')));
    head.append(name, result.gave ? '' : gradeChip(result.loss, result.top));
    const line = makeElement('p', 'pz-verdict');
    if (result.gave) line.textContent = puzzle.good > 1 ? plural(puzzle.good, 'play') + ' within 2 pp of each other' : 'The only play within 2 pp';
    else {
      const gain = result.option.win - puzzle.played.win;
      const change = result.option === puzzle.played ? 'That’s the one from the game' : signed(gain) + ' pp on ' + (puzzle.played.swap ? 'the swap' : puzzle.played.word.toUpperCase());
      line.append(makeElement('b', gain > 0 ? 'pz-gain' : gain < 0 ? 'pz-drop-ink' : '', change), makeElement('span', '', result.top ? saved.solvedOn === 1 && saved.tries === 1 && !saved.hints ? ' · first try' : '' : ' · ' + plural(better, 'better play')));
    }
    const actions = makeElement('div', 'pz-actions'), next = following();
    const again = button('pz-key', 'Try again', () => { now.result = null; now.looking = null; now.note = ''; for (const tile of now.tiles) lift(tile); paint(); });
    const show = button('pz-key', 'Show answer', () => { if (!saved.solved) saved.shown = true; else saved.best = true; keep(); now.result = { ...result, gave: true }; now.looking = puzzle.best; paint({ glide: false }); });
    const game = button('pz-key', 'Open game', () => { const from = game, { game: id, turn } = now.puzzle; leave(); refresh(true); void openGameAtTurn(id, turn, from); });
    const forward = button('pz-play', next ? 'Next' : 'Done', () => next ? swapTo(next) : close());
    if (open) actions.append(game, forward); else if (result.solved) actions.append(again, show, forward); else actions.append(show, again);
    if (!open && !result.solved) again.className = 'pz-play';
    parts.result.replaceChildren(head, line, open ? makeOptions() : makeStrip(), actions);
    const list = parts.result.querySelector('.pz-options');
    if (list) list.scrollTop = old;
  }

  refresh(true);
  // back: the phone's Back button. False when no puzzle is open.
  const back = () => { if (!now) return false; if (document.querySelector('.pick-sheet:not(.closing)')) closeSheet(); else close(); return true; };
  window.CrossplayPuzzlePage = { refresh, leave, back, open, get puzzles() { return puzzles; } };
})();
