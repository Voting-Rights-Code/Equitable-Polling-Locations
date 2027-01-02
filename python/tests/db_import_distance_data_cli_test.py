''' Tests for python.scripts.db_import_distance_data_cli, with a fake database query. '''

from types import SimpleNamespace

import pytest

from python.scripts import db_import_distance_data_cli


@pytest.mark.parametrize('success', [True, False])
def test_the_id_of_the_new_set_is_printed_only_if_the_upload_works(monkeypatch, tmp_path, capsys, success):
    ''' db_import_cli needs the id, so it is shown. The id of a failed upload is not shown. '''
    distance_file = tmp_path / 'distances.csv'
    distance_file.touch()
    monkeypatch.setattr(db_import_distance_data_cli, 'build_distance_data', lambda **unused_kwargs: SimpleNamespace(
        potential_locations_set_id='locations', driving_distance_set_id=None, output_path=str(distance_file),
    ))
    monkeypatch.setattr(
        db_import_distance_data_cli, 'import_distance_data', lambda **unused_kwargs: SimpleNamespace(success=success),
    )
    query = SimpleNamespace(
        environment=None, create_db_distance_data_set=lambda **unused_kwargs: SimpleNamespace(id='new_set'),
    )

    db_import_distance_data_cli.build_and_import_distance_data(
        query, census_year='2020', location='testing', driving=False, maps_source_date=None, log_distance=False,
    )

    assert ('Distance data set id: new_set' in capsys.readouterr().out) is success


def test_the_map_date_and_the_set_ids_are_passed_on(monkeypatch, tmp_path):
    ''' The build gets the map date. The new set gets the ids from the build, and the upload gets the new set. '''
    distance_file = tmp_path / 'distances.csv'
    distance_file.touch()
    builds, created_sets, uploads = [], [], []

    def fake_build(**values):
        builds.append(values)
        return SimpleNamespace(
            potential_locations_set_id='locations', driving_distance_set_id='map_set', output_path=str(distance_file),
        )

    def fake_upload(**values):
        uploads.append(values)
        return SimpleNamespace(success=True)

    def fake_create_set(**values):
        created_sets.append(values)
        return SimpleNamespace(id='new_set')

    monkeypatch.setattr(db_import_distance_data_cli, 'build_distance_data', fake_build)
    monkeypatch.setattr(db_import_distance_data_cli, 'import_distance_data', fake_upload)
    query = SimpleNamespace(environment=None, create_db_distance_data_set=fake_create_set)
    config_values = {'census_year': '2020', 'location': 'testing', 'driving': True, 'log_distance': True}

    db_import_distance_data_cli.build_and_import_distance_data(query, maps_source_date='20260618', **config_values)

    assert builds == [{'data_source': 'db', 'map_source_date': '20260618', 'query': query, **config_values}]
    assert created_sets == [
        {'potential_locations_set_id': 'locations', 'driving_distance_set_id': 'map_set', **config_values},
    ]
    assert [(upload['distance_data_set_id'], upload['csv_path']) for upload in uploads] == [
        ('new_set', str(distance_file)),
    ]
