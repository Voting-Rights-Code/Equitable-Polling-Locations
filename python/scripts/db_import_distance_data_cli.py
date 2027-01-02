'''
A command line utility to read distances into the database.
'''

from typing import List

import argparse
import os
import sys

from python.database.imports import (
    NO_MAP_DATE, ImportResult, choose_map_source_date, csv_to_bigquery, print_all_import_results,
)
from python.database.models import DistanceData
from python.database.query import Query

from python.solver.model_data import build_distance_data
from python.utils import is_int, log_date_prefix
from python.solver.constants import DATA_SOURCE_DB, UNKNOWN_MAP_SOURCE_DATE
from python.utils.environments import Environment, load_env
from python.utils.directory_constants import DEFAULT_LOG_DIR

IMPORT_ERROR_LOG_FILE='locations_import_errors.csv'

LINEAR = 'linear'
LOG = 'log'

def import_distance_data(
    environment: Environment,
    location: str,
    distance_data_set_id: str,
    csv_path: str,
    log: bool = False,
) -> ImportResult:
    column_renames = {
        #'non-hispanic': 'non_hispanic',
    }
    ignore_columns = ['id', 'V1']
    add_columns = {
        'distance_data_set_id': distance_data_set_id,
    }

    return csv_to_bigquery(
        environment=environment,
        config_set=location,
        config_name=csv_path,
        model_class=DistanceData,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        log=log,
    )


def build_and_import_distance_data(
    query: Query,
    census_year: str,
    location: str,
    driving: bool,
    maps_source_date: str | None,
    log_distance: bool,
) -> ImportResult:
    build_distance_meta_data = build_distance_data(
        data_source=DATA_SOURCE_DB,
        census_year=census_year,
        location=location,
        driving=driving,
        log_distance=log_distance,
        map_source_date=maps_source_date,
        query=query,
    )
    distance_data_set = query.create_db_distance_data_set(
        potential_locations_set_id=build_distance_meta_data.potential_locations_set_id,
        census_year=census_year,
        location=location,
        log_distance=log_distance,
        driving=driving,
        driving_distance_set_id=build_distance_meta_data.driving_distance_set_id,
    )

    distance_data_path = build_distance_meta_data.output_path #location_path -> distance_data_path?
    print(f'Importing {location} driving={driving} log_distance={log_distance}')
    print(f'  {distance_data_path}')

    if not os.path.isfile(distance_data_path):
        raise ValueError(f'File {distance_data_path} not found')

    import_locations_result = import_distance_data(
        environment=query.environment,
        location=location,
        distance_data_set_id=distance_data_set.id,
        csv_path=distance_data_path,
        log=True,
    )
    if import_locations_result.success:
        print(f'Distance data set id: {distance_data_set.id}')
    return import_locations_result


def main(args: argparse.Namespace):
    ''' Main entrypoint '''

    logdir = args.logdir
    verbose = args.verbose > 0

    os.makedirs(logdir, exist_ok=True)
    if verbose:
        print(f'Writing logs to dir: {logdir}')

    locations: List[str] = args.locations
    census_year: str = args.census_year[0]
    driving: bool = args.driving

    if args.map_source_date and not driving:
        raise ValueError('--map-source-date needs --driving. Only driving distances come from a map.')

    environment = load_env(args.environment)

    log_distance: bool = args.type == LOG

    if verbose:
        print(f'Writing logs to dir: {logdir}')

    print('census_year:', census_year)
    print('locations:', locations)
    print('driving:', driving)
    print('log_distance:', log_distance)

    if len(census_year) != 4 or not is_int(census_year):
        raise ValueError(f'Invalid election year {census_year}')

    # Check every location first, because each build can take a long time.
    map_dates: dict[str, str | None] = dict.fromkeys(locations)
    problems: list[str] = []
    for location in locations if driving else []:
        found_dates = Query(environment).find_driving_map_dates(census_year, location)
        try:
            map_date = choose_map_source_date(location, found_dates, args.map_source_date)
        except ValueError as error:
            problems.append(f'ERROR: {error}')
            continue
        # A config, and so the build, has no date when the map is not known.
        map_dates[location] = None if map_date == UNKNOWN_MAP_SOURCE_DATE else map_date
        print(f'Map date for {location}: {map_dates[location] or "not known"}')
    if problems:
        print('\n'.join(problems))
        sys.exit(1)

    num_imports = len(locations)

    print('------------------------------------------')
    print(f'Importing {num_imports} distance datasets into {environment}\n')


    results = []

    for i, location in enumerate(locations):
        query = Query(environment)

        print(f'Loading [{i+1}/{num_imports}] {location}')

        try:
            result = build_and_import_distance_data(
                query=query,
                census_year=census_year,
                location=location,
                driving=driving,
                maps_source_date=map_dates[location],
                log_distance=log_distance,
            )
            results.append(result)

            print('\n\n')

            query.commit()

        # pylint: disable-next=broad-exception-caught
        except Exception as e:
            query.rollback()
            result = ImportResult(
                config_set=location,
                config_name=location,
                table_name=DistanceData.__tablename__,
                success=False,
                source_file=location,
                rows_written=0,
                exception=e,
            )
            results.append(result)

    success_results = [ result for result in results if result.success ]
    failed_results = [ result for result in results if not result.success ]

    num_successes = len(success_results)
    num_failures = len(failed_results)

    print('--------')
    print(f'\nSuccesses ({num_successes}):')
    print_all_import_results(success_results)
    print(f'\n\nFailures ({num_failures}):')
    print_all_import_results(failed_results)

    # Write any errors to the log dir
    output_path = os.path.join(logdir, f'{log_date_prefix()}_{IMPORT_ERROR_LOG_FILE}')

    print_all_import_results(failed_results, output_path=output_path)

    if num_failures:
        sys.exit(10)

def build_parser() -> argparse.ArgumentParser:
    '''Return the command line parser.'''
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description='A command line utility to read in location csv files and import them into the database.',
        # pylint: disable-next=line-too-long
        epilog='''
Examples:
    To import linear distance haversine locations for 2020 census year for Contained_in_Madison_City_of_WI and Intersecting_Madison_City_of_WI
:
        python run.py db_import_distance_data_cli 2020 Contained_in_Madison_City_of_WI Intersecting_Madison_City_of_WI

    To import log distance driving locations for 2020 census year for Contained_in_Madison_City_of_WI and Intersecting_Madison_City_of_WI
:
        python run.py db_import_distance_data_cli -t log -d 2020 Contained_in_Madison_City_of_WI Intersecting_Madison_City_of_WI

       '''
    )
    parser.add_argument('-e', '--environment', type=str, help='The environment to use')
    parser.add_argument('-v', '--verbose', action='count', default=0, help='Print extra logging.')
    parser.add_argument(
        '-L',
        '--logdir',
        type=str,
        default=DEFAULT_LOG_DIR,
        help='The directory to output log files to',
    )
    # pylint: disable-next=line-too-long
    parser.add_argument('-t', '--type', default=LINEAR, choices=[LINEAR, LOG], help=f'The type distance to use: {LINEAR} or {LOG}')
    parser.add_argument('-d', '--driving', action='store_true', help='Use driving distances')
    parser.add_argument(
        '--map-source-date',
        help='The map date (YYYYMMDD) of the driving distances to use, or '
            f'"{NO_MAP_DATE}" if their map is not known. Only needed when a location has more than one map.',
    )
    parser.add_argument('census_year', nargs=1, help='The year of the census data used to generate the distances')
    parser.add_argument('locations', nargs='+', help='One or more locations to import')

    return parser


if __name__ == '__main__':
    main(build_parser().parse_args())

