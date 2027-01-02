'''Tests for python/utils/map_date.py.

The repository has no OpenStreetMap file and no routing graph, so these tests make their own:
a real map file with one point, and a properties file with the lines that ORS writes. They do
not check that ORS copies the date from a map into a new graph.
'''
# Pytest fixtures are passed to tests by name.
# pylint: disable=redefined-outer-name

import shutil
import subprocess

import pytest

from python.utils.buffered_extract import build_buffered_pbf
from python.utils.map_date import MapDateError, get_checked_map_date, read_graph_date, read_state_map_date

STATE = 'georgia'
NO_DATE_IN_GRAPH = '1970-01-01T00:00:00Z'

needs_osmium = pytest.mark.skipif(shutil.which('osmium') is None, reason='osmium is not installed')


def write_map(path, timestamp=None):
    '''Write a map file with one point in Atlanta, and with a date if a timestamp is given.'''
    source = path.parent / 'source.osm'
    source.write_text('<osm version="0.6"><node id="1" version="1" lat="33.75" lon="-84.39"/></osm>')
    header = [f'--output-header=osmosis_replication_timestamp={timestamp}'] if timestamp else []
    subprocess.run(['osmium', 'cat', str(source), '-o', str(path), *header], check=True)


def write_graph(graphs_dir, timestamp):
    '''Write the properties file of the routing graph for STATE.'''
    profile_dir = graphs_dir / f'{STATE}-buffered' / 'car'
    profile_dir.mkdir(parents=True)
    (profile_dir / 'properties').write_text(
        f'datareader.import.date=2026-06-19T15:09:52Z\ndatareader.data.date={timestamp}\nelevation=true\n'
    )


@pytest.fixture
def map_folders(tmp_path, monkeypatch):
    '''Point the map and graph paths at tmp_path. Returns the map folder and the graph folder.'''
    maps_dir = tmp_path / 'openrouteservice'
    graphs_dir = tmp_path / 'ors_graphs'
    maps_dir.mkdir()
    graphs_dir.mkdir()
    monkeypatch.setattr('python.utils.ors_setup.ORS_DATA_DIR', str(maps_dir))
    monkeypatch.setattr('python.utils.ors_setup.ORS_GRAPHS_DIR', str(graphs_dir))
    return maps_dir, graphs_dir


@needs_osmium
def test_the_cut_keeps_the_date_of_the_us_map(map_folders, monkeypatch):
    '''A state map that is cut from a dated US map has the same date.'''
    maps_dir, _ = map_folders
    monkeypatch.setattr('python.utils.buffered_extract.ORS_DATA_DIR', str(maps_dir))
    write_map(maps_dir / 'us-latest.osm.pbf', '2026-06-18T20:21:27Z')

    state_map = build_buffered_pbf(STATE)

    assert read_state_map_date(state_map) == '20260618'


@needs_osmium
def test_read_state_map_date_is_none_without_a_date(tmp_path):
    '''A map file with no date gives None.'''
    write_map(tmp_path / 'undated.osm.pbf')
    assert read_state_map_date(str(tmp_path / 'undated.osm.pbf')) is None


@pytest.mark.parametrize('timestamp, expected', [
    ('2026-06-18T20:21:27Z', '20260618'),
    (NO_DATE_IN_GRAPH, None),
])
def test_read_graph_date(map_folders, timestamp, expected):
    '''The graph date is the map date, not the import date. 1970-01-01 means no date.'''
    _, graphs_dir = map_folders
    write_graph(graphs_dir, timestamp)
    assert read_graph_date(str(graphs_dir / f'{STATE}-buffered' / 'car' / 'properties')) == expected


@needs_osmium
@pytest.mark.parametrize('map_timestamp, graph_timestamp, expected', [
    ('2026-06-18T20:21:27Z', '2026-06-18T20:21:27Z', '20260618'),
    (None, NO_DATE_IN_GRAPH, None),
])
def test_matching_map_and_graph_give_the_date(map_folders, map_timestamp, graph_timestamp, expected):
    '''The same date in both gives that date. No date in both gives None.'''
    maps_dir, graphs_dir = map_folders
    write_map(maps_dir / f'{STATE}-buffered.osm.pbf', map_timestamp)
    write_graph(graphs_dir, graph_timestamp)
    assert get_checked_map_date(STATE) == expected


@needs_osmium
@pytest.mark.parametrize('map_timestamp, graph_timestamp', [
    ('2026-09-01T20:21:27Z', '2026-06-18T20:21:27Z'),
    ('2026-09-01T20:21:27Z', NO_DATE_IN_GRAPH),
    (None, '2026-06-18T20:21:27Z'),
])
def test_different_map_and_graph_stop(map_folders, map_timestamp, graph_timestamp):
    '''Different dates, or a date in only one of the two, raise an error that names both paths.'''
    maps_dir, graphs_dir = map_folders
    state_map = maps_dir / f'{STATE}-buffered.osm.pbf'
    write_map(state_map, map_timestamp)
    write_graph(graphs_dir, graph_timestamp)

    with pytest.raises(MapDateError) as error:
        get_checked_map_date(STATE)

    assert str(state_map) in str(error.value)
    assert str(graphs_dir / f'{STATE}-buffered') in str(error.value)


def test_no_graph_on_this_computer_gives_no_date(map_folders):
    '''Without a graph, for example when ORS runs on another computer, the date is not known.'''
    del map_folders
    assert get_checked_map_date(STATE) is None


def test_no_map_on_this_computer_gives_the_graph_date(map_folders):
    '''Without a state map there is nothing to compare, and the graph has the date.'''
    _, graphs_dir = map_folders
    write_graph(graphs_dir, '2026-06-18T20:21:27Z')
    assert get_checked_map_date(STATE) == '20260618'
