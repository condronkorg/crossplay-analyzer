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
    { id: 'holiday', name: 'Holiday', note: 'Snow, pine and candy canes', square: '#1f4f3a', ink: '#fffaf0', tiles: ['#c62f3a', '#fffaf0', '#f0c53c', '#1d6b45'] }
  ];
  const MODES = [['light', 'Light'], ['dark', 'Dark'], ['auto', 'Auto']];
  const root = document.documentElement;
  const params = new URLSearchParams(location.search);
  const stored = key => { try { return localStorage.getItem('crossplay.' + key); } catch (_) { return null; } };
  const store = (key, value) => { try { localStorage.setItem('crossplay.' + key, value); } catch (_) { /* private mode */ } };
  const pick = (key, fallback, valid) => [params.get(key), stored(key)].find(valid) || fallback;
  let skin = pick('skin', 'sage', value => SKINS.some(item => item.id === value));
  let mode = pick('theme', 'light', value => MODES.some(([id]) => id === value));
  // Board tiles: 'graded' (colored by move grade) or 'clean' (plain tiles in the skin's rack color).
  let board = pick('board', 'graded', value => value === 'graded' || value === 'clean');
  const media = window.matchMedia ? matchMedia('(prefers-color-scheme: dark)') : { matches: false };

  function apply() {
    root.dataset.skin = skin;
    root.dataset.theme = mode === 'auto' ? (media.matches ? 'dark' : 'light') : mode;
    root.dataset.board = board;
    document.querySelectorAll('.skin-menu').forEach(sync);
  }

  function sync(menu) {
    menu.querySelectorAll('[data-skin-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.skinChoice === skin)));
    menu.querySelectorAll('[data-theme-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.themeChoice === mode)));
    menu.querySelectorAll('[data-board-choice]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.boardChoice === board)));
  }

  function set(next) {
    if (!SKINS.some(item => item.id === next)) return;
    skin = next;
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

  // The menu's contents: four skins, each with a strip of its grade colors, then Light / Dark / Auto.
  function fillPicker(details) {
    details.classList.add('skin-menu');
    const summary = details.querySelector('summary') || details.appendChild(document.createElement('summary'));
    summary.textContent = '';
    summary.setAttribute('aria-label', 'Colors and dark mode');
    summary.title = 'Colors and dark mode';
    const panel = document.createElement('div');
    panel.className = 'skin-panel';
    const heading = document.createElement('p');
    heading.className = 'skin-heading';
    heading.textContent = 'Look';
    const grid = document.createElement('div');
    grid.className = 'skin-grid';
    for (const item of SKINS) {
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
      button.append(swatch, name, note);
      button.addEventListener('click', () => set(item.id));
      grid.append(button);
    }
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
  document.addEventListener('DOMContentLoaded', () => {
    document.querySelector('.masthead')?.append(makePicker());
  });

  window.CrossplaySkins = { list: SKINS.map(item => item.id), set, setTheme, setBoard, fillPicker, makePicker,
    get skin() { return skin; }, get theme() { return mode; }, get board() { return board; } };
  apply();
})();
