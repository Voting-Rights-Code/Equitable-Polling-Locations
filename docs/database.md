# About the Database

The default Google Cloud project used by the Voting Rights Code Group is ```equitable-polling-locations```.  To see the existing data in the Google Cloud Console, [click here](https://console.cloud.google.com/bigquery?ws=!1m4!1m3!3m2!1sequitable-polling-locations!2sequitable_polling_locations_prod).

* The output from the optimization model runs can be found in the BigQuery dataset equitable_polling_locations_prod.
* The output from the analysis of the model results can be found in Google Cloud Storage bucket ```equitable-polling-analysis``` (see [result analysis](result_analysis.md) for more details.)

You must have a google account with access to a Google cloud project. Access may be requested by reaching out to Voting Rights Code team members.

## Database Access

### Granting Read Only Access for Analysis

Someone with owner access to the ```equitable-polling-locations``` project can grant read only access to the datasets by:
* Going to the equitable_polling_locations_prod [dataset from the console](https://console.cloud.google.com/bigquery?ws=!1m4!1m3!3m2!1sequitable-polling-locations!2sequitable_polling_locations_prod).
* Under the explorer menu, and click: the vertical elipses -> Share -> Manage Permissions -> ADD PRINCIPAL.
* From the Add Principal menu, invite the person to be added and include the roles "Big Query Data Viewer"

**NOTE:** the principal will need their own or an existing Google Project they have access to in order for BigQuery to bill that project (as opposed to billing the equitable-polling-locations for queries), so a google email account is recommended.  For more details on permissions [watch this video](https://www.youtube.com/watch?v=YfXm3_VsFXY&list=PLFHcsNl_5q_8FGF2nsU6YCXAaCMeQjmsG&index=2).

# Writing to the database

This section is about the inputs and outputs of the base model. For details about accessing the database for the analysis and writing analysis graphs to the cloud, see [result analysis](result_analysis.md).

## Selecting which database to write to

When using the model_run_cli.py or model_run_db_cli.py scripts, the database import tools, or the Alembic for database migrations, the Google Project and BigQuery dataset is configured in ```settings.yaml```. See ```settings_example.yaml``` for examples.

## Creating and selecting a scratch dataset

Use scratch datasets when testing and developing new fields or features in the data. To set up a new scratch dataset:
1. Navigate to BigQuery: Open the Google Cloud Console and go to the [BigQuery section for the equitable-polling-locations project](https://console.cloud.google.com/bigquery?project=equitable-polling-locations).
1. Create a New Dataset:
    1. Under the "Explorer" window find the project equitable-polling-locations and click the three vertical dots (⋮) and select Create dataset.
    1. Fill out the Create dataset form:
        * Dataset ID: Enter a unique name prefixed with scratch_, for example, scratch_jane_doe_01. This prefix is important for identifying temporary datasets.
        * Data location: Select us-east4 (N. Virginia).
    1. Under the Advanced options.
        * Default table expiration: Check the box for "Enable table expiration" and set the default to 100 days. This automatically cleans up old tables to save on storage costs.
        * Find the Time travel window setting and change it from 7 days to 2 (minimum allowed). This shortens the window for recovering deleted or modified data to 2 days, which reduces storage costs.
    1. Finalize: Click Create dataset. You can now create and test tables within your personal scratch dataset.
1. Add your new scratch dataset as an environment in `settings.yaml`. See `settings_example.yaml` for the format. Alembic reads this file to find the dataset, so do this step first.
1. Create the tables in the new dataset:
    1. Initialize your environment, if necessary: ```conda activate equitable-polls```
    1. Run alembic: ```alembic upgrade head```. When prompted, enter the name of your new environment from `settings.yaml`.

## Writing model run output to the database

In order to run `model_run_db_cli`, the required datasources for the given location must be imported into the database. See [input files](input_files.md), [intermediate datasets](intermediate_datasets.md) and [to run](to_run.md) for more details.

`model_run_db_cli` will write output to Google's BigQuery by default unless `-o csv` is selected.

Example:

```bash
python run.py model_run_db_cli -vv Contained_in_Madison_City_of_WI_potential_configs_driving/Contained_in_Madison_City_of_WI_config_driving_change_1
```

### Tables that do not match the code stop the run

Before the first model runs, `model_run_db_cli` compares the tables that it writes to with the models in `python/database/models/`. If an upload would fail, it lists each problem and stops. The usual cause is that the dataset and your branch do not have the same migrations. Check that `-e` names the right environment. For your own scratch dataset, run `$ alembic upgrade head`. Do not migrate `equitable_polling_locations_prod` or a shared dataset for this. To run without the upload, use `-o csv`.

The configs are loaded before this check. So on a database without the migration `b7e4c2f91a30`, which adds `map_source_date` to `model_configs`, the run stops with an SQL error about that column, and not with the list of problems. For your own scratch dataset, run `$ alembic upgrade head`. Here `-o csv` does not help, because that run also loads its configs from the database.

# Database Imports

## Dataset Import Tools

In order to run model_run_db_cli, the required datasources for the given location must be imported into the database. These imports should occur in the following order:
1. Potential Locations File Imports
1. Driving Distance Imports (only if driving distances will be required)
1. Build and Import Distance Data

Each of these files has their own separate input script.
The import tools may be run more than once for any location.  Reruns will not overwrite historic imports, so they will be available for historic purposes.  However, anytime the import tools are used to reimport a dataset then the subsequent import tools must be also rerun.  For example, if "Driving Distance Imports" for a given location are rerun then "Build and Import Distance Data" must also be rerun afterwards for the same location in order for that data to be made available to the model_run_db_cli script.

### Potential Locations File Imports

Potential locations csv files, located in ```.../datasets/polling/[location]/```, represent a growing list of polling locations throughout the years.  These locations do not include distances to each group. These potential locations files must be imported into the database before any of the rest of the dataset database imports.

Example of importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA potential locations:

```bash
python run.py db_import_potential_locations_cli Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

Any errors importing will be written to the screen as well as the logs directory (by default) to the file `.../logs/<timestamp>_potential_locations_import_errors.csv`.

### Driving Distance Imports

Driving distance csv files, located in ```.../datasets/driving/[location]/```, are needed for running optimization models where driving is set to true in the model config.

Example of importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA driving for the 2020 census year:

```bash
python run.py db_import_driving_distances_cli 2020 Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

The import stores the map date that is in the file name. A file with no date is stored with `20250101`, which is the label for an unknown map. If a location has files from more than one map, the import stops before it writes anything, and lists the dates. Then choose one with `--map-source-date`, for example `--map-source-date 20260618`, or `--map-source-date none` for the file with no date.

Any errors importing will be written to the screen as well as the logs directory (by default) to the file `.../logs/<timestamp>_driving_distance_import_errors.csv`.


### Build and Import Distance Data

Distance data is what the optimizer will run against using the model_run_db_cli script. Distance data can be log or linear distance, and haversine or driving distance.

Example of building and importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA linear, haversine distance data for 2020 census year:

```bash
python run.py db_import_distance_data_cli -t linear 2020 Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

Example of building and importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA log, haversine distance data for 2020 census year:

```bash
python run.py db_import_distance_data_cli -t log 2020 Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

Example of building and importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA linear, driving distance data for 2020 census year:

```bash
python run.py db_import_distance_data_cli -d -t linear 2020 Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

Example of building and importing the latest Contained_in_Madison_City_of_WI and Gwinnett_County_GA log, driving distance data for 2020 census year:

```bash
python run.py db_import_distance_data_cli -d -t log 2020 Contained_in_Madison_City_of_WI Gwinnett_County_GA
```

If the database has driving distances from more than one map for a location, choose one with `--map-source-date`, as for the driving distance import. A config uses this data only if its `map_source_date` is the same date, or is `null` when the map is not known.

Any errors importing will be written to the screen as well as the logs directory (by default) to the file `.../logs/<timestamp>_distance_data_import_errors.csv`.

## Import existing model run csv result files into the BigQuery database

Sometimes, it is necessary to manually add files to the database. For instance, if a config file was run locally initially (using model_run_cli), and then one desired to upload the source files and outputs to the database.

To import existing configs and their result csv files into the BigQuery database, use the db_import_cli script. 

Note, this does not import potential locations or distance data.
To link the runs to the distance data that they used, import the distance data first. `db_import_distance_data_cli` prints a `Distance data set id`. Then give that id to `db_import_cli`.

Here is an example of importing all results from Berkeley_County_SC_original_configs:

```bash
python run.py db_import_cli --distance-data-set-id ID ./datasets/configs/Berkeley_County_SC_original_configs/*.yaml
```

- The id applies to every config in the command. The script stops before it imports anything if the id does not match the location, census year, driving, and log distance of each config.
- Without the id, the script also stops, and lists the ids that match. It does not choose one, because it cannot know which file the run used.
- To import runs with no link, for example because their distance data is not in the database, use `--no-distance-data` in place of the id.
- The script records your git `user.name` as the username. It leaves `commit_hash` empty, because it cannot know which code made the results.

Any errors importing will be written to the screen as well as the logs directory (by default) to the file `.../logs/<timestamp>_import_errors.csv`.

# Schema and Tables

All data written to the equitable_polling_locations_prod is intended to be immutable and, as such, there are no overwrites or deletions from subsequent runs against the same dataset.  Instead any time new optimization model data output is written, first an entry in the ```model_runs``` table is created and that will link the config used to all output tables.

## Tables and Views

| Name                       | Type  | Purpose                                                                            |
|----------------------------|-------|------------------------------------------------------------------------------------|
| model_configs              | Table | The config settings used to generate the optimization model output.                |
| model_runs                 | Table | Any time a model run is executed from a config, a new entry in model_runs is created.|
| model_config_runs          | View  | Associates the most recent and successful model_runs data to each config, avoiding any outdated data or incomplete output. |
| edes                       | Table | The *_ede data output from the optimization model run. See [output datasets](output_datasets.md).|
| edes_extras                | View  | Joins model_config_runs and edes, associating the most recent ede table with the generating run_id and config data.                                |
| precinct_distances         | Table | The *_precinct_distances data output from the optimization model run. See [output datasets](output_datasets.md).|
| precinct_distances_extras  | View  | Joins model_config_runs and precinct_distances, associating the most recent precinct_distances table with the generating run_id and config data.                  |
| residence_distances        | Table | The *_residence_distances data output from the optimization model run. See [output datasets](output_datasets.md).                      |
| residence_distances_extras | View  | Joins model_config_runs and residence_distances, associating the most recent residence_distances table with the generating run_id and config data.           |
| results                    | Table | The *_results data output from the optimization model run. See [output datasets](output_datasets.md).                     |
| results_extras             | View  | Joins model_config_runs and results, associating the most recent results table with the generating run_id and config data.          |
| potential_locations        | Table | The [location]_potential_locations input data consisting of historic and potential polling locations. See [input files](input_files.md) for more details.   |
| potential_locations_sets   | Table | The metadata for potential_locations data, containing a created at timestamp and the location.                               |
| driving_distances          | Table | The driving distances data (used to generate the distance_data table). This is optional and only used when driving is set to true in a config file. See [input files](input_files.md) for more details. |
| driving_distance_sets      | Table | The metadata for driving distances table, containing a created at timestamp, location, census year and map source date.              |
| latest_driving_distance_sets| View | A view that returns the most recently imported driving_distance_sets entry for each location (partitioned by location, ordered by created_at). |
| distance_data              | Table | The intermediate distances to polling locations data. See [intermediate datasets](intermediate_datasets.md) for more details. |
| distance_data_sets         | Table | The metadata for distance_data table. This metadata includes the location, census year, created at timestamp, the potential_locations_set id, the driving_distance_set id (if applicable), and whether the distance_data uses driving or haversine distance and linear or log scale. |
| alembic_version            | Table | Stores the revision ID of the most recently applied database migration, which allows Alembic to know the current schema version and determine which migrations need to be run or reverted. For more information see the [Alembic project](https://alembic.sqlalchemy.org/en/latest/).|

## Relationships between tables

### model_configs and model_runs
* One-to-Many Relationship:
  * A single model_configs record can have many associated model_runs records.
  * Each model_runs record belongs to exactly one model_configs record.
* The id of a model_configs record is calculated from its columns. After a migration adds a column, for example `map_source_date`, an unchanged config gets a new id when you import it again.
* The view model_config_runs uses only the newest record of each config. So after such an import, the R analysis does not find the old results until you run the config again. The old results stay in the database.

### model_runs and output data tables
* One-to-Many Relationships:
  *  A single model_runs record can have many associated records in the following tables:
    *  results
    *  edes
    *  precinct_distances
    *  residence_distances
  * Each of the output data records belongs to exactly one model run

### potential_locations_sets, driving_distance_sets and distance_data_sets
* One-to-Many Relationships:
  *  A single potential_locations_sets record can have many associated distance_data_sets records (one for each combination of driving/haversine and linear/log).
  *  A single driving_distance_sets record can have many associated distance_data_sets records (one for each log/linear variant).
* Each distance_data_sets record belongs to exactly one potential_locations_sets record and at most one driving_distance_sets record (null when using haversine distances).
* The relationship between potential_locations_sets and driving_distance_sets is indirect — they are connected through distance_data_sets.

### Example Queries

Find all configs for the config_set `Chatham_County_GA_no_bg_school_configs`:
```sql
SELECT *
  FROM `equitable-polling-locations.equitable_polling_locations_prod.model_config_runs`
 WHERE config_set = 'Chatham_County_GA_no_bg_school_configs';
```

Find all ede values for the config_set `Chatham_County_GA_no_bg_school_configs`, and config_name `Chatham_config_no_school_20`:
```sql
SELECT *
  FROM `equitable-polling-locations.equitable_polling_locations_prod.edes_extras`
 WHERE config_set = 'Chatham_County_GA_no_bg_school_configs'
   AND config_name = 'Chatham_config_no_school_20';
```


# BigQuery Table Management

Tables for the Equitable-Polling-Locations project are managed using Python's [SQLAlchemy](https://www.sqlalchemy.org/) and the [Alembic](https://alembic.sqlalchemy.org/en/latest/) migration tool. See the folder `.../models` and `.../alembic` in this repository.  For example, the definition of the model_configs and model_runs tables can be found in `.../models/model_config.py`.

## Setup a new database or upgrading an existing one with the latest schema

Setting up a new database to work against is useful for development and testing.

To setup a new database:
1. Create a new dataset using the [Google BigQuery Cloud Console](https://console.cloud.google.com/bigquery).
2. Activate conda `$ conda activate equitable-polls` (see earlier instructions)
3. Use the alembic upgrade command `$ alembic upgrade head`
4. (When prompted enter the environment from settings.yaml.)

## Adding columns to an existing table

Alembic will manage the changes needed for database updates.

**NOTE:** Development and code changes involving updates to the database should be tested in scratch datasets, and only applied to the `equitable_polling_locations_prod` dataset after a code review and merge has been accepted.

1. Open the desired SQLAlchemy model in the `.../models` directory.
2. Add a new column(s) as appropriate
3. Activate conda `$ conda activate equitable-polls` (see earlier instructions)
4. When complete, run the following alembic command to create a new migration.  `$ alembic revision --autogenerate -m "A SMALL DESCRIPTION OF YOUR CHANGES HERE"`.  This will create a new migration file in `.../alembic/versions` named after your description.
5. Alembic will create lines in your new migration file that looks similar to `op.create_foreign_key(None, 'model_runs', 'model_configs', ['model_config_id'], ['id'])` and `op.drop_constraint(None, 'model_runs', type_='foreignkey')`, these will need to be removed to work with BigQuery.
6. Upgrade your scratch database `$ alembic upgrade head`
7. Commit your changes in `.../models` and the added files in `.../alembic/versions` to git as appropriate

[See alembic documentation](https://alembic.sqlalchemy.org/en/latest/tutorial.html) for more information on migration management and command line options, including how to downgrade the database.

## Adding new tables

Alembic will manage the changes needed for adding new database tables.

**NOTE:** Development and code changes involving updates to the database should be tested in scratch datasets, and only applied to the `equitable_polling_locations_prod` dataset after a code review and merge has been accepted.

1. Open the desired SQLAlchemy model in the `.../models` directory.
2. Create a new model file(s) as appropriate
3. Update `.../models/__init__.py` to include your new model file(s)
4. Activate conda `$ conda activate equitable-polls` (see earlier instructions)
5. When complete, run the following alembic command to create a new migration.  `$ alembic revision --autogenerate -m "A SMALL DESCRIPTION OF YOUR CHANGES HERE"`.  This will create a new migration file in `.../alembic/versions` named after your description.
6. Upgrade your scratch database `$ alembic upgrade head`
7. Commit your changes in `.../models` and the added files in `.../alembic/versions` to git as appropriate

[See alembic documentation](https://alembic.sqlalchemy.org/en/latest/tutorial.html) for more information on migration management and command line options, including how to downgrade the database.

## Renaming a column or table

Write a rename migration by hand. Do not use `--autogenerate` for it.

> **CAUTION:** `alembic revision --autogenerate` compares the names in the models with the names in the database. It cannot detect a rename. It writes a drop of the old column and an add of a new, empty column. If you run that migration, the data in the old column is deleted.

**NOTE:** Development and code changes involving updates to the database should be tested in scratch datasets, and only applied to the `equitable_polling_locations_prod` dataset after a code review and merge has been accepted.

1. Rename the column or table in the SQLAlchemy model in the `.../models` directory.
2. Activate conda `$ conda activate equitable-polls` (see earlier instructions)
3. Create an empty migration file: `$ alembic revision -m "A SMALL DESCRIPTION OF YOUR CHANGES HERE"`. Without `--autogenerate`, this does not connect to the database.
4. In the new file, write each rename as an `ALTER TABLE` statement in `op.execute`. Use one statement for each column. The migration tests read only the first rename in each statement.

    ```python
    def upgrade() -> None:
        config = op.get_context().config
        db_dataset = config.get_main_option('DB_DATASET')

        op.execute(
            f'ALTER TABLE `{db_dataset}.results` '
            f'RENAME COLUMN `distance_m` TO `distance`'
        )
    ```

    Write `downgrade()` with the same statements, in the reverse order and with the names swapped.
5. When a migration renames both a column and its table, rename the column first. In the other order, BigQuery does not rename the column, and it gives no error.
6. Run the migration tests: `$ pytest python/tests/migration_schema_test.py`. They check each rename against the columns that exist at that point in the migration chain.
7. Upgrade your scratch database `$ alembic upgrade head`
8. Commit your changes in `.../models` and the added files in `.../alembic/versions` to git as appropriate

> **CAUTION:** After a rename, the code and the database must match. Code with the new names does not work on a database that still has the old names, and old code does not work on a database that has the new names. This applies to model runs that upload results, and to R analysis that reads results from the database. Do not add code that reads both sets of names. Instead, do not use the new code with a database until that database is migrated. The migration also renames the columns of the rows that are already there, so old runs stay readable.

**If a rename migration stops halfway:** some columns have the new name, and Alembic has not recorded the migration. A second `alembic upgrade head` stops at the first column that is already renamed. To repair it:

1. In the BigQuery console, compare the columns of each table with the statements in `upgrade()`.
2. Run the statements that did not run, in the same order.
3. When every statement of the migration has run, record it: `$ alembic stamp THE_REVISION_ID`, with the ID of the migration that stopped. This command does not run the migration. It only records, in the `alembic_version` table, that the migration is done.
4. Run `$ alembic upgrade head` again, for any later migrations.

Examples: `025192210ae9_rename_polling_locations_to_distance_.py` renames a column and a table. `051f20a2dd9c_rename_result_distance_and_distance_type.py` renames five columns in four tables.



