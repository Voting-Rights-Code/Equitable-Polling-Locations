'''
A command line utility to read driving distances into the database.
'''

import argparse
import os
import sys

from python.database.models import DrivingDistance
from python.database.query import Query
from python.database.imports import (
    NO_MAP_DATE, ImportResult, choose_map_source_date, csv_to_bigquery, print_all_import_results,
)
from python.solver.constants import DISTANCE_SOURCE, DISTANCE_SOURCE_DRIVING, UNKNOWN_MAP_SOURCE_DATE

from python.utils import is_int, log_date_prefix
from python.utils.environments import Environment, load_env
from python.utils.utils import build_driving_distances_file_path, find_raw_map_dates
from python.utils.directory_constants import DEFAULT_LOG_DIR

IMPORT_ERROR_LOG_FILE='driving_distance_import_errors.csv'


DISTANCE_FILE_SUFFIX = '_driving_distances.csv'

def import_distances(
    environment: Environment,
    location: str,
    driving_distance_set_id: str,
    csv_path: str,
    log: bool = False,
) -> ImportResult:
    column_renames = {}
    ignore_columns = ['id', 'V1']
    add_columns = { 'driving_distance_set_id': driving_distance_set_id, DISTANCE_SOURCE: DISTANCE_SOURCE_DRIVING }

    return csv_to_bigquery(
        environment=environment,
        config_set=location,
        config_name=csv_path,
        model_class=DrivingDistance,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        log=log,
    )


def main(args: argparse.Namespace):
    ''' Main entrypoint '''

    logdir = args.logdir
    verbose = args.verbose > 1

    os.makedirs(logdir, exist_ok=True)
    if verbose:
        print(f'Writing logs to dir: {logdir}')


    environment = load_env(args.environment)
    locations: list[str] = args.locations
    census_year: str = args.census_year[0]

    if len(census_year) != 4 or not is_int(census_year):
        raise ValueError(f'Invalid census year {census_year}')

    # Check every location first, so that a problem does not stop the import halfway.
    map_dates: dict[str, str] = {}
    problems: list[str] = []
    for location in locations:
        found_dates = [date or UNKNOWN_MAP_SOURCE_DATE for date in find_raw_map_dates(location)]
        try:
            map_dates[location] = choose_map_source_date(location, found_dates, args.map_source_date)
        except ValueError as error:
            problems.append(f'ERROR: {error}')
    if problems:
        print('\n'.join(problems))
        sys.exit(1)

    num_imports = len(locations)


    print('------------------------------------------')
    print(f'Importing {num_imports} driving distance(s) into {environment}\n')


    results = []

    for i, location in enumerate(locations):
        query = Query(environment)

        map_source_date = map_dates[location]
        file_date = None if map_source_date == UNKNOWN_MAP_SOURCE_DATE else map_source_date
        distance_file_path = build_driving_distances_file_path(file_date, location)

        print(f'Loading [{i+1}/{num_imports}] {distance_file_path}')

        distance_set = query.create_db_distance_set(census_year, map_source_date, location)

        print(f'Importing driving distances from {distance_set}')

        import_distances_result = import_distances(
            environment=environment,
            location=location,
            driving_distance_set_id=distance_set.id,
            csv_path=distance_file_path,
        )

        # print('\n\n')

        query.commit()

        results.append(import_distances_result)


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
        # pylint: disable-next=line-too-long
        description='A command line utility to read in distance csv files and import them into the database.',
        epilog='''
Examples:
    To import distance file for 2020 census year for Contained_in_Madison_City_of_WI_driving_distances.csv:

        python run.py db_import_driving_distances_cli 2020 Contained_in_Madison_City_of_WI
        '''
    )
    parser.add_argument('census_year', nargs=1, help='The year of the census data used to generate the distances')
    parser.add_argument(
        '--map-source-date',
        help='The map date (YYYYMMDD) in the name of the file to import, or '
            f'"{NO_MAP_DATE}" for the file with no date. Only needed when a location has more than one file.',
    )
    parser.add_argument('-e', '--environment', type=str, help='The environment to use')
    parser.add_argument('locations', nargs='+', help='One or more locations to import for the census year')
    parser.add_argument(
        '-L',
        '--logdir',
        type=str,
        default=DEFAULT_LOG_DIR,
        help='The directory to output log files to',
    )
    parser.add_argument('-v', '--verbose', action='count', default=0, help='Print extra logging.')
    return parser


if __name__ == '__main__':
    main(build_parser().parse_args())

