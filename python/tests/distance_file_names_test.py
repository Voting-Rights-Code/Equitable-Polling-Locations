'''Tests for the map date in the names of the driving distance files, and for which file a run uses.

The repository has only undated files for the testing location, so these tests copy them to a
temporary folder under dated names. They do not check names that the generator writes for a real map.
'''
# Pytest fixtures are passed to tests by name.
# pylint: disable=redefined-outer-name

import copy
import shutil
from types import SimpleNamespace

import pandas as pd
import pytest

from python.solver.model_data import get_distance_data
from python.solver.model_run import ModelRun
from python.tests.constants import TESTING_DRIVING_DISTANCES_PATH, TESTING_POTENTIAL_LOCATIONS_PATH
from python.utils import (
    build_distance_file_path, build_driving_distances_file_path, find_local_map_dates,
)

LOCATION = 'testing'
OLD_MAP = '20250601'
NEW_MAP = '20260618'
UNDATED_HINT = 'There are also distances with no map date. To use those, set map_source_date to null.'


@pytest.fixture
def data_folders(tmp_path, monkeypatch):
    '''Point the raw and finished distance folders at tmp_path. Returns the two folders for LOCATION.'''
    driving_dir = tmp_path / 'driving'
    polling_dir = tmp_path / 'polling'
    (driving_dir / LOCATION).mkdir(parents=True)
    (polling_dir / LOCATION).mkdir(parents=True)
    monkeypatch.setattr('python.utils.utils.DRIVING_DIR', str(driving_dir))
    monkeypatch.setattr('python.utils.utils.POLLING_DIR', str(polling_dir))
    shutil.copy(TESTING_POTENTIAL_LOCATIONS_PATH, polling_dir / LOCATION)
    return driving_dir / LOCATION, polling_dir / LOCATION


@pytest.mark.parametrize('map_date, log_distance, expected', [
    (None, False, 'testing_driving_distances_2020.csv'),
    (None, True, 'testing_driving_distances_2020_log.csv'),
    (NEW_MAP, False, 'testing_driving_distances_2020_20260618.csv'),
    (NEW_MAP, True, 'testing_driving_distances_2020_20260618_log.csv'),
])
def test_finished_driving_file_name(map_date, log_distance, expected):
    '''The map date comes after the census year. Without one, the name is the old name.'''
    assert build_distance_file_path('2020', LOCATION, True, log_distance, map_date).endswith(f'/{expected}')


def test_haversine_file_name_has_no_map_date():
    '''Haversine distances do not come from a map.'''
    path = build_distance_file_path('2020', LOCATION, False, False, NEW_MAP)
    assert path.endswith('/testing_distances_2020.csv')


@pytest.mark.parametrize('map_date, expected', [
    (None, 'testing_driving_distances.csv'), (NEW_MAP, 'testing_driving_distances_20260618.csv'),
])
def test_raw_driving_file_name(map_date, expected):
    '''The raw driving CSV ends in the map date. Without one, the name is the old name.'''
    assert build_driving_distances_file_path(map_date, LOCATION).endswith(f'/{expected}')


def test_find_local_map_dates_looks_at_raw_and_finished_files(data_folders):
    '''The dates come from both folders, without repeats. Only exact names count.'''
    driving_dir, polling_dir = data_folders
    (driving_dir / f'testing_driving_distances_{NEW_MAP}.csv').touch()
    (driving_dir / f'testing_driving_distances_{NEW_MAP}_copy.csv').touch()
    (driving_dir / f'testing_driving_distances_{OLD_MAP}.csv').touch()
    (polling_dir / f'testing_driving_distances_2020_{NEW_MAP}.csv').touch()
    (polling_dir / 'testing_driving_distances_2010_20270101.csv').touch()
    (polling_dir / 'testing_driving_distances_2020_20270101_log.csv').touch()
    assert find_local_map_dates('2020', LOCATION, False) == [OLD_MAP, NEW_MAP]


@pytest.mark.parametrize('folder_index, file_name', [
    (0, 'testing_driving_distances.csv'), (1, 'testing_driving_distances_2020.csv'),
])
def test_find_local_map_dates_lists_a_file_with_no_date_as_none(data_folders, folder_index, file_name):
    '''A raw file or a finished file with no date in its name gives None, before the dates.'''
    (data_folders[folder_index] / file_name).touch()
    assert find_local_map_dates('2020', LOCATION, False) == [None]

    (data_folders[0] / f'testing_driving_distances_{NEW_MAP}.csv').touch()
    assert find_local_map_dates('2020', LOCATION, False) == [None, NEW_MAP]


def test_find_local_map_dates_without_folders(tmp_path, monkeypatch):
    '''A location with no folders has no map dates.'''
    monkeypatch.setattr('python.utils.utils.DRIVING_DIR', str(tmp_path))
    monkeypatch.setattr('python.utils.utils.POLLING_DIR', str(tmp_path))
    assert find_local_map_dates('2020', 'Nowhere_GA', False) == []


def write_raw_file(folder, map_date, added_meters):
    '''Write the raw testing distances under a dated name, with added_meters added to each distance.'''
    raw_df = pd.read_csv(TESTING_DRIVING_DISTANCES_PATH, dtype={'id_orig': str, 'id_dest': str})
    raw_df['distance_m'] += added_meters
    date_suffix = f'_{map_date}' if map_date else ''
    raw_df.to_csv(folder / f'testing_driving_distances{date_suffix}.csv', index=False)
    return raw_df


