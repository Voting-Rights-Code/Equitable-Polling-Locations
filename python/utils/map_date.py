'''Find the date of the OpenStreetMap data behind the driving distances of a state.

Runs IN-CONTAINER (shells out to osmium). The full-US map has its date in the file header.
The state map is cut from it, and ORS builds the routing graph from the state map:

    us-latest.osm.pbf -> <state>-buffered.osm.pbf -> ors_graphs/<state>-buffered/car/properties

ORS keeps a saved graph when the state map changes, so the two can come from different maps.
'''
import os
import subprocess

from python.utils.ors_setup import buffered_pbf_path, graph_dir_path

MAP_DATE_HEADER = 'osmosis_replication_timestamp'
GRAPH_DATE_KEY = 'datareader.data.date='
# ORS writes this date into the graph when the map has no date.
GRAPH_HAS_NO_DATE = '19700101'


class MapDateError(Exception):
    '''The state map and the routing graph come from different maps.'''


def _timestamp_to_date(timestamp: str) -> str | None:
    '''Change a timestamp such as 2026-06-18T20:21:27Z into 20260618. An empty one gives None.'''
    return timestamp.strip()[:10].replace('-', '') or None


def read_state_map_date(map_path: str) -> str | None:
    '''Read the date of the map data from the header of a map file.

    Args:
        map_path: Path to an .osm.pbf file.

    Returns:
        The date as YYYYMMDD, or None if the header has no date.
    '''
    result = subprocess.run(
        ['osmium', 'fileinfo', '-g', f'header.option.{MAP_DATE_HEADER}', map_path],
        check=True, capture_output=True, text=True,
    )
    return _timestamp_to_date(result.stdout)


def read_graph_date(properties_path: str) -> str | None:
    '''Read the date of the map data from the properties file of a routing graph.

    Args:
        properties_path: Path to the properties file that ORS writes.

    Returns:
        The date as YYYYMMDD, or None if the graph has no date.
    '''
    with open(properties_path, encoding='utf-8', errors='replace') as properties_file:
        for line in properties_file:
            if line.startswith(GRAPH_DATE_KEY):
                graph_date = _timestamp_to_date(line.removeprefix(GRAPH_DATE_KEY))
                return None if graph_date == GRAPH_HAS_NO_DATE else graph_date
    return None


def get_checked_map_date(state_slug: str) -> str | None:
    '''Check that the state map and the routing graph match, and return their date.

    Args:
        state_slug: Geofabrik state slug (e.g. 'georgia').

    Returns:
        The date of the graph as YYYYMMDD. None if the map and the graph both have no date, or
        if the graph is not on this computer.

    Raises:
        MapDateError: If the dates differ, or if only one of the two has a date.
    '''
    map_path = buffered_pbf_path(state_slug)
    graph_dir = graph_dir_path(state_slug)
    properties_path = os.path.join(graph_dir, 'car', 'properties')

    if not os.path.exists(properties_path):
        return None
    graph_date = read_graph_date(properties_path)
    if not os.path.exists(map_path):
        return graph_date

    map_date = read_state_map_date(map_path)
    if map_date != graph_date:
        shown_map_date = map_date or 'no date'
        shown_graph_date = graph_date or 'no date'
        raise MapDateError(
            f'The state map and the routing graph for {state_slug} come from different maps.\n'
            f'  state map:     {shown_map_date}  {map_path}\n'
            f'  routing graph: {shown_graph_date}  {graph_dir}\n'
            'Stop ORS (ors_down_cli) and delete the routing graph folder. The next run builds a new graph from '
            'the state map. If the state map is the wrong one, delete it too. It is then cut again from the full '
            'US map.'
        )
    return graph_date
