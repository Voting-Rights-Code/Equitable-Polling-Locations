''' Pytest fixtures '''

# pylint: disable=redefined-outer-name,line-too-long

import os

import pandas as pd
import pytest

from python.solver import model_data, model_factory, model_run as model_run_module, model_solver
from python.solver.constants import (
    DISTANCE_DEST_TYPE, DISTANCE_DEST_TYPE_POTENTIAL, DISTANCE_ID_DEST, DISTANCE_ID_ORIG, DISTANCE_TOTAL_POPULATION,
)
from python.solver.model_run import ModelRun
from python.solver.model_config import PollingModelConfig

from .constants import (
  TESTING_CONFIG_BASE, TESTING_CONFIG_KEEP, TESTING_CONFIG_EXCLUDE, TESTING_CONFIG_PENALTY,
  TESTING_CONFIG_PENALTY_UNUSED, TESTING_CONFIG_DRIVING, TESTING_CONFIG_FIXED_CAPACITY,
  TESTING_POTENTIAL_LOCATIONS_PATH, MAP_SOURCE_DATE,
  TESTS_DIR,
)


def pytest_addoption(parser):
    ''' Register pytest CLI options shared across the test tree. '''
    parser.addoption(
        '--keep-e2e-outputs',
        action='store_true',
        default=False,
        help=(
            'Keep e2e session-namespaced data and result directories '
            '(polling/driving/configs/results) after teardown for manual inspection. '
            'Does not affect database cleanup.'
        ),
    )


# Fixtures for import tests
#
# These CSVs are committed under python/tests/ (with explicit `.gitignore`
# negations) so they can be opened and hand-edited for manual debugging.
# Treat them as test data: changes affect the assertions in imports_test.py.

@pytest.fixture(scope='session')
def test_results_path():
    ''' Path to the committed valid results CSV. '''
    return os.path.join(TESTS_DIR, 'test_results.csv')

@pytest.fixture(scope='session')
def test_results_bad_int_path():
    ''' Path to the committed results CSV with float values in the integer matching column. '''
    return os.path.join(TESTS_DIR, 'test_results_bad_int.csv')

@pytest.fixture(scope='session')
def test_residence_distances_path():
    ''' Path to the committed valid residence distances CSV. '''
    return os.path.join(TESTS_DIR, 'test_residence_distances.csv')

@pytest.fixture(scope='session')
def test_residence_distances_bad_avg_dist_path():
    ''' Path to the committed residence distances CSV with a null avg_dist row. '''
    return os.path.join(TESTS_DIR, 'test_residence_distances_bad_avg_dist.csv')

def generate_penalties_df(config: PollingModelConfig) -> pd.DataFrame:
    model_run = ModelRun(config)

    return model_run.result_df

#fixtures for loading configs

@pytest.fixture(scope='session')
def testing_config_driving():
    return PollingModelConfig.load_config(TESTING_CONFIG_DRIVING)

@pytest.fixture(scope='session')
def testing_config_base():
    yield PollingModelConfig.load_config(TESTING_CONFIG_BASE)

@pytest.fixture(scope='session')
def testing_config_exclude():
    return PollingModelConfig.load_config(TESTING_CONFIG_EXCLUDE)

@pytest.fixture(scope='session')
def testing_config_penalty():
    return PollingModelConfig.load_config(TESTING_CONFIG_PENALTY)

@pytest.fixture
def testing_config_penalty_log(tmp_path, monkeypatch):
    ''' The penalty config with log_distance on, and its log distance file built in tmp_path. '''
    config = PollingModelConfig.load_config(TESTING_CONFIG_PENALTY)
    config.log_distance = True
    log_distances_path = str(tmp_path / 'testing_log_distances.csv')

    model_data.build_distance_data(
        'csv',
        census_year=config.census_year,
        location=config.location,
        driving=config.driving,
        log_distance=True,
        potential_locations_path_override=TESTING_POTENTIAL_LOCATIONS_PATH,
        output_path_override=log_distances_path,
    )
    # Both modules look up the cached file, which must not be written to the tracked datasets folder
    for module in (model_data, model_run_module):
        monkeypatch.setattr(module, 'build_distance_file_path', lambda *args: log_distances_path)

    return config

@pytest.fixture(scope='session')
def testing_config_penalty_unused():
    return PollingModelConfig.load_config(TESTING_CONFIG_PENALTY_UNUSED)

