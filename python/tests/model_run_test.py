'''Note that this testing framework pulls a (fixed) sample dataset from an existing county, runs the model on it,
and checks that the resulta are consistent. As such, this is a point check only, and not a proof of correctness'''

# pylint: disable=redefined-outer-name

import dataclasses
import logging
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import os

from python.solver import model_factory, model_results
from python.solver.constants import (
    DISTANCE_DISTANCE_TYPE, DISTANCE_TYPE_HAVERSINE_DISTANCE, DISTANCE_WEIGHTED_DIST, RESULT_KP_FACTOR,
)
from python.solver.model_results import compute_kp_score
from python.solver.model_run import ModelRun
from python.tests.constants import TEST_KP_FACTOR, TESTING_RESULTS_DIR

pd.set_option('display.max_columns', None)

logger = logging.getLogger(__name__)


def load_kp_factor_data(path: str) -> pd.DataFrame:
    """Load the KP factor data from the test file."""
    dtype_spec = {
        'id_orig': 'string',
        'id_dest': 'string',
        'kp_factor': np.float64,
    }
    return pd.read_csv(path, dtype=dtype_spec)


def test_alpha_min(alpha_min):

    assert round(alpha_min, 11) ==  7.992335e-05 #value from R code

def test_kp_factor(alpha_min, clean_distances_df, testing_config_base):
    distances_kp = clean_distances_df.copy()
    distances_kp['kp_factor'] = round(
        model_factory.compute_kp_factor(
            testing_config_base,
            alpha_min,
            clean_distances_df
        ),
        6,
    )

    distances_kp = distances_kp.sort_values(by=['id_orig', 'id_dest'])

    fixed_test_data = load_kp_factor_data(TEST_KP_FACTOR) #data from R code
    fixed_test_data.kp_factor = round(fixed_test_data.kp_factor, 6)
    fixed_test_data = fixed_test_data.sort_values(by=['id_orig', 'id_dest'])

    compare = distances_kp.merge(fixed_test_data, how = 'outer', on=['id_orig', 'id_dest'])
    compare = compare.sort_values(by=['id_orig', 'id_dest'])

    assert compare.kp_factor_x.equals(compare.kp_factor_y)


def test_compute_kp_score_with_beta_zero_is_the_mean_distance(clean_distances_df):
    '''With beta 0, the score is the mean distance, weighted by population.'''
    expected_mean = np.average(clean_distances_df['distance'], weights=clean_distances_df['population'])

    assert compute_kp_score(clean_distances_df, 0) == pytest.approx(expected_mean)


# #test model constraints
def test_open_constraint(open_precincts, testing_config_base):
    #number of open precincts as described in config
    assert len(open_precincts) == testing_config_base.precincts_open


def test_max_new_constraint(potential_precincts, open_precincts, testing_config_base):
    #number of new precincts less than maxpctnew of number open
    new_precincts = potential_precincts.intersection(open_precincts)
    print('new_precincts:', new_precincts)
    assert len(new_precincts) < testing_config_base.maxpctnew * testing_config_base.precincts_open


def test_min_old_constraint(clean_distances_df, open_precincts, potential_precincts, testing_config_base):
    #number of old precincts more than minpctold of old polls
    old_polls = len(clean_distances_df[clean_distances_df.location_type == 'polling'])
    old_precincts = open_precincts.difference(potential_precincts)
    assert len(old_precincts) >= testing_config_base.minpctold*old_polls


def test_res_assigned(polling_model, clean_distances_df):
    #each residence assigned to exactly one precinct
    #Note: ignoring the radius calculation here
    matched_residences = {key[0] for key in polling_model.matching if polling_model.matching[key].value ==1}

    all_residences = set(clean_distances_df.id_orig.unique())

    assert matched_residences == all_residences


def test_precinct_open(polling_model, open_precincts):
    #residences matched to open precincts (and all open precincts matched)
    matched_precincts = {key[1] for key in polling_model.matching if polling_model.matching[key].value ==1}

    assert matched_precincts == open_precincts


