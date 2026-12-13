''' Test for model_data. '''

# pylint: disable=line-too-long

import math
from itertools import product

import pandas as pd
import pytest

from python.solver import model_data

from .constants import TESTING_POTENTIAL_LOCATIONS_PATH, TESTING_DRIVING_DISTANCES_PATH, TEST_LOCATION, MAP_SOURCE_DATE


def test_build_source_columns(location_df_with_driving):
    ''' Checks that the columns in the location_df_driving match the expected columns. '''

    expected_columns = [
        'id_orig', 'id_dest', 'address', 'dest_lat', 'dest_lon', 'orig_lat',
        'orig_lon', 'location_type', 'dest_type', 'population', 'hispanic',
        'non_hispanic', 'white', 'black', 'native', 'asian', 'pacific_islander',
        'other', 'multiple_races', 'distance_m', 'source'
    ]

    actual_columns = location_df_with_driving.columns.tolist()

    assert actual_columns == expected_columns, (
        f'Column mismatch.\n'
        f'Expected: {expected_columns}\n'
        f'Actual: {actual_columns}'
    )


def test_build_source_locations(testing_config_driving, location_df_with_driving):
    ''' Calls build_source with driving distances and checks the locations are as expected. '''

    potential_locations_df = model_data.load_potential_locations_csv(TESTING_POTENTIAL_LOCATIONS_PATH)
    # location_df_with_driving = model_data.load_locations_csv(build_source_ouput_tmp_path)

    # Get the demographics block so we can get the expected GEO_IDs for id_orig
    demographics_block_df = model_data.get_demographics_block(
        census_year=testing_config_driving.census_year,
        location=testing_config_driving.location,
    )
    # Get the blockgroup to get the expected Locations
    blockgroup = model_data.get_blockgroup_gdf(testing_config_driving.census_year, TEST_LOCATION)

    expected_id_orig = demographics_block_df['GEO_ID'].unique().tolist()
    expected_id_dest = potential_locations_df['Location'].unique().tolist() + blockgroup['Location'].unique().tolist()

    expected_permutations = set(product(expected_id_orig, expected_id_dest))

    # Check that the built locations contain all the expected id_orig and id_dest pairs
    actual_permutations = set(location_df_with_driving[['id_orig', 'id_dest']].apply(tuple, axis=1)) #.drop_duplicates())

    assert actual_permutations == expected_permutations, (
        f'Permutations mismatch.\n'
        f'Missing permutations: {expected_permutations - actual_permutations}\n'
        f'Unexpected permutations: {actual_permutations - expected_permutations}'
    )

    assert location_df_with_driving['orig_lat'].notna().all(), 'orig_lat should not have null values'
    assert location_df_with_driving['orig_lon'].notna().all(), 'orig_lon should not have null values'


def test_build_source_driving_distances(testing_config_driving, location_df_with_driving):
    ''' Checks that the driving distances in location_df_driving match those in the driving distances CSV. '''

    # Check that all location_df_driving sources are 'driving distance'
    sources = location_df_with_driving['source'].unique().tolist()
    assert sources == ['driving distance'], f'Unexpected sources found: {sources}'

    driving_distances_df = model_data.get_csv_driving_distances(
        testing_config_driving.census_year,
        MAP_SOURCE_DATE,
        TEST_LOCATION,
    )

    loc_df_subset = location_df_with_driving[['id_orig', 'id_dest', 'distance_m']]
    drive_df_subset = driving_distances_df[['id_orig', 'id_dest', 'distance_m']]

    merged_df = pd.merge(
        loc_df_subset,
        drive_df_subset,
        on=['id_orig', 'id_dest'],
        how='left',
        suffixes=('_loc', '_drive') # Add suffixes to distinguish distance_m columns
    )

    comparable_df = merged_df.dropna(subset=['distance_m_loc', 'distance_m_drive'])

    mismatches = []
    for _, row in comparable_df.iterrows():
        orig = row['id_orig']
        dest = row['id_dest']
        dist_loc = row['distance_m_loc']
        dist_drive = row['distance_m_drive']

        # pytest.approx handles floating point comparisons with a tolerance
        if not dist_loc == pytest.approx(dist_drive):
            mismatches.append(
                f'  (id_orig=\'{orig}\', id_dest=\'{dest}\'): '
                f'location_df_driving={dist_loc}, driving_distances_df={dist_drive}'
            )

    assert not mismatches, \
        'Distance mismatches found for the following (id_orig, id_dest) pairs:\n' + '\n'.join(mismatches)

def test_build_source_column_output(location_df_with_driving):
    ''' Checks the distances in location_df_with_driving against those store in testing_driving_distances '''

    #read in driving distance data
    from_csv = model_data.load_driving_distances_csv(TESTING_DRIVING_DISTANCES_PATH)

    # Select 'id_orig' and 'id_dest' and 'distance_m' from build source to compare
    df = location_df_with_driving[['id_orig', 'id_dest', 'distance_m']]

    #merge for comparison
    merged_data = pd.merge(from_csv, df, on = ['id_orig', 'id_dest'], suffixes = ('_from_csv', '_from_test' ))

    divergence = merged_data[merged_data['distance_m_from_csv'] != merged_data['distance_m_from_test']]

    assert divergence.shape[0] == 0, (f'the following origin, destination pairs have differing distances in the test and stored dataframes: {divergence}')

