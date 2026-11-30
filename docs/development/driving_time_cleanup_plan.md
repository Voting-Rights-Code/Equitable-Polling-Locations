# Driving-time cleanup plan

What's left before `feature/driving-time-metric` goes to `dev`. Git and the PRs hold
the history; this file holds only what is still to do and what is still live.

Checked against `origin` on **2026-11-30**. Re-check before acting if time has passed.

**Working plan, not documentation.** Step 7 deletes it.

The Monongalia epic depends on this one: its plan
(`docs/development/monongalia_cleanup_plan.md` on `delivery/Monongalia_County`) refers to this one as Track D: D1 is step 1 here,
D2 is steps 2–5, D3 is step 6, and D4 is step 7.

## Where things stand

- The epic holds Phases 1–4 of driving time (#228–#231) and three fixes merged by PR
  (#296, #304, #315).
- `dev` was merged in on 2026-11-30 (`f713e1bd`, step 2). The branch is now level with
  `dev` (`7ae1dddd`) and 54 commits ahead of it.
- One branch hangs off it: `feature/add_config`, with PR #384 open. #384 does both
  step 1 and step 3.
- Known test failures, both also on `dev` and tracked there, not here:
  `buffered_extract_test.py` writes into the real `datasets/openrouteservice/` (#386),
  and `pylint python/` already fails on `dev` (#386). `pytest -W error` can't run until
  Python 3.12 (#385). The merge added no new failures or warnings.

## Order of work

1. **Merge `feature/add_config` (PR #384, open).** The Monongalia driving-time config
   template, and the step 3 sweep. Then delete `feature/add_config` and remove its row
   from the branch audit.
2. ~~**Merge `dev` in, and do #336 as part of it.**~~ Done 2026-11-30 (`f713e1bd`).
   #336 is assigned to Chad to confirm and close.
3. **Finish #229's template sweep. In #384.** `metric` stays required, with no
   implicit default (#229, 2026-06-15). #384 adds `metric:` by the #229 rule
   (`driving: true` → `driving_distance`, else `haversine`) to all 27 tracked
   `.yaml_template` files and to `datasets/configs/testing/testing_auto_generate_config.yaml`.
   It's done when #384 merges.

   Out of scope, decided 2026-11-28: the six tracked Tarrant `.yaml` configs already
   have `metric:`. Generated `.yaml` files on disk that have no tracked template (for
   example City of Madison) are not supported; regenerate from a template or add
   `metric:` by hand.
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
   stale at step 5.
7. **This epic → `dev`**, with a merge commit. Delete this file first.
8. **Close the tickets** listed under "Tickets to close by hand".

## Must land

| Ticket | What | Step |
|---|---|---|
| #229 | The deferred `.yaml_template` sweep. In PR #384. | 1, 3 |
| ~~#336~~ | ~~Reconcile with #325's rework, and adopt the #305 fix.~~ Done in `f713e1bd`. | 2 |
| #234 | Symmetric distance/duration check, and an upgrade path for legacy 3-column CSVs. | 4 |
| #307 | `distance_m` holds seconds for driving-time runs. Rename and tidy `results.csv`. | 5 |

## Open decisions

- **Solver gap for the step 6 rerun.** #294 found that at `limits_gap: 0.02` the
  distance-vs-time comparison was a solver-gap artifact, and it resolved at `0.001`.
  The Monongalia template uses `0.02`.

## Related, not blocking

- #311: `set_global_flag()` cannot handle a config folder that varies `driving`. The
  Monongalia configs vary `metric` with `driving` fixed, so they do not hit it.
- #294: the bugs it found are fixed (#315, and the minutes → seconds revert). The
  county-scale OOM finding stays open as a record.
- #385 (Chad): move to Python 3.12 and fix the SQLAlchemy import so `pytest -W error`
  can run.
- #386: `buffered_extract_test.py` writes into the real data folder, and the pylint
  backlog on `dev`. Both block the "tests and lint pass" check at step 7, on `dev` as
  much as here.

## Tickets to close by hand

GitHub closes a ticket from a PR only when the PR merges into `main`, so these stay
open although their work is on this epic.

- Done on the branch, no PR: #228 (Phase 1), #230 (Phase 3).
- Done by PR into the branch: #231 (#313), #295 (#296), #303 (#304).
- Done in the step 2 merge: #336 (Chad is confirming).
- After steps 1–3: #229 (Phase 2).
- After everything: #227 (the epic).
- When you are happy with it as a findings record: #294.
