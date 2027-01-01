#!/usr/bin/env python3
"""Serve the analyzer and load your finished Crossplay games.

Usage:
    python3 crossplay_server.py [port]      # then open http://localhost:8000
    python3 crossplay_server.py --mock-nyt  # synthetic NYT data for local testing

The server serves the static app and a JSON API that fetches the current
browser user's games from NYT Crossplay. Locally, the NYT-S cookie is kept in
server memory for that browser's session. On Vercel, the page keeps it only in
memory and sends it to the same-origin API with each request.

    GET    /api/crossplay/status               is a cookie configured? (no NYT call)
    GET    /api/crossplay/me                   your NYT games user id and name
    PUT    /api/crossplay/token                save a cookie: {"nyt_s": "..."}
    DELETE /api/crossplay/token                forget the saved cookie
    GET    /api/crossplay/games                your recent games (summary rows)
    GET    /api/crossplay/games/<id>/review    a finished game, turn by turn
    GET    /api/crossplay/shared/<token>       a finished game via its share link

Reviews are only served for completed games, so the tool can't be used to
look at a game while it is still being played. By default the server binds to
127.0.0.1 for local use. The Vercel function accepts same-origin requests for
the deployment URL and configured custom domains. The local server never
serves dotfiles, Python source, or capture files.
"""

import argparse
import base64
import gzip
import http.client
import json
import math
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from http.cookies import CookieError, SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
NYT_BASE = 'https://www.nytimes.com'
DEFAULT_UA = 'Crossplay/7955 CFNetwork Darwin'
COLS = 'ABCDEFGHIJKLMNO'
GAME_ID_RE = re.compile(r'^[a-z0-9]{6,32}$')
HOSTED_GENERATION_RE = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
SHARE_TOKEN_RE = re.compile(r'^[A-Za-z0-9_-]{43}$')
# RFC 6265 cookie-octet characters; NYT-S values can include '^'.
COOKIE_RE = re.compile(r'^[\x21\x23-\x2B\x2D-\x3A\x3C-\x5B\x5D-\x7E]{20,4096}$')
ACROSS_RE = re.compile(r'^(\d{1,2})([A-O])$')
DOWN_RE = re.compile(r'^([A-O])(\d{1,2})$')
LOCAL_HOSTS = {'localhost', '127.0.0.1', '::1'}
SESSION_COOKIE = 'crossplay_session'
SESSION_TTL_SECONDS = 14 * 24 * 60 * 60
MAX_SESSIONS = 256
LIST_CACHE_SECONDS = 15
ANALYSIS_VERSION = 'quackle-crossplay-v2'
HINDSIGHT_POLICY = 'hindsight-state-v1/crossplay-endgame-v3/known-drain-v1'
PRIVATE_BEST_MODEL = 'private-best-state-v1'
PRIVATE_BEST_POLICY = PRIVATE_BEST_MODEL + '/crossplay-endgame-v3/terminal-v1'
DAILY_REFRESH_SECONDS = 24 * 60 * 60
TOTAL_TILES = 100
# The bundled Quackle Crossplay alphabet, including three physical blanks.
TILE_COUNTS = {
    'A': 9, 'B': 2, 'C': 2, 'D': 4, 'E': 12, 'F': 2, 'G': 3, 'H': 3, 'I': 8,
    'J': 1, 'K': 1, 'L': 4, 'M': 2, 'N': 5, 'O': 8, 'P': 2, 'Q': 1, 'R': 6,
    'S': 5, 'T': 6, 'U': 3, 'V': 2, 'W': 2, 'X': 1, 'Y': 2, 'Z': 1, '?': 3,
}
CENTER = (7, 7)


class CrossplayError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


# ── Move notation and game replay ────────────────────────────────────────

def parse_play(action):
    """Parse 'BR(E)AST D10 27' into (row, col, dr, dc, [(letter, existing)]).

    Returns None for moves that place no tiles (swaps and passes). Letters in
    parentheses are already on the board; lowercase letters are blanks.
    '8F' (row first) is across and 'F8' (column first) is down.
    """
    parts = action.split()
    if len(parts) != 3:
        return None
    word, pos = parts[0], parts[1]
    across = ACROSS_RE.match(pos)
    down = DOWN_RE.match(pos)
    if across:
        row, col, dr, dc = int(across.group(1)) - 1, COLS.index(across.group(2)), 0, 1
    elif down:
        row, col, dr, dc = int(down.group(2)) - 1, COLS.index(down.group(1)), 1, 0
    else:
        return None
    tiles, existing = [], False
    for ch in word:
        if ch == '(':
            existing = True
        elif ch == ')':
            existing = False
        elif ch.isalpha():
            tiles.append((ch, existing))
        else:
            raise ValueError(f'Unexpected character {ch!r} in play {action!r}')
    if not 0 <= row < 15 or not 0 <= col < 15:
        raise ValueError(f'Play {action!r} starts off the board')
    return row, col, dr, dc, tiles


def apply_play(board, placement):
    """Place a parsed play on board in place; False if it does not fit."""
    row, col, dr, dc, tiles = placement
    for i, (letter, existing) in enumerate(tiles):
        r, c = row + dr * i, col + dc * i
        if not (0 <= r < 15 and 0 <= c < 15):
            return False
        if existing:
            if board[r][c].upper() != letter.upper():
                return False
        elif board[r][c] != '.':
            return False
        else:
            board[r][c] = letter
    return True


def normalize_rack(tray):
    return ''.join('?' if ch in '?*_ ' or ch.islower() else ch for ch in (tray or '')).upper()


def play_score(action):
    last = action.split()[-1] if action.split() else ''
    return int(last) if last.lstrip('-').isdigit() else 0


def turn_order(game):
    """Interleave both players' plays in the order they happened.

    The API stores plays per player, so try each player as the opener and
    keep the order in which every play fits the board as it stood and the
    first placement covers the center square.
    """
    players = game['game_data']['players']
    for first in (0, 1):
        a, b = players[first], players[1 - first]
        pa, pb = a.get('plays', []), b.get('plays', [])
        if len(pa) - len(pb) not in (0, 1):
            continue
        order = []
        for i in range(len(pa)):
            order.append((a, pa[i]))
            if i < len(pb):
                order.append((b, pb[i]))
        board = [['.'] * 15 for _ in range(15)]
        placed_any, valid = False, True
        for _, play in order:
            placement = parse_play(play['action'])
            if not placement:
                continue
            if not placed_any:
                row, col, dr, dc, tiles = placement
                cells = {(row + dr * i, col + dc * i) for i in range(len(tiles))}
                if CENTER not in cells:
                    valid = False
                    break
            if not apply_play(board, placement):
                valid = False
                break
            placed_any = True
        if valid:
            return order
    raise ValueError('Could not determine the order of plays')


def game_timeline(game, me):
    """Every turn of a game with the exact position the mover faced.

    Each turn carries the board before the move, the mover's rack, both
    scores, the bag count and (with an empty bag) how many final turns
    remained, so it can be handed straight to the Quackle worker.
    """
    order = turn_order(game)
    final_trays = {p['id']: p.get('tray') for p in game['game_data']['players']}

    def rack_at(player_id, index):
        """The rack player_id held at turn index (before any later play)."""
        for j in range(index, len(order)):
            if order[j][0]['id'] == player_id:
                return order[j][1].get('tray')
        return final_trays[player_id]

    board = [['.'] * 15 for _ in range(15)]
    scores = {p['id']: 0 for p in game['game_data']['players']}
    turns = []
    for index, (player, play) in enumerate(order):
        pid = player['id']
        other = next(o for o in scores if o != pid)
        rack = normalize_rack(play.get('tray'))
        on_board = sum(ch != '.' for row in board for ch in row)
        bag = TOTAL_TILES - on_board - len(rack) - len(normalize_rack(rack_at(other, index)))
        if bag < 0:
            raise ValueError('Tile counts do not add up')
        rack_after = rack_at(pid, index + 1)
        opponent_rack = rack_at(other, index)
        turns.append({
            'index': index,
            'mine': pid == me,
            'action': play['action'],
            'swapped_tiles': play.get('swapped_tiles'),
            'score': play_score(play['action']),
            'rack': rack,
            'opponent_rack': normalize_rack(opponent_rack) if isinstance(opponent_rack, str) else None,
            'rack_after': normalize_rack(rack_after) if isinstance(rack_after, str) else None,
            'grid': [''.join(row) for row in board],
            'mover_score': scores[pid],
            'other_score': scores[other],
            'bag_count': bag,
            'final_turns_remaining': min(len(order) - index, 2) if bag == 0 else 0,
        })
        placement = parse_play(play['action'])
        if placement and not apply_play(board, placement):
            raise ValueError(f'Play {play["action"]!r} does not fit the board')
        turns[-1]['grid_after'] = [''.join(row) for row in board]
        scores[pid] += turns[-1]['score']
    return turns


def backfill_review_racks(review):
    """Use the same player's next rack when an older review has no draw data."""
    review = dict(review)
    if not isinstance(review.get('turns'), list):
        return review
    turns = [dict(turn) for turn in review['turns']]
    next_racks = {}
    for turn in reversed(turns):
        mine = turn.get('mine')
        if type(mine) is not bool:
            continue
        if turn.get('rack_after') is None and isinstance(next_racks.get(mine), str):
            turn['rack_after'] = next_racks[mine]
        # Do not skip an unknown next rack and substitute a later draw.
        rack = turn.get('rack')
        next_racks[mine] = normalize_rack(rack) if isinstance(rack, str) else None
    # A hand stays fixed between that player's own refill and next move.
    # Inspect the nearest record only: a later rack can include a later draw.
    for index, turn in enumerate(turns):
        mine = turn.get('mine')
        if type(mine) is not bool:
            continue
        previous = next((item for item in reversed(review['turns'][:index])
                         if type(item.get('mine')) is bool and item['mine'] != mine), None)
        following = next((item for item in review['turns'][index + 1:]
                          if type(item.get('mine')) is bool and item['mine'] != mine), None)
        candidates = [turn.get('opponent_rack')]
        if previous:
            candidates.append(previous.get('rack_after'))
        if following:
            candidates.append(following.get('rack'))
        known = [normalize_rack(value) for value in candidates if isinstance(value, str)]
        turn['opponent_rack'] = (known[0] if known and
                                 all(sorted(value) == sorted(known[0]) for value in known) else None)
    review['turns'] = turns
    return review


def split_players(game, me):
    players = {p['id']: p for p in game.get('players', [])}
    if me not in players:
        raise CrossplayError('You are not a player in this game', 403)
    opponent_id = next(pid for pid in players if pid != me)
    return players[me], players[opponent_id]


def summarize_game(game, me):
    mine, theirs = split_players(game, me)
    return {
        'id': game['id'],
        'status': game.get('game_status'),
        'opponent': theirs.get('username') or 'Opponent',
        'my_score': mine.get('score'),
        'opponent_score': theirs.get('score'),
        'turn_count': game.get('turn_count'),
        'timestamp': game.get('timestamp'),
    }


# Kept with a game in your own list, never in its review, which share links show.
LIST_FIELDS = (('start_elo', 0, 'initial_elo_rating'), ('opponent_elo', 1, 'initial_elo_rating'),
               ('my_turn_time', 0, 'total_turn_time'), ('opponent_turn_time', 1, 'total_turn_time'))