@pytest.fixture(scope='session')
def testing_config_fixed_capacity():
    yield PollingModelConfig.load_config(TESTING_CONFIG_FIXED_CAPACITY)

@pytest.fixture(scope='session')
def testing_config_keep():
    return PollingModelConfig.load_config(TESTING_CONFIG_KEEP)

@pytest.fixture(scope='session')
def result_exclude_df(testing_config_exclude):
    return generate_penalties_df(testing_config_exclude)

@pytest.fixture(scope='session')
def result_penalized_df(testing_config_penalty):
    return generate_penalties_df(testing_config_penalty)

@pytest.fixture(scope='session')
def result_keep_df(testing_config_keep):
    return generate_penalties_df(testing_config_keep)



@pytest.fixture(scope='session')
def location_df_with_driving(
    tmp_path_factory,
    testing_config_driving,
):
    ''' Fixture to load the locations source data with driving distances from the testing locations CSV. '''

    tmp_path = tmp_path_factory.mktemp('driving_locations_results_test_data') / 'testing_driving_distances_tmp.csv'

    model_data.build_distance_data(
        'csv',
        census_year=testing_config_driving.census_year,
        location=testing_config_driving.location, # TEST_LOCATION,
        driving=testing_config_driving.driving,
        log_distance=testing_config_driving.log_distance,
        map_source_date=MAP_SOURCE_DATE,
        potential_locations_path_override=TESTING_POTENTIAL_LOCATIONS_PATH,
        output_path_override=tmp_path,
    )

    location_df_driving = model_data.load_distance_data_csv(tmp_path)

    return location_df_driving



@pytest.fixture(scope='module')
def polling_locations_df(testing_config_base):
    polling_locations = model_data.get_distance_data(
        data_source='csv',
        census_year=testing_config_base.census_year,
        location=testing_config_base.location,
        log_distance=testing_config_base.log_distance,
        driving=testing_config_base.driving,
    )
    yield model_data.apply_metric(testing_config_base, polling_locations.distance_df)

@pytest.fixture(scope='module')
def clean_distances_df(testing_config_base, polling_locations_df):
    yield model_data.filter_distance_data(testing_config_base, polling_locations_df, False)

@pytest.fixture(scope='module')
def alpha_min(testing_config_base, polling_locations_df):
    alpha_df = model_data.filter_distance_data(testing_config_base, polling_locations_df, True)
    yield model_data.alpha_min(alpha_df)

@pytest.fixture(scope='module')
def polling_model(clean_distances_df, alpha_min, testing_config_base):
    model = model_factory.polling_model_factory(clean_distances_df, alpha_min, testing_config_base)
    model_solver.solve_model(model, testing_config_base.time_limit, limits_gap=0.0)

    yield model

#TODO: Should this be called the penaized polling model? where is this used?
@pytest.fixture(scope='module')
def expanded_polling_model(clean_distances_df, alpha_min, testing_config_penalty):
    model = model_factory.polling_model_factory(
        clean_distances_df,
        alpha_min,
        testing_config_penalty,
        exclude_penalized_sites=True
    )
    model_solver.solve_model(model, testing_config_penalty.time_limit, limits_gap=0.0)

    yield model


@pytest.fixture(scope='module')
def fixed_capacity_polling_model(
    clean_distances_df, alpha_min, testing_config_fixed_capacity,
):
    """Polling model built and solved with testing_config_fixed_capacity.

    Reuses ``clean_distances_df`` and ``alpha_min`` from ``testing_config_base``
    (both configs share ``bad_types`` and ``year``).
    """
    model = model_factory.polling_model_factory(
        clean_distances_df, alpha_min, testing_config_fixed_capacity,
    )
    model_solver.solve_model(
        model,
        testing_config_fixed_capacity.time_limit,
        limits_gap=0.0,
    )
    yield model


@pytest.fixture(scope='module')
def open_precincts(polling_model):
    yield {key for key in polling_model.open if polling_model.open[key].value ==1}

@pytest.fixture(scope='module')
def total_population(clean_distances_df):
    yield clean_distances_df.groupby(DISTANCE_ID_ORIG)[DISTANCE_TOTAL_POPULATION].agg('unique').str[0].sum()

@pytest.fixture(scope='module')
def potential_precincts(clean_distances_df):
    yield set(clean_distances_df[clean_distances_df[DISTANCE_DEST_TYPE] == DISTANCE_DEST_TYPE_POTENTIAL][DISTANCE_ID_DEST])
