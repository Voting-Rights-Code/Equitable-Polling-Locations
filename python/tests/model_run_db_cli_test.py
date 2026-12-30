''' Tests for python.scripts.model_run_db_cli.load_configs and main, with a fake database query. '''

import argparse
from types import SimpleNamespace

import pytest

from python.scripts import model_run_db_cli
from python.solver.model_run import OUT_TYPE_CSV, OUT_TYPE_DB
from python.utils.environments import Environment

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


@pytest.fixture(name='main_runs')
def fixture_main_runs(monkeypatch):
    ''' Give main one good config and a test environment, and return the list of the runs that it starts. '''
    environment = Environment(project='test-project', dataset='test_dataset')
    config = SimpleNamespace(db_id='id_good', config_set=CONFIG_SET, config_name='good')
    monkeypatch.setattr(model_run_db_cli, 'load_env', lambda unused_name: environment)
    monkeypatch.setattr(model_run_db_cli, 'load_configs', lambda *unused_args: (True, [config]))
    runs = []
    monkeypatch.setattr(model_run_db_cli, 'run_config', lambda *args, **kwargs: runs.append(args))
    return runs


def _main_args(logdir: str, outtype: str) -> argparse.Namespace:
    ''' The command line arguments for one run at a time. '''
    return argparse.Namespace(
        logdir=logdir, verbose=0, outtype=outtype, environment='test', configs=[CONFIG_SET], concurrent=1,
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
