''' Utilities to import csv files into the database.'''

import os
import re

from dataclasses import dataclass
from typing import Dict, Optional, List

import numpy as np
import pandas as pd
import sqlalchemy
from google.api_core.exceptions import NotFound
from google.cloud.bigquery import SchemaField
from sqlalchemy import inspect

# Must load python.solver before the models below.
# Else, importing the package fails with a circular import
# (models -> solver -> query -> models).
from python.solver.constants import UNKNOWN_MAP_SOURCE_DATE
from python.utils.environments import Environment
from python import utils

from . import models
from . import query
from . import sqlalchemy_main

DB_INTEGER = 'INTEGER'
DB_FLOAT = 'FLOAT'
DB_BOOLEAN = 'BOOLEAN'
DB_STRING = 'STRING'
DB_DATETIME = 'DATETIME'

# The type names that BigQuery reports for the columns of a table.
BIGQUERY_TYPE_BY_MODEL_TYPE = {
    sqlalchemy.String: DB_STRING,
    sqlalchemy.Integer: DB_INTEGER,
    sqlalchemy.Float: DB_FLOAT,
    sqlalchemy.Boolean: DB_BOOLEAN,
    sqlalchemy.DateTime: DB_DATETIME,
}

DB_REQUIRED_MODE = 'REQUIRED'

# The tables that a model run writes to after the solve.
RUN_MODELS = (
    models.ModelRun,
    models.Result,
    models.EDES,
    models.PrecintDistance,
    models.ResidenceDistance,
)

# What a user gives to --map-source-date for driving distances whose map is not known.
NO_MAP_DATE = 'none'


def choose_map_source_date(location: str, found_dates: List[str], wanted: str | None) -> str:
    '''Return the map date to import for a location. With more than one map, the user must choose.

    Args:
        location: The location to import.
        found_dates: The map dates (YYYYMMDD) that exist, with UNKNOWN_MAP_SOURCE_DATE for an unknown map.
        wanted: The value of --map-source-date, or None if it was not given.

    Returns:
        One of found_dates.

    Raises:
        ValueError: If the wanted date does not exist, or if none was given and there is not exactly one.
    '''
    dates_by_name = {NO_MAP_DATE if date == UNKNOWN_MAP_SOURCE_DATE else date: date for date in found_dates}
    if wanted is None and len(dates_by_name) == 1:
        return found_dates[0]
    if wanted in dates_by_name:
        return dates_by_name[wanted]

    if wanted:
        problem = f'no driving distances for map date {wanted}'
    elif dates_by_name:
        problem = 'driving distances from more than one map'
    else:
        problem = 'no driving distances'
    listed_dates = ', '.join(dates_by_name) or 'nothing'
    raise ValueError(
        f'{location} has {problem}. Map dates found: {listed_dates}. '
        f'Give one of them with --map-source-date. "{NO_MAP_DATE}" means that the map is not known.'
    )

@dataclass
class ImportResult:
    ''' A simple class to report results on imports and if there were any problems '''
    config_set: str
    config_name: str
    table_name: str
    success: bool
    source_file: str
    rows_written: int
    exception: Optional[Exception]
    timestamp: str = None

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = utils.current_time_utc()


def bigquery_bluk_insert_dataframe(environment: Environment, table_name, df: pd.DataFrame, log: bool = False) -> int:
    '''
    Uploads a dataframe into a bigquery table in bulk using the bigquery client library.
    This function does not use sessions.
    '''
    client = query.bigquery_client(environment)
    destination = f'{environment.dataset}.{table_name}'

    job = client.load_table_from_dataframe(
        df,
        destination
    )

    job.result()
    if log:
        print(f'Wrote {job.output_rows} rows to table {destination}')
    return job.output_rows




def build_model_column_types(model_class: sqlalchemy_main.ModelBaseType) -> Dict[str, str]:
    '''
    Builds a dictionary of column names and their types for the given model class.
    This is used to set the dtypes for reading in the csv file.
    '''

    column_types = {}
    inspector = inspect(model_class)
    for column in inspector.columns:
        if isinstance(column.type, sqlalchemy.String):
            column_types[column.name] = str
        elif isinstance(column.type, sqlalchemy.Integer):
            column_types[column.name] = np.int32
        elif isinstance(column.type, sqlalchemy.Float):
            column_types[column.name] = np.float64
        elif isinstance(column.type, sqlalchemy.DateTime):
            column_types[column.name] = str
        else:
            column_types[column.name] = str

    return column_types


