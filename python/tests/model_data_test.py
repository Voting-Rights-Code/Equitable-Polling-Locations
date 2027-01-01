''' Test for model_data. '''

# pylint: disable=line-too-long

import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from python.solver import model_data
from python.solver.constants import (
    CEN20_GEO_ID, DISTANCE_DEST_TYPE, DISTANCE_DISTANCE, DISTANCE_DISTANCE_M, DISTANCE_DISTANCE_TYPE,
    DISTANCE_DURATION_S, DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_LOCATION_TYPE, DISTANCE_ORIG_LAT,
    DISTANCE_ORIG_LON, DISTANCE_SOURCE, DISTANCE_SOURCE_DRIVING, DISTANCE_SOURCE_HAVERSINE, POT_LOC_LOCATION,
)
from python.solver.model_config import PollingModelConfig
from python.solver.model_data import _log_transform_metric_columns, apply_metric, insert_driving_distances

from .constants import TESTING_POTENTIAL_LOCATIONS_PATH, TESTING_DRIVING_DISTANCES_PATH, TEST_LOCATION, MAP_SOURCE_DATE, TESTING_CONFIG_DRIVING


def test_build_distance_data_columns(location_df_with_driving):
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


def test_build_distance_data_locations(testing_config_driving, location_df_with_driving):
    ''' Calls build_distance_data with driving distances and checks the locations are as expected. '''

    potential_locations_df = model_data.load_potential_locations_csv(TESTING_POTENTIAL_LOCATIONS_PATH)

    # Get the demographics block so we can get the expected GEO_IDs for id_orig
    demographics_block_df = model_data.get_demographics_block(
        census_year=testing_config_driving.census_year,
        location=testing_config_driving.location,
    )
    # Get the blockgroup to get the expected Locations
    blockgroup = model_data.get_blockgroup_gdf(testing_config_driving.census_year, TEST_LOCATION)

    expected_id_orig = demographics_block_df[CEN20_GEO_ID].unique().tolist()
    expected_id_dest = potential_locations_df[POT_LOC_LOCATION].unique().tolist() + blockgroup[POT_LOC_LOCATION].unique().tolist()

    expected_permutations = set(product(expected_id_orig, expected_id_dest))

    # Check that the built locations contain all the expected id_orig and id_dest pairs
    actual_permutations = set(location_df_with_driving[[DISTANCE_ID_ORIG, DISTANCE_ID_DEST]].apply(tuple, axis=1)) #.drop_duplicates())

    assert actual_permutations == expected_permutations, (
        f'Permutations mismatch.\n'
        f'Missing permutations: {expected_permutations - actual_permutations}\n'
        f'Unexpected permutations: {actual_permutations - expected_permutations}'
    )

    assert location_df_with_driving[DISTANCE_ORIG_LAT].notna().all(), 'orig_lat should not have null values'
    assert location_df_with_driving[DISTANCE_ORIG_LON].notna().all(), 'orig_lon should not have null values'


def test_build_distance_data_haversine_source(testing_config_base, tmp_path):
    ''' Checks that source names the data set, haversine, when the build does not use driving distances. '''
    output_path = tmp_path / 'testing_distances_tmp.csv'

    model_data.build_distance_data(
        'csv',
        census_year=testing_config_base.census_year,
        location=testing_config_base.location,
        driving=False,
        log_distance=False,
        map_source_date=MAP_SOURCE_DATE,
        potential_locations_path_override=TESTING_POTENTIAL_LOCATIONS_PATH,
        output_path_override=output_path,
    )

    sources = model_data.load_distance_data_csv(output_path)[DISTANCE_SOURCE].unique().tolist()
    assert sources == ['haversine'], f'Unexpected sources found: {sources}'


