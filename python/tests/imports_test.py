''' Test the database import functions. '''

import os
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from google.api_core.exceptions import NotFound
from google.cloud.bigquery import SchemaField
from sqlalchemy import Boolean, Column, DateTime, String, Integer, Float, LargeBinary
from sqlalchemy.orm import declarative_base

from python.database import imports, models
from python.database.imports import build_model_column_types
from python.database.models import ModelConfig, DrivingDistance, DistanceData
from python.utils.environments import Environment

_TestBase = declarative_base()

_ENVIRONMENT = Environment(project='test-project', dataset='test_dataset')


class _NonNullableIntModel(_TestBase):
    ''' Test model with a non-nullable integer column. '''
    __tablename__ = 'test_non_nullable_int'
    id = Column(String(36), primary_key=True)
    name = Column(String(256))
    count = Column(Integer, nullable=False)


class _NonNullableFloatModel(_TestBase):
    ''' Test model with a non-nullable float column. '''
    __tablename__ = 'test_non_nullable_float'
    id = Column(String(36), primary_key=True)
    name = Column(String(256))
    value = Column(Float, nullable=False)


class _NonNullableStringModel(_TestBase):
    ''' Test model with a non-nullable string column. '''
    __tablename__ = 'test_non_nullable_string'
    id = Column(String(36), primary_key=True)
    name = Column(String(256))
    address = Column(String(256), nullable=False)


class _EachTypeModel(_TestBase):
    ''' Test model with one column of each type that the result models use. '''
    __tablename__ = 'test_each_type'
    id = Column(String(36), primary_key=True)
    distance = Column(Float)
    population = Column(Integer)
    success = Column(Boolean)
    created_at = Column(DateTime)


class _UnknownTypeModel(_TestBase):
    ''' Test model with a column type that has no known BigQuery type. '''
    __tablename__ = 'test_unknown_type'
    id = Column(String(36), primary_key=True)
    content = Column(LargeBinary)


class _FakeClient:
    ''' Returns the given fields for a table, and NotFound for a table that is not given. '''

    def __init__(self, fields_by_table: dict[str, list[SchemaField]]):
        self.fields_by_table = fields_by_table

    def get_table(self, table_id: str) -> SimpleNamespace:
        ''' Return the table, as bigquery.Client.get_table does. '''
        if table_id not in self.fields_by_table:
            raise NotFound(table_id)
        return SimpleNamespace(schema=self.fields_by_table[table_id])


def _matching_fields() -> dict[str, SchemaField]:
    ''' The fields that BigQuery reports for a table that matches _EachTypeModel, by column name. '''
    return {
        'id': SchemaField('id', 'STRING', mode='REQUIRED'),
        'distance': SchemaField('distance', 'FLOAT'),
        'population': SchemaField('population', 'INTEGER'),
        'success': SchemaField('success', 'BOOLEAN'),
        'created_at': SchemaField('created_at', 'DATETIME'),
    }


def _find_problems(fields: dict[str, SchemaField]) -> list[str]:
    ''' The problems of a table with these fields, compared with _EachTypeModel. '''
    return imports.find_table_problems(_EachTypeModel, list(fields.values()))


def test_load_model_csv_results(test_results_path):
    ''' Valid results CSV loads with correct shape and types. '''
    df = imports.load_model_csv(models.Result, {}, test_results_path)

    assert len(df) == 4
    assert 'id_orig' in df.columns
    assert 'matching' in df.columns
    assert 'distance' in df.columns


def test_load_model_csv_results_column_types(test_results_path):
    ''' Numeric columns are converted to the expected types after loading. '''
    df = imports.load_model_csv(models.Result, {}, test_results_path)

    assert df['population'].dtype == np.int32
    assert df['distance'].dtype == np.float64
    assert df['matching'].dtype == np.int32


def test_load_model_csv_results_bad_int(test_results_bad_int_path):
    ''' Float values (1.0) in an integer column are converted to int successfully. '''
    df = imports.load_model_csv(models.Result, {}, test_results_bad_int_path)

    assert df['matching'].dtype == np.int32
    assert (df['matching'] == 1).all()


def test_load_model_csv_residence_distances(test_residence_distances_path):
    ''' Valid residence distances CSV loads with correct shape and types. '''
    df = imports.load_model_csv(models.ResidenceDistance, {}, test_residence_distances_path)

    assert len(df) == 4
    assert 'demographic' in df.columns
    assert df['avg_dist'].dtype == np.float64
    assert df['demo_pop'].dtype == np.int32


def test_load_model_csv_nullable_float_with_null(test_residence_distances_bad_avg_dist_path):
    ''' Null value in a nullable float column loads without error. '''
    df = imports.load_model_csv(
        models.ResidenceDistance, {}, test_residence_distances_bad_avg_dist_path
    )

    assert len(df) == 4
    assert pd.isna(df.loc[1, 'avg_dist'])