def load_model_csv(
    model_class: 'sqlalchemy_main.ModelBaseType',
    column_renames: Dict[str, str],
    csv_path: str,
) -> pd.DataFrame:
    '''
    Loads a CSV file into a DataFrame and converts column types based on a SQLAlchemy model.

    Reads the CSV without enforcing types so that raw values are available for validation.
    Each column is then matched to its model counterpart (honoring column_renames) and
    converted with the appropriate typed converter. Three checks run per column:

    1. Non-nullable numeric columns are checked for nulls before conversion.
    2. Empty cells in non-nullable string columns are normalized to '' before conversion.
    3. Type conversion errors are caught and re-raised with the exact CSV line number,
       column name, and failing value to simplify debugging malformed source files.

    Args:
        model_class: SQLAlchemy model whose column definitions drive type conversion
            and nullability checks.
        column_renames: Mapping of model column names to CSV column names. Used here
            in reverse to resolve a CSV column back to its model column for type lookup.
            The actual rename is applied later in csv_to_bigquery.
        csv_path: Path to the CSV file to load.

    Returns:
        A DataFrame with columns converted to the types defined by model_class.

    Raises:
        ValueError: If a non-nullable numeric column contains a null, or if a value
            cannot be converted to its expected type.
    '''
    model_column_types = build_model_column_types(model_class)

    # Reverse the rename map so we can look up the model column for a given CSV column
    reversed_column_renames = {value: key for key, value in column_renames.items()}

    inspector = inspect(model_class)
    nullable_columns = {col.name for col in inspector.columns if col.nullable}

    # Load without enforcing types so we can validate raw values before conversion
    df = pd.read_csv(
        csv_path,
        low_memory=False,
        na_filter=True,
        keep_default_na=True,
    )

    for csv_column in df.columns:
        model_column = reversed_column_renames.get(csv_column) or csv_column
        column_type = model_column_types.get(model_column)

        if column_type is not None:
            if column_type == np.float64:
                converter = utils.csv_float_converter
                expected_type = 'float64'
            elif column_type == np.int32:
                converter = utils.csv_int_converter
                expected_type = 'int32'
            else:
                converter = utils.csv_str_converter
                expected_type = 'string'

            # Reject nulls in non-nullable numeric columns before attempting conversion
            if column_type in (np.float64, np.int32):
                null_mask = df[csv_column].isnull()
                if null_mask.any() and model_column not in nullable_columns:
                    first_null_idx = null_mask.idxmax()
                    # +2 accounts for 0-based index and the CSV header row
                    line_number = first_null_idx + 2

                    raise ValueError(
                        f'Unexpected null value in CSV import.\n'
                        f'Column: \'{csv_column}\'\n'
                        f'Line: {line_number}\n'
                        f'Expected Type: {expected_type}'
                    )

            # Normalize empty cells in non-nullable string columns to ''. That matches the
            # established convention in production for empty required strings (e.g. the
            # blank addresses on centroid rows). It has to happen here, where column
            # nullability is known: pandas reads an empty cell as NaN, csv_str_converter's
            # emptiness check misses it because bool(NaN) is True, and set_column_types'
            # astype(str) then renders it as the literal string 'nan'. Nullable string
            # columns are deliberately left alone -- what an empty value means there is a
            # per-column question nobody currently hits, so no blanket rule is imposed.
            elif model_column not in nullable_columns:
                df[csv_column] = df[csv_column].fillna('')

            try:
                df[csv_column] = df[csv_column].apply(converter)

            # pylint: disable-next=broad-exception-caught
            except Exception:
                # Conversion failed; re-iterate to pinpoint the exact failing row
                for idx, val in df[csv_column].items():
                    try:
                        converter(val)
                    except Exception as inner_e:
                        line_number = idx + 2

                        raise ValueError(
                            f'Type mismatch in CSV import.\n'
                            f'Column: \'{csv_column}\'\n'
                            f'Line: {line_number}\n'
                            f'Expected Type: {expected_type}\n'
                            f'Failed Value: \'{val}\'\n'
                            f'Original Error: {inner_e}'
                        ) from None

    return df


