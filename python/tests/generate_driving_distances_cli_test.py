'''Tests for python/scripts/generate_driving_distances_cli.py.'''
# Pytest fixtures are passed to tests by name.
# pylint: disable=redefined-outer-name

import os
import urllib.error
from unittest.mock import patch, MagicMock

import pandas as pd
import pytest

from python.scripts.generate_driving_distances_cli import (
    build_arg_parser,
    derive_origins_and_destinations,
    main,
    write_output_csv,
)
from python.solver.constants import (
    POT_LOC_LAT_LON,
    POT_LOC_LOCATION,
    TIGER20_GEOID20,
    TIGER20_INTPTLAT20,
    TIGER20_INTPTLON20,
)
from python.utils.map_date import MapDateError


@pytest.fixture(autouse=True)
def checked_map_date():
    '''Give every test an old map with no date, so that no test reads the real maps and graphs on this computer.'''
    with patch(
        'python.scripts.generate_driving_distances_cli.get_checked_map_date', return_value=None,
    ) as mock_date:
        yield mock_date


class TestArgParser:
    '''CLI argument parsing.'''

    def test_requires_location_config(self):
        parser = build_arg_parser()
        with pytest.raises(SystemExit):
            parser.parse_args([])

    def test_parses_location_config(self):
        parser = build_arg_parser()
        args = parser.parse_args(['-l', 'Gwinnett_GA/cfg.yaml'])
        assert args.location_config == 'Gwinnett_GA/cfg.yaml'

    def test_default_logdir(self):
        parser = build_arg_parser()
        args = parser.parse_args(['-l', 'x.yaml'])
        assert args.logdir == './logs'

    def test_testing_defaults_to_false(self):
        parser = build_arg_parser()
        args = parser.parse_args(['-l', 'x.yaml'])
        assert args.testing is False

    def test_explicit_testing_flag(self):
        parser = build_arg_parser()
        args = parser.parse_args(['--testing', '-l', 'x.yaml'])
        assert args.testing is True

    def test_server_and_logdir_overrides(self):
        parser = build_arg_parser()
        args = parser.parse_args([
            '-l', 'x.yaml',
            '--server', 'http://foo:8080/ors/v2/matrix/driving-car',
            '--logdir', '/tmp/mylogs',
        ])
        assert args.server == 'http://foo:8080/ors/v2/matrix/driving-car'
        assert args.logdir == '/tmp/mylogs'


class TestWriteOutputCsv:
    '''Output CSV has exactly id_orig,id_dest,distance_m,duration_s (no provenance col).'''

    def test_writes_four_columns_in_order(self, tmp_path):
        df = pd.DataFrame({
            'id_orig': ['a', 'b'],
            'id_dest': ['x', 'y'],
            'distance_m': [10.0, 20.0],
            'duration_s': [1.5, 2.5],
            'source': ['driving', 'driving'],   # Provenance column to be stripped.
        })
        out_path = tmp_path / 'out.csv'
        write_output_csv(df, str(out_path))
        written = pd.read_csv(out_path)
        assert list(written.columns) == ['id_orig', 'id_dest', 'distance_m', 'duration_s']
        assert written['duration_s'].tolist() == [1.5, 2.5]


