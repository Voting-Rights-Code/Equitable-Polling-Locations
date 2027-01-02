'''Tests for the map date in the two driving distance imports, with a fake database query.

The fake query cannot catch a query that BigQuery refuses.
'''
# Pytest fixtures are passed to tests by name.
# pylint: disable=redefined-outer-name

from types import SimpleNamespace

import pytest

from python.database.imports import choose_map_source_date
from python.scripts import db_import_distance_data_cli, db_import_driving_distances_cli

UNKNOWN = '20250101'
OLD_MAP = '20250601'
NEW_MAP = '20260618'


@pytest.mark.parametrize('found, wanted, expected', [
    ([UNKNOWN], None, UNKNOWN),
    ([NEW_MAP], None, NEW_MAP),
    ([UNKNOWN, NEW_MAP], NEW_MAP, NEW_MAP),
    ([UNKNOWN, NEW_MAP], 'none', UNKNOWN),
])
def test_choose_map_source_date(found, wanted, expected):
    '''The only map is used as it is. With more than one, the user chooses.'''
    assert choose_map_source_date('testing', found, wanted) == expected


@pytest.mark.parametrize('found, wanted, listed', [
    ([UNKNOWN, NEW_MAP], None, f'none, {NEW_MAP}'),
    ([OLD_MAP, NEW_MAP], None, f'{OLD_MAP}, {NEW_MAP}'),
    ([NEW_MAP], OLD_MAP, NEW_MAP),
    ([UNKNOWN], UNKNOWN, 'none'),
    ([], None, 'nothing'),
])
def test_choose_map_source_date_stops_and_lists_the_dates(found, wanted, listed):
    '''No map is chosen for the user, and a date that does not exist is refused.'''
    with pytest.raises(ValueError, match=f'testing.*Map dates found: {listed}\\.'):
        choose_map_source_date('testing', found, wanted)


class _FakeQuery:
    '''Has driving sets for the maps in driving_map_dates, and records each new driving set.'''

    driving_map_dates: dict[str, list[str]] = {}
    created_sets: list[tuple] = []

    def __init__(self, environment):
        self.environment = environment

    def find_driving_map_dates(self, unused_census_year, location):
        return self.driving_map_dates[location]

    def create_db_distance_set(self, *values):
        self.created_sets.append(values)
        return SimpleNamespace(id='driving-set')

    def commit(self):
        pass


@pytest.fixture
def fake_query(monkeypatch, tmp_path):
    '''Replace the database in both imports, and point the raw driving files at tmp_path.'''
    for script in (db_import_driving_distances_cli, db_import_distance_data_cli):
        monkeypatch.setattr(script, 'load_env', lambda unused_name: 'test')
        monkeypatch.setattr(script, 'print_all_import_results', lambda *args, **kwargs: None)
        monkeypatch.setattr(script, 'Query', _FakeQuery)
    monkeypatch.setattr(_FakeQuery, 'driving_map_dates', {})
    monkeypatch.setattr(_FakeQuery, 'created_sets', [])
    monkeypatch.setattr('python.utils.utils.DRIVING_DIR', str(tmp_path))
    return _FakeQuery


def write_raw_files(tmp_path, location, date_suffixes):
    '''Make an empty raw driving file for each date suffix.'''
    (tmp_path / location).mkdir()
    for date_suffix in date_suffixes:
        (tmp_path / location / f'{location}_driving_distances{date_suffix}.csv').touch()


