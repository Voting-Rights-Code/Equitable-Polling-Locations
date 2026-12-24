''' Tests for python.scripts.model_run_db_cli.load_configs and main, with a fake database query. '''

import argparse
from types import SimpleNamespace

import pytest

from python.scripts import model_run_db_cli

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
