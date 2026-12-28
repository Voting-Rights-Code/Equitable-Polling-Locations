"""End-to-end test that a database run uses exactly the map that its config names.

One location gets driving distances from two maps, and then goes through the real commands:
raw import, build, config import and run.

The distances of the second map are made up, because no committed location has two maps. They are the
distances of ``testing_driving_distances.csv`` times MADE_UP_FACTOR, so that a mix-up of maps is visible.
This cannot show that the distances of a real map are right.
"""

# pylint: disable=redefined-outer-name

import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest
import yaml

from python.solver.constants import UNKNOWN_MAP_SOURCE_DATE
from python.tests.constants import (
    TEST_LOCATION, TESTING_CONFIG_DRIVING, TESTING_DRIVING_DISTANCES_PATH, TESTING_POTENTIAL_LOCATIONS_PATH,
)
from python.tests.e2e.conftest import run_cli
from python.utils.directory_constants import (
    CENSUS_TIGER_DIR, CONFIG_BASE_DIR, DRIVING_DIR, POLLING_DIR, REDISTRICTING_FOLDER_NAME,
)
from python.utils.utils import (
    build_distance_file_path, build_driving_distances_file_path, build_potential_locations_file_path,
)

NEW_MAP = '20260618'
MISSING_MAP = '20251231'
MADE_UP_FACTOR = 2

CENSUS_YEAR = '2020'
CENSUS_REDISTRICTING_DIR = os.path.join(os.path.dirname(CENSUS_TIGER_DIR), REDISTRICTING_FOLDER_NAME)

# The config name for each value of map_source_date.
CONFIG_NAMES = {None: 'unknown_map', NEW_MAP: 'new_map', MISSING_MAP: 'missing_map'}


def _run_cli_that_stops(script_module: str, *args) -> str:
    """Run a script that must fail, and return all that it printed.

    Args:
        script_module: Dotted module path passed to ``python -m``.
        *args: Arguments for the script.

    Returns:
        The standard output and the standard error of the script.
    """
    command = [sys.executable, '-m', script_module, *args]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600, check=False)
    assert result.returncode != 0, f'{command} did not stop:\n{result.stdout}'
    return result.stdout + result.stderr


@pytest.fixture(scope='module')
def two_map_location(e2e_session_id, pytestconfig):
    """Create the input files of a location that has driving distances from two maps.

    It is a location of its own, because the other tests expect the session location to have one map.

    Args:
        e2e_session_id: The session identifier fixture.
        pytestconfig: Used to read ``--keep-e2e-outputs``.

    Yields:
        The name of the location, which is also the name of its config set.
    """
    location = f'{e2e_session_id}_maps'
    polling_dir, driving_dir, config_dir, tiger_dir, redistricting_dir = location_dirs = [
        os.path.join(base_dir, location)
        for base_dir in (POLLING_DIR, DRIVING_DIR, CONFIG_BASE_DIR, CENSUS_TIGER_DIR, CENSUS_REDISTRICTING_DIR)
    ]
    try:
        for new_dir in (polling_dir, driving_dir, config_dir):
            os.makedirs(new_dir)
        shutil.copytree(os.path.join(CENSUS_TIGER_DIR, TEST_LOCATION), tiger_dir)
        shutil.copytree(os.path.join(CENSUS_REDISTRICTING_DIR, TEST_LOCATION), redistricting_dir)
        shutil.copy(TESTING_POTENTIAL_LOCATIONS_PATH, build_potential_locations_file_path(location))

        distances = pd.read_csv(TESTING_DRIVING_DISTANCES_PATH)
        for map_source_date, factor in ((None, 1), (NEW_MAP, MADE_UP_FACTOR)):
            map_distances = distances.assign(distance_m=distances['distance_m'] * factor)
            # The committed file has no durations. Their size does not matter here.
            map_distances['duration_s'] = map_distances['distance_m'] / 10
            map_distances.to_csv(build_driving_distances_file_path(map_source_date, location), index=False)

        with open(TESTING_CONFIG_DRIVING, 'r', encoding='utf-8') as config_file:
            base_config = yaml.safe_load(config_file)
        for map_source_date, config_name in CONFIG_NAMES.items():
            config = base_config | {
                'config_set': location,
                'config_name': config_name,
                'location': location,
                'map_source_date': map_source_date,
            }
            with open(os.path.join(config_dir, f'{config_name}.yaml'), 'w', encoding='utf-8') as config_file:
                yaml.dump(config, config_file)

        yield location
    finally:
        if not pytestconfig.getoption('--keep-e2e-outputs'):
            for location_dir in location_dirs:
                shutil.rmtree(location_dir, ignore_errors=True)