def early_exit(game, me):
    """Who left a finished game before its end: 'me', 'opponent', 'none', or None if NYT's data doesn't say.

    A game played to the end has final_round set for both players. A player who runs out of time or resigns
    loses, so the other one is the winner. NYT's game_outcome is kept as sent: how it tells the two apart is unknown.
    """
    if game.get('game_status') != 'completed':
        return {}
    rounds = [player.get('final_round') for player in (game.get('game_data') or {}).get('players') or []]
    if len(rounds) != 2 or not all(type(value) is bool for value in rounds):
        return {}
    if all(rounds):
        return {'left': 'none'}
    winner = game.get('winner')
    if winner not in [player['id'] for player in game['players']]:
        return {}
    outcome = game.get('game_outcome')
    return {'left': 'opponent' if winner == me else 'me', **({'outcome': outcome} if isinstance(outcome, str) else {})}


def list_game(game, me):
    """summarize_game plus both ratings when the game started, both players' total turn seconds and who left early."""
    players = split_players(game, me)
    extra = {name: players[side].get(field) for name, side, field in LIST_FIELDS}
    return {**summarize_game(game, me), **{name: value for name, value in extra.items()
                                          if type(value) in (int, float) and math.isfinite(value) and value > 0},
            **early_exit(game, me)}


def game_review(game, me):
    """A completed game's summary plus every turn, for the review page."""
    if game.get('game_status') != 'completed':
        raise CrossplayError('Only finished games can be reviewed', 403)
    mine, theirs = split_players(game, me)
    review = summarize_game(game, me)
    review.update({
        'my_name': mine.get('username') or 'You',
        'turns': game_timeline(game, me),
    })
    return review


def player_stats(player):
    """NYT's rating and pace for the signed-in player, or None if it sent neither."""
    stats = player.get('stats') if isinstance(player.get('stats'), dict) else player
    crossplay = stats.get('crossplay')
    if not isinstance(crossplay, dict):
        return None
    found = {}
    for name, field in (('elo', 'elo'), ('turn_seconds', 'avg_turn_time'), ('games', 'completed')):
        value = crossplay.get(field)
        if type(value) in (int, float) and math.isfinite(value) and value > 0:
            found[name] = value
    return found or None


def newest_finished(games):
    finished = [game for game in games if game.get('status') == 'completed'
                and type(game.get('timestamp')) in (int, float)]
    return max(finished, key=lambda game: game['timestamp'], default=None)


def record_ratings(summaries, saved, stats):
    """Keep the rating history on the games: NYT only sends the current rating.

    The current rating belongs to the newest finished game. Ratings noted
    earlier stay with their games.
    """
    known = {str(game.get('id')): game['my_elo'] for game in saved if game.get('my_elo') is not None}
    rated = [{**game, 'my_elo': known[str(game['id'])]} if str(game['id']) in known else game for game in summaries]
    newest = newest_finished([*rated, *saved])
    if stats and 'elo' in stats and newest:
        rated = [{**game, 'my_elo': stats['elo']} if game['id'] == newest['id'] else game for game in rated]
    return rated


def favorite_mark(value):
    """A favorite mark, {'on': bool, 'at': milliseconds}, or None if it isn't one."""
    if not isinstance(value, dict) or type(value.get('on')) is not bool or type(value.get('at')) is not int or value['at'] <= 0:
        return None
    return {'on': value['on'], 'at': value['at']}


def keep_favorites(summaries, saved):
    """NYT knows nothing of favorites, so the marks stay with their games when the list is imported again."""
    marks = {str(game.get('id')): game['favorite'] for game in saved if favorite_mark(game.get('favorite'))}
    return [{**game, 'favorite': marks[str(game['id'])]} if str(game['id']) in marks else game for game in summaries]


# ── NYT client ────────────────────────────────────────────────────────────


class CrossplayClient:
    def __init__(self, nyt_s, user_agent=DEFAULT_UA):
        self.nyt_s = nyt_s
        self.user_agent = user_agent
        self._lock = threading.Lock()
        self._me = None
        self._games = (0.0, None)

    def get(self, path):
        request = urllib.request.Request(NYT_BASE + path, headers={
            'Cookie': f'NYT-S={self.nyt_s}',
            'User-Agent': self.user_agent,
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip',
        })
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                body = response.read()
                if response.headers.get('Content-Encoding') == 'gzip':
                    body = gzip.decompress(body)
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise CrossplayError('NYT rejected the NYT-S cookie; paste a fresh one', 401)
            if e.code == 404:
                raise CrossplayError('Game not found', 404)
            raise CrossplayError(f'NYT returned HTTP {e.code}')
        except urllib.error.URLError as e:
            raise CrossplayError(f'Could not reach NYT: {e.reason}')

    def me(self, fresh=False):
        with self._lock:
            if self._me is None or fresh:
                player = self.get('/svc/games/player').get('player') or {}
                if not player.get('user_id'):
                    raise CrossplayError('NYT did not recognize this cookie; is it from a logged-in session?', 401)
                self._me = {'user_id': player['user_id'], 'username': player.get('username')}
                stats = player_stats(player)
                if stats:
                    self._me['stats'] = stats
            return self._me

    def recent_games(self):
        with self._lock:
            fetched_at, games = self._games
            if games is None or time.time() - fetched_at > LIST_CACHE_SECONDS:
                data = self.get('/svc/games/mp/subscribe/fallback')
                def incomplete():
                    raise CrossplayError('NYT did not return a complete recent games list. Your saved games are unchanged. Try Refresh again.', 502)

                if not isinstance(data, dict) or not isinstance(data.get('msgs'), list):
                    incomplete()
                games, found_snapshot = [], False
                for message in data['msgs']:
                    if not isinstance(message, dict):
                        incomplete()
                    if 'recent-games' not in message:
                        continue
                    snapshot = message['recent-games']
                    if not isinstance(snapshot, dict) or not isinstance(snapshot.get('games'), list):
                        incomplete()
                    found_snapshot = True
                    for game in snapshot['games']:
                        if (not isinstance(game, dict) or not isinstance(game.get('game'), str)
                                or not game['game']):
                            incomplete()
                        if game['game'] == 'crossplay':
                            if not isinstance(game.get('id'), str) or not GAME_ID_RE.fullmatch(game['id']):
                                incomplete()
                            games.append(game)
                if not found_snapshot:
                    incomplete()
                self._games = (time.time(), games)
            return games

    def game(self, game_id):
        # The recent-games response includes the full play history for games
        # it returns. Use that payload when possible; some NYT clients deliver
        # game state through the subscription response rather than a separate
        # GET request.
        for game in self.recent_games():
            game_data = game.get('game_data') or {}
            players = game_data.get('players') or []
            has_play_history = len(players) == 2 and all(
                isinstance(player.get('plays'), list) for player in players
            )
            if str(game.get('id', '')).lower() == game_id and has_play_history:
                return game
        return self.get(f'/svc/games/mp/game/{game_id}')


# ── HTTP server ───────────────────────────────────────────────────────────