class TestDeriveOriginsAndDestinations:
    '''Reuses model_data.py helpers to build origin/dest sets from config.'''

    @patch('python.scripts.generate_driving_distances_cli.load_potential_locations_csv')
    @patch('python.scripts.generate_driving_distances_cli.get_blocks_gdf')
    def test_handles_combined_lat_lon_column(self, mock_blocks, mock_pots):
        '''Split a single "Lat, Lon" column into [lon, lat] values.'''
        mock_blocks.return_value = pd.DataFrame({
            TIGER20_GEOID20: ['111'],
            TIGER20_INTPTLAT20: ['32.7'],
            TIGER20_INTPTLON20: ['-97.3'],
        })
        mock_pots.return_value = pd.DataFrame({
            POT_LOC_LOCATION: ['pollA', 'pollB'],
            POT_LOC_LAT_LON: ['32.707497 , -97.252456', '32.711546, -97.189768'],
        })

        config = MagicMock(location='Tarrant_County_TX', census_year='2020')
        locations, source_ids, dest_ids = derive_origins_and_destinations(config)
        assert set(source_ids) == {'111'}
        assert set(dest_ids) == {'pollA', 'pollB'}
        assert locations['111'] == [-97.3, 32.7]
        # ``[lon, lat]`` order — parser puts lon first.
        assert locations['pollA'] == [-97.252456, 32.707497]
        assert locations['pollB'] == [-97.189768, 32.711546]

    @patch('python.scripts.generate_driving_distances_cli.load_potential_locations_csv')
    @patch('python.scripts.generate_driving_distances_cli.get_blocks_gdf')
    def test_destination_ids_are_strings(self, mock_blocks, mock_pots):
        '''Return destination ids as strings when the Location column is numeric.'''
        mock_blocks.return_value = pd.DataFrame({
            TIGER20_GEOID20: ['111'],
            TIGER20_INTPTLAT20: ['32.7'],
            TIGER20_INTPTLON20: ['-97.3'],
        })
        mock_pots.return_value = pd.DataFrame({
            POT_LOC_LOCATION: [101, 102],
            POT_LOC_LAT_LON: ['32.707497, -97.252456', '32.711546, -97.189768'],
        })

        config = MagicMock(location='Tarrant_County_TX', census_year='2020')
        locations, _, dest_ids = derive_origins_and_destinations(config)
        assert dest_ids == ['101', '102']
        assert locations['101'] == [-97.252456, 32.707497]


class TestMain:
    '''Smoke-test the happy path end to end, everything mocked.'''

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_writes_csv_at_expected_path(self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path):
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0]},
            ['a'],
            ['x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [12345.0], 'duration_s': [60.0],
        })

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        logdir = tmp_path / 'logs'
        os.makedirs(driving_dir, exist_ok=True)
        os.makedirs(logdir, exist_ok=True)

        # The CLI writes to datasets/driving/<Loc>/<Loc>_driving_distances.csv —
        # patch the output-path builder so the test stays inside tmp_path.
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(driving_dir / 'testing_driving_distances.csv'),
        ):
            main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        written = pd.read_csv(driving_dir / 'testing_driving_distances.csv')
        assert list(written.columns) == ['id_orig', 'id_dest', 'distance_m', 'duration_s']
        assert written.iloc[0]['distance_m'] == 12345.0
        assert written.iloc[0]['duration_s'] == 60.0


class TestResumeBehavior:
    '''Resume/partial-fetch mechanics: only the remaining pairs reach build_distance_matrix.'''

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_resume_skips_pairs_already_in_output(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path,
    ):
        '''When the output CSV exists, only the remaining pairs are sent to build_distance_matrix.'''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'b': [-84.0, 33.91], 'x': [-84.1, 34.0]},
            ['a', 'b'],
            ['x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['b'], 'id_dest': ['x'], 'distance_m': [777.0], 'duration_s': [45.0],
        })

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        # Pre-existing partial output: (a, x) already done.
        pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [100.0], 'duration_s': [50.0],
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        # build_distance_matrix should have been called with ONLY the remaining source/dest.
        build_call_kwargs = mock_build.call_args.kwargs
        assert build_call_kwargs['source_ids'] == ['b']
        assert build_call_kwargs['dest_ids'] == ['x']

        # Combined output: both (a, x) and (b, x) present, no duplicates.
        written = pd.read_csv(expected_output)
        assert set(zip(written['id_orig'], written['id_dest'])) == {('a', 'x'), ('b', 'x')}

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_resume_short_circuits_when_nothing_remains(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path,
    ):
        '''When every requested pair is already in the output CSV, build_distance_matrix is never called.'''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0]},
            ['a'],
            ['x'],
        )

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [100.0], 'duration_s': [55.0],
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        assert rc == 0
        assert not mock_build.called

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_resume_upgrades_complete_legacy_file_with_durations(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path,
    ):
        '''A complete file with no duration_s column is fetched again and rewritten with durations.'''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0]},
            ['a'],
            ['x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [101.0], 'duration_s': [56.0],
        })

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        # Every requested pair is present, in the three-column format from before duration existed.
        pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [100.0],
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        assert rc == 0
        build_call_kwargs = mock_build.call_args.kwargs
        assert build_call_kwargs['source_ids'] == ['a']
        assert build_call_kwargs['dest_ids'] == ['x']
        written = pd.read_csv(expected_output)
        assert list(written.columns) == ['id_orig', 'id_dest', 'distance_m', 'duration_s']
        # The value from ORS replaces the old distance of 100.0.
        assert written['distance_m'].tolist() == [101.0]
        assert written['duration_s'].tolist() == [56.0]

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_resume_of_legacy_file_with_no_new_routes_writes_four_columns(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path,
    ):
        '''A three-column file, where ORS returns no route for any pair, is rewritten
        with all four columns and the run exits non-zero.'''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0], 'y': [-84.2, 34.1]},
            ['a'],
            ['x', 'y'],
        )
        mock_build.return_value = pd.DataFrame(
            columns=['id_orig', 'id_dest', 'distance_m', 'duration_s'],
        )

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [100.0],
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        assert rc == 1
        written = pd.read_csv(expected_output)
        assert list(written.columns) == ['id_orig', 'id_dest', 'distance_m', 'duration_s']
        assert written['distance_m'].tolist() == [100.0]
        assert written['duration_s'].isna().all()


