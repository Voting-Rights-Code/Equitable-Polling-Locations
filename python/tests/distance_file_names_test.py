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
    build_distance_file_path, build_driving_distances_file_path, find_newest_finished_map_date, find_newest_map_date,
)

LOCATION = 'testing'
OLD_MAP = '20250601'
NEW_MAP = '20260618'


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


def test_newest_map_date_looks_at_raw_and_finished_files(data_folders):
    '''The newest date can be in either folder. Only exact names count.'''
    driving_dir, polling_dir = data_folders
    (driving_dir / 'testing_driving_distances.csv').touch()
    assert find_newest_map_date('2020', LOCATION, False) is None

    (driving_dir / f'testing_driving_distances_{OLD_MAP}.csv').touch()
    (driving_dir / 'testing_driving_distances_20270101_copy.csv').touch()
    (polling_dir / 'testing_driving_distances_2010_20270101.csv').touch()
    (polling_dir / 'testing_driving_distances_2020_20270101_log.csv').touch()
    assert find_newest_map_date('2020', LOCATION, False) == OLD_MAP
    assert find_newest_finished_map_date('2020', LOCATION, False) is None

    (polling_dir / f'testing_driving_distances_2020_{NEW_MAP}.csv').touch()
    assert find_newest_map_date('2020', LOCATION, False) == NEW_MAP
    assert find_newest_finished_map_date('2020', LOCATION, False) == NEW_MAP


def test_newest_map_date_is_none_without_folders(tmp_path, monkeypatch):
    '''A location with no folders has no map date.'''
    monkeypatch.setattr('python.utils.utils.DRIVING_DIR', str(tmp_path))
    monkeypatch.setattr('python.utils.utils.POLLING_DIR', str(tmp_path))
    assert find_newest_map_date('2020', 'Nowhere_GA', False) is None


def write_raw_file(folder, map_date, added_meters):
    '''Write the raw testing distances under a dated name, with added_meters added to each distance.'''
    raw_df = pd.read_csv(TESTING_DRIVING_DISTANCES_PATH, dtype={'id_orig': str, 'id_dest': str})
    raw_df['distance_m'] += added_meters
    date_suffix = f'_{map_date}' if map_date else ''
    raw_df.to_csv(folder / f'testing_driving_distances{date_suffix}.csv', index=False)
    return raw_df


def test_local_run_builds_and_uses_the_newest_map(data_folders, testing_config_driving, capsys):
    '''A run ignores an old finished file, and builds a new one from the newest raw file.'''
    driving_dir, polling_dir = data_folders
    write_raw_file(driving_dir, None, 0)
    write_raw_file(driving_dir, OLD_MAP, 1000)
    raw_df = write_raw_file(driving_dir, NEW_MAP, 5000)
    # A run that reads this file fails, because it is empty.
    (polling_dir / 'testing_driving_distances_2020.csv').touch()

    with pytest.warns(UserWarning, match=f'{NEW_MAP}.csv not found. Creating it.'):
        distance_df = ModelRun(testing_config_driving, log=True).run_setup.distance_df

    finished_file = polling_dir / f'testing_driving_distances_2020_{NEW_MAP}.csv'
    assert finished_file.exists()
    assert str(finished_file) in capsys.readouterr().out
    merged = distance_df.merge(raw_df, on=['id_orig', 'id_dest'], suffixes=('_run', '_raw'))
    assert len(merged) > 0
    assert merged['distance_m_run'].tolist() == pytest.approx(merged['distance_m_raw'].tolist(), abs=0.01)


def test_local_run_stops_when_the_newest_file_is_not_complete(data_folders, testing_config_driving):
    '''A run does not go back to an older map when the newest raw file has missing pairs.'''
    driving_dir, _ = data_folders
    write_raw_file(driving_dir, OLD_MAP, 0)
    write_raw_file(driving_dir, NEW_MAP, 0).head(5).to_csv(
        driving_dir / f'testing_driving_distances_{NEW_MAP}.csv', index=False,
    )
    with pytest.warns(UserWarning, match='Creating it'), pytest.raises(ValueError):
        _ = ModelRun(testing_config_driving).run_setup


def test_database_run_saves_the_download_under_its_map_date(data_folders, testing_config_driving):
    '''The first run downloads, and names the file with the date of the driving set. The next run reads the file.

    The database is a stand-in, so this does not check the real query for the date.
    '''
    _, polling_dir = data_folders
    downloaded_df = pd.DataFrame({
        'id_orig': ['1'], 'id_dest': ['a'], 'distance_m': [1.0], 'distance_data_set_id': ['set-id'],
    })
    query = SimpleNamespace(
        get_distance_data_set=lambda *_args: SimpleNamespace(id='set-id', driving_distance_set_id='driving-id'),
        get_distance_data=lambda distance_data_set_id: downloaded_df.copy(),
        get_map_source_date=lambda driving_distance_set_id: {'driving-id': NEW_MAP}[driving_distance_set_id],
    )
    config = copy.copy(testing_config_driving)
    arguments = {
        'data_source': 'db', 'census_year': config.census_year, 'location': config.location,
        'log_distance': False, 'driving': True,
    }

    assert get_distance_data(**arguments, query=query).distance_data_set_id == 'set-id'
    assert (polling_dir / f'testing_driving_distances_2020_{NEW_MAP}.csv').exists()

    assert get_distance_data(**arguments, query=None).distance_df['distance_m'].tolist() == [1.0]
