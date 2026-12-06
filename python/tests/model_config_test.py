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
# at the type, so one value of each type covers every non-boolean driving value.
_NON_BOOLEAN_YAML_VALUES = ['True', 1, 1.5, None, ['a'], {'a': 1}, datetime.date(2024, 1, 1), b'a']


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


def test_missing_metric_with_driving_true_says_metric_is_not_specified(tmp_path):
    '''A config with driving: true and no metric fails, and the error says metric is not specified.'''
    config_path = _write_config(tmp_path, overrides={'driving': True}, drop=('metric',))
    with pytest.raises(ValueError, match='metric is not specified'):
        PollingModelConfig.load_config(config_path)

@pytest.mark.parametrize('metric_value', ['minutes', None])
def test_metric_rejects_invalid_value(tmp_path, metric_value):
    '''A metric value outside the allowed list, including an empty one, fails.'''
    config_path = _write_config(tmp_path, overrides={'driving': False, 'metric': metric_value})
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