class TestUnroutedOriginReporting:
    '''_report_unrouted_origins fires correctly and the run exits non-zero, partial data kept.'''

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_write_path_exits_nonzero_but_still_writes_partial_csv(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys,
    ):
        '''An unrouted origin fails the run loudly, but completed work is kept:
        the partial CSV is written first, then the run exits non-zero and
        enumerates exactly which origins are missing, with id and lat/lon.'''

        del unused_mock_reach
        #configure mocks: config, an origin that never gets routed, one good pair
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {
                'block_ok': [-84.0, 33.9],
                'block_bad': [-84.05, 33.91],
                'poll_x': [-84.1, 34.0],
            },
            ['block_ok', 'block_bad'],
            ['poll_x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['block_ok'], 'id_dest': ['poll_x'], 'distance_m': [12345.0], 'duration_s': [60.0]
        })

        #set up output and log paths under tmp_path
        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        logdir = tmp_path / 'logs'
        os.makedirs(driving_dir, exist_ok=True)
        os.makedirs(logdir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'

        #run the CLI
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        #verify: failure exit code, partial CSV kept, missing origin named in the message
        assert rc == 1
        # The partial CSV keeps the successfully routed rows.
        written = pd.read_csv(expected_output)
        assert set(written['id_orig']) == {'block_ok'}
        out = capsys.readouterr().out
        # The failure message names the CSV the missing rows are absent from.
        assert f'no rows in {expected_output}' in out
        assert 'block_bad' in out
        assert '33.91' in out
        assert '-84.05' in out

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_blank_row_is_fetched_again_and_fails_when_ors_cannot_fill_it(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys,
    ):
        '''A blank row is sent to ORS again; when ORS returns no route for it, the run
        exits non-zero, names the origin, and keeps the row.'''
        del unused_mock_reach
        mock_build.return_value = pd.DataFrame(
            columns=['id_orig', 'id_dest', 'distance_m', 'duration_s'],
        )
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {
                'block_ok': [-84.0, 33.9],
                'block_blank': [-84.05, 33.91],
                'poll_x': [-84.1, 34.0],
            },
            ['block_ok', 'block_blank'],
            ['poll_x'],
        )

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        # Every requested pair has a row, but one row is blank
        # (as a human patching the file might leave it).
        pd.DataFrame({
            'id_orig': ['block_ok', 'block_blank'],
            'id_dest': ['poll_x', 'poll_x'],
            'distance_m': [100.0, None],
            'duration_s': [55.0, None]
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        assert rc == 1
        build_call_kwargs = mock_build.call_args.kwargs
        assert build_call_kwargs['source_ids'] == ['block_blank']
        assert build_call_kwargs['dest_ids'] == ['poll_x']
        written = pd.read_csv(expected_output)
        assert set(written['id_orig']) == {'block_ok', 'block_blank'}
        out = capsys.readouterr().out
        assert 'blank distance_m or duration_s' in out
        assert 'block_blank' in out
        assert 'ORS could not fill' in out

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_row_with_distance_but_blank_duration_fails_when_ors_cannot_fill_it(
        self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys,
    ):
        '''A row with a hand-entered distance and a blank duration is sent to ORS again;
        when ORS returns no route for it, the run exits non-zero and names the origin.'''
        del unused_mock_reach
        mock_build.return_value = pd.DataFrame(
            columns=['id_orig', 'id_dest', 'distance_m', 'duration_s'],
        )
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {
                'block_ok': [-84.0, 33.9],
                'block_half_filled': [-84.05, 33.91],
                'poll_x': [-84.1, 34.0],
            },
            ['block_ok', 'block_half_filled'],
            ['poll_x'],
        )

        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        os.makedirs(driving_dir, exist_ok=True)
        expected_output = driving_dir / 'testing_driving_distances.csv'
        # A person filled in the distance by hand and left the duration blank.
        pd.DataFrame({
            'id_orig': ['block_ok', 'block_half_filled'],
            'id_dest': ['poll_x', 'poll_x'],
            'distance_m': [100.0, 500.0],
            'duration_s': [55.0, None],
        }).to_csv(expected_output, index=False)

        logdir = tmp_path / 'logs'
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(expected_output),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])

        assert rc == 1
        assert mock_build.call_args.kwargs['source_ids'] == ['block_half_filled']
        out = capsys.readouterr().out
        assert 'blank distance_m or duration_s' in out
        assert 'block_half_filled' in out
        assert 'block_ok' not in out


