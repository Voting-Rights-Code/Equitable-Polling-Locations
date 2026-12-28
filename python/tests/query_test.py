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


def test_find_distance_data_sets_returns_every_match_newest_first(monkeypatch):
    '''Only sets that match on all four values are returned, and the newest is first.

    The data is made up, in a local SQLite table, because no fixture holds distance_data_sets rows.
    The test cannot catch a query that SQLite accepts and BigQuery refuses.
    '''
    wanted = {'census_year': '2020', 'location': 'testing', 'log_distance': False, 'driving': True}
    rows = {
        'older': {}, 'newer': {}, 'other_year': {'census_year': '2010'}, 'other_location': {'location': 'elsewhere'},
        'log': {'log_distance': True}, 'straight_line': {'driving': False},
    }
    engine = create_engine('sqlite://')
    with Session(engine) as session:
        column_names = ', '.join(column.name for column in DistanceDataSet.__table__.columns)
        session.execute(text(f'CREATE TABLE distance_data_sets ({column_names})'))
        session.add_all([
            DistanceDataSet(
                id=set_id, potential_locations_set_id='locations', created_at=datetime(2026, 1, day),
                **(wanted | changes),
            )
            for day, (set_id, changes) in enumerate(rows.items(), start=1)
        ])
        session.commit()
        query = Query(MagicMock())
        monkeypatch.setattr(query, 'get_session', lambda: session)

        found = query.find_distance_data_sets(**wanted)

        assert [distance_data_set.id for distance_data_set in found] == ['newer', 'older']
    engine.dispose()


def test_get_map_source_date_returns_the_date_of_the_set(monkeypatch):
    '''The date comes from the set with the given id.

    The data is made up, in a local SQLite table, because no fixture holds driving_distance_sets rows.
    '''
    engine = create_engine('sqlite://')
    DrivingDistancesSet.__table__.create(engine)
    with Session(engine) as session:
        session.add_all([
            DrivingDistancesSet(id=set_id, census_year='2020', map_source_date=map_date, location='testing')
            for set_id, map_date in [('old', '20250101'), ('new', '20260618')]
        ])
        session.commit()
        query = Query(MagicMock())
        monkeypatch.setattr(query, 'get_session', lambda: session)

        assert query.get_map_source_date('old') == '20250101'
    engine.dispose()