@pytest.fixture(scope='module')
# The argument makes the tests skip when no test database is set up.
# pylint: disable-next=unused-argument
def imported_maps(two_map_location, test_environment):
    """Import both maps, the finished distance data of both, and the configs.

    The map that is not known is imported last, so a run that takes the latest upload is caught.

    Args:
        two_map_location: The location with two maps.
        test_environment: The loaded test environment.

    Returns:
        dict: What each import printed when it was not told which map to use, by script name.
    """
    run_cli('python.scripts.db_import_potential_locations_cli', two_map_location, '-e', 'test')

    refusals = {}
    for script, options in (
        ('db_import_driving_distances_cli', []),
        ('db_import_distance_data_cli', ['-d']),
    ):
        arguments = [f'python.scripts.{script}', CENSUS_YEAR, two_map_location, '-e', 'test', *options]
        refusals[script] = _run_cli_that_stops(*arguments)
        for map_source_date in (NEW_MAP, 'none'):
            run_cli(*arguments, '--map-source-date', map_source_date)

    # A run that finds a local file does not read the database, so remove what the build left.
    for map_source_date in (None, NEW_MAP):
        os.remove(build_distance_file_path(CENSUS_YEAR, two_map_location, True, False, map_source_date))

    config_paths = [
        os.path.join(CONFIG_BASE_DIR, two_map_location, f'{config_name}.yaml') for config_name in CONFIG_NAMES.values()
    ]
    run_cli('python.scripts.db_import_config_cli', *config_paths, '-e', 'test')
    return refusals


@pytest.mark.e2e
@pytest.mark.e2e_db
@pytest.mark.usefixtures('imported_maps')
class TestMapSourceDateDb:
    """Tests for a location whose driving distances come from two maps."""

    @pytest.mark.parametrize('script', ['db_import_driving_distances_cli', 'db_import_distance_data_cli'])
    def test_import_stops_when_the_map_is_not_chosen(self, imported_maps, script):
        """Each import lists the maps and stops.

        Args:
            imported_maps: What each import printed.
            script: The import to check.
        """
        assert f'Map dates found: none, {NEW_MAP}.' in imported_maps[script]

    @pytest.mark.parametrize('map_source_date, factor', [(None, 1), (NEW_MAP, MADE_UP_FACTOR)])
    def test_run_uses_the_map_of_its_config(
        self, two_map_location, test_environment, map_source_date, factor,
    ):
        """The run is linked to the map of its config, and its results have the distances of that map.

        Args:
            two_map_location: The location with two maps.
            test_environment: The loaded test environment.
            map_source_date: The map date in the config.
            factor: The distances of this map, relative to the committed file.
        """
        # Import lazily to avoid pulling in DB dependencies at collection time.
        from python.database import models  # pylint: disable=import-outside-toplevel
        from python.database.query import Query  # pylint: disable=import-outside-toplevel

        config_name = CONFIG_NAMES[map_source_date]
        run_cli(
            'python.scripts.model_run_db_cli', f'{two_map_location}/{config_name}',
            '-e', 'test', '-o', 'db', '--allow-uncommitted',
        )

        query = Query(test_environment)
        session = query.get_session()
        config = query.find_model_configs_by_config_set_and_config_name(two_map_location, config_name)
        assert config.map_source_date == map_source_date

        run = session.query(models.ModelRun).filter(models.ModelRun.model_config_id == config.id).one()
        distance_data_set = session.get(models.DistanceDataSet, run.distance_data_set_id)
        driving_set = session.get(models.DrivingDistancesSet, distance_data_set.driving_distance_set_id)
        assert driving_set.map_source_date == (map_source_date or UNKNOWN_MAP_SOURCE_DATE)

        assert run.success, 'The results were not all written to the database.'
        results = pd.DataFrame(
            session.query(models.Result.id_orig, models.Result.id_dest, models.Result.distance_m)
            .filter(models.Result.model_run_id == run.id).all()
        )
        committed = pd.read_csv(TESTING_DRIVING_DISTANCES_PATH, dtype={'id_orig': str, 'id_dest': str})
        compared = results.merge(committed, on=['id_orig', 'id_dest'], suffixes=('_run', '_committed'))
        assert len(compared) == len(results) > 0
        assert compared['distance_m_run'].tolist() == pytest.approx(
            (compared['distance_m_committed'] * factor).tolist(),
        )

    def test_run_stops_when_its_map_does_not_exist(self, two_map_location):
        """A config that names a map with no distances stops the run, and the maps that exist are listed.

        Args:
            two_map_location: The location with two maps.
        """
        printed = _run_cli_that_stops(
            'python.scripts.model_run_db_cli', f'{two_map_location}/{CONFIG_NAMES[MISSING_MAP]}',
            '-e', 'test', '-o', 'db', '--allow-uncommitted',
        )
        assert MISSING_MAP in printed
        assert NEW_MAP in printed