class TestRowsThatThisRunDidNotRequest:
    '''Rows for other pairs, such as block-group centroids, are kept and not checked.'''

    def _run_on_old_file(self, tmp_path, old_rows, routed_rows):
        '''Write a three-column file, then run the CLI on it once.

        Args:
            tmp_path: Directory for the CSV and the log.
            old_rows: The (id_orig, id_dest, distance_m) rows already in the file.
            routed_rows: The (id_orig, id_dest, distance_m, duration_s) rows that ORS returns.

        Returns:
            A tuple of the exit code and the CSV as it was written.
        '''
        output_path = tmp_path / 'testing_driving_distances.csv'
        pd.DataFrame(old_rows, columns=['id_orig', 'id_dest', 'distance_m']).to_csv(output_path, index=False)
        return self._run(tmp_path, routed_rows)

    def _run(self, tmp_path, routed_rows):
        '''Run the CLI for block_a and block_b to poll_x, on the file that is already in tmp_path.

        Args:
            tmp_path: Directory for the CSV and the log.
            routed_rows: The (id_orig, id_dest, distance_m, duration_s) rows that ORS returns.

        Returns:
            A tuple of the exit code and the CSV as it was written.
        '''
        output_path = tmp_path / 'testing_driving_distances.csv'
        cli = 'python.scripts.generate_driving_distances_cli'
        locations = {'block_a': [-84.0, 33.9], 'block_b': [-84.05, 33.91], 'poll_x': [-84.1, 34.0]}
        with (
            patch(f'{cli}._assert_ors_reachable'),
            patch(f'{cli}.PollingModelConfig') as mock_config_class,
            patch(f'{cli}.derive_origins_and_destinations',
                  return_value=(locations, ['block_a', 'block_b'], ['poll_x'])),
            patch(f'{cli}.build_distance_matrix', return_value=pd.DataFrame(
                routed_rows, columns=['id_orig', 'id_dest', 'distance_m', 'duration_s'])),
            patch(f'{cli}.build_driving_distances_file_path', return_value=str(output_path)),
        ):
            mock_config_class.load_config.return_value = MagicMock(
                location='testing', census_year='2020', map_source_date=None,
                config_file_path=str(tmp_path / 'cfg.yaml'),
            )
            exit_code = main(['--testing', '-l', 'cfg.yaml', '--logdir', str(tmp_path / 'logs')])
        return exit_code, pd.read_csv(output_path)

    def test_old_file_with_an_unrequested_row_is_upgraded(self, tmp_path, capsys):
        '''The run succeeds, keeps the unrequested row as it was, and says how many it did not check.'''
        exit_code, written = self._run_on_old_file(
            tmp_path,
            old_rows=[
                ('block_a', 'poll_x', 100.0), ('block_b', 'poll_x', 200.0), ('block_a', 'centroid', 300.0),
            ],
            routed_rows=[('block_a', 'poll_x', 101.0, 56.0), ('block_b', 'poll_x', 201.0, 57.0)],
        )
        assert exit_code == 0
        centroid_row = written[written['id_dest'] == 'centroid']
        assert centroid_row['distance_m'].tolist() == [300.0]
        assert centroid_row['duration_s'].isna().all()
        assert '1 row(s)' in capsys.readouterr().out

        second_exit_code, second_written = self._run(tmp_path, routed_rows=[])
        assert second_exit_code == 0
        assert '0 pairs to fetch' in capsys.readouterr().out
        assert second_written.equals(written)

    def test_row_from_an_unrequested_origin_is_kept_and_not_checked(self, tmp_path, capsys):
        '''A row whose origin this run did not request is kept as it was, and does not fail the run.'''
        exit_code, written = self._run_on_old_file(
            tmp_path,
            old_rows=[
                ('block_a', 'poll_x', 100.0), ('block_b', 'poll_x', 200.0), ('block_removed', 'poll_x', 300.0),
            ],
            routed_rows=[('block_a', 'poll_x', 101.0, 56.0), ('block_b', 'poll_x', 201.0, 57.0)],
        )
        assert exit_code == 0
        removed_row = written[written['id_orig'] == 'block_removed']
        assert removed_row['distance_m'].tolist() == [300.0]
        assert removed_row['duration_s'].isna().all()
        assert '1 row(s)' in capsys.readouterr().out

    def test_origin_with_only_an_unrequested_row_is_reported(self, tmp_path, capsys):
        '''An origin that ORS cannot route fails the run, although the file has another row for it.'''
        exit_code, _ = self._run_on_old_file(
            tmp_path,
            old_rows=[('block_a', 'poll_x', 100.0), ('block_b', 'centroid', 300.0)],
            routed_rows=[('block_a', 'poll_x', 101.0, 56.0)],
        )
        assert exit_code == 1
        output = capsys.readouterr().out
        assert '1 origin(s) could not be routed' in output
        assert 'block_b (lat=33.91, lon=-84.05)' in output


