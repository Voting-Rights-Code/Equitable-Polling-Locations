'''Unit tests for the parts of python/database/query.py that need no BigQuery connection.'''
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from python.database.models import DistanceDataSet, DrivingDistancesSet, ModelConfig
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


@pytest.fixture(name='distance_query')
def fixture_distance_query(monkeypatch):
    '''A Query on local SQLite tables of distance data sets. Each id says what the set is.

    The data is made up, because no fixture holds these rows. The tests cannot catch a query
    that SQLite accepts and BigQuery refuses.
    '''
    wanted = {'census_year': '2020', 'location': 'testing', 'log_distance': False, 'driving': True}
    driving_dates = {'unknown': '20250101', 'map_a': '20250601', 'map_b': '20260618'}
    rows = {
        'unknown_older': {}, 'unknown_newer': {},
        'map_a': {'driving_distance_set_id': 'map_a'}, 'map_b': {'driving_distance_set_id': 'map_b'},
        'other_year': {'census_year': '2010'}, 'other_location': {'location': 'elsewhere'},
        'log': {'log_distance': True}, 'straight_line': {'driving': False, 'driving_distance_set_id': None},
    }
    engine = create_engine('sqlite://')
    DrivingDistancesSet.__table__.create(engine)
    with Session(engine) as session:
        column_names = ', '.join(column.name for column in DistanceDataSet.__table__.columns)
        session.execute(text(f'CREATE TABLE distance_data_sets ({column_names})'))
        session.add_all([
            DrivingDistancesSet(id=set_id, census_year='2020', map_source_date=map_date, location='testing')
            for set_id, map_date in driving_dates.items()
        ])
        session.add_all([
            DistanceDataSet(
                id=set_id, potential_locations_set_id='locations', created_at=datetime(2026, 1, day),
                **(wanted | {'driving_distance_set_id': 'unknown'} | changes),
            )
            for day, (set_id, changes) in enumerate(rows.items(), start=1)
        ])
        session.commit()
        query = Query(MagicMock())
        monkeypatch.setattr(query, 'get_session', lambda: session)
        yield query
    engine.dispose()


@pytest.mark.parametrize('driving, map_source_date, expected_ids', [
    (True, None, ['unknown_newer', 'unknown_older']),
    (True, '20250601', ['map_a']),
    (True, '20260618', ['map_b']),
    (True, '20200101', []),
    (False, None, ['straight_line']),
])
def test_distance_data_sets_match_the_map_date_exactly(distance_query, driving, map_source_date, expected_ids):
    '''Sets match on every value, newest first. With no map date, only sets whose map is not known match.'''
    wanted = {
        'census_year': '2020', 'location': 'testing', 'log_distance': False, 'driving': driving,
        'map_source_date': map_source_date,
    }
    assert [found.id for found in distance_query.find_distance_data_sets(**wanted)] == expected_ids

    newest = distance_query.get_distance_data_set(**wanted)
    assert (newest.id if newest else None) == (expected_ids[0] if expected_ids else None)


def test_find_map_source_dates_lists_what_a_config_can_ask_for(distance_query):
    '''The label for an unknown map becomes None, because a config asks for it with an empty date.'''
    assert distance_query.find_map_source_dates('2020', 'testing', False) == [None, '20250601', '20260618']
    assert distance_query.find_map_source_dates('2020', 'testing', True) == [None]
    assert distance_query.find_map_source_dates('2000', 'testing', False) == []


def test_a_map_date_in_a_haversine_row_fails():
    '''A database config gets the same map date check as a YAML file.'''
    with pytest.raises(ValueError, match='map_source_date.*driving'):
        _polling_model_config_from_row(driving=False, map_source_date='20260618')


def test_the_map_date_is_part_of_the_config_id():
    '''Two configs that differ only in the map date are two configs.'''
    ids = {
        ModelConfig(config_set='set', config_name='name', map_source_date=map_date).generate_id()
        for map_date in (None, '20250601', '20260618')
    }
    assert len(ids) == 3


def test_find_driving_map_dates_lists_each_map_once(distance_query):
    '''The dates are the ones in the database, with the label for an unknown map. Other locations do not count.'''
    assert distance_query.find_driving_map_dates('2020', 'testing') == ['20250101', '20250601', '20260618']
    assert distance_query.find_driving_map_dates('2020', 'elsewhere') == []