def test_capacity(polling_model, clean_distances_df, total_population, testing_config_base):
    #each open precinct doesn't serve more that capacity * total pop / number open
    matching_list= [
        (key[0], key[1], polling_model.matching[key].value)
        for key in polling_model.matching
        if polling_model.matching[key].value ==1
    ]
    matching_df = pd.DataFrame(matching_list, columns = ['id_orig', 'id_dest', 'matching'])

    #merge with clean_distances_df
    result_df = pd.merge(clean_distances_df, matching_df, on = ['id_orig', 'id_dest'])
    dest_pop_df = result_df[['id_dest', 'population']].groupby('id_dest').agg('sum')
    # pylint: disable-next=line-too-long
    assert all(dest_pop_df.population <=(testing_config_base.capacity*total_population/testing_config_base.precincts_open))


def test_result_df_has_no_weighted_dist_or_kp_factor(testing_config_base):
    '''The results drop weighted_dist and kp_factor, which only the solver uses.'''
    model_run = ModelRun(testing_config_base)

    assert DISTANCE_WEIGHTED_DIST not in model_run.result_df.columns
    assert RESULT_KP_FACTOR not in model_run.result_df.columns


def test_result_df(testing_config_base):
    # test that the result_df is correct
    model_run = ModelRun(testing_config_base)
    test_result_data = model_run.result_df

    file_name = testing_config_base.location + '.' + testing_config_base.config_name + '_results.csv'
    file_result_data = pd.read_csv(os.path.join(TESTING_RESULTS_DIR, file_name), index_col = 0)
    #convert ints to str for consistency
    file_result_data['id_orig'] = file_result_data['id_orig'].astype(str)

    pd.testing.assert_frame_equal(left=test_result_data, right=file_result_data, check_exact=True)



def test_precinct_dist_df(testing_config_base):
    #test that the precinct_distance_df is correct
    model_run = ModelRun(testing_config_base)
    test_precinct_dist_data = model_run.demographic_prec.reset_index()
    file_name = testing_config_base.location + '.' + testing_config_base.config_name + '_precinct_distances.csv'
    file_precinct_dist_data = pd.read_csv(os.path.join(TESTING_RESULTS_DIR, file_name), index_col= 0).reset_index()

    #round to rid floating point errors
    test_precinct_dist_data['weighted_dist'] = test_precinct_dist_data['weighted_dist'].round(9)
    test_precinct_dist_data['avg_dist'] = test_precinct_dist_data['avg_dist'].round(9)
    file_precinct_dist_data['weighted_dist'] = file_precinct_dist_data['weighted_dist'].round(9)
    file_precinct_dist_data['avg_dist'] = file_precinct_dist_data['avg_dist'].round(9)
    pd.testing.assert_frame_equal(left=test_precinct_dist_data, right=file_precinct_dist_data, check_exact=True)

def test_residence_dist_df(testing_config_base):
    #test that the residence_distance_df is correct

    model_run = ModelRun(testing_config_base)
    test_residence_dist_data = model_run.demographic_res.reset_index()
    file_name = testing_config_base.location + '.' + testing_config_base.config_name + '_residence_distances.csv'
    file_residence_dist_data = pd.read_csv(os.path.join(TESTING_RESULTS_DIR, file_name), index_col= 0).reset_index()

    #convert ints to str for consistency
    file_residence_dist_data['id_orig'] = file_residence_dist_data['id_orig'].astype(str)
    #round to rid floating point errors
    test_residence_dist_data['weighted_dist'] = test_residence_dist_data['weighted_dist'].round(9)
    test_residence_dist_data['avg_dist'] = test_residence_dist_data['avg_dist'].round(9)

    file_residence_dist_data['weighted_dist'] = file_residence_dist_data['weighted_dist'].round(9)
    file_residence_dist_data['avg_dist'] = file_residence_dist_data['avg_dist'].round(9)

    pd.testing.assert_frame_equal(left=test_residence_dist_data, right=file_residence_dist_data, check_exact=True)

