''' Tests for python.scripts.model_run_db_cli.load_configs and main, with a fake database query. '''

import argparse
from multiprocessing.pool import ThreadPool
from types import SimpleNamespace

import pandas as pd
import pytest

from python.scripts import model_run_db_cli
from python.solver import model_results
from python.solver.model_run import ModelRun, OUT_TYPE_CSV, OUT_TYPE_DB
from python.utils.environments import Environment
from python.utils.git_commit import RunRecordError

CONFIG_SET = 'test_set'
COMMIT_HASH = 'a' * 40
USERNAME = 'test_user'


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


def _replace_git(monkeypatch):
    ''' Give main a username and a commit hash without asking git. '''
    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', lambda **unused_kwargs: COMMIT_HASH)
    monkeypatch.setattr(model_run_db_cli, 'get_run_username', lambda: USERNAME)


@pytest.fixture(name='main_runs')
def fixture_main_runs(monkeypatch):
    ''' Give main one good config and a test environment, and return the list of the runs that it starts. '''
    environment = Environment(project='test-project', dataset='test_dataset')
    config = SimpleNamespace(db_id='id_good', config_set=CONFIG_SET, config_name='good')
    _replace_git(monkeypatch)
    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: environment)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (True, [config]))
    runs = []

    def _run_config(*args, **unused_kwargs):
        runs.append(args)
        return (f'{CONFIG_SET}/good', True)

    monkeypatch.setattr(model_run_db_cli, 'run_config', _run_config)
    return runs


@pytest.fixture(name='upload_runs')
def fixture_upload_runs(monkeypatch):
    '''
    Give main two good configs and one whose upload fails, with tables that match, and return the list of
    the names of the configs that it runs.
    '''
    configs = [
        SimpleNamespace(db_id=f'id_{config_name}', config_set=CONFIG_SET, config_name=config_name)
        for config_name in ('good_1', 'failed', 'good_2')
    ]
    _replace_git(monkeypatch)
    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: None)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (True, configs))
    monkeypatch.setattr(model_run_db_cli, 'find_run_table_problems', lambda unused_environment: [])
    # Threads stand in for processes, which cannot use the fake run_config.
    monkeypatch.setattr(model_run_db_cli, 'Pool', ThreadPool)
    runs = []

    def _run_config(config, *unused_args, **unused_kwargs):
        runs.append(config.config_name)
        return (f'{config.config_set}/{config.config_name}', config.config_name != 'failed')

    monkeypatch.setattr(model_run_db_cli, 'run_config', _run_config)
    return runs


def _main_args(
    logdir: str, outtype: str, concurrent: int=1, allow_uncommitted: bool=False,
) -> argparse.Namespace:
    ''' The command line arguments, for one run at a time by default. '''
    return argparse.Namespace(
        logdir=logdir, verbose=0, outtype=outtype, environment='test', configs=[CONFIG_SET], concurrent=concurrent,
        allow_uncommitted=allow_uncommitted,
    )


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


@pytest.fixture(name='recorded_runs')
def fixture_recorded_runs(monkeypatch):
    ''' Replace git, the database and the solver in main, and return the username and commit hash of each run. '''
    config = SimpleNamespace(db_id='id_1', config_set=CONFIG_SET, config_name='good_1')
    runs = []

    def fake_run_config(*unused_args, username, commit_hash, **unused_kwargs):
        runs.append((username, commit_hash))
        return (f'{CONFIG_SET}/good_1', True)

    _replace_git(monkeypatch)
    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: None)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (True, [config]))
    monkeypatch.setattr(model_run_db_cli, 'find_run_table_problems', lambda unused_environment: [])
    monkeypatch.setattr(model_run_db_cli, 'run_config', fake_run_config)
    # Threads stand in for processes, which cannot use the fake run_config.
    monkeypatch.setattr(model_run_db_cli, 'Pool', ThreadPool)
    return runs


@pytest.mark.parametrize('concurrent', [1, 2])
@pytest.mark.parametrize('allow_uncommitted', [False, True])
def test_main_gives_the_username_and_commit_hash_to_each_database_run(
    recorded_runs, monkeypatch, tmp_path, concurrent, allow_uncommitted,
):
    ''' main reads the commit once, passes the override on, and gives the username and the hash to the run. '''
    overrides = []

    def fake_get_run_commit_hash(allow_uncommitted):
        overrides.append(allow_uncommitted)
        return COMMIT_HASH

    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', fake_get_run_commit_hash)

    model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_DB, concurrent, allow_uncommitted))

    assert recorded_runs == [(USERNAME, COMMIT_HASH)]
    assert overrides == [allow_uncommitted]


