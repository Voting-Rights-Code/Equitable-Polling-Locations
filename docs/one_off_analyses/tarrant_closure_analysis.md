# Tarrant closure analysis

Upon seeing Tarrant county closures, VRC asked whether Tarrant County, TX, closed polling locations in 2025 and 2026 at a higher rate where more Latine voters live. For each closed location, we measured how many Latine and White voters the location served before it closed. We then modelled the probability of closure from those numbers. We did the same for the 215 locations that the optimization model selects without race as an input. In all comparisons except the one against our model, we found that Latine and less white neighborhoods were more likely to have polling locations closed. Analysis was shown to multiple parties, including LULAC and Texas Civil Rights Project. This is a pro bono investigation.

## The question

The central question is a regression of whether or not a poll was closed against the independent variables of white, hispanic and the interaction of white and hispanic. Closures were computed relative to the polls open in 2024 or 2025. Closure probabilities were computed against the 2025 and 2026 locations and the model's race neutral 215 location choice.

## How we answer it

We compute linear and logistic regressions of the form:
```dropped ~ hispanic + white + (hispanic):(white)```

## The process

Inputs:
1. **Model location assignment.** The solver model assigns each census block to one of that year's polling locations. Demographics are determined by census block demographic breakdown.  
2. **Which locations closed compared to 2024 or 2025** Computed by comparing locations in a given year (or optimization model) against locations open in 2024 or 2025.

The model:
```dropped ~ hispanic + white + (hispanic):(white)```
Once run linear. Once run logistic. The assigned demographics are those from the assignments on the year when the poll was left open.

Outputs:
Graphs of each model comparing 
* 2026 actual and proposed sites against 2025 and 2024 openings
* 2025 against 2024 openings
* Model 215 locations against 2024 openings

## Choices and limits

1. **One location name is changed by hand.** The 2025 data names one location "Volante of Grapevine". The 2024 and 2026 data name it "Dancing River By Volante Senior Living". The script changes the 2025 name to the later name. Without this change, the location counts as a closure after 2024. If another location changes its name in new data, it needs the same change.
2. **The enacted 2026 list is one location short.** The county's list has 224 locations. Our data has 223. See the proposed-vs-enacted ticket (#354).

## What was delivered

Analysis based on the outputs of the closure graphs and the basic analysis graphs.

## To run it again

The analysis runs from two R scripts, inside the dev container, from the repo root. It reads from the production database, so you need read access to it, and Google credentials. See [Signing in](../analysis_storage.md#signing-in).

### Run order

| Step | Command | What it does |
|---|---|---|
| 1 | `Rscript R/result_analysis/scripts/Basic_analysis.r Tarrant_County_original_and_fair_capacity_2.r` | Makes the two output folders that step 2 writes to. It also writes and uploads its own plots. |
| 2 | `Rscript R/result_analysis/Tarrant_County_TX_closure_analysis.r` | Reads the five runs, writes the plots and tables, and uploads them. |

Step 2 stops if the output folders of step 1 do not exist. It checks only that the folders exist. It does not read any file from step 1.

### Inputs

For these inputs, "Where it is" indicates the state of the script as of writing this document. While certain output runs exist only in the database, the R configs live in git. The Polling location inputs exist both in git and the database.

| Input | Where it is | Read by |
|---|---|---|
| The precinct_distances and results outputs from the model runs | Production database, `equitable_polling_locations_prod` | Step 2 |
| The config of the analysis | `R/result_analysis/Basic_analysis_configs/Tarrant_County_original_and_fair_2026.r`, in git | Step 2 |
| The addresses of the locations | `datasets/polling/Tarrant_County_TX/Tarrant_County_TX_potential_locations.csv`, in git | Step 2 |

The five model runs, by config. The label is the name in the plot titles and the file names.

| Config | Label |
|---|---|
| `Tarrant_County_TX_original_configs_capacity_2/Tarrant_County_TX_year_2024` | `2024` |
| `Tarrant_County_TX_original_configs_capacity_2/Tarrant_County_TX_year_2025` | `2025` |
| `Tarrant_County_TX_original_configs_capacity_2/Tarrant_County_TX_year_2026act` | `2026` |
| `Tarrant_County_TX_original_configs_capacity_2/Tarrant_County_TX_year_2026prop` | `proposed` in the tables, `2026prop` in the file names |
| `Tarrant_County_TX_fair_capacity_2/Tarrant_County_TX_precincts_open_215` | `optimal` |

### Outputs

Step 2 writes the closure plots of the county's closures and the three tables to `result_analysis_outputs/Tarrant_County_TX_original_configs_capacity_2/`. It writes the two model-selection plots to `result_analysis_outputs/Tarrant_County_TX_fair_capacity_2/`. Step 1 writes its own outputs to the same two folders.

The three tables:

1. `precinct_demographics_by_year.csv`. The population of each location, by year and demographic group, with the change from 2024 to 2026.
2. `block_distance_by_year.csv`. The location of each census block in 2024, 2025 and 2026, and its distance to that location.
3. `location_population_change.csv`. The locations open in both 2024 and 2026, in order of population change, largest first.

### Where the deliveries go

Step 2 uploads to `equitable-polling-analysis/equitable-polling-locations-analyses/Tarrant_County_TX_exploration/<datestamp>/`. This is the main pattern of `Basic_analysis.r`. See [The main pattern](../analysis_storage.md#the-main-pattern-basic_analysisr). This is enough here. The analysis is an extension of the Basic_analysis work, so it does not need a separate deliverable folder. The manifest records the five model runs that the results come from.