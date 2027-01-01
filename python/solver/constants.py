"""
Constants for solver
"""

UTF8 = 'utf-8'
''' Used for python file reads '''

DATA_SOURCE_DB = 'db'
DATA_SOURCE_CSV = 'csv'

EMPTY_STRING = ''
''' An empty string ( len(EMPTY_STRING) = 0 ). Used to clear out values in data frames. '''

# Pandas related constants
PD_SUM = 'sum'
PD_MEAN = 'mean'
PD_MAX = 'max'
PD_MIN = 'min'
PD_UNIQUE = 'unique'
PD_OUTER = 'outer'
PD_LEFT = 'left'
PD_CROSS = 'cross'
PD_DTYPE_STR = 'str'


# Model config related constants
CONFIG_YEAR = 'year'
CONFIG_BAD_TYPES = 'bad_types'
CONFIG_PENALIZED_SITES = 'penalized_sites'
CONFIG_DB_ID = 'db_id'
CONFIG_FILE_PATH = 'config_file_path'
CONFIG_LOG_FILE_PATH = 'log_file_path'
CONFIG_MAP_SOURCE_DATE = 'map_source_date'
CONFIG_LOCATION_SOURCE = 'data_source'
CONFIG_DRIVING = 'driving'
CONFIG_METRIC = 'metric'

METRIC_HAVERSINE = 'haversine'
METRIC_DRIVING_DISTANCE = 'driving_distance'
METRIC_DRIVING_TIME = 'driving_time'

# Potential locations data related constants
POT_LOC_LOCATION = 'Location'
POT_LOC_ADDRESS = 'Address'
POT_LOC_LOCATION_TYPE = 'Location type'
POT_LOC_LAT_LON = 'Lat, Lon'
POT_LOC_LATITUDE = 'Latitude'
POT_LOC_LONGITUDE = 'Longitude'

# Location data related column names
DISTANCE_ID_ORIG = 'id_orig'
DISTANCE_ID_DEST = 'id_dest'
DISTANCE_SOURCE = 'source'
DISTANCE_DISTANCE_M = 'distance_m'
DISTANCE_DURATION_S = 'duration_s'
DISTANCE_DISTANCE = 'distance'
DISTANCE_DISTANCE_TYPE = 'distance_type'
DISTANCE_ADDRESS = 'address'
DISTANCE_DEST_LAT = 'dest_lat'
DISTANCE_DEST_LON = 'dest_lon'
DISTANCE_ORIG_LAT = 'orig_lat'
DISTANCE_ORIG_LON = 'orig_lon'
DISTANCE_LOCATION_TYPE = 'location_type'
DISTANCE_HISPANIC = 'hispanic'
DISTANCE_NON_HISPANIC = 'non_hispanic'
DISTANCE_WHITE = 'white'
DISTANCE_BLACK = 'black'
DISTANCE_NATIVE = 'native'
DISTANCE_ASIAN = 'asian'
DISTANCE_PACIFIC_ISLANDER = 'pacific_islander'
DISTANCE_OTHER = 'other'
DISTANCE_MULTIPLE_RACES = 'multiple_races'
DISTANCE_TOTAL_POPULATION = 'population'
DISTANCE_WEIGHTED_DIST = 'weighted_dist'
DISTANCE_DISTANCE_SQUARED = 'distance_squared'
DISTANCE_DEST_TYPE = 'dest_type'

DISTANCE_SOURCE_HAVERSINE = 'haversine'
''' A source value: the data set's distances are computed with the haversine formula '''
DISTANCE_SOURCE_DRIVING = 'driving'
''' A source value: the data set's distances and durations come from a driving distance set '''
DISTANCE_SOURCE_LOG_WITH_SPACE = 'log '
''' A prefix for source and distance_type values when log_distance is on (e.g. "log haversine") '''

DISTANCE_TYPE_HAVERSINE_DISTANCE = 'haversine distance'
''' A distance_type value: distance holds haversine meters '''
DISTANCE_TYPE_DRIVING_DISTANCE = 'driving distance'
''' A distance_type value: distance holds driving meters '''
DISTANCE_TYPE_DRIVING_TIME = 'driving time'
''' A distance_type value: distance holds driving seconds '''

POT_LOC_LOCATION_TYPE_POTENTIAL_SUBSTR = 'Potential'
''' A flag in the field POTENTIAL_LOC_LOCATION_TYPE indicating a potential location '''
DISTANCE_LOCATION_TYPE_CENTROID_SUBSTR = 'centroid'
''' A flag in the field POTENTIAL_LOC_LOCATION_TYPE indicating a centroid '''
DISTANCE_DEST_TYPE_POLLING = 'polling'
DISTANCE_DEST_TYPE_POTENTIAL = 'potential'

# Census data related constants
CEN20_GEO_ID = 'GEO_ID'
CEN20_NAME = 'NAME'
CEN20_P3_TOTAL_POPULATION = 'P3_001N'
''' Total population '''
CEN20_P3_WHITE = 'P3_003N'
''' White alone '''
CEN20_P3_BLACK = 'P3_004N'
''' Black or African American alone '''
CEN20_P3_NATIVE = 'P3_005N'
''' American Indian or Alaska Native alone '''
CEN20_P3_ASIAN = 'P3_006N'
''' Asian alone '''
CEN20_P3_PACIFIC_ISLANDER = 'P3_007N'
''' Native Hawaiian and Other Pacific Islander alone '''
CEN20_P3_OTHER = 'P3_008N'
''' Some other race alone '''
CEN20_P3_MULTIPLE_RACES = 'P3_009N'
''' Two or More Races '''
CEN20_P4_TOTAL_POPULATION = 'P4_001N'
''' Total population '''
CEN20_P4_HISPANIC = 'P4_002N'
''' Total hispanic '''
CEN20_NON_HISPANIC = 'P4_003N'
''' Total non_hispanic '''

# Census Block related constants
TIGER20_GEOID_PREFIX = '1000000US'
TIGER20_GEOID20 = 'GEOID20'
TIGER20_INTPTLAT20 = 'INTPTLAT20'
TIGER20_INTPTLON20 = 'INTPTLON20'
TIGER20_BG_CENTROID = 'bg_centroid'
TIGER20_POP_DIFF = 'Pop_diff'


# Results related constants
RESULT_MATCHING = 'matching'
RESULT_DEMOGRAPHIC = 'demographic'
RESULT_DEMO_POP = 'demo_pop'
RESULT_DEMO_RES_OBJ_SUMMAND = 'demo_res_obj_summand'
RESULT_AVG_KP_WEIGHT = 'avg_kp_weight'
RESULT_Y_EDE = 'y_EDE'
RESULT_NEW_LOCATION = 'new_location'
RESULT_AVG_DIST = 'avg_dist'
RESULT_KP_FACTOR = 'kp_factor'

DOMAIN_WEIGHTED_DIST = 'weighted_dist'

# DB Column related constants
DB_LOCATION = 'location'
DB_ADDRESS = 'address'
DB_LOCATION_TYPE = 'location_type'
DB_LAT_LON = 'lat_lon'

# Solver related constants
SOLVER_MODEL2 = 'model2'
SOLVER_MODEL3 = 'model3'
SOLVER_PENALTY = 'penalty'

# This is the default map source date used for model runs until we implement a way to specify map source date in the
# model config.
# The database label for driving distances whose map is not known. It is not the date of a map.
UNKNOWN_MAP_SOURCE_DATE = '20250101'
