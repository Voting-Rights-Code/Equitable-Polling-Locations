'''Tests for python/utils/driving_distance_matrix.py.'''
import io
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from python.solver.constants import (
    DISTANCE_DISTANCE_M, DISTANCE_DURATION_S, DISTANCE_ID_DEST, DISTANCE_ID_ORIG,
)
from python.utils.driving_distance_matrix import (
    MATRIX_CELL_LIMIT,
    MAX_SOURCES_PER_BATCH,
    _LEVEL_DEFAULT,
    _LEVEL_V,
    _LEVEL_VV,
    _emit,
    _reject_negative_metric_values,
    build_distance_matrix,
    concat_nonempty,
    get_origins_with_blank_metrics,
    matrix_response_to_long_df,
    identify_unmatched_pairs,
)
from python.utils.ors_client import OrsMatrixError

# Two origins, one destination — coordinates are arbitrary; not exercised
# by anything using this constant.
SAMPLE_LOCATIONS = {
    's0': [-84.0000, 33.9500],
    's1': [-84.0000, 33.9510],
    'd':  [-84.1000, 34.0000],
}


class TestConcatNonempty:
    '''Concatenate frames while leaving out the empty ones.'''

    def test_empty_frame_does_not_change_the_result(self):
        '''An empty frame in the list changes neither the rows nor the dtypes.'''
        empty = pd.DataFrame(columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M])
        rows = pd.DataFrame({DISTANCE_ID_ORIG: ['s0'], DISTANCE_ID_DEST: ['d'], DISTANCE_DISTANCE_M: [12.5]})

        result = concat_nonempty([empty, rows])

        pd.testing.assert_frame_equal(result, rows)

    def test_all_empty_returns_an_empty_frame_with_the_columns(self):
        '''A list of empty frames gives an empty frame that keeps the column names.'''
        empty = pd.DataFrame(columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M])

        result = concat_nonempty([empty, empty])

        assert result.empty
        assert list(result.columns) == [DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M]


class TestGetOriginsWithBlankMetrics:
    '''Identify origins with any null distance_m or duration_s.'''

    def test_returns_origins_with_a_blank_distance(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'a', 'b', 'b', 'c'],
            DISTANCE_ID_DEST: ['x', 'y', 'x', 'y', 'x'],
            DISTANCE_DISTANCE_M: [10.0, None, 20.0, 30.0, None],
            DISTANCE_DURATION_S: [1.0, 2.0, 3.0, 4.0, 5.0],
        })
        assert get_origins_with_blank_metrics(df) == {'a', 'c'}

    def test_returns_origins_with_a_blank_duration(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'a', 'b', 'b', 'c'],
            DISTANCE_ID_DEST: ['x', 'y', 'x', 'y', 'x'],
            DISTANCE_DISTANCE_M: [10.0, 15.0, 20.0, 30.0, 40.0],
            DISTANCE_DURATION_S: [1.0, None, 3.0, 4.0, None],
        })
        assert get_origins_with_blank_metrics(df) == {'a', 'c'}

    def test_returns_every_origin_when_duration_column_is_absent(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'b'],
            DISTANCE_ID_DEST: ['x', 'x'],
            DISTANCE_DISTANCE_M: [10.0, 20.0],
        })
        assert get_origins_with_blank_metrics(df) == {'a', 'b'}

    def test_returns_empty_set_when_none_missing(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'b'],
            DISTANCE_ID_DEST: ['x', 'x'],
            DISTANCE_DISTANCE_M: [10.0, 20.0],
            DISTANCE_DURATION_S: [1.0, 2.0],
        })
        assert get_origins_with_blank_metrics(df) == set()


