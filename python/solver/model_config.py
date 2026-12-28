#######################################
#Created on 6 December 2023
#
#@author: Voting Rights Code
#######################################

''' Utils for configuring models '''
from typing import List, Literal
from dataclasses import dataclass, field, fields, MISSING
from datetime import datetime

import yaml

from .constants import (
    CONFIG_DB_ID, CONFIG_FILE_PATH, CONFIG_LOG_FILE_PATH,
    CONFIG_MAP_SOURCE_DATE, CONFIG_LOCATION_SOURCE, CONFIG_YEAR, CONFIG_BAD_TYPES, CONFIG_PENALIZED_SITES,
    DATA_SOURCE_CSV,
    CONFIG_DRIVING, CONFIG_METRIC, METRIC_HAVERSINE, METRIC_DRIVING_DISTANCE, METRIC_DRIVING_TIME,
    TIGER20_BG_CENTROID, UNKNOWN_MAP_SOURCE_DATE,
)
from python.utils.environments import Environment

MODEL_CONFIG_ARRAY_NAMES = [CONFIG_YEAR, CONFIG_BAD_TYPES, CONFIG_PENALIZED_SITES]
''' These PollingModelConfig variables are expected to be arrays, not None '''

NON_EMPTY_ARRAYS = [CONFIG_YEAR]
''' These PollingModelConfig variables are expected to be non-empty arrays. '''


ENVIRONMENT = 'environment'

IGNORE_ON_LOAD = [
    CONFIG_DB_ID, CONFIG_FILE_PATH,
    CONFIG_LOG_FILE_PATH, CONFIG_LOCATION_SOURCE,
    ENVIRONMENT,
]

def fill_config_defaults(config_values: dict, config_label: str) -> dict:
    '''Fill in the config fields that have a default and are missing or empty.

    An old config lacks the fields that were added after it. In a YAML file, such a
    field is missing. In a database row, its column is empty. Both ways to read a
    config use this function, so that both give the same config.

    The default of each field is the one that PollingModelConfig declares, except for
    metric. A missing metric follows driving: driving_distance when driving is true,
    because that is what driving meant before the metric field existed, otherwise
    haversine. An empty field that has no default stays None. For example, None in
    precincts_open means the number of existing polling places.

    A map_source_date without quotes in a YAML file is a number. It becomes text here, so that
    the config gets the same id with and without quotes.

    Args:
        config_values: Config field names and their values.
        config_label: Names the config in the message about a missing metric.

    Returns:
        A copy of config_values. A field that gets its PollingModelConfig default is
        left out, so that the class supplies the default.
    '''
    fields_with_default = {
        config_field.name
        for config_field in fields(PollingModelConfig)
        if config_field.default is not MISSING or config_field.default_factory is not MISSING
    }
    filled_values = {
        name: value
        for name, value in config_values.items()
        if value is not None or name not in fields_with_default
    }

    if CONFIG_METRIC not in filled_values and filled_values.get(CONFIG_DRIVING) is True:
        filled_values[CONFIG_METRIC] = METRIC_DRIVING_DISTANCE
        print(
            f'{config_label}: {CONFIG_METRIC} is not specified; using {METRIC_DRIVING_DISTANCE} '
            f'because {CONFIG_DRIVING} is true.'
        )

    if isinstance(filled_values.get(CONFIG_MAP_SOURCE_DATE), int):
        filled_values[CONFIG_MAP_SOURCE_DATE] = str(filled_values[CONFIG_MAP_SOURCE_DATE])

    return filled_values


