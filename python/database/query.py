'''
DB Convenience methods

Note: these methods are not intended to be thread safe.

Credentials are assumed to be setup by the user by using the glcloud cli.
    e.g. "gcloud auth application-default login"
'''

import os
from dataclasses import fields
from typing import Optional, List
from datetime import datetime

import pandas as pd

# Set before the Google client imports below, which use gRPC.
os.environ['GRPC_DNS_RESOLVER'] = 'native'

# pylint: disable=wrong-import-position
from sqlalchemy import desc, func, select
from sqlalchemy.orm import sessionmaker as SessionMaker

from google.cloud import bigquery

from python.solver.constants import UNKNOWN_MAP_SOURCE_DATE
from python.solver.model_config import (
    PollingModelConfig, check_driving_and_metric, check_map_source_date, fill_config_defaults,
)
from python import utils

from python.utils.environments import Environment

from . import models
from . import sqlalchemy_main
# pylint: enable=wrong-import-position


class Query:
    ''' A class that handles the various SQLAlchemy queries and writes to the database. '''
    environment: Environment
    _log: bool

    _session: SessionMaker=None

    def __init__(self, environment: Environment, log: bool=False):
        '''
        Initializes the class with the given environment and logging option.

        Args:
            env (Environment): The database environment specifying which
              project and dataset to connect to.
            log (bool, optional): Flag to enable or disable logging. Defaults to False.
        '''

        if environment is None:
            raise ValueError('Qurery must have an environment specified.')
        self.environment = environment
        self._log = log


    def get_session(self) -> SessionMaker:
        '''
        Returns the existing SQLAlchemy session, if one does not exist then one will be created.
        '''
        if not self._session:
            engine = sqlalchemy_main.setup(self.environment)
            self._session = SessionMaker(bind=engine)()

        return self._session


    def find_model_config(self, config_id: str) -> Optional[models.ModelConfig]:
        ''' Load a config model from the database if it exists, otherwise return None '''
        session = self.get_session()
        result = session.query(models.ModelConfig).filter(models.ModelConfig.id == config_id).first()

        return result


    def find_model_configs_by_config_set(self, config_set: str) -> List[models.ModelConfig]:
        ''' Returns all of the latest configs by a given config_set. '''
        session = self.get_session()

        subquery = select(
            models.ModelConfig,
            func.
                row_number().
                over(
                    partition_by=[models.ModelConfig.config_set, models.ModelConfig.config_name],
                    order_by=desc(models.ModelConfig.created_at)).
                label('rn')
        ).subquery()

        query = select(subquery).where(
            subquery.c.config_set == config_set,
            subquery.c.rn == 1
        ).order_by(subquery.c.config_set, subquery.c.config_name)

        rows = session.execute(query).fetchall()

        results: List[models.ModelConfig] = []
        for row in rows:
            columns = row._asdict()
            del columns['rn']
            results.append(models.ModelConfig(**columns))

        return results


    def find_model_configs_by_config_set_and_config_name(
        self,
        config_set: str,
        config_name: str
    ) -> Optional[models.ModelConfig]:
        ''' Returns the latest config by a given config_set and config_name. '''
        session = self.get_session()

        subquery = select(
            models.ModelConfig,
            func.
                row_number().
                over(
                    partition_by=[models.ModelConfig.config_set, models.ModelConfig.config_name],
                    order_by=desc(models.ModelConfig.created_at)).
                label('rn')
        ).subquery()

        query = select(subquery).where(
            subquery.c.config_set == config_set,
            subquery.c.config_name == config_name,
            subquery.c.rn == 1
        )

        row = session.execute(query).fetchone()
        if not row:
            return None

        columns = row._asdict()
        del columns['rn']
        return models.ModelConfig(**columns)


    def create_db_model_config(
        self,
        config_source: PollingModelConfig,
        config_set_override: str=None,
        config_name_override: str=None,
    ) -> models.ModelConfig:
        ''' Converts a PollingModelConfig config into a DB models.ModelConfig '''

        config_data = {
            'config_set': config_set_override or config_source.config_set,
            'config_name': config_name_override or config_source.config_name,
        }

        for column in models.ModelConfig.__table__.columns:
            column_name = column.name
            if column_name in ['id', 'created_at']:
                continue

            value = getattr(config_source, column_name)
            # print(f'{column_name} -> {value}')

            config_data[column_name] = value

        result = models.ModelConfig(**config_data)

        result.id = result.generate_id()

        return result


    def create_polling_model_config(self, config: models.ModelConfig) -> PollingModelConfig:
        '''
        Converts a SQLAlchemy config into the legacy PollingModelConfig dataclass.

        A row imported before a column existed is empty in that column. The row gets the
        same defaults and the same checks as a YAML file.

        Args:
            config: A row of the model_configs table.

        Returns:
            The PollingModelConfig, with db_id set to the id of the row.

        Raises:
            ValueError: When the row fails check_driving_and_metric or check_map_source_date.
        '''

        column_names = [column.name for column in config.__table__.columns]
        column_names.sort()

        model_config_dict = {
            field.name: getattr(config, field.name)
            for field in fields(PollingModelConfig)
            if field.name in column_names
        }

        config_label = f'Database config {config.config_set}/{config.config_name} (id {config.id})'
        model_config_dict = fill_config_defaults(model_config_dict, config_label)
        check_driving_and_metric(model_config_dict, config_label)
        check_map_source_date(model_config_dict, config_label)

        polling_model_config = PollingModelConfig(**model_config_dict)
        polling_model_config.db_id = config.id

        return polling_model_config


    def create_model_config(self, model_config: models.ModelConfig) -> models.ModelConfig:
        '''
        Creates a new ModelConfig object in the database.  Note: query.commit() must be
        called for the object to be commited to the database.
        '''
        model_config.id = model_config.generate_id()

        # print(model_config)

        session = self.get_session()
        session.add_all([model_config])

        return model_config


    def find_or_create_model_config(self, model_config: models.ModelConfig, log: bool = False) -> models.ModelConfig:
        '''
        Looks for an existing ModelConfig object in the database, if one does not already
        exist then one will be created.  Note: query.commit() must be
        called for the object to be commited to the database.
        '''
        result = self.find_model_config(model_config.generate_id())
        model_info = f'{model_config.config_set} {model_config.config_name}'

        if not result:
            if log:
                print(f'creating model {model_info}')
            result = self.create_model_config(model_config)
        else:
            if log:
                print(f'found model {model_info}')
        return result


    def create_model_run(
        self,
        model_config_id: str,
        distance_data_set_id: str,
        username: str,
        commit_hash: str,
        created_at: datetime=None,
    ) -> models.ModelRun:
        '''
        Creates a ModelRun instance in the database. Note: query.commit() must be
        called for the object to be commited to the database.
        '''

        model_run = models.ModelRun(
            id=utils.generate_uuid(),
            model_config_id=model_config_id,
            distance_data_set_id=distance_data_set_id,
            username=username,
            commit_hash=commit_hash,
            created_at=created_at,
        )

        session = self.get_session()
        session.add_all([model_run])

        return model_run


    def create_db_distance_set(
        self,
        census_year: str,
        map_source_date: str,
        location: str,
    ) -> models.DrivingDistancesSet:
        result = models.DrivingDistancesSet(
            census_year=census_year,
            map_source_date=map_source_date,
            location=location,
        )

        result.id = utils.generate_uuid()

        session = self.get_session()
        session.add_all([result])

        return result


    def find_driving_distance_set(
        self,
        census_year: str,
        map_source_date: str,
        location: str,
    ) -> Optional[models.DrivingDistancesSet]:
        session = self.get_session()

        subquery = select(
            models.DrivingDistancesSet,
            func.
                row_number().
                over(
                    partition_by=[
                        models.DrivingDistancesSet.census_year,
                        models.DrivingDistancesSet.map_source_date,
                        models.DrivingDistancesSet.location,
                    ],
                    order_by=desc(models.DrivingDistancesSet.created_at)).
                label('rn')
        ).subquery()

        query = select(subquery).where(
            subquery.c.census_year == census_year,
            subquery.c.map_source_date == map_source_date,
            subquery.c.location == location,
            subquery.c.rn == 1
        )

        row = session.execute(query).fetchone()

        if not row:
            return None

        columns = row._asdict()
        del columns['rn']
        return models.DrivingDistancesSet(**columns)


    def find_driving_map_dates(self, census_year: str, location: str) -> List[str]:
        '''List the map dates of the driving sets of a location, oldest first, with the label for an unknown map.'''
        rows = self.get_session().query(models.DrivingDistancesSet.map_source_date).filter(
            models.DrivingDistancesSet.census_year == census_year,
            models.DrivingDistancesSet.location == location,
        ).distinct().all()
        return sorted(row.map_source_date for row in rows)


    def get_driving_distances(self, driving_distance_set_id: str) -> pd.DataFrame:
        session = self.get_session()

        table_name = models.DrivingDistance.__tablename__

        query = f'SELECT * FROM {table_name} WHERE driving_distance_set_id = "{driving_distance_set_id}"'

        df = pd.read_sql(query, session.get_bind())
        return df


    def find_or_create_driving_distance_set(
        self,
        census_year: str,
        map_source_date: str,
        location: str,
        log: bool = False,
    ) -> models.DrivingDistancesSet:
        '''
        Looks for an existing DistanceSet object in the database, if one does not already
        exist then one will be created.  Note: db.commit() must be
        called for the object to be commited to the database.
        '''
        result = self.find_driving_distance_set(
            census_year=census_year,
            map_source_date=map_source_date,
            location=location,
        )

        if not result:
            result = self.create_db_distance_set(
                census_year=census_year,
                map_source_date=map_source_date,
                location=location,
            )
            if log:
                print(f'creating model {result}')
        else:
            if log:
                print(f'found model {result}')
        return result

    def create_db_distance_data_set(
        self,
        potential_locations_set_id: str,
        census_year: str,
        location: str,
        log_distance: bool,
        driving: bool,
        driving_distance_set_id: str,
    ) -> models.DistanceDataSet:
        result = models.DistanceDataSet(
            potential_locations_set_id=potential_locations_set_id,
            census_year=census_year,
            location=location,
            log_distance=log_distance,
            driving=driving,
            driving_distance_set_id=driving_distance_set_id,
        )

        result.id = utils.generate_uuid()

        session = self.get_session()
        session.add_all([result])

        return result


    def create_db_potential_locations_set(
        self,
        location: str,
    ) -> models.PotentialLocationsSet:
        result = models.PotentialLocationsSet(
            location=location,
        )

        result.id = utils.generate_uuid()

        session = self.get_session()
        session.add_all([result])

        return result


    def get_potential_locations_set(self, location: str) -> models.PotentialLocationsSet:
        session = self.get_session()

        subquery = select(
            models.PotentialLocationsSet,
            func.
                row_number().
                over(
                    partition_by=[models.PotentialLocationsSet.location],
                    order_by=desc(models.PotentialLocationsSet.created_at)).
                label('rn')
        ).subquery()

        query = select(subquery).where(
            subquery.c.location == location,
            subquery.c.rn == 1
        )

        row = session.execute(query).fetchone()

        if not row:
            return None

        columns = row._asdict()
        del columns['rn']
        return models.PotentialLocationsSet(**columns)


    def get_potential_locations(self, potential_locations_set_id: str) -> pd.DataFrame:
        session = self.get_session()

        table_name = models.PotentialLocations.__tablename__

        query = f'SELECT * FROM {table_name} WHERE potential_locations_set_id = "{potential_locations_set_id}"'

        df = pd.read_sql(query, session.get_bind())
        return df


    def get_distance_data_set(
        self,
        census_year: str,
        location: str,
        log_distance: bool,
        driving: bool,
        map_source_date: str | None = None,
    ) -> models.DistanceDataSet:
        '''Find the latest upload of the distance data for these values.

        The map date must match exactly. This never chooses between maps. The same data can be uploaded
        more than once, for example after a change to the potential locations.

        Args:
            census_year: The census year of the config.
            location: The location of the config.
            log_distance: Whether the config uses log distance.
            driving: Whether the config uses driving distances.
            map_source_date: The map date (YYYYMMDD) of a driving config. None finds a set whose map is not known.

        Returns:
            The latest matching upload, or None if there is none.
        '''
        matching_sets = self.find_distance_data_sets(
            census_year, location, log_distance, driving, map_source_date,
        )
        return matching_sets[0] if matching_sets else None


    def find_distance_data_sets(
        self,
        census_year: str,
        location: str,
        log_distance: bool,
        driving: bool,
        map_source_date: str | None = None,
    ) -> List[models.DistanceDataSet]:
        '''Find every distance data set that a config with these values could have used.

        Args:
            census_year: The census year of the config.
            location: The location of the config.
            log_distance: Whether the config uses log distance.
            driving: Whether the config uses driving distances.
            map_source_date: The map date (YYYYMMDD) of a driving config. None finds the sets whose map is not known.

        Returns:
            The matching sets, newest first. The list is empty if there are none.
        '''
        query = self.get_session().query(models.DistanceDataSet)
        if driving:
            query = query.join(
                models.DrivingDistancesSet,
                models.DrivingDistancesSet.id == models.DistanceDataSet.driving_distance_set_id,
            ).filter(models.DrivingDistancesSet.map_source_date == (map_source_date or UNKNOWN_MAP_SOURCE_DATE))

        return query.filter(
            models.DistanceDataSet.census_year == census_year,
            models.DistanceDataSet.location == location,
            models.DistanceDataSet.log_distance == log_distance,
            models.DistanceDataSet.driving == driving,
        ).order_by(desc(models.DistanceDataSet.created_at)).all()


    def find_map_source_dates(self, census_year: str, location: str, log_distance: bool) -> List[str | None]:
        '''List the map dates (YYYYMMDD) that a driving config could ask for, oldest first.

        None comes before them if there are distances whose map is not known.
        Only for the error message of a run that does not find its map. No run chooses a map from this list.
        '''
        rows = self.get_session().query(models.DrivingDistancesSet.map_source_date).join(
            models.DistanceDataSet,
            models.DrivingDistancesSet.id == models.DistanceDataSet.driving_distance_set_id,
        ).filter(
            models.DistanceDataSet.census_year == census_year,
            models.DistanceDataSet.location == location,
            models.DistanceDataSet.log_distance == log_distance,
        ).distinct().all()
        dates = {row.map_source_date for row in rows}
        undated = [None] if UNKNOWN_MAP_SOURCE_DATE in dates else []
        return undated + sorted(dates - {UNKNOWN_MAP_SOURCE_DATE})


    def get_distance_data(
        self,
        distance_data_set_id: str
    ) -> pd.DataFrame:
        session = self.get_session()

        table_name = models.DistanceData.__tablename__

        # pylint: disable-next=line-too-long
        query = f'SELECT * FROM {table_name} WHERE distance_data_set_id = "{distance_data_set_id}"'

        df = pd.read_sql(query, session.get_bind())
        return df


    def commit(self):
        '''
        Commits the current SQLAlchemy session and sets the current one to None. If query.get_session()
        is called after this function then a new session will be created.
        '''

        self._session.commit()
        self._session = None


    def rollback(self):
        if self._session:
            self._session.rollback()
            self._session = None


def bigquery_client(environment: Environment) -> bigquery.Client:
    ''' Returns an instance of bigquery.Client, handling all needed credentials. '''
    return bigquery.Client(project=environment.project)