class TestMatrixResponseToLongDf:
    '''Reshape source x dest 2-D distances into a long DataFrame.'''

    def test_three_columns_id_orig_id_dest_distance_m(self):
        df = matrix_response_to_long_df(
            source_names=['a', 'b'],
            dest_names=['x', 'y'],
            distances=[[0.0, 100.0], [200.0, 0.0]],
            durations=[[0.0, 9.0], [18.0, 0.0]],
        )
        assert set(df.columns) == {'id_orig', 'id_dest', 'distance_m', 'duration_s'}

    def test_row_count_is_sources_times_dests(self):
        df = matrix_response_to_long_df(
            source_names=['a', 'b', 'c'],
            dest_names=['x', 'y'],
            distances=[[1, 2], [3, 4], [5, 6]],
            durations=[[0, 0], [0, 0], [0, 0]],
        )
        assert len(df) == 6

    def test_values_align_with_source_dest_pairs(self):
        df = matrix_response_to_long_df(
            source_names=['a', 'b'],
            dest_names=['x', 'y'],
            distances=[[10.0, 20.0], [30.0, 40.0]],
            durations=[[1.0, 2.0], [3.0, 4.0]],
        )
        a_x = df.loc[(df[DISTANCE_ID_ORIG] == 'a') & (df[DISTANCE_ID_DEST] == 'x'), DISTANCE_DISTANCE_M].iloc[0]
        b_y = df.loc[(df[DISTANCE_ID_ORIG] == 'b') & (df[DISTANCE_ID_DEST] == 'y'), DISTANCE_DISTANCE_M].iloc[0]
        assert a_x == 10.0
        assert b_y == 40.0

    def test_all_null_response_gives_a_numeric_column(self):
        '''A response in which no pair has a route still gives numeric distance_m and duration_s columns.'''
        df = matrix_response_to_long_df(
            source_names=['a'],
            dest_names=['x', 'y'],
            distances=[[None, None]],
            durations=[[None, None]],
        )
        assert pd.api.types.is_float_dtype(df[DISTANCE_DISTANCE_M])
        assert df[DISTANCE_DISTANCE_M].isna().all()
        assert pd.api.types.is_float_dtype(df[DISTANCE_DURATION_S])
        assert df[DISTANCE_DURATION_S].isna().all()


class TestBuildDistanceMatrix:
    '''Top-level orchestration: batch, retry, reshape.'''

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_returns_long_form_for_single_batch(self, mock_query):
        mock_query.return_value = {'distance': [[0.0, 100.0], [200.0, 0.0]], 'duration': [[0.0, 12.0], [24.0, 0.0]]}
        locations = {'a': [-84.0, 33.9], 'b': [-84.1, 34.0]}
        result = build_distance_matrix(
            locations=locations,
            source_ids=['a'],
            dest_ids=['b'],
            matrix_url='http://ors:8080/ors/v2/matrix/driving-car',
            log_fh=io.StringIO(),
            verbosity=0,
        )
        assert set(result.columns) == {'id_orig', 'id_dest', 'distance_m', 'duration_s'}
        # Only the 'a' -> 'b' pair is asked for; the helper requests only that pair.
        assert len(result) == 1

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_batches_when_sources_exceed_cell_limit(self, mock_query):
        # 5 destinations x batch size N must keep cells <= MATRIX_CELL_LIMIT (2500).
        # With 5 dests, max sources/batch is floor(2500/5) - 1 = 499; capped at 10.
        mock_query.return_value = {'distance': [[0.0] * 5], 'duration': [[0.0] * 5]}
        locations = {f's{i}': [0.0, 0.0] for i in range(25)}
        locations.update({f'd{j}': [1.0, 1.0] for j in range(5)})
        build_distance_matrix(
            locations=locations,
            source_ids=[f's{i}' for i in range(25)],
            dest_ids=[f'd{j}' for j in range(5)],
            matrix_url='http://ors:8080/ors/v2/matrix/driving-car',
            log_fh=io.StringIO(),
            verbosity=0,
        )
        # With 25 sources and batch <= 10, query_matrix is called at least 3 times.
        assert mock_query.call_count >= 3
        for call in mock_query.call_args_list:
            sources = call.args[1] if len(call.args) > 1 else call.kwargs.get('sources')
            assert len(sources) <= MAX_SOURCES_PER_BATCH
        # MATRIX_CELL_LIMIT is exposed for callers that want to compute their own batches.
        assert MATRIX_CELL_LIMIT == 2500

    @patch('python.utils.driving_distance_matrix.query_directions')
    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_retries_individual_sources_on_batch_failure(self, mock_matrix, mock_directions):
        mock_matrix.side_effect = OrsMatrixError('batch failed')
        mock_directions.return_value = (12345.0, 600.0)
        locations = {'a': [-84.0, 33.9], 'b': [-84.1, 34.0]}
        result = build_distance_matrix(
            locations=locations,
            source_ids=['a'],
            dest_ids=['b'],
            matrix_url='http://ors:8080/ors/v2/matrix/driving-car',
            log_fh=io.StringIO(),
            verbosity=0,
        )
        # query_directions should have been called for the failing source x each dest.
        assert mock_directions.called
        assert (result[DISTANCE_DISTANCE_M] == 12345.0).any()
        retried_row = result[result[DISTANCE_DISTANCE_M] == 12345.0]
        assert retried_row[DISTANCE_DURATION_S].tolist() == [600.0]
        # The directions URL must be derived from the matrix URL via the project helper.
        expected_directions_url = 'http://ors:8080/ors/v2/directions/driving-car'
        for call in mock_directions.call_args_list:
            assert call.args[2] == expected_directions_url


