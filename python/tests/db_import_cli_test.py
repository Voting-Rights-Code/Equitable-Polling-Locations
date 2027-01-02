''' Tests for python.scripts.db_import_cli.main, with real config files and a fake database query. '''

import argparse
from datetime import datetime
from types import SimpleNamespace

import pytest

from python.scripts import db_import_cli
from python.utils.git_commit import RunRecordError

from .constants import TESTING_CONFIG_BASE, TESTING_CONFIG_DRIVING

USERNAME = 'test_user'
MATCHING_ID = 'matching_set'


class _FakeQuery:
    ''' Records each new model_runs row. The distance data sets are those that a test puts in distance_data_sets. '''

    distance_data_sets: list[SimpleNamespace] = []
    created_runs: list[dict] = []
    wanted_map_dates: list[str] = []

    def __init__(self, unused_environment):
        pass

    def create_db_model_config(self, config_source, *unused_overrides):
        columns = ('config_set', 'config_name', 'location', 'census_year', 'driving', 'log_distance', 'map_source_date')
        return SimpleNamespace(id='config_1', **{column: getattr(config_source, column) for column in columns})

    def find_distance_data_sets(self, map_source_date=None, **wanted):
        self.wanted_map_dates.append(map_source_date)
        return [
            distance_data_set for distance_data_set in self.distance_data_sets
            if all(getattr(distance_data_set, column) == value for column, value in wanted.items())
        ]

    def find_or_create_model_config(self, model_config):
        return model_config

    def create_model_run(self, **values):
        self.created_runs.append(values)
        return SimpleNamespace(id='run_1', success=False)

    def commit(self):
        pass


def _distance_data_set(set_id: str=MATCHING_ID, **changes) -> SimpleNamespace:
    ''' A distance data set that matches TESTING_CONFIG_BASE, with any changes applied. '''
    values = {
        'id': set_id, 'location': 'testing', 'census_year': '2020', 'driving': False, 'log_distance': False,
        'created_at': datetime(2026, 1, 2, 3, 4),
    }
    return SimpleNamespace(**(values | changes))


def _main_args(
    tmp_path, configs: list[str], distance_data_set_id: str=None, no_distance_data: bool=False,
) -> argparse.Namespace:
    ''' Arguments for main. '''
    return argparse.Namespace(
        logdir=str(tmp_path), environment='test', configs=configs,
        distance_data_set_id=distance_data_set_id, no_distance_data=no_distance_data,
    )


@pytest.fixture(name='fake_query')
def fixture_fake_query(monkeypatch, tmp_path):
    ''' Replace git, the database and the CSV imports in main. '''
    (tmp_path / 'testing_results').mkdir()
    monkeypatch.setattr(db_import_cli, 'RESULTS_BASE_DIR', str(tmp_path))
    monkeypatch.setattr(db_import_cli, 'load_env', lambda unused_name: None)
    monkeypatch.setattr(db_import_cli, 'get_run_username', lambda: USERNAME)
    monkeypatch.setattr(db_import_cli, 'print_all_import_results', lambda *args, **kwargs: None)
    for name in ('import_edes', 'import_results', 'import_precinct_distances', 'import_residence_distances'):
        monkeypatch.setattr(db_import_cli.imports, name, lambda *args, **kwargs: SimpleNamespace(success=True))
    monkeypatch.setattr(_FakeQuery, 'distance_data_sets', [_distance_data_set()])
    monkeypatch.setattr(_FakeQuery, 'created_runs', [])
    monkeypatch.setattr(_FakeQuery, 'wanted_map_dates', [])
    monkeypatch.setattr(db_import_cli, 'Query', _FakeQuery)
    return _FakeQuery


def test_import_records_the_importer_no_commit_and_the_given_distance_data_set(fake_query, tmp_path):
    ''' The model_runs row holds the git name, an empty commit hash and the id from the command line. '''
    db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE], MATCHING_ID))

    [run] = fake_query.created_runs
    assert run['username'] == USERNAME
    assert run['commit_hash'] is None
    assert run['distance_data_set_id'] == MATCHING_ID