@pytest.mark.parametrize('map_date, date_suffix, added_meters', [
    (None, '', 0), (OLD_MAP, f'_{OLD_MAP}', 1000), (NEW_MAP, f'_{NEW_MAP}', 5000),
])
def test_local_run_uses_only_the_map_of_its_config(
    data_folders, testing_config_driving, capsys, map_date, date_suffix, added_meters,
):
    '''Three raw files exist. The run builds and uses the one for its map date, or the undated one with no date.'''
    driving_dir, polling_dir = data_folders
    for file_date, file_added_meters in [(None, 0), (OLD_MAP, 1000), (NEW_MAP, 5000)]:
        write_raw_file(driving_dir, file_date, file_added_meters)
    raw_df = pd.read_csv(TESTING_DRIVING_DISTANCES_PATH, dtype={'id_orig': str, 'id_dest': str})
    config = copy.copy(testing_config_driving)
    config.map_source_date = map_date

    with pytest.warns(UserWarning, match=f'2020{date_suffix}.csv not found. Creating it.'):
        distance_df = ModelRun(config, log=True).run_setup.distance_df

    finished_file = polling_dir / f'testing_driving_distances_2020{date_suffix}.csv'
    assert list(polling_dir.glob('testing_driving*')) == [finished_file]
    assert str(finished_file) in capsys.readouterr().out
    merged = distance_df.merge(raw_df, on=['id_orig', 'id_dest'])
    assert len(merged) > 0
    added = merged['distance'] - merged['distance_m']
    assert added.tolist() == pytest.approx([added_meters] * len(merged), abs=0.01)


@pytest.mark.parametrize('map_date, file_dates, listed_dates', [
    (None, [OLD_MAP, NEW_MAP], f'{OLD_MAP}, {NEW_MAP}'),
    (OLD_MAP, [None, NEW_MAP], NEW_MAP),
    (OLD_MAP, [None], 'none'),
    (OLD_MAP, [], 'none'),
])
def test_local_run_stops_without_the_map_of_its_config(
    data_folders, testing_config_driving, map_date, file_dates, listed_dates,
):
    '''A run does not use another map. The error lists the dates to choose from, and mentions undated distances.'''
    driving_dir, polling_dir = data_folders
    for file_date in file_dates:
        write_raw_file(driving_dir, file_date, 0)
    config = copy.copy(testing_config_driving)
    config.map_source_date = map_date

    with pytest.raises(ValueError, match=f'Map dates found: {listed_dates}\\.') as error_info:
        _ = ModelRun(config).run_setup
    assert (UNDATED_HINT in str(error_info.value)) is (None in file_dates)
    assert not list(polling_dir.glob('testing_driving*'))


@pytest.mark.parametrize('map_date, date_suffix', [(None, ''), (NEW_MAP, f'_{NEW_MAP}')])
def test_database_run_saves_the_download_under_the_map_date_of_its_config(data_folders, map_date, date_suffix):
    '''The first run downloads and names the file. The next run reads the file. A file of another map is ignored.

    The database is a stand-in. query_test.py tests the search by map date.
    '''
    _, polling_dir = data_folders
    (polling_dir / f'testing_driving_distances_2020_{OLD_MAP}.csv').touch()
    downloaded_df = pd.DataFrame({
        'id_orig': ['1'], 'id_dest': ['a'], 'distance_m': [1.0], 'distance_data_set_id': ['set-id'],
    })
    asked_dates = []

    def get_distance_data_set(*_args, map_source_date):
        asked_dates.append(map_source_date)
        return SimpleNamespace(id='set-id')

    query = SimpleNamespace(
        get_distance_data_set=get_distance_data_set,
        get_distance_data=lambda distance_data_set_id: downloaded_df.copy(),
    )
    arguments = {
        'data_source': 'db', 'census_year': '2020', 'location': LOCATION, 'log_distance': False, 'driving': True,
        'map_source_date': map_date,
    }

    assert get_distance_data(**arguments, query=query).distance_data_set_id == 'set-id'
    assert asked_dates == [map_date]
    assert (polling_dir / f'testing_driving_distances_2020{date_suffix}.csv').exists()

    assert get_distance_data(**arguments, query=None).distance_df['distance_m'].tolist() == [1.0]


@pytest.mark.parametrize('undated', [[], [None]])
def test_database_run_stops_without_the_map_of_its_config(data_folders, testing_config_driving, undated):
    '''The error lists the dates that the database has, and mentions undated distances. The database is a stand-in.'''
    del data_folders
    config = copy.copy(testing_config_driving)
    config.data_source = 'db'
    config.map_source_date = '20200101'
    model_run = ModelRun(config)
    model_run.__dict__['_query'] = SimpleNamespace(
        get_distance_data_set=lambda *_args, **_kwargs: None,
        find_map_source_dates=lambda *_args: undated + [OLD_MAP, NEW_MAP],
    )

    with pytest.raises(ValueError, match=f'Map dates found: {OLD_MAP}, {NEW_MAP}\\.') as error_info:
        _ = model_run.run_setup
    assert (UNDATED_HINT in str(error_info.value)) is bool(undated)
