''' Tests for python.scripts.model_run_db_cli.load_configs and main, with a fake database query. '''

import argparse
from types import SimpleNamespace

import pandas as pd
import pytest

from python.scripts import model_run_db_cli
from python.solver import model_results
from python.solver.model_run import ModelRun
from python.utils.git_commit import CommitHashError

CONFIG_SET = 'test_set'


def _config_row(config_name: str) -> SimpleNamespace:
    ''' A stand-in for a model_configs row, with the columns that load_configs reads. '''
    return SimpleNamespace(id=f'id_{config_name}', config_set=CONFIG_SET, config_name=config_name)


class _FakeQuery:
    ''' Returns the given rows for any config set. Converting a row whose name starts with bad fails. '''

    rows: list[SimpleNamespace] = []

    def __init__(self, unused_environment):
        pass

    def find_model_configs_by_config_set(self, unused_config_set):
        return self.rows

    def create_polling_model_config(self, row):
        if row.config_name.startswith('bad'):
            raise ValueError(f'Database config {row.config_set}/{row.config_name} fails the check.')
        return SimpleNamespace(db_id=row.id, config_set=row.config_set, config_name=row.config_name)


@pytest.fixture(name='fake_query')
def fixture_fake_query(monkeypatch):
    ''' Replace the database query in model_run_db_cli with _FakeQuery. '''
    monkeypatch.setattr(model_run_db_cli, 'Query', _FakeQuery)
    return _FakeQuery


def test_config_set_with_only_good_configs_is_valid(fake_query, tmp_path):
    ''' Every config of a set loads, and the set is valid. '''
    fake_query.rows = [_config_row('good_1'), _config_row('good_2')]

    valid, configs = model_run_db_cli.load_configs([CONFIG_SET], str(tmp_path))

    assert valid is True
    assert [config.config_name for config in configs] == ['good_1', 'good_2']


def test_each_bad_config_in_a_set_is_reported_and_the_rest_are_checked(fake_query, tmp_path, capsys):
    ''' A config that fails does not stop the others from being checked; each failure is printed. '''
    fake_query.rows = [_config_row('bad_1'), _config_row('good_1'), _config_row('bad_2')]

    valid, configs = model_run_db_cli.load_configs([CONFIG_SET], str(tmp_path))

    assert valid is False
    assert [config.config_name for config in configs] == ['good_1']
    printed = capsys.readouterr().out
    assert 'test_set/bad_1 fails the check' in printed
    assert 'test_set/bad_2 fails the check' in printed


def test_main_exits_before_any_run_when_a_config_is_invalid(monkeypatch, tmp_path):
    ''' main stops with exit code 1, and runs no config, when any config fails to load. '''
    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: None)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (False, []))
    runs = []
    monkeypatch.setattr(model_run_db_cli, 'run_config', lambda *args, **kwargs: runs.append(args))
    args = argparse.Namespace(
        logdir=str(tmp_path), verbose=0, outtype='csv', environment='test', configs=[CONFIG_SET], concurrent=1,
    )

    with pytest.raises(SystemExit) as exit_info:
        model_run_db_cli.main(args)

    assert exit_info.value.code == 1
    assert not runs


COMMIT_HASH = 'a' * 40


class _FakePool:
    ''' Runs the work in this process, so that a test can see the calls of a concurrent run. '''

    def __init__(self, unused_size):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *unused_args):
        return False

    def imap_unordered(self, function, items):
        return map(function, items)


def _main_args(tmp_path, **changes) -> argparse.Namespace:
    ''' Arguments for main that write to the database, with any changes applied. '''
    values = {
        'logdir': str(tmp_path), 'verbose': 0, 'outtype': 'db', 'environment': 'test',
        'configs': [CONFIG_SET], 'concurrent': 1, 'allow_uncommitted': False,
    }
    return argparse.Namespace(**(values | changes))


@pytest.fixture(name='recorded_runs')
def fixture_recorded_runs(monkeypatch):
    ''' Replace the database and the solver in main, and return the commit hash of each run. '''
    config = SimpleNamespace(db_id='id_1', config_set=CONFIG_SET, config_name='good_1')
    commit_hashes = []

    def fake_run_config(*unused_args, commit_hash, **unused_kwargs):
        commit_hashes.append(commit_hash)

    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: None)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (True, [config]))
    monkeypatch.setattr(model_run_db_cli, 'run_config', fake_run_config)
    monkeypatch.setattr(model_run_db_cli, 'Pool', _FakePool)
    return commit_hashes


@pytest.mark.parametrize('concurrent', [1, 2])
@pytest.mark.parametrize('allow_uncommitted', [False, True])
def test_main_gives_the_commit_hash_to_each_database_run(
    recorded_runs, monkeypatch, tmp_path, concurrent, allow_uncommitted,
):
    ''' main reads the commit once, passes the override on, and gives the hash to the run. '''
    overrides = []

    def fake_get_run_commit_hash(allow_uncommitted):
        overrides.append(allow_uncommitted)
        return COMMIT_HASH

    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', fake_get_run_commit_hash)

    model_run_db_cli.main(_main_args(tmp_path, concurrent=concurrent, allow_uncommitted=allow_uncommitted))

    assert recorded_runs == [COMMIT_HASH]
    assert overrides == [allow_uncommitted]


def test_main_stops_before_it_loads_configs_when_the_commit_is_not_known(
    recorded_runs, monkeypatch, tmp_path, capsys,
):
    ''' A commit error is printed, and main exits with code 1 before it reads the database. '''
    def fail(**unused_kwargs):
        raise CommitHashError('python/solver.py has a change')

    loads = []
    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', fail)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *args: loads.append(args))

    with pytest.raises(SystemExit) as exit_info:
        model_run_db_cli.main(_main_args(tmp_path))

    assert exit_info.value.code == 1
    assert 'python/solver.py has a change' in capsys.readouterr().out
    assert not loads
    assert not recorded_runs


def test_main_does_not_check_the_commit_for_csv_output(recorded_runs, monkeypatch, tmp_path):
    ''' A run that writes CSV files creates no model_runs row, so it needs no commit. '''
    def fail(**unused_kwargs):
        raise AssertionError('the commit was checked')

    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', fail)

    model_run_db_cli.main(_main_args(tmp_path, outtype='csv'))

    assert recorded_runs == [None]


def test_run_config_writes_the_commit_hash_to_the_model_runs_row(monkeypatch):
    ''' The hash given to run_config reaches create_model_run. Only the solver and the database are fake. '''
    created_runs = []

    class FakeRunQuery:
        ''' Records the values of each new model_runs row. '''

        def create_model_run(self, **values):
            created_runs.append(values)
            return SimpleNamespace(id='run_1', success=False)

        def commit(self):
            pass

    empty = pd.DataFrame()
    for name, value in {
        '_query': FakeRunQuery(),
        'run_setup': SimpleNamespace(distance_data_set_id='distance_set_1'),
        'result_df': empty, 'demographic_prec': empty, 'demographic_res': empty, 'demographic_ede': empty,
    }.items():
        monkeypatch.setattr(ModelRun, name, value)
    for name in ('import_edes', 'import_results', 'import_precinct_distances', 'import_residence_distances'):
        monkeypatch.setattr(model_results.imports, name, lambda *args, **kwargs: SimpleNamespace(success=True))
    config = SimpleNamespace(db_id='id_1', config_set=CONFIG_SET, config_name='good_1', environment=None)

    model_run_db_cli.run_config(config, commit_hash=COMMIT_HASH)

    assert [run['commit_hash'] for run in created_runs] == [COMMIT_HASH]
