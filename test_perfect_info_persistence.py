"""Strict, separate Perfect Info candidate persistence with synthetic states."""
import copy
import json
import unittest

from crossplay_server import ANALYSIS_VERSION, CrossplayError, Handler
from test_hindsight_persistence import entry as hindsight_entry, state_for

MODEL = 'perfect-info-move-v1'
POLICY = 'crossplay-endgame-v3'


def entry(state=None, samples=192, moves=None):
    state = state or state_for()
    moves = moves or [['pass', '', '', 0], ['place', '15A', 'A', 1]]
    moves = sorted(moves, key=lambda move: json.dumps(move, separators=(',', ':')))
    identity = [MODEL, state, moves, samples, POLICY]
    seed = 2166136261
    for char in json.dumps([MODEL, state, POLICY], separators=(',', ':')):
        seed = ((seed ^ ord(char)) * 16777619) & 0xffffffff
    terminal = state['bagCount'] <= 21
    result = {'error': '', 'informationModel': MODEL, 'policyVersion': POLICY,
              'actor': state['toMove'], 'seed': seed, 'samples': samples,
              'completed': samples, 'iterationsRequested': samples, 'iterationsCompleted': samples,
              'offset': 0, 'simulated': True, 'plies': -1 if terminal else 2,
              'playToEnd': terminal, 'simulationMode': 'play-to-end' if terminal else '2-ply',
              'winModel': 'terminal' if terminal else 'bogowin',
              'bagCount': state['bagCount'], 'finalTurnsRemaining': state['finalTurnsRemaining'],
              'candidateCount': len(moves), 'totalPlayaheads': samples * len(moves),
              'moves': [{'move': dict(zip(('action', 'position', 'tiles', 'score'), move)),
                         'winSum': samples / 4, 'win': .25, 'samples': samples,
                         'terminalSamples': samples if terminal else 0} for move in moves]}
    return identity, result


def save(identity, result, **extra):
    body = {'analysis_version': ANALYSIS_VERSION,
            'turn_analyses': {json.dumps(identity, separators=(',', ':')): result}, **extra}
    return Handler.validate_game_analysis(body)