def test_load_model_csv_column_renames(test_residence_distances_path):
    ''' Column renames map CSV columns to model columns for type resolution. '''
    column_renames = {'demographic': 'demo_renamed'}
    df = imports.load_model_csv(
        models.ResidenceDistance, column_renames, test_residence_distances_path
    )

    # The original CSV column name should still be present (renames happen later in csv_to_bigquery)
    assert 'demographic' in df.columns


def test_load_model_csv_null_in_non_nullable_int_raises(tmp_path):
    ''' Null in a non-nullable integer column raises ValueError with line info. '''
    csv_path = os.path.join(tmp_path, 'bad_null_int.csv')
    pd.DataFrame({
        'id': ['a', 'b', 'c'],
        'name': ['x', 'y', 'z'],
        'count': [1, None, 3],
    }).to_csv(csv_path, index=False)

    with pytest.raises(ValueError, match=r'Unexpected null value'):
        imports.load_model_csv(_NonNullableIntModel, {}, csv_path)


def test_load_model_csv_null_in_non_nullable_float_raises(tmp_path):
    ''' Null in a non-nullable float column raises ValueError with line info. '''
    csv_path = os.path.join(tmp_path, 'bad_null_float.csv')
    pd.DataFrame({
        'id': ['a', 'b', 'c'],
        'name': ['x', 'y', 'z'],
        'value': [1.0, None, 3.0],
    }).to_csv(csv_path, index=False)

    with pytest.raises(ValueError, match=r'Unexpected null value'):
        imports.load_model_csv(_NonNullableFloatModel, {}, csv_path)


def test_load_model_csv_empty_non_nullable_string_becomes_empty_string(tmp_path):
    ''' Empty value in a non-nullable string column imports as '' and never as 'nan'. '''
    csv_path = os.path.join(tmp_path, 'empty_string.csv')
    pd.DataFrame({
        'id': ['a', 'b', 'c'],
        'name': ['x', 'y', 'z'],
        'address': ['123 Main St', None, '456 Oak Ave'],
    }).to_csv(csv_path, index=False)

    df = imports.load_model_csv(_NonNullableStringModel, {}, csv_path)
    df = imports.set_column_types(df, _NonNullableStringModel)

    assert df.loc[1, 'address'] == ''
    assert df.loc[1, 'address'] != 'nan'


def test_load_model_csv_null_error_reports_line_number(tmp_path):
    ''' ValueError for null in non-nullable column includes the correct CSV line number. '''
    csv_path = os.path.join(tmp_path, 'null_line.csv')
    pd.DataFrame({
        'id': ['a', 'b', 'c'],
        'name': ['x', 'y', 'z'],
        'count': [1, None, 3],
    }).to_csv(csv_path, index=False)

    with pytest.raises(ValueError, match=r'Line: 3'):
        imports.load_model_csv(_NonNullableIntModel, {}, csv_path)


def test_load_model_csv_type_mismatch_raises(tmp_path):
    ''' Non-numeric value in an integer column raises ValueError with detail. '''
    csv_path = os.path.join(tmp_path, 'bad_type.csv')
    pd.DataFrame({
        'id': ['a', 'b', 'c'],
        'name': ['x', 'y', 'z'],
        'count': ['1', 'not_a_number', '3'],
    }).to_csv(csv_path, index=False)

    with pytest.raises(ValueError, match=r'Type mismatch in CSV import'):
        imports.load_model_csv(_NonNullableIntModel, {}, csv_path)


def test_load_model_csv_type_mismatch_reports_column_and_value(tmp_path):
    ''' Type mismatch error includes the column name and failing value. '''
    csv_path = os.path.join(tmp_path, 'bad_value.csv')
    pd.DataFrame({
        'id': ['a', 'b'],
        'name': ['x', 'y'],
        'count': ['1', 'abc'],
    }).to_csv(csv_path, index=False)

    with pytest.raises(ValueError, match=r"(?s)Column: 'count'.*Failed Value: 'abc'"):
        imports.load_model_csv(_NonNullableIntModel, {}, csv_path)


def test_build_model_column_types_includes_metric():
    ''' The metric column is typed as str in build_model_column_types. '''
    column_types = build_model_column_types(ModelConfig)
    assert column_types['metric'] == str


def test_model_config_metric_column_is_nullable():
    ''' The metric column on ModelConfig is nullable. '''
    assert ModelConfig.__table__.columns['metric'].nullable is True


def test_build_model_column_types_includes_duration_s_on_driving_distance():
    ''' The duration_s column is typed as np.float64 in build_model_column_types. '''
    column_types = build_model_column_types(DrivingDistance)
    assert column_types['duration_s'] == np.float64


