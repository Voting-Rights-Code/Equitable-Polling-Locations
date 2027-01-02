'''
A command line utility to import the configs and the result CSVs of local model runs into the database.
'''

import json
from typing import List, Tuple

import argparse
from glob import glob
import os
import sys

from python.database import models, imports
from python.database.query import Query
from python.database.imports import print_all_import_results

from python.solver.model_config import PollingModelConfig
from python.utils import (
    build_precinct_summary_file_path, build_residence_summary_file_path,
    build_results_file_path, build_y_ede_summary_file_path, current_time_utc,
    log_date_prefix,
)
from python.utils.environments import load_env
from python.utils.directory_constants import DEFAULT_LOG_DIR, RESULTS_BASE_DIR
from python.utils.git_commit import RunRecordError, get_run_username

MODEL_RUN_ID = 'model_run_id'

RESULTS_PATH = 'results_path'
PRECINCT_DISTANCES_PATH = 'precinct_distances_path'
RESIDENCE_DISTANCES_PATH = 'residence_distances_path'
EDE_PATH = 'EDE_PATH'

IMPORT_ERROR_LOG_FILE='import_errors.csv'

def output_file_paths(config: PollingModelConfig) -> dict[str, str]:
    ''' Resturns a dictionary of paths to where the results file for a given ModelConfig instance can be found. '''

    result_prefix = f'{config.config_set}.{config.config_name}'
    folder_name = f'{config.location}_results'
    result_folder = os.path.join(RESULTS_BASE_DIR, folder_name)

    if not os.path.exists(result_folder):
        raise FileNotFoundError(f'File {result_folder} not found')

    result_file = build_results_file_path(result_folder, result_prefix)
    precinct_summary_file = build_precinct_summary_file_path(result_folder, result_prefix)
    residence_summary_file = build_residence_summary_file_path(result_folder, result_prefix)
    y_ede_summary_file = build_y_ede_summary_file_path(result_folder, result_prefix)

    results = {
        RESULTS_PATH: result_file,
        PRECINCT_DISTANCES_PATH: precinct_summary_file,
        RESIDENCE_DISTANCES_PATH: residence_summary_file,
        EDE_PATH: y_ede_summary_file,
    }

    return results

def import_model_config(
        query: Query,
        path: str,
        config_set_override: str=None,
        config_name_override: str=None,
) -> Tuple[models.ModelConfig, dict[str, str]]:
    '''
    Imports a model config into the database.  If this model config already exists then a duplicate will not be created.

    Returns:
        A tuple containing a PollingModelConfig and a dictionary of expected result file paths

    '''
    config_source = PollingModelConfig.load_config(path)
    print('config source', config_source)

    paths = output_file_paths(config_source)

    db_model_config = query.create_db_model_config(config_source, config_set_override, config_name_override)

    return (db_model_config, paths)


def check_distance_data_set(query: Query, model_config: models.ModelConfig, distance_data_set_id: str=None) -> bool:
    '''Check that a config could have used the given distance data set, and print any problem.

    The database cannot show which distance file a local run used. So with no id this
    function does not choose a set: it prints the ids to choose from.

    Args:
        query: The database to look in.
        model_config: The config of the run to import.
        distance_data_set_id: The id that the user gave, if any.

    Returns:
        True if the given id is a set that matches the config. False if it is not, or if no id was given.
    '''
    matching_sets = query.find_distance_data_sets(
        # A YAML file can give the year as a number, but the database column holds text.
        census_year=str(model_config.census_year),
        location=model_config.location,
        log_distance=model_config.log_distance,
        driving=model_config.driving,
        map_source_date=model_config.map_source_date,
    )
    if distance_data_set_id in [matching_set.id for matching_set in matching_sets]:
        return True

    config_label = f'{model_config.config_set}/{model_config.config_name}'
    if distance_data_set_id:
        print(f'ERROR: Distance data set {distance_data_set_id} does not match {config_label}.')
    else:
        print(f'ERROR: No distance data set was given for {config_label}.')

    settings = (
        f'location {model_config.location}, census year {model_config.census_year}, '
        f'driving {model_config.driving}, log distance {model_config.log_distance}'
    )
    if model_config.map_source_date:
        settings += f', map date {model_config.map_source_date}'
    if matching_sets:
        print(f'These ids match ({settings}):')
        for matching_set in matching_sets:
            print(f'    {matching_set.id} (created {matching_set.created_at})')
    else:
        print(f'The database has no matching distance data set ({settings}).')

    return False


def main(args: argparse.Namespace):
    ''' Main entrypoint '''

    try:
        username = get_run_username()
    except RunRecordError as error:
        print(error)
        sys.exit(1)

    logdir = args.logdir
    os.makedirs(logdir, exist_ok=True)
    print(f'Writing logs to dir: {logdir}')

    environment = load_env(args.environment)


    glob_paths = [ glob(item) for item in args.configs ]
    config_paths: List[str] = [ item for sublist in glob_paths for item in sublist ]

    num_files = len(config_paths)

    print('------------------------------------------')
    print(f'Importing {num_files} file(s) into {environment}\n')


    # The database rows cannot be changed later, so check every config before the first write.
    check_query = Query(environment)
    loaded_configs = [ import_model_config(check_query, config_path) for config_path in config_paths ]
    if not args.no_distance_data:
        checks = [
            check_distance_data_set(check_query, model_config, args.distance_data_set_id)
            for model_config, _ in loaded_configs
        ]
        if not all(checks):
            print(
                'Nothing was imported. Use --distance-data-set-id ID to link the runs to the distance data that they '
                'used, or --no-distance-data to import them with no link.'
            )
            sys.exit(1)

    results = []

    for i, (model_config, file_paths) in enumerate(loaded_configs):
        query = Query(environment)

        success = True
        print(f'Loading [{i+1}/{num_files}] {config_paths[i]}')

        config_set = model_config.config_set
        config_name = model_config.config_name


        item_dict = {k: v for k, v in model_config.__dict__.items() if k != '_sa_instance_state'}

        # Serialize to JSON
        print(json.dumps(item_dict, indent=4))

        model_config = query.find_or_create_model_config(model_config)
        print(f'Importing result files from {model_config}')


        model_run = query.create_model_run(
            model_config_id=model_config.id,
            distance_data_set_id=args.distance_data_set_id,
            username=username,
            # The commit at import time is not known to be the commit of the run.
            commit_hash=None,
            created_at=current_time_utc(),
        )
        print(f'Created {model_run}')

        # Import each csv file for this run
        edes_import_result = imports.import_edes(
            environment,
            config_set, config_name, model_run.id, csv_path=file_paths[EDE_PATH], log=True,
        )
        results_import_result = imports.import_results(
            environment,
            config_set, config_name, model_run.id, csv_path=file_paths[RESULTS_PATH], log=True,
        )
        precinct_distances_import_result = imports.import_precinct_distances(
            environment,
            config_set, config_name, model_run.id, csv_path=file_paths[PRECINCT_DISTANCES_PATH], log=True,
        )
        residence_distances_import_result = imports.import_residence_distances(
            environment,
            config_set, config_name, model_run.id, csv_path=file_paths[RESIDENCE_DISTANCES_PATH], log=True,
        )

        current_run_results = [
            edes_import_result,
            results_import_result,
            precinct_distances_import_result,
            residence_distances_import_result,
        ]

        # check for any problems and add the current_run_results to the overall results
        for current_run_result in current_run_results:
            success = success and current_run_result.success
            results.append(current_run_result)

        model_run.success = success

        print('\n\n')

        query.commit()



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
    '''Build the command line parser.

    Returns:
        The parser for the arguments of main.
    '''
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description='Import the configs and the result CSVs of local model runs into the BigQuery database.',
        epilog='''
Examples:
    To import all model data from the config set named Chesterfield_County_VA_potential_configs:

        python run.py db_import_cli --distance-data-set-id ID ./Chesterfield_County_VA_potential_configs/*yaml

    To do the same when the distance data is not in the database:

        python run.py db_import_cli --no-distance-data ./Chesterfield_County_VA_potential_configs/*yaml
        '''
    )
    parser.add_argument('configs', nargs='+', help='One or more yaml configuration files to run.')
    parser.add_argument('-e', '--environment', type=str, help='The environment to use')
    parser.add_argument(
        '-L',
        '--logdir',
        type=str,
        default=DEFAULT_LOG_DIR,
        help='The directory to output log files to',
    )
    # Neither flag is required here, because main can list the ids that match and argparse cannot.
    distance_data_group = parser.add_mutually_exclusive_group()
    distance_data_group.add_argument(
        '--distance-data-set-id',
        metavar='ID',
        help='The id, in the distance_data_sets table, of the distance data that all of these runs used. '
            'If you give neither this nor --no-distance-data, the script lists the ids that match and stops.',
    )
    distance_data_group.add_argument(
        '--no-distance-data',
        action='store_true',
        help='Import the runs with no link to the distance data that they used.',
    )
    return parser


if __name__ == '__main__':
    main(build_parser().parse_args())