class PerfectInfoPersistenceTest(unittest.TestCase):
    def assert_invalid(self, identity, result):
        with self.assertRaises(CrossplayError):
            save(identity, result)

    def test_both_actors_profiles_and_cutoff_preserve_mover_probability(self):
        for bag, profiles in ((0, (64, 277)), (1, (64, 192)), (7, (64, 192)),
                              (8, (64, 128, 192)), (21, (64, 128, 192)), (22, (64, 277))):
            for actor in (0, 1):
                for samples in profiles:
                    state = state_for(bag)
                    state['toMove'] = actor
                    if actor:
                        state['racks'].reverse()
                    for final in ((1, 2) if bag == 0 else (0,)):
                        state['finalTurnsRemaining'] = final
                        identity, result = entry(state, samples)
                        with self.subTest(bag=bag, actor=actor, samples=samples, final=final):
                            saved = save(identity, result)
                            self.assertEqual(next(iter(saved['turn_analyses'].values()))['moves'][0]['win'], .25)

    def test_physical_blank_exchange_and_result_permutation(self):
        moves = [['place', '15A', 'a', 0], ['place', 'A15', 'A', 1],
                 ['pass', '', '', 0], ['exchange', '', '?A', 0]]
        identity, result = entry(moves=moves)
        result['moves'].reverse()
        save(identity, result)

    def test_new_cache_coexists_with_old_raw_caches_and_completed_grades(self):
        from test_background_analysis import review_analysis_entry
        old_key, old_result = review_analysis_entry()
        h_key, h_result = hindsight_entry()
        identity, result = entry()
        quality = {'state': 'done', 'evaluation': 'win-probability-v1', 'points': []}
        body = {'analysis_version': ANALYSIS_VERSION, 'move_quality': quality,
                'turn_analyses': {old_key: old_result, h_key: h_result,
                                  json.dumps(identity, separators=(',', ':')): result}}
        self.assertEqual(Handler.validate_game_analysis(body)['turn_analyses'], body['turn_analyses'])
        save(identity, result, move_quality={'state': 'error', 'evaluation': 'win-probability-v1',
             'points': [{'category': 'unrated', 'loss': None, 'retryable': True, 'reason': 'Failed.'}]})

    def test_rejects_wrong_metadata_counts_partial_results_and_old_policy(self):
        identity, result = entry()
        changes = [{'actor': 1}, {'actor': False}, {'bagCount': 20}, {'finalTurnsRemaining': False},
                   {'seed': result['seed'] ^ 1}, {'seed': True}, {'informationModel': 'hindsight-state-v1'},
                   {'policyVersion': 'old-policy'}, {'plies': 2}, {'playToEnd': False},
                   {'simulationMode': '2-ply'}, {'winModel': 'bogowin'}, {'samples': 191},
                   {'completed': True}, {'iterationsRequested': 191}, {'iterationsCompleted': 191},
                   {'offset': 16}, {'simulated': False}, {'error': 'Failed.'},
                   {'candidateCount': 1}, {'totalPlayaheads': 192}, {'moves': []}]
        for change in changes:
            with self.subTest(change=change):
                self.assert_invalid(identity, {**result, **change})

    def test_rejects_bad_move_sums_samples_and_terminal_counts(self):
        identity, result = entry()
        for change in ({'winSum': float('nan')}, {'winSum': float('inf')}, {'winSum': -1},
                       {'winSum': 193}, {'winSum': True}, {'win': .5}, {'win': True},
                       {'samples': 191}, {'samples': True}, {'terminalSamples': 191},
                       {'terminalSamples': True}, {'terminalSamples': 193}, {'move': None}):
            bad = copy.deepcopy(result)
            bad['moves'][0].update(change)
            with self.subTest(change=change):
                self.assert_invalid(identity, bad)
        identity, result = entry(state_for(22), 277)
        for value in (-1, 278, False):
            bad = copy.deepcopy(result)
            bad['moves'][0]['terminalSamples'] = value
            self.assert_invalid(identity, bad)

    def test_rejects_duplicate_missing_or_extraneous_results(self):
        identity, result = entry()
        bad = copy.deepcopy(result)
        bad['moves'][1] = copy.deepcopy(bad['moves'][0])
        self.assert_invalid(identity, bad)
        bad = copy.deepcopy(result)
        bad['moves'][0]['move']['score'] += 1
        self.assert_invalid(identity, bad)
        for moves in (result['moves'][:1], result['moves'] * 2, [None, result['moves'][1]]):
            self.assert_invalid(identity, {**result, 'moves': moves})

    def test_rejects_noncanonical_or_malformed_identity(self):
        identity, result = entry()
        for bad in (None, {}, identity[:-1], identity + ['extra'],
                    [MODEL, identity[1], identity[2], True, POLICY],
                    [MODEL, identity[1], identity[2], 65, POLICY],
                    [MODEL, identity[1], identity[2], 192, 'old-policy']):
            self.assert_invalid(bad, result)
        for moves in ([], identity[2][::-1], identity[2] * 2, {}, [None],
                      [['pass', '', '', False]], [['pass', '', '']],
                      [['pass', '', '', 0, 'extra']]):
            bad = copy.deepcopy(identity)
            bad[2] = moves
            self.assert_invalid(bad, result)

    def test_rejects_unknown_pending_or_physically_impossible_state(self):
        for change in ({'pendingDraw': None}, {'futureRack': 'ABCDEFG'}, {'toMove': True},
                       {'bagCount': 20}, {'finalTurnsRemaining': 1}, {'scores': [True, 1]},
                       {'racks': ['?ACERST', '?ACERST']}, {'racks': ['ACERST?', 'DGILNOU']},
                       {'racks': ['ACERST', 'DGILNOU']}):
            state = {**state_for(), **change}
            identity, result = entry(state)
            with self.subTest(change=change):
                self.assert_invalid(identity, result)
        state = state_for(4, ('ACER', 'DGILNOU'), {'player': 0, 'count': 3, 'returnedTiles': ''})
        identity, result = entry(state)
        self.assert_invalid(identity, result)

    def test_rejects_illegal_physical_candidates(self):
        for move in (['PASS', '', '', 0], ['pass', '', '', 1], ['pass', '15A', '', 0],
                     ['pass', '', 'A', 0], ['exchange', '', '', 0], ['exchange', '', 'A?', 0],
                     ['exchange', '', 'Z', 0], ['exchange', '', 'A', 1],
                     ['place', '015A', 'A', 1], ['place', '16A', 'A', 1],
                     ['place', '15O', 'AA', 1], ['place', '15A', '.', 1],
                     ['place', '15A', 'Z', 1], ['place', '15A', '?', 0],
                     ['place', '15A', 'aa', 1], ['place', '1A', '.', 1],
                     ['place', '1A', 'Z', 1], ['place', '15A', 'A', -1],
                     ['place', '15A', 'A', True], ['place', '15A', 'A', 1.5]):
            identity, result = entry(moves=[move])
            with self.subTest(move=move):
                self.assert_invalid(identity, result)
        for bag, tiles, samples in ((0, 'A', 277), (1, 'AC', 192)):
            identity, result = entry(state_for(bag), samples, [['exchange', '', tiles, 0]])
            self.assert_invalid(identity, result)

    def test_rejects_unsupported_profiles_at_each_horizon(self):
        for bag, samples in ((0, 192), (1, 277), (7, 128), (8, 277), (21, 277), (22, 192)):
            identity, result = entry(state_for(bag), samples)
            self.assert_invalid(identity, result)

    def test_compact_32_candidate_key_and_body_limits(self):
        moves = [['place', '15A', 'A', score] for score in range(32)]
        identity, result = entry(moves=moves)
        key = json.dumps(identity, separators=(',', ':'))
        self.assertLessEqual(len(key), 2048)
        save(identity, result)
        identity, result = entry(moves=moves + [['pass', '', '', 0]])
        self.assert_invalid(identity, result)


if __name__ == '__main__':
    unittest.main()
