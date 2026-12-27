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
