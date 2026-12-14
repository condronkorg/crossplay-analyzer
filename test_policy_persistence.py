"""Private Best terminal estimates keep policy and completion provenance."""
import copy
import json
import unittest

from crossplay_server import ANALYSIS_VERSION, CrossplayError, Handler
from test_hindsight_persistence import entry as hindsight_entry, state_for

MODEL = 'private-best-state-v1'
POLICY = MODEL + '/crossplay-endgame-v3/terminal-v1'
POLICY_ID = '0123456789abcdef0123456789abcdef'


def entry(state=None, samples=192, policy_id=POLICY_ID):
    state = state or state_for()
    _, result = hindsight_entry(state, samples)
    identity = [MODEL, state, samples, POLICY, policy_id]
    seed = 2166136261
    for char in json.dumps([MODEL, state, POLICY, policy_id], separators=(',', ':')):
        seed = ((seed ^ ord(char)) * 16777619) & 0xffffffff
    result.update(informationModel=MODEL, policyVersion=POLICY, policyId=policy_id,
                  seed=seed, plies=-1, playToEnd=True, simulationMode='play-to-end',
                  terminalSamples=samples)
    return json.dumps(identity, separators=(',', ':')), result


def save_entry(key, result):
    return Handler.validate_game_analysis({'analysis_version': ANALYSIS_VERSION,
                                          'turn_analyses': {key: result}})


class PolicyPersistenceTest(unittest.TestCase):
    def test_full_terminal_results_save_for_all_settled_bag_profiles(self):
        for bag, profiles in ((0, (64, 277)), (5, (64, 192)), (21, (64, 128, 192)),
                              (22, (64, 277)), (86, (64, 277))):
            for samples in profiles:
                with self.subTest(bag=bag, samples=samples):
                    key, result = entry(state_for(bag), samples)
                    saved = save_entry(key, result)
                    self.assertEqual(saved['turn_analyses'][key]['terminalSamples'], samples)
        pending = state_for(4, ('ACER', 'DGILNOU'),
                            {'player': 0, 'count': 3, 'returnedTiles': ''})
        key, result = entry(pending)
        self.assertEqual(save_entry(key, result)['turn_analyses'][key]['settledBagCount'], 1)

    def test_policy_summaries_save_with_independent_move_quality_completion(self):
        failed_quality = {'state': 'error', 'evaluation': 'win-probability-v1', 'points': [
            {'category': 'unrated', 'loss': None, 'reason': 'Failed.', 'retryable': True}]}
        done_quality = {'state': 'done', 'evaluation': 'win-probability-v1', 'points': []}
        summary = {'state': 'done', 'informationModel': MODEL, 'evaluation': POLICY,
                   'policyId': POLICY_ID, 'points': []}
        for trend, quality in ((summary, failed_quality), ({**summary, 'state': 'error'}, done_quality),
                               (summary, None)):
            body = {'analysis_version': ANALYSIS_VERSION, 'win_trend': trend}
            if quality:
                body['move_quality'] = quality
            self.assertEqual(Handler.validate_game_analysis(body)['win_trend'], trend)

    def test_result_rejects_wrong_provenance_or_partial_simulation(self):
        key, result = entry(state_for(22), 277)
        for field, wrong in (('informationModel', 'hindsight-state-v1'),
                             ('policyVersion', 'crossplay-endgame-v3'),
                             ('policyId', 'f' * 32), ('policyId', None),
                             ('seed', result['seed'] ^ 1), ('seed', True),
                             ('plies', 2), ('playToEnd', False), ('simulationMode', '2-ply'),
                             ('terminalSamples', 276), ('samples', 276), ('completed', 276),
                             ('iterationsRequested', 276), ('iterationsCompleted', 276),
                             ('offset', 1), ('settledBagCount', 21), ('win', .6),
                             ('winSum', float('nan')), ('simulated', False)):
            with self.subTest(field=field, wrong=wrong), self.assertRaises(CrossplayError):
                save_entry(key, {**result, field: wrong})

    def test_identity_rejects_wrong_model_policy_id_seed_and_unconserved_state(self):
        key, result = entry()
        identity = json.loads(key)
        for index, value in ((0, 'hindsight-state-v1'), (2, 277), (2, True),
                             (3, 'crossplay-endgame-v3'), (4, 'f' * 32), (4, 'F' * 32),
                             (4, 'f' * 31), (4, None)):
            changed = copy.deepcopy(identity)
            changed[index] = value
            with self.subTest(index=index, value=value), self.assertRaises(CrossplayError):
                save_entry(json.dumps(changed), result)
        changed = copy.deepcopy(identity)
        changed[1]['bagCount'] = 20
        with self.assertRaises(CrossplayError):
            save_entry(json.dumps(changed), result)
        for changed in (identity[:-1], identity + ['extra']):
            with self.assertRaises(CrossplayError):
                save_entry(json.dumps(changed), result)

    def test_summary_rejects_stale_or_incomplete_policy_provenance(self):
        summary = {'state': 'done', 'informationModel': MODEL, 'evaluation': POLICY,
                   'policyId': POLICY_ID, 'points': []}
        invalid = [{**summary, field: value} for field, value in (
            ('informationModel', 'hindsight-state-v1'), ('evaluation', MODEL),
            ('policyId', None), ('policyId', 'F' * 32), ('policyId', 'f' * 31),
            ('state', 'running'), ('points', None))]
        invalid += [{key: value for key, value in summary.items() if key != field}
                    for field in ('informationModel', 'evaluation', 'policyId')]
        invalid.append({**summary, 'state': 'error', 'points': [{'actual': True}]})
        for trend in invalid:
            with self.subTest(trend=trend), self.assertRaises(CrossplayError):
                Handler.validate_game_analysis({'analysis_version': ANALYSIS_VERSION,
                                                'win_trend': trend})

    def test_direct_validator_rejects_nonobject_result(self):
        key, _ = entry()
        for result in (None, [], 'invalid'):
            with self.subTest(result=result), self.assertRaises(CrossplayError):
                Handler.validate_private_best_result(json.loads(key), result)

    def test_current_and_legacy_caches_save_together(self):
        old_key, old_result = hindsight_entry()
        key, result = entry()
        entries = {old_key: old_result, key: result}
        body = {'analysis_version': ANALYSIS_VERSION, 'turn_analyses': entries}
        self.assertEqual(Handler.validate_game_analysis(body)['turn_analyses'], entries)


if __name__ == '__main__':
    unittest.main()