@pytest.mark.parametrize('failing_function', ['get_run_commit_hash', 'get_run_username'])
def test_main_stops_before_it_loads_configs_when_git_cannot_answer(
    recorded_runs, monkeypatch, tmp_path, capsys, failing_function,
):
    ''' An error from either function is printed, and main exits with code 1 before it reads the database. '''
    def fail(**unused_kwargs):
        raise RunRecordError('the reason from git')

    loads = []
    monkeypatch.setattr(model_run_db_cli, failing_function, fail)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *args: loads.append(args))

    with pytest.raises(SystemExit) as exit_info:
        model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_DB))

    assert exit_info.value.code == 1
    assert 'the reason from git' in capsys.readouterr().out
    assert not loads
    assert not recorded_runs


def test_main_does_not_ask_git_for_csv_output(recorded_runs, monkeypatch, tmp_path):
    ''' A run that writes CSV files creates no model_runs row, so it needs no username and no commit. '''
    def fail(**unused_kwargs):
        raise AssertionError('git was asked')

    monkeypatch.setattr(model_run_db_cli, 'get_run_commit_hash', fail)
    monkeypatch.setattr(model_run_db_cli, 'get_run_username', fail)

    model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_CSV))

    assert recorded_runs == [(None, None)]


def test_run_config_writes_the_origin_of_the_run_to_the_model_runs_row(monkeypatch):
    ''' The username, commit and distance data set reach create_model_run. The solver and the database are fake. '''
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

    model_run_db_cli.run_config(config, username=USERNAME, commit_hash=COMMIT_HASH)

    assert [(run['username'], run['commit_hash']) for run in created_runs] == [(USERNAME, COMMIT_HASH)]
    assert created_runs[0]['distance_data_set_id'] == 'distance_set_1'


def test_main_exits_before_any_run_when_a_table_does_not_match(main_runs, monkeypatch, tmp_path, capsys):
    ''' main prints the environment and every problem, stops with exit code 1, and runs no config. '''
    problems = ['Table edes is missing.', 'Table results is missing.']
    monkeypatch.setattr(model_run_db_cli, 'find_run_table_problems', lambda unused_environment: problems)

    with pytest.raises(SystemExit) as exit_info:
        model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_DB))

    assert exit_info.value.code == 1
    assert not main_runs
    printed = capsys.readouterr().out
    assert 'test-project/test_dataset' in printed
    assert 'Table edes is missing.' in printed
    assert 'Table results is missing.' in printed


def test_main_runs_the_configs_when_the_tables_match(main_runs, monkeypatch, tmp_path):
    ''' main starts the run when the check finds no problem. '''
    monkeypatch.setattr(model_run_db_cli, 'find_run_table_problems', lambda unused_environment: [])

    model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_DB))

    assert len(main_runs) == 1


def test_main_does_not_check_the_tables_for_csv_output(main_runs, monkeypatch, tmp_path):
    ''' A run that writes CSV files starts even if the result tables do not match. '''
    monkeypatch.setattr(
        model_run_db_cli, 'find_run_table_problems', lambda unused_environment: ['Table edes is missing.'],
    )

    model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_CSV))

    assert len(main_runs) == 1


@pytest.mark.parametrize('concurrent', [1, 2])
def test_main_runs_every_config_and_exits_with_an_error_when_an_upload_fails(
    upload_runs, tmp_path, capsys, concurrent,
):
    ''' main runs the other configs, prints the config that failed, and stops with exit code 10. '''
    with pytest.raises(SystemExit) as exit_info:
        model_run_db_cli.main(_main_args(str(tmp_path), OUT_TYPE_DB, concurrent))

    assert exit_info.value.code == 10
    assert sorted(upload_runs) == ['failed', 'good_1', 'good_2']
    summary = capsys.readouterr().out.split('ERROR: ')[-1]
    assert '1 of 3' in summary
    assert 'test_set/failed' in summary
    assert 'good' not in summary


@pytest.mark.parametrize('upload_success', [True, False])
def test_run_config_returns_the_config_and_whether_the_upload_worked(monkeypatch, upload_success):
    ''' run_config passes on the result of the database upload. '''
    fake_model_run = SimpleNamespace(write_results_db=lambda **unused_kwargs: upload_success)
    monkeypatch.setattr(model_run_db_cli, 'ModelRun', lambda *unused_args: fake_model_run)
    config = SimpleNamespace(db_id='id_good', config_set=CONFIG_SET, config_name='good')

    returned = model_run_db_cli.run_config(config, outtype=OUT_TYPE_DB, username=USERNAME, commit_hash=COMMIT_HASH)

    assert returned == ('test_set/good', upload_success)


def test_run_config_succeeds_for_csv_output(monkeypatch):
    ''' A run that writes CSV files has no upload that can fail. '''
    fake_model_run = SimpleNamespace(write_results_csv=lambda: None)
    monkeypatch.setattr(model_run_db_cli, 'ModelRun', lambda *unused_args: fake_model_run)
    config = SimpleNamespace(db_id='id_good', config_set=CONFIG_SET, config_name='good')

    returned = model_run_db_cli.run_config(config, outtype=OUT_TYPE_CSV, username=None, commit_hash=None)

    assert returned == ('test_set/good', True)
