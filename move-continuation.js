/* A local hypothetical line. Recorded review positions are never mutated. */
(function(root) {
  'use strict';
  const counts = typeof module !== 'undefined' && module.exports
    ? require('./luck-analysis.js').TILE_COUNTS : root.CrossplayLuck.TILE_COUNTS;

  function removeTiles(pool, tiles) {
    for (const tile of tiles) {
      const index = pool.indexOf(tile);
      if (index < 0) throw new Error('The racks and board contain more ' + tile + ' tiles than the Crossplay set.');
      pool.splice(index, 1);
    }
  }

  function shuffle(tiles, seed) {
    for (let i = tiles.length - 1; i > 0; i--) {
      seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
      const j = Math.floor(seed / 4294967296 * (i + 1));
      [tiles[i], tiles[j]] = [tiles[j], tiles[i]];
    }
    return seed;
  }

  function start(turn, opponentRack, seed) {
    if (!Array.isArray(turn.grid) || turn.grid.length !== 15 ||
        !turn.grid.every(row => typeof row === 'string' && /^[A-Za-z.]{15}$/.test(row)) ||
        !/^[A-Z?]{1,7}$/.test(turn.rack) || !Number.isInteger(turn.bag_count) || turn.bag_count < 0 ||
        (turn.bag_count === 0 && ![1, 2].includes(turn.final_turns_remaining))) {
      throw new Error('This turn is missing a valid board, rack, bag count, or final-turn state.');
    }
    const pool = Object.entries(counts).flatMap(([tile, count]) => Array(count).fill(tile));
    removeTiles(pool, [...turn.grid.join('')].filter(tile => tile !== '.')
      .map(tile => tile === tile.toLowerCase() ? '?' : tile));
    removeTiles(pool, turn.rack);
    const opponentCount = pool.length - turn.bag_count;
    if (opponentCount < 0 || opponentCount > 7) throw new Error('The tile counts do not add up for this turn.');
    if (opponentRack !== null && opponentRack !== undefined) {
      if (!/^[A-Z?]{0,7}$/.test(opponentRack) || opponentRack.length !== opponentCount) {
        throw new Error('The recorded opponent rack does not match the remaining tile count.');
      }
      removeTiles(pool, opponentRack);
    }
    seed = shuffle(pool, seed);
    const sampledOpponent = opponentRack === null || opponentRack === undefined;
    if (sampledOpponent) opponentRack = pool.splice(0, opponentCount).join('');
    return {
      grid: turn.grid.slice(), racks: [turn.rack, opponentRack], bag: pool,
      scores: [Number(turn.mover_score) || 0, Number(turn.other_score) || 0],
      actor: 0, finalTurns: turn.bag_count === 0 ? turn.final_turns_remaining : null,
      finished: false, action: '', seed, sampledOpponent
    };
  }

  function play(position, move) {
    if (position.finished) throw new Error('This line has reached the finish.');
    const next = { ...position, grid: position.grid.slice(), racks: position.racks.slice(),
      scores: position.scores.slice(), bag: position.bag.slice() };
    delete next.moves;
    delete next.analysis;
    const actor = position.actor;
    const rack = [...position.racks[actor]];
    let used = '', action = '';
    if (move.action === 'place') {
      const across = String(move.position).match(/^(1[0-5]|[1-9])([A-O])$/);
      const down = String(move.position).match(/^([A-O])(1[0-5]|[1-9])$/);
      if ((!across && !down) || !/^[A-Za-z.]{1,15}$/.test(move.tiles)) throw new Error('Invalid move position or tiles.');
      let row = Number(across ? across[1] : down[2]) - 1;
      let col = 'ABCDEFGHIJKLMNO'.indexOf(across ? across[2] : down[1]);
      let word = '';
      for (const tile of move.tiles) {
        if (row >= 15 || col >= 15) throw new Error('The move runs off the board.');
        const existing = next.grid[row][col];
        if (existing !== '.') {
          if (tile !== '.' && tile.toUpperCase() !== existing.toUpperCase()) throw new Error('The move conflicts with an existing tile.');
          word += '(' + existing + ')';
        } else {
          if (tile === '.') throw new Error('The move refers to a missing board tile.');
          used += tile === tile.toLowerCase() ? '?' : tile;
          next.grid[row] = next.grid[row].slice(0, col) + tile + next.grid[row].slice(col + 1);
          word += tile;
        }
        if (across) col++; else row++;
      }
      if (!used) throw new Error('The move must place a tile.');
      action = word + ' ' + move.position + ' ' + move.score;
    } else if (move.action === 'exchange') {
      used = String(move.tiles || '');
      if (!/^[A-Z?]{1,7}$/.test(used) || used.length > next.bag.length) throw new Error('The bag must contain at least as many tiles as the exchange.');
      action = 'EXCHANGE ' + used;
    } else if (move.action === 'pass') {
      action = 'PASS';
    } else throw new Error('Unknown move action.');
    if (!Number.isFinite(move.score) || (move.action !== 'place' && move.score !== 0)) throw new Error('Invalid move score.');
    removeTiles(rack, used);
    const drawn = next.bag.splice(0, move.action === 'pass' ? 0 : Math.min(7 - rack.length, next.bag.length));
    next.racks[actor] = rack.join('') + drawn.join('');
    if (move.action === 'exchange') {
      next.bag.push(...used);
      next.seed = shuffle(next.bag, next.seed);
    }
    next.scores[actor] += move.score;
    if (position.bag.length === 0) next.finalTurns--;
    else if (next.bag.length === 0) next.finalTurns = 2;
    next.finished = next.finalTurns === 0;
    next.actor = 1 - actor;
    next.action = action;
    return next;
  }

  async function analyze(position, request, options = {}) {
    const pass = { action: 'pass', position: '', tiles: '', score: 0, leave: '' };
    const actor = position.actor;
    if (!position.racks[actor]) {
      // An empty rack still consumes a Crossplay final turn. Evaluate the
      // forced pass from the next player's perspective, or the final score.
      const next = play(position, pass);
      const win = next.finished
        ? position.scores[actor] === position.scores[1 - actor] ? .5
          : Number(position.scores[actor] > position.scores[1 - actor])
        : 1 - (await analyze(next, request, options)).moves[0].win;
      return { moves: [{ ...pass, win }], forcedPass: true };
    }
    const payload = {
      gridJson: JSON.stringify(position.grid), rack: position.racks[actor],
      playerScore: position.scores[actor], opponentScore: position.scores[1 - actor],
      bagCount: position.bag.length, finalTurnsRemaining: position.finalTurns || 0,
      numMoves: 15, iterations: (typeof module !== 'undefined' && module.exports
        ? require('./bag-emptying-analysis.js') : root.CrossplayBagEmptying).fullIterations(position.bag.length), seed: position.seed,
      played: { action: 'pass', position: '', tiles: '' }
    };
    // Include pass even when it falls outside the static shortlist. This uses
    // the same paired samples and validation as recorded-move win estimates.
    const result = await request('simulateReview', payload, options);
    const review = typeof module !== 'undefined' && module.exports
      ? require('./review-analysis.js') : root.CrossplayReview;
    if (!review.validResult(result, { grid: position.grid, action: 'PASS',
      bag_count: payload.bagCount, final_turns_remaining: payload.finalTurnsRemaining },
      payload.seed, payload.iterations, payload.numMoves)) {
      throw new Error(result?.error || 'Quackle returned incomplete continuation simulations.');
    }
    return { ...result, moves: result.moves.slice().sort((a, b) => b.win - a.win || b.equity - a.equity) };
  }

  class Explorer {
    constructor({ turn, opponentRack, seed, move, names, request, renderBoard }) {
      this.root = document.createElement('section');
      this.root.className = 'continuation-panel';
      this.root.setAttribute('aria-label', 'Hypothetical continuation');
      this.root.tabIndex = -1;
      this.names = names;
      this.request = request;
      this.renderBoard = renderBoard;
      this.controller = new AbortController();
      this.history = [];
      this.sequence = 0;
      try {
        this.history = [play(start(turn, opponentRack, seed), move)];
        this.load();
      } catch (error) {
        this.error = error.message;
        this.render();
      }
    }

    dispose() {
      this.sequence++;
      this.controller.abort();
      this.root.remove();
    }

    async load() {
      const sequence = ++this.sequence;
      const position = this.history.at(-1);
      this.error = null;
      this.busy = !position.finished;
      this.render();
      if (position.finished) return;
      try {
        if (!position.moves) {
          const result = await analyze(position, this.request, { signal: this.controller.signal });
          if (sequence !== this.sequence) return;
          position.analysis = result;
          position.moves = result.moves;
        }
      } catch (error) {
        if (sequence !== this.sequence || this.controller.signal.aborted) return;
        this.error = error.message;
      }
      if (sequence !== this.sequence) return;
      this.busy = false;
      this.render();
    }

    advance(move) {
      try {
        this.history.push(play(this.history.at(-1), move));
        this.load();
        this.root.scrollIntoView({ block: 'start', behavior: 'instant' });
      } catch (error) {
        this.error = error.message;
        this.render();
      }
    }

    render() {
      const add = (parent, tag, text, className = '') => {
        const node = document.createElement(tag);
        node.textContent = text;
        node.className = className;
        parent.append(node);
        return node;
      };
      const button = (parent, text, click) => {
        const node = add(parent, 'button', text);
        node.type = 'button';
        node.addEventListener('click', click);
        return node;
      };
      const focused = this.root.contains(document.activeElement);
      this.root.replaceChildren();
      if (focused) this.root.focus({ preventScroll: true });
      add(this.root, 'h3', 'Explore this line');
      const position = this.history.at(-1);
      if (!position) {
        add(this.root, 'p', this.error, 'analysis-status').setAttribute('role', 'status');
        return;
      }
      const controls = add(this.root, 'div', '', 'continuation-controls');
      const back = button(controls, '← Undo reply', () => { this.history.pop(); this.load(); });
      back.disabled = this.history.length < 2 || this.busy;
      if (!position.finished && !this.busy && position.moves?.length) {
        button(controls, 'Play best reply →', () => this.advance(position.moves[0]));
      }
      const scores = this.names.map((name, index) => name + ': ' + position.scores[index]).join(' · ');
      add(this.root, 'p', 'After ' + this.history.length + ' hypothetical ' + (this.history.length === 1 ? 'move' : 'moves') + ' · ' + scores);
      add(this.root, 'p', 'Last move: ' + position.action + ' · Bag: ' + position.bag.length +
        (position.finalTurns !== null ? ' · Final turns left: ' + position.finalTurns : ''), 'analysis-note');
      this.root.append(this.renderBoard(position.grid, position.action));
      add(this.root, 'p', this.names.map((name, index) => name + ' rack: ' + (position.racks[index] || '(empty)')).join(' · '), 'continuation-racks');
      const status = add(this.root, 'p', this.error || (position.finished ? 'Line complete · ' + scores
        : this.busy ? 'Simulating reply win chances…' : this.names[position.actor] + ' to move.'), 'analysis-status');
      status.setAttribute('role', 'status');
      if (this.error) button(this.root, 'Retry replies', () => this.load());
      if (position.finished || this.busy || this.error) return;
      const searched = position.analysis.searchedCandidateCount ?? position.analysis.candidateCount ?? position.moves.length;
      add(this.root, 'p', position.analysis.forcedPass ? 'Pass only'
        : position.analysis.iterationsCompleted + ' samples · ' + searched + ' moves', 'analysis-counts');
      const table = add(this.root, 'table', '', 'moves-table continuation-moves');
      const header = table.createTHead().insertRow();
      for (const label of ['Reply', 'Score', 'Leave', 'Win % (' + this.names[position.actor] + ')', 'Static equity']) add(header, 'th', label);
      const body = table.createTBody();
      for (const move of position.moves) {
        const row = body.insertRow();
        const play = move.action === 'pass' ? 'Pass' : move.action === 'exchange' ? 'Exchange ' + move.tiles : move.position + ' ' + move.tiles;
        const cell = row.insertCell();
        button(cell, play, () => this.advance(move)).className = 'move-preview-button';
        for (const value of [move.score, move.leave || '', (move.win * 100).toFixed(1) + '%',
          Number.isFinite(move.staticEquity) ? move.staticEquity.toFixed(1) : '—']) add(row, 'td', value);
      }
    }
  }

  // The next play after a reply, over many possible draws. The reply line is certain (both racks are known in a
  // review), but the tiles drawn after a different play are not, so each sample deals the unseen tiles again.
  // Draws from..from+draws-1 come back, so more can be asked for later. With exact they are taken from every
  // possible draw, each once, instead of at random.
  // kibitz is one quick move generation: (gridJson, rack, playerScore, opponentScore, count) -> { moves }.
  function sampleFollowUps({ turn, opponentRack, moves, draws, seed, from = 0, exact = false }, kibitz) {
    const samples = [], known = new Map();
    const every = exact ? everyDraw(start(turn, opponentRack, seed), moves[0], seed) : null;
    for (let i = from; i < (every ? Math.min(every.length, from + draws) : from + draws); i++) {
      let position = start(turn, opponentRack, every ? seed : (Math.imul(i, 2654435761) + seed) >>> 0);
      if (every) position.bag = every[i];
      for (const move of moves) position = play(position, move);
      if (position.finished) return { finished: true, certain: true, samples: [] };
      // Nothing left to draw from by the time the next play comes round: every sample is the same.
      const rack = position.racks[position.actor];
      const last = position.finalTurns === 1;
      const key = [...rack].sort().join('');
      const result = known.get(key) || (rack ? kibitz(JSON.stringify(position.grid), rack, position.scores[position.actor],
        position.scores[1 - position.actor], last ? 60 : 12) : { moves: [] });
      if (result.error) throw new Error(result.error);
      known.set(key, result);
      const plays = (result.moves || []).filter(move => move.action === 'place');
      // The last turn of the game is only about points.
      if (last) plays.sort((a, b) => b.score - a.score);
      const best = plays[0];
      samples.push({ rack, move: best ? { action: 'place', position: best.position, tiles: best.tiles, score: best.score, equity: best.equity }
        : { action: 'pass', position: '', tiles: '', score: 0 } });
    }
    return { finished: false, certain: sameRack(samples), samples };
  }
  const sameRack = samples => new Set(samples.map(sample => [...sample.rack].sort().join(''))).size === 1;

  // How many different draws of some tiles a bag allows, counting no further than the limit.
  function countDraws(bag, tiles, limit) {
    let count = 1;
    for (let i = 1; i <= Math.min(tiles, bag - tiles); i++) {
      count = count * (bag - i + 1) / i;
      if (count > limit) return Infinity;
    }
    return count;
  }

  // The bag dealt every possible way to the player of this move: one bag per draw with the drawn tiles in front,
  // in a mixed order so that the first few are a fair sample.
  function everyDraw(position, move, seed) {
    const bag = position.bag, size = drawSize(position.grid, position.racks[0], bag.length, move), picks = [];
    const pick = (chosen, next) => {
      if (chosen.length === size) { picks.push(chosen); return; }
      for (let i = next; i <= bag.length - (size - chosen.length); i++) pick([...chosen, i], i + 1);
    };
    pick([], 0);
    shuffle(picks, seed);
    return picks.map(chosen => [...chosen.map(i => bag[i]), ...bag.filter((_, i) => !chosen.includes(i))]);
  }
  function drawSize(grid, rack, bag, move) {
    const used = move.action === 'place' ? placedSquares(grid, move).length : move.action === 'exchange' ? move.tiles.length : 0;
    return used ? Math.min(7 - rack.length + used, bag) : 0;
  }

  // The squares a play fills, as [row, col, tile].
  function placedSquares(grid, move) {
    const across = String(move?.position).match(/^(1[0-5]|[1-9])([A-O])$/);
    const down = String(move?.position).match(/^([A-O])(1[0-5]|[1-9])$/);
    if (!across && !down) return [];
    let row = Number(across ? across[1] : down[2]) - 1, col = 'ABCDEFGHIJKLMNO'.indexOf(across ? across[2] : down[1]);
    const squares = [];
    for (const tile of move.tiles) {
      if (tile !== '.' && grid[row]?.[col] === '.') squares.push([row, col, tile]);
      if (across) col++; else row++;
    }
    return squares;
  }

  // One alternative played out on the review board: the play itself, the other player's best replies from the
  // tiles they really held, then the next play over many possible draws. The page draws it; this keeps its state.
  const keyOf = move => [move.action, move.position, move.tiles].join(':');
  const playKey = sample => sample.word + sample.move.position;
  // The heat map shows after 40 draws and sharpens twice: 1,000 draws put every square within about 2 points.
  const DRAW_STAGES = [40, 200, 1000], MOST_DRAWS = DRAW_STAGES.at(-1);
  const NEXT_SAMPLES = 64, CARDS = 8;
  class Line {
    constructor({ turn, turnIndex, move, opponentRack, seed, request, wordOf, onChange, held = () => false, settled = async () => {}, sort = 'likely' }) {
      Object.assign(this, { turn, turnIndex, move, opponentRack, seed, request, wordOf, onChange, held, settled, sort });
      this.controller = new AbortController();
      this.work = new AbortController();  // for the reply on the board; put down when another one is picked
      this.replies = [];
      this.replyAt = null;    // the reply shown on the board
      this.sampleAt = null;   // the example draw shown on the board
      this.square = null;     // the heat map square the next plays are narrowed to
      this.final = false;     // the replies have their full samples
      this.error = null;
      this.base = play(start(turn, opponentRack, seed), move);
      this.kept = [...this.base.racks[0]];
      const drawn = Math.max(0, this.kept.length - (turn.rack.length - this.used(turn.grid, move)));
      this.unknown = this.base.bag.length || drawn < turn.bag_count ? drawn : 0;
      this.kept.splice(this.kept.length - drawn, this.unknown);
      this.loadReplies();
    }
    get dead() { return this.controller.signal.aborted; }
    dispose() { this.controller.abort(); this.work.abort(); }
    used(grid, move) { return move.action === 'place' ? placedSquares(grid, move).length : move.action === 'exchange' ? move.tiles.length : 0; }
    get reply() { return this.replyAt === null ? null : this.replies[this.replyAt]; }
    get sample() { return this.sampleAt === null ? null : this.reply?.next?.samples[this.sampleAt] || null; }

    async loadReplies() {
      const base = this.base, rack = base.racks[1];
      if (base.finished) { this.final = true; return; }
      if (!rack) { this.setReplies([{ action: 'pass', position: '', tiles: '', score: 0 }]); this.final = true; return; }
      const payload = { gridJson: JSON.stringify(base.grid), rack, playerScore: base.scores[1], opponentScore: base.scores[0] };
      try {
        // The static list comes at once, then win chances from a quick simulation, then a steadier one.
        const quick = await this.request('kibitz', { ...payload, numMoves: 12 }, { signal: this.controller.signal });
        if (this.dead) return;
        if (quick.error) throw new Error(quick.error);
        this.setReplies(quick.moves.filter(move => move.action === 'place'));
        const simulate = async (iterations, numMoves, played = { action: 'pass', position: '', tiles: '' }) => {
          const result = await this.request('simulateReview', { ...payload, bagCount: base.bag.length,
            finalTurnsRemaining: base.finalTurns || 0, numMoves, iterations, seed: base.seed, played }, { signal: this.controller.signal });
          if (result.error) throw new Error(result.error);
          return result.moves;
        };
        const byWin = moves => moves.slice().sort((a, b) => b.win - a.win || b.equity - a.equity);
        const early = byWin(await simulate(24, 8));
        if (this.dead) return;
        this.setReplies(early);
        // A request that has started can't be stopped, so the long pass goes one move at a time: whatever someone
        // taps next waits for one of them at most. Late in the game the engine pool already splits the work itself.
        const steady = base.bag.length <= 21 ? await simulate(64, 8) : await Promise.all(early.slice(0, 6).map(async move => {
          const { action, position, tiles } = move;
          return { ...move, ...(await simulate(64, 1, { action, position, tiles })).find(made => keyOf(made) === keyOf(move)) };
        }));
        if (this.dead) return;
        this.final = true;
        this.setReplies(byWin(steady));
      } catch (error) {
        if (this.dead) return;
        this.error = error.message;
        this.onChange();
      }
    }

    // Four different words at most. Once a reply is on the board the list keeps its order and only its numbers change.
    setReplies(moves) {
      const seen = new Set(), list = [];
      for (const move of moves) {
        const word = this.wordOf(this.base.grid, move);
        if (seen.has(word) || list.length >= 4) continue;
        seen.add(word);
        const old = this.replies.find(reply => keyOf(reply.move) === keyOf(move));
        list.push(Object.assign(old || { move, word }, { win: Number.isFinite(move.win) ? move.win : null }));
      }
      if (this.replyAt === null) this.replies = list;
      else for (const reply of this.replies) {
        const update = moves.find(move => keyOf(move) === keyOf(reply.move));
        if (Number.isFinite(update?.win)) reply.win = update.win;
      }
      this.onChange();
    }

    pickReply(index) {
      this.work.abort();
      this.work = new AbortController();
      this.replyAt = index;
      this.sampleAt = this.square = null;
      const reply = this.reply;
      if (!reply) return;
      reply.position ||= play(this.base, reply.move);
      if (reply.position.finished) { reply.next = { finished: true, certain: true, samples: [] }; return; }
      this.loadPlays(reply);
    }

    // A first look at the next play comes quickly, then the numbers sharpen in a couple of steps. When there are
    // few enough possible draws, each is tried once and the numbers are exact. Picking another reply stops this
    // one where it is; it goes on from there when it is picked again.
    async loadPlays(reply) {
      const { grid, rack, bag_count, final_turns_remaining, mover_score, other_score } = this.turn, { signal } = this.work;
      const possible = countDraws(bag_count, drawSize(grid, rack, bag_count, this.move), MOST_DRAWS);
      const exact = possible <= MOST_DRAWS, total = Math.min(possible, MOST_DRAWS);
      const found = reply.found ||= [];
      const stage = () => Math.min(total, DRAW_STAGES.find(draws => draws > found.length));
      if (found.length && reply.next?.samples.length !== found.length) this.setPlays(reply, exact, found.length >= total);
      try {
        while (found.length < total) {
          const goal = stage();
          const batch = await this.request('sampleFollowUps', { turn: { grid, rack, bag_count, final_turns_remaining, mover_score, other_score },
            opponentRack: this.base.racks[1], moves: [this.move, reply.move].map(({ action, position, tiles, score }) => ({ action, position, tiles, score })),
            from: found.length, draws: Math.min(100, goal - found.length), exact, seed: this.seed }, { signal });
          if (signal.aborted) return;
          if (batch.error) throw new Error(batch.error);
          for (const sample of batch.samples) {
            sample.word = this.wordOf(reply.position.grid, sample.move);
            sample.squares = placedSquares(reply.position.grid, sample.move).map(([row, col]) => row + ',' + col);
          }
          found.push(...batch.samples);
          if (found.length < goal) continue;
          // The page says when a change won't get in the way of what someone is doing.
          if (reply.next) await this.settled();
          if (signal.aborted) return;
          this.setPlays(reply, exact, found.length >= total);
        }
      } catch (error) {
        if (signal.aborted) return;
        // The first draws are still good without the rest.
        if (reply.next) { reply.next.complete = true; this.onChange(); }
        else { reply.error = error.message; this.onChange('heat'); }
      }
      this.loadWins(reply);
    }

    // Win chances for the plays on the cards, for whoever makes the play and from what they could see. Each is
    // simulated with a typical draw that leads to it, two at a time and the cards on screen first. Values appear
    // as they come; the cards sort once they all have one. A newer call takes over from this one.
    async loadWins(reply) {
      const { signal } = this.work, run = this.winRun = {};
      const current = () => !signal.aborted && this.winRun === run;
      if (!reply?.next?.complete || reply.next.finished) return;
      const wins = reply.wins ||= new Map(), started = reply.started ||= new Map(), position = reply.position;
      const simulate = async (item, key) => {
        const { action, position: square, tiles } = item.move;
        let win = NaN;
        try {
          const result = item.rack ? await this.request('simulateReview', { gridJson: JSON.stringify(position.grid), rack: item.rack,
            playerScore: position.scores[position.actor], opponentScore: position.scores[1 - position.actor], bagCount: position.bag.length,
            finalTurnsRemaining: position.finalTurns || 0, numMoves: 1, iterations: NEXT_SAMPLES, seed: position.seed,
            played: { action, position: square, tiles } }, { signal }) : { moves: [] };
          win = result.moves?.find(move => move.action === action && (action !== 'place' || move.position === square && move.tiles === tiles))?.win ?? NaN;
        } catch {
          // Put down before it began: it is asked for again next time. Any other failure shows as a dash.
          if (signal.aborted) { started.delete(key); return; }
        }
        wins.set(key, win);
        if (!this.dead && this.reply === reply) this.onChange('wins');
      };
      for (const sort of [this.sort, this.sort === 'best' ? 'likely' : 'best']) {
        const left = this.plays(sort).filter(item => !wins.has(playKey(item)));
        if (!left.length) continue;
        const lane = async () => {
          while (left.length && current()) {
            const item = left.shift(), key = playKey(item);
            if (!started.has(key)) started.set(key, simulate(item, key));
            await started.get(key);
            if (!wins.has(key)) left.push(item);
          }
        };
        await Promise.all([lane(), lane()]);
        if (!current()) return;
        if (sort !== this.sort) return;
        await this.settled();
        if (!current()) return;
        if (this.sampleAt !== null || this.held()) this.keepOrder(); else reply.order = null;
        this.onChange('refine');
      }
    }

    winOf(item) { return this.reply?.wins?.get(playKey(item)); }
    setSort(sort) { this.sort = sort; if (this.reply) this.reply.order = null; this.loadWins(this.reply); }
    setSquare(square) { this.square = square; this.sampleAt = null; if (this.reply) this.reply.order = null; this.loadWins(this.reply); }
    pickSample(index) { this.keepOrder(); this.sampleAt = index; }
    // Cards someone is using stay in place; only their numbers change.
    keepOrder() { this.reply.order = { square: this.square, sort: this.sort, keys: this.plays().map(playKey) }; }

    setPlays(reply, exact, complete) {
      const before = reply.next, samples = reply.found.slice(), heat = new Map();
      for (const sample of samples) for (const key of sample.squares) heat.set(key, (heat.get(key) || 0) + 1);
      const most = Math.max(1, ...heat.values());
      const next = { finished: false, certain: sameRack(samples), exact: exact && complete, complete, samples,
        heat: new Map([...heat].map(([key, count]) => [key, count / most])), heatBefore: before?.heat || null };
      if (before && this.reply === reply && (this.sampleAt !== null || this.held())) this.keepOrder();
      reply.next = next;
      if (this.reply === reply) this.onChange(before ? 'refine' : 'heat');
    }

    // The next plays on the cards, within the picked square when there is one. Most likely first, where plays that
    // show the same percentage go by win chance; or best first, by win chance alone.
    plays(sort = this.sort) {
      const samples = this.reply?.next?.samples || [], groups = new Map();
      samples.forEach((sample, index) => {
        if (this.square && !sample.squares.includes(this.square)) return;
        const key = playKey(sample), group = groups.get(key);
        if (group) group.push(index);
        else groups.set(key, [index]);
      });
      const equity = index => samples[index].move.equity ?? samples[index].move.score;
      const items = [...groups.values()].map(found => {
        // The same play is worth more or less with what is left on the rack: the middle one stands for it.
        const index = found.slice().sort((a, b) => equity(b) - equity(a) || a - b)[found.length >> 1];
        return { ...samples[index], index, count: found.length, share: Math.round(found.length / samples.length * 100),
          value: found.reduce((sum, at) => sum + equity(at), 0) / found.length };
      });
      const byKey = new Map(items.map(item => [playKey(item), item])), order = this.reply?.order;
      const natural = items.sort((a, b) => (sort === 'best' ? 0 : b.share - a.share) || b.value - a.value || b.count - a.count).slice(0, CARDS);
      if (order && order.square === this.square && order.sort === sort) {
        const kept = order.keys.map(key => byKey.get(key)).filter(Boolean);
        return [...kept, ...natural.filter(item => !kept.includes(item))].slice(0, CARDS);
      }
      const wins = natural.map(item => this.winOf(item));
      // Not sorted by win chance before they all have one, so the cards don't shuffle while the values come in.
      if (!wins.length || !wins.every(win => win !== undefined)) return natural;
      const win = item => this.winOf(item) || 0;
      return natural.sort((a, b) => (sort === 'best' ? 0 : b.share - a.share) || win(b) - win(a) || b.count - a.count);
    }

    redraw() {
      const pool = (this.reply?.next?.samples || []).map((sample, index) => ({ sample, index }))
        .filter(({ sample, index }) => index !== this.sampleAt && (!this.square || sample.squares.includes(this.square)));
      if (pool.length) this.pickSample(pool[Math.floor(Math.random() * pool.length)].index);
    }
  }

  const api = { start, play, analyze, Explorer, Line, playKey, sampleFollowUps, placedSquares };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.MoveContinuation = api;
})(globalThis);