def test_build_distance_data_driving_distances(testing_config_driving, location_df_with_driving):
    ''' Checks that the driving distances in location_df_driving match those in the driving distances CSV. '''

    # Check that all location_df_driving sources are 'driving'
    sources = location_df_with_driving[DISTANCE_SOURCE].unique().tolist()
    assert sources == ['driving'], f'Unexpected sources found: {sources}'

    driving_distances_df = model_data.get_csv_driving_distances(
        testing_config_driving.census_year,
        MAP_SOURCE_DATE,
        TEST_LOCATION,
    )

    loc_df_subset = location_df_with_driving[[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M]]
    drive_df_subset = driving_distances_df[[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M]]

    merged_df = pd.merge(
        loc_df_subset,
        drive_df_subset,
        on=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST],
        how='left',
        suffixes=('_loc', '_drive') # Add suffixes to distinguish distance_m columns
    )

    comparable_df = merged_df.dropna(subset=[f'{DISTANCE_DISTANCE_M}_loc', f'{DISTANCE_DISTANCE_M}_drive'])

    mismatches = []
    for _, row in comparable_df.iterrows():
        orig = row[DISTANCE_ID_ORIG]
        dest = row[DISTANCE_ID_DEST]
        dist_loc = row[f'{DISTANCE_DISTANCE_M}_loc']
        dist_drive = row[f'{DISTANCE_DISTANCE_M}_drive']

        # pytest.approx handles floating point comparisons with a tolerance
        if not dist_loc == pytest.approx(dist_drive):
            mismatches.append(
                f'  (id_orig=\'{orig}\', id_dest=\'{dest}\'): '
                f'location_df_driving={dist_loc}, driving_distances_df={dist_drive}'
            )

    assert not mismatches, \
        'Distance mismatches found for the following (id_orig, id_dest) pairs:\n' + '\n'.join(mismatches)

def test_build_distance_data_column_output(location_df_with_driving):
    ''' Checks the distances in location_df_with_driving against those store in testing_driving_distances '''

    #read in driving distance data
    from_csv = model_data.load_driving_distances_csv(TESTING_DRIVING_DISTANCES_PATH)

    # Select 'id_orig' and 'id_dest' and 'distance_m' from build_distance_data to compare
    df = location_df_with_driving[[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M]]

    #merge for comparison
    merged_data = pd.merge(from_csv, df, on = [DISTANCE_ID_ORIG, DISTANCE_ID_DEST], suffixes = ('_from_csv', '_from_test' ))

    divergence = merged_data[merged_data[f'{DISTANCE_DISTANCE_M}_from_csv'] != merged_data[f'{DISTANCE_DISTANCE_M}_from_test']]

    assert divergence.shape[0] == 0, (f'the following origin, destination pairs have differing distances in the test and stored dataframes: {divergence}')

def _working_frame(config, distance_df):
    '''The frame as filter_distance_data receives it: a copy, with the metric applied.'''
    return apply_metric(config, distance_df.copy(deep=True))


def test_clean_data(testing_config_driving, location_df_with_driving):
    working_df = _working_frame(testing_config_driving, location_df_with_driving)
    bad_types_df = location_df_with_driving[location_df_with_driving[DISTANCE_LOCATION_TYPE].isin(testing_config_driving.bad_types)]
    num_bad_types = len(bad_types_df)
    assert num_bad_types > 0, (
        'Test data should have some bad types, but found none.'
    )

    driving_locations_results_dest_types = location_df_with_driving[DISTANCE_DEST_TYPE].unique()
    print('driving_locations_results_dest_types')
    print(driving_locations_results_dest_types)

    # Check that clean_data removes bad types when for_alpha is False
    cleaned_data_df = model_data.filter_distance_data(testing_config_driving, working_df, False)
    cleaned_data_bad_types_df = cleaned_data_df[cleaned_data_df[DISTANCE_LOCATION_TYPE].isin(testing_config_driving.bad_types)]
    num_cleaned_bad_types = len(cleaned_data_bad_types_df)

    assert num_cleaned_bad_types == 0, (
        f'Expected no bad types in cleaned data, but found {num_cleaned_bad_types} bad types.'
    )

    # Check that clean_data with alpha set to true removes all location_types that contain 'Potential' or 'centroid'
    cleaned_data_with_alpha_df = model_data.filter_distance_data(testing_config_driving, working_df, True)
    unique_location_types = cleaned_data_with_alpha_df[DISTANCE_LOCATION_TYPE].unique()

    assert not any('Potential' in s or 'centroid' in s for s in unique_location_types), (
        f'Unexpected locations from clean_data with alpha set to true should not return locations that contain "Potential" or "centroid" in location_type: {unique_location_types}'
    )

    driving_locations_results_dest_types = set(location_df_with_driving[DISTANCE_DEST_TYPE].unique().tolist())
    assert driving_locations_results_dest_types == set(['potential', 'polling', 'bg_centroid']), (
        "Expected 'potential', 'polling', and 'bg_centroid' to be in location data for test to continue"
    )

    cleaned_data_dest_types = cleaned_data_df[DISTANCE_DEST_TYPE].unique().tolist()
    assert cleaned_data_dest_types == ['potential', 'polling']


    cleaned_data_with_alpha_dest_types = cleaned_data_with_alpha_df[DISTANCE_DEST_TYPE].unique().tolist()
    assert cleaned_data_with_alpha_dest_types == ['polling']

    # Year filter: every requested year must appear as a substring in at least
    # one cleaned-data row's location_type (positive assertion — the filter
    # retains the right rows, not just removes wrong ones).  The current test
    # fixture only encodes years in the EV_YYYY_YYYY polling type, which
    # contains both 2020 and 2022; the assertion shape generalizes if the
    # fixture later gains year-distinct location_types.
    for year_str in testing_config_driving.year:
        matching = cleaned_data_df[
            cleaned_data_df[DISTANCE_LOCATION_TYPE].str.contains(year_str, regex=False)
        ]
        assert len(matching) > 0, (
            f'Expected at least one cleaned-data row with location_type '
            f'containing {year_str!r}, but found none'
        )