def check_map_source_date(config_values: dict, config_label: str) -> None:
    '''Check that map_source_date is a real date, and that the config uses a map.

    Both ways to read a config use this check: a YAML file and a database row.

    Args:
        config_values: Config field names and their values, from fill_config_defaults.
        config_label: Names the config at the start of each error message.

    Raises:
        ValueError: When the date is not in the form YYYYMMDD, when it is the database label for
            an unknown map, or when driving is off.
    '''
    map_source_date = config_values.get(CONFIG_MAP_SOURCE_DATE)
    if map_source_date is None:
        return

    try:
        # strptime also accepts a month or a day of one digit, so compare the result with the value.
        is_valid = datetime.strptime(map_source_date, '%Y%m%d').strftime('%Y%m%d') == map_source_date
    except (TypeError, ValueError):
        is_valid = False
    if not is_valid:
        raise ValueError(
            f'{config_label} has {CONFIG_MAP_SOURCE_DATE}={map_source_date!r}; it must be a date in the form '
            "YYYYMMDD, for example '20260618', or empty for old distances whose map is not known."
        )
    if map_source_date == UNKNOWN_MAP_SOURCE_DATE:
        raise ValueError(
            f'{config_label} has {CONFIG_MAP_SOURCE_DATE}={map_source_date!r}. That is the database label for '
            f'an unknown map, and not the date of a map. Leave {CONFIG_MAP_SOURCE_DATE} empty to use these distances.'
        )

    if not config_values.get(CONFIG_DRIVING, False):
        raise ValueError(
            f'{config_label} has {CONFIG_MAP_SOURCE_DATE}={map_source_date!r}, but {CONFIG_DRIVING} is false. '
            'Only driving distances come from a map.'
        )


def check_driving_and_metric(config_values: dict, config_label: str) -> None:
    '''Check that driving and metric are valid, and that the config agrees with them.

    Both ways to read a config use this check: a YAML file and a database row.
    haversine needs driving off. driving_distance and driving_time need driving on.
    A missing driving counts as False, and a missing metric counts as haversine.
    When driving is on, bad_types must have bg_centroid, because the driving-distance
    generator does not route block-group centroids.

    Args:
        config_values: Config field names and their values, from fill_config_defaults.
        config_label: Names the config at the start of each error message.

    Raises:
        ValueError: When a value is not valid, when driving and metric do not agree, or
            when a driving config allows block-group centroids.
    '''
    metric_value = config_values.get(CONFIG_METRIC, METRIC_HAVERSINE)
    valid_metrics = (METRIC_HAVERSINE, METRIC_DRIVING_DISTANCE, METRIC_DRIVING_TIME)
    if metric_value not in valid_metrics:
        raise ValueError(f'{config_label} must specify {CONFIG_METRIC} as one of {valid_metrics}.')

    driving_enabled = config_values.get(CONFIG_DRIVING, False)
    if not isinstance(driving_enabled, bool):
        raise ValueError(
            f'{config_label} has {CONFIG_DRIVING}={driving_enabled!r}; it must be true or false.'
        )

    metric_needs_driving = metric_value in (METRIC_DRIVING_DISTANCE, METRIC_DRIVING_TIME)
    if metric_needs_driving != driving_enabled:
        raise ValueError(
            f'{config_label} has inconsistent driving/{CONFIG_METRIC}: '
            f'driving={driving_enabled} but {CONFIG_METRIC}={metric_value!r}. '
            f'Use {METRIC_HAVERSINE!r} with driving: False, or '
            f'{METRIC_DRIVING_DISTANCE!r}/{METRIC_DRIVING_TIME!r} with driving: True.'
        )

    if driving_enabled and TIGER20_BG_CENTROID not in (config_values.get(CONFIG_BAD_TYPES) or []):
        raise ValueError(
            f'{config_label} has {CONFIG_DRIVING}=True, so {CONFIG_BAD_TYPES} must include '
            f'{TIGER20_BG_CENTROID!r}: the driving-distance generator does not route block-group centroids.'
        )