def test_clean_data(testing_config_driving, location_df_with_driving):
    bad_types_df = location_df_with_driving[location_df_with_driving['location_type'].isin(testing_config_driving.bad_types)]
    num_bad_types = len(bad_types_df)
    assert num_bad_types > 0, (
        'Test data should have some bad types, but found none.'
    )

    driving_locations_results_dest_types = location_df_with_driving['dest_type'].unique()
    print('driving_locations_results_dest_types')
    print(driving_locations_results_dest_types)

    # Check that clean_data removes bad types when for_alpha is False
    cleaned_data_df = model_data.filter_distance_data(testing_config_driving, location_df_with_driving, False)
    cleaned_data_bad_types_df = cleaned_data_df[cleaned_data_df['location_type'].isin(testing_config_driving.bad_types)]
    num_cleaned_bad_types = len(cleaned_data_bad_types_df)

    assert num_cleaned_bad_types == 0, (
        f'Expected no bad types in cleaned data, but found {num_cleaned_bad_types} bad types.'
    )

    # Check that clean_data with alpha set to true removes all location_types that contain 'Potential' or 'centroid'
    cleaned_data_with_alpha_df = model_data.filter_distance_data(testing_config_driving, location_df_with_driving, True)
    unique_location_types = cleaned_data_with_alpha_df['location_type'].unique()

    assert not any('Potential' in s or 'centroid' in s for s in unique_location_types), (
        f'Unexpected locations from clean_data with alpha set to true should not return locations that contain "Potential" or "centroid" in location_type: {unique_location_types}'
    )

    driving_locations_results_dest_types = set(location_df_with_driving['dest_type'].unique().tolist())
    assert driving_locations_results_dest_types == set(['potential', 'polling', 'bg_centroid']), (
        "Expected 'potential', 'polling', and 'bg_centroid' to be in location data for test to continue"
    )

    cleaned_data_dest_types = cleaned_data_df['dest_type'].unique().tolist()
    assert cleaned_data_dest_types == ['potential', 'polling']


    cleaned_data_with_alpha_dest_types = cleaned_data_with_alpha_df['dest_type'].unique().tolist()
    assert cleaned_data_with_alpha_dest_types == ['polling']

    # Year filter: every requested year must appear as a substring in at least
    # one cleaned-data row's location_type (positive assertion — the filter
    # retains the right rows, not just removes wrong ones).  The current test
    # fixture only encodes years in the EV_YYYY_YYYY polling type, which
    # contains both 2020 and 2022; the assertion shape generalizes if the
    # fixture later gains year-distinct location_types.
    for year_str in testing_config_driving.year:
        matching = cleaned_data_df[
            cleaned_data_df['location_type'].str.contains(year_str, regex=False)
        ]
        assert len(matching) > 0, (
            f'Expected at least one cleaned-data row with location_type '
            f'containing {year_str!r}, but found none'
        )


def test_filter_distance_data_raises_and_names_origin_on_negative(
        testing_config_driving, location_df_with_driving, capsys):
    ''' A negative distance_m on a surviving row is rejected like a missing one. '''
    # Choose an origin that survives filtering, so the negative reaches the gate.
    surviving = model_data.filter_distance_data(
        testing_config_driving, location_df_with_driving, False)
    bad_origin = surviving.iloc[0]['id_orig']

    poisoned = location_df_with_driving.copy(deep=True)
    # Poison every row for that origin so it has no valid distance left and is
    # named in the diagnostic (matches the existing set-difference reporting).
    poisoned.loc[poisoned['id_orig'] == bad_origin, 'distance_m'] = -1.0

    with pytest.raises(ValueError):
        model_data.filter_distance_data(testing_config_driving, poisoned, False)
    assert str(bad_origin) in capsys.readouterr().out


def test_filter_distance_data_raises_on_single_negative_cell(
        testing_config_driving, location_df_with_driving):
    ''' Even one negative cell on a surviving row triggers the gate. '''
    surviving = model_data.filter_distance_data(
        testing_config_driving, location_df_with_driving, False)
    orig = surviving.iloc[0]['id_orig']
    dest = surviving.iloc[0]['id_dest']

    poisoned = location_df_with_driving.copy(deep=True)
    cell = (poisoned['id_orig'] == orig) & (poisoned['id_dest'] == dest)
    poisoned.loc[cell, 'distance_m'] = -0.5

    with pytest.raises(ValueError):
        model_data.filter_distance_data(testing_config_driving, poisoned, False)


def test_filter_distance_data_allows_zero_distance(
        testing_config_driving, location_df_with_driving):
    ''' 0 is a legitimate same-point distance and must not raise. '''
    surviving = model_data.filter_distance_data(
        testing_config_driving, location_df_with_driving, False)
    orig = surviving.iloc[0]['id_orig']
    dest = surviving.iloc[0]['id_dest']

    df = location_df_with_driving.copy(deep=True)
    cell = (df['id_orig'] == orig) & (df['id_dest'] == dest)
    df.loc[cell, 'distance_m'] = 0.0

    # Should not raise.
    model_data.filter_distance_data(testing_config_driving, df, False)


def test_build_distance_data_log_replaces_zero_distance(testing_config_driving, tmp_path, monkeypatch):
    ''' With log_distance, a distance of 0 is written as log(0.001). '''
    monkeypatch.setattr(model_data, 'haversine', lambda *args, **kwargs: 0.0)
    output_path = tmp_path / 'log_zero_distances.csv'

    model_data.build_distance_data(
        'csv',
        census_year=testing_config_driving.census_year,
        location=TEST_LOCATION,
        driving=False,
        log_distance=True,
        potential_locations_path_override=TESTING_POTENTIAL_LOCATIONS_PATH,
        output_path_override=str(output_path),
    )

    distance_df = pd.read_csv(output_path, index_col=0)
    assert len(distance_df) > 0
    assert distance_df['distance_m'].tolist() == pytest.approx([math.log(0.001)] * len(distance_df))

