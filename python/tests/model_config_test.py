'''Tests for python/solver/model_config.py config loading and validation.'''
import datetime
import os

import pytest
import yaml

from python.solver.model_config import PollingModelConfig

_REPO_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
_BASE_DRIVING_YAML = os.path.join(
    _REPO_ROOT, 'datasets', 'configs', 'testing', 'testing_config_driving.yaml',
)

# yaml.safe_load returns one of these types, or bool. The driving check looks only
# at the type, so one value of each type covers every non-boolean driving value. None is not in
# the list, because an empty driving counts as missing.
_NON_BOOLEAN_YAML_VALUES = ['True', 1, 1.5, ['a'], {'a': 1}, datetime.date(2024, 1, 1), b'a']


def _write_config(tmp_path, overrides=None, drop=()):
    '''Load the canonical driving config, apply overrides/drops, write to tmp, return path.'''
    with open(_BASE_DRIVING_YAML, 'r', encoding='utf-8') as base_file:
        data = yaml.safe_load(base_file)
    for key in drop:
        data.pop(key, None)
    if overrides:
        data.update(overrides)
    config_path = tmp_path / 'config.yaml'
    with open(config_path, 'w', encoding='utf-8') as out_file:
        yaml.safe_dump(data, out_file)
    return str(config_path)


def test_metric_loads_driving_distance(tmp_path):
    config_path = _write_config(tmp_path, overrides={'driving': True, 'metric': 'driving_distance'})
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == 'driving_distance'


def test_metric_loads_haversine(tmp_path):
    config_path = _write_config(tmp_path, overrides={'driving': False, 'metric': 'haversine'})
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == 'haversine'


def test_canonical_driving_config_declares_driving_distance():
    config = PollingModelConfig.load_config(_BASE_DRIVING_YAML)
    assert config.metric == 'driving_distance'


def test_missing_metric_with_driving_false_loads_as_haversine(tmp_path):
    '''A config with driving: false and no metric loads with metric haversine.'''
    config_path = _write_config(tmp_path, overrides={'driving': False}, drop=('metric',))
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == 'haversine'


@pytest.mark.parametrize('driving_value', _NON_BOOLEAN_YAML_VALUES, ids=lambda value: type(value).__name__)
def test_driving_must_be_a_boolean(tmp_path, driving_value):
    '''A driving value of any type other than bool fails.'''
    config_path = _write_config(tmp_path, overrides={'driving': driving_value}, drop=('metric',))
    with pytest.raises(ValueError, match='must be true or false'):
        PollingModelConfig.load_config(config_path)


def test_missing_metric_with_driving_true_loads_as_driving_distance(tmp_path, capsys):
    '''A config with driving: true and no metric loads with metric driving_distance, and says so.'''
    config_path = _write_config(tmp_path, overrides={'driving': True}, drop=('metric',))
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == 'driving_distance'
    assert 'metric is not specified; using driving_distance' in capsys.readouterr().out


@pytest.mark.parametrize('driving, expected_metric', [(True, 'driving_distance'), (False, 'haversine')])
def test_empty_metric_loads_as_a_missing_metric(tmp_path, driving, expected_metric):
    '''A config with an empty metric gets the same metric as a config with no metric.'''
    config_path = _write_config(tmp_path, overrides={'driving': driving, 'metric': None})
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == expected_metric


@pytest.mark.parametrize('field_name, expected_default', [
    ('driving', False),
    ('log_distance', False),
    ('penalized_sites', []),
])
def test_empty_field_gets_its_default(tmp_path, field_name, expected_default):
    '''An empty field that has a default loads with that default.'''
    config_path = _write_config(tmp_path, overrides={field_name: None}, drop=('metric', 'driving'))
    config = PollingModelConfig.load_config(config_path)
    assert getattr(config, field_name) == expected_default


@pytest.mark.parametrize('field_name', ['precincts_open', 'fixed_capacity_site_number'])
def test_empty_field_with_no_default_stays_none(tmp_path, field_name):
    '''An empty field that has no default loads as None.'''
    config_path = _write_config(tmp_path, overrides={field_name: None})
    config = PollingModelConfig.load_config(config_path)
    assert getattr(config, field_name) is None