@dataclass
class PollingModelConfig:
    '''
    A simple config class to run models

    Deprecation Note: This class is being replaced by the SqlAlchemy model version ModelConfig
    '''

    config_name: str
    '''Unique name of config. Will fall back to name of file if none is supplied'''
    config_set: str
    '''Set of related configs that this config belongs to'''
    location: str
    '''Name of the county or city of interest'''
    year: List[str]
    '''list of years to be studied'''
    bad_types: List[str]
    '''list of location types not to be considered in this model'''
    beta: float
    '''level of inequality aversion: [-10,0], where 0 indicates indifference, and thus uses the
    mean. -2 is a good number '''
    time_limit: int
    '''How long the solver should try to find a solution'''
    limits_gap: float
    '''The acceptable optimality gap for the solver'''
    census_year: str
    ''' The census year to use. '''

    precincts_open: int
    '''The total number of precincts to be used this year. If no
    user input is given, this is calculated to be the number of
    polling places identified in the data.'''
    maxpctnew: float
    '''The percent on new polling places (not already defined as a
    polling location) permitted in the data. '''
    minpctold: float
    '''The minimun number of polling places (those already defined as a
    polling location) permitted in the data. '''
    max_min_mult: float
    '''A multiplicative factor for the min_max distance caluclated
    from the data. Should be >= 2. '''
    capacity: float
    '''A multiplicative factor for calculating the capacity constraint. Should be >= 1.
    Note, if this is not paired with fixed_capacity_site_number, then the capacity
    changes as a function of number of precincts.'''

    fixed_capacity_site_number: int
    '''If default number of open precincts if one wants to hold the number
    of people that can go to a location constant (as opposed to a function of the number of locations) '''

    penalized_sites: List[str] = field(default_factory=list)
    '''A list of locations for which the preference is to only place a polling location there
    if absolutely necessary for coverage, e.g. fire stations.'''

    driving: bool = False
    ''' Driving distances used if True and distance file exists in correct location '''

    log_distance: bool = False
    ''' Log of the distance (driving or haversine) computed and used in optimization if True '''

    metric: str = METRIC_HAVERSINE
    ''' Which travel metric to optimize on: 'haversine' (straight-line meters),
    'driving_distance' (road meters) or 'driving_time' (road seconds). When a
    config does not give it, fill_config_defaults sets it from `driving`.
    check_driving_and_metric checks that the two agree.'''

    map_source_date: str = None
    ''' For driving configs, the date (YYYYMMDD) of the map that the distances must come from. The run
    stops if there are no distances from that map. None means old distances whose map is not known. '''

    config_file_path: str = None
    ''' The path to the file that defines this config.  '''

    log_file_path: str = None
    ''' If specified, the location of the file to write logs to '''

    db_id: str = None
    ''' Id if this PollingModelConfig initially came from the db '''

    data_source: Literal['csv', 'db'] = DATA_SOURCE_CSV
    ''' Where to retrieve the location data from, either a CSV file or the database. '''

    environment: Environment = None
    ''' Environment configs, specifically on which bigquery project and dataset
        to use when connectingt to the database. '''

    def __post_init__(self):
        self.varnames = list(vars(self).keys()) # Not sure if this will work, let's see

    @classmethod
    def load_config(cls, config_yaml_path: str) -> 'PollingModelConfig':
        ''' Return an instance of RunConfig from a yaml file '''

        allowed_fields = set([f.name for f in fields(cls)]) - set(IGNORE_ON_LOAD)
        required_fields = set([
            f.name
            for f in fields(cls)
            if f.default is MISSING and f.default_factory is MISSING
        ]) - set(IGNORE_ON_LOAD)

        with open(config_yaml_path, 'r', encoding='utf-8') as yaml_file:
            # use safe_load instead load
            config = yaml.safe_load(yaml_file)

            print(f'Config: {config_yaml_path}')
            # print(json.dumps(config, indent=4))

            # Confirm that all fields were loaded from the config file
            missing_fields: list[str] =[]
            for required_field in required_fields:
                if required_field not in config:
                    missing_fields.append(required_field)
            if len(missing_fields) > 0:
                raise ValueError(f'Config file {config_yaml_path} is missing the following fields: {missing_fields}.')

            unknown_fields: list[str] =[]
            for key, value in config.items():
                if key not in allowed_fields:
                    unknown_fields.append(key)
            if len(unknown_fields) > 0:
                raise ValueError(f'Config file {config_yaml_path} contains unknown fields: {unknown_fields}.')

            for key in NON_EMPTY_ARRAYS:
                array_value = config.get(key)
                if not isinstance(array_value, list) or len(array_value) == 0:
                    # pylint: disable-next=line-too-long
                    raise ValueError(f'Config file {config_yaml_path} must specify at least one value for array field {key}.')

            config_label = f'Config file {config_yaml_path}'
            config = fill_config_defaults(config, config_label)
            check_driving_and_metric(config, config_label)
            check_map_source_date(config, config_label)

            result = PollingModelConfig(**config)

            # Ensure that any None values found in arrays are set as an empty array instead
            for array_value_name in MODEL_CONFIG_ARRAY_NAMES:
                value = getattr(result, array_value_name)
                if value is None:
                    setattr(result, array_value_name, [])

            result.config_file_path = config_yaml_path
            if not result.config_name:
                raise ValueError(f'config_name not specified in {config_yaml_path}.')
            if not result.config_set:
                raise ValueError(f'config_set not specified in {config_yaml_path}.')

            return result