def test_build_model_column_types_includes_duration_s_on_distance_data():
    ''' The duration_s column is typed as np.float64 in build_model_column_types. '''
    column_types = build_model_column_types(DistanceData)
    assert column_types['duration_s'] == np.float64


def test_duration_s_columns_are_nullable():
    ''' The duration_s columns on DrivingDistance and DistanceData are nullable. '''
    assert DrivingDistance.__table__.columns['duration_s'].nullable is True
    assert DistanceData.__table__.columns['duration_s'].nullable is True


def test_result_model_has_distance_and_no_distance_m():
    ''' The Result model has a float distance column, and no distance_m column. '''
    column_types = build_model_column_types(models.Result)
    assert column_types['distance'] == np.float64
    assert 'distance_m' not in column_types


@pytest.mark.parametrize('model_class', [
    models.Result,
    models.EDES,
    models.PrecintDistance,
    models.ResidenceDistance,
])
def test_result_models_have_distance_type_and_no_source(model_class):
    ''' Each result model has a string distance_type column, and no source column. '''
    column_types = build_model_column_types(model_class)
    assert column_types['distance_type'] == str
    assert 'source' not in column_types


def test_result_weighted_dist_and_kp_factor_are_nullable():
    ''' The Result model accepts rows that have no weighted_dist and no kp_factor. '''
    assert models.Result.__table__.columns['weighted_dist'].nullable is True
    assert models.Result.__table__.columns['kp_factor'].nullable is True


def test_find_table_problems_matching_table():
    ''' A table with the columns and types of the model has no problems. '''
    assert not _find_problems(_matching_fields())


def test_find_table_problems_missing_column():
    ''' A model column that the table does not have is reported by table and column. '''
    fields = _matching_fields()
    del fields['distance']

    assert _find_problems(fields) == ['Table `test_each_type`: column `distance` (FLOAT) is missing.']


def test_find_table_problems_different_type():
    ''' A column with another type is reported with both types. '''
    fields = _matching_fields()
    fields['population'] = SchemaField('population', 'STRING')

    assert _find_problems(fields) == [
        'Table `test_each_type`: column `population` is STRING, but the code writes INTEGER.',
    ]


def test_find_table_problems_extra_nullable_column():
    ''' An extra column that is nullable is not reported. '''
    fields = _matching_fields()
    fields['note'] = SchemaField('note', 'STRING', mode='NULLABLE')

    assert not _find_problems(fields)


def test_find_table_problems_extra_required_column():
    ''' An extra column that must have a value is reported. '''
    fields = _matching_fields()
    fields['source'] = SchemaField('source', 'STRING', mode='REQUIRED')

    assert _find_problems(fields) == [
        'Table `test_each_type`: column `source` is required, but the code does not write it.',
    ]


def test_find_table_problems_extra_required_column_with_default():
    ''' An extra column that is required but has a default value is not reported. '''
    fields = _matching_fields()
    fields['source'] = SchemaField(
        'source', 'STRING', mode='REQUIRED', default_value_expression='GENERATE_UUID()',
    )

    assert not _find_problems(fields)


def test_find_table_problems_reports_every_problem():
    ''' A missing column and a changed type in one table are both reported. '''
    fields = _matching_fields()
    del fields['distance']
    fields['success'] = SchemaField('success', 'STRING')

    problems = _find_problems(fields)

    assert len(problems) == 2
    assert 'distance' in problems[0]
    assert 'success' in problems[1]


def test_find_table_problems_unknown_model_type_raises():
    ''' A model type with no known BigQuery type raises ValueError with the column name. '''
    fields = [SchemaField('id', 'STRING', mode='REQUIRED'), SchemaField('content', 'BYTES')]

    with pytest.raises(ValueError, match='content'):
        imports.find_table_problems(_UnknownTypeModel, fields)


def test_find_run_table_problems_checks_each_table_of_a_run(monkeypatch):
    ''' In an empty dataset, each table that a run writes to is reported as missing. '''
    monkeypatch.setattr(imports.query, 'bigquery_client', lambda unused_environment: _FakeClient({}))

    problems = imports.find_run_table_problems(_ENVIRONMENT)

    assert sorted(problems) == [
        'Table `edes` is missing.',
        'Table `model_runs` is missing.',
        'Table `precinct_distances` is missing.',
        'Table `residence_distances` is missing.',
        'Table `results` is missing.',
    ]


def test_find_run_table_problems_reads_the_dataset_of_the_environment(monkeypatch):
    ''' The columns come from the table in the dataset of the environment. '''
    client = _FakeClient({'test_dataset.test_each_type': list(_matching_fields().values())})
    monkeypatch.setattr(imports.query, 'bigquery_client', lambda unused_environment: client)
    monkeypatch.setattr(imports, 'RUN_MODELS', (_EachTypeModel,))

    assert not imports.find_run_table_problems(_ENVIRONMENT)