def set_column_types(df: pd.DataFrame, model_class: sqlalchemy) -> pd.DataFrame:
    '''
    Sets the dtypes for the given dataframe based on the model class.
    This is used to set the dtypes for reading in the csv file.
    '''

    inspector = inspect(model_class)
    string_columns = [
        column.name
        for column in inspector.columns
        if isinstance(column.type, sqlalchemy.String) and column.name in df.columns
    ]

    double_columns = [
        column.name
        for column in inspector.columns
        if isinstance(column.type, sqlalchemy.Double) and column.name in df.columns
    ]

    float_columns = [
        column.name
        for column in inspector.columns
        if isinstance(column.type, sqlalchemy.Float) and column.name in df.columns
    ]

    # Force convert all df columns types to match what is expected in the SQLAlchemy model
    # This is important since columns such as orig_id that get loaded as an int by pd.read_csv.
    df[string_columns] = df[string_columns].astype(str)
    df[double_columns] = df[double_columns].astype(float)
    df[float_columns] = df[float_columns].astype(float)

    return df

def csv_to_bigquery(
    environment: Environment,
    config_set: str,
    config_name: str,
    model_class: sqlalchemy_main.ModelBaseType,
    ignore_columns: List[str],
    column_renames: Dict[str, str],
    add_columns: Dict[str, str],
    csv_path: str = None,
    df: pd.DataFrame = None,
    log: bool = False,
):
    '''
    Loads in a csv file or DataFrame, alterns columns as needed, and builk uploads the values to bigquery.
    Note: this is done as a bulk upload since SQLAlchemy inserts are not performant enough to do it via
    models or raw queries.
    '''

    # Build a dictionary of column renames to reverse the column renames
    # This is used to set types for csv reading


    try:
        table_name = model_class.__tablename__

        if log:
            print('--')
            print(f'Importing into table `{table_name}` from {csv_path}')

        # IF a dataframe is not already provided, load from the csv_path param
        if df is None:
            # We are intentionally not using the pd.read_csv dtype here since we want to use our
            # own validations to generate more info instead of depending on pandas ability to cast
            # from float to int, etc.
            df = load_model_csv(model_class, column_renames, csv_path)
        else:
            csv_path = '[From DataFrame]'

        source_column_names = df.columns.tolist()

        # Delete columns as needed to match the model
        for source_column_name in source_column_names:
            if source_column_name in ignore_columns:
                del df[source_column_name]

        if column_renames:
            df = df.rename(columns=column_renames)

        df = set_column_types(df, model_class)

        # Add any additional columns needed from the add_columns paramater
        for new_column, value in add_columns.items():
            df[new_column] = value

        # Delete any unamed columns
        mask = ~df.columns.astype(str).str.startswith('Unnamed', na=False)
        df = df.loc[:, mask]


        # Throw an error if there are any values in the df that do not meet expected types
        validate_csv_columns(model_class, df)

        # Upload the data to bigquery in builk
        rows_written = bigquery_bluk_insert_dataframe(environment, table_name, df)

        return ImportResult(
            config_set=config_set,
            config_name=config_name,
            table_name=table_name,
            success=True,
            source_file=csv_path,
            rows_written=rows_written,
            exception=None,
        )
    # pylint: disable-next=broad-exception-caught
    except Exception as e:
        print(f'Error importing {csv_path} into table {table_name} for config {config_set} - {config_name}')
        print(f'Exception: {e}')
        result = ImportResult(
            config_set=config_set,
            config_name=config_name,
            table_name=table_name,
            success=False,
            source_file=csv_path,
            rows_written=0,
            exception=e,
        )
        print(f'Import failed:\n{e}')
        return result

def import_edes(
    environment: Environment,
    config_set: str,
    config_name: str,
    model_run_id: str,
    csv_path: str = None,
    df: pd.DataFrame = None,
    log: bool = False,
) -> ImportResult:
    ''' Imports an existing EDEs csv into the database for a given mode_run_id. '''

    column_renames = {}
    ignore_columns = ['V1']
    add_columns = { 'model_run_id': model_run_id }

    return csv_to_bigquery(
        environment=environment,
        config_set=config_set,
        config_name=config_name,
        model_class=models.EDES,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        df=df,
        log=log,
    )

