# Analysis storage

An R analysis script can upload its outputs (maps, plots, CSVs) to a Google Cloud Storage bucket. Each upload includes a manifest, `analysis_manifest.yaml`, that records what the run produced and what it was built from. The code is in `R/result_analysis/utility_functions/storage.R`.

Two kinds of work use it:

1. The optimization output analysis, `Basic_analysis.r`. See [result_analysis.md](result_analysis.md). This is the main pattern.
2. One-off analyses. See [one_off_analyses/](one_off_analyses/README.md). One that builds on `Basic_analysis.r`, such as the Tarrant closure analysis, uses the main pattern. One that does something different, such as the Monongalia precinct analysis, adds two things; see [One-off analyses](#one-off-analyses).

The shared bucket can be browsed in the [Google Cloud Storage](https://console.cloud.google.com/storage/browser/equitable-polling-analysis;tab=objects?forceOnBucketsSortingFiltering=true&project=equitable-polling-locations&prefix=&forceOnObjectsSortingFiltering=false) console, if access is granted.

**Access:** the analysis can write to any Google Cloud Storage bucket you have write access to — point `STORAGE_BUCKET` at one you control. If you'd prefer to use the Voting Rights Code shared `equitable-polling-analysis` bucket, reach out to a Voting Rights Code team member and we can grant access on request. (Read access to the project's BigQuery datasets is a separate grant; see [Database Access](database.md#database-access).)

## Signing in

Authentication happens via the [`googleCloudStorageR` R library](https://CRAN.R-project.org/package=googleCloudStorageR). Before running the R analysis you need GCP Application Default Credentials. gcloud is pre-installed in the dev container — run the following from the container's integrated terminal:

```
gcloud auth application-default login --no-launch-browser
```

gcloud prints a URL; open it in your host browser, approve, copy the returned verification code, and paste it back. Credentials persist in the `gcloud-config` docker volume across container rebuilds.

If you're running R outside the dev container, install [gcloud](https://cloud.google.com/sdk/docs/install-sdk) on your host and run the same command there (without `--no-launch-browser` if you have a local browser).

## The main pattern: Basic_analysis.r

Three settings decide where a run's files go: two in the config, one in the script.

In the config, e.g. `Basic_analysis_configs/Berkeley_County_original.r`:

```R
STORAGE_BUCKET = 'equitable-polling-analysis'
CLOUD_STORAGE_ANALYSIS_NAME = paste(ORIG_CONFIG_FOLDER, 'HISTORICAL')
# = "Berkeley_County_SC_original_configs HISTORICAL"
```

In the script, `scripts/Basic_analysis.r`:

```R
source('R/result_analysis/utility_functions/storage.R')
STORAGE_BASE_DIR = "equitable-polling-locations-analyses"

# ... the plot and map functions record each file as they save it ...

upload_graph_files_to_cloud_storage()   # once, at the end
```

A run with the Berkeley config uploads to:

```text
equitable-polling-analysis/
└── equitable-polling-locations-analyses/
    └── Berkeley_County_SC_original_configs HISTORICAL/
        └── 20261120-143000/                            one folder per run (UTC)
            ├── analysis_manifest.yaml
            └── Berkeley_County_SC_original_configs/    the plots and maps, as saved under result_analysis_outputs/
```

Each run gets a new datestamp folder, so earlier results are never overwritten. The manifest lists the uploaded files and the configs and model runs the analysis read.

## One-off analyses

A [one-off analysis](one_off_analyses/README.md#two-terms) is a full analysis outside the optimization output analysis. If it builds on `Basic_analysis.r`, as the Tarrant closure analysis does, it uses the main pattern and nothing more. If it does something different, as the Monongalia distance analysis (`scripts/extract_precincts.r`) does, its deliveries must be traceable to the input data they were built from. So it uses the main pattern plus two additions:

1. **A deliverable folder.** One analysis can produce several deliverables (the distance analysis, the flagged-precinct layers), so a one-off adds a folder that names what is delivered. The script sets it near the top:

    ```R
    STORAGE_BASE_DIR <- "precinct-distance-analyses"
    set_cloud_storage_deliverable("distance_analysis")
    ```

    The name must be listed in `KNOWN_DELIVERABLES` in `storage.R`; a name that isn't stops the run at once, so a typo can't create a stray folder. To add a new deliverable, add its name to that list.

2. **A record of its input files.** The main pattern reads model results by config, and the manifest already records those configs. A one-off also reads other files (shapefiles, CSVs, census tables), so the script registers each one just before reading it:

    ```R
    add_source_to_graph_file_manifest("driving_distances", driving_distance_path)
    add_census_source_to_graph_file_manifest("census_p3", p3_file_path, LOCATION, CENSUS_YEAR)
    ```

    How each input is recorded depends on where it lives:

    | Input | What the manifest records | Uploaded? |
    |-------|---------------------------|-----------|
    | In git | Its path and the commit of the run | No: the commit is enough to get it back |
    | Not in git | Its path | Yes, a copy goes to `sources/` (folders must be in git) |
    | Census data | Its path, location and census year | No: the location and year are enough to get it back |

    If an input in git has uncommitted changes, the run stops, because the manifest would point to a commit that does not contain the file actually used. Commit the file and run again; this includes files an earlier script wrote that this one reads. The upload also stops if the checkout moves to a different commit (e.g. a pull) while the run is going.

    For testing only, set `ALLOW_UNCOMMITTED_SOURCES <- TRUE` before registering inputs. The run then continues and marks those inputs `uncommitted: true` in the manifest. Don't commit a script with this set, and don't deliver results from such a run: its manifest can't reproduce them.

A run of the Monongalia distance analysis uploads to:

```text
equitable-polling-analysis/
└── precinct-distance-analyses/
    └── Monongalia_County_WV_precinct_analysis/
        └── distance_analysis/                  the deliverable folder
            └── 20261120-143000/
                ├── analysis_manifest.yaml
                ├── Monongalia_County_WV/       the maps and CSVs
                └── sources/                    only if an input is not in git
```

### Single deliveries

A [single delivery](one_off_analyses/README.md#two-terms) is uploaded by hand, to its own deliverable folder under the analysis name. It has no manifest, and its name is not in `KNOWN_DELIVERABLES`. Record its bucket path in the analysis guide, under "What was delivered". A regular deliverable, such as the flagged precincts, can also be uploaded by hand. It then needs a manifest, written by hand.

For example, the image of Monongalia precincts 2, A and B goes to:

```text
equitable-polling-analysis/
└── precinct-distance-analyses/
    └── Monongalia_County_WV_precinct_analysis/
        └── precinct_2_a_b_split/               the deliverable folder
            └── <datestamp>/
                └── precinct_2_a_b_split.png
```

## Reference: the storage constants

```text
<STORAGE_BUCKET>/
└── <STORAGE_BASE_DIR>/
    └── <CLOUD_STORAGE_ANALYSIS_NAME>/
        └── <CLOUD_STORAGE_DELIVERABLE>/     one-off analyses only
            └── <datestamp>/
```

| Constant | Set in | Example (Basic_analysis.r) | Required |
|----------|--------|----------------------------|----------|
| `STORAGE_BUCKET` | config | `equitable-polling-analysis` | yes |
| `STORAGE_BASE_DIR` | script | `equitable-polling-locations-analyses` | yes |
| `CLOUD_STORAGE_ANALYSIS_NAME` | config | `Berkeley_County_SC_original_configs HISTORICAL` | yes |
| `CLOUD_STORAGE_DELIVERABLE` | script, via `set_cloud_storage_deliverable()` | not set (one-offs only, e.g. `distance_analysis`) | no |
| `KNOWN_DELIVERABLES` | `storage.R` | the allowed deliverable names | — |
| `ALLOW_UNCOMMITTED_SOURCES` | script, testing only | `FALSE` | no |
