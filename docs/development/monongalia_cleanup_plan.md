# Monongalia cleanup plan

What's left before `delivery/Monongalia_County` goes to `dev`. Git and the PRs hold
the history; this file holds only what is still to do and what is still live.

Checked against `origin` on **2026-12-21**. Re-check before acting if time has passed.

**Working plan, not documentation.** The precinct workflow docs PR (#400, step 7) deletes it.

> **Do not rebuild the dev container yet.** The container PR (#397), in `dev` since
> 2026-12-20, moves the container to Python 3.12. The rebuild is a step in the
> driving-time plan (`docs/development/driving_time_cleanup_plan.md` on
> `feature/driving-time-metric`), between its steps 6 and 7. That step is in PR #399
> until the PR merges. One rebuild covers every branch on a machine. This epic must do
> its interim `dev` merge first; see "Before step 1". Until the rebuild, if VS Code
> offers **Rebuild Container** after a pull, decline it.

## Where things stand

- The epic holds the precinct pipeline and the storage chain (#332, #341, #343, #378,
  #381).
- It is behind `dev` by the pandas PR (#396) and the container PR (#397).
- One PR is open against it: #400, the precinct workflow docs, as a draft. It merges
  last; see step 7.
- It cannot produce driving-time results: see "Where the Monongalia model inputs came
  from".

## Order of work

Two tracks run side by side, then meet at step 1.

**Track D: the driving-time epic** (`feature/driving-time-metric`)

Track D maps to the order of work in `docs/development/driving_time_cleanup_plan.md`
on that branch: D1 is its step 1, D2 is steps 2–7, D3 is step 8, and D4 is step 9.

- **D1. Done 2026-12-06 (#384).** The Monongalia driving-time config template, and
  `metric:` in every tracked template.
- **D2.** Finish the driving-time epic, including #307 (the column rename: solver,
  `results` table and the R readers of results). Done: #229 (#384, #393), #392
  (#394), #231 (#398). Left, in order:
  1. #234, in PR #399.
  2. Merge `dev` into the driving-time epic.
  3. A small PR for pandas 2.2.
  4. Rebuild the dev container. It needs the interim `dev` merge of this epic.
  5. #307. Work started on 2026-12-20, on a branch cut from the #234 branch.
- **D3.** Rerun Monongalia on the DB path, after #307. Import the configs (generated
  from the D1 template), potential locations and driving distances, then run
  `model_run_db_cli`. The July 13 results use the old `distance_m` name, so they go
  stale when #307 lands, whether or not they exist locally.
- **D4.** Driving-time → `dev`.

**Track M: Monongalia work that does not need driving-time** (on this epic)

- **M1. Done 2026-12-12 (#381).** The deliverable folder (#380 parts 1 and 2).
- **M2.** #340 Follow-up 3: the flagged-precinct layers upload from
  `flag_state_provided_precincts.r`; the 2A/2B PNG is uploaded by hand and its
  object path posted on #340.
- **M3.** #340 Follow-up 2, first half: the route geojson joins the main run's upload.
  The route-fetch script needs the column fix in `665bba75`, which is on this epic
  and waiting for review on #400.

**Last:** #377, the precinct workflow docs, is written and open as PR #400. Merge it
last, at step 7: its guide describes work that M2, M3 and steps 3 to 6 still change.

**Before step 1: an interim `dev` merge.** This can be done now: the container PR (#397)
is in `dev`. It must be done before the container rebuild in the driving-time plan,
because the tests of this epic do not pass on the new image without it. A plain merge
is safe while `dev` has no driving-time code. Check first that
`git grep metric origin/dev -- python/solver/model_config.py` prints nothing. Step 1's
guard is needed only after D4. A trial merge of `dev` at `48d718d5` on 2026-12-21 had no
conflicts.

**Then, in order**

1. **`dev` → this epic, with a guard.** Needs D4. On 2026-07-12 the epic merged the
   driving-time commits through `fix/anomally_flagging`, and reverted them on 07-13
   (`1fc586e6`). A plain merge keeps that revert: a dry run on 2026-11-28 dropped
   every `metric` reference from `model_config.py` and `model_run.py`, without a
   conflict. Take `dev`'s version of the driving-time files during the merge, then
   check that
   `git diff dev delivery/Monongalia_County -- $(git show --name-only --format= 1fc586e6)`
   is empty. That covers the 44 files that the July revert changed, not only
   `python/solver/`: the database migration and models, utils, scripts, tests,
   configs, docs, `Dockerfile` and `renv.lock`. If a file differs, check whether the
   difference is Monongalia work or a lost driving-time change. (Chad, 2026-12-20.)
2. **#403, the precinct part of the column rename (#307).**
   `flagged_optimized_distant_blocks()` (`precinct_shape_functions.r`) calculates
   `duration_min` as `distance / 60`, and the TODO goes. `distance_m` and
   `weighted_dist` leave the two `optimized_distance_flagged_blocks_*` CSVs, because
   the results no longer have them.
3. **#379, DB inputs.** `extract_precincts.r` reads the D3 run from the DB and
   records its `model_run_id`. Decide whether the git copies from #378 stay (and get
   refreshed from D3 for CSV mode) or go, per #379 section C.
4. **Final run, in DB mode.** Merge `dev` in again if it has moved, then run
   `extract_precincts.r Monongalia_County_WV.r` with ORS up. This is the first
   upload to the real bucket. It regenerates the four `*_optimized_*` heat maps,
   where 55 zero-population blocks change destination from what was delivered.
   ADR 0003 records why.
5. **Verify the bucket.** Under
   `precinct-distance-analyses/Monongalia_County_WV_precinct_analysis/distance_analysis/<datestamp>/`:
   every output, the route geojson, and `analysis_manifest.yaml`, with every
   manifest entry matching an object. Do not start step 6 until this is confirmed.
6. **Cleanup PR** (#340 Follow-up 2, second half: outputs out of git):
   - Narrow the `.gitignore` rule `!precinct_analysis_outputs/**/*` to the two
     reconciliation files, which hold human decisions rather than run output:
     `location_precinct_mismatches.csv` (hand-reviewed each round; its git history
     is the only record of past rounds) and `precinct_polling_location_crosswalk.csv`
     (built from the mismatches by `Monongalia_reconciliation.r`, read back by
     `extract_precincts.r`). Their long-term home is #372.
   - `git rm --cached` the other outputs, including the geojson.
7. **Precinct workflow docs** (#377, PR #400), the last merge into this epic. Before
   it merges, update `docs/one_off_analyses/precinct_analysis.md` for what has landed:
   - "Inputs": the potential locations, driving distances and optimization results
     come from the DB (#379, step 3). So does the model config that the route-fetch
     script reads.
   - "Outputs": the sentence that says the outputs are also in git (step 6).
   - "Where the deliveries go": the flagged precincts and the route geojson upload
     (M2, M3).
   - "Single deliveries": the bucket path of the 2A/2B PNG (M2).
   - Delete this file in the same PR.
8. **This epic → `dev`**, with a merge commit. The cleanup lands first, so the
   outputs never reach `dev`'s tree. Step 1's check is what stops this merge
   deleting `metric` support from `dev`.
9. **Close the tickets** listed under "Tickets to close by hand".

## Must land

| Ticket | What | Step |
|---|---|---|
| #340, Follow-up 3 | Flagged-precinct layers upload; 2A/2B PNG uploaded by hand, path posted on #340. | M2 |
| #340, Follow-up 2 | Route geojson joins the upload (M3); outputs leave git (step 6). | M3, 6 |
| #307 | `results.csv`'s `distance_m` holds seconds for driving-time runs; #307 renames it to `distance`. In the driving-time epic. | D2 |
| #403 | The precinct analysis reads the renamed results column. | 2 |
| #379 | `extract_precincts.r` reads its model inputs from the DB or CSV, and records their `model_run_id`. | 3 |
| #377 | Document the precinct analysis workflow. Open as PR #400; merge last. | 7 |

Decided, so not on this list: the optimization run stays required (#340, 2026-11-28).

## Where the Monongalia model inputs came from

This epic cannot produce the driving-time results `extract_precincts.r` reads: it has
no `metric` support. They came from the driving-time epic. Git does not record this,
because the files are gitignored; the evidence is the local reflog and `logs/`, on
Susama's machine only.

- **Configs:** `Monongalia_County_WV_metric_driving_distance.yaml` and
  `..._metric_driving_time.yaml`, generated 2026-07-05 from
  `config_template_Monongalia_log_drive.yaml_template`. That template is on
  `feature/driving-time-metric` (#384), not on this epic. The generated `.yaml` files
  are not in git.
- **Driving distances and solver runs:** 2026-07-13, with `feature/driving-time-metric`
  checked out at `19c4258e`. Distances 10:40–10:50 UTC, solver runs 11:57–11:59 UTC.
- **Into git:** the results and driving distances were committed to this epic on
  2026-11-08 (`b0140e15`, #378) as a stopgap copy.

D3 replaces these results with a run recorded in the DB.

## Related, not blocking

- #372: where the hand-reviewed reconciliation CSVs live long term.
- #373: output filenames with spaces.
- #374: `deprecated/` and `testing_model_functionality/` scripts cannot run.

## Known issue during the run

**#339.** `pytest` fails
`buffered_extract_test.py::test_buffer_polygon_contains_and_grows_state` with
`Permission denied` on `datasets/openrouteservice/`. This work does not cause it;
do not chase it. `sudo chown -R vscode datasets/openrouteservice` clears it locally.

## Tickets to close by hand

GitHub closes a ticket from a PR only when the PR merges into `main`, so these stay
open although their work is on the epic. Ticket (PR that landed it):

#266 (#278), #267 (#280), #268 (#300), #269 (#292), #270 (#293), #271 (#306),
#272 (#275), #276 (#329), #277 (#300), #282 (#284), #297 (#301), #298 (#301),
#376 (#378), #380 (#381).

**Confirm before closing:** #283 (`Monongalia_73` shows zero population). #285 flags
the case, but the winner-take-all block assignment that causes it is unchanged. Close
it only if flagging was the intended fix.