class TestUnroutableOriginsAreDropped:
    '''An unroutable origin yields no rows — never a fabricated estimate.'''

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_unroutable_origin_rows_are_dropped_not_fabricated(self, mock_query):
        '''An origin ORS cannot route gets no row at all — not null, not estimated.'''
        # s0 routes, s1 doesn't
        mock_query.return_value = {'distance': [[100.0], [np.nan]], 'duration': [[12.0], [np.nan]]}
        log_fh = io.StringIO()
        df = build_distance_matrix(
            locations=SAMPLE_LOCATIONS,
            source_ids=['s0', 's1'],
            dest_ids=['d'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=0,
        )
        assert set(df[DISTANCE_ID_ORIG]) == {'s0'}
        assert df[DISTANCE_DISTANCE_M].notna().all()
        assert df[DISTANCE_DURATION_S].notna().all()

    @patch('python.utils.driving_distance_matrix._batch_size', return_value=1)
    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_batch_with_no_route_at_all_is_dropped(self, mock_query, mock_batch_size):
        '''A batch in which every pair is null is dropped, and the routed batch is kept.'''
        # s0 routes; the batch of s1 is all null
        mock_query.side_effect = [
            {'distance': [[100.0]], 'duration': [[12.0]]},
            {'distance': [[None]], 'duration': [[None]]},
        ]
        df = build_distance_matrix(
            locations=SAMPLE_LOCATIONS,
            source_ids=['s0', 's1'],
            dest_ids=['d'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=io.StringIO(), verbosity=0,
        )
        assert mock_batch_size.called
        assert mock_query.call_count == 2
        assert set(df[DISTANCE_ID_ORIG]) == {'s0'}
        assert list(df[DISTANCE_DISTANCE_M]) == [100.0]
        assert list(df[DISTANCE_DURATION_S]) == [12.0]


class TestIdentifyUnmatchedPairs:
    '''Identify (id_orig, id_dest) pairs missing from an existing output CSV.'''

    def test_returns_existing_pairs_unchanged_and_remaining_pairs_to_fetch(self, tmp_path):
        existing_csv = tmp_path / 'partial.csv'
        pd.DataFrame({
            'id_orig': ['a', 'a'],
            'id_dest': ['x', 'y'],
            'distance_m': [100.0, 200.0],
            'duration_s': [10.0, 20.0],
        }).to_csv(existing_csv, index=False)

        existing_df, remaining_pairs = identify_unmatched_pairs(
            existing_csv,
            source_ids=['a', 'b'],
            dest_ids=['x', 'y'],
        )
        assert len(existing_df) == 2
        # b x {x, y} are the only pairs not yet present.
        assert set(remaining_pairs) == {('b', 'x'), ('b', 'y')}

    def test_returns_empty_existing_when_file_absent(self, tmp_path):
        existing_df, remaining_pairs = identify_unmatched_pairs(
            tmp_path / 'absent.csv',
            source_ids=['a'],
            dest_ids=['x'],
        )
        assert existing_df.empty
        assert set(remaining_pairs) == {('a', 'x')}

    def test_numeric_geoids_already_present_are_recognized(self, tmp_path):
        '''Numeric-looking GEOIDs must match str source_ids so they're recognized as already present.
        pd.read_csv infers id_orig as int64 for numeric census-block GEOIDs, silently preventing a match
        due to type mismatch.
        '''
        existing_csv = tmp_path / 'partial.csv'
        pd.DataFrame({
            'id_orig': ['540610120004019', '540610120004019'],
            'id_dest': ['University High School', 'Triune-Halleck VFD'],
            'distance_m': [100.0, 200.0],
            'duration_s': [10.0, 20.0],
        }).to_csv(existing_csv, index=False)

        existing_df, remaining_pairs = identify_unmatched_pairs(
            existing_csv,
            source_ids=['540610120004019'],
            dest_ids=['University High School', 'Triune-Halleck VFD'],
        )
        # The CSV already covers every requested pair, so nothing remains.
        assert remaining_pairs == []
        # id_orig must load as str (not int64) so the CLI's later concat +
        # drop_duplicates keys match the freshly-fetched str ids.
        assert existing_df['id_orig'].dtype == object
        assert existing_df['id_orig'].iloc[0] == '540610120004019'

    def test_legacy_file_with_no_duration_column_fetches_every_pair_again(self, tmp_path):
        '''A file from before duration existed has no present pairs, so every pair is fetched.'''
        existing_csv = tmp_path / 'legacy.csv'
        pd.DataFrame({
            'id_orig': ['a', 'a'],
            'id_dest': ['x', 'y'],
            'distance_m': [100.0, 200.0],
        }).to_csv(existing_csv, index=False)

        existing_df, remaining_pairs = identify_unmatched_pairs(
            existing_csv,
            source_ids=['a'],
            dest_ids=['x', 'y'],
        )
        assert len(existing_df) == 2
        assert set(remaining_pairs) == {('a', 'x'), ('a', 'y')}

    @pytest.mark.parametrize(
        'distance_m, duration_s',
        [
            (200.0, None),
            (None, 20.0),
            (None, None),
        ],
        ids=['blank_duration', 'blank_distance', 'both_blank'],
    )
    def test_row_with_any_blank_metric_is_fetched_again(self, tmp_path, distance_m, duration_s):
        '''A row with a blank distance_m, a blank duration_s, or both is fetched again;
        a row with both values filled is not.'''
        existing_csv = tmp_path / 'incomplete.csv'
        pd.DataFrame({
            'id_orig': ['a', 'a'],
            'id_dest': ['x', 'y'],
            'distance_m': [100.0, distance_m],
            'duration_s': [10.0, duration_s],
        }).to_csv(existing_csv, index=False)

        _, remaining_pairs = identify_unmatched_pairs(
            existing_csv,
            source_ids=['a'],
            dest_ids=['x', 'y'],
        )
        assert remaining_pairs == [('a', 'y')]


class TestEmitHelper:
    '''_emit writes to log_fh always; to stdout only when level <= verbosity.'''

    def test_level_default_always_visible_in_log_and_screen_at_verbosity_0(self, capsys):
        log_fh = io.StringIO()
        _emit('hello', _LEVEL_DEFAULT, log_fh, 0)
        assert log_fh.getvalue() == 'hello\n'
        assert capsys.readouterr().out == 'hello\n'

    def test_level_v_hidden_from_screen_at_verbosity_0_but_in_log(self, capsys):
        log_fh = io.StringIO()
        _emit('per-batch', _LEVEL_V, log_fh, 0)
        assert log_fh.getvalue() == 'per-batch\n'
        assert capsys.readouterr().out == ''

    def test_level_v_appears_on_screen_at_verbosity_1(self, capsys):
        log_fh = io.StringIO()
        _emit('per-batch', _LEVEL_V, log_fh, 1)
        assert log_fh.getvalue() == 'per-batch\n'
        assert capsys.readouterr().out == 'per-batch\n'

    def test_level_vv_hidden_from_screen_at_verbosity_1(self, capsys):
        log_fh = io.StringIO()
        _emit('retry', _LEVEL_VV, log_fh, 1)
        assert log_fh.getvalue() == 'retry\n'
        assert capsys.readouterr().out == ''

    def test_level_vv_appears_on_screen_at_verbosity_2(self, capsys):
        log_fh = io.StringIO()
        _emit('retry', _LEVEL_VV, log_fh, 2)
        assert log_fh.getvalue() == 'retry\n'
        assert capsys.readouterr().out == 'retry\n'

    def test_level_constants_match_expected_integers(self):
        assert (_LEVEL_DEFAULT, _LEVEL_V, _LEVEL_VV) == (0, 1, 2)


class TestVerbosityGating:
    '''build_distance_matrix writes per-batch + retry events at the right levels.'''

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_per_batch_in_log_but_not_screen_at_default(self, mock_query, capsys):
        mock_query.return_value = {'distance': [[0.0]], 'duration': [[0.0]]}
        log_fh = io.StringIO()
        build_distance_matrix(
            locations={'a': [-84.0, 33.9], 'd': [-84.1, 34.0]},
            source_ids=['a'], dest_ids=['d'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=0,
        )
        # batch-progress format is '{done}/{total}: {elapsed:.2f}s'
        assert '1/1:' in log_fh.getvalue()
        assert '1/1:' not in capsys.readouterr().out

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_per_batch_appears_on_screen_at_v(self, mock_query, capsys):
        mock_query.return_value = {'distance': [[0.0]], 'duration': [[0.0]]}
        log_fh = io.StringIO()
        build_distance_matrix(
            locations={'a': [-84.0, 33.9], 'd': [-84.1, 34.0]},
            source_ids=['a'], dest_ids=['d'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=1,
        )
        assert '1/1:' in log_fh.getvalue()
        assert '1/1:' in capsys.readouterr().out

    @patch('python.utils.driving_distance_matrix.query_directions')
    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_retry_hidden_at_v_visible_at_vv(self, mock_matrix, mock_directions, capsys):
        mock_matrix.side_effect = OrsMatrixError('boom')
        mock_directions.return_value = (100.0, 10.0)

        log_fh = io.StringIO()
        build_distance_matrix(
            locations={'a': [-84.0, 33.9], 'b': [-84.1, 34.0]},
            source_ids=['a'], dest_ids=['b'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=1,
        )
        assert 'retrying source a' in log_fh.getvalue()
        assert 'retrying source a' not in capsys.readouterr().out

        log_fh = io.StringIO()
        build_distance_matrix(
            locations={'a': [-84.0, 33.9], 'b': [-84.1, 34.0]},
            source_ids=['a'], dest_ids=['b'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=2,
        )
        assert 'retrying source a' in capsys.readouterr().out


class TestRejectNegativeMetricValues:
    '''A negative distance_m OR duration_s is invalid and raises; 0/positive/null pass.'''

    def test_negative_distance_raises(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'b'],
            DISTANCE_ID_DEST: ['x', 'x'],
            DISTANCE_DISTANCE_M: [-1.0, 50.0],
            DISTANCE_DURATION_S: [12.0, 30.0],
        })
        with pytest.raises(ValueError, match='negative'):
            _reject_negative_metric_values(df)

    def test_negative_duration_raises(self):
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'b'],
            DISTANCE_ID_DEST: ['x', 'x'],
            DISTANCE_DISTANCE_M: [10.0, 50.0],
            DISTANCE_DURATION_S: [-2.0, 30.0],
        })
        with pytest.raises(ValueError, match='negative'):
            _reject_negative_metric_values(df)

    def test_zero_positive_and_null_values_pass(self):
        # 0 (a residence at its own polling place) and ORS nulls (no-route, NaN)
        # are valid, not negative, so the check must not raise.
        df = pd.DataFrame({
            DISTANCE_ID_ORIG: ['a', 'b', 'c'],
            DISTANCE_ID_DEST: ['x', 'x', 'x'],
            DISTANCE_DISTANCE_M: [0.0, 50.0, float('nan')],
            DISTANCE_DURATION_S: [0.0, 30.0, float('nan')],
        })
        _reject_negative_metric_values(df)


class TestBuildMatrixNegativeHandling:
    '''A negative matrix cell is invalid and aborts the build with a ValueError.'''

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_negative_distance_raises(self, mock_query):
        # s1's cell is negative -> invalid data, must abort the build.
        mock_query.return_value = {'distance': [[100.0], [-1.0]], 'duration': [[12.0], [24.0]]}
        log_fh = io.StringIO()
        with pytest.raises(ValueError, match='negative'):
            build_distance_matrix(
                locations={
                    's0': [-84.0000, 33.9500],
                    's1': [-84.0000, 33.9510],
                    'd':  [-84.1000, 34.0000],
                },
                source_ids=['s0', 's1'],
                dest_ids=['d'],
                matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
                log_fh=log_fh, verbosity=0,
            )

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_negative_duration_raises(self, mock_query):
        # s1's duration is negative and its distance is positive -> invalid data, must abort the build.
        mock_query.return_value = {'distance': [[100.0], [200.0]], 'duration': [[12.0], [-1.0]]}
        log_fh = io.StringIO()
        with pytest.raises(ValueError, match='negative'):
            build_distance_matrix(
                locations={
                    's0': [-84.0000, 33.9500],
                    's1': [-84.0000, 33.9510],
                    'd':  [-84.1000, 34.0000],
                },
                source_ids=['s0', 's1'],
                dest_ids=['d'],
                matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
                log_fh=log_fh, verbosity=0,
            )


class TestMatrixResponseCarriesDuration:
    '''Reshape includes a duration_s column alongside distance_m.'''

    def test_long_df_has_both_metric_columns(self):
        df = matrix_response_to_long_df(
            source_names=['a', 'b'],
            dest_names=['x', 'y'],
            distances=[[0.0, 100.0], [200.0, 0.0]],
            durations=[[0.0, 9.0], [18.0, 0.0]],
        )
        assert set(df.columns) == {'id_orig', 'id_dest', 'distance_m', 'duration_s'}
        row = df[(df[DISTANCE_ID_ORIG] == 'a') & (df[DISTANCE_ID_DEST] == 'y')].iloc[0]
        assert row[DISTANCE_DISTANCE_M] == 100.0
        assert row[DISTANCE_DURATION_S] == 9.0


class TestBuildMatrixHappyPathDuration:
    '''build_distance_matrix surfaces duration_s on the normal matrix path.'''

    @patch('python.utils.driving_distance_matrix.query_matrix')
    def test_duration_column_present_and_correct(self, mock_query):
        mock_query.return_value = {'distance': [[100.0]], 'duration': [[12.0]]}
        log_fh = io.StringIO()
        df = build_distance_matrix(
            locations={'s0': [-84.0, 33.95], 'd': [-84.1, 34.0]},
            source_ids=['s0'], dest_ids=['d'],
            matrix_url='http://ors:8082/ors/v2/matrix/driving-car',
            log_fh=log_fh, verbosity=0,
        )
        assert 'duration_s' in df.columns
        assert df.iloc[0][DISTANCE_DURATION_S] == 12.0


class TestResumeEmptyFrameHasDuration:
    '''Resuming from a missing file yields the 4-column schema.'''

    def test_missing_file_returns_four_column_frame(self, tmp_path):
        existing_df, remaining = identify_unmatched_pairs(
            str(tmp_path / 'nope.csv'), source_ids=['a'], dest_ids=['x'],
        )
        assert list(existing_df.columns) == ['id_orig', 'id_dest', 'distance_m', 'duration_s']
        assert remaining == [('a', 'x')]

    @pytest.mark.parametrize('missing_column', ['distance_m', 'duration_s'])
    def test_file_without_a_metric_column_returns_it_blank(self, tmp_path, missing_column):
        '''A file that lacks distance_m or duration_s comes back with that column, blank on every row.'''
        existing_csv = tmp_path / 'three_columns.csv'
        pd.DataFrame({
            'id_orig': ['a', 'a'],
            'id_dest': ['x', 'y'],
            'distance_m': [100.0, 200.0],
            'duration_s': [10.0, 20.0],
        }).drop(columns=[missing_column]).to_csv(existing_csv, index=False)

        existing_df, _ = identify_unmatched_pairs(
            existing_csv, source_ids=['a'], dest_ids=['x', 'y'],
        )
        assert set(existing_df.columns) == {'id_orig', 'id_dest', 'distance_m', 'duration_s'}
        assert existing_df[missing_column].isna().all()