def import_precinct_distances(
    environment: Environment,
    config_set: str,
    config_name: str,
    model_run_id: str,
    csv_path: str = None,
    df: pd.DataFrame = None,
    log: bool = False,
) -> ImportResult:
    ''' Imports an existing precinct distances csv into the database for a given mode_run_id. '''

    column_renames = {}
    ignore_columns = ['V1']
    add_columns = { 'model_run_id': model_run_id }

    return csv_to_bigquery(
        environment=environment,
        config_set=config_set,
        config_name=config_name,
        model_class=models.PrecintDistance,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        df=df,
        log=log,
    )

def import_residence_distances(
    environment: Environment,
    config_set: str,
    config_name: str,
    model_run_id: str,
    csv_path: str = None,
    df: pd.DataFrame = None,
    log: bool = False,
) -> ImportResult:
    ''' Imports an existing residence distances csv into the database for a given mode_run_id. '''

    column_renames = {}
    ignore_columns = ['V1']
    add_columns = { 'model_run_id': model_run_id }

    return csv_to_bigquery(
        environment=environment,
        config_set=config_set,
        config_name=config_name,
        model_class=models.ResidenceDistance,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        df=df,
        log=log,
    )

def import_results(
    environment: Environment,
    config_set: str,
    config_name: str,
    model_run_id: str,
    csv_path: str = None,
    df: pd.DataFrame = None,
    log: bool = False,
) -> ImportResult:
    ''' Imports an existing precinct distances csv into the database for a given mode_run_id. '''

    column_renames = {
        #'non-hispanic': 'non_hispanic',
        #'Weighted_dist': 'weighted_dist',
        #'KP_factor': 'kp_factor',
    }
    ignore_columns = ['V1']
    add_columns = { 'model_run_id': model_run_id }
    if df is not None: #if csv path given, then df should be null. when reading from csv, there is no index.
        df.reset_index(drop=True, inplace=True)

    return csv_to_bigquery(
        environment=environment,
        config_set=config_set,
        config_name=config_name,
        model_class=models.Result,
        ignore_columns=ignore_columns,
        column_renames=column_renames,
        add_columns=add_columns,
        csv_path=csv_path,
        df=df,
        log=log,
    )


def print_all_import_results(import_results_list: List[ImportResult], output_path: str=None):
    ''' Prints to the screen a summary of all import results. '''

    data = {
        'timestamp': [ r.timestamp for r in import_results_list ],
        'config_set': [ r.config_set for r in import_results_list ],
        'config_name': [ r.config_name for r in import_results_list ],
        'success': [ r.success for  r in import_results_list ],
        'table_name': [ r.table_name for r in import_results_list ],
        'source_file': [ r.source_file for r in import_results_list ],
        'rows_written': [ r.rows_written for  r in import_results_list ],
        'error': [ str(r.exception or '') for  r in import_results_list ],
    }

    df = pd.DataFrame(data)
    if output_path:
        # Write to a file

        if os.path.exists(output_path):
            mode = 'a'
            header = False
        else:
            mode = 'w'
            header = True
        df.to_csv(output_path, mode=mode, header=header, index=False)
    else:
        # Write to the screen
        print(df.to_csv(index=False))


