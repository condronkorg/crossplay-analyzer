"""Run the checked-in migrations in a temporary Postgres and share one game between two accounts."""

from concurrent.futures import ThreadPoolExecutor
import glob
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


MIGRATIONS = sorted((Path(__file__).parent / 'supabase/migrations').glob('*.sql'))
SHARED = '20261230000000_shared_game_analysis.sql'
JOB_PER_GAME = '20261231000000_hosted_job_per_game.sql'
ALICE = '00000000-0000-0000-0000-000000000001'
BOB = '00000000-0000-0000-0000-000000000002'
CAROL = '00000000-0000-0000-0000-000000000003'
VERSION = 'quackle-crossplay-v2'


def postgres_bin():
    found = shutil.which('initdb')
    places = [os.path.dirname(found)] if found else []
    places += sorted(glob.glob('/usr/lib/postgresql/*/bin') + glob.glob('/opt/homebrew/opt/postgresql@*/bin'), reverse=True)
    return next((place for place in places if os.path.exists(place + '/initdb') and os.path.exists(place + '/psql')), None)


BIN = postgres_bin()


@unittest.skipUnless(BIN, 'Postgres is not installed')
class SharedAnalysisDatabaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A socket path has a short length limit, so this stays out of the default temporary folder.
        cls.folder = tempfile.mkdtemp(prefix='xp-pg-', dir='/tmp')
        cls.addClassCleanup(shutil.rmtree, cls.folder, ignore_errors=True)
        data = cls.folder + '/data'
        subprocess.run([BIN + '/initdb', '-D', data, '-U', 'postgres', '-A', 'trust', '--no-sync', '--locale=C', '-E', 'UTF8'],
                       check=True, capture_output=True)
        subprocess.run([BIN + '/pg_ctl', '-D', data, '-w', '-l', cls.folder + '/log', '-o',
                        "-c listen_addresses='' -c fsync=off -k " + cls.folder, 'start'], check=True, capture_output=True,
                       env={**os.environ, 'LC_ALL': 'C'})  # macOS refuses to start without a locale
        cls.addClassCleanup(subprocess.run, [BIN + '/pg_ctl', '-D', data, '-m', 'immediate', 'stop'], capture_output=True)
        cls.run_sql('create role anon; create role authenticated; create role service_role bypassrls;', 'postgres')

    @classmethod
    def run_sql(cls, sql, database, check=True):
        result = subprocess.run([BIN + '/psql', '-h', cls.folder, '-U', 'postgres', '-d', database, '-XAtq',
                                 '-v', 'ON_ERROR_STOP=1'], input=sql, capture_output=True, text=True)
        if check and result.returncode:
            raise AssertionError(result.stderr)
        return result

    def setUp(self):
        self.database = 'test_' + self._testMethodName[-40:]
        self.run_sql(f'create database "{self.database}"', 'postgres')
        self.run_sql('create schema auth; create table auth.users (id uuid primary key);'
                     'grant usage on schema public to anon, authenticated, service_role;', self.database)
        for migration in MIGRATIONS:
            if migration.name < SHARED:
                self.run_sql(migration.read_text(), self.database)
        for user in (ALICE, BOB, CAROL):
            self.sql(f"insert into auth.users values ('{user}')", role='postgres')
        for user in (ALICE, BOB):
            self.sql(f"""insert into crossplay_games (user_id, nyt_game_id, summary, review)
                         values ('{user}', 'game0001', '{{}}', '{{"status":"completed"}}')""")

    def migrate(self, start=SHARED, before='~'):
        for migration in MIGRATIONS:
            if start <= migration.name < before:
                self.run_sql(migration.read_text(), self.database)

    def sql(self, statement, role='service_role', check=True):
        return self.run_sql(f'set role {role};\n{statement};', self.database, check).stdout.strip()

    def save(self, user, check=True, **snapshot):
        return self.run_sql(f"set role service_role; select save_crossplay_analysis('{user}', 'game0001', '{VERSION}', "
                            f"$json${json.dumps(snapshot)}$json$);", self.database, check)

    def load(self, user):
        value = self.sql(f"select load_crossplay_analysis('{user}', 'game0001', '{VERSION}')")
        return json.loads(value) if value else None

    def shared_rows(self):
        return int(self.sql('select count(*) from shared_game_analyses'))

    def test_both_players_share_results_but_not_summaries(self):
        self.migrate()
        self.assertIsNone(self.load(ALICE))
        self.save(ALICE, turn_analyses={'a': {'win': 1}}, move_quality={'state': 'done', 'points': []})
        self.save(BOB, turn_analyses={'b': {'win': 2}})
        both = {'a': {'win': 1}, 'b': {'win': 2}}
        self.assertEqual(self.load(ALICE), {'version': VERSION, 'win_trend': None, 'turn_analyses': both,
                                            'move_quality': {'state': 'done', 'points': []}})
        self.assertEqual(self.load(BOB), {'version': VERSION, 'win_trend': None, 'turn_analyses': both, 'move_quality': None})

    def test_a_saved_result_is_never_replaced(self):
        self.migrate()
        self.save(ALICE, turn_analyses={'a': {'win': 1}})
        self.save(BOB, turn_analyses={'a': {'win': 99}, 'b': {'win': 2}})
        self.assertEqual(self.load(ALICE)['turn_analyses'], {'a': {'win': 1}, 'b': {'win': 2}})

    def test_accounts_without_the_game_can_neither_read_nor_write(self):
        self.migrate()
        self.save(ALICE, turn_analyses={'a': {'win': 1}})
        self.assertIsNone(self.load(CAROL))
        self.assertIn('foreign key', self.save(CAROL, check=False, turn_analyses={'c': {}}).stderr)
        self.assertEqual(self.load(ALICE)['turn_analyses'], {'a': {'win': 1}})
        for role in ('anon', 'authenticated'):
            for statement in ('select * from shared_game_analyses',
                              f"select load_crossplay_analysis('{ALICE}', 'game0001', '{VERSION}')"):
                denied = self.run_sql(f'set role {role}; {statement};', self.database, check=False)
                self.assertIn('permission denied', denied.stderr)

    def test_the_migration_merges_what_both_players_saved(self):
        self.save(ALICE, turn_analyses={'same': {'win': 1}, 'a': {}}, win_trend={'state': 'done'})
        self.save(BOB, turn_analyses={'same': {'win': 2}, 'b': {}})
        self.migrate()
        self.assertEqual(self.load(ALICE)['turn_analyses'], {'same': {'win': 1}, 'a': {}, 'b': {}})
        self.assertEqual(self.load(ALICE)['win_trend'], {'state': 'done'})
        self.assertIsNone(self.load(BOB)['win_trend'])

    def test_hosted_jobs_start_from_and_save_to_shared_results(self):
        self.migrate()
        self.save(BOB, turn_analyses={'b': {}})
        claim = json.loads(self.sql(f"select claim_crosscheck_hosted_analysis('{ALICE}', 'game0001', 1, '{VERSION}', true)"))
        self.assertEqual(claim['stored_analysis']['turn_analyses'], {'b': {}})
        saved = self.sql(f"""select save_crosscheck_hosted_analysis('{claim['generation']}', 1, 'complete', '{VERSION}',
                             '{{"turn_analyses":{{"hosted":{{}}}}}}')""")
        self.assertEqual(saved, 't')
        self.assertEqual(self.load(BOB)['turn_analyses'], {'b': {}, 'hosted': {}})

    def claim(self, user, allow_start=True):
        value = self.sql(f"select claim_crosscheck_hosted_analysis('{user}', 'game0001', 2, '{VERSION}', {allow_start})")
        return json.loads(value) if value else None

    def job(self, user):
        value = self.sql(f"select read_crosscheck_hosted_job('{user}', 'game0001')")
        return json.loads(value) if value else None

    def checkpoint(self, generation, sequence, status='running', **snapshot):
        return self.sql(f"""select save_crosscheck_hosted_analysis('{generation}', {sequence}, '{status}', '{VERSION}',
                            $json${json.dumps(snapshot)}$json$)""") == 't'

    def test_both_players_follow_one_hosted_job(self):
        self.migrate()
        generation = self.claim(ALICE)['generation']
        self.assertEqual(self.claim(BOB), {'state': 'running', 'profile': 2})
        self.assertTrue(self.checkpoint(generation, 1, 'complete', turn_analyses={'a': {}}, move_quality={'state': 'done'}))
        done = {'state': 'complete', 'sequence': 1, 'generation': generation}
        self.assertEqual([self.job(ALICE), self.job(BOB), self.job(CAROL)], [done, done, None])
        self.assertEqual(self.load(BOB)['turn_analyses'], {'a': {}})
        # The run's summary is from Alice's side.
        self.assertEqual(self.load(ALICE)['move_quality'], {'state': 'done'})
        self.assertIsNone(self.load(BOB)['move_quality'])
        self.assertIsNone(self.claim(CAROL))

    def test_simultaneous_claims_start_one_job(self):
        self.migrate()
        with ThreadPoolExecutor(8) as threads:
            claims = list(threads.map(self.claim, [ALICE, BOB] * 4))
        self.assertEqual(sum('dispatch' in claim for claim in claims), 1)
        self.assertEqual({claim['state'] for claim in claims}, {'running'})

    def test_the_other_player_can_take_over_an_expired_job(self):
        self.migrate()
        old = self.claim(ALICE)['generation']
        self.sql("update crosscheck_analysis_jobs set expires_at = now() - interval '1 second'")
        self.assertEqual(self.job(BOB)['state'], 'failed')
        self.assertIsNone(self.claim(BOB, allow_start=False))
        new = self.claim(BOB)['generation']
        self.assertNotEqual(new, old)
        self.assertFalse(self.checkpoint(old, 1, turn_analyses={'late': {}}))
        self.assertTrue(self.checkpoint(new, 1, move_quality={'state': 'done'}))
        self.assertEqual(self.load(BOB)['move_quality'], {'state': 'done'})

    def test_either_player_clearing_stops_the_job(self):
        self.migrate()
        generation = self.claim(ALICE)['generation']
        self.sql(f"select reset_crosscheck_hosted_analysis('{CAROL}', 'game0001')")
        self.assertIsNotNone(self.job(ALICE))
        self.sql(f"select reset_crosscheck_hosted_analysis('{BOB}', 'game0001')")
        self.assertIsNone(self.job(ALICE))
        self.assertFalse(self.checkpoint(generation, 1, turn_analyses={'late': {}}))
        self.assertEqual(self.shared_rows(), 0)

    def test_a_rejected_dispatch_fails_the_job_only_before_its_first_save(self):
        self.migrate()
        generation = self.claim(ALICE)['generation']
        self.checkpoint(generation, 1)
        self.sql(f"select release_crosscheck_hosted_analysis('{generation}')")
        self.assertEqual(self.job(BOB)['state'], 'running')
        self.sql('update crosscheck_analysis_jobs set sequence = 0')
        self.sql(f"select release_crosscheck_hosted_analysis('{generation}')")
        self.assertEqual(self.job(BOB)['state'], 'failed')

    def test_the_migration_keeps_the_live_job(self):
        self.migrate(before=JOB_PER_GAME)
        self.claim(ALICE)
        self.sql("update crosscheck_analysis_jobs set state = 'complete', expires_at = now() + interval '1 day'")
        live = self.claim(BOB)['generation']
        self.migrate(start=JOB_PER_GAME)
        self.assertEqual(self.job(ALICE), {'state': 'running', 'sequence': 0, 'generation': live})

    def test_clearing_removes_shared_results_and_only_own_summaries(self):
        self.migrate()
        for user in (ALICE, BOB):
            self.save(user, turn_analyses={'a': {}}, win_trend={'state': 'done'})
        self.sql(f"select reset_crosscheck_hosted_analysis('{CAROL}', 'game0001')")
        self.assertEqual(self.shared_rows(), 1)
        self.sql(f"select reset_crosscheck_hosted_analysis('{ALICE}', 'game0001')")
        self.assertIsNone(self.load(ALICE))
        self.assertEqual(self.load(BOB)['win_trend'], {'state': 'done'})
        self.assertEqual(self.load(BOB)['turn_analyses'], {})

    def test_results_go_with_the_last_account_that_has_the_game(self):
        self.migrate()
        self.save(ALICE, turn_analyses={'a': {}})
        self.sql(f"delete from auth.users where id = '{ALICE}'", role='postgres')
        self.assertEqual(self.load(BOB)['turn_analyses'], {'a': {}})
        self.sql(f"delete from auth.users where id = '{BOB}'", role='postgres')
        self.assertEqual(self.shared_rows(), 0)


if __name__ == '__main__':
    unittest.main()