def test_filter_distance_data_allows_negative_distance(
        testing_config_driving, location_df_with_driving):
    ''' A negative distance is a valid log value; filter must not reject it.

    Non-negativity is enforced on RAW values at ingestion
    (_reject_negative_metric_values); filter runs downstream of the log transform,
    where a negative is log(sub-1), not invalid data. See issue #295.
    '''
    working_df = _working_frame(testing_config_driving, location_df_with_driving)
    surviving = model_data.filter_distance_data(testing_config_driving, working_df, False)
    orig = surviving.iloc[0][DISTANCE_ID_ORIG]
    dest = surviving.iloc[0][DISTANCE_ID_DEST]

    poisoned = working_df.copy(deep=True)
    cell = (poisoned[DISTANCE_ID_ORIG] == orig) & (poisoned[DISTANCE_ID_DEST] == dest)
    poisoned.loc[cell, DISTANCE_DISTANCE] = -0.5

    # Should not raise: a negative log-distance is legitimate.
    model_data.filter_distance_data(testing_config_driving, poisoned, False)


def test_filter_distance_data_allows_zero_distance(
        testing_config_driving, location_df_with_driving):
    ''' 0 is a legitimate same-point distance and must not raise. '''
    working_df = _working_frame(testing_config_driving, location_df_with_driving)
    surviving = model_data.filter_distance_data(testing_config_driving, working_df, False)
    orig = surviving.iloc[0][DISTANCE_ID_ORIG]
    dest = surviving.iloc[0][DISTANCE_ID_DEST]

    df = working_df.copy(deep=True)
    cell = (df[DISTANCE_ID_ORIG] == orig) & (df[DISTANCE_ID_DEST] == dest)
    df.loc[cell, DISTANCE_DISTANCE] = 0.0

    # Should not raise.
    model_data.filter_distance_data(testing_config_driving, df, False)


def test_load_driving_distances_csv_tolerates_duration_column(tmp_path):
    ''' The solver CSV loader must read the new 4-column schema without error. '''
    path = tmp_path / 'd.csv'
    path.write_text(
        'id_orig,id_dest,distance_m,duration_s\n'
        '1,A,100.0,12.0\n'
        '2,A,200.0,24.0\n'
    )
    df = model_data.load_driving_distances_csv(str(path))
    assert 'duration_s' in df.columns
    assert df['distance_m'].tolist() == [100.0, 200.0]
    assert df['duration_s'].tolist() == [12.0, 24.0]


def test_load_driving_distances_csv_reads_whole_number_durations_as_float(tmp_path):
    ''' A file with whole-number durations loads duration_s as float64, as distance_m is. '''
    path = tmp_path / 'd.csv'
    path.write_text(
        'id_orig,id_dest,distance_m,duration_s\n'
        '1,A,100,12\n'
        '2,A,200,24\n'
    )
    df = model_data.load_driving_distances_csv(str(path))
    assert df['duration_s'].dtype == np.float64


def test_load_driving_distances_csv_still_reads_legacy_three_column(tmp_path):
    ''' Older CSVs without duration_s still load (default distance metric). '''
    path = tmp_path / 'legacy.csv'
    path.write_text('id_orig,id_dest,distance_m\n1,A,100.0\n')
    df = model_data.load_driving_distances_csv(str(path))
    assert df['distance_m'].tolist() == [100.0]
    assert 'duration_s' not in df.columns


