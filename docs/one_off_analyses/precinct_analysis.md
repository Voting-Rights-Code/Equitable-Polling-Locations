# Precinct analysis

Monongalia County, WV, asked how many potential voters live far from their polling location, and whether a better assignment would bring them closer. We measured the drive time from every census block to its polling location under the current precincts, and again under the model's optimal assignment. Before we could do that, we had to fix the places where the state's precinct map and the county's precinct list disagree. Delivered to the county in July 2026.

Under the current precincts, 5,280 of the 88,063 potential voters (6.0%) live more than 15 minutes from their polling location, and 2,022 (2.3%) live more than 20 minutes away. The model's assignment shortens the longest drive from 47 to 34 minutes, but it puts more potential voters over both limits: 6,071 (6.9%) and 3,766 (4.3%). The model also limits how many potential voters each location can serve. See [Choices and limits](#choices-and-limits).

## The question

In order to be informed ahead of future redistricting, the county wanted to know more about how far potential voters have to travel to the polls. It asked two questions in July 2026:

1. Which census blocks are more than 15 or 20 minutes' drive from their assigned polling location, under the current precincts?
2. Which blocks are that far under the model's optimal assignment?

The comparison between the two answers shows how the long drive times change when the model assigns potential voters to the polling locations.

## How we answer it

We measure distances for the voting age population for each census block. 

1. **Which precinct a block belongs to.** Each polling location is supposed to belong to a precinct. Assign the blocks to the precinct where the majority of the area lies.
2. **Which polling location.** Each precinct has one polling location. Associate each block to this location.
3. **Which polling location, under the model.** The model assigns each populated block to the location that it chooses. A block with no population gets the location of its nearest neighbour, so that the map has no gaps.
4. **How long the drive is.** The drive time from each block to each potential polling location comes from the same driving-distance matrix that the model uses.
5. **What counts as far.** A block is flagged when its drive time is more than 15 minutes, and again for more than 20 minutes.

We then compare the flagged blocks under the two assignments, indicating the population size in maps. We also plot population density against drive time for each census block group.

## The process

```text
State precinct map ──┐
                     ├─> 1. Assign blocks ─> 2. Compare with ─> 3. Review with ─> 4. Measure and map
Census blocks ───────┘      to precincts       county list         the county          drive times
                                 │                                                         │
                                 v                                                         v
                       layers of blocks and                                  heat maps, flagged-block
                       precincts to review                                   tables, density graphs
```

### 1. Assign blocks to precincts

Census blocks and precincts do not line up exactly. A precinct boundary can cut through a block. Each block gets the precinct that covers the largest part of it.

Some assignments are uncertain, so we flag them for a person to look at:

1. Blocks where the chosen precinct covers between 50% and 90% of the block.
2. Every block and precinct pair where the precinct covers between 5% and 95% of the block.
3. Precincts with no population.
4. Populated blocks whose precinct has no polling location.

### 2. Compare the state's precinct map with the county's list

We use two sources. The state gives the precinct map: the outline of each precinct, and its polling location. The county gives a list of its precincts and the polling location of each. We treat the county list as correct.

The two sources disagreed. A precinct can be in one source and not in the other, or in both with different polling location names.

### 3. Review each disagreement with the county

A person looked at each disagreement, checked it with the county where needed, and recorded one of three decisions:

1. **Rename.** The same precinct and the same building. Only the name differs, for example a spelling difference.
2. **Split.** The county divides one state precinct into two for administration. Both parts use the outline of the state precinct.
3. **Drop.** The county does not recognize the precinct.

The decisions for Monongalia, made on 2026-07-09:

1. Precincts 16, 23, 25, 36 and 74 had spelling or wording differences for the same building. Renamed.
2. Precinct 44 was not a spelling difference. The state assigned it to "Granville Fire Dept Bingo Hall Station 2". The county assigned it to "Town of Granville Social Hall", a different building. The county confirmed its version. Renamed to the county's building.
3. Precincts 2A and 2B both vote at Morgantown High School. The county created them from state precinct 2 for administration. Split: both use the outline of precinct 2.
4. Precincts A and B have no population and no polling location in the state map. Dropped.