def test_ede_df(testing_config_base):
    #test that the ede_df is correct
    model_run = ModelRun(testing_config_base)
    test_edes_data = model_run.demographic_ede
    file_name = testing_config_base.location + '.' + testing_config_base.config_name + '_edes.csv'
    file_edes_data = pd.read_csv(os.path.join(TESTING_RESULTS_DIR, file_name), index_col= 0)

    #round to rid floating point errors
    test_edes_data['y_EDE'] = test_edes_data['y_EDE'].round(9)
    test_edes_data['avg_dist'] = test_edes_data['avg_dist'].round(9)

    file_edes_data['y_EDE'] = file_edes_data['y_EDE'].round(9)
    file_edes_data['avg_dist'] = file_edes_data['avg_dist'].round(9)

    pd.testing.assert_frame_equal(left=test_edes_data, right=file_edes_data, check_exact=True)


def test_ede_df_has_distance_type_with_beta_zero(testing_config_base):
    '''With beta 0, edes still says what avg_dist measures.'''
    config_beta_zero = dataclasses.replace(testing_config_base, beta=0)
    demographic_ede = ModelRun(config_beta_zero).demographic_ede

    assert DISTANCE_DISTANCE_TYPE in demographic_ede.columns
    assert (demographic_ede[DISTANCE_DISTANCE_TYPE] == DISTANCE_TYPE_HAVERSINE_DISTANCE).all()


@pytest.mark.parametrize('failed_import', [None, 'import_edes', 'import_residence_distances'])
def test_write_results_db_returns_whether_every_upload_worked(testing_config_base, monkeypatch, failed_import):
    '''One failed table makes the whole upload a failure, in the return value and in model_runs.'''
    for import_name in ('import_edes', 'import_results', 'import_precinct_distances', 'import_residence_distances'):
        import_result = SimpleNamespace(success=import_name != failed_import)
        monkeypatch.setattr(
            model_results.imports, import_name, lambda *unused_args, result=import_result, **unused_kwargs: result,
        )
    model_run_row = SimpleNamespace(id='test_run', success=None)
    fake_query = SimpleNamespace(create_model_run=lambda **unused_kwargs: model_run_row, commit=lambda: None)
    monkeypatch.setattr(ModelRun, '_query', fake_query)
    config = dataclasses.replace(testing_config_base, db_id='test_config')

    success = ModelRun(config).write_results_db(username='test_user', commit_hash='a' * 40)

    assert success is (failed_import is None)
    assert model_run_row.success is success


def test_fixed_capacity(
    fixed_capacity_polling_model,
    clean_distances_df,
    total_population,
    testing_config_fixed_capacity,
):
    """Per-site population must respect the fixed-capacity cap.

    When ``fixed_capacity_site_number`` is set, ``model_factory.py:257-261``
    substitutes ``config.capacity`` with
    ``config.capacity * precincts_open / fixed_capacity_site_number`` before
    the standard ``capacity * total_population / precincts_open`` per-site
    cap formula runs.  The net per-site cap is therefore
    ``capacity * total_population / fixed_capacity_site_number``, independent
    of ``precincts_open`` -- see design doc at
    docs/superpowers/specs/2026-05-14-fixed-capacity-tests-design.md for the
    full derivation.
    """
    matching_list = [
        (key[0], key[1], fixed_capacity_polling_model.matching[key].value)
        for key in fixed_capacity_polling_model.matching
        if fixed_capacity_polling_model.matching[key].value == 1
    ]
    matching_df = pd.DataFrame(
        matching_list, columns=['id_orig', 'id_dest', 'matching'],
    )
    result_df = pd.merge(
        clean_distances_df, matching_df, on=['id_orig', 'id_dest'],
    )
    dest_pop_df = result_df[['id_dest', 'population']].groupby('id_dest').agg('sum')
    per_site_cap = (
        testing_config_fixed_capacity.capacity
        * total_population
        / testing_config_fixed_capacity.fixed_capacity_site_number
    )
    assert all(dest_pop_df.population <= per_site_cap)