def test_log_transform_applies_to_duration_when_present():
    df = pd.DataFrame({
        DISTANCE_DISTANCE_M: [0.0, 100.0],
        DISTANCE_DURATION_S: [0.0, 50.0],
    })
    result = _log_transform_metric_columns(df.copy(deep=True))

    # Exactly-0 is floored per metric (0.001 m, 0.5 s) only to avoid log(0).
    assert result[DISTANCE_DISTANCE_M].tolist() == [np.log(0.001), np.log(100.0)]
    assert result[DISTANCE_DURATION_S].tolist() == [np.log(0.5), np.log(50.0)]


def test_log_transform_floors_only_exact_zero_per_metric():
    # Only exactly-0 is floored (0.001 m / 0.5 s), purely to avoid log(0).
    # Legitimately small sub-1 values keep their negative logs -- non-negativity
    # of the raw values is validated separately, before the log (issue #295).
    df = pd.DataFrame({
        DISTANCE_DISTANCE_M: [0.0, 0.5, 100.0],
        DISTANCE_DURATION_S: [0.0, 0.25, 50.0],
    })
    result = _log_transform_metric_columns(df.copy(deep=True))

    assert result[DISTANCE_DISTANCE_M].tolist() == [np.log(0.001), np.log(0.5), np.log(100.0)]
    assert result[DISTANCE_DURATION_S].tolist() == [np.log(0.5), np.log(0.25), np.log(50.0)]


def test_log_transform_skips_duration_when_absent():
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0]})
    result = _log_transform_metric_columns(df.copy(deep=True))

    assert DISTANCE_DURATION_S not in result.columns
    assert result[DISTANCE_DISTANCE_M].tolist() == [np.log(100.0)]


def _driving_config(metric):
    config = PollingModelConfig.load_config(TESTING_CONFIG_DRIVING)
    config.driving = metric != 'haversine'
    config.metric = metric
    return config


def test_filter_distance_data_names_the_distance_type_when_values_are_missing(location_df_with_driving, capsys):
    '''A driving_time run with blank durations for one origin stops, and the messages say driving time.'''
    config = _driving_config('driving_time')
    # The test driving file has no durations. Only which values are blank matters here, so copy distance_m.
    df = location_df_with_driving.copy(deep=True)
    df[DISTANCE_DURATION_S] = df[DISTANCE_DISTANCE_M]
    surviving = model_data.filter_distance_data(config, _working_frame(config, df), False)
    orig = surviving.iloc[0][DISTANCE_ID_ORIG]

    df.loc[df[DISTANCE_ID_ORIG] == orig, DISTANCE_DURATION_S] = np.nan
    working_df = apply_metric(config, df)

    with pytest.raises(ValueError, match='Some driving time values are missing'):
        model_data.filter_distance_data(config, working_df, False)
    assert 'driving time missing for 1 origin(s)' in capsys.readouterr().out


@pytest.mark.parametrize(
    'metric, expected_distance',
    [
        ('driving_time', [42.0]),
        ('driving_distance', [100.0]),
        ('haversine', [100.0]),
    ],
)
def test_apply_metric_puts_the_metric_in_distance_and_drops_the_raw_columns(metric, expected_distance):
    '''distance holds the metric's values; distance_m and duration_s are gone.'''
    config = _driving_config(metric)
    df = pd.DataFrame({
        DISTANCE_ID_ORIG: ['a'], DISTANCE_ID_DEST: ['b'],
        DISTANCE_DISTANCE_M: [100.0], DISTANCE_DURATION_S: [42.0],
    })

    result = apply_metric(config, df)

    assert result[DISTANCE_DISTANCE].tolist() == expected_distance
    assert DISTANCE_DISTANCE_M not in result.columns
    assert DISTANCE_DURATION_S not in result.columns


def test_apply_metric_keeps_the_column_position():
    '''distance and distance_type take the places of the columns that they come from.'''
    config = _driving_config('driving_distance')
    df = pd.DataFrame({
        DISTANCE_ID_ORIG: ['a'], DISTANCE_DISTANCE_M: [100.0], DISTANCE_SOURCE: [DISTANCE_SOURCE_DRIVING],
        DISTANCE_ID_DEST: ['b'],
    })

    result = apply_metric(config, df)

    assert result.columns.tolist() == [DISTANCE_ID_ORIG, DISTANCE_DISTANCE, DISTANCE_DISTANCE_TYPE, DISTANCE_ID_DEST]