class TestStateResolution:
    '''Resolving state: derived from config.location, or hardcoded via --testing.'''

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_derives_state_from_config_location_when_no_flag(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path):
        '''No --testing, config.location='Gwinnett_County_GA' -> state resolves to georgia.

        The script doesn't expose the derived state via a return value, but
        if derivation fails the call exits non-zero. Asserting a clean run
        confirms the happy-path derivation.
        '''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='Gwinnett_County_GA', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0]},
            ['a'],
            ['x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [12345.0], 'duration_s': [60.0],
        })
        driving_dir = tmp_path / 'datasets' / 'driving' / 'Gwinnett_County_GA'
        logdir = tmp_path / 'logs'
        os.makedirs(driving_dir, exist_ok=True)
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(driving_dir / 'Gwinnett_County_GA_driving_distances.csv'),
        ):
            rc = main([
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])
        assert rc == 0

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
    @patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_testing_flag_succeeds_despite_nonderivable_location(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path):
        '''--testing present, config.location='testing' (no derivable suffix) -> succeeds.

        Proves --testing bypasses derivation entirely: the same location fails
        without the flag (see test_errors_when_neither_flag_nor_derivable_location)
        but succeeds here.
        '''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = (
            {'a': [-84.0, 33.9], 'x': [-84.1, 34.0]},
            ['a'],
            ['x'],
        )
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [12345.0], 'duration_s': [60.0],
        })
        driving_dir = tmp_path / 'datasets' / 'driving' / 'testing'
        logdir = tmp_path / 'logs'
        os.makedirs(driving_dir, exist_ok=True)
        os.makedirs(logdir, exist_ok=True)
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(driving_dir / 'testing_driving_distances.csv'),
        ):
            rc = main([
                '--testing',
                '-l', str(tmp_path / 'cfg.yaml'),
                '--logdir', str(logdir),
            ])
        assert rc == 0

    @patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
    @patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
    def test_errors_when_neither_flag_nor_derivable_location(
            self, mock_cfg_cls, unused_mock_reach):
        '''No --testing, config.location='testing' -> exit 2 with actionable error.'''
        del unused_mock_reach
        mock_cfg_cls.load_config.return_value = MagicMock(
            location='testing', census_year='2020', map_source_date=None,
            config_file_path='/tmp/cfg.yaml',
        )
        with pytest.raises(SystemExit) as exc_info:
            main(['-l', '/tmp/cfg.yaml'])
        assert exc_info.value.code == 2