class Handler(SimpleHTTPRequestHandler):
    client_factory = CrossplayClient
    sessions = {}
    sessions_lock = threading.Lock()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=HERE, **kwargs)

    def log_message(self, format, *args):
        # Keep request lines but never echo bodies or headers.
        sys.stderr.write('%s - %s\n' % (self.address_string(), format % args))

    def send_json(self, status, payload, headers=None):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def api_route(self):
        parsed = urlsplit(self.path)
        path = parsed.path
        if os.environ.get('VERCEL') and path == '/api/crossplay':
            return parse_qs(parsed.query).get('route', [''])[0].strip('/')
        if not path.startswith('/api/crossplay/'):
            return None
        return path[len('/api/crossplay/'):].strip('/')

    @staticmethod
    def authority_host(authority):
        try:
            return (urlsplit('//' + authority).hostname or '').lower().rstrip('.')
        except ValueError:
            return ''

    def allowed_host(self, host_header):
        host = self.authority_host(host_header)
        configured_hosts = os.environ.get('APP_ALLOWED_HOSTS', '').split(',')
        vercel_hosts = [
            os.environ.get('VERCEL_URL', ''),
            os.environ.get('VERCEL_PROJECT_PRODUCTION_URL', ''),
        ]
        allowed_hosts = {
            self.authority_host(value.strip())
            for value in [*vercel_hosts, *configured_hosts]
            if value.strip()
        }
        return host in LOCAL_HOSTS or bool(host and host in allowed_hosts)

    def same_origin_request(self, method):
        """Accept only this app's host and reject cross-site API mutations."""
        host = (self.headers.get('Host') or '').strip().lower()
        if not self.allowed_host(host):
            return False
        origin = self.headers.get('Origin')
        if origin:
            try:
                parsed_origin = urlsplit(origin)
            except ValueError:
                return False
            if parsed_origin.scheme not in ('http', 'https') or parsed_origin.netloc.lower() != host:
                return False
        elif method in ('PUT', 'POST', 'DELETE'):
            return False
        return True

    @classmethod
    def purge_sessions(cls, now):
        expired = [
            session_id for session_id, session in cls.sessions.items()
            if now > session['expires_at']
        ]
        for session_id in expired:
            del cls.sessions[session_id]

    def session_id_from_cookie(self):
        cookies = SimpleCookie()
        try:
            cookies.load(self.headers.get('Cookie') or '')
        except CookieError:
            return None
        morsel = cookies.get(SESSION_COOKIE)
        return morsel.value if morsel else None

    @staticmethod
    def supabase_config():
        url = (os.environ.get('SUPABASE_URL') or '').rstrip('/')
        publishable_key = os.environ.get('SUPABASE_PUBLISHABLE_KEY') or ''
        secret_key = os.environ.get('SUPABASE_SECRET_KEY') or ''
        if not url or not publishable_key or not secret_key:
            raise CrossplayError('Supabase server configuration is incomplete; set SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, and SUPABASE_SECRET_KEY in Vercel.', 503)
        return url, publishable_key, secret_key

    def current_supabase_user(self, required=True):
        authorization = (self.headers.get('Authorization') or '').strip()
        if not authorization.startswith('Bearer '):
            if required:
                raise CrossplayError('Sign in with Google to access saved games.', 401)
            return None
        url, publishable_key, _ = self.supabase_config()
        access_token = authorization[7:].strip()
        if not access_token:
            if required:
                raise CrossplayError('Your sign-in session is missing. Sign in again.', 401)
            return None
        request = urllib.request.Request(url + '/auth/v1/user', headers={
            'apikey': publishable_key,
            'Authorization': 'Bearer ' + access_token,
            'Accept': 'application/json',
        })
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                user = json.loads(response.read())
        except urllib.error.HTTPError as error:
            if error.code in (401, 403):
                raise CrossplayError('Your Google sign-in expired. Sign in again.', 401)
            raise CrossplayError('Could not verify your Supabase sign-in.', 502)
        except (urllib.error.URLError, ValueError) as error:
            raise CrossplayError('Could not verify your Supabase sign-in.', 502)
        user_id = str(user.get('id') or '')
        if not re.fullmatch(r'[0-9a-fA-F-]{36}', user_id):
            raise CrossplayError('Supabase returned an invalid account.', 502)
        return {'id': user_id, 'email': str(user.get('email') or '')}

    def supabase_data_request(self, method, table, params=None, payload=None, prefer=None):
        url, _, secret_key = self.supabase_config()
        endpoint = url + '/rest/v1/' + table
        if params:
            endpoint += '?' + urlencode(params)
        headers = {
            'apikey': secret_key,
            'Accept': 'application/json',
        }
        data = None
        if payload is not None:
            data = json.dumps(payload, separators=(',', ':')).encode('utf-8')
            headers['Content-Type'] = 'application/json'
        if prefer:
            headers['Prefer'] = prefer
        request = urllib.request.Request(endpoint, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                body = response.read()
                return json.loads(body) if body else None
        except urllib.error.HTTPError as error:
            if error.code == 404:
                raise CrossplayError('Supabase persistence tables are not ready. Apply the migration in supabase/migrations.', 503)
            # Do not echo remote response bodies, which could contain request data.
            raise CrossplayError('Supabase could not save or load this account’s data (HTTP ' + str(error.code) + ').', 502)
        except (urllib.error.URLError, ValueError):
            raise CrossplayError('Could not reach Supabase. Try again in a moment.', 502)

    @staticmethod
    def cookie_encryption_key():
        value = os.environ.get('NYT_COOKIE_ENCRYPTION_KEY') or ''
        try:
            key = bytes.fromhex(value)
        except ValueError:
            key = b''
        if len(key) != 32:
            raise CrossplayError('NYT_COOKIE_ENCRYPTION_KEY must be a 64-character hex value generated for this app.', 503)
        return key

    def encrypt_nyt_cookie(self, user_id, value):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            raise CrossplayError('Cookie encryption is unavailable; install the runtime requirements and redeploy.', 503)
        nonce = os.urandom(12)
        encrypted = AESGCM(self.cookie_encryption_key()).encrypt(nonce, value.encode('utf-8'), user_id.encode('ascii'))
        return {
            'user_id': user_id,
            'ciphertext': base64.urlsafe_b64encode(encrypted).decode('ascii').rstrip('='),
            'nonce': base64.urlsafe_b64encode(nonce).decode('ascii').rstrip('='),
            'key_version': 1,
            'updated_at': datetime.now(timezone.utc).isoformat(),
        }

    def decrypt_nyt_cookie(self, record, user_id):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            ciphertext = base64.urlsafe_b64decode(record['ciphertext'] + '=' * (-len(record['ciphertext']) % 4))
            nonce = base64.urlsafe_b64decode(record['nonce'] + '=' * (-len(record['nonce']) % 4))
            return AESGCM(self.cookie_encryption_key()).decrypt(nonce, ciphertext, user_id.encode('ascii')).decode('utf-8')
        except CrossplayError:
            raise
        except Exception:
            raise CrossplayError('The saved NYT cookie could not be decrypted. Check the encryption key configuration.', 503)

    def saved_nyt_cookie(self, user_id):
        rows = self.supabase_data_request('GET', 'nyt_credentials', {
            'select': 'ciphertext,nonce,key_version',
            'user_id': 'eq.' + user_id,
            'limit': '1',
        })
        if not rows:
            return None
        return self.decrypt_nyt_cookie(rows[0], user_id)

    def has_saved_nyt_cookie(self, user_id):
        rows = self.supabase_data_request('GET', 'nyt_credentials', {
            'select': 'user_id',
            'user_id': 'eq.' + user_id,
            'limit': '1',
        })
        return bool(rows)

    def save_nyt_cookie(self, user_id, value):
        record = self.encrypt_nyt_cookie(user_id, value)
        self.supabase_data_request('POST', 'nyt_credentials', {'on_conflict': 'user_id'}, record,
                                  'resolution=merge-duplicates,return=minimal')

    def delete_nyt_cookie(self, user_id):
        self.supabase_data_request('DELETE', 'nyt_credentials', {'user_id': 'eq.' + user_id})

    def persistent_games(self, user_id):
        rows = self.supabase_data_request('GET', 'crossplay_games', {
            'select': 'summary',
            'user_id': 'eq.' + user_id,
            'order': 'updated_at.desc',
        })
        return [row['summary'] for row in rows if isinstance(row.get('summary'), dict)]

    def game_page_parameters(self):
        query = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
        if 'page_size' not in query and 'after' not in query:
            return None
        sizes = query.get('page_size', [])
        cursors = query.get('after', [])
        if (len(sizes) != 1 or not re.fullmatch(r'[0-9]{1,3}', sizes[0])
                or not 1 <= int(sizes[0]) <= 100 or len(cursors) > 1
                or (cursors and not GAME_ID_RE.fullmatch(cursors[0]))):
            raise CrossplayError('Use page_size from 1 to 100 and a valid after game ID.', 400)
        return int(sizes[0]), cursors[0] if cursors else None

    def persistent_games_page(self, user_id, page_size, after=None):
        # Use an immutable unique ID; background saves change updated_at.
        params = {'select': 'nyt_game_id,summary', 'user_id': 'eq.' + user_id,
                  'order': 'nyt_game_id.asc', 'limit': str(page_size + 1)}
        if after is not None:
            params['nyt_game_id'] = 'gt.' + after
        rows = self.supabase_data_request('GET', 'crossplay_games', params)
        page = rows[:page_size]
        return {'games': [row['summary'] for row in page if isinstance(row.get('summary'), dict)],
                'next_cursor': page[-1]['nyt_game_id'] if len(rows) > page_size else None}

    def upsert_game_summaries(self, user_id, summaries):
        if not summaries:
            return
        now = datetime.now(timezone.utc).isoformat()
        rows = [{
            'user_id': user_id,
            'nyt_game_id': str(summary['id']),
            'summary': summary,
            'updated_at': now,
        } for summary in summaries if summary.get('id')]
        if rows:
            self.supabase_data_request('POST', 'crossplay_games', {'on_conflict': 'user_id,nyt_game_id'}, rows,
                                      'resolution=merge-duplicates,return=minimal')

    def upsert_game_review(self, user_id, review):
        summary = {key: review.get(key) for key in ('id', 'status', 'opponent', 'my_score', 'opponent_score', 'turn_count', 'timestamp')}
        saved = self.supabase_data_request('GET', 'crossplay_games', {
            'select': 'summary', 'user_id': 'eq.' + user_id, 'nyt_game_id': 'eq.' + str(review['id']), 'limit': '1',
        })
        # Ratings and turn times are not part of the review.
        if saved and isinstance(saved[0].get('summary'), dict):
            summary = {**saved[0]['summary'], **summary}
        self.upsert_game_summaries(user_id, [summary])
        self.supabase_data_request('PATCH', 'crossplay_games', {
            'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + str(review['id']),
        }, {'review': review, 'updated_at': datetime.now(timezone.utc).isoformat()}, 'return=minimal')

    def save_favorite(self, user_id, game_id, body):
        """Keep the newer of the saved and the sent mark, and return it. Devices send theirs again if the website is behind."""
        mark = favorite_mark(body)
        if mark is None:
            raise CrossplayError('Send a favorite as on and at.', 400)
        mark['at'] = min(mark['at'], int(time.time() * 1000))  # a clock that runs ahead must not outlast later marks
        params = {'user_id': 'eq.' + user_id, 'nyt_game_id': 'eq.' + game_id}
        for _ in range(3):
            rows = self.supabase_data_request('GET', 'crossplay_games', {**params, 'select': 'summary,updated_at', 'limit': '1'})
            if not rows or not isinstance(rows[0].get('summary'), dict):
                raise CrossplayError('Import this game before marking it.', 404)
            summary = rows[0]['summary']
            saved = favorite_mark(summary.get('favorite'))
            if saved and saved['at'] >= mark['at']:
                return saved
            # Written only over what was read, so an import at the same moment isn't undone.
            if self.supabase_data_request('PATCH', 'crossplay_games', {
                **params, 'updated_at': 'eq.' + rows[0]['updated_at'], 'select': 'nyt_game_id',
            }, {'summary': {**summary, 'favorite': mark}, 'updated_at': datetime.now(timezone.utc).isoformat()}, 'return=representation'):
                return mark
        raise CrossplayError('The game list is being updated. Try again.', 503)

    def saved_game_review(self, user_id, game_id):
        rows = self.supabase_data_request('GET', 'crossplay_games', {
            'select': 'review,share_token',
            'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + game_id,
            'limit': '1',
        })
        if not rows or not rows[0].get('review'):
            return None
        review = backfill_review_racks(rows[0]['review'])
        review['share_token'] = rows[0].get('share_token')
        return review

    def game_share_token(self, user_id, game_id):
        # Only fill an empty token so concurrent requests keep the same URL.
        params = {'user_id': 'eq.' + user_id, 'nyt_game_id': 'eq.' + game_id}
        rows = self.supabase_data_request('PATCH', 'crossplay_games', {
            **params, 'share_token': 'is.null', 'select': 'share_token',
        }, {'share_token': secrets.token_urlsafe(32)}, 'return=representation')
        if not rows:
            rows = self.supabase_data_request('GET', 'crossplay_games', {
                **params, 'select': 'share_token', 'limit': '1',
            })
        if not rows or not rows[0].get('share_token'):
            raise CrossplayError('Game not found', 404)
        return rows[0]['share_token']

    def local_game_share_token(self, session_id, review):
        with Handler.sessions_lock:
            Handler.purge_sessions(time.time())
            session = Handler.sessions.get(session_id)
            if not session:
                raise CrossplayError('Connect your NYT cookie again to share this game.', 409)
            shares = session.setdefault('shared_reviews', {})
            for token, saved in shares.items():
                if saved['id'] == review['id']:
                    return token
            if len(shares) >= 256:
                raise CrossplayError('This local session has reached its shared game limit.', 503)
            token = secrets.token_urlsafe(32)
            shares[token] = dict(review)
            return token

    def shared_game_review(self, token):
        if not SHARE_TOKEN_RE.fullmatch(token):
            raise CrossplayError('Shared game not found. Check the link with its sender.', 404)
        review = None
        if os.environ.get('VERCEL'):
            rows = self.supabase_data_request('GET', 'crossplay_games', {
                'select': 'user_id,nyt_game_id,review',
                'share_token': 'eq.' + token,
                'limit': '1',
            })
            if rows and isinstance(rows[0].get('review'), dict):
                review = backfill_review_racks(rows[0]['review'])
                if review.get('status') == 'completed':
                    review['stored_analysis'] = self.saved_game_analysis(rows[0]['user_id'], rows[0]['nyt_game_id'])
        else:
            with Handler.sessions_lock:
                Handler.purge_sessions(time.time())
                for session in Handler.sessions.values():
                    saved = session.get('shared_reviews', {}).get(token)
                    if saved:
                        review = backfill_review_racks(saved)
                        break
        if not review or review.get('status') != 'completed':
            raise CrossplayError('Shared game not found. Check the link with its sender.', 404)
        review['share_token'] = token
        return review

    def saved_game_analysis(self, user_id, game_id):
        rows = self.supabase_data_request('GET', 'game_analyses', {
            'select': 'win_trend,move_quality,turn_analyses,analysis_version',
            'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + game_id,
            'analysis_version': 'eq.' + ANALYSIS_VERSION,
            'limit': '1',
        })
        if not rows:
            return None
        return {
            'version': rows[0].get('analysis_version'),
            'win_trend': rows[0].get('win_trend'),
            'move_quality': rows[0].get('move_quality'),
            'turn_analyses': rows[0].get('turn_analyses') or {},
        }

    @staticmethod
    def validate_game_analysis(body):
        if body.get('analysis_version') != ANALYSIS_VERSION:
            raise CrossplayError('Unsupported analysis version.', 400)
        for field in ('win_trend', 'move_quality'):
            value = body.get(field)
            if field in body and (not isinstance(value, dict) or value.get('state') not in ('done', 'error')
                                  or not isinstance(value.get('points'), list)):
                raise CrossplayError('Only completed or failed game analyses can be saved.', 400)
        quality = body.get('move_quality')
        trend = body.get('win_trend')
        if quality:
            failures = [quality.get('opening'), *quality['points'],
                        *(point.get('draw') for point in quality['points'] if isinstance(point, dict))]
            failures = [value for value in failures if isinstance(value, dict) and value.get('retryable') is True]
            if quality.get('state') == 'done' and failures:
                raise CrossplayError('Retryable failures cannot be saved as a completed analysis.', 400)
            failed = any(isinstance(value.get('reason'), str) and bool(value['reason'].strip()) for value in failures)
            if quality.get('state') == 'error' and (quality.get('evaluation') != 'win-probability-v1' or not failed):
                raise CrossplayError('A failed analysis must include a retryable failure.', 400)
        quality_failed = bool(quality and quality.get('state') == 'error')
        trend_failed = bool(trend and trend.get('state') == 'error')
        hindsight_trend = bool(trend and trend.get('informationModel') == 'hindsight-state-v1')
        private_best_trend = bool(trend and trend.get('informationModel') == PRIVATE_BEST_MODEL)
        trend_policy = trend.get('evaluation') if trend else None
        if trend and ('informationModel' in trend or 'policyId' in trend or
                      (isinstance(trend_policy, str) and trend_policy.startswith(
                          ('hindsight-state-v1/', PRIVATE_BEST_MODEL + '/')))):
            valid_hindsight = hindsight_trend and trend_policy == HINDSIGHT_POLICY
            valid_private_best = (private_best_trend and trend_policy == PRIVATE_BEST_POLICY
                                  and isinstance(trend.get('policyId'), str)
                                  and re.fullmatch(r'[0-9a-f]{32}', trend['policyId']))
            if not valid_hindsight and not valid_private_best:
                raise CrossplayError('Unsupported position timeline model.', 400)
        # Position timelines have their own work and retry state. Either
        # summary may save alone or finish before move quality.
        if (quality is not None and trend is not None and not (hindsight_trend or private_best_trend)
                and quality_failed != trend_failed):
            raise CrossplayError('Failed move quality and win trend must be saved together.', 400)
        if trend_failed and any(not isinstance(point, dict) or point.get('actual') is True for point in trend['points']):
            raise CrossplayError('A failed win trend cannot contain a completion marker.', 400)
        if quality and quality.get('evaluation') == 'win-probability-v1':
            Handler.validate_win_quality(quality)
        if quality and 'opening' in quality:
            Handler.validate_opening_quality(quality['opening'])
        entries = body.get('turn_analyses', {})
        if not isinstance(entries, dict) or len(entries) > 1024:
            raise CrossplayError('Invalid turn analysis cache.', 400)
        for key, result in entries.items():
            if not isinstance(key, str) or len(key) > 2048 or not isinstance(result, dict) or result.get('error'):
                raise CrossplayError('Invalid turn analysis result.', 400)
            try:
                identity = json.loads(key)
            except ValueError:
                identity = None
            is_perfect_info = (isinstance(identity, list) and bool(identity)
                               and identity[0] == 'perfect-info-move-v1')
            if is_perfect_info or result.get('informationModel') == 'perfect-info-move-v1':
                Handler.validate_perfect_info_result(identity, result)
                continue
            is_private_best = isinstance(identity, list) and bool(identity) and identity[0] == PRIVATE_BEST_MODEL
            if is_private_best or result.get('informationModel') == PRIVATE_BEST_MODEL:
                Handler.validate_private_best_result(identity, result)
                continue
            is_hindsight = isinstance(identity, list) and bool(identity) and identity[0] == 'hindsight-state-v1'
            if is_hindsight or result.get('informationModel') == 'hindsight-state-v1':
                Handler.validate_hindsight_result(identity, result)
                continue
            is_opening = isinstance(identity, list) and bool(identity) and identity[0] == 'quackle-opening-draw-v1'
            if is_opening or result.get('samplingVersion') == 'initial-deal-v1':
                Handler.validate_opening_result(identity, result)
                continue
            is_draw = (isinstance(identity, list) and len(identity) > 1
                       and (identity[0] == 'quackle-rack-draw-v1' or identity[1] in ('draw', 'draw-preview')))
            if is_draw or result.get('samplingVersion') == 'rack-draw-v1':
                Handler.validate_draw_result(identity, result)
                continue
            if isinstance(identity, list) and identity and identity[0] == 'wider-search-v1' or result.get('model') == 'wider-search-v1':
                Handler.validate_wider_result(identity, result)
                continue
            if not isinstance(result.get('moves'), list):
                raise CrossplayError('Invalid turn analysis result.', 400)
            is_review = isinstance(identity, list) and len(identity) > 1 and identity[1] in ('review', 'preview')
            if is_review or 'samplingVersion' in result:
                Handler.validate_review_result(identity, result)
            elif (isinstance(identity, list) and len(identity) > 1
                  and identity[0] == 'quackle-position-v1' and identity[1] in ('simulation', 'trend')):
                if (not Handler.valid_endgame_policy(identity, result, 12)
                        or result.get('bagCount') != identity[6]):
                    raise CrossplayError('Invalid sampled position endgame policy.', 400)
        return {field: body[field] for field in ('win_trend', 'move_quality', 'turn_analyses') if field in body}

    @staticmethod
    def validate_wider_result(identity, result):
        """Plays added to a review's options; the identity is the review's own, after the model name."""
        def invalid():
            raise CrossplayError('Invalid wider look result.', 400)

        if (not isinstance(identity, list) or len(identity) < 16 or identity[:3] != ['wider-search-v1', 'quackle-review-v1', 'review']):
            invalid()
        rack, bag, iterations = identity[4], identity[7], identity[10]
        moves = result.get('moves')
        if (type(bag) is not int or not 1 <= bag <= 100 or iterations not in (128, 192, 277)
                or not isinstance(rack, str) or not re.fullmatch(r'[A-Z?]{1,7}', rack)
                or result.get('model') != identity[0] or result.get('simulated') is not True
                or type(result.get('seed')) is not int or not 0 <= result['seed'] < 2 ** 32
                or result.get('bagCount') != bag or result.get('iterationsRequested') != iterations
                or result.get('iterationsCompleted') != iterations
                or type(result.get('checked')) is not int or not 0 <= result['checked'] <= 1000
                or not isinstance(moves, list) or len(moves) > min(16, result['checked'])):
            invalid()
        for move in moves:
            if (not isinstance(move, dict) or move.get('action') not in ('place', 'pass', 'exchange')
                    or not all(isinstance(move.get(field), str) for field in ('position', 'tiles'))
                    or not all(Handler.finite_number(move.get(field)) for field in ('score', 'win', 'equity', 'staticEquity'))
                    or not 0 <= move['win'] <= 1 or move.get('samples') != iterations
                    or (bag <= 21 and move.get('terminalSamples') != iterations)):
                invalid()

    @staticmethod
    def validate_hindsight_result(identity, result):
        Handler.validate_position_result(identity, result, 'hindsight-state-v1', HINDSIGHT_POLICY)

    @staticmethod
    def validate_private_best_result(identity, result):
        Handler.validate_position_result(identity, result, PRIVATE_BEST_MODEL, PRIVATE_BEST_POLICY,
                                         full_terminal=True)

    @staticmethod
    def validate_position_result(identity, result, model, policy, full_terminal=False):
        def invalid():
            label = 'Private Best' if full_terminal else 'hindsight'
            raise CrossplayError('Invalid ' + label + ' position result.', 400)

        if (not isinstance(result, dict) or not isinstance(identity, list) or len(identity) != (5 if full_terminal else 4)
                or identity[0] != model or identity[3] != policy
                or type(identity[2]) is not int or not isinstance(identity[1], dict)):
            invalid()
        if full_terminal and (not isinstance(identity[4], str)
                              or not re.fullmatch(r'[0-9a-f]{32}', identity[4])
                              or result.get('policyId') != identity[4]):
            invalid()
        state, iterations = identity[1:3]
        settled = Handler.validate_known_state(state, invalid)
        bag = state['bagCount']
        allowed = (64, 277) if settled == 0 or settled > 21 else (64, 192) if settled <= 7 else (64, 128, 192)
        if iterations not in allowed:
            invalid()
        seed = 2166136261
        seed_identity = [model, state, policy]
        if full_terminal:
            seed_identity.append(identity[4])
        for char in json.dumps(seed_identity, separators=(',', ':')):
            seed = ((seed ^ ord(char)) * 16777619) & 0xffffffff
        terminal = full_terminal or settled <= 21
        if (not isinstance(result, dict) or result.get('error') != ''
                or result.get('simulated') is not True
                or type(result.get('finalTurnsRemaining')) is not int
                or result.get('finalTurnsRemaining') != state['finalTurnsRemaining']
                or result.get('informationModel') != identity[0] or result.get('policyVersion') != policy
                or result.get('seed') != seed or type(result.get('seed')) is not int
                or result.get('plies') != (-1 if terminal else 2)
                or type(result.get('plies')) is not int
                or result.get('playToEnd') is not terminal
                or result.get('simulationMode') != ('play-to-end' if terminal else '2-ply')
                or result.get('bagCount') != bag or type(result.get('bagCount')) is not int
                or result.get('settledBagCount') != settled or type(result.get('settledBagCount')) is not int
                or any(type(result.get(field)) is not int or result[field] != iterations
                       for field in ('samples', 'completed', 'iterationsRequested', 'iterationsCompleted'))
                or type(result.get('offset')) is not int or result['offset'] != 0
                or type(result.get('terminalSamples')) is not int
                or not 0 <= result['terminalSamples'] <= iterations
                or (terminal and result['terminalSamples'] != iterations)
                or not Handler.finite_number(result.get('winSum'))
                or not 0 <= result['winSum'] <= iterations
                or not Handler.finite_number(result.get('win'))
                or result['win'] != result['winSum'] / iterations):
            invalid()

    @staticmethod
    def validate_perfect_info_result(identity, result):
        def invalid():
            raise CrossplayError('Invalid Perfect Info candidate result.', 400)

        model, policy = 'perfect-info-move-v1', 'crossplay-endgame-v3'
        if (not isinstance(identity, list) or len(identity) != 5
                or identity[0] != model or identity[4] != policy
                or type(identity[3]) is not int):
            invalid()
        state, moves, iterations = identity[1:4]
        bag = Handler.validate_known_state(state, invalid, allow_pending=False)
        allowed = (64, 277) if bag == 0 or bag > 21 else (64, 192) if bag <= 7 else (64, 128, 192)
        if (iterations not in allowed or not isinstance(moves, list) or not 1 <= len(moves) <= 32):
            invalid()
        encoded_moves = []
        for move in moves:
            Handler.validate_perfect_info_move(state, move, invalid)
            encoded_moves.append(json.dumps(move, separators=(',', ':')))
        if encoded_moves != sorted(set(encoded_moves)):
            invalid()
        seed = 2166136261
        for char in json.dumps([model, state, policy], separators=(',', ':')):
            seed = ((seed ^ ord(char)) * 16777619) & 0xffffffff
        terminal = bag <= 21
        expected_ints = {'actor': state['toMove'], 'bagCount': bag,
                         'finalTurnsRemaining': state['finalTurnsRemaining'], 'seed': seed,
                         'iterationsRequested': iterations, 'iterationsCompleted': iterations,
                         'samples': iterations, 'completed': iterations, 'offset': 0,
                         'plies': -1 if terminal else 2, 'candidateCount': len(moves),
                         'totalPlayaheads': iterations * len(moves)}
        if (not isinstance(result, dict) or result.get('informationModel') != model
                or result.get('policyVersion') != policy or result.get('error') != ''
                or result.get('simulated') is not True or result.get('playToEnd') is not terminal
                or result.get('simulationMode') != ('play-to-end' if terminal else '2-ply')
                or result.get('winModel') != ('terminal' if terminal else 'bogowin')
                or any(type(result.get(field)) is not int or result[field] != value
                       for field, value in expected_ints.items())
                or not isinstance(result.get('moves'), list) or len(result['moves']) != len(moves)):
            invalid()
        unmatched = set(encoded_moves)
        for candidate in result['moves']:
            if not isinstance(candidate, dict) or not isinstance(candidate.get('move'), dict):
                invalid()
            move = candidate['move']
            if set(move) != {'action', 'position', 'tiles', 'score'}:
                invalid()
            values = [move[field] for field in ('action', 'position', 'tiles', 'score')]
            Handler.validate_perfect_info_move(state, values, invalid)
            encoded = json.dumps(values, separators=(',', ':'))
            if (encoded not in unmatched or type(candidate.get('samples')) is not int
                    or candidate['samples'] != iterations
                    or type(candidate.get('terminalSamples')) is not int
                    or not 0 <= candidate['terminalSamples'] <= iterations
                    or (terminal and candidate['terminalSamples'] != iterations)
                    or not Handler.finite_number(candidate.get('winSum'))
                    or not 0 <= candidate['winSum'] <= iterations
                    or not Handler.finite_number(candidate.get('win'))
                    or candidate['win'] != candidate['winSum'] / iterations):
                invalid()
            unmatched.remove(encoded)

    @staticmethod
    def validate_perfect_info_move(state, move, invalid):
        if (not isinstance(move, list) or len(move) != 4
                or not all(isinstance(value, str) for value in move[:3])
                or type(move[3]) is not int or not 0 <= move[3] <= 100000):
            invalid()
        action, position, tiles, score = move
        used = ''
        if action == 'pass':
            if position or tiles or score:
                invalid()
        elif action == 'exchange':
            if (position or score or not re.fullmatch(r'[A-Z?]{1,7}', tiles)
                    or tiles != ''.join(sorted(tiles)) or len(tiles) > state['bagCount']):
                invalid()
            used = tiles
        elif action == 'place':
            across, down = ACROSS_RE.fullmatch(position), DOWN_RE.fullmatch(position)
            if (not across and not down) or not re.fullmatch(r'[A-Za-z.]{1,15}', tiles):
                invalid()
            number = across[1] if across else down[2]
            if str(int(number)) != number:
                invalid()
            row, col = int(number) - 1, COLS.index(across[2] if across else down[1])
            for letter in tiles:
                if not (0 <= row < 15 and 0 <= col < 15):
                    invalid()
                existing = state['grid'][row][col]
                if existing == '.':
                    if letter == '.':
                        invalid()
                    used += '?' if letter.islower() else letter
                elif letter != '.' and letter != existing:
                    invalid()
                row += 0 if across else 1
                col += 1 if across else 0
            if not used:
                invalid()
        else:
            invalid()
        remaining = Counter(state['racks'][state['toMove']])
        remaining.subtract(used)
        if any(count < 0 for count in remaining.values()):
            invalid()

    @staticmethod
    def validate_known_state(state, invalid, allow_pending=True):
        """Check the canonical physical state shared by known-rack estimates."""
        fields = ['grid', 'racks', 'scores', 'toMove', 'bagCount', 'finalTurnsRemaining']
        if (not isinstance(state, dict)
                or list(state) not in ((fields, fields + ['pendingDraw']) if allow_pending else (fields,))):
            invalid()
        grid, racks, scores = state['grid'], state['racks'], state['scores']
        if (not isinstance(grid, list) or len(grid) != 15
                or not all(isinstance(row, str) and re.fullmatch(r'[A-Za-z.]{15}', row) for row in grid)
                or not isinstance(racks, list) or len(racks) != 2
                or not all(isinstance(rack, str) and re.fullmatch(r'[A-Z?]{0,7}', rack)
                           and rack == ''.join(sorted(rack)) for rack in racks)
                or not isinstance(scores, list) or len(scores) != 2
                or not all(type(value) is int and 0 <= value <= 100000 for value in scores)
                or type(state['toMove']) is not int or state['toMove'] not in (0, 1)
                or type(state['bagCount']) is not int or not 0 <= state['bagCount'] <= 100
                or type(state['finalTurnsRemaining']) is not int):
            invalid()
        bag, final = state['bagCount'], state['finalTurnsRemaining']
        if (bag > 0 and final != 0) or (bag == 0 and final not in (1, 2)):
            invalid()
        pending = state.get('pendingDraw')
        returned, count = '', 0
        if 'pendingDraw' in state:
            if (not isinstance(pending, dict) or list(pending) != ['player', 'count', 'returnedTiles']
                    or type(pending['player']) is not int or pending['player'] not in (0, 1)
                    or pending['player'] == state['toMove'] or type(pending['count']) is not int
                    or not 1 <= pending['count'] <= bag
                    or not isinstance(pending['returnedTiles'], str)
                    or not re.fullmatch(r'[A-Z?]{0,7}', pending['returnedTiles'])
                    or pending['returnedTiles'] != ''.join(sorted(pending['returnedTiles']))):
                invalid()
            count, returned = pending['count'], pending['returnedTiles']
            held = len(racks[pending['player']])
            if (held + count > 7 or len(racks[1 - pending['player']]) != 7
                    or (returned and len(returned) != count)
                    or (not returned and count != min(7 - held, bag))):
                invalid()
        settled = bag - count + len(returned)
        lengths = [len(rack) for rack in racks]
        if pending:
            lengths[pending['player']] += count
        if settled > 0 and lengths != [7, 7]:
            invalid()
        remaining = Counter(TILE_COUNTS)
        for row in grid:
            remaining.subtract('?' if letter.islower() else letter for letter in row if letter != '.')
        remaining.subtract(''.join(racks) + returned)
        if any(value < 0 for value in remaining.values()) or sum(remaining.values()) != bag:
            invalid()
        return settled

    @staticmethod
    def finite_number(value):
        try:
            return type(value) in (int, float) and math.isfinite(value)
        except OverflowError:
            return False

    @staticmethod
    def recorded_move_matches(grid, action, swapped_tiles, move):
        if move['action'] == 'pass':
            return re.fullmatch(r'PASS(?:\s+(?:--\s+)?-?\d+)?', action.strip(), re.IGNORECASE) is not None
        if move['action'] == 'exchange':
            return (re.fullmatch(r'(?:SWAP|EXCHANGE)(?:\s+(?:--\s+)?-?\d+)?', action.strip(), re.IGNORECASE) is not None
                    and bool(re.fullmatch(r'[A-Za-z?*_ ]{1,7}', swapped_tiles))
                    and sorted(normalize_rack(swapped_tiles)) == sorted(move['tiles']))
        try:
            recorded = parse_play(action)
        except ValueError:
            return False
        # Quackle uses '.' for an existing board tile, whereas NYT uses brackets.
        across, down = ACROSS_RE.fullmatch(move['position']), DOWN_RE.fullmatch(move['position'])
        if not recorded or (not across and not down) or not re.fullmatch(r'[A-Za-z.]{1,15}', move['tiles']):
            return False
        row = int(across[1] if across else down[2]) - 1
        col = COLS.index(across[2] if across else down[1])
        candidate = (row, col, 0 if across else 1, 1 if across else 0,
                     [(letter, letter == '.') for letter in move['tiles']])

        def placements(parsed):
            row, col, dr, dc, tiles = parsed
            placed = []
            for index, (letter, existing) in enumerate(tiles):
                r, c = row + dr * index, col + dc * index
                if not (0 <= r < 15 and 0 <= c < 15):
                    return None
                board_letter = grid[r][c]
                if board_letter == '.':
                    if existing or letter == '.':
                        return None
                    placed.append((r, c, letter))
                elif letter != '.' and letter.upper() != board_letter.upper():
                    return None
            return sorted(placed) or None

        actual = placements(recorded)
        return actual is not None and actual == placements(candidate)

    @staticmethod
    def valid_endgame_policy(identity, result, base_length):
        if not isinstance(identity, list) or len(identity) < base_length or type(identity[6]) is not int:
            return False
        expanded = (1 <= identity[6] <= 7 and len(identity) > 1
                    and identity[1] in ('review', 'simulation'))
        if expanded:
            if identity[-1] != 'crossplay-low-bag-equity-v2' or result.get('candidatePolicy') != 'crossplay-low-bag-equity-v2':
                return False
            identity = identity[:-1]
        if identity[6] <= 21:
            return (len(identity) == base_length + 1 and identity[-1] == 'crossplay-endgame-v3'
                    and result.get('endgamePolicy') == 'crossplay-endgame-v3')
        return len(identity) == base_length

    @staticmethod
    def validate_review_result(identity, result):
        def invalid():
            raise CrossplayError('Invalid win-probability analysis result.', 400)

        if (not Handler.valid_endgame_policy(identity, result, 15)
                or identity[0] != 'quackle-review-v1' or identity[1] not in ('review', 'preview')
                or identity[14] != 'paired-review-v1'
                or not all(isinstance(value, str) for value in identity[12:14])):
            invalid()
        allowed = (192, 277) if 1 <= identity[6] <= 7 else (128, 192) if 8 <= identity[6] <= 21 else (277,)
        if identity[1] == 'review' and (type(identity[9]) is not int or identity[9] not in allowed):
            invalid()
        move_count, iterations = (5, 64) if identity[1] == 'preview' else (15, identity[9])
        if identity[8:12] != [move_count, iterations, 2, 21]:
            invalid()
        grid, rack, score, other, bag, final = identity[2:8]
        if (not isinstance(grid, list) or len(grid) != 15
                or not all(isinstance(row, str) and re.fullmatch(r'[A-Za-z.]{15}', row) for row in grid)
                or not isinstance(rack, str) or not re.fullmatch(r'[A-Z?]{1,7}', rack)
                or not all(Handler.finite_number(value) for value in (score, other))
                or type(bag) is not int or not 0 <= bag <= 100 or type(final) is not int
                or (final not in (1, 2) if bag == 0 else final != 0)):
            invalid()
        play_to_end = bag <= 21
        expanded = 1 <= bag <= 7 and iterations in (192, 277)
        searched = result.get('searchedCandidateCount') if expanded else (len(result['moves']) if isinstance(result.get('moves'), list) else 0)
        equity_moves = result.get('equityMoves')
        if expanded and (not isinstance(equity_moves, list) or not 1 <= len(equity_moves) <= 16
                         or not all(isinstance(move, dict) and Handler.finite_number(move.get('equity'))
                                    for move in equity_moves)
                         or type(searched) is not int or not 1 <= searched <= 16
                         or not isinstance(result.get('moves'), list)
                         or searched != len(result['moves']) or searched != len(equity_moves)
                         or type(result.get('generatedCandidateCount')) is not int
                         or not searched <= result['generatedCandidateCount'] <= 1000000
                         or type(result.get('totalBagEmptyingCount')) is not int
                         or not 0 <= result['totalBagEmptyingCount'] <= result['generatedCandidateCount']
                         or type(result.get('requiredBagEmptyingCount')) is not int
                         or not 0 <= result['requiredBagEmptyingCount'] <= min(searched, result['totalBagEmptyingCount'])
                         or type(result.get('evaluatedBagEmptyingCount')) is not int
                         or result.get('evaluatedBagEmptyingCount') != result['requiredBagEmptyingCount']):
            invalid()
        moves = result.get('moves')
        integer_fields = ('bagCount', 'finalTurnsRemaining', 'plies', 'iterationsRequested',
                          'iterationsCompleted', 'candidateCount', 'totalPlayaheads')
        if (not isinstance(moves, list) or not 1 <= len(moves) <= (16 if expanded else move_count + 1)
                or result.get('simulated') is not True
                or result.get('samplingVersion') != 'paired-review-v1'
                or type(result.get('seed')) is not int or not 0 <= result['seed'] < 2 ** 32
                or not all(type(result.get(field)) is int for field in integer_fields)
                or result.get('bagCount') != bag or result.get('finalTurnsRemaining') != final
                or result.get('playToEnd') is not play_to_end
                or result.get('simulationMode') != ('play-to-end' if play_to_end else '2-ply')
                or result.get('winModel') != ('terminal' if play_to_end else 'bogowin')
                or result.get('plies') != (-1 if play_to_end else 2)
                or result.get('iterationsRequested') != iterations or result.get('iterationsCompleted') != iterations
                or result.get('candidateCount') != len(moves)
                or searched < len(moves)
                or result.get('totalPlayaheads') != iterations * searched):
            invalid()
        for move in moves:
            if (not isinstance(move, dict) or move.get('action') not in ('place', 'pass', 'exchange')
                    or not all(isinstance(move.get(field), str) for field in ('position', 'tiles'))
                    or not all(Handler.finite_number(move.get(field)) for field in ('win', 'equity', 'staticEquity'))
                    or not 0 <= move['win'] <= 1 or type(move.get('samples')) is not int or move['samples'] != iterations
                    or (play_to_end and (type(move.get('terminalSamples')) is not int or move['terminalSamples'] != iterations))):
                invalid()
            if move['action'] == 'exchange' and (
                    move['position'] or not re.fullmatch(r'[A-Z?]{1,7}', move['tiles'])
                    or len(move['tiles']) > bag or Counter(move['tiles']) - Counter(rack)):
                invalid()
        if (result.get('selected') not in moves or result.get('best') not in moves
                or result['best']['win'] != max(move['win'] for move in moves)):
            invalid()
        if not Handler.recorded_move_matches(grid, identity[12], identity[13], result['selected']):
            invalid()
        static_moves = result.get('staticMoves')
        if not isinstance(static_moves, list) or len(static_moves) != len(moves):
            invalid()
        for move in moves:
            matches = [candidate for candidate in static_moves if isinstance(candidate, dict)
                       and all(candidate.get(field) == move[field] for field in ('action', 'position', 'tiles'))]
            if (len(matches) != 1 or not Handler.finite_number(matches[0].get('equity'))
                    or matches[0]['equity'] != move['staticEquity']):
                invalid()
        if expanded and any(not any(all(candidate.get(field) == move.get(field)
                                         for field in ('action', 'position', 'tiles', 'equity'))
                                    for candidate in static_moves) for move in equity_moves):
            invalid()
        if (not Handler.finite_number(result.get('bestStaticEquity'))
                or result['bestStaticEquity'] != max(move['equity'] for move in static_moves)):
            invalid()

    @staticmethod
    def validate_draw_result(identity, result):
        def invalid():
            raise CrossplayError('Invalid rack-draw analysis result.', 400)

        if (not Handler.valid_endgame_policy(identity, result, 15)
                or identity[0] != 'quackle-rack-draw-v1' or identity[1] not in ('draw', 'draw-preview')
                or identity[14] != 'rack-draw-v1'
                or not all(isinstance(value, str) for value in identity[11:14])):
            invalid()
        allowed = (192, 277) if 1 <= identity[6] <= 7 else (128, 192) if 8 <= identity[6] <= 21 else (277,)
        if identity[1] == 'draw' and (type(identity[8]) is not int or identity[8] not in allowed):
            invalid()
        iterations = 64 if identity[1] == 'draw-preview' else identity[8]
        if (not all(type(value) is int for value in identity[4:11])
                or identity[8:11] != [iterations, 2, 21]):
            invalid()
        grid, rack, score, other, bag, final = identity[2:8]
        rack_after = identity[13]
        if (not isinstance(grid, list) or len(grid) != 15
                or not all(isinstance(row, str) and re.fullmatch(r'[A-Za-z.]{15}', row) for row in grid)
                or not isinstance(rack, str) or not re.fullmatch(r'[A-Z?]{1,7}', rack)
                or not re.fullmatch(r'[A-Z?]{0,7}', rack_after)
                or not 0 <= bag <= 100 or (final not in (1, 2) if bag == 0 else final != 0)
                or (bag > 0 and len(rack) != 7)):
            invalid()
        play_to_end = bag <= 21
        integers = ('seed', 'iterationsRequested', 'iterationsCompleted', 'bagCount',
                    'finalTurnsRemaining', 'plies', 'drawCount')
        if (not all(type(result.get(field)) is int for field in integers)
                or not 0 <= result['seed'] < 2 ** 32
                or result.get('simulated') is not True or result.get('samplingVersion') != 'rack-draw-v1'
                or result.get('rackAfter') != rack_after
                or result['iterationsRequested'] != iterations or result['iterationsCompleted'] != iterations
                or result['bagCount'] != bag or result['finalTurnsRemaining'] != final
                or result.get('playToEnd') is not play_to_end
                or result.get('simulationMode') != ('play-to-end' if play_to_end else '2-ply')
                or result.get('winModel') != ('terminal' if play_to_end else 'bogowin')
                or result['plies'] != (-1 if play_to_end else 2)
                or not all(Handler.finite_number(result.get(field)) and 0 <= result[field] <= 1
                           for field in ('beforeWin', 'afterWin'))):
            invalid()
        selected = result.get('selected')
        if (not isinstance(selected, dict) or selected.get('action') not in ('place', 'pass', 'exchange')
                or not all(isinstance(selected.get(field), str) for field in ('position', 'tiles'))
                or not Handler.recorded_move_matches(grid, identity[11], identity[12], selected)):
            invalid()
        action = selected['action']
        if action == 'pass':
            if selected['tiles'] or selected['position']:
                invalid()
            used = ''
        elif action == 'exchange':
            if (bag < 1 or selected['position'] or not re.fullmatch(r'[A-Z?]{1,7}', selected['tiles'])
                    or len(selected['tiles']) > bag):
                invalid()
            used = selected['tiles']
        else:
            across = ACROSS_RE.fullmatch(selected['position'])
            down = DOWN_RE.fullmatch(selected['position'])
            if not across and not down:
                invalid()
            row = int(across[1] if across else down[2]) - 1
            col = COLS.index(across[2] if across else down[1])
            used = ''
            for letter in selected['tiles']:
                if not (0 <= row < 15 and 0 <= col < 15):
                    invalid()
                if grid[row][col] == '.':
                    used += '?' if letter.islower() else letter
                if across:
                    col += 1
                else:
                    row += 1
        retained = Counter(rack)
        retained.subtract(used)
        if any(count < 0 for count in retained.values()):
            invalid()
        retained = +retained
        draws = Counter(rack_after)
        draws.subtract(retained)
        draw_count = 0 if action == 'pass' else min(bag, 7 - sum(retained.values()))
        if (any(count < 0 for count in draws.values()) or sum(draws.values()) != draw_count
                or result['drawCount'] != draw_count
                or (draw_count == 0 and result['beforeWin'] != result['afterWin'])):
            invalid()
        available = Counter(TILE_COUNTS)
        for letter in ''.join(grid):
            if letter != '.':
                available['?' if letter.islower() else letter] -= 1
        available.subtract(rack)
        if (any(count < 0 for count in available.values())
                or not 0 <= sum(available.values()) - bag <= 7):
            invalid()
        # Exchanged tiles go back only after this refill, so they are not added.
        available.subtract(draws)
        if any(count < 0 for count in available.values()):
            invalid()

    @staticmethod
    def valid_opening_racks(first, second):
        if not all(isinstance(rack, str) and re.fullmatch(r'[A-Z?]{7}', rack)
                   and rack == ''.join(sorted(rack)) for rack in (first, second)):
            return False
        remaining = Counter(TILE_COUNTS)
        remaining.subtract(first + second)
        return all(count >= 0 for count in remaining.values())

    @staticmethod
    def valid_opening_values(values, baseline='baselineWin'):
        if (not all(Handler.finite_number(values.get(field)) and 0 <= values[field] <= 1
                    for field in (baseline, 'firstOnlyWin', 'secondOnlyWin', 'afterWin'))
                or not all(Handler.finite_number(values.get(field)) for field in ('firstWpa', 'secondWpa'))):
            return False
        b, a, c, j = (values[baseline], values['firstOnlyWin'], values['secondOnlyWin'], values['afterWin'])
        return (abs(values['firstWpa'] - 100 * ((a - b) + (j - c)) / 2) <= 1e-8
                and abs(values['secondWpa'] + 100 * ((c - b) + (j - a)) / 2) <= 1e-8)

    @staticmethod
    def validate_opening_result(identity, result):
        def invalid():
            raise CrossplayError('Invalid opening rack analysis result.', 400)

        if (not isinstance(identity, list) or len(identity) != 7
                or identity[0] != 'quackle-opening-draw-v1'
                or type(identity[3]) is not int or identity[3] not in (64, 277)
                or type(identity[4]) is not int or identity[4] != 2
                or identity[5:] != ['static-best-v1', 'initial-deal-v1']
                or not Handler.valid_opening_racks(identity[1], identity[2])):
            invalid()
        # FNV-1a of the shared, rack-independent opening policy identity.
        seed = 2166136261
        for byte in b'["quackle-opening-draw-v1",2,"static-best-v1","initial-deal-v1"]':
            seed = ((seed ^ byte) * 16777619) & 0xffffffff
        if (result.get('simulated') is not True or result.get('samplingVersion') != 'initial-deal-v1'
                or result.get('policy') != 'static-best-v1'
                or result.get('firstRack') != identity[1] or result.get('secondRack') != identity[2]
                or not all(type(result.get(field)) is int
                           for field in ('seed', 'iterationsRequested', 'iterationsCompleted', 'plies'))
                or result['seed'] != seed or result['iterationsRequested'] != identity[3]
                or result['iterationsCompleted'] != identity[3] or result['plies'] != 2
                or result.get('playToEnd') is not False or result.get('simulationMode') != '2-ply'
                or result.get('winModel') != 'bogowin' or not Handler.valid_opening_values(result)):
            invalid()

    @staticmethod
    def validate_opening_quality(opening):
        def invalid():
            raise CrossplayError('Invalid opening rack quality.', 400)

        if not isinstance(opening, dict):
            invalid()
        if opening.get('unavailable') is True:
            if (not isinstance(opening.get('reason'), str) or not opening['reason'].strip()
                    or ('retryable' in opening and type(opening['retryable']) is not bool)
                    or any(field in opening for field in ('beforeWin', 'firstOnlyWin', 'secondOnlyWin',
                                                          'afterWin', 'firstWpa', 'secondWpa', 'samples'))):
                invalid()
            return
        if (type(opening.get('firstMine')) is not bool or opening.get('provisional') is not False
                or type(opening.get('samples')) is not int or opening['samples'] != 277
                or not Handler.valid_opening_racks(opening.get('firstRack'), opening.get('secondRack'))
                or not Handler.valid_opening_values(opening, 'beforeWin')):
            invalid()

    @staticmethod
    def validate_win_quality(quality):
        def invalid():
            raise CrossplayError('Invalid win-probability move quality.', 400)

        if len(quality['points']) > 512:
            invalid()
        for point in quality['points']:
            if not isinstance(point, dict) or point.get('provisional') is True:
                invalid()
            if point.get('category') == 'unrated':
                if (point.get('loss') is not None or not isinstance(point.get('reason'), str)
                        or not point['reason'] or point.get('playedWin') is not None or point.get('bestWin') is not None):
                    invalid()
                continue
            fields = ('playedWin', 'bestWin', 'loss', 'playedEquity', 'bestEquity')
            if (not all(Handler.finite_number(point.get(field)) for field in fields)
                    or not 0 <= point['playedWin'] <= point['bestWin'] <= 1):
                invalid()
            played_move = point.get('playedMove')
            action = played_move.get('action') if isinstance(played_move, dict) else None
            equity_loss = point.get('equityLoss')
            if equity_loss is None:
                if action not in ('pass', 'exchange'):
                    invalid()
            elif not Handler.finite_number(equity_loss) or equity_loss < 0:
                invalid()
            loss = max(0, point['bestWin'] - point['playedWin']) * 100
            category = 'best' if loss < 2 else 'inaccuracy' if loss < 5 else 'mistake' if loss < 10 else 'blunder'
            if abs(point['loss'] - loss) > 1e-8 or point.get('category') != category:
                invalid()

    def saved_review_status(self, user_id, game_id):
        # Saves happen during analysis, so read only the status rather than the whole review.
        rows = self.supabase_data_request('GET', 'crossplay_games', {
            'select': 'status:review->>status',
            'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + game_id,
            'limit': '1',
        })
        return rows[0].get('status') if rows else None

    @staticmethod
    def hosted_analysis_origin(name):
        raw = (os.environ.get(name) or '').rstrip('/')
        try:
            origin = urlsplit(raw)
            if (origin.hostname and not origin.username and not origin.password and not origin.path
                    and not origin.query and not origin.fragment
                    and (origin.scheme == 'https' or
                         (origin.scheme == 'http' and origin.hostname in LOCAL_HOSTS))):
                return raw
        except ValueError:
            pass
        return None

    def start_hosted_analysis(self, user_id, review):
        users = {value.strip() for value in os.environ.get('CROSSCHECK_HOSTED_ANALYSIS_USERS', '').split(',')}
        profile = self.headers.get('X-Crosscheck-Workers')
        if user_id not in users or profile not in ('1', '2', '3'):
            return None
        engine = self.hosted_analysis_origin('CROSSCHECK_ENGINE_ORIGIN')
        callback = self.hosted_analysis_origin('CROSSCHECK_CALLBACK_ORIGIN')
        engine_token = os.environ.get('CROSSCHECK_ENGINE_TOKEN')
        callback_token = os.environ.get('CROSSCHECK_CALLBACK_TOKEN')
        if not all((engine, callback, engine_token, callback_token)):
            return None
        try:
            job = self.supabase_data_request('POST', 'rpc/claim_crosscheck_hosted_analysis', payload={
                'account_id': user_id, 'game_id': review['id'], 'worker_profile': int(profile),
                'engine_version': ANALYSIS_VERSION,
                'allow_start': not bool((review.get('stored_analysis') or {}).get('move_quality')),
            })
        except CrossplayError:
            return None  # The device can still analyze the game if the pilot is unavailable.
        if not job or job['state'] != 'running':
            return None
        if not job.get('dispatch'):
            return 'running' if job.get('profile') == int(profile) else None
        generation = job['generation']
        analysis_review = {name: review[name] for name in (
            'id', 'status', 'turns', 'my_score', 'opponent_score', 'turn_count', 'timestamp'
        ) if name in review}
        analysis_review['stored_analysis'] = job.get('stored_analysis')
        payload = {
            'generation': generation, 'sequence': job['sequence'], 'profile': int(profile),
            'review': analysis_review, 'callbackToken': callback_token,
            'callbackUrl': callback + '/api/crossplay/internal/analysis/' + generation,
        }
        request = urllib.request.Request(engine + '/jobs', method='POST',
                                         data=json.dumps(payload, separators=(',', ':')).encode(),
                                         headers={'Content-Type': 'application/json'})
        request.add_unredirected_header('Authorization', 'Bearer ' + engine_token)
        try:
            with urllib.request.urlopen(request, timeout=4) as response:
                accepted = json.loads(response.read(4096))
            if accepted.get('accepted') is True and accepted.get('generation') == generation:
                return 'running'
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            pass
        try:
            self.supabase_data_request('POST', 'rpc/release_crosscheck_hosted_analysis',
                                       payload={'job_generation': generation})
        except CrossplayError:
            pass
        return None

    def hosted_analysis_status(self, user_id, game_id):
        users = {value.strip() for value in os.environ.get('CROSSCHECK_HOSTED_ANALYSIS_USERS', '').split(',')}
        if user_id not in users:
            return {'state': 'idle'}
        query = parse_qs(urlsplit(self.path).query)
        values = query.get('after', ['-1'])
        generations = query.get('generation', [])
        if (len(values) != 1 or not re.fullmatch(r'-1|[0-9]{1,10}', values[0])
                or (generations and (len(generations) != 1 or not re.fullmatch(HOSTED_GENERATION_RE, generations[0])))):
            raise CrossplayError('Invalid analysis progress cursor', 400)
        rows = self.supabase_data_request('GET', 'crosscheck_analysis_jobs', {
            'select': 'state,sequence,expires_at,generation', 'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + game_id, 'limit': '1',
        })
        if not rows:
            return {'state': 'idle'}
        job = rows[0]
        state = job['state']
        if state == 'running' and datetime.fromisoformat(job['expires_at'].replace('Z', '+00:00')) <= datetime.now(timezone.utc):
            state = 'failed'
        result = {'state': state, 'sequence': job['sequence'], 'generation': job['generation']}
        if job['sequence'] > int(values[0]) or (generations and generations[0] != job['generation']):
            result['stored_analysis'] = self.saved_game_analysis(user_id, game_id)
        return result

    def save_hosted_analysis(self, generation):
        token = os.environ.get('CROSSCHECK_CALLBACK_TOKEN')
        if not token or not self.allowed_host(self.headers.get('Host', '')):
            raise CrossplayError('Unknown endpoint', 404)
        supplied = self.headers.get('Authorization', '')
        if not secrets.compare_digest(supplied.encode(), ('Bearer ' + token).encode()):
            raise CrossplayError('Invalid analysis service credentials', 403)
        body = self.read_json_body(max_bytes=2097152)
        sequence = body.get('sequence')
        status = body.get('status', 'running')
        if type(sequence) is not int or not 1 <= sequence <= 2147483647 or status not in ('running', 'complete', 'failed'):
            raise CrossplayError('Invalid analysis job update', 400)
        snapshot = self.validate_game_analysis(body)
        applied = self.supabase_data_request('POST', 'rpc/save_crosscheck_hosted_analysis', payload={
            'job_generation': generation, 'job_sequence': sequence, 'job_status': status,
            'version': ANALYSIS_VERSION, 'snapshot': snapshot,
        })
        if not applied:
            raise CrossplayError('Analysis job was replaced or the update is out of order', 409)
        return self.send_json(200, {'saved': True})

    def delete_game_analysis(self, user_id, game_id):
        if self.saved_review_status(user_id, game_id) != 'completed':
            raise CrossplayError('Import this finished game before clearing analysis.', 404)
        # Keep the import and share token. When enabled, the RPC also invalidates hosted writes.
        if os.environ.get('CROSSCHECK_CALLBACK_TOKEN'):
            self.supabase_data_request('POST', 'rpc/reset_crosscheck_hosted_analysis',
                                       payload={'account_id': user_id, 'game_id': game_id})
            return
        self.supabase_data_request('DELETE', 'game_analyses', {
            'user_id': 'eq.' + user_id,
            'nyt_game_id': 'eq.' + game_id,
        })

    def save_game_analysis(self, user_id, game_id, body):
        snapshot = self.validate_game_analysis(body)
        if self.saved_review_status(user_id, game_id) != 'completed':
            raise CrossplayError('Import this finished game before saving analysis.', 404)
        self.supabase_data_request('POST', 'rpc/save_crossplay_analysis', payload={
            'account_id': user_id, 'game_id': game_id,
            'version': ANALYSIS_VERSION, 'snapshot': snapshot,
        })

    def refresh_persistent_games(self, user_id, if_stale=False, report=None):
        if if_stale:
            rows = self.supabase_data_request('GET', 'crossplay_refresh_state', {
                'select': 'refreshed_at', 'user_id': 'eq.' + user_id, 'limit': '1',
            })
            if rows:
                refreshed = datetime.fromisoformat(rows[0]['refreshed_at'].replace('Z', '+00:00'))
                if time.time() - refreshed.timestamp() < DAILY_REFRESH_SECONDS:
                    if report is not None:
                        report.update(status='skipped', checked_at=rows[0]['refreshed_at'])
                    return self.persistent_games(user_id)
        _, client = self.current_session()
        if client is None:
            raise CrossplayError('Connect your NYT cookie before importing recent games.', 409)
        me = client.me()
        summaries = [list_game(game, me['user_id']) for game in client.recent_games()]
        previous = {str(game['id']): game for game in self.persistent_games(user_id)}
        summaries = record_ratings(summaries, previous.values(), me.get('stats'))
        summaries = keep_favorites(summaries, previous.values())
        current = {str(game['id']): game for game in summaries}
        self.upsert_game_summaries(user_id, summaries)
        checked_at = datetime.now(timezone.utc).isoformat()
        self.supabase_data_request('POST', 'crossplay_refresh_state', {'on_conflict': 'user_id'}, {
            'user_id': user_id, 'refreshed_at': checked_at,
        }, 'resolution=merge-duplicates,return=minimal')
        if report is not None:
            timestamps = [game['timestamp'] for game in current.values()
                          if self.finite_number(game.get('timestamp'))]
            report.update(status='refreshed', checked_at=checked_at, fetched=len(current),
                          added=sum(key not in previous for key in current),
                          updated=sum(key in previous and any(previous[key].get(field) != game.get(field) for field in
                                          ('status', 'opponent', 'my_score', 'opponent_score', 'turn_count', 'timestamp'))
                                      for key, game in current.items()),
                          newest_timestamp=max(timestamps, default=None))
            if me.get('stats'):
                report['stats'] = me['stats']
        return self.persistent_games(user_id)

    def current_session(self):
        if os.environ.get('VERCEL'):
            user = self.current_supabase_user(required=False)
            if not user:
                return None, None
            value = (self.headers.get('X-NYT-S') or '').strip()
            if not COOKIE_RE.fullmatch(value):
                value = self.saved_nyt_cookie(user['id']) or ''
            if not value:
                return user['id'], None
            return user['id'], self.client_factory(value, os.environ.get('CROSSPLAY_UA', DEFAULT_UA))
        session_id = self.session_id_from_cookie()
        if not session_id:
            return None, None
        now = time.time()
        with Handler.sessions_lock:
            Handler.purge_sessions(now)
            session = Handler.sessions.get(session_id)
            if not session:
                return None, None
            return session_id, session['client']

    def save_session(self, client, previous_session_id=None):
        now = time.time()
        with Handler.sessions_lock:
            Handler.purge_sessions(now)
            if previous_session_id in Handler.sessions:
                del Handler.sessions[previous_session_id]
            if len(Handler.sessions) >= MAX_SESSIONS:
                raise CrossplayError('The app is at its active session limit; try again later', 503)
            session_id = secrets.token_urlsafe(32)
            Handler.sessions[session_id] = {
                'client': client,
                'expires_at': now + SESSION_TTL_SECONDS,
            }
            return session_id

    @staticmethod
    def session_cookie(session_id, max_age):
        cookie = f'{SESSION_COOKIE}={session_id}; Path=/; Max-Age={max_age}; HttpOnly; SameSite=Lax'
        if os.environ.get('CROSSPLAY_SECURE_COOKIE', '').lower() in ('1', 'true', 'yes'):
            cookie += '; Secure'
        return cookie

    def do_GET(self):
        if self.path.split('?', 1)[0] == '/health':
            return self.send_json(200, {'ok': True})
        route = self.api_route()
        if route is not None:
            return self.handle_api('GET', route)
        # Decode before checking so a request such as /%2eenv cannot bypass
        # the dotfile and private-directory guard below.
        request_path = self.path.split('?', 1)[0]
        while True:
            decoded_path = unquote(request_path)
            if decoded_path == request_path:
                break
            request_path = decoded_path
        segments = [s for s in request_path.split('/') if s]
        private_files = {
            'AGENTS.md', 'Dockerfile', 'README.md', 'requirements-test.txt',
            'package.json', 'package-lock.json', '.dockerignore', '.gitignore',
        }
        if (any(s.startswith('.') for s in segments)
                or (segments and segments[0] in ('captures', 'tools'))
                or (segments and (segments[0] in private_files or segments[0].endswith('.py')))):
            return self.send_error(404)
        return super().do_GET()

    def do_PUT(self):
        return self.handle_api('PUT', self.api_route())

    def do_POST(self):
        return self.handle_api('POST', self.api_route())

    def do_DELETE(self):
        return self.handle_api('DELETE', self.api_route())

    def read_json_body(self, max_bytes=16384):
        if 'application/json' not in (self.headers.get('Content-Type') or ''):
            raise CrossplayError('Expected a JSON body', 415)
        try:
            length = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise CrossplayError('Bad request body', 400)
        if not 0 < length <= max_bytes:
            raise CrossplayError('Bad request body', 400)
        try:
            body = json.loads(self.rfile.read(length))
        except ValueError:
            raise CrossplayError('Bad request body', 400)
        if not isinstance(body, dict):
            raise CrossplayError('Expected a JSON object', 400)
        return body

    def handle_api(self, method, route):
        if route is None:
            return self.send_error(405)
        try:
            callback = re.fullmatch(r'internal/analysis/(' + HOSTED_GENERATION_RE + r')', route)
            if callback and method == 'POST':
                return self.save_hosted_analysis(callback.group(1))
            if not self.same_origin_request(method):
                return self.send_json(403, {'error': 'The API only accepts same-origin requests'})
            match = re.fullmatch(r'shared(?:/([^/]*))?', route)
            if match:
                if method != 'GET':
                    return self.send_json(405, {'error': 'Shared games are read-only'})
                return self.send_json(200, self.shared_game_review(match.group(1) or ''))
            if route == 'status' and method == 'GET':
                if os.environ.get('VERCEL'):
                    user = self.current_supabase_user(required=False)
                    if not user:
                        return self.send_json(200, {'configured': False, 'auth_required': True, 'authenticated': False})
                    header_cookie = (self.headers.get('X-NYT-S') or '').strip()
                    saved_cookie = self.has_saved_nyt_cookie(user['id']) if not COOKIE_RE.fullmatch(header_cookie) else False
                    return self.send_json(200, {
                        'configured': bool(saved_cookie or COOKIE_RE.fullmatch(header_cookie)),
                        'auth_required': True,
                        'authenticated': True,
                        'email': user['email'],
                    })
                _, client = self.current_session()
                return self.send_json(200, {'configured': client is not None})
            if route == 'token':
                return self.handle_token(method)
            if os.environ.get('VERCEL'):
                return self.handle_persistent_api(method, route)
            match = re.fullmatch(r'games/([a-z0-9]{6,32})/analysis', route)
            if match and method == 'DELETE':
                session_id, client = self.current_session()
                if client is None:
                    raise CrossplayError('Paste your NYT-S cookie first', 409)
                with Handler.sessions_lock:
                    session = Handler.sessions.get(session_id)
                    saved = next((review for review in session.get('shared_reviews', {}).values()
                                  if review['id'] == match.group(1)), None) if session else None
                    if saved is None or saved.get('status') != 'completed':
                        raise CrossplayError('Import this finished game before clearing analysis.', 404)
                    saved.pop('stored_analysis', None)
                return self.send_json(200, {'cleared': True})
            if match and method == 'PUT':
                session_id, client = self.current_session()
                if client is None:
                    raise CrossplayError('Paste your NYT-S cookie first', 409)
                snapshot = self.validate_game_analysis(self.read_json_body(max_bytes=2097152))
                with Handler.sessions_lock:
                    session = Handler.sessions.get(session_id)
                    saved = next((review for review in session.get('shared_reviews', {}).values()
                                  if review['id'] == match.group(1)), None) if session else None
                    if saved is None:
                        raise CrossplayError('Import this finished game before saving analysis.', 404)
                    analysis = saved.get('stored_analysis') or {'version': ANALYSIS_VERSION}
                    saved['stored_analysis'] = {**analysis, **snapshot, 'turn_analyses': {
                        **analysis.get('turn_analyses', {}), **snapshot.get('turn_analyses', {}),
                    }}
                return self.send_json(200, {'saved': True, 'analysis_version': ANALYSIS_VERSION})
            if method != 'GET':
                return self.send_json(405, {'error': 'Method not allowed'})
            session_id, client = self.current_session()
            if client is None:
                return self.send_json(409, {'error': 'Paste your NYT-S cookie first'})
            listing = route == 'games' and self.game_page_parameters() is None
            me = client.me(fresh=True) if listing else client.me()  # the rating moves; who you are doesn't
            if route == 'me':
                return self.send_json(200, me)
            if route == 'games':
                games = client.recent_games()
                summaries = [list_game(g, me['user_id']) for g in games]
                page = self.game_page_parameters()
                if page is None:
                    return self.send_json(200, {'games': summaries, **({'stats': me['stats']} if 'stats' in me else {})})
                page_size, after = page
                remaining = sorted((game for game in summaries if after is None or game['id'] > after),
                                   key=lambda game: game['id'])
                return self.send_json(200, {
                    'games': remaining[:page_size],
                    'next_cursor': remaining[page_size - 1]['id'] if len(remaining) > page_size else None,
                })
            match = re.match(r'^games/([^/]+)/review$', route)
            if match:
                game_id = match.group(1).lower()
                if not GAME_ID_RE.match(game_id):
                    return self.send_json(400, {'error': 'Invalid game ID'})
                review = game_review(client.game(game_id), me['user_id'])
                review['share_token'] = self.local_game_share_token(session_id, review)
                review['stored_analysis'] = self.shared_game_review(review['share_token']).get('stored_analysis')
                return self.send_json(200, review)
            return self.send_json(404, {'error': 'Unknown endpoint'})
        except CrossplayError as e:
            return self.send_json(e.status, {'error': str(e)})
        except (KeyError, ValueError, StopIteration, TypeError) as e:
            return self.send_json(502, {'error': f'Unexpected game data: {e}'})

    def handle_persistent_api(self, method, route):
        user = self.current_supabase_user(required=True)
        user_id = user['id']
        if route == 'me' and method == 'GET':
            _, client = self.current_session()
            if client is None:
                return self.send_json(409, {'error': 'Connect your NYT cookie before loading your account.'})
            return self.send_json(200, client.me())
        if route == 'games' and method == 'GET':
            page = self.game_page_parameters()
            if page is not None:
                return self.send_json(200, self.persistent_games_page(user_id, *page))
            return self.send_json(200, {'games': self.persistent_games(user_id)})
        if route == 'games/refresh' and method == 'POST':
            body = self.read_json_body() if int(self.headers.get('Content-Length') or 0) else {}
            report = {}
            games = self.refresh_persistent_games(user_id, body.get('if_stale') is True, report=report)
            stats = report.pop('stats', None)
            return self.send_json(200, {'games': games, 'refresh': report, **({'stats': stats} if stats else {})})
        match = re.match(r'^games/([^/]+)/review$', route)
        if match and method == 'GET':
            game_id = match.group(1).lower()
            if not GAME_ID_RE.match(game_id):
                return self.send_json(400, {'error': 'Invalid game ID'})
            review = self.saved_game_review(user_id, game_id)
            if review is None:
                _, client = self.current_session()
                if client is None:
                    return self.send_json(409, {'error': 'Connect your NYT cookie to import this game review.'})
                me = client.me()
                review = game_review(client.game(game_id), me['user_id'])
                self.upsert_game_review(user_id, review)
            if review.get('status') != 'completed':
                raise CrossplayError('Only finished games can be reviewed', 403)
            if not review.get('share_token'):
                review['share_token'] = self.game_share_token(user_id, game_id)
            review['stored_analysis'] = self.saved_game_analysis(user_id, game_id)
            if self.start_hosted_analysis(user_id, review) == 'running':
                review['hosted_analysis'] = 'running'
            return self.send_json(200, review)
        match = re.fullmatch(r'games/([a-z0-9]{6,32})/analysis-job', route)
        if match and method == 'GET':
            return self.send_json(200, self.hosted_analysis_status(user_id, match.group(1)))
        match = re.match(r'^games/([^/]+)/analysis$', route)
        if match and method == 'DELETE':
            game_id = match.group(1).lower()
            if not GAME_ID_RE.match(game_id):
                return self.send_json(400, {'error': 'Invalid game ID'})
            self.delete_game_analysis(user_id, game_id)
            return self.send_json(200, {'cleared': True})
        if match and method == 'PUT':
            game_id = match.group(1).lower()
            if not GAME_ID_RE.match(game_id):
                return self.send_json(400, {'error': 'Invalid game ID'})
            body = self.read_json_body(max_bytes=2097152)
            self.save_game_analysis(user_id, game_id, body)
            return self.send_json(200, {'saved': True, 'analysis_version': ANALYSIS_VERSION})
        match = re.match(r'^games/([^/]+)/favorite$', route)
        if match and method == 'PUT':
            game_id = match.group(1).lower()
            if not GAME_ID_RE.match(game_id):
                return self.send_json(400, {'error': 'Invalid game ID'})
            return self.send_json(200, {'favorite': self.save_favorite(user_id, game_id, self.read_json_body())})
        return self.send_json(404 if method in ('GET', 'POST', 'PUT', 'DELETE') else 405,
                              {'error': 'Unknown persistence endpoint'})

    def handle_token(self, method):
        if method == 'DELETE':
            if os.environ.get('VERCEL'):
                user = self.current_supabase_user(required=True)
                self.delete_nyt_cookie(user['id'])
                return self.send_json(200, {'configured': False, 'remembered': False})
            session_id = self.session_id_from_cookie()
            if session_id:
                with Handler.sessions_lock:
                    Handler.sessions.pop(session_id, None)
            return self.send_json(200, {'configured': False}, {
                'Set-Cookie': self.session_cookie('', 0),
            })
        if method != 'PUT':
            return self.send_json(405, {'error': 'Method not allowed'})
        user = self.current_supabase_user(required=True) if os.environ.get('VERCEL') else None
        body = self.read_json_body()
        value = str(body.get('nyt_s') or '').strip()
        value = re.sub(r'^NYT-S=', '', value).strip().strip('"')
        if not COOKIE_RE.match(value):
            return self.send_json(400, {
                'error': 'Paste only the NYT-S cookie value, not the full Cookie header'
            })
        client = self.client_factory(value, os.environ.get('CROSSPLAY_UA', DEFAULT_UA))
        me = client.me()  # validates the cookie before saving it
        if os.environ.get('VERCEL'):
            remember = body.get('remember', True) is True
            if remember:
                self.save_nyt_cookie(user['id'], value)
            else:
                self.delete_nyt_cookie(user['id'])
            return self.send_json(200, {'configured': True, 'remembered': remember, **me})
        previous_session_id, _ = self.current_session()
        session_id = self.save_session(client, previous_session_id)
        return self.send_json(200, {'configured': True, **me}, {
            'Set-Cookie': self.session_cookie(session_id, SESSION_TTL_SECONDS),
        })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', nargs='?', type=int, default=int(os.environ.get('PORT', '8000')))
    parser.add_argument('--mock-nyt', action='store_true',
                        help='Use synthetic NYT responses without credentials or network access')
    args = parser.parse_args()
    handler = Handler
    if args.mock_nyt:
        if os.environ.get('VERCEL'):
            parser.error('--mock-nyt is only available for local development')
        from tools.mock_nyt import MOCK_COOKIE, MockHandler
        handler = MockHandler
        print(f'MOCK NYT: synthetic data only. Connect with {MOCK_COOKIE}', flush=True)
    host = os.environ.get('HOST', '127.0.0.1')
    server = ThreadingHTTPServer((host, args.port), handler)
    print(f'Serving on {host}:{server.server_port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