def test_metric_rejects_invalid_value(tmp_path):
    '''A metric value outside the allowed list fails.'''
    config_path = _write_config(tmp_path, overrides={'driving': False, 'metric': 'minutes'})
    with pytest.raises(ValueError, match='must specify'):
        PollingModelConfig.load_config(config_path)


def test_metric_haversine_requires_driving_false(tmp_path):
    config_path = _write_config(tmp_path, overrides={'driving': True, 'metric': 'haversine'})
    with pytest.raises(ValueError, match='inconsistent'):
        PollingModelConfig.load_config(config_path)


def test_metric_driving_distance_requires_driving_true(tmp_path):
    config_path = _write_config(tmp_path, overrides={'driving': False, 'metric': 'driving_distance'})
    with pytest.raises(ValueError, match='inconsistent'):
        PollingModelConfig.load_config(config_path)


def test_metric_accepts_driving_time(tmp_path):
    config_path = _write_config(tmp_path, overrides={'driving': True, 'metric': 'driving_time'})
    config = PollingModelConfig.load_config(config_path)
    assert config.metric == 'driving_time'


@pytest.mark.parametrize('metric', ['driving_distance', 'driving_time'])
@pytest.mark.parametrize('bad_types', [None, [], ['Elec Day School - Potential']])
def test_driving_config_that_allows_centroids_fails(tmp_path, metric, bad_types):
    '''A driving config fails when bad_types does not have bg_centroid.'''
    config_path = _write_config(tmp_path, overrides={'driving': True, 'metric': metric, 'bad_types': bad_types})
    with pytest.raises(ValueError, match='bad_types must include.*generator does not route block-group centroids'):
        PollingModelConfig.load_config(config_path)


def test_haversine_config_can_allow_centroids(tmp_path):
    '''A haversine config loads when bad_types does not have bg_centroid.'''
    config_path = _write_config(tmp_path, overrides={'driving': False, 'metric': 'haversine', 'bad_types': []})
    config = PollingModelConfig.load_config(config_path)
    assert 'bg_centroid' not in config.bad_types


@pytest.mark.parametrize('yaml_value', ['20260618', 20260618])
def test_map_source_date_loads_as_text(tmp_path, yaml_value):
    '''A date with or without quotes loads as the same text, so that both give the same config id.'''
    config_path = _write_config(tmp_path, overrides={'map_source_date': yaml_value})
    assert PollingModelConfig.load_config(config_path).map_source_date == '20260618'


@pytest.mark.parametrize('overrides', [{}, {'map_source_date': None}])
def test_map_source_date_is_optional(tmp_path, overrides):
    '''A missing or empty date loads as None, which means old distances whose map is not known.'''
    config_path = _write_config(tmp_path, overrides=overrides)
    assert PollingModelConfig.load_config(config_path).map_source_date is None


@pytest.mark.parametrize('yaml_value', ['2026-06-18', datetime.date(2026, 6, 18), '20261340', '2026618', ''])
def test_map_source_date_must_be_a_date(tmp_path, yaml_value):
    '''Any value that is not a real date in the form YYYYMMDD fails.'''
    config_path = _write_config(tmp_path, overrides={'map_source_date': yaml_value})
    with pytest.raises(ValueError, match='map_source_date.*YYYYMMDD.*or null'):
        PollingModelConfig.load_config(config_path)


def test_map_source_date_needs_driving(tmp_path):
    '''A haversine config does not use a map, so a map date fails.'''
    config_path = _write_config(
        tmp_path, overrides={'driving': False, 'metric': 'haversine', 'map_source_date': '20260618'},
    )
    with pytest.raises(ValueError, match='map_source_date.*driving'):
        PollingModelConfig.load_config(config_path)


@pytest.mark.parametrize('yaml_value', ['20250101', 20250101])
def test_map_source_date_rejects_the_label_for_an_unknown_map(tmp_path, yaml_value):
    '''The database labels old sets with 20250101. It is not the date of a map, so a config uses null.'''
    config_path = _write_config(tmp_path, overrides={'map_source_date': yaml_value})
    with pytest.raises(ValueError, match='not the date of a map. Set map_source_date to null'):
        PollingModelConfig.load_config(config_path)
