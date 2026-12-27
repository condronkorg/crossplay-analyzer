// Skins: a set of colors (review-skins.css) and a light or dark mode, chosen from the ◐ menu and kept in
// this browser. Runs in <head> so the page never flashes the wrong colors. ?skin=pastel&theme=dark in the
// address previews a look without saving it.
(function () {
  const SKINS = [
    { id: 'sage', name: 'Sage', note: 'The original tool', square: '#eef0e9', ink: '#20332d', tiles: ['#3d8a57', '#d3a92b', '#cf7330', '#c4534f'] },
    { id: 'pastel', name: 'Pastel', note: 'Soft tile tints', square: '#f3eff6', ink: '#2e2a3b', tiles: ['#7fcf9c', '#f3cf63', '#f7a868', '#e46f86'] },
    { id: 'wood', name: 'Wood', note: 'Warm tournament board', square: '#e8dcc4', ink: '#33261a', tiles: ['#4a8c52', '#d4a828', '#cf6f26', '#b23a36'] },
    { id: 'mono', name: 'Mono', note: 'Grays; only grades in color', square: '#ececec', ink: '#141414', tiles: ['#2db36a', '#f0b400', '#f07018', '#b3163c'] },
    { id: 'classic', name: 'Classic', note: 'Maroon and wood, old school', square: '#6e1a28', ink: '#fdf0dc', tiles: ['#4a8c52', '#d4a828', '#cf6f26', '#b23a36'] },
    { id: 'deluxe', name: 'Deluxe', note: 'Walnut, navy and gold', square: '#1f3359', ink: '#f3e7c8', tiles: ['#c99a36', '#3d74c4', '#9ec0e6', '#5a3a22'] },
    { id: 'times', name: 'Times', note: 'Old newsprint and headlines', square: '#f6f1e3', ink: '#191612', tiles: ['#191612', '#7d7465', '#c9c0ad', '#b2312f'] },
    { id: 'holiday', name: 'Holiday', note: 'Snow, pine and candy canes', square: '#1f4f3a', ink: '#fffaf0', tiles: ['#c62f3a', '#fffaf0', '#f0c53c', '#1d6b45'] },
    { id: 'fourth', name: 'Fourth of July', note: 'Bunting and fireworks', square: '#2a4c86', ink: '#fffaf0', tiles: ['#c4283a', '#fffaf0', '#f0c53c', '#6fa3e8'] },
    { id: 'valentine', name: 'Valentine\u2019s', note: 'Chocolates and hearts', square: '#fbe8ea', ink: '#432326', tiles: ['#c9587f', '#7a4a3a', '#f6d0d9', '#fff8ee'] },
    { id: 'stpatrick', name: 'St. Patrick\u2019s', note: 'Emerald, gold and shamrocks', square: '#0a4d33', ink: '#fff9ea', tiles: ['#e0b23e', '#52b96f', '#fbf5e2', '#17664a'] },
    { id: 'halloween', name: 'Halloween', note: 'Pumpkins, bats and cobwebs', square: '#2f1d42', ink: '#fbf5e6', tiles: ['#f08a2c', '#7a4fb0', '#d3d0cb', '#170d22'] },
    { id: 'newyear', name: 'New Year\u2019s', note: 'Black tie and confetti', square: '#22242e', ink: '#fdf6e2', tiles: ['#e8c869', '#fdf6e2', '#b9bcc6', '#2c4a74'] }
  ];
  // Seasonal skins: first and last day as [month, day], both included, by the device's own date. To add one,
  // add its skin above and a row here. Outside its season a skin leaves the menu, and anyone using it goes back
  // to the skin they had before. ?skin= still previews it all year.
  const SEASONS = {
    holiday: { start: [12, 1], end: [12, 31] },
    fourth: { start: [6, 15], end: [7, 15] },
    valentine: { start: [2, 1], end: [2, 14] },
    stpatrick: { start: [3, 10], end: [3, 17] },
    halloween: { start: [10, 1], end: [10, 31] },
    newyear: { start: [12, 31], end: [1, 7] }
  };
  const MODES = [['light', 'Light'], ['dark', 'Dark'], ['auto', 'Auto']];
  const root = document.documentElement;
  const params = new URLSearchParams(location.search);
  const stored = key => { try { return localStorage.getItem('crossplay.' + key); } catch (_) { return null; } };
  const store = (key, value) => { try { localStorage.setItem('crossplay.' + key, value); } catch (_) { /* private mode */ } };
  const known = id => SKINS.some(item => item.id === id);
  // The year the skin's current season began, or 0 outside it. A season may run over New Year.
  function seasonYear(id, now = new Date()) {
    const season = SEASONS[id];
    if (!season) return 0;
    const day = now.getMonth() * 100 + 100 + now.getDate();
    const start = season.start[0] * 100 + season.start[1], end = season.end[0] * 100 + season.end[1];
    if (start <= end) return day >= start && day <= end ? now.getFullYear() : 0;
    return day >= start ? now.getFullYear() : day <= end ? now.getFullYear() - 1 : 0;
  }
  // The loading screen dresses up for New Year in every skin (index.html).
  if (seasonYear('newyear')) root.dataset.occasion = 'newyear';
  const available = id => !SEASONS[id] || seasonYear(id) > 0;
  // A saved seasonal skin whose season is over gives way to the one used before it.
  if (known(stored('skin')) && !available(stored('skin'))) {
    const before = stored('skinBefore');
    store('skin', known(before) && !SEASONS[before] ? before : 'sage');
  }
  // A seasonal skin is new until the menu has been opened, or the skin picked, during this year's season.
  const seen = {};
  const isNew = id => id !== skin && seasonYear(id) > 0 && (seen[id] || stored('seen.' + id)) !== String(seasonYear(id));
  function markSeen(id) {
    if (!seasonYear(id)) return;
    seen[id] = String(seasonYear(id));
    store('seen.' + id, seen[id]);
  }
  const pick = (key, fallback, valid) => [params.get(key), stored(key)].find(valid) || fallback;
  let skin = pick('skin', 'sage', known);
  let mode = pick('theme', 'light', value => MODES.some(([id]) => id === value));
  // Board tiles: 'graded' (colored by move grade) or 'clean' (plain tiles in the skin's rack color).
  let board = pick('board', 'graded', value => value === 'graded' || value === 'clean');
  const media = window.matchMedia ? matchMedia('(prefers-color-scheme: dark)') : { matches: false };

  function apply() {
    root.dataset.skin = skin;
    root.dataset.theme = mode === 'auto' ? (media.matches ? 'dark' : 'light') : mode;
    root.dataset.board = board;
    // The year the New Year's skin welcomes: next year's until the end of December, then this one's.
    const now = new Date();
    root.style.setProperty('--new-year', `"${now.getFullYear() + (now.getMonth() >= 6 ? 1 : 0)}"`);
    // Today's date for the Times skin's dateline.
    root.style.setProperty('--dateline', `"${now.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })}"`);
    document.querySelectorAll('.skin-menu').forEach(sync);
    document.dispatchEvent(new Event('crossplay:skin'));
  }

  function sync(menu) {
    const fresh = SKINS.some(item => isNew(item.id));
    const summary = menu.querySelector('summary');
    menu.classList.toggle('has-new-skin', fresh);
    summary.title = fresh ? 'Colors and dark mode: new look available' : 'Colors and dark mode';
    summary.setAttribute('aria-label', summary.title);
    // Opening the menu clears the dot; the New tags stay until it closes, so they can be read.
    menu.querySelectorAll('.skin-new').forEach(tag => { tag.hidden = !isNew(tag.dataset.skinNew) && (tag.hidden || !menu.open); });
    menu.querySelectorAll('[data-skin-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.skinChoice === skin)));
    menu.querySelectorAll('[data-theme-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.themeChoice === mode)));
    menu.querySelectorAll('[data-board-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.boardChoice === board)));
  }

  function set(next) {
    if (!known(next)) return;
    const saved = stored('skin');
    if (SEASONS[next] && known(saved) && !SEASONS[saved]) store('skinBefore', saved);
    skin = next;
    markSeen(skin);
    store('skin', skin);
    apply();
  }

  function setBoard(next) {
    if (next !== 'graded' && next !== 'clean') return;
    board = next;
    store('board', board);
    apply();
  }

  function setTheme(next) {
    if (!MODES.some(([id]) => id === next)) return;
    mode = next;
    store('theme', mode);
    apply();
  }

  // The skins on offer today, each with a strip of its grade colors.
  function fillGrid(grid) {
    grid.textContent = '';
    for (const item of SKINS) {
      if (!available(item.id) && item.id !== skin) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'skin-choice';
      button.dataset.skinChoice = item.id;
      const swatch = document.createElement('span');
      swatch.className = 'skin-swatch';
      swatch.style.background = item.square;
      swatch.setAttribute('aria-hidden', 'true');
      for (const color of item.tiles) {
        const tile = document.createElement('i');
        tile.style.background = color;
        swatch.append(tile);
      }
      const name = document.createElement('b');
      name.textContent = item.name;
      const note = document.createElement('small');
      note.textContent = item.note;
      if (SEASONS[item.id]) {
        const tag = document.createElement('span');
        tag.className = 'skin-new';
        tag.dataset.skinNew = item.id;
        tag.textContent = 'New';
        tag.hidden = true;
        name.append(' ', tag);
      }
      button.append(swatch, name, note);
      button.addEventListener('click', () => set(item.id));
      grid.append(button);
    }
  }

  // The menu's contents: the skins, then Light / Dark / Auto and the board's tiles.
  function fillPicker(details) {
    details.classList.add('skin-menu');
    const summary = details.querySelector('summary') || details.appendChild(document.createElement('summary'));
    summary.textContent = '';
    const panel = document.createElement('div');
    panel.className = 'skin-panel';
    const heading = document.createElement('p');
    heading.className = 'skin-heading';
    heading.textContent = 'Look';
    const grid = document.createElement('div');
    grid.className = 'skin-grid';
    fillGrid(grid);
    const modes = document.createElement('div');
    modes.className = 'skin-modes';
    modes.setAttribute('role', 'group');
    modes.setAttribute('aria-label', 'Light or dark');
    for (const [id, label] of MODES) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.themeChoice = id;
      button.textContent = label;
      button.addEventListener('click', () => setTheme(id));
      modes.append(button);
    }
    const tiles = document.createElement('div');
    tiles.className = 'skin-modes skin-tiles';
    tiles.setAttribute('role', 'group');
    tiles.setAttribute('aria-label', 'Board tiles');
    for (const [id, label] of [['graded', 'Graded tiles'], ['clean', 'Clean board']]) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.boardChoice = id;
      button.textContent = label;
      button.addEventListener('click', () => setBoard(id));
      tiles.append(button);
    }
    panel.append(heading, grid, modes, tiles);
    details.append(panel);
    details.addEventListener('toggle', () => {
      if (details.open) SKINS.forEach(item => { if (isNew(item.id)) markSeen(item.id); });
      document.querySelectorAll('.skin-menu').forEach(sync);
    });
    sync(details);
    return details;
  }

  function makePicker() {
    return fillPicker(document.createElement('details'));
  }

  // A tap outside an open menu closes it.
  document.addEventListener('pointerdown', event => {
    document.querySelectorAll('.skin-menu[open]').forEach(menu => { if (!menu.contains(event.target)) menu.open = false; });
  });
  if (media.addEventListener) media.addEventListener('change', () => { if (mode === 'auto') apply(); });
  // An app left open overnight can come back on the first day of a season.
  let today = new Date().toDateString();
  document.addEventListener('visibilitychange', () => {
    if (document.hidden || new Date().toDateString() === today) return;
    today = new Date().toDateString();
    document.querySelectorAll('.skin-grid').forEach(fillGrid);
    apply();
  });
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelector('.masthead')?.append(makePicker());
    document.getElementById('entry')?.append(makePicker());  // the sign-in screen covers the header
  });

  window.CrossplaySkins = { list: SKINS.map(item => item.id), set, setTheme, setBoard, fillPicker, makePicker,
    get skin() { return skin; }, get theme() { return mode; }, get board() { return board; } };
  apply();
})();