@pytest.mark.parametrize('config_path, driving', [(TESTING_CONFIG_BASE, False), (TESTING_CONFIG_DRIVING, True)])
def test_import_without_an_id_stops_and_lists_the_matching_sets(fake_query, tmp_path, capsys, config_path, driving):
    ''' No set is chosen for the user, not even when only one matches. The output shows the ids to choose from. '''
    fake_query.distance_data_sets = [
        _distance_data_set(driving=driving), _distance_data_set('other_place', driving=driving, location='elsewhere'),
    ]

    with pytest.raises(SystemExit) as exit_info:
        db_import_cli.main(_main_args(tmp_path, [config_path]))

    assert exit_info.value.code == 1
    assert not fake_query.created_runs
    printed = capsys.readouterr().out
    assert f'{MATCHING_ID} (created 2026-01-02 03:04' in printed
    assert 'other_place' not in printed
    assert '--no-distance-data' in printed


def test_import_without_an_id_stops_when_no_set_matches(fake_query, tmp_path, capsys):
    ''' The import also stops when the database has no distance data for the config, and says so. '''
    fake_query.distance_data_sets = []

    with pytest.raises(SystemExit) as exit_info:
        db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE]))

    assert exit_info.value.code == 1
    assert not fake_query.created_runs
    assert 'has no matching distance data set' in capsys.readouterr().out


@pytest.mark.parametrize('distance_data_sets', [[], [_distance_data_set()]])
def test_no_distance_data_imports_the_run_with_no_link(fake_query, tmp_path, distance_data_sets):
    ''' The flag leaves the id empty, whether or not the database has a set that matches. '''
    fake_query.distance_data_sets = distance_data_sets

    db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE], no_distance_data=True))

    assert [run['distance_data_set_id'] for run in fake_query.created_runs] == [None]


def test_the_id_and_no_distance_data_cannot_be_used_together(capsys):
    ''' The two flags contradict each other, so the command line refuses them. '''
    with pytest.raises(SystemExit):
        db_import_cli.build_parser().parse_args(
            ['--no-distance-data', '--distance-data-set-id', MATCHING_ID, TESTING_CONFIG_BASE],
        )

    assert 'not allowed with argument' in capsys.readouterr().err


@pytest.mark.parametrize('change', [
    {'location': 'elsewhere'}, {'census_year': '2010'}, {'driving': True}, {'log_distance': True}, {'id': 'other_id'},
])
def test_an_id_that_does_not_match_the_config_stops_the_import(fake_query, tmp_path, capsys, change):
    ''' main exits with code 1 and imports nothing when the set is missing or is for other settings. '''
    fake_query.distance_data_sets = [_distance_data_set(**change)]

    with pytest.raises(SystemExit) as exit_info:
        db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE], MATCHING_ID))

    assert exit_info.value.code == 1
    assert f'{MATCHING_ID} does not match testing/testing_config_no_bg' in capsys.readouterr().out
    assert not fake_query.created_runs


def test_one_config_that_does_not_match_stops_the_import_of_all(fake_query, tmp_path):
    ''' The ids are checked before the first write, so a config that matches is not imported either. '''
    with pytest.raises(SystemExit):
        db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE, TESTING_CONFIG_DRIVING], MATCHING_ID))

    assert not fake_query.created_runs


def test_import_stops_when_git_has_no_name(fake_query, monkeypatch, tmp_path, capsys):
    ''' The error from git is printed, and main exits with code 1 before it imports anything. '''
    def fail():
        raise RunRecordError('the reason from git')

    monkeypatch.setattr(db_import_cli, 'get_run_username', fail)

    with pytest.raises(SystemExit) as exit_info:
        db_import_cli.main(_main_args(tmp_path, [TESTING_CONFIG_BASE]))

    assert exit_info.value.code == 1
    assert 'the reason from git' in capsys.readouterr().out
    assert not fake_query.created_runs


def test_import_looks_for_sets_with_the_map_date_of_the_config(fake_query, tmp_path, capsys):
    ''' A config with a map date can only be linked to distance data from that map. '''
    with open(TESTING_CONFIG_DRIVING, encoding='utf-8') as config_file:
        config_text = config_file.read()
    config_path = tmp_path / 'testing_config_driving.yaml'
    config_path.write_text(f"{config_text}\nmap_source_date: '20260618'\n")

    with pytest.raises(SystemExit):
        db_import_cli.main(_main_args(tmp_path, [str(config_path)]))

    assert fake_query.wanted_map_dates == ['20260618']
    assert 'map date 20260618' in capsys.readouterr().out