@patch('python.scripts.generate_driving_distances_cli._assert_ors_reachable')
@patch('python.scripts.generate_driving_distances_cli.build_distance_matrix')
@patch('python.scripts.generate_driving_distances_cli.derive_origins_and_destinations')
@patch('python.scripts.generate_driving_distances_cli.PollingModelConfig')
class TestMapDate:
    '''The map date check in main. map_date_test.py tests the check itself.'''

    config_date = None

    def _run_main(self, mock_cfg_cls, mock_derive, mock_build, tmp_path, location='Gwinnett_County_GA', flags=()):
        '''Run main for one origin and one destination, with all files in tmp_path.'''
        mock_cfg_cls.load_config.return_value = MagicMock(
            location=location, census_year='2020', map_source_date=self.config_date,
            config_file_path=str(tmp_path / 'cfg.yaml'),
        )
        mock_derive.return_value = ({'a': [-84.0, 33.9], 'x': [-84.1, 34.0]}, ['a'], ['x'])
        mock_build.return_value = pd.DataFrame({
            'id_orig': ['a'], 'id_dest': ['x'], 'distance_m': [12345.0], 'duration_s': [60.0],
        })
        with patch(
            'python.scripts.generate_driving_distances_cli.build_driving_distances_file_path',
            return_value=str(tmp_path / 'out.csv'),
        ) as mock_path:
            self.mock_path = mock_path
            return main([*flags, '-l', str(tmp_path / 'cfg.yaml'), '--logdir', str(tmp_path / 'logs')])

    def test_stops_before_any_fetch_when_map_and_graph_differ(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys, checked_map_date):
        '''A mismatch gives exit code 2, prints the reason, and fetches and writes nothing.'''
        del unused_mock_reach
        checked_map_date.side_effect = MapDateError('the map and the graph differ')

        assert self._run_main(mock_cfg_cls, mock_derive, mock_build, tmp_path) == 2

        assert 'the map and the graph differ' in capsys.readouterr().out
        assert not mock_build.called
        assert not (tmp_path / 'out.csv').exists()

    @pytest.mark.parametrize('config_date, graph_date, expected_message', [
        (
            '20260618', '20270101',
            'map_source_date of the config is 20260618, but the date of the routing graph is 20270101',
        ),
        ('20260618', None, 'map_source_date of the config is 20260618, but the date of the routing graph is empty'),
        (None, '20260618', 'map_source_date of the config is empty, but the date of the routing graph is 20260618'),
    ])
    def test_stops_when_the_config_asks_for_another_map(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys, checked_map_date,
            config_date, graph_date, expected_message):
        '''The config could not use the distances of this graph, so the CLI stops before it fetches any.'''
        del unused_mock_reach
        self.config_date = config_date
        checked_map_date.return_value = graph_date

        assert self._run_main(mock_cfg_cls, mock_derive, mock_build, tmp_path) == 2

        assert expected_message in capsys.readouterr().out
        assert not mock_build.called

    def test_continues_with_a_warning_when_there_is_no_date(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys, checked_map_date):
        '''An old state has no date. The run continues.'''
        del unused_mock_reach
        checked_map_date.return_value = None

        assert self._run_main(mock_cfg_cls, mock_derive, mock_build, tmp_path) == 0

        self.mock_path.assert_called_once_with(None, 'Gwinnett_County_GA')
        assert 'WARNING: the date of the map data is not known' in capsys.readouterr().out

    @pytest.mark.parametrize('location, flags', [('Gwinnett_County_GA', ()), ('testing', ('--testing',))])
    def test_checks_the_state_of_the_config_and_prints_the_date(
            self, mock_cfg_cls, mock_derive, mock_build, unused_mock_reach, tmp_path, capsys, checked_map_date,
            location, flags):
        '''The state comes from the location, or is georgia with --testing.'''
        del unused_mock_reach
        self.config_date = '20260618'
        checked_map_date.return_value = '20260618'
        assert self._run_main(mock_cfg_cls, mock_derive, mock_build, tmp_path, location, flags) == 0
        checked_map_date.assert_called_once_with('georgia')
        self.mock_path.assert_called_once_with('20260618', location)
        assert 'map date: 20260618' in capsys.readouterr().out


class TestInContainerHealthCheck:
    '''Tests for the in-container ORS reachability check.'''

    @patch('python.scripts.generate_driving_distances_cli.urllib.request.urlopen',
           side_effect=urllib.error.URLError('connection refused'))
    def test_exits_when_ors_unreachable(self, unused_mock_urlopen):
        '''When ORS is unreachable, main must exit with code 1 from _assert_ors_reachable.

        Asserting the exact exit code 1 (not just != 0) verifies the exit came from
        the reachability probe, not from a later PollingModelConfig.load_config failure.
        '''
        del unused_mock_urlopen
        with pytest.raises(SystemExit) as exc_info:
            main(['-l', '/nonexistent.yaml'])
        assert exc_info.value.code == 1