def test_apply_metric_haversine_without_duration_column():
    '''A haversine frame has no duration_s column; apply_metric still works.'''
    config = _driving_config('haversine')
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0], DISTANCE_SOURCE: [DISTANCE_SOURCE_HAVERSINE]})

    result = apply_metric(config, df)

    assert result.columns.tolist() == [DISTANCE_DISTANCE, DISTANCE_DISTANCE_TYPE]
    assert result[DISTANCE_DISTANCE].tolist() == [100.0]


def test_apply_metric_driving_time_changes_the_frame_in_place(location_df_with_driving):
    '''apply_metric returns the same object, and does not copy the columns that it keeps.'''
    # Regression: a full copy of the (county-scale, multi-GB) distance frame here
    # stacked ~7 GB on top of the solver subprocess and OOM-killed county-scale
    # driving_time runs.
    config = _driving_config('driving_time')
    # The test driving file has no durations. Only the memory matters here, so copy distance_m.
    df = location_df_with_driving.copy(deep=True)
    df[DISTANCE_DURATION_S] = df[DISTANCE_DISTANCE_M]
    # pandas stores orig_lat in one block with distance_m, so a drop that copies the block moves it
    latitude_before = df[DISTANCE_ORIG_LAT].to_numpy()

    result = apply_metric(config, df)

    assert result is df
    assert np.shares_memory(latitude_before, df[DISTANCE_ORIG_LAT].to_numpy())


@pytest.mark.parametrize(
    'metric, log_distance, built_source, expected_distance_type',
    [
        ('haversine', False, 'haversine', 'haversine distance'),
        ('haversine', True, 'log haversine', 'log haversine distance'),
        ('driving_distance', False, 'driving', 'driving distance'),
        ('driving_distance', True, 'log driving', 'log driving distance'),
        ('driving_time', False, 'driving', 'driving time'),
        ('driving_time', True, 'log driving', 'log driving time'),
    ],
)
def test_apply_metric_replaces_source_with_distance_type(metric, log_distance, built_source, expected_distance_type):
    '''distance_type names what distance holds; source, which names the data set, is gone.'''
    config = _driving_config(metric)
    config.log_distance = log_distance
    df = pd.DataFrame({
        DISTANCE_DISTANCE_M: [100.0], DISTANCE_DURATION_S: [42.0], DISTANCE_SOURCE: [built_source],
    })

    result = apply_metric(config, df)

    assert result[DISTANCE_DISTANCE_TYPE].tolist() == [expected_distance_type]
    assert DISTANCE_SOURCE not in result.columns


def test_apply_metric_raises_when_duration_missing():
    config = _driving_config('driving_time')
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0]})

    with pytest.raises(ValueError, match=DISTANCE_DURATION_S) as excinfo:
        apply_metric(config, df)

    # DB duration is supported now; the guard must not claim otherwise.
    assert 'Phase 3' not in str(excinfo.value)


@pytest.mark.parametrize(
    'metric, metric_column, other_column',
    [
        ('driving_time', DISTANCE_DURATION_S, DISTANCE_DISTANCE_M),
        ('driving_distance', DISTANCE_DISTANCE_M, DISTANCE_DURATION_S),
    ],
)
def test_apply_metric_raises_when_metric_column_is_all_blank(metric, metric_column, other_column):
    '''A driving metric whose metric column is present but blank on every row
    raises the same error as a missing column, naming that column.'''
    config = _driving_config(metric)
    df = pd.DataFrame({metric_column: [np.nan, np.nan], other_column: [100.0, 200.0]})

    with pytest.raises(ValueError, match=metric_column):
        apply_metric(config, df)


@pytest.mark.parametrize(
    'log_distance, cached_file_name',
    [(False, 'testing_driving_distances_2020.csv'), (True, 'testing_driving_distances_2020_log.csv')],
)
def test_apply_metric_error_names_the_cached_file(log_distance, cached_file_name):
    '''The error names the cached distance file of the config, as a stale one can be the cause.'''
    config = _driving_config('driving_time')
    config.log_distance = log_distance
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0]})

    with pytest.raises(ValueError, match=f'delete the cached file .*{cached_file_name}'):
        apply_metric(config, df)