@pytest.mark.parametrize('date_suffixes, options, stored_date, used_suffix', [
    ([''], [], UNKNOWN, ''),
    ([f'_{NEW_MAP}'], [], NEW_MAP, f'_{NEW_MAP}'),
    (['', f'_{NEW_MAP}'], ['--map-source-date', NEW_MAP], NEW_MAP, f'_{NEW_MAP}'),
    (['', f'_{NEW_MAP}'], ['--map-source-date', 'none'], UNKNOWN, ''),
])
def test_driving_import_stores_the_date_in_the_file_name(
    fake_query, monkeypatch, tmp_path, date_suffixes, options, stored_date, used_suffix,
):
    '''The set gets the date of the file that is uploaded, or the label for an unknown map.'''
    write_raw_files(tmp_path, 'A_County_GA', date_suffixes)
    uploads = []
    monkeypatch.setattr(
        db_import_driving_distances_cli, 'import_distances',
        lambda **values: uploads.append(values['csv_path']) or SimpleNamespace(success=True),
    )

    db_import_driving_distances_cli.main(db_import_driving_distances_cli.build_parser().parse_args(
        ['2020', 'A_County_GA', '-L', str(tmp_path / 'logs'), *options],
    ))

    assert fake_query.created_sets == [('2020', stored_date, 'A_County_GA')]
    assert uploads == [str(tmp_path / 'A_County_GA' / f'A_County_GA_driving_distances{used_suffix}.csv')]


def test_driving_import_checks_every_location_before_the_first_upload(fake_query, tmp_path, capsys):
    '''One location with two maps and one with no file stop the import, and nothing is written.'''
    write_raw_files(tmp_path, 'A_County_GA', [''])
    write_raw_files(tmp_path, 'B_County_GA', [f'_{OLD_MAP}', f'_{NEW_MAP}'])

    with pytest.raises(SystemExit) as exit_info:
        db_import_driving_distances_cli.main(db_import_driving_distances_cli.build_parser().parse_args(
            ['2020', 'A_County_GA', 'B_County_GA', 'C_County_GA', '-L', str(tmp_path / 'logs')],
        ))

    assert exit_info.value.code == 1
    assert not fake_query.created_sets
    output = capsys.readouterr().out
    assert 'B_County_GA' in output and f'{OLD_MAP}, {NEW_MAP}' in output
    assert 'C_County_GA' in output


@pytest.mark.parametrize('driving_map_dates, options, expected_date', [
    ([UNKNOWN], ['-d'], None),
    ([NEW_MAP], ['-d'], NEW_MAP),
    ([UNKNOWN, NEW_MAP], ['-d', '--map-source-date', NEW_MAP], NEW_MAP),
    ([UNKNOWN, NEW_MAP], ['-d', '--map-source-date', 'none'], None),
    ([], [], None),
])
def test_distance_data_is_built_for_one_map(
    fake_query, monkeypatch, tmp_path, driving_map_dates, options, expected_date,
):
    '''The build gets the map date as a config gives it: None for a map that is not known, or for haversine.'''
    fake_query.driving_map_dates = {'A_County_GA': driving_map_dates}
    builds = []
    monkeypatch.setattr(
        db_import_distance_data_cli, 'build_and_import_distance_data',
        lambda **values: builds.append(values['maps_source_date']) or SimpleNamespace(success=True),
    )

    db_import_distance_data_cli.main(db_import_distance_data_cli.build_parser().parse_args(
        ['2020', 'A_County_GA', '-L', str(tmp_path / 'logs'), *options],
    ))

    assert builds == [expected_date]


def test_distance_data_import_stops_when_a_location_has_more_than_one_map(fake_query, monkeypatch, tmp_path, capsys):
    '''Every location is checked before the first build.'''
    fake_query.driving_map_dates = {'A_County_GA': [UNKNOWN], 'B_County_GA': [UNKNOWN, NEW_MAP]}
    monkeypatch.setattr(db_import_distance_data_cli, 'build_and_import_distance_data', None)

    with pytest.raises(SystemExit) as exit_info:
        db_import_distance_data_cli.main(db_import_distance_data_cli.build_parser().parse_args(
            ['2020', 'A_County_GA', 'B_County_GA', '-d', '-L', str(tmp_path / 'logs')],
        ))

    assert exit_info.value.code == 1
    assert f'Map dates found: none, {NEW_MAP}.' in capsys.readouterr().out


def test_a_map_date_without_driving_is_refused(fake_query, tmp_path):
    '''Haversine distances do not come from a map.'''
    del fake_query
    with pytest.raises(ValueError, match='--map-source-date needs --driving'):
        db_import_distance_data_cli.main(db_import_distance_data_cli.build_parser().parse_args(
            ['2020', 'A_County_GA', '--map-source-date', NEW_MAP, '-L', str(tmp_path / 'logs')],
        ))
