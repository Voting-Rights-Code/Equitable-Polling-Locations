# Driving-time cleanup plan

What's left before `feature/driving-time-metric` goes to `dev`. Git and the PRs hold
the history; this file holds only what is still to do and what is still live.

Checked against `origin` on **2026-12-12**. Re-check before acting if time has passed.

**Working plan, not documentation.** Step 7 deletes it.

The Monongalia epic depends on this one: its plan
(`docs/development/monongalia_cleanup_plan.md` on `delivery/Monongalia_County`) refers to this one as Track D: D1 is step 1 here,
D2 is steps 2–5, D3 is step 6, and D4 is step 7.

## Where things stand

- The epic holds Phases 1–4 of driving time (#228–#231) and three fixes merged by PR
  (#296, #304, #315).
- `dev` was last merged in on 2026-11-30 (`f713e1bd`, step 2). Since then `dev` has
  gained #390 (pytest warnings as errors), so the branch is 2 commits behind `dev` and
  58 ahead of it.
- The next `dev` merge after the pandas PR (#396) lands will conflict in `model_data.py`,
  `model_data_test.py` and `driving_distance_matrix.py`. In that merge, also convert
  `duration_s` to numeric, as #396 does for `distance_m`. Details in the 2026-12-13
  [comment on #234](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/issues/234#issuecomment-7682369211).
- No branches hang off it, and no PRs are open against it.
- Known test failures, both also on `dev` and tracked there, not here:
  `buffered_extract_test.py` writes into the real `datasets/openrouteservice/` (#386),
  and `pylint python/` already fails on `dev` (#386). #390 made warnings errors in
  `pytest.ini` and fixed the SQLAlchemy import; this branch gets it at the next `dev`
  merge.

## Order of work

1. ~~**Merge `feature/add_config` (PR #384).**~~ Done 2026-12-06. The branch is
   deleted. Left: remove its row from the branch audit (`chore/branch-audit`), which
   still says it holds the only copy of the template.
2. ~~**Merge `dev` in, and do #336 as part of it.**~~ Done 2026-11-30 (`f713e1bd`).
3. **Finish #229 and its follow-ups.**
   - ~~**The template sweep, in #384.**~~ Done 2026-12-06.
   - ~~**`metric` defaults to `haversine`, in a separate PR after #384.**~~ Done
     2026-12-06 (#393), with the check that `driving` is a boolean. #229 is closed.
   - **#392: a test that every tracked template generates configs that load.** It
     must pass with the `haversine` default in place.
   - **#231: R handles configs with no `metric`.** In `load_config_data`, fill a
     missing `metric` from `driving`; today old DB rows with a NULL `metric` silently
     give NA distances. Also add `metric` to the single-config branch of
     `create_descriptor_field`. Details in the 2026-11-29 comment on #231.

   Out of scope, decided 2026-11-28: the six tracked Tarrant `.yaml` configs already
   have `metric:`. Generated `.yaml` files on disk that have no tracked template (for
   example City of Madison) load as `haversine` once the default lands; a driving one
   still needs `metric:` added by hand, or regenerating from a template.
4. **#234: make the generator check `distance_m` and `duration_s` the same way, and
   give legacy 3-column driving CSVs an upgrade path.** The `KeyError` is still
   there after step 2: `write_output_csv` always selects `duration_s`, so a complete
   3-column CSV hits it. The fix is
   wider than hardening `write_output_csv`. See the two comments on #234 from
   2026-11-30: make `get_origins_with_blank_distances` check both columns, have
   `identify_unmatched_pairs` re-fetch rows with no `duration_s`, and have
   `apply_metric` treat an all-null `duration_s` (the DB-path legacy case) as missing.
   Write the tests first.
5. **#307.** Rename `distance_m` to `distance` in `distance_data` and `results`, fix
   `source` for driving-time runs, drop `duration_s`, `weighted_dist` and `kp_factor`
   from `results.csv`, update the R consumers, and migrate the DB. The precinct
   consumer (`flagged_optimized_distant_blocks()`) is on the Monongalia epic, not
   here; it is done there after this epic reaches it.
6. **Rerun Monongalia on the DB path.** Generate the configs from the step 1
   template, import them with the potential locations and driving distances, and run
   `model_run_db_cli`. The July 13 results use the old `distance_m` name, so they go
   stale at step 5. Keep the template's `limits_gap: 0.02` (decided 2026-12-06).
7. **This epic → `dev`**, with a merge commit. Delete this file first.
8. **Close the tickets** listed under "Tickets to close by hand".

## Must land

| Ticket | What | Step |
|---|---|---|
| ~~#229~~ | ~~The deferred `.yaml_template` sweep, then the `haversine` default.~~ Done in #384 and #393. | 1, 3 |
| #392 | A test that every tracked `.yaml_template` generates configs that load. | 3 |
| #231 | R handles configs with no `metric` (old DB rows give NA distances today). | 3 |
| ~~#336~~ | ~~Reconcile with #325's rework, and adopt the #305 fix.~~ Done in `f713e1bd`. | 2 |
| #234 | Symmetric distance/duration check, and an upgrade path for legacy 3-column CSVs. | 4 |
| #307 | `distance_m` holds seconds for driving-time runs. Rename and tidy `results.csv`. | 5 |

## Related, not blocking

- #311: `set_global_flag()` cannot handle a config folder that varies `driving`. The
  Monongalia configs vary `metric` with `driving` fixed, so they do not hit it.
- #294: the bugs it found are fixed (#315, and the minutes → seconds revert). The
  county-scale OOM finding stays open as a record.
- #385 (Chad): move to Python 3.12. The SQLAlchemy import fix and warnings as errors
  are already on `dev` (#390).
- #386: `buffered_extract_test.py` writes into the real data folder, and the pylint
  backlog on `dev`. Both block the "tests and lint pass" check at step 7, on `dev` as
  much as here.

## Tickets to close by hand

GitHub closes a ticket from a PR only when the PR merges into `main`, so these stay
open although their work is on this epic.

- Done on the branch, no PR: #228 (Phase 1), #230 (Phase 3).
- Done by PR into the branch: #295 (#296), #303 (#304).
- After step 3: #231 (Phase 4; #313 did the first part).
- After everything: #227 (the epic).
- When you are happy with it as a findings record: #294.
