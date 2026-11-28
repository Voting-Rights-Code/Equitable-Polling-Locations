# Driving-time cleanup plan

What's left before `feature/driving-time-metric` goes to `dev`. Git and the PRs hold
the history; this file holds only what is still to do and what is still live.

Checked against `origin` on **2026-11-28**. Re-check before acting if time has passed.

**Working plan, not documentation.** Step 7 deletes it.

The Monongalia epic depends on this one: its plan
(`docs/development/monongalia_cleanup_plan.md` on `delivery/Monongalia_County`) refers to this one as Track D: D1 is step 1 here,
D2 is steps 2–5, D3 is step 6, and D4 is step 7.

## Where things stand

- The epic holds Phases 1–4 of driving time (#228–#231) and three fixes merged by PR
  (#296, #304, #315).
- It last met `dev` on 2026-07-03 (`b6d65139`). `dev` is 76 commits ahead, including
  the driving-distance tools epic (#321, merged 2026-09-26). The branch is 52 commits
  ahead of `dev`.
- A dry-run merge of `dev` conflicts in 8 files: `python/solver/model_data.py`,
  `python/utils/driving_distance_matrix.py`,
  `python/scripts/generate_driving_distances_cli.py`, three test files
  (`driving_distance_matrix_test.py`, `generate_driving_distances_cli_test.py`,
  `model_data_test.py`), `R/result_analysis/Basic_analysis.r` and `renv.lock`.
- One branch hangs off it: `feature/add_config`. No open PRs.

## Order of work

1. **Merge `feature/add_config`.** One commit (`c073c9f3`): the Monongalia
   driving-time config template, its only copy, and the `metric:` line in
   `config_template_example.yaml_template`. Then delete `feature/add_config` and remove
   its row from the branch audit.
2. **Merge `dev` in, and do #336 as part of it.** Most of the 8 conflicts are where
   #321 kept developing after this branch copied it in July. #336 says how two of them
   resolve: drop this branch's diverged `estimate_origin` / `_snap_unroutable_origins`
   copies and take `dev`'s reworked code, and adopt the #305 `dtype=str` fix in
   `resume_from_partial_output`.
3. **Finish #229's template sweep.** `metric` stays required, with no implicit
   default (#229, 2026-06-15). The sweep left `.yaml_template` files out because
   `model_configs` had no `metric` column; #230 added it as a nullable column, and
   `auto_generate_config` requires a template to match the nullable columns exactly,
   so every template without `metric:` now fails with "missing required fields". Add
   `metric:` by the #229 rule (`driving: true` → `driving_distance`, else
   `haversine`) to:
   - every tracked `.yaml_template` (27 on 2026-11-28; step 1 does the example one),
     so configs can be regenerated;
   - `datasets/configs/testing/testing_auto_generate_config.yaml`, the only test
     config without it.

   Out of scope, decided 2026-11-28: the six tracked Tarrant `.yaml` configs already
   have `metric:`. Generated `.yaml` files on disk that have no tracked template (for
   example City of Madison) are not supported; regenerate from a template or add
   `metric:` by hand.
4. **#234.** Check whether a resume against a 3-column CSV still raises `KeyError`
   once step 2 is in. Fix it if so.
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
| #229 | The deferred `.yaml_template` sweep. | 1, 3 |
| #336 | Reconcile with #325's rework, and adopt the #305 fix. | 2 |
| #234 | Resume against a legacy 3-column CSV. Unverified. | 4 |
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

## Tickets to close by hand

GitHub closes a ticket from a PR only when the PR merges into `main`, so these stay
open although their work is on this epic.

- Done on the branch, no PR: #228 (Phase 1), #230 (Phase 3).
- Done by PR into the branch: #231 (#313), #295 (#296), #303 (#304).
- After steps 1–3: #229 (Phase 2).
- After everything: #227 (the epic).
- When you are happy with it as a findings record: #294.
