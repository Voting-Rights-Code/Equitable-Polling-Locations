'''Unit tests for the parts of python/database/query.py that need no database connection.'''
from unittest.mock import MagicMock

import pytest

from python.database.models import ModelConfig
from python.database.query import Query


def _polling_model_config_from_row(**column_values):
    '''Convert a model_configs row with the given values.

    bad_types is bg_centroid unless given, as driving needs it. Every other column is empty.
    '''
    column_values = {'bad_types': ['bg_centroid'], **column_values}
    row = ModelConfig(id='row_id', config_set='test_set', config_name='test_config', **column_values)
    return Query(MagicMock()).create_polling_model_config(row)


@pytest.mark.parametrize('driving, expected_metric', [
    (True, 'driving_distance'),
    (False, 'haversine'),
    (None, 'haversine'),
])
def test_empty_metric_is_filled_from_driving(driving, expected_metric):
    '''A row with no metric gets the metric that matches its driving value.'''
    config = _polling_model_config_from_row(driving=driving, metric=None)
    assert config.metric == expected_metric


def test_stored_metric_is_kept():
    '''A row that has a metric keeps it.'''
    config = _polling_model_config_from_row(driving=True, metric='driving_time')
    assert config.metric == 'driving_time'


def test_empty_columns_get_the_field_default():
    '''An empty column whose config field has a default gets that default.'''
    config = _polling_model_config_from_row()
    assert config.driving is False
    assert config.log_distance is False
    assert config.penalized_sites == []


def test_empty_column_with_no_field_default_stays_none():
    '''An empty column whose config field has no default stays None.'''
    config = _polling_model_config_from_row()
    assert config.fixed_capacity_site_number is None


@pytest.mark.parametrize('driving, metric, expected_message', [
    (False, 'minutes', 'must specify metric as one of'),
    (True, 'haversine', 'inconsistent driving/metric'),
    (False, 'driving_time', 'inconsistent driving/metric'),
])
def test_invalid_metric_in_a_row_fails_and_names_the_config(driving, metric, expected_message):
    '''A row gets the same metric checks as a YAML file, and the error names the row's config.'''
    with pytest.raises(ValueError, match=f'test_set/test_config.*{expected_message}'):
        _polling_model_config_from_row(driving=driving, metric=metric)


@pytest.mark.parametrize('bad_types', [None, [], ['Elec Day School - Potential']])
def test_driving_row_that_allows_centroids_fails(bad_types):
    '''A row with driving true fails when bad_types does not have bg_centroid.'''
    with pytest.raises(ValueError, match='test_set/test_config.*bad_types must include'):
        _polling_model_config_from_row(driving=True, metric='driving_time', bad_types=bad_types)
