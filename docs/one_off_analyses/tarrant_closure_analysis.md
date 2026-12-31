# Tarrant closure analysis

Upon seeing Tarrant county closures, VRC asked whether Tarrant County, TX, closed polling locations in 2025 and 2026 at a higher rate where more Latine potential voters live. For each location, we measured how many Latine and White potential voters the location served. We then modelled the probability of closure from those numbers. We did the same for the 215 locations that the optimization model selects without race as an input. Among locations of similar size, those that served a higher share of Latine potential voters were more likely to close in 2025 and under the proposed 2026 list. The enacted 2026 list shows a weaker pattern in the same direction. The locations that our model selects do not show it. At the same size, the White share of potential voters shows no clear effect. Analysis was shown to multiple parties, including LULAC and Texas Civil Rights Project. This is a pro bono investigation.

## The question

The question is whether vote centers serving white potential voters were less likely to be closed than other vote centers in 2025 and whether those serving more Latine populations were more likely to be closed. Further, if there are demographic differences, do they persist through the 2026 polling location changes.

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

We do this in both levels and shares:
1. **Levels.** The script uses the number of Latine and White potential voters that each location serves. Larger locations serve more of both groups, and are less likely to close, so the levels partly measure the size of the location.
2. **Shares.** A separate logistic regression, which is not in the script, uses the Latine share of the potential voters and holds the size of the location fixed: ```dropped ~ hispanic / population + log(population)```. Here `/` is division. The same regression was run with the White share.

Outputs:
Graphs of each model comparing 
* 2026 actual and proposed sites against 2025 and 2024 openings
* 2025 against 2024 openings
* Model 215 locations against 2024 openings

## Choices and limits

1. **One location name is changed by hand.** The 2025 data names one location "Volante of Grapevine". The 2024 and 2026 data name it "Dancing River By Volante Senior Living". The script changes the 2025 name to the later name. Without this change, the location counts as a closure after 2024. If another location changes its name in new data, it needs the same change.
2. **The enacted 2026 list is one location short.** The county's list has 224 locations. Our data has 223. See the proposed-vs-enacted ticket (#354).
3. **The regression does not show why a location closed.** It shows where closures were more probable. It does not show the reason for a closure, or the intent of the county.

## What was delivered

We delivered multiple tranches of results to LULAC in the months leading up to the election. The results were analysis based on the output of the closure and basic analysis graphs.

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
| The config of the basic analysis | `R/result_analysis/Basic_analysis_configs/Tarrant_County_original_and_fair_capacity_2.r`, in git | Step 1 |
| The model configs | `datasets/configs/Tarrant_County_TX_original_configs_capacity_2/` and `datasets/configs/Tarrant_County_TX_fair_capacity_2/`, in git for 2024, 2025 and the 215-location run | Step 1 |
| The result CSVs | `datasets/results/Tarrant_County_TX_results/`, in git for 2024, 2025 and the 215-location run | Step 1 |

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