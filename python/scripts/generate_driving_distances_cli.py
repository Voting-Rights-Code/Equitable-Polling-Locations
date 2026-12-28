'''CLI: generate the driving-distance CSV for a given county config.

Reads census block centroids and the potential-locations CSV from disk
(no DB read or census pulls enabled), calls OpenRouteService to build a 
driving-distance matrix, and writes the canonical four-column long-form 
CSV to ``datasets/driving/<location>/<location>_driving_distances_<map date>.csv``.
'''
import argparse
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from typing import TextIO

import pandas as pd

from python.solver.constants import (
    DISTANCE_DISTANCE_M,
    DISTANCE_DURATION_S,
    DISTANCE_ID_DEST,
    DISTANCE_ID_ORIG,
    POT_LOC_LAT_LON,
    POT_LOC_LOCATION,
    TIGER20_GEOID20,
    TIGER20_INTPTLAT20,
    TIGER20_INTPTLON20,
)
from python.solver.model_config import PollingModelConfig
from python.solver.model_data import get_blocks_gdf, load_potential_locations_csv
from python.utils.driving_distance_matrix import (
    build_distance_matrix,
    concat_nonempty,
    get_origins_with_blank_metrics,
    identify_unmatched_pairs,
)
from python.utils.map_date import MapDateError, get_checked_map_date
from python.utils.ors_setup import state_slug_from_location
from python.utils.ors_url import resolve_ors_url
from python.utils.utils import (
    build_driving_distances_file_path,
    build_potential_locations_file_path,
    find_newest_map_date,
    log_date_prefix,
)


# The state of the testing fixture. run.py starts ORS for the same state.
TESTING_STATE = 'georgia'


def build_arg_parser() -> argparse.ArgumentParser:
    '''Return the CLI argument parser. Split out into its own function
    so it can have its own unit test, complying with updated testing standards.'''

    parser = argparse.ArgumentParser(
        description='Generate driving-distance CSV for a county config. Requires the '
        'relevant config files and potential_locations data to be stored locally (not on the DB) '
        'and that the relevant TIGER files are already on disk.',
    )
    # testing fixtures
    parser.add_argument(
        '--testing', action='store_true',
        help='Use the testing fixture\'s state (georgia) instead of deriving from config.location.',
    )

    #path to config argument
    parser.add_argument(
        '-l', '--location-config', required=True,
        help=(
            'Path to a PollingModelConfig YAML, e.g. '
            'datasets/configs/testing/testing_config_driving.yaml. Mirrors the '
            'path form accepted by model_run_cli.'
        ),
    )
    #set ORS urls
    parser.add_argument(
        '--server', default=None,
        help='ORS matrix endpoint URL (overrides $ORS_URL).',
    )
    #logging
    parser.add_argument(
        '--logdir', default='./logs', help='Directory to write the run log into.',
    )
    #verbosity
    parser.add_argument(
        '-v', '--verbose', action='count', default=0,
        help='Increase screen verbosity (-v or -vv). The log file captures everything regardless.',
    )
    return parser


def derive_origins_and_destinations(config):
    '''Build (locations_dict, source_ids, dest_ids) from the config. This 
    is the data format expected by ORS to build distance matrix.

    Args:
        config: A loaded ``PollingModelConfig``.

    Returns:
        A tuple ``(locations, source_ids, dest_ids)``:
            - ``locations``: ``id -> [longitude, latitude]`` dict.
            - ``source_ids``: census block GEOIDs (origins).
            - ``destination_ids``: potential-location ``Location`` values (destinations).
    '''

    # load local block geography and potential locations data.
    blocks_gdf = get_blocks_gdf(config.census_year, config.location)
    potential_locations_df = load_potential_locations_csv(
        build_potential_locations_file_path(config.location),
    )

    # get source id and location data from TIGER
    source_ids = blocks_gdf[TIGER20_GEOID20].astype(str).tolist()
    coords = blocks_gdf[[TIGER20_INTPTLON20, TIGER20_INTPTLAT20]].astype(float).values.tolist()
    locations = dict(zip(source_ids, coords))

    # get destination id and location coordinates from potential_location data
    destination_ids = potential_locations_df[POT_LOC_LOCATION].astype(str).tolist()
    joint_coords = potential_locations_df[POT_LOC_LAT_LON].str.split(',', expand=True).astype(float)
    dest_coords = joint_coords[[1, 0]].values.tolist()  # column 0 is lat, column 1 is lon — reorder to [lon, lat]
    locations.update(dict(zip(destination_ids, dest_coords)))

    return locations, source_ids, destination_ids


def write_output_csv(df, path: str) -> None:
    '''Write the canonical 4-column CSV (id_orig, id_dest, distance_m, duration_s).
    '''
    df[[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M, DISTANCE_DURATION_S]].to_csv(
        path, index=False,
    )


def _open_log_file(logdir: str, config_file_path: str):
    '''Return an open log file handle for this run, plus its path.'''
    os.makedirs(logdir, exist_ok=True)
    basename = os.path.basename(config_file_path)
    log_path = os.path.join(logdir, f'{log_date_prefix()}_{basename}_driving_distances.log')
    # Caller closes the handle in a try/finally; deliberately not a context manager.
    log_fh = open(log_path, 'a', encoding='utf-8')  # pylint: disable=consider-using-with
    return log_fh, log_path


def _log_and_print(message: str, log_fh, *, to_screen: bool = True) -> None:
    '''Write ``message`` to screen (optionally) and to ``log_fh``, flushing.'''
    if to_screen:
        print(message)
    log_fh.write(message + '\n')
    log_fh.flush()


def _assert_ors_reachable(matrix_url: str) -> None:
    '''Probe the ORS health endpoint; exit with a clear message if unreachable.

    Args:
        matrix_url: ORS matrix URL; the health URL is derived by stripping
            ``/matrix/...`` and appending ``/health``.
    '''
    health_url = matrix_url.rsplit('/matrix/', 1)[0] + '/health'
    try:
        with urllib.request.urlopen(health_url, timeout=5) as response:
            if response.getcode() == 200:
                return
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        pass
    print(
        f'ORS is not reachable at {health_url}. From the host, run\n'
        '  python3 run.py generate_driving_distances_cli -l <config>\n'
        'which auto-orchestrates the ORS lifecycle. To start ORS manually:\n'
        '  python3 run.py ors_up_cli <state>'
    )
    sys.exit(1)


def _origin_lines(origins: set[str], locations: dict[str, list[float]]) -> list[str]:
    '''Formatting function for _report_unrouted_origin's logging below.
    Return one indented ``id (lat=..., lon=...)`` line per origin, sorted by id.

    Args:
        origins: Origin ids to list.
        locations: Mapping from id to ``[longitude, latitude]``.

    Returns:
        A list of formatted message lines.
    '''
    lines = []
    for origin in sorted(origins):
        longitude, latitude = locations.get(origin, [None, None])
        lines.append(f'  {origin} (lat={latitude}, lon={longitude})')
    return lines


def _report_unrouted_origins(df: pd.DataFrame,
                             source_ids: list[str],
                             dest_ids: list[str],
                             locations: dict[str, list[float]],
                             log_fh: TextIO,
                             *,
                             output_path: str) -> set[str]:
    '''Report each requested origin that still lacks a distance or duration after the fetch.

    Before this check, the CLI asked ORS for every requested pair that had no complete
    row. So a gap that is left means that ORS gave no value for a requested pair. A
    person must correct the data or enter the values. The gap has one of two forms:

    - Absent origin: the file has no row from the origin to any requested destination.
    - Blank origin: the file has a row for a requested pair, and its ``distance_m`` or
      ``duration_s`` is blank. The row was in the file before this run, for example
      from an old file with no durations, or from an edit by hand.

    Rows for pairs that were not requested are counted in the log, but not checked,
    because ORS was never asked for them. An old file can have such rows for block-group
    centroids, which this CLI does not route because there are too many, or for a
    polling location that is no longer in the potential-locations file.

    An origin that has rows to only some of the requested destinations is not reported.
    See docs/to_run.md, section "Unroutable origins fail the run".

    TODO: replace the correction by hand with the guided procedure of #338.

    Args:
        df: The distance table that was written to output_path.
        source_ids: All requested origin ids.
        dest_ids: All requested destination ids.
        locations: Mapping from id to ``[longitude, latitude]``, used to print
            each reported origin's coordinates.
        log_fh: Open writable log file handle.
        output_path: Path of the output CSV, named in the messages.

    Returns:
        The ids of the absent and blank origins. Empty when there are none.
    '''
    is_requested = df[DISTANCE_ID_ORIG].isin(source_ids) & df[DISTANCE_ID_DEST].isin(dest_ids)
    requested_df = df[is_requested]
    unrequested_row_count = len(df) - len(requested_df)
    if unrequested_row_count:
        _log_and_print(f'{unrequested_row_count} row(s) in {output_path} are for pairs that this '
                       'run did not request (for example block-group centroids, or a removed '
                       'polling location). They were kept and not checked, so they can have a '
                       'blank distance_m or duration_s.', log_fh)

    blank_origins = get_origins_with_blank_metrics(requested_df)
    absent_origins = set(source_ids) - set(requested_df[DISTANCE_ID_ORIG])

    unrouted = blank_origins | absent_origins
    if not unrouted:
        return unrouted

    #otherwise log missing data
    lines = []
    if absent_origins:
        lines.append(f'{len(absent_origins)} origin(s) could not be routed and have '
                        f'no rows in {output_path} for the requested destinations; '
                        'correct the underlying data (e.g. a bad centroid) and rerun — '
                        'resume will fetch only the missing pairs:')
        lines.extend(_origin_lines(absent_origins, locations))
    if blank_origins:
        lines.append(f'{len(blank_origins)} origin(s) in {output_path} have a blank '
                        'distance_m or duration_s that ORS could not fill. Fill in both '
                        'values by hand, or correct the underlying data (e.g. a bad '
                        'centroid) and rerun:')
        lines.extend(_origin_lines(blank_origins, locations))
    _log_and_print('\n'.join(lines), log_fh)
    return unrouted

def main(argv=None):
    '''CLI entry point.

    Args:
        argv: Optional list of argv-style strings; ``None`` uses ``sys.argv``.

    Returns:
        ``0`` on success; ``1`` when any requested origin lacks a usable
        distance or duration — either ORS could not route it, or a requested row for
        it in the output CSV has a blank ``distance_m`` or ``duration_s`` that ORS could
        not fill; ``2`` when the state map and the routing graph come from
        different maps. Exits via ``sys.exit(main())``
        from the if __name__ block.
    '''
    args = build_arg_parser().parse_args(argv)

    #check url
    matrix_url = resolve_ors_url(args.server)
    _assert_ors_reachable(matrix_url)

    #load config
    config = PollingModelConfig.load_config(args.location_config)

    #check state validity
    if args.testing:
        state_slug = TESTING_STATE
    else:
        try:
            state_slug = state_slug_from_location(config.location)
        except ValueError as exc:
            print(
                f'Couldn\'t derive state from config (location={config.location}; {exc}).\n'
                'Fix the _<ST> suffix in the config.'
            )
            sys.exit(2)

    #begin logging.
    log_fh, log_path = _open_log_file(args.logdir, config.config_file_path)
    try:
        _log_and_print(f'[{datetime.now().isoformat(timespec="seconds")}] starting for '
                       f'{config.location} ({config.census_year})', log_fh)
        _log_and_print(f'log: {log_path}', log_fh)

        #check that the routing graph was built from the current state map
        try:
            map_date = get_checked_map_date(state_slug)
        except MapDateError as error:
            _log_and_print(f'ERROR: {error}', log_fh)
            return 2
        if map_date:
            _log_and_print(f'map date: {map_date}', log_fh)
        else:
            _log_and_print('WARNING: the date of the map data is not known. The state map and the routing graph '
                           'have no date, or the graph is not on this computer.', log_fh)
        newest_file_date = max(
            find_newest_map_date(config.census_year, config.location, log_distance) or ''
            for log_distance in (False, True)
        )
        if newest_file_date > (map_date or ''):
            _log_and_print(f'WARNING: {config.location} already has driving distances from a newer map '
                           f'({newest_file_date}). Model runs will use the newer file, and not the file that '
                           'this command writes.', log_fh)

        locations, source_ids, dest_ids = derive_origins_and_destinations(config)
        _log_and_print(f'origins: {len(source_ids)}, destinations: {len(dest_ids)}', log_fh)

        _log_and_print(f'ORS matrix URL: {matrix_url}', log_fh)

        ###create and write distance matrix###

        #identify missing data if any
        output_path = build_driving_distances_file_path(map_date, config.location)
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        existing_df, remaining_pairs = identify_unmatched_pairs(
            output_path, source_ids, dest_ids,
        )
        _log_and_print(
            f'resume: {len(existing_df)} rows present, '
            f'{len(remaining_pairs)} pairs to fetch', 
            log_fh,
        )
        #if all origins destination pairs are in the dataset
        if not remaining_pairs:
            write_output_csv(existing_df, output_path)
            _log_and_print(
                f'no new pairs to fetch; rewrote {len(existing_df)} rows to {output_path}',
                log_fh,
            )
            #verify that they have distances entered.
            if _report_unrouted_origins(existing_df, source_ids, dest_ids, locations, log_fh,
                                        output_path=output_path):
                return 1
            return 0

        #otherwise, some pairs are missing.
        #try to fetch these pairs
        remaining_sources = sorted({pair[0] for pair in remaining_pairs})
        remaining_dests = sorted({pair[1] for pair in remaining_pairs})
        new_df = build_distance_matrix(
            locations=locations,
            source_ids=remaining_sources,
            dest_ids=remaining_dests,
            matrix_url=matrix_url,
            log_fh=log_fh, verbosity=args.verbose,
        )

        #concatenate results and drop duplicates
        combined = concat_nonempty([existing_df, new_df])
        combined = combined.drop_duplicates(
            subset=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST], keep='last',
        )

        #write outputs and report missing data
        write_output_csv(combined, output_path)
        _log_and_print(f'wrote {len(combined)} rows to {output_path}', log_fh)
        if _report_unrouted_origins(combined, source_ids, dest_ids, locations, log_fh,
                                    output_path=output_path):
            return 1
        return 0
    finally:
        log_fh.close()


if __name__ == '__main__':
    sys.exit(main())
