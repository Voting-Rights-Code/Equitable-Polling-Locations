#######################################
#Created on 6 December 2023
#
#@author: Voting Rights Code
#######################################

'''
Command line util to run models from the db.  This differs from model_run_cli.py in that all config
files will be read from the db instead of from yaml files on disk, and all results will be written to
the db.
'''

from typing import Literal

import argparse
from multiprocessing import Pool
import os
from functools import partial
import sys

from tqdm import tqdm

from python.database.imports import find_run_table_problems
from python.database.query import Query
from python.solver.model_config import PollingModelConfig
from python.solver.model_run import ModelRun, OUT_TYPE_CSV, OUT_TYPE_DB
from python.database.models import ModelConfig
from python import utils
from python.solver.constants import DATA_SOURCE_DB
from python.utils.directory_constants import DEFAULT_LOG_DIR, RESULTS_FOLDER_NAME
from python.utils.environments import load_env, Environment
from python.utils.git_commit import RunRecordError, get_run_commit_hash, get_run_username

DEFAULT_MULTI_PROCESS_CONCURRENT = 1

def load_configs(
    config_args: list[str], logdir: str, environment: Environment=None,
) -> tuple[bool, list[PollingModelConfig]]:
    '''Load configs from the database, and check each one before any of them runs.

    A config that fails to convert is printed, and the rest are still checked, so that
    one run shows every bad config of a set.

    Args:
        config_args: Each is a config set, or a config set and a config name as set/name.
        logdir: The folder for the log file of each config.
        environment: The database environment to read the configs from.

    Returns:
        False if any config failed to convert, and the configs that converted.
    '''

    query = Query(environment)

    valid = True
    results: list[PollingModelConfig] = []

    log_date_prefix = utils.log_date_prefix()

    for config_arg in config_args:
        configs: list[ModelConfig] = None

        config_arg_parts = config_arg.split('/')
        num_config_arg_parts = len(config_arg_parts)

        config_set = config_arg_parts[0]
        if num_config_arg_parts == 1:
            # Find all the latest configs by a config_set
            configs = query.find_model_configs_by_config_set(config_set)
            if not configs:
                print(f'Invalid config: {config_arg}')
                sys.exit(1)
        elif num_config_arg_parts == 2:
            # Find a single config by config_set and config_name that is the latest
            config_name = config_arg_parts[1]

            config = query.find_model_configs_by_config_set_and_config_name(config_set, config_name)
            if config:
                configs = [ config ]
            else:
                print(f'Invalid config: {config_arg}')
                sys.exit(1)
        else:
            print(f'Invalid config: {config_arg}')
            sys.exit(1)

        for config in configs:
            try:
                polling_model_config = query.create_polling_model_config(config)
            # Any error in one config must not hide the errors in the others.
            # pylint: disable-next=broad-exception-caught
            except Exception as exception:
                config_info = f'{config.id} {config.config_set}/{config.config_name}'
                print(f'Failed to load config {config_info} due to:\n{exception}')
                valid = False
                continue
            polling_model_config.environment = environment

            # Setup logs as needed
            # pylint: disable-next=line-too-long
            log_file_name = f'{log_date_prefix}_db_run_{polling_model_config.db_id}_{polling_model_config.config_set}_{polling_model_config.config_name}.log'
            log_file_name = log_file_name.replace('/', '_')
            polling_model_config.log_file_path = os.path.join(
                logdir,
                log_file_name,
            )

            results.append(polling_model_config)

            print(f'Config: {config.id} {config.config_set}/{config.config_name}')
            print(polling_model_config.log_file_path)

    return (valid, results)


def run_config(
    config: PollingModelConfig,
    log: bool=False,
    outtype: Literal['db', 'csv']=OUT_TYPE_DB,
    verbose=False,
    *,
    username: str | None,
    commit_hash: str | None,
) -> tuple[str, bool]:
    '''Run one config and write its results.

    Args:
        config: The config to run.
        log: If True, print the progress of the run.
        outtype: Where the results go, the database or local CSV files.
        verbose: If True, print when the run starts and finishes.
        username: The person to record in the database. None for CSV output, which records no person.
        commit_hash: The commit to record in the database. None for CSV output, which records no commit.

    Returns:
        The config as set/name, and False if an upload to the database failed.
    '''

    config_info = f'{config.db_id} {config.config_set}/{config.config_name}'

    if verbose and outtype == OUT_TYPE_DB:
        # pylint: disable-next=line-too-long
        print(f'Starting config: {config_info} -> BigQuery {outtype} output with config set {config.config_set} and name {config.config_name}')
    elif verbose and outtype == OUT_TYPE_CSV:
        results_path = os.path.join(RESULTS_FOLDER_NAME, config.config_set)
        print(f'Starting config: {config_info} -> CSV output to directory {results_path}')

    config.data_source = DATA_SOURCE_DB
    model_run = ModelRun(config, log)

    success = True
    if outtype == OUT_TYPE_DB:
        success = model_run.write_results_db(username=username, commit_hash=commit_hash)
    else:
        model_run.write_results_csv()

    if verbose:
        print(f'Finished config: {config_info}')

    return (f'{config.config_set}/{config.config_name}', success)


def main(args: argparse.Namespace):
    ''' Main entrypoint '''

    logdir = args.logdir
    verbose = args.verbose > 0

    outtype = args.outtype

    # Ask git first: a solver run can take hours, and the files can change during it.
    username = None
    commit_hash = None
    if outtype == OUT_TYPE_DB:
        try:
            username = get_run_username()
            commit_hash = get_run_commit_hash(allow_uncommitted=args.allow_uncommitted)
        except RunRecordError as error:
            print(error)
            sys.exit(1)

    # Always load the environment — configs are fetched from the DB regardless
    # of output type, so Query() always needs a valid environment.
    environment = load_env(args.environment)

    os.makedirs(logdir, exist_ok=True)

    if args.verbose:
        print(f'Writing logs to dir: {logdir}')

    valid, configs = load_configs(args.configs, logdir, environment)
    if not valid:
        sys.exit(1)

    # The upload comes after the solve, so a table that does not match would lose the results.
    if outtype == OUT_TYPE_DB:
        table_problems = find_run_table_problems(environment)
        if table_problems:
            print(f'No model was run. The tables in {environment} do not match the code:')
            for table_problem in table_problems:
                print(f'  {table_problem}')
            print('See docs/database.md, section "Tables that do not match the code stop the run".')
            sys.exit(1)

    total_files: int = len(configs)
    failed_configs: list[str] = []

    if args.concurrent > 1:
        worker_func = partial(
            run_config,
            log=True,
            outtype=outtype,
            verbose=verbose,
            username=username,
            commit_hash=commit_hash,
        )

        # pylint: disable-next=line-too-long
        print(f'Running concurrent with a pool size of {args.concurrent} against {total_files} config file(s). Environment {environment}')
        with Pool(args.concurrent) as pool:
            for config_info, success in tqdm(
                pool.imap_unordered(worker_func, configs),
                total=total_files,
            ):
                if not success:
                    failed_configs.append(config_info)
    else:
        # Disable function timers messages unless verbosity 2 or higher is set
        if verbose:
            utils.set_timers_enabled(True)

            print(f'Running single process against {total_files} config file(s)')

        for config_file in configs:
            print(f'Running config: {config_file.db_id} {config_file.config_set}/{config_file.config_name}')
            config_info, success = run_config(
                config_file, True, outtype, verbose, username=username, commit_hash=commit_hash,
            )
            if not success:
                failed_configs.append(config_info)
            if verbose:
                print('--------------------------------------------------------------------------------')

    if failed_configs:
        print(f'\nERROR: {len(failed_configs)} of {total_files} configs failed to write to the database:')
        for failed_config in failed_configs:
            print(f'  {failed_config}')
        sys.exit(10)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        # pylint: disable-next=line-too-long
        description='A commandline tool that chooses an optimal set of polling locations from a set of potential locations.',
        epilog='''
Examples:
    To run all configs in the db from the config_set York_County_SC_original_configs_log, parallel processing 4 at a time, and write log files out to the logs
    directory:

        python run.py model_run_db_cli -c4 -l York_County_SC_original_configs_log

    To run all configs run one at a time, extra logging printed to the console,
    and write log files out to the logs directory:

        python run.py model_run_db_cli -vv -l York_County_SC_original_configs_log

    To run only the config York_County_SC_year_2016 under the config set York_County_SC_original_configs_log:

        python run.py model_run_db_cli -l York_County_SC_original_configs_log/York_County_SC_year_2016
        '''
    )
    # pylint: disable-next=line-too-long
    parser.add_argument(
        'configs',
        nargs='+',
        # pylint: disable-next=line-too-long
        help='One or more config sets and optionally config names. e.g. York_County_SC_original_configs_log/York_County_SC_year_2016',
    )
    parser.add_argument('-e', '--environment', type=str, help='The environment to use')
    parser.add_argument(
        '-c',
        '--concurrent',
        default=DEFAULT_MULTI_PROCESS_CONCURRENT,
        type=int,
        help='How many concurrent optimization processes to run at the same time.  ' +
            'Be mindful of ram availability - full runs can use in excess of 40 GB' +
            ' for each concurrent process.')
    parser.add_argument('-v', '--verbose', action='count', default=0, help='Print extra logging.')
    parser.add_argument(
        '-L',
        '--logdir',
        type=str,
        default=DEFAULT_LOG_DIR,
        help='The directory to output log files to',
    )
    parser.add_argument(
        '-o',
        '--outtype',
        choices=[OUT_TYPE_DB, OUT_TYPE_CSV],
        default = OUT_TYPE_DB,
        # pylint: disable-next=line-too-long
        help = f'Output location, one of "{OUT_TYPE_DB}" (database) or "{OUT_TYPE_CSV}" (local CSV)',
    )
    parser.add_argument(
        '--allow-uncommitted',
        action='store_true',
        help='For scratch databases only. Write to the database even if files in python/ have uncommitted ' +
            'changes, and mark the recorded commit hash with "-uncommitted".',
    )

    main(parser.parse_args())
