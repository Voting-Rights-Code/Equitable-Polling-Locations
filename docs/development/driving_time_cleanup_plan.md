# Driving-time cleanup plan

What's left before `feature/driving-time-metric` goes to `dev`. Git and the PRs hold
the history; this file holds only what is still to do and what is still live.

Checked against `origin` on **2026-12-22**. Re-check before acting if time has passed.

**Working plan, not documentation.** Step 9 deletes it.

> **Do not rebuild the dev container yet.** The container PR (#397), in `dev` since
> 2026-12-20, moves the container to Python 3.12. The rebuild has its own step, between
> steps 6 and 7. Until then, if VS Code offers **Rebuild Container** after a pull,
> decline it. The current container still runs the tests after the `dev` merge.

The Monongalia epic depends on this one: its plan
(`docs/development/monongalia_cleanup_plan.md` on `delivery/Monongalia_County`) refers to this one as Track D: D1 is step 1 here,
D2 is steps 2–7, D3 is step 8, and D4 is step 9. The precinct part of #307 is a
separate ticket on the Monongalia epic (#403).

## Where things stand

- The epic holds Phases 1–4 of driving time (#228–#231) and three fixes merged by PR
  (#296, #304, #315).
- `dev` was last merged in on 2026-12-12 (`4de36a83`). Since then `dev` has gained the
  pandas PR (#396) and the container PR (#397).
- The #234 PR (#399) merged on 2026-12-22 (`313c1b23`), so `dev` can now be merged
  in. That merge is step 5, and it is next. `dev` has not changed since the container
  PR, so the conflict notes in step 5 still hold.
- No PR is open against the epic.
- Work on #307 (step 7) started early, on `feature/307-fix-source-column-semantics`,
  cut from the #234 branch.
- Known test failures, both also on `dev` and tracked there, not here:
  `buffered_extract_test.py` writes into the real `datasets/openrouteservice/` (#386),
  and `pylint python/` already fails on `dev` (#386).
- pytest treats warnings as errors on this branch, from #390 (`pytest.ini`).

## Order of work

1. ~~**Merge `feature/add_config` (PR #384).**~~ Done 2026-12-06. The branch is
   deleted. Left: remove its row from the branch audit (`chore/branch-audit`), which
   still says it holds the only copy of the template.
2. ~~**Merge `dev` in, and do #336 as part of it.**~~ Done 2026-11-30 (`f713e1bd`).
3. ~~**Finish #229 and its follow-ups.**~~
   - ~~**The template sweep, in #384.**~~ Done 2026-12-06.
   - ~~**`metric` defaults to `haversine`, in a separate PR after #384.**~~ Done
     2026-12-06 (#393), with the check that `driving` is a boolean. #229 is closed.
     #399 changes the default: a missing `metric` follows `driving` (step 4).
   - ~~**#392: a test that every tracked template generates configs that load.**~~ Done
     2026-12-13 (#394).
   - ~~**#231: R handles configs with no `metric`.** In `load_config_data`, fill a
     missing `metric` from `driving`; today old DB rows with a NULL `metric` silently
     give NA distances. Also add `metric` to the single-config branch of
     `create_descriptor_field`. Details in the 2026-11-29 comment on #231.~~ Done 2026-12-14 (#398).

   Out of scope, decided 2026-11-28: the six tracked Tarrant `.yaml` configs already
   have `metric:`. Generated `.yaml` files on disk that have no tracked template (for
   example City of Madison) need no edit after #399.
4. ~~**#234: upgrade old driving files, and treat `distance_m` and `duration_s` the same
   way.**~~ Done 2026-12-22 (#399, `313c1b23`). PR #399 has the details. These
   decisions still affect later work:
   - A row with a blank `distance_m` or `duration_s` is sent to ORS again. This replaces
     the 2026-11-30 comment on #234, which kept blank `distance_m` rows.
   - The generator checks only the pairs that it requested. It keeps other rows.
   - YAML files and database configs get the same defaults and checks. A missing
     `metric` is `driving_distance` when `driving` is true, otherwise `haversine`.
   - A driving config must list `bg_centroid` in `bad_types`.
5. **Merge `dev` in.** It brings the pandas PR (#396) and the container PR (#397).
   - Expect conflicts in five files (test merge of 2026-12-21): `model_data.py`,
     `driving_distance_matrix.py`, `generate_driving_distances_cli.py`,
     `model_data_test.py` and `driving_distance_matrix_test.py`.
   - Two tests from the pandas PR that use an ORS response need durations: on this
     branch, `matrix_response_to_long_df` takes `durations` as a fourth argument, and
     `query_matrix` returns a dictionary with the keys `distance` and `duration`.
   - After the merge, run
     `test_resume_of_legacy_file_with_no_new_routes_writes_four_columns`. It shows that
     the four-column guarantee from #234 still holds with `concat_nonempty`.
   - Details in the
     [order-of-work comment on #234](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/issues/234#issuecomment-7682813587),
     step 3.
6. **Small PR for pandas 2.2**, before this branch moves to Python 3.12.
   - In `matrix_response_to_long_df` (`python/utils/driving_distance_matrix.py`),
     convert `duration_s` with `pd.to_numeric`, as the pandas PR does for `distance_m`.
     Extend `test_all_null_response_gives_a_numeric_column` to check `duration_s` too.
   - In `_log_transform_metric_columns` (`python/solver/model_data.py`), replace
     `mask(..., inplace=True)` with the form that the pandas PR uses.
   - Details in the
     [first comment of 2026-12-13 on #234](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/issues/234#issuecomment-7682369211)
     and in step 4 of the order-of-work comment.

   **Then: rebuild the dev container**, after step 6 and before the rest of step 7. All
   checkouts on a machine share one image, so first check that:
   - `delivery/Monongalia_County` has done its interim `dev` merge (see its plan);
   - the #307 branch has merged this epic, with steps 5 and 6 in it.

   Build the image from this epic, not from `dev` or the Monongalia epic: only this
   Dockerfile has `gdal-bin` and `pandoc`. Follow "Rebuilding after
   `.devcontainer/Dockerfile` or `environment.yml` changes" in `CONTRIBUTING.md`. Its
   steps 1 to 3 test the new image and leave the current container in place, so they can
   also test step 6 before it merges. Afterwards, remove the note at the top of this file.

7. **#307.** The working column becomes `distance`, in `results.csv` and the `results`
   table only. `distance_data`, the cache files and the driving files keep
   `distance_m`. Fix `source` for driving-time runs. Drop `distance_m`, `duration_s`,
   `weighted_dist` and `kp_factor` from `results.csv`. Update the R readers of
   results, and migrate the `results` table. The full list is in the
   [comment of 2026-12-20 on #307](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/issues/307#issuecomment-7889100365).
   - Work started on 2026-12-20 on `feature/307-fix-source-column-semantics`, cut
     from the #234 branch. #399 has merged, so its PR can now point at this epic.
     Merge this epic into it after steps 5 and 6. Expect a conflict in
     `python/solver/model_data.py`: both branches change `apply_metric`.
   - The precinct part (`flagged_optimized_distant_blocks()`) is #403, on the
     Monongalia epic. It is done there after this epic reaches it.
8. **Rerun Monongalia on the DB path.** Apply the #307 migration to the database
   first. Generate the configs from the step 1 template, import them with the
   potential locations and driving distances, and run `model_run_db_cli`. The July 13
   results use the old `distance_m` name, so they go stale at step 7. Keep the
   template's `limits_gap: 0.02` (decided 2026-12-06). Do not migrate prod until this epic and delivery/Monongalia_County are both ready to go to dev.
9. **This epic → `dev`**, with a merge commit. Delete this file first.
10. **Close the tickets** listed under "Tickets to close by hand".

## Must land

| Ticket | What | Step |
|---|---|---|
| ~~#229~~ | ~~The deferred `.yaml_template` sweep, then the `haversine` default.~~ Done in #384 and #393. | 1, 3 |
| ~~#392~~ | ~~A test that every tracked `.yaml_template` generates configs that load.~~ Done in #394. | 3 |
| ~~#231~~ | ~~R handles configs with no `metric` (old DB rows give NA distances today).~~ Done in #398. | 3 |
| ~~#336~~ | ~~Reconcile with #325's rework, and adopt the #305 fix.~~ Done in `f713e1bd`. | 2 |
| ~~#234~~ | ~~Symmetric distance/duration check, and an upgrade path for legacy 3-column CSVs.~~ Done in #399. | 4 |
| #307 | `distance_m` holds seconds for driving-time runs. Rename the column in `results` only, and tidy `results.csv`. | 7 |

## Related, not blocking

- #311: `set_global_flag()` cannot handle a config folder that varies `driving`. The
  Monongalia configs vary `metric` with `driving` fixed, so they do not hit it.
- #294: the bugs it found are fixed (#315, and the minutes → seconds revert). The
  county-scale OOM finding stays open as a record.
- #385 (Chad): move to Python 3.12. The SQLAlchemy import fix and warnings as errors
  are already on `dev` (#390).
- #386: `buffered_extract_test.py` writes into the real data folder, and the pylint
  backlog on `dev`. Both block the "tests and lint pass" check at step 9, on `dev` as
  much as here.
- #405: a model run uses an old cached distance file with no warning. Open question
  there: must it be fixed before step 9?
- #402 (Chad, Icebox): some pandas code reads columns as attributes
  (`df.distance_m`) and skips the column-name constants. #307 converts the reads
  that it changes. #402 owns the rest, and a check that prevents new ones.
- #407: `pylint python/` does not check `python/scripts/`, which has no `__init__.py`.
  The step 9 lint check therefore misses the scripts that #399 changed. Found during
  #399. Waiting on Chad to choose a fix.
- #338: retry and hand-correction of origins that ORS cannot route, in the driving
  generator. It keeps failed pairs as blank values in the file. That clashes with a step
  4 decision: a blank `distance_m` or `duration_s` row is sent to ORS again. Settle this
  in #338 before work starts on it.
- #317: two problems in `model_config.py`. The first, the duplicate `driving` and
  `fixed_capacity_site_number` fields, is fixed on this epic (#384) and still present on
  `dev`. After step 9, narrow #317 to the second problem: fields typed `str` that
  default to `None`.

## Tickets to close by hand

GitHub closes a ticket from a PR only when the PR merges into `main`, so these stay
open although their work is on this epic.

- Done on the branch, no PR: #228 (Phase 1), #230 (Phase 3).
- Done by PR into the branch: #295 (#296), #303 (#304), #392 (#394).
- After step 3: #231 (Phase 4; #313 did the first part).
- Now, since step 4 is done: #234 (#399).
- After step 7: #307.
- After everything: #227 (the epic).
- When you are happy with it as a findings record: #294.