def test_apply_metric_raises_when_distance_missing_for_driving_distance():
    '''driving_distance with no distance_m column raises, naming the column.'''
    config = _driving_config('driving_distance')
    df = pd.DataFrame({DISTANCE_DURATION_S: [42.0]})

    with pytest.raises(ValueError, match=DISTANCE_DISTANCE_M):
        apply_metric(config, df)


def test_apply_metric_accepts_metric_column_with_some_blanks():
    '''A metric column with some blank rows passes; filter_distance_data reports those rows.'''
    config = _driving_config('driving_time')
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0, 200.0], DISTANCE_DURATION_S: [42.0, np.nan]})

    result = apply_metric(config, df)

    assert result[DISTANCE_DISTANCE].tolist()[0] == 42.0


def test_driving_time_uses_log_transformed_duration():
    # With log_distance on, the build log-transforms duration_s; a driving_time run
    # must then optimize on log(duration), not raw seconds. This locks the
    # composition of the build transform and apply_metric.
    config = _driving_config('driving_time')
    df = pd.DataFrame({DISTANCE_DISTANCE_M: [100.0], DISTANCE_DURATION_S: [50.0]})

    logged_df = _log_transform_metric_columns(df.copy(deep=True))
    result = apply_metric(config, logged_df)

    assert result[DISTANCE_DISTANCE].tolist() == [np.log(50.0)]


def test_insert_driving_distances_carries_duration_s():
    base_df = pd.DataFrame({
        DISTANCE_ID_ORIG: ['a', 'b'], DISTANCE_ID_DEST: ['x', 'y'],
    })
    driving_df = pd.DataFrame({
        DISTANCE_ID_ORIG: ['a', 'b'], DISTANCE_ID_DEST: ['x', 'y'],
        DISTANCE_DISTANCE_M: [100.0, 200.0], DISTANCE_DURATION_S: [10.0, 20.0],
    })

    combined = insert_driving_distances(base_df, driving_df)

    assert combined[DISTANCE_DISTANCE_M].tolist() == [100.0, 200.0]
    assert combined[DISTANCE_DURATION_S].tolist() == [10.0, 20.0]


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
    assert distance_df[DISTANCE_DISTANCE_M].tolist() == pytest.approx([math.log(0.001)] * len(distance_df))


def test_build_distance_data_log_transforms_duration(testing_config_driving, tmp_path, monkeypatch):
    ''' With driving and log_distance, the build writes log(duration_s), and a duration of 0 as log(0.5). '''
    driving_distances_df = model_data.load_driving_distances_csv(TESTING_DRIVING_DISTANCES_PATH)
    driving_distances_df[DISTANCE_DURATION_S] = 100.0
    driving_distances_df.loc[0, DISTANCE_DURATION_S] = 0.0
    zero_origin = driving_distances_df.loc[0, DISTANCE_ID_ORIG]
    zero_destination = driving_distances_df.loc[0, DISTANCE_ID_DEST]
    monkeypatch.setattr(model_data, 'get_csv_driving_distances', lambda *args, **kwargs: driving_distances_df)
    output_path = tmp_path / 'log_driving_durations.csv'

    model_data.build_distance_data(
        'csv',
        census_year=testing_config_driving.census_year,
        location=TEST_LOCATION,
        driving=True,
        log_distance=True,
        map_source_date=MAP_SOURCE_DATE,
        potential_locations_path_override=TESTING_POTENTIAL_LOCATIONS_PATH,
        output_path_override=str(output_path),
    )

    distance_df = pd.read_csv(output_path, index_col=0, dtype={DISTANCE_ID_ORIG: str, DISTANCE_ID_DEST: str})
    is_zero_pair = (distance_df[DISTANCE_ID_ORIG] == zero_origin) & (distance_df[DISTANCE_ID_DEST] == zero_destination)
    other_durations = distance_df.loc[~is_zero_pair, DISTANCE_DURATION_S].dropna()
    assert distance_df.loc[is_zero_pair, DISTANCE_DURATION_S].tolist() == pytest.approx([math.log(0.5)])
    assert len(other_durations) > 0
    assert other_durations.tolist() == pytest.approx([math.log(100.0)] * len(other_durations))

