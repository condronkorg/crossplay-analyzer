#!/usr/bin/env python3
"""Exercise the real HTTP API and NYT parsing with synthetic upstream data."""

import copy
import gzip
import http.client
import io
import json
import os
import subprocess
import sys
import time
import unittest
import urllib.error
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from crossplay_server import record_ratings
from crossplay_server import CrossplayClient, CrossplayError, Handler, SESSION_COOKIE, game_review
from tools.mock_nyt import EMPTY_COOKIE, EXPIRED_COOKIE, MOCK_COOKIE, OUTAGE_COOKIE
from tools.test_support import mock_server

ROOT = Path(__file__).resolve().parent


class HostedAnalysisTest(unittest.TestCase):
    owner = 'aaaaaaaa-eeee-4444-9999-aaaaaaaaaaaa'
    generation = 'bbbbbbbb-eeee-4444-9999-bbbbbbbbbbbb'
    settings = {
        'CROSSCHECK_HOSTED_ANALYSIS_USERS': owner,
        'CROSSCHECK_ENGINE_ORIGIN': 'https://compute.example',
        'CROSSCHECK_ENGINE_TOKEN': 'engine-token',
        'CROSSCHECK_CALLBACK_ORIGIN': 'https://crosscheck.example',
        'CROSSCHECK_CALLBACK_TOKEN': 'callback-token',
    }

    def make_handler(self):
        handler = Handler.__new__(Handler)
        handler.headers = {'Host': 'localhost', 'X-Crosscheck-Workers': '1'}
        handler.send_json = Mock()
        handler.supabase_data_request = Mock()
        return handler

    @patch('crossplay_server.urllib.request.urlopen')
    def test_enqueue_sends_only_normalized_review_and_saved_work_to_worker(self, urlopen):
        handler = self.make_handler()
        handler.supabase_data_request.return_value = {
            'state': 'running', 'dispatch': True, 'generation': self.generation, 'sequence': 0,
            'stored_analysis': {'version': 'quackle-crossplay-v2', 'turn_analyses': {'new': {}}},
        }
        urlopen.return_value.__enter__.return_value.read.return_value = json.dumps({
            'generation': self.generation, 'accepted': True,
        }).encode()
        review = {'id': 'mockgame01', 'status': 'completed', 'turns': [],
                  'stored_analysis': {'version': 'quackle-crossplay-v2'}, 'share_token': 'private'}
        with patch.dict(os.environ, self.settings):
            self.assertEqual(handler.start_hosted_analysis(self.owner, review), 'running')
        url = urlopen.call_args.args[0]
        payload = json.loads(url.data)
        self.assertEqual(url.full_url, 'https://compute.example/jobs')
        self.assertEqual(payload['profile'], 1)
        self.assertEqual(payload['sequence'], 0)
        self.assertEqual(payload['generation'], self.generation)
        self.assertEqual(payload['review']['stored_analysis'], handler.supabase_data_request.return_value['stored_analysis'])
        self.assertNotIn('share_token', payload['review'])
        self.assertNotIn(self.owner, url.data.decode())
        self.assertEqual(payload['callbackUrl'],
                         'https://crosscheck.example/api/crossplay/internal/analysis/' + self.generation)

    @patch('crossplay_server.urllib.request.urlopen')
    def test_hosted_analysis_disabled_for_other_accounts(self, urlopen):
        handler = self.make_handler()
        with patch.dict(os.environ, self.settings):
            self.assertIsNone(handler.start_hosted_analysis('other-user', {'id': 'mockgame01'}))
        handler.supabase_data_request.assert_not_called()
        urlopen.assert_not_called()

    def test_no_job_starts_when_the_other_player_has_every_move_graded(self):
        handler = self.make_handler()
        handler.supabase_data_request.return_value = None
        grade = lambda name: json.dumps(['quackle-review-v1', 'review', name], separators=(',', ':'))
        review = {'id': 'mockgame01', 'turns': [{}, {}], 'stored_analysis': {
            'move_quality': None, 'turn_analyses': {grade('first'): {}}}}
        with patch.dict(os.environ, self.settings):
            for allowed in (True, False):
                handler.start_hosted_analysis(self.owner, review)
                payload = handler.supabase_data_request.call_args.kwargs['payload']
                self.assertIs(payload['allow_start'], allowed)
                review['stored_analysis']['turn_analyses'][grade('second')] = {}

    def test_callback_uses_fenced_save_and_rejects_stale_generations(self):
        handler = self.make_handler()
        handler.headers['Authorization'] = 'Bearer callback-token'
        handler.read_json_body = Mock(return_value={
            'sequence': 2, 'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {},
        })
        handler.supabase_data_request.return_value = False
        with patch.dict(os.environ, self.settings):
            handler.handle_api('POST', 'internal/analysis/' + self.generation)
        handler.supabase_data_request.assert_called_once_with('POST', 'rpc/save_crosscheck_hosted_analysis', payload={
            'job_generation': self.generation, 'job_sequence': 2, 'job_status': 'running',
            'version': 'quackle-crossplay-v2', 'snapshot': {'turn_analyses': {}},
        })
        self.assertEqual(handler.send_json.call_args.args[0], 409)

    def test_hosted_progress_transfers_results_only_after_a_new_checkpoint(self):
        handler = self.make_handler()
        handler.path = '/api/crossplay/games/mockgame01/analysis-job?after=3'
        handler.saved_game_analysis = Mock(return_value={'version': 'quackle-crossplay-v2'})
        handler.supabase_data_request.return_value = {
            'state': 'running', 'sequence': 3, 'generation': self.generation}
        with patch.dict(os.environ, self.settings):
            self.assertEqual(handler.hosted_analysis_status(self.owner, 'mockgame01'),
                             {'state': 'running', 'sequence': 3, 'generation': self.generation})
            handler.saved_game_analysis.assert_not_called()
            handler.supabase_data_request.return_value['sequence'] = 4
            self.assertEqual(handler.hosted_analysis_status(self.owner, 'mockgame01'),
                             {'state': 'running', 'sequence': 4, 'generation': self.generation,
                              'stored_analysis': {'version': 'quackle-crossplay-v2'}})
            handler.path += '&generation=' + self.owner
            handler.supabase_data_request.return_value['sequence'] = 1
            self.assertEqual(handler.hosted_analysis_status(self.owner, 'mockgame01')['stored_analysis'],
                             {'version': 'quackle-crossplay-v2'})
        self.assertEqual(handler.saved_game_analysis.call_count, 2)

    @patch('crossplay_server.urllib.request.urlopen')
    def test_a_running_job_is_joined_when_its_sample_counts_match(self, urlopen):
        handler = self.make_handler()
        with patch.dict(os.environ, self.settings):
            for started, mine, joins in ((3, 2, True), (2, 3, True), (1, 1, True), (1, 3, False), (2, 1, False)):
                handler.headers['X-Crosscheck-Workers'] = str(mine)
                handler.supabase_data_request.return_value = {'state': 'running', 'profile': started}
                with self.subTest(started=started, mine=mine):
                    self.assertEqual(handler.start_hosted_analysis(self.owner, {'id': 'mockgame01'}),
                                     'running' if joins else None)
        urlopen.assert_not_called()

    def test_no_job_reads_as_idle(self):
        handler = self.make_handler()
        handler.path = '/api/crossplay/games/mockgame01/analysis-job'
        handler.supabase_data_request.return_value = None
        with patch.dict(os.environ, self.settings):
            self.assertEqual(handler.hosted_analysis_status(self.owner, 'mockgame01'), {'state': 'idle'})

    def test_callback_requires_service_token(self):
        handler = self.make_handler()
        with patch.dict(os.environ, self.settings):
            handler.handle_api('POST', 'internal/analysis/' + self.generation)
        self.assertEqual(handler.send_json.call_args.args[0], 403)
        handler.supabase_data_request.assert_not_called()

    def test_reset_fences_the_job_and_results_in_the_same_rpc(self):
        handler = self.make_handler()
        handler.saved_review_status = Mock(return_value='completed')
        with patch.dict(os.environ, self.settings):
            handler.delete_game_analysis(self.owner, 'mockgame01')
        handler.supabase_data_request.assert_called_once_with('POST', 'rpc/reset_crosscheck_hosted_analysis',
            payload={'account_id': self.owner, 'game_id': 'mockgame01'})


class CrossplayAPITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = ExitStack()
        cls.addClassCleanup(cls.stack.close)
        cls.stack.enter_context(patch.dict(os.environ, {'VERCEL': ''}))
        # HTTP tests use http.client. Any accidental upstream request must fail.
        cls.stack.enter_context(patch('crossplay_server.urllib.request.urlopen',
                                    side_effect=AssertionError('Unexpected upstream network request')))
        cls.base_url = cls.stack.enter_context(mock_server())

    def setUp(self):
        self.cookie = ''
        with Handler.sessions_lock:
            Handler.sessions.clear()

    def request(self, method, route, body=None, headers=None, raw=False):
        parsed = urlsplit(self.base_url)
        connection = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
        self.addCleanup(connection.close)
        request_headers = {'Origin': self.base_url, 'Cookie': self.cookie}
        if body is not None and not raw:
            body = json.dumps(body)
            request_headers['Content-Type'] = 'application/json'
        request_headers.update(headers or {})
        path = route if route.startswith('/') else '/api/crossplay/' + route
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        response_headers = dict(response.getheaders())
        payload = response.read()
        if response_headers.get('Content-Type') == 'application/json':
            payload = json.loads(payload)
        return response.status, payload, response_headers

    def connect(self, cookie=MOCK_COOKIE):
        status, payload, headers = self.request('PUT', 'token', {'nyt_s': cookie})
        self.assertEqual(status, 200, payload)
        self.cookie = headers['Set-Cookie'].split(';', 1)[0]
        return payload, headers

    def test_health_and_disconnected_state(self):
        self.assertEqual(self.request('GET', '/health')[:2], (200, {'ok': True, 'mock_nyt': True}))
        self.assertEqual(self.request('GET', 'status')[:2], (200, {'configured': False}))
        for endpoint in ('me', 'games', 'games/mockgame01/review'):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(self.request('GET', endpoint)[0], 409)

    def test_connect_identity_and_cookie_privacy(self):
        payload, headers = self.connect()
        self.assertEqual(payload, {'configured': True, 'user_id': 1001, 'username': 'Demo Player',
                                   'stats': {'elo': 1234.5, 'turn_seconds': 12600.5}})
        self.assertEqual(headers['Cache-Control'], 'no-store')
        self.assertIn('HttpOnly', headers['Set-Cookie'])
        self.assertIn('SameSite=Lax', headers['Set-Cookie'])
        self.assertNotIn(MOCK_COOKIE, json.dumps([payload, headers]))
        self.assertEqual(self.request('GET', 'status')[:2], (200, {'configured': True}))
        self.assertEqual(self.request('GET', 'me')[1]['username'], 'Demo Player')

    def test_authenticated_http_refresh_reports_import_changes(self):
        rows = {}
        writes = []

        def database(method, table, params=None, payload=None, prefer=None):
            if table == 'crossplay_games' and method == 'GET':
                return [{'summary': summary} for summary in rows.values()]
            if table == 'crossplay_games' and method == 'POST':
                for row in payload:
                    rows[row['nyt_game_id']] = row['summary']
            elif table == 'crossplay_refresh_state' and method == 'POST':
                writes.append(payload)
            else:
                self.fail(f'Unexpected database call: {method} {table}')

        with patch.dict(os.environ, {'VERCEL': '1'}), patch.object(
                Handler, 'current_supabase_user', return_value={'id': 'synthetic-account'}), patch.object(
                Handler, 'supabase_data_request', side_effect=database):
            status, payload, headers = self.request('POST', 'games/refresh', {'if_stale': False},
                                                    {'X-NYT-S': MOCK_COOKIE})
            self.assertEqual(status, 200, payload)
            self.assertEqual(headers['Cache-Control'], 'no-store')
            self.assertEqual(len(payload['games']), 3)
            self.assertEqual(payload['refresh'], {'status': 'refreshed', 'fetched': 3, 'added': 3,
                'updated': 0, 'newest_timestamp': 1792238400, 'checked_at': writes[-1]['refreshed_at']})
            rows['mockactive01']['my_score'] = -1
            status, payload, _ = self.request('POST', 'games/refresh', {'if_stale': False},
                                              {'X-NYT-S': MOCK_COOKIE})
            self.assertEqual(status, 200, payload)
            self.assertEqual(payload['refresh']['added'], 0)
            self.assertEqual(payload['refresh']['updated'], 1)
            self.assertNotIn(MOCK_COOKIE, json.dumps(payload))
            self.assertEqual(payload['stats'], {'elo': 1234.5, 'turn_seconds': 12600.5})
            self.assertEqual(rows['mockgame02']['opponent_elo'], 1310.75)

    def test_the_current_rating_is_noted_on_the_newest_finished_game(self):
        game = lambda id, timestamp, **extra: {'id': id, 'status': 'completed', 'timestamp': timestamp, **extra}
        active = {**game('active', 9), 'status': 'in-progress'}
        rated = record_ratings([game('new', 3), game('old', 2), active], [game('old', 2, my_elo=1200)], {'elo': 1220})
        self.assertEqual([item.get('my_elo') for item in rated], [1220, 1200, None])
        # An older list never moves a newer game's rating, and a missing rating keeps what was noted.
        self.assertEqual(record_ratings([game('old', 2)], [game('new', 3, my_elo=1220)], {'elo': 1300}), [game('old', 2)])
        self.assertEqual(record_ratings([game('old', 2)], [game('old', 2, my_elo=1200)], None)[0]['my_elo'], 1200)

    def test_reviews_which_can_be_shared_leave_out_ratings(self):
        self.connect()
        review = self.request('GET', 'games/mockgame01/review')[1]
        self.assertNotIn('elo', json.dumps(review))
        self.assertNotIn('turn_time', json.dumps(review))

    def test_recent_games_filter_and_summaries(self):
        self.connect()
        status, payload, _ = self.request('GET', 'games')
        self.assertEqual(status, 200)
        self.assertEqual([game['id'] for game in payload['games']],
                         ['mockgame01', 'mockgame02', 'mockactive01'])
        self.assertEqual(payload['games'][0]['opponent'], 'Demo Cedar')
        self.assertEqual(payload['games'][0]['my_score'], 10)
        self.assertNotIn('game_data', json.dumps(payload))

    def test_game_pages_resume_without_omissions_and_keep_session_private(self):
        self.assertEqual(self.request('GET', 'games?page_size=1')[0], 409)
        self.connect()
        seen, cursor = [], None
        while True:
            route = 'games?page_size=1' + ('&after=' + cursor if cursor else '')
            status, page, _ = self.request('GET', route)
            self.assertEqual(status, 200, page)
            seen.extend(game['id'] for game in page['games'])
            cursor = page['next_cursor']
            if cursor is None:
                break
        self.assertEqual(seen, ['mockactive01', 'mockgame01', 'mockgame02'])
        self.assertEqual(self.request('GET', 'games?page_size=101')[0], 400)
        self.assertEqual(self.request('GET', 'games?page_size=1&after=bad!')[0], 400)
        self.connect(EMPTY_COOKIE)
        self.assertEqual(self.request('GET', 'games?page_size=1')[:2],
                         (200, {'games': [], 'next_cursor': None}))

    def test_review_reconstructs_positions_racks_scores_and_blanks(self):
        self.connect()
        status, review, _ = self.request('GET', 'games/mockgame01/review')
        self.assertEqual(status, 200, review)
        turns = review['turns']
        self.assertEqual(len(turns), 6)
        self.assertEqual([turn['mine'] for turn in turns], [True, False] * 3)
        self.assertEqual(turns[0]['grid'], ['.' * 15] * 15)
        self.assertEqual(turns[0]['grid_after'][7], '......CAT......')
        self.assertEqual(turns[0]['rack'], 'ACERSTU')
        self.assertEqual(turns[0]['bag_count'], 86)
        self.assertEqual(turns[1]['mover_score'], 0)
        self.assertEqual(turns[1]['other_score'], 5)
        self.assertEqual(turns[2]['rack'], '?EINRSU')
        self.assertEqual(turns[2]['grid_after'][7], '.....sCAT......')
        self.assertEqual(turns[3]['swapped_tiles'], 'UV')
        self.assertEqual(turns[3]['grid'], turns[3]['grid_after'])
        self.assertEqual(turns[4]['mover_score'], 10)
        self.assertEqual(turns[4]['other_score'], 4)
        for before, after in zip(turns, turns[1:]):
            self.assertEqual(before['grid_after'], after['grid'])

    def test_review_exposes_same_player_post_draw_racks_and_final_trays(self):
        fixture = json.loads((ROOT / 'tools/fixtures/nyt.json').read_text())
        game = fixture['subscription']['msgs'][0]['recent-games']['games'][0]
        players = game['game_data']['players']
        review = game_review(game, game['players'][0]['id'])
        turns = review['turns']
        for index, turn in enumerate(turns):
            later = next((value for value in turns[index + 1:] if value['mine'] == turn['mine']), None)
            if later:
                self.assertEqual(turn['rack_after'], later['rack'])
        self.assertEqual(turns[-2]['rack_after'], players[0]['tray'].replace('*', '?'))
        self.assertEqual(turns[-1]['rack_after'], players[1]['tray'].replace('*', '?'))

        missing = copy.deepcopy(game)
        missing['game_data']['players'][0].pop('tray', None)
        self.assertIsNone(game_review(missing, game['players'][0]['id'])['turns'][-2]['rack_after'])
        empty = copy.deepcopy(game)
        empty['game_data']['players'][0]['tray'] = ''
        self.assertEqual(game_review(empty, game['players'][0]['id'])['turns'][-2]['rack_after'], '')

    def test_detail_fallback_and_opponent_opens(self):
        self.connect()
        status, review, _ = self.request('GET', 'games/mockgame02/review')
        self.assertEqual(status, 200, review)
        self.assertEqual(review['opponent'], 'Demo River')
        self.assertFalse(review['turns'][0]['mine'])
        self.assertTrue(review['turns'][1]['mine'])

    def test_swap_placeholder_imports_and_saves_win_probability(self):
        from test_background_analysis import review_analysis_entry

        fixture = json.loads((ROOT / 'tools/fixtures/nyt.json').read_text())
        game = fixture['subscription']['msgs'][0]['recent-games']['games'][0]
        game['game_data']['players'][1]['plays'][1]['action'] = 'swap -- 0'
        self.connect()
        with patch.object(CrossplayClient, 'game', return_value=game):
            status, review, _ = self.request('GET', 'games/mockgame01/review')
            self.assertEqual(status, 200, review)
            turn = review['turns'][3]
            self.assertEqual(turn['action'], 'swap -- 0')
            self.assertEqual(turn['swapped_tiles'], 'UV')
            self.assertEqual(turn['score'], 0)
            self.assertEqual(turn['grid'], turn['grid_after'])

            key, result = review_analysis_entry()
            identity = json.loads(key)
            identity[2:8] = [turn[field] for field in (
                'grid', 'rack', 'mover_score', 'other_score', 'bag_count', 'final_turns_remaining')]
            identity[12:14] = [turn['action'], turn['swapped_tiles']]
            key = json.dumps(identity)
            result['bagCount'] = turn['bag_count']
            for moves in (result['moves'], result['staticMoves']):
                moves[0].update(action='exchange', position='', tiles='UV', score=0)
                moves[1].update(action='pass', position='', tiles='', score=0)
            body = {'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {key: result}}
            status, saved, _ = self.request('PUT', 'games/mockgame01/analysis', body)
            self.assertEqual(status, 200, saved)
            restored = self.request('GET', 'games/mockgame01/review')[1]
            self.assertEqual(restored['stored_analysis']['turn_analyses'][key], result)

    def test_active_foreign_missing_and_invalid_games(self):
        self.connect()
        for game_id, expected in (('mockactive01', 403), ('mockforeign01', 403),
                                  ('missing001', 404), ('bad!', 400)):
            with self.subTest(game_id=game_id):
                status, payload, _ = self.request('GET', f'games/{game_id}/review')
                self.assertEqual(status, expected, payload)
                self.assertIn('error', payload)
                self.assertNotIn('turns', payload)

    def test_empty_account(self):
        self.connect(EMPTY_COOKIE)
        self.assertEqual(self.request('GET', 'games')[:2], (200, {'games': [], 'stats': {'elo': 1234.5, 'turn_seconds': 12600.5}}))

    def test_rejected_cookie_does_not_create_session(self):
        status, payload, headers = self.request('PUT', 'token', {'nyt_s': EXPIRED_COOKIE})
        self.assertEqual(status, 401, payload)
        self.assertNotIn('Set-Cookie', headers)
        self.assertEqual(self.request('GET', 'status')[1], {'configured': False})

    def test_upstream_failure(self):
        self.connect(OUTAGE_COOKIE)
        status, payload, _ = self.request('GET', 'games')
        self.assertEqual(status, 502)
        self.assertEqual(payload, {'error': 'NYT returned HTTP 503'})

    def test_forget_removes_server_session(self):
        self.connect()
        old_cookie = self.cookie
        status, payload, headers = self.request('DELETE', 'token')
        self.assertEqual((status, payload), (200, {'configured': False}))
        self.assertIn('Max-Age=0', headers['Set-Cookie'])
        self.assertEqual(self.request('GET', 'games', headers={'Cookie': old_cookie})[0], 409)

    def test_sessions_are_isolated_rotated_and_expire(self):
        self.connect()
        old_cookie = self.cookie
        self.assertEqual(self.request('GET', 'status', headers={'Cookie': ''})[1], {'configured': False})
        self.connect()
        self.assertNotEqual(self.cookie, old_cookie)
        self.assertEqual(self.request('GET', 'status', headers={'Cookie': old_cookie})[1], {'configured': False})
        session_id = self.cookie.removeprefix(SESSION_COOKIE + '=')
        with Handler.sessions_lock:
            Handler.sessions[session_id]['expires_at'] = time.time() - 1
        self.assertEqual(self.request('GET', 'games')[0], 409)

    def test_origin_and_host_guards(self):
        for method in ('GET', 'PUT', 'POST', 'DELETE'):
            for headers in ({'Origin': 'https://untrusted.invalid'}, {'Host': 'untrusted.invalid'}):
                with self.subTest(method=method, headers=headers):
                    self.assertEqual(self.request(method, 'token', {'nyt_s': MOCK_COOKIE}, headers)[0], 403)
        self.assertEqual(self.request('PUT', 'token', {'nyt_s': MOCK_COOKIE}, {'Origin': ''})[0], 403)

    def test_invalid_bodies_and_cookie_values(self):
        for body, content_type, expected in (
                ('{', 'application/json', 400), ('[]', 'application/json', 400),
                ('{}', 'text/plain', 415), ('', 'application/json', 400),
                ('x' * 16385, 'application/json', 400)):
            with self.subTest(body=body[:15], content_type=content_type):
                self.assertEqual(self.request('PUT', 'token', body,
                                             {'Content-Type': content_type}, raw=True)[0], expected)
        for value in ('short', 'a' * 20 + '; other=value'):
            self.assertEqual(self.request('PUT', 'token', {'nyt_s': value})[0], 400)

    def test_unknown_routes_and_methods(self):
        self.connect()
        self.assertEqual(self.request('GET', 'unknown')[0], 404)
        self.assertEqual(self.request('POST', 'games')[0], 405)
        self.assertEqual(self.request('GET', 'token')[0], 405)

    def test_analysis_progress_is_reused_and_isolated_between_sessions(self):
        self.connect()
        review = self.request('GET', 'games/mockgame01/review')[1]
        payload = {'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {
            'synthetic-candidates': {'simulated': False, 'moves': [{'tiles': 'CAT'}]}}}
        self.assertEqual(self.request('PUT', 'games/mockgame01/analysis', payload)[0], 200)
        quality = {'state': 'done', 'points': []}
        self.assertEqual(self.request('PUT', 'games/mockgame01/analysis', {
            'analysis_version': 'quackle-crossplay-v2', 'move_quality': quality})[0], 200)
        saved = self.request('GET', 'games/mockgame01/review')[1]['stored_analysis']
        self.assertEqual(saved['turn_analyses'], payload['turn_analyses'])
        self.assertEqual(saved['move_quality'], quality)
        self.assertEqual(self.request('GET', 'shared/' + review['share_token'])[1]['stored_analysis'], saved)
        owner_cookie = self.cookie
        self.cookie = ''
        self.connect()
        self.assertIsNone(self.request('GET', 'games/mockgame01/review')[1]['stored_analysis'])
        self.cookie = owner_cookie
        self.assertEqual(self.request('GET', 'games/mockgame01/review')[1]['stored_analysis'], saved)

    def test_full_analysis_reset_preserves_import_and_other_games(self):
        self.connect()
        review = self.request('GET', 'games/mockgame01/review')[1]
        other = self.request('GET', 'games/mockgame02/review')[1]
        payload = {'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {
            'synthetic-candidates': {'simulated': False, 'moves': [{'tiles': 'CAT'}]}}}
        for game_id in ('mockgame01', 'mockgame02'):
            self.assertEqual(self.request('PUT', 'games/' + game_id + '/analysis', payload)[0], 200)
        status, result, _ = self.request('DELETE', 'games/mockgame01/analysis')
        self.assertEqual(status, 200, result)
        self.assertTrue(result['cleared'])
        fresh = self.request('GET', 'games/mockgame01/review')[1]
        self.assertIsNone(fresh['stored_analysis'])
        for field in ('turns', 'share_token', 'my_score', 'opponent_score'):
            self.assertEqual(fresh[field], review[field])
        self.assertIsNotNone(self.request('GET', 'games/mockgame02/review')[1]['stored_analysis'])
        self.assertEqual(self.request('DELETE', 'shared/' + review['share_token'])[0], 405)
        self.cookie = ''
        self.assertEqual(self.request('DELETE', 'games/mockgame01/analysis')[0], 409)

    def test_review_win_results_merge_and_reload_without_replacing_saved_turns(self):
        from test_background_analysis import review_analysis_entry

        self.connect()
        self.request('GET', 'games/mockgame01/review')
        key, result = review_analysis_entry()
        first = {'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {key: result}}
        self.assertEqual(self.request('PUT', 'games/mockgame01/analysis', first)[0], 200)
        second = {'analysis_version': 'quackle-crossplay-v2', 'turn_analyses': {
            'old-static-result': {'simulated': False, 'moves': [{'equity': 5}]}}}
        self.assertEqual(self.request('PUT', 'games/mockgame01/analysis', second)[0], 200)
        saved = self.request('GET', 'games/mockgame01/review')[1]['stored_analysis']['turn_analyses']
        self.assertEqual(saved, {**first['turn_analyses'], **second['turn_analyses']})
        result['moves'][0]['win'] = 5
        self.assertEqual(self.request('PUT', 'games/mockgame01/analysis', first)[0], 400)
        self.assertEqual(self.request('GET', 'games/mockgame01/review')[1]['stored_analysis']['turn_analyses'], saved)

    def test_private_files_are_not_served(self):
        for path in ('/.git/config', '/%252egit/config', '/crossplay_server.py',
                     '/tools/fixtures/nyt.json', '/tools/mock_nyt.py', '/package.json'):
            with self.subTest(path=path):
                self.assertEqual(self.request('GET', path)[0], 404)
        self.assertEqual(self.request('GET', '/')[0], 200)

    def test_mock_mode_is_rejected_on_vercel(self):
        result = subprocess.run([sys.executable, str(ROOT / 'crossplay_server.py'), '--mock-nyt'],
                                env={**os.environ, 'VERCEL': '1'}, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 2)
        self.assertIn('only available for local development', result.stderr)


class NYTTransportTest(unittest.TestCase):
    def test_recent_games_ignores_other_game_id_formats(self):
        crossplay = {'game': 'crossplay', 'id': 'syntheticgame01'}
        client = CrossplayClient(MOCK_COOKIE)
        with patch.object(client, 'get', return_value={'msgs': [{'recent-games': {
                'games': [{'game': 'other-game', 'id': 123}, crossplay]}}]}):
            self.assertEqual(client.recent_games(), [crossplay])

    def test_recent_games_requires_an_explicit_valid_snapshot(self):
        invalid = [None, [], {}, {'msgs': None}, {'msgs': {}}, {'msgs': []},
                   {'msgs': [{'unrelated-message': {}}]}, {'msgs': [None]},
                   {'msgs': [{'recent-games': None}]},
                   {'msgs': [{'recent-games': {}}]},
                   {'msgs': [{'recent-games': {'games': None}}]},
                   {'msgs': [{'recent-games': {'games': [None]}}]},
                   {'msgs': [{'recent-games': {'games': [{'game': 'crossplay'}]}}]},
                   {'msgs': [{'recent-games': {'games': [{'game': 'crossplay', 'id': 'bad!'}]}}]}]
        for body in invalid:
            with self.subTest(body=body):
                client = CrossplayClient(MOCK_COOKIE)
                with patch.object(client, 'get', return_value=body):
                    with self.assertRaisesRegex(CrossplayError, 'complete recent games list'):
                        client.recent_games()
                self.assertIsNone(client._games[1])

    def test_explicit_empty_snapshot_and_more_than_64_games_are_valid(self):
        for count in (0, 65):
            games = [{'game': 'crossplay', 'id': f'game{i:06d}'} for i in range(count)]
            client = CrossplayClient(MOCK_COOKIE)
            with patch.object(client, 'get', return_value={'msgs': [{'recent-games': {'games': games}}]}):
                self.assertEqual(client.recent_games(), games)

    def test_gzip_response_and_request_headers(self):
        response = io.BytesIO(gzip.compress(b'{"player":{"user_id":1001}}'))
        response.headers = {'Content-Encoding': 'gzip'}
        with patch('crossplay_server.urllib.request.urlopen', return_value=response) as urlopen:
            self.assertEqual(CrossplayClient(MOCK_COOKIE).me(), {'user_id': 1001, 'username': None})
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, 'https://www.nytimes.com/svc/games/player')
        self.assertEqual(request.get_header('Cookie'), 'NYT-S=' + MOCK_COOKIE)
        self.assertEqual(urlopen.call_args.kwargs['timeout'], 15)

    def test_http_and_connection_errors(self):
        for code, expected in ((401, 401), (403, 401), (404, 404), (429, 502), (503, 502)):
            with self.subTest(code=code):
                error = urllib.error.HTTPError('https://example.invalid', code, 'unavailable', {}, None)
                with patch('crossplay_server.urllib.request.urlopen', side_effect=error):
                    with self.assertRaises(CrossplayError) as caught:
                        CrossplayClient(MOCK_COOKIE).get('/svc/games/player')
                self.assertEqual(caught.exception.status, expected)
        with patch('crossplay_server.urllib.request.urlopen', side_effect=urllib.error.URLError('offline')):
            with self.assertRaisesRegex(CrossplayError, 'Could not reach NYT'):
                CrossplayClient(MOCK_COOKIE).me()


if __name__ == '__main__':
    unittest.main(verbosity=2)
