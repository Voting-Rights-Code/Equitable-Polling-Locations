# Running the Program

This guide covers how to run the Equitable Polling Locations model from the command line. The model is invoked through the `run.py` wrapper, which executes scripts inside a Docker container so you don't need to manage Python dependencies yourself.

## Prerequisites

The program runs inside Docker via the `run.py` wrapper. Before running the model:

1. Install [Docker Desktop](https://www.docker.com/) and make sure it is running.
    - Give Docker the memory your work needs (Docker Desktop → Settings → Resources on Mac/Windows, or `.wslconfig` on Windows with WSL): **8 GB** runs the solver on small and mid-size counties, the R analysis, and driving distances for small states; **16 GB** for larger states; **32 GB or more**, with `ORS_XMX=16g`, for large counties and large or many-border states such as Texas. See [Memory configuration](../CONTRIBUTING.md#memory-configuration).
2. Clone this repository. It uses [Git LFS](https://git-lfs.com/) for large data files, so install Git LFS first, then run `git lfs install` once before cloning.
3. If you have access to the database, copy `settings_example.yaml` to `settings.yaml` in the project root. Else do nothing and run locally.
4. Create the requisite input files discussed in [input files](input_files.md).

See [Installation](to_install.md) for more detail.

> **Local (non-Docker) execution** is also supported via a conda environment. See [Contributing — Development Guide](../CONTRIBUTING.md#development-environment) for setup.

## Managing Secrets

`run.py` provides a `secret` command for storing and retrieving named credentials. The only registered secret today is `census` (your Census API key).

At model-run time, host-launched `run.py` resolves each secret using this precedence — **env var > OS keyring > credentials file** — and forwards it into the container automatically (the container reads `CENSUS_API_KEY`). Working **inside** the dev container? `keyring` is host-only and nothing is auto-forwarded there, but `secret set` also writes the bind-mounted `authentication_files/credentials.json`, so a single host-side `secret set` makes the value available in the container. If `git clean -fdx` removes that file, run `python run.py secret restore` on the host to rebuild it from the keyring (see [Installation — keyring backend](to_install.md#optional-keyring-backend)).

### Census API Key

The model needs a free [census API key](https://api.census.gov/data/key_signup.html) whenever it has to pull demographics or TIGER shapefiles for a county that isn't already in `datasets/census/`. If you're only re-running an existing config against data that's already on disk (or in the database), you can skip this section.

**Store the key** (one-time, interactive prompt):

```bash
python run.py secret set census
```

**Check whether the key is set** (prints a masked value by default):

```bash
python run.py secret get census
python run.py secret get census --show   # prints the raw value
```

**Remove the key from all backends:**

```bash
python run.py secret clear census
```

**Rebuild `credentials.json` from the keyring** (host-side, after `git clean -fdx` wipes the file):

```
python run.py secret restore
```

**Alternative — environment variable.** Export `CENSUS_API_KEY` instead — it takes precedence over the stored secret and is useful inside containers and CI:

```bash
export CENSUS_API_KEY=your-key-here
python run.py pull_census_data_cli TX "Tarrant County" 2020
```

See [Input Data — Census Data](input_files.md#census-data-demographics-and-shapefiles) for the full list of files pulled, and [Installation — Census API Key](to_install.md#census-api-key-optional-for-new-counties) for keyring setup and other install-time details.

## Running the Model

From the project root, run the model. There are two command line options, one to write data locally, and the other to write data to the database:
* Read/write locally: `python run.py model_run_cli -c NUM ./path/to/config/file.yaml`
* Read/write from/to database:
    * `python run.py model_run_db_cli -e ENV -c NUM config_set/config_name1 config_set2/config_name`
    * `python run.py model_run_db_cli -e ENV -c NUM config_set`
* If not all files are already stored in the cloud:
    * If the config file is not stored on the cloud:
        * Run `python run.py db_import_config_cli <./path/to/config/file>`.
        * See [database](database.md) for more details.
    * If the potential locations file is not stored on the cloud:
        * Run `python run.py db_import_potential_locations_cli <list of locations>`
        * See [database](database.md) for more details.
    * If the driving distances file is needed but not stored on the cloud:
        * Run `python run.py db_import_driving_distances_cli <census year> <list of locations>`
        * See [database](database.md) for more details.
    * If the appropriate [intermediate dataset](intermediate_datasets.md) does not exist:
        * Run `python run.py db_import_distance_data_cli <census year> <list of locations> -t <distance type>`. Add `-d` to use driving distances. If a location has driving distances from more than one map, both imports stop and list the map dates. Then choose one with `--map-source-date`.
        * See [intermediate datasets](intermediate_datasets.md) and [database](database.md) for more details.

## Parameters

* `-e` / `--environment` = The environment to use. For cli utilities that connect to the database, you need to select an environment. Typically this will be "prod" but others can be defined in settings.yaml in the project root directory. If an environment is not provided then you will be prompted to pick one.
* `-c` / `--concurrent` = The number of configurations to run concurrently (default = 1). If more than one is set then multiple model runs can potentially be completed quicker depending on the resources available on your computer.
* path to config file accepts wild cards to set of sequential runs
* config_set and config_name refer to the fields in the config data.
    * To run all the config_names associated to a config_set, just enter the config_set
* To write files locally while using `model_run_db_cli`, use the flag `-o csv`
* `--allow-uncommitted` (only `model_run_db_cli`) = Write to the database from code that is not committed. Use it for writes to scratch DBs only. Without this, a run in the database records the git commit of its code, and stops immediately if a file in `python/` has uncommitted changes. With this flag the run continues, and the recorded commit hash ends in `-uncommitted`.
* `-v` / `--verbose` for extra logging. Stackable: `-v` for verbose output, `-vv` to also enable function timers.
* `-L` / `--logdir` to specify the log file directory (default: `./logs`). When running concurrently (`-c > 1`), logs go to files only to avoid interleaved output.


## Examples

Default execution:\
```python run.py model_run_db_cli -h```

To run all configs in the config_set `Gwinnett_County_GA_driving_no_bg_no_ed_configs`, from the database, parallel processing 4 at a time:\
```python run.py model_run_db_cli -c4 Gwinnett_County_GA_driving_no_bg_no_ed_configs```

To run all configs in the config_set `Gwinnett_County_GA_driving_no_bg_no_ed_configs` locally, one at a time, with extra logging printed to the console:\
```python run.py model_run_cli -vv datasets/configs/Gwinnett_County_GA_driving_no_bg_no_ed_configs/*.yaml```

To run only the config `Gwinnett_County_GA_driving_no_bg_no_ed_14` from the database:\
```python run.py model_run_db_cli Gwinnett_County_GA_driving_no_bg_no_ed_configs/Gwinnett_County_GA_driving_no_bg_no_ed_14```


***NOTE: BEWARE OF CAPITALIZATION***
Both Gwinnett_G**A**_configs/Gwinnett* and Gwinnett_G**a**_configs/Gwinnett* will run on Windows. However, due to string replacement work in other parts of the programs, the former is preferred.

## Generating driving distances

The solver consumes driving-distance CSVs at `datasets/driving/<Loc>_<ST>/<Loc>_<ST>_driving_distances_<map date>.csv`. The `generate_driving_distances_cli` script builds those CSVs from existing project data (TIGER block centroids + the `<Loc>_<ST>_potential_locations.csv` already used by the solver) by routing every origin × destination pair through a locally-hosted OpenRouteService (ORS) container. **USAGE NOTE:** This CLI is designed to only take local config, `<Loc>_<ST>_potential_locations` and census files, not to read from the database or make census pulls. See [input_files.md](input_files.md) for more information on generating or obtaining these files.

```bash
python3 run.py generate_driving_distances_cli \
  -l datasets/configs/<config_set>/<config>.yaml
```

The state is derived automatically from the config's `location:` field
(`<Name>_<ST>` convention, e.g. `Gwinnett_County_GA` → `georgia`). When using
the `testing` fixture pass an explicit `--testing` override:

```bash
python3 run.py generate_driving_distances_cli --testing \
  -l datasets/configs/testing/testing_config_driving.yaml
```

The first driving run for a state is slow: it downloads a one-time ~13 GB full-US OpenStreetMap extract, clips a state+50 km buffered extract from it (`osmium`), then ORS builds its routing graph (~20-30 min for a large state). Subsequent runs reuse the cached extract and graph (~30s startup). The CLI auto-spawns ORS at the start and tears it down at the end; pass `--keep-ors-running` to leave it up across multiple invocations.

**The image must contain `osmium`.** From the host, `run.py` runs the clipping step in a fresh container from the local image. The image needs `osmium-tool`, which the Dockerfile added with the driving-distance tools (#321). An older image stops with "osmium not found on PATH". Rebuild the image with the procedure under "Rebuilding after `.devcontainer/Dockerfile` or `environment.yml` changes" in the [Dev Container](../CONTRIBUTING.md#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development) section of CONTRIBUTING.md. It tests the new image before it replaces the one in use.

**A new map gives a new CSV.** The map date in the file name is the date of the OpenStreetMap data in the routing graph. So distances from two maps are never mixed in one file. A run of the CLI with a new map fetches every distance for the location again, and keeps the old file. A model run uses only the map that its config gives in `map_source_date`. So the CLI stops before it fetches anything if that date is not the date of the graph, and prints the date to put in the config. States that were built before the state map kept its date have no date. Their CSVs have no date in the name, and their configs have `map_source_date: null`, which is the default.

State slugs are full Geofabrik names (`georgia`, `new-york`, `district-of-columbia`); see `python/utils/ors_setup.py` for the full list.

### Unroutable origins fail the run

Every populated census block needs a real driving distance and driving time for the solver to run, so an origin ORS cannot route is an error, not a warning. When any origin is unrouted, the CLI still writes the CSV with everything that was successfully computed (completed work is never lost), then **exits non-zero** and prints each missing origin with its id and lat/lon. Fix the underlying data (typically a bad block centroid) and rerun — the resume logic reads the existing CSV and fetches only the pairs that are missing or incomplete. A row patched into the CSV by hand counts as done on the next run only when both `distance_m` and `duration_s` are filled in; a row with either value blank is sent to ORS again. The check covers only the pairs that this run requests: every census block to every place in `<Loc>_<ST>_potential_locations.csv`. Rows for other pairs, such as a polling location that was removed, stay in the CSV, and the CLI prints how many there are. Note the check is origin-level: an origin that routes to some destinations but not others is not flagged here; that gap is caught downstream at model-run time. TODO: update after #338 is implemented.

### Block-group centroids are not routed

The CLI does not route block-group centroids, because there are too many. So a config with `driving: true` must list `bg_centroid` in `bad_types`. Without it, the config stops with an error when it is loaded, from a YAML file or from the database.

Some delivered configs do not follow this rule. Examples are the Madison "potential" driving sets, which allow centroids, and the two DeKalb "penalize_bg" driving sets, which penalize them. Their driving distances were calculated outside this repository, and they included centroids. These configs no longer load. Their results stay in the database. To route centroids again would be a new feature.

### Driving files made before durations were added

Older driving-distance CSVs have three columns: they have `distance_m` and no `duration_s`. A `driving_time` run on data built from one of them stops with a message that names `duration_s`. To add the durations:

1. Run `generate_driving_distances_cli` again with the same config. Every row without a duration counts as not fetched, so the CLI routes every pair again and rewrites the CSV with all four columns. This takes as long as a first run for that county. The distances are replaced too, and they can change, because the map data can be newer than the data that made the old file. So the results of a `driving_distance` run can change after an upgrade.
2. Delete the cached distance files for the location: `datasets/polling/<Loc>_<ST>/<Loc>_<ST>_driving_distances_<year>.csv` and `..._<year>_log.csv`, and the same names with a map date after the year. A model run, local or database, uses these files when they exist, so without this step it keeps the old data. Do this on each machine that has them.
3. For database runs, import the new driving distances and build the distance data again, as described in [database.md](database.md): `db_import_driving_distances_cli`, then `db_import_distance_data_cli` with `-d`.


### Manual lifecycle (debugging / repeated experiments)

If you want ORS up persistently:

```bash
python3 run.py build_buffered_extract_cli georgia   # one-time per state: builds georgia-buffered.osm.pbf
python3 run.py ors_up_cli georgia
# ... run generate_driving_distances_cli or curl directly ...
python3 run.py ors_down_cli
```

`ors_up_cli` boots ORS on the state's **buffered** extract (`<state>-buffered.osm.pbf`). That extract must already exist — `ors_up_cli` exits with an error if it doesn't, so build it first with `python3 run.py build_buffered_extract_cli <state>` (the `generate_driving_distances_cli` orchestrator does this automatically). It then spawns the ORS container and waits for the health endpoint.

### Building the matrix inside the container

With ORS already running (started by hand as above), build the driving distances **from inside the dev container** — a VS Code terminal in the container, or `docker compose -f .devcontainer/docker-compose.yml run --rm app bash`:

```bash
python3 run.py generate_driving_distances_cli \
  -l datasets/configs/<config_set>/<config>.yaml
```

`run.py` works inside the container too: it detects it is containerized and runs the matrix step directly, **without** the host-side ORS orchestration — so it won't try to start or stop ORS; it just uses the instance you brought up by hand. No `--server` flag is needed either: the container is preconfigured with `ORS_URL=http://ors:8082/ors/v2/matrix/driving-car` and shares a Docker network with the ORS container, so it reaches ORS by service name. (ORS listens on `8082` internally; the `localhost:8080` default noted below applies on the **host**, where compose publishes `8080 -> 8082`.) This is also why `ors_up_cli` / `ors_down_cli` stay host-only.

### Switching states

ORS loads one extract per container. Each state has its own bind-mounted
graph cache directory under `datasets/ors_graphs/<state>-buffered/`, so switching
states is just:

```bash
python3 run.py ors_down_cli
python3 run.py build_buffered_extract_cli texas   # builds texas-buffered.osm.pbf if missing
python3 run.py ors_up_cli texas
```

ORS sees the new state's empty (or pre-built) cache directory and rebuilds
the graph automatically — no manual purge step.

To force a clean rebuild for a specific state (e.g., after refreshing the
extract), delete that state's cache directory manually:

```bash
rm -rf datasets/ors_graphs/georgia-buffered
```

If the state map and the graph come from different maps, `generate_driving_distances_cli` stops before it fetches anything. It compares the date of the map data in the two, and prints the two paths and what to delete. States that were built before the state map kept its date have no date in either file. For these, the CLI prints a warning and continues.

### Resource budget

The first driving run for a state downloads a one-time ~13 GB US OpenStreetMap extract and builds a state+50 km buffer graph. The ORS Java heap limit is set by `ORS_XMX` and defaults to **10 GB**. That is a ceiling, not a reservation: a small state such as West Virginia builds its graph inside an 8 GB Docker limit. Large border states (Texas; the 8-neighbor states) may need `ORS_XMX=16g` (or more), with Docker at 32 GB or more.

Set `ORS_XMX` in your shell **before** the run — the syntax is shell-specific, and on Windows it must be a separate command first:
- macOS / Linux / WSL (bash/zsh): inline it — `ORS_XMX=16g python3 run.py generate_driving_distances_cli -l ...` — or `export ORS_XMX=16g` once for the session.
- Windows PowerShell: `$env:ORS_XMX = "16g"`, then run the command on the next line.
- Windows cmd: `set ORS_XMX=16g`, then run the command on the next line.

(The same per-shell pattern applies to any env var, e.g. `ORS_URL`.)

Once a state's graph is loaded, ORS uses ~3–5 GB of RAM. During graph building its heap grows as needed, up to the `ORS_XMX` limit; a small state such as West Virginia stays well below the default 10 GB. A Java out-of-memory error from ORS means the heap cap is too low: raise `ORS_XMX`. An ORS container that dies with exit code 137 means Docker's memory ran out: raise Docker's limit to the heap plus a few GB for the extract step and the solver.

### Where to override the ORS endpoint

The driving CLI defaults to `http://localhost:8080/ors/v2/matrix/driving-car`. Overrides, in precedence order:
- CLI flag: `--server http://...` on `generate_driving_distances_cli`.
- Env var: `ORS_URL=http://...`.

The `ors_up_cli` and `ors_down_cli` commands are **host-only** — they need access to the host's Docker daemon. From inside the dev container they refuse with a clear message. `generate_driving_distances_cli` from the host auto-orchestrates the lifecycle (so the `ors_up_cli`/`ors_down_cli` calls happen for you); from inside the container it only speaks HTTP and assumes ORS is already running.