To ask the county about precinct 2, we sent an image of precincts 2, A and B. See [Single deliveries](#single-deliveries).

### 4. Measure and map the drive times

With every block assigned to a polling location, we flag the far blocks under both assignments, and draw the maps and graphs. All maps share one colour scale, so that the current and optimal maps can be compared directly.

## Choices and limits

1. **Largest-overlap assignment.** A block that a precinct boundary cuts through goes to one precinct only. Its potential voters may in fact be split between two precincts. The flagged layers from step 1 show where this matters.
2. **The county list is treated as correct.** Where the two sources disagree, the county's version wins, after review.
3. **Fixed thresholds.** The thresholds of 15 and 20 minutes come from the contract with the county. The colour scale of the maps starts at 15 minutes.
4. **Blocks with no population, under the model.** They get the location of their nearest neighbour. This affects only the outlines on the optimal maps, not any drive time or count. The current code draws these outlines differently from the maps that were delivered. A rerun therefore does not reproduce the delivered optimal maps exactly. See [ADR 0003](../development/decisions/0003-Solver-precinct-outlines-differ-from-what-was-delivered.md). It names the commit that made the delivered maps.
5. **West Virginia only.** The scripts read the column names of the West Virginia precinct map. Another state's map may need changes.
6. **A capacity limit, under the model.** Each polling location can serve at most 1.2 times the average number of potential voters, which is about 4,400. Under the current precincts, the busiest location serves 8,959. To stay within the limit, the model can send potential voters to a location that is farther away. This is a likely reason why more of them are over 15 and 20 minutes under the model. This analysis does not test that.

## What was delivered

| Deliverable | What it shows | Question it answers |
|---|---|---|
| Distance analysis | 8 heat maps of drive time: current and optimal assignment, 15 and 20 minutes, by block and by population. 4 tables of flagged blocks. 2 graphs of population density against drive time. | Questions 1 and 2 |
| Flagged precincts | 3 map layers of uncertain block assignments and odd precincts, from step 1. A later version has a fourth layer. | The review in steps 1 to 3 |
| Long drive routes | The driving route for each populated block that is more than 30 minutes from its polling location | Where the longest drives go |

The files are in the bucket `equitable-polling-analysis`, under `precinct-distance-analyses/Monongalia_County_WV_precinct_analysis/`:

| Folder | What it is |
|---|---|
| `distance_analysis/20260716-224324/` | First delivery of the distance analysis |
| `distance_analysis/20260727-012326/` | Second delivery. The maps have the changes that the county asked for, and the long drive routes are added. The numbers are the same as in the first delivery. |
| `distance_analysis/20260731-054510/` | Corrected after the second delivery, and not sent to the county. Under the model's assignment, 634 blocks with no population have a different polling location than in the second delivery. Nothing changes for a block with population. |
| `flagged_precincts/20260716-224324/` | The flagged precincts, as delivered. This version has 3 of the 4 layers. |
| `flagged_precincts/20260731-054510/` | A later version, not sent to the county. It adds a fourth (empty) layer, `flagged_unassigned_populated_blocks.gpkg` as a check. |

We uploaded these files by hand on 2026-12-26. Each folder name is the time, in UTC, of the git commit that the files come from. The manifest in each folder was written by hand, and names that commit.

In the two deliveries, the names of the population maps contain `total_population`, for example `15_min_total_population_distance_heat_map.png`. The current code writes `population` instead.

### Single deliveries

| Delivery | What it asked | Bucket path |
|---|---|---|
| Image of precincts 2, A and B | How precinct 2 relates to 2A, 2B, A and B, so that we could decide the split and the drops in step 3 | `precinct-distance-analyses/Monongalia_County_WV_precinct_analysis/precinct_2_a_b_split/20260713-020031/precinct_2_a_b_split.png` |

## To run it again

The analysis runs from four R scripts and one Python script, all inside the dev container, from the repo root. The county config is `R/result_analysis/precinct_configs/Monongalia_County_WV.r`.

The scripts are written for Monongalia. `flag_state_provided_precincts.r` and `Monongalia_reconciliation.r` load the Monongalia config on a line in the script, so for another county, change that line, add a config in `R/result_analysis/precinct_configs/`, and copy `Monongalia_reconciliation.r` for the new county.

### Run order

This order is also in the "Standard work flow" comment at the top of `Monongalia_reconciliation.r`. Keep the two the same.

| Step | Command | What it does |
|---|---|---|
| 1 | `Rscript R/result_analysis/scripts/flag_state_provided_precincts.r` | Assigns blocks to precincts, and writes the layers to review. |
| 2 | Commit `block_precinct_assignment.gpkg` if it changed. | |
| 3 | `Rscript R/result_analysis/scripts/extract_precincts.r Monongalia_County_WV.r` | Compares the state's precinct map with the county list. Stops if they disagree. |
| 4 | Review `location_precinct_mismatches.csv`. | Records a decision for each disagreement. How to fill in the file is in the stop message of `check_poll_precinct_agreement()`, in [precinct_shape_functions.r](../../R/result_analysis/utility_functions/precinct_shape_functions.r#L300). |
| 5 | `Rscript R/result_analysis/WV_state_file_corrections/Monongalia_reconciliation.r` | Builds the crosswalk from the decisions. |
| 6 | Commit the mismatch file and `precinct_polling_location_crosswalk.csv`. | |
| 7 | `Rscript R/result_analysis/scripts/extract_precincts.r Monongalia_County_WV.r` | Applies the decisions, measures and maps the drive times, and uploads. If it stops on new disagreements, see [A second round of review](#a-second-round-of-review). |
| 8 | `python -m python.scripts.delivery_scripts.fetch_long_drive_time_routes`, with the West Virginia routing server running | Fetches the long drive routes. Run step 7 first, in the same checkout: this step reads its file `distance_flagged_blocks_20_min.csv`, which is not in git. |

If the run in step 3 finds no disagreements, it does not stop. It goes on to measure, map and upload, as if step 7 were run. Skip steps 4 to 7, and go to step 8.

The precinct 2, A and B image comes from `R/result_analysis/WV_state_file_corrections/Monongalia_question_precinct_2_a_b_plot.r`. It is not part of the run order.

`extract_precincts.r` records each input in the upload's manifest, and stops on an input in git that has uncommitted changes. That is why steps 2 and 6 commit. For a review run, set `ALLOW_UNCOMMITTED_SOURCES <- TRUE` instead, and do not deliver its outputs. The general rule is in [One-off analyses](../analysis_storage.md#one-off-analyses).

### A second round of review

The scripts support only one round of review. This is a bug. Monongalia needed one round, so its results are not affected.

If `extract_precincts.r` finds new disagreements after a review, it overwrites `location_precinct_mismatches.csv` with only the new rows. The earlier decisions are then missing, and the next run stops on the old disagreements again. Until this is fixed, copy the earlier rows from git back into the file, and then repeat steps 4 to 7.

Many counties will need more than one round. Before you use this analysis for another county, make the fix in the [second review round ticket (#432)](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/issues/432).

### What to run again when an input changes

| Input that changed | Run again from |
|---|---|
| The state precinct map, the census blocks or census table P3 | Step 1 |
| The county's precinct list, census table P4, the driving distances, the potential locations or the optimization results | Step 3 |
| The review of the mismatch file | Step 5 |

If only the optimization results changed, skip step 8. The long drive routes use the current precincts and the driving distances, not the model's assignment, so they stay the same.

### Inputs

These files come from outside the analysis. The files that one step writes and a later step reads are in [Outputs](#outputs).

| Input | Path | Source | Read by |
|---|---|---|---|
| State precinct map | `datasets/precincts/West_Virginia_20260424_wmA84_as_provided/` | git | Steps 1, 3 and 7; the precinct 2, A and B script |
| County precinct list | `datasets/precincts/Monongalia_County_WV/Precincts_by_Location.csv` | git | Steps 3 and 7 |
| Census blocks | `datasets/census/tiger/Monongalia_County_WV/` | census pull, below | Steps 1 and 8 |
| Census block groups | `datasets/census/tiger/Monongalia_County_WV/` | census pull, below | Step 7, for the density graphs |
| Census table P3 | `datasets/census/redistricting/Monongalia_County_WV/` | census pull, below | Steps 1 and 7 |
| Census table P4 | `datasets/census/redistricting/Monongalia_County_WV/` | census pull, below | Step 7 |
| Potential locations | `datasets/polling/Monongalia_County_WV/` | git | Steps 7 and 8 |
| Driving distances | `datasets/driving/Monongalia_County_WV/` | git | Step 7 |
| Optimization results | `datasets/results/Monongalia_County_WV_results/` | git | Step 7 |
| Model config | `datasets/configs/Monongalia_County_WV_driving_original_configs/Monongalia_County_WV_metric_driving_time.yaml` | not in git | Step 8, for the location and census year only |

A county's own precinct file goes in `datasets/precincts/<LOCATION>/`, as `Precincts_by_Location.csv` does for Monongalia.

To get the census files, run `python run.py pull_census_data_cli WV "Monongalia County" 2020`.

Step 3 also reads the inputs of step 7, when it finds no disagreements and goes on to the maps.

### Outputs

The scripts write every output to `precinct_analysis_outputs/Monongalia_County_WV/`, except the block assignment.

| File | Written by | What it holds | Read later by | Delivery |
|---|---|---|---|---|
| `datasets/precincts/Monongalia_County_WV/block_precinct_assignment.gpkg` | Step 1 | Each block, its precinct, and how much of the block is outside that precinct | Steps 3 and 7 | None |
| `flagged_assigned_blocks.gpkg` | Step 1 | Blocks whose precinct covers between 50% and 90% of the block | | Flagged precincts |
| `flagged_overlapping_blocks.gpkg` | Step 1 | Block and precinct pairs where the precinct covers between 5% and 95% of the block | | Flagged precincts |
| `flagged_unpopulated_precincts.gpkg` | Step 1 | Precincts with no population | | Flagged precincts |
| `flagged_unassigned_populated_blocks.gpkg` | Step 1 | Populated blocks whose precinct has no polling location | | Flagged precincts |
| `location_precinct_mismatches.csv` | Step 3, then edited by hand in step 4 | Each disagreement between the state map and the county list, and its decision | Steps 5 and 7 | None |
| `precinct_polling_location_crosswalk.csv` | Step 5 | Each renamed or dropped precinct, and its polling location | Step 7 | None |
| `distance_flagged_blocks_15_min.csv`, `distance_flagged_blocks_20_min.csv` | Step 7 | Every block, with its drive time under the current precincts, its demographics, and whether it is over the limit | Step 8 reads the 20-minute file | Distance analysis |
| `optimized_distance_flagged_blocks_15_min.csv`, `optimized_distance_flagged_blocks_20_min.csv` | Step 7 | The same, under the model's assignment | | Distance analysis |
| `15_min_distance_heat_map.png`, `20_min_distance_heat_map.png` | Step 7 | Drive time by block, under the current precincts | | Distance analysis |
| `15_min_population_distance_heat_map.png`, `20_min_population_distance_heat_map.png` | Step 7 | The same, with population shown as dots | | Distance analysis |
| `15_min_optimized_distance_heat_map.png`, `20_min_optimized_distance_heat_map.png` | Step 7 | Drive time by block, under the model's assignment | | Distance analysis |
| `15_min_population_optimized_distance_heat_map.png`, `20_min_population_optimized_distance_heat_map.png` | Step 7 | The same, with population shown as dots | | Distance analysis |
| `Monongalia_County_WV precinct_assignment avg distance.png` | Step 7 | Population density against drive time by block group, under the current precincts | | Distance analysis |
| `Monongalia_County_WV solver_assignment avg distance.png` | Step 7 | The same, under the model's assignment | | Distance analysis |
| `long_drive_time_routes.geojson` | Step 8 | The route of each populated block that is more than 30 minutes from its polling location | | Long drive routes |
| `precinct_2_a_b_split.png` | The precinct 2, A and B script | Precincts 2, A and B from the state map | | Single delivery |

Git ignores the outputs in this folder, except `location_precinct_mismatches.csv` and `precinct_polling_location_crosswalk.csv`. Those two stay in git because they record decisions that a person made. The same rule applies to every county. The delivered outputs are in the bucket: see [What was delivered](#what-was-delivered).

### Where the deliveries go

`extract_precincts.r` uploads the distance analysis to `equitable-polling-analysis/precinct-distance-analyses/Monongalia_County_WV_precinct_analysis/distance_analysis/<datestamp>/`. No script uploads the flagged precincts, the long drive routes or the precinct 2, A and B image. Upload them by hand, and record their bucket paths in [What was delivered](#what-was-delivered).