def validate_csv_columns(model_class: sqlalchemy_main.ModelBaseType, df: pd.DataFrame, log: bool = False):
    '''
    Raises an error if the value loaded from the df does not match what is expected in the model
    schema.
    '''
    inspector = inspect(model_class)
    column_type_map: dict[str, str] = {}
    for column in inspector.columns:
        column_type_map[column.name] = str(column.type)

    if log:
        print(f'validate_csv_columns df:\n{df}')
    # 1-index and adjust for header
    row_num = 2
    for _, row in df.iterrows():
        # The row number of the source csv file
        row_num += 1

        for expected_name, expected_type in column_type_map.items():
            if expected_name == 'id':
                continue
            val = row.get(expected_name)
            # print(f'row_num: {row_num}, val: {val}, expected_type: {expected_type}')
            if val is None or (val is pd.NA):
                continue

            if str(expected_type) == DB_FLOAT:
                if val and not utils.is_float(val):
                    raise ValueError(
                        # pylint: disable-next=line-too-long
                        f'Unexpected column `{expected_name}` type {expected_type} with value of "{val}" on row num {row_num}'
                    )
            elif expected_type == DB_INTEGER:
                if val and not utils.is_int(val):
                    raise ValueError(
                        # pylint: disable-next=line-too-long
                        f'Unexpected column `{expected_name}` type {expected_type} with value of "{val}" on row num {row_num}'
                    )
            elif re.match(r'^VARCHAR.*', str(expected_type)):
                if val and not utils.is_str(val):
                    raise ValueError(
                        # pylint: disable-next=line-too-long
                        f'Unexpected column `{expected_name}` type {expected_type} with value of "{val}" on row num {row_num}'
                    )
            elif str(expected_type) == DB_BOOLEAN:
                if not utils.is_boolean(val):
                    raise ValueError(
                        # pylint: disable-next=line-too-long
                        f'Unexpected column `{expected_name}` type {expected_type} with value of "{val}" on row num {row_num}'
                    )
            else:
                raise ValueError(
                    # pylint: disable-next=line-too-long
                    f'Unknown value type for column `{expected_name}` type {expected_type} with value of "{val}" on row num {row_num}'
                )


def _bigquery_type(column: sqlalchemy.Column) -> str:
    '''
    Returns the type name that BigQuery reports for a model column.

    Args:
        column: The model column.

    Returns:
        The BigQuery type name, for example STRING.

    Raises:
        ValueError: If BIGQUERY_TYPE_BY_MODEL_TYPE does not have the type of the column.
    '''
    for model_type, bigquery_type in BIGQUERY_TYPE_BY_MODEL_TYPE.items():
        if isinstance(column.type, model_type):
            return bigquery_type
    raise ValueError(
        f'No BigQuery type is known for column `{column.name}` type {column.type}. '
        'Add the type to BIGQUERY_TYPE_BY_MODEL_TYPE.'
    )


def find_table_problems(model_class: sqlalchemy_main.ModelBaseType, table_fields: List[SchemaField]) -> List[str]:
    '''
    Finds the differences between a table and its model that make an upload fail.

    An extra column is a problem only if it is required and has no default value, because
    BigQuery accepts an upload that leaves out any other column.

    Args:
        model_class: The model that the code uses to write to the table.
        table_fields: The columns that the table has in BigQuery.

    Returns:
        One sentence for each problem. Empty if an upload can work.

    Raises:
        ValueError: If a model column has a type with no known BigQuery type.
    '''
    table_name = model_class.__tablename__
    inspector = inspect(model_class)
    model_column_names = {column.name for column in inspector.columns}
    fields_by_name = {field.name: field for field in table_fields}

    problems: List[str] = []
    for column in inspector.columns:
        expected_type = _bigquery_type(column)
        field = fields_by_name.get(column.name)
        if field is None:
            problems.append(f'Table `{table_name}`: column `{column.name}` ({expected_type}) is missing.')
        elif field.field_type != expected_type:
            problems.append(
                f'Table `{table_name}`: column `{column.name}` is {field.field_type}, '
                f'but the code writes {expected_type}.'
            )

    for field in table_fields:
        is_extra = field.name not in model_column_names
        if is_extra and field.mode == DB_REQUIRED_MODE and field.default_value_expression is None:
            problems.append(
                f'Table `{table_name}`: column `{field.name}` is required, but the code does not write it.'
            )

    return problems


def find_run_table_problems(environment: Environment) -> List[str]:
    '''
    Finds the differences that make the upload of a model run fail.

    Args:
        environment: The database environment that the run writes to.

    Returns:
        One sentence for each problem in any table of RUN_MODELS. Empty if an upload can work.
    '''
    client = query.bigquery_client(environment)

    problems: List[str] = []
    for model_class in RUN_MODELS:
        table_name = model_class.__tablename__
        try:
            table = client.get_table(f'{environment.dataset}.{table_name}')
        except NotFound:
            problems.append(f'Table `{table_name}` is missing.')
            continue
        problems.extend(find_table_problems(model_class, table.schema))

    return problems
