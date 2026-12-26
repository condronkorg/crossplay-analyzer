/* Turns raw NYT Crossplay games into the reviews the page shows. This is a port of the replay code in
   crossplay_server.py so the phone apps can work without a server; test_app_game_data.py keeps them equal. */
(function (root) {
  'use strict';
  const COLS = 'ABCDEFGHIJKLMNO';
  const TOTAL_TILES = 100;
  const GAME_ID = /^[a-z0-9]{6,32}$/;

  function fail(message, status = 502) { return Object.assign(new Error(message), { status }); }

  function words(action) { return String(action || '').trim().split(/\s+/).filter(Boolean); }

  function parsePlay(action) {
    const parts = words(action);
    if (parts.length !== 3) return null;
    const across = parts[1].match(/^(\d{1,2})([A-O])$/);
    const down = parts[1].match(/^([A-O])(\d{1,2})$/);
    if (!across && !down) return null;
    const row = Number(across ? across[1] : down[2]) - 1;
    const col = COLS.indexOf(across ? across[2] : down[1]);
    const tiles = [];
    let existing = false;
    for (const ch of parts[0]) {
      if (ch === '(') existing = true;
      else if (ch === ')') existing = false;
      else if (/\p{L}/u.test(ch)) tiles.push([ch, existing]);
      else throw fail('Unexpected game data: unknown character in a play');
    }
    if (row < 0 || row >= 15) throw fail('Unexpected game data: a play starts off the board');
    return { row, col, dr: across ? 0 : 1, dc: across ? 1 : 0, tiles };
  }

  function applyPlay(board, { row, col, dr, dc, tiles }) {
    for (let i = 0; i < tiles.length; i++) {
      const [letter, existing] = tiles[i];
      const r = row + dr * i, c = col + dc * i;
      if (r >= 15 || c >= 15) return false;
      if (existing) {
        if (board[r][c].toUpperCase() !== letter.toUpperCase()) return false;
      } else if (board[r][c] !== '.') return false;
      else board[r][c] = letter;
    }
    return true;
  }

  function normalizeRack(tray) {
    return [...(tray || '')].map(ch => '?*_ '.includes(ch) || (ch !== ch.toUpperCase() && ch === ch.toLowerCase()) ? '?' : ch)
      .join('').toUpperCase();
  }

  function playScore(action) {
    const last = words(action).at(-1) || '';
    return /^-*\d+$/.test(last) ? Number(last) : 0;
  }

  const emptyBoard = () => Array.from({ length: 15 }, () => Array(15).fill('.'));
  const rows = board => board.map(row => row.join(''));

  // The API stores plays per player, so try each player as the opener and keep the order that fits the board.
  function turnOrder(game) {
    const players = game.game_data.players;
    for (const first of [0, 1]) {
      const a = players[first], b = players[1 - first];
      const pa = a.plays || [], pb = b.plays || [];
      if (![0, 1].includes(pa.length - pb.length)) continue;
      const order = [];
      pa.forEach((play, i) => {
        order.push([a, play]);
        if (i < pb.length) order.push([b, pb[i]]);
      });
      const board = emptyBoard();
      let placedAny = false;
      const valid = order.every(([, play]) => {
        const placement = parsePlay(play.action);
        if (!placement) return true;
        const { row, col, dr, dc, tiles } = placement;
        if (!placedAny && !tiles.some((_, i) => row + dr * i === 7 && col + dc * i === 7)) return false;
        placedAny = true;
        return applyPlay(board, placement);
      });
      if (valid) return order;
    }
    throw fail('Unexpected game data: could not determine the order of plays');
  }

  function gameTimeline(game, me) {
    const order = turnOrder(game);
    const players = game.game_data.players;
    const rackAt = (id, index) => {
      for (let i = index; i < order.length; i++) if (order[i][0].id === id) return order[i][1].tray;
      return players.find(player => player.id === id).tray;
    };
    const rackOrNull = tray => typeof tray === 'string' ? normalizeRack(tray) : null;
    const board = emptyBoard();
    const scores = new Map(players.map(player => [player.id, 0]));
    return order.map(([player, play], index) => {
      const other = players.find(item => item.id !== player.id).id;
      const rack = normalizeRack(play.tray);
      const opponentRack = rackAt(other, index);
      const onBoard = board.flat().filter(ch => ch !== '.').length;
      const bag = TOTAL_TILES - onBoard - rack.length - normalizeRack(opponentRack).length;
      if (bag < 0) throw fail('Unexpected game data: tile counts do not add up');
      const turn = {
        index, mine: player.id === me, action: play.action, swapped_tiles: play.swapped_tiles ?? null,
        score: playScore(play.action), rack, opponent_rack: rackOrNull(opponentRack),
        rack_after: rackOrNull(rackAt(player.id, index + 1)), grid: rows(board),
        mover_score: scores.get(player.id), other_score: scores.get(other), bag_count: bag,
        final_turns_remaining: bag === 0 ? Math.min(order.length - index, 2) : 0
      };
      const placement = parsePlay(play.action);
      if (placement && !applyPlay(board, placement)) throw fail('Unexpected game data: a play does not fit the board');
      turn.grid_after = rows(board);
      scores.set(player.id, scores.get(player.id) + turn.score);
      return turn;
    });
  }

  function splitPlayers(game, me) {
    const players = game.players || [];
    const mine = players.find(player => player.id === me);
    if (!mine) throw fail('You are not a player in this game', 403);
    return [mine, players.find(player => player.id !== me)];
  }

  function summarize(game, me) {
    const [mine, theirs] = splitPlayers(game, me);
    return {
      id: game.id, status: game.game_status ?? null, opponent: theirs.username || 'Opponent',
      my_score: mine.score ?? null, opponent_score: theirs.score ?? null,
      turn_count: game.turn_count ?? null, timestamp: game.timestamp ?? null
    };
  }

  // Who left a finished game before its end: left is 'me', 'opponent' or 'none', and missing if NYT's data doesn't say.
  // A game played to the end has final_round set for both players. A player who runs out of time or resigns
  // loses, so the other one is the winner. NYT's game_outcome is kept as sent: how it tells the two apart is unknown.
  function earlyExit(game, me) {
    const rounds = (game.game_data?.players || []).map(player => player.final_round);
    if (game.game_status !== 'completed' || rounds.length !== 2 || !rounds.every(value => typeof value === 'boolean')) return {};
    if (rounds.every(Boolean)) return { left: 'none' };
    if (!game.players.some(player => player.id === game.winner)) return {};
    return { left: game.winner === me ? 'opponent' : 'me', ...(typeof game.game_outcome === 'string' ? { outcome: game.game_outcome } : {}) };
  }

  // summarize plus both ratings when the game started, both players' total turn seconds and who left early.
  // Kept with a game in your own list, never in its review, which share links show.
  function listGame(game, me) {
    const [mine, theirs] = splitPlayers(game, me), extra = {};
    for (const [name, player, field] of [['start_elo', mine, 'initial_elo_rating'], ['opponent_elo', theirs, 'initial_elo_rating'],
      ['my_turn_time', mine, 'total_turn_time'], ['opponent_turn_time', theirs, 'total_turn_time']]) {
      if (Number.isFinite(player[field]) && player[field] > 0) extra[name] = player[field];
    }
    return { ...summarize(game, me), ...extra, ...earlyExit(game, me) };
  }

  // NYT's rating and pace for the signed-in player, or null if it sent neither.
  function playerStats(player) {
    const crossplay = (player?.stats || player)?.crossplay, found = {};
    for (const [name, field] of [['elo', 'elo'], ['turn_seconds', 'avg_turn_time'], ['games', 'completed']]) {
      const value = crossplay?.[field];
      if (Number.isFinite(value) && value > 0) found[name] = value;
    }
    return Object.keys(found).length ? found : null;
  }

  // Keep the rating history on the games: NYT only sends the current rating, which belongs to the newest finished game.
  function recordRatings(summaries, saved, stats) {
    const known = new Map(saved.filter(game => game.my_elo != null).map(game => [game.id, game.my_elo]));
    const rated = summaries.map(game => known.has(game.id) ? { ...game, my_elo: known.get(game.id) } : game);
    const newest = [...rated, ...saved].filter(game => game.status === 'completed' && Number.isFinite(game.timestamp))
      .reduce((best, game) => !best || game.timestamp > best.timestamp ? game : best, null);
    return stats?.elo && newest ? rated.map(game => game.id === newest.id ? { ...game, my_elo: stats.elo } : game) : rated;
  }

  function review(game, me) {
    if (game.game_status !== 'completed') throw fail('Only finished games can be reviewed', 403);
    const [mine] = splitPlayers(game, me);
    return { ...summarize(game, me), my_name: mine.username || 'You', turns: gameTimeline(game, me) };
  }

  // Every finished and current Crossplay game in NYT's recent games response.
  function recentGames(data) {
    const incomplete = () => fail('NYT did not return a complete recent games list. Your saved games are unchanged. Try Refresh again.');
    if (!Array.isArray(data?.msgs)) throw incomplete();
    const snapshots = data.msgs.filter(message => message && 'recent-games' in message).map(message => message['recent-games']);
    if (!snapshots.length) throw incomplete();
    const found = [];
    for (const snapshot of snapshots) {
      if (!Array.isArray(snapshot?.games)) throw incomplete();
      for (const game of snapshot.games) {
        if (!game?.game) throw incomplete();
        if (game.game !== 'crossplay') continue;
        if (!GAME_ID.test(game.id || '')) throw incomplete();
        found.push(game);
      }
    }
    return found;
  }

  function hasPlays(game) {
    const players = game?.game_data?.players;
    return Array.isArray(players) && players.length === 2 && players.every(player => Array.isArray(player.plays));
  }

  const api = { GAME_ID, fail, recentGames, hasPlays, summarize, listGame, playerStats, recordRatings, review };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CrosscheckGameData = api;
})(typeof window !== 'undefined' ? window : globalThis);
