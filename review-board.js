// Crossplay-style board shared by the review, screenshot and manual pages.
(function(root) {
  const COLUMNS = 'ABCDEFGHIJKLMNO';
  // NYT Crossplay tile values; blanks score zero.
  const TILE_VALUES = Object.freeze({
    A: 1, B: 4, C: 3, D: 2, E: 1, F: 4, G: 4, H: 3, I: 1, J: 10, K: 6, L: 2, M: 3,
    N: 1, O: 1, P: 3, Q: 10, R: 1, S: 1, T: 1, U: 2, V: 6, W: 5, X: 8, Y: 4, Z: 10
  });
  const PREMIUM_COORDS = {
    '3L': 'A1 O1 G2 I2 F5 J5 E6 K6 B7 N7 B9 N9 E10 K10 F11 J11 G14 I14 A15 O15',
    '2L': 'H1 E3 K3 D4 L4 C5 M5 H6 A8 F8 J8 O8 H10 C11 M11 D12 L12 E13 K13 H15',
    '2W': 'B2 N2 H4 D8 L8 H12 B14 N14',
    '3W': 'D1 L1 A4 O4 A12 O12 D15 L15'
  };
  const PREMIUMS = new Map();
  for (const [kind, coords] of Object.entries(PREMIUM_COORDS)) {
    for (const coord of coords.split(' ')) PREMIUMS.set(coord, kind);
  }
  const GRADE_SYMBOLS = { best: '!', inaccuracy: '?!', mistake: '?', blunder: '??' };

  function tileValue(letter) {
    if (!letter || letter === '.') return null;
    return letter === letter.toLowerCase() ? 0 : TILE_VALUES[letter] ?? 0;
  }

  // Which turn placed each tile: a cell belongs to the first turn whose board after
  // the move holds a letter where the board before it was empty.
  function tileOwners(turns) {
    const owners = new Map();
    (turns || []).forEach((turn, index) => {
      const before = turn?.grid;
      const after = turn?.grid_after;
      if (!Array.isArray(before) || !Array.isArray(after)) return;
      for (let row = 0; row < 15; row++) {
        for (let col = 0; col < 15; col++) {
          const was = (before[row] || '')[col] || '.';
          const now = (after[row] || '')[col] || '.';
          const key = row + ',' + col;
          if (was === '.' && now !== '.' && !owners.has(key)) owners.set(key, index);
        }
      }
    });
    return owners;
  }

  // options: grid (15 strings), marked (Set of "row,col"), owners (Map "row,col" -> turn index),
  // turnInfo(index) -> {mine, category, provisional}, selectedTurn, score, animate, onSelect(index)
  function render(options) {
    const doc = root.document;
    const grid = Array.isArray(options.grid) ? options.grid : [];
    const marked = options.marked || new Set();
    const owners = options.owners || new Map();
    const wrap = doc.createElement('div');
    wrap.className = 'board-scroll';
    const board = doc.createElement('div');
    board.className = 'board cp-board' + (options.animate ? ' animate' : '') + (options.preview ? ' previewing' : '');
    board.setAttribute('role', 'grid');
    board.setAttribute('aria-label', options.label || 'Game board');
    const corner = doc.createElement('span');
    corner.className = 'cp-coord cp-corner';
    corner.setAttribute('aria-hidden', 'true');
    board.append(corner);
    for (const col of COLUMNS) {
      const label = doc.createElement('span');
      label.className = 'cp-coord';
      label.setAttribute('aria-hidden', 'true');
      label.textContent = col;
      label.style.gridRow = '1';
      label.style.gridColumn = String(COLUMNS.indexOf(col) + 2);
      board.append(label);
    }
    let dropIndex = 0;
    let lastMarked = null;
    for (let row = 0; row < 15; row++) {
      const label = doc.createElement('span');
      label.className = 'cp-coord';
      label.setAttribute('aria-hidden', 'true');
      label.textContent = row + 1;
      label.style.gridRow = String(row + 2);
      label.style.gridColumn = '1';
      board.append(label);
      const line = grid[row] || '';
      for (let col = 0; col < 15; col++) {
        const letter = line[col] || '.';
        const key = row + ',' + col;
        const position = COLUMNS[col] + (row + 1);
        const cell = doc.createElement('div');
        cell.setAttribute('role', 'gridcell');
        cell.dataset.coord = position;
        if (letter !== '.') {
          const blank = letter === letter.toLowerCase();
          cell.className = 'tile' + (blank ? ' blank-tile' : '');
          cell.textContent = letter.toUpperCase();
          cell.dataset.value = tileValue(letter);
          const owner = owners.get(key);
          if (marked.has(key)) {
            cell.classList.add('last-play');
            cell.style.setProperty('--drop-index', dropIndex++);
            lastMarked = { row, col };
          }
          if (owner !== undefined && !(marked.has(key) && options.preview)) {
            const info = options.turnInfo ? options.turnInfo(owner) : null;
            cell.dataset.turnIndex = owner;
            if (info) {
              cell.classList.add(info.mine ? 'tile-mine' : 'tile-theirs');
              if (info.category && GRADE_SYMBOLS[info.category]) {
                cell.classList.add('grade-' + info.category, info.provisional ? 'grade-early' : 'grade-final');
                if (info.top) cell.classList.add('grade-top');
              }
            }
            if (owner === options.selectedTurn) cell.classList.add('selected-play');
            if (options.onSelect) {
              cell.classList.add('selectable');
              cell.tabIndex = -1;
              cell.addEventListener('click', () => options.onSelect(owner));
            }
          } else if (options.preview && marked.has(key)) cell.classList.add('preview-tile');
          cell.setAttribute('aria-label', position + ' ' + (blank ? 'blank as ' : '') + letter.toUpperCase());
        } else {
          const premium = PREMIUMS.get(position);
          cell.className = premium ? 'premium-' + premium.toLowerCase() : 'empty';
          if (marked.has(key)) cell.classList.add('last-play');
          cell.textContent = premium || '';
        }
        cell.style.gridRow = String(row + 2);
        cell.style.gridColumn = String(col + 2);
        board.append(cell);
      }
    }
    if (lastMarked && Number.isFinite(options.score) && !options.preview) {
      const badge = doc.createElement('span');
      // The badge hangs off the play's last tile; on the bottom row or right column it flips inward so
      // it never sticks out of the board.
      badge.className = 'score-badge' + (lastMarked.row === 14 ? ' badge-up' : '') + (lastMarked.col === 14 ? ' badge-left' : '');
      badge.setAttribute('aria-hidden', 'true');
      badge.textContent = options.score;
      badge.style.gridRow = String(lastMarked.row + 2);
      badge.style.gridColumn = String(lastMarked.col + 2);
      badge.style.setProperty('--drop-index', dropIndex);
      board.append(badge);
    }
    wrap.append(board);
    return wrap;
  }

  const api = { COLUMNS, TILE_VALUES, PREMIUMS, GRADE_SYMBOLS, tileValue, tileOwners, render };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.CrossplayBoard = api;
})(typeof window !== 'undefined' ? window : globalThis);
