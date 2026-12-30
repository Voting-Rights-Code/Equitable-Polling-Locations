# Branch audit

A working record of every branch on `origin`: what happened to its work, and
whether to keep or delete it. It lives on `chore/branch-audit` and is not meant
for `main`.

Current as of **2026-12-30**, checked against `origin` (`git ls-remote --heads`)
and against GitHub's open PR list.

## How we work on this

**`branch_audit.csv` is the only data file.** One file, one row per branch. No
sibling CSVs, no `_v2`.

Turn-taking, because a spreadsheet lock and a script cannot both hold the file:

1. SA edits in LibreOffice, then **saves and closes**.
2. SA says go.
3. Claude reads the file, edits it, and writes back to **the same path**, never
   to a new file.

Every change shows up as a git diff, so it can be reviewed or reverted.

Rules:

- **Do not add columns.** If something needs explaining, it goes in this README.
- **Do not guess into a cell.** Blank means unknown. A wrong value is worse than
  an empty one, because it looks like it was checked.
- Claude records the evidence behind any value it fills in, here in this README.
- Claude documents only. Branch deletions are done by SA.
- Changes to the CSV make parts of this README stale: the totals under "The
  CSV", every list under "Where things stand", and the "Current as of" date.
  Update them in the same change.

`branch_audit.ods` is SA's local spreadsheet. Claude does not write to it, and
it is not tracked.

## The CSV

| Column | Meaning |
|---|---|
| `Branch Name` | One row per branch on `origin`, including `chore/branch-audit`, this audit's own branch. The CSV mirrors the remote: when a branch is deleted, its row is removed. |
| `Associated Milestone` | The [GitHub Milestone](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/milestones) the work belongs to. Blank if none. One exception: **`CVAP integration` is not a GitHub milestone.** It is a project that predates the milestone convention, added by hand so `feature/CVAP` and `feature/279-distance-data-census-type` are grouped. |
| `Status` | `merged` (the work landed, even where git still calls the branch unmerged; see below), `not merged`, `epic branch`, or `TRUNK` (`main`, `dev`). |
| `Merge notes` | Where it merged (`dev`, `dev/main`, or the epic it merged into), its open PR, or why it is being retired (`superseded on dev/main`, `stale`, `duplicate`, `one off script`, `scratch branch`). |
| `Author` | Who owns the branch. |
| `Final action` | `Keep`, `Delete`, or `DECIDE` (still needs a call). |

Totals on 2026-12-30: **15 rows**, one per branch on `origin`. **The Delete
column is empty: nothing is awaiting deletion.**

| Status | Keep | Delete | DECIDE |
|---|---|---|---|
| `TRUNK` | 2 | | |
| `epic branch` | 3 | | |
| `merged` | 1 | | |
| `not merged` | 8 | | 1 |

Between 2026-11-28 and 2026-12-30, two rows came off and two went on.

Off: both branches merged and were then deleted on `origin`.

| Branch | PR | Merged into | Merged at | Merge commit |
|---|---|---|---|---|
| `feature/add_config` | #384 | `feature/driving-time-metric` | 2026-12-06 | `834230a5` |
| `feature/380-deliverable-folder` | #381 | `delivery/Monongalia_County` | 2026-12-12 | `9b9265ae` |

`feature/add_config` was kept because it held the only copy of the Monongalia
driving-time config template. That template is now on `feature/driving-time-metric`.

Six more branches were created and merged in this window, and deleted on `origin`
on 2026-12-30 during this pass:

| Branch | PR | Merged into | Merged at | Merge commit |
|---|---|---|---|---|
| `feature/411-duration-checks-match-distance` | #413 | `feature/driving-time-metric` | 2026-12-26 | `300e319b` |
| `fix/324-drop-redundant-coordinate-columns` | #426 | `dev` | 2026-12-28 | `fb6752d5` |
| `feature/372-reconciliation-csvs-location` | #420 | `feature/379-precinct-inputs-stay-in-git` | 2026-12-28 | `23d6f229` |
| `feature/379-precinct-inputs-stay-in-git` | #419, #429 | `feature/377-precinct-workflow-docs` | 2026-12-28 | `9bab2212`, `17e3a5e8` |
| `feature/377-precinct-workflow-docs` | #400 | `delivery/Monongalia_County` | 2026-12-29 | `c204417a` |
| `feature/307-fix-source-column-semantics` | #414 | `feature/driving-time-metric` | 2026-12-29 | `7e4b50e6` |

The branches of #372 and #379 were stacked on the branch of #377, and reached the
epic through #400.

Evidence for these six, checked before the deletion: each tip was an ancestor of
`dev` or of its epic, each tip equaled the head commit of its last merged PR, and
no revert of any of them was found on `dev` or on the two epics.

`feature/377-precinct-workflow-docs` was the base of the open PR #417. Deleting it
closed that PR; see "Before deleting, check for dependents".

On, with an open PR: `feature/401-tarrant-closure-analysis-docs` (#417) and
`fix/416-record-model-run-origin` (#428).

Ten branches were created, merged and deleted in the same window, so they never
had rows:

- Into `dev`: `fix/385-pytest-w-error` (#390), `docs/team-writing-skill` (#391),
  `fix/solver-pandas-deprecations` (#396), `chore/388-devcontainer-rebuild` (#397)
  and `docs/374-mark-archived-r-scripts` (#427).
- Into `feature/driving-time-metric`: `feature/229-set-defaults-for-metric` (#393),
  `392-driving-time-test-that-every-tracked-yaml_template-generates-configs-that-load`
  (#394), `feature/231-add-metric-defaults-to-R` (#398),
  `feature/234-distance-duration-column-fixes` (#399) and
  `feature/409-pandas-fixes-and-log-duration-test` (#410).

### The 2026-11-28 pass

Between 2026-10-04 and 2026-11-28, four rows came off and two went on.

Off: the Monongalia storage chain landed on `delivery/Monongalia_County`, and its
branches were deleted on `origin`.

| Branch | PR | Merged into | Merged at | Merge commit |
|---|---|---|---|---|
| `fix/na-blank-normalization` | #334 | `delivery/Monongalia_County` | 2026-10-15 | `7a57f2fa` (squash) |
| `fix/335-manifest-tree-relative` | #341 | `feature/generalize_storage.R` | 2026-10-19 | `e8cb0b8e` |
| `feature/340-precinct-snapshot-upload` | #343 | `feature/generalize_storage.R` | 2026-11-26 | `4f56035a` |
| `feature/generalize_storage.R` | #332, see below | `delivery/Monongalia_County` | 2026-11-28 | `4ed3efa1` |

`feature/generalize_storage.R` took three steps. #332 was merged into the epic early
by mistake on 2026-11-26 (`1df63c93`) and reverted at once by #382 (`d9b953f0`). Its
content was reviewed on #383, the revert of that revert, merged 2026-11-28
(`347ccba9`). #343's work, which came later, followed in the local merge `4ed3efa1`.

On: `chore/branch-audit` (this audit, now listed) and
`feature/380-deliverable-folder` (draft PR #381 into the epic).

Four branches were created and deleted in the same window, so they never had rows:
`feature/376-clean-up-tracking` (#378, squash-merged into
`feature/generalize_storage.R` as `82b5341a`), `revert-332-feature/generalize_storage.R`
(#382), `revert-382-revert-332-feature/generalize_storage.R` (#383), and
`docs/371-post-release-doc-fixes` (#375 into `dev`, `7ae1dddd`).

### The 2026-10-04 pass

Four rows came off on 2026-10-04. Three were branches that merged and were then
deleted on `origin`:

| Branch | PR | Merged into | Merged at | Merge commit |
|---|---|---|---|---|
| `fix/333-share-block-destination-resolution` | #368 | `delivery/Monongalia_County` | 2026-09-29 | `3d9b4b05` |
| `fix/secret-tests-env-isolation` | #363 | `dev` | 2026-10-04 | `fd760829` |
| `delivery/Tarrant_County_2026` | #366 | `main` | 2026-10-04 | `a38919c9` |

The fourth was the last Delete row, `fix/precinct-nearest-neighbor-drift`,
deleted on `origin` on 2026-10-04 at tip `6b98f54c`. Its PR #330 closed unmerged
on 09-27 and the work was redone on `fix/333-share-block-destination-resolution`,
landing on the epic as #368. It is worth recording how that was checked, because
it is the case the ancestry tests cannot answer.

Both ancestry tests failed: after the 09-27 sweep took `port-pr330-cleanup`,
`git branch -r --contains 6b98f54c` returned only the branch itself, and
`git merge-base --is-ancestor` against `delivery/Monongalia_County` failed. The
content check was what settled it, and a grep for the branch's own function name
would have failed too, because #368 rewrote the work rather than porting it.
Each of the branch's three commits has an equivalent on the epic under a
different name:

| On `fix/precinct-nearest-neighbor-drift` | On the epic |
|---|---|
| `build_destination_fallback_precincts()`, unioning populated blocks by `id_dest` | `combine_blocks_by_destination()`, the same union generalized over `group_columns` and the output geometry name |
| `st_join(unassigned, fallback, join = st_nearest_feature)` | the same call inside `associate_destinations_to_all_blocks()` |
| `stopifnot` that no solver-skipped block ends with a missing destination | `stopifnot("a silently NA destination is the failure this whole exercise is about")` |
| dropped the `TODO` about `st_nearest_feature` assigning blocks differently each run | answered by ADR `0003-Solver-precinct-outlines-differ-from-what-was-delivered.md` and `R/tests/nearest_destination_determinism.R` |

**Lesson for the next Delete row: match behavior, not identifiers.** A rewrite
leaves no shared names, so a grep for the old function finds nothing and looks
like evidence the work was lost.

Deleting it lost nothing in any case. GitHub keeps a closed PR's head commit:
`git ls-remote origin refs/pull/330/head` still returns `6b98f54c` after the
branch was deleted, verified the same day. The general point for any future
Delete row: failing both ancestry tests is not by itself a reason to hesitate,
because a branch that ever had a PR keeps its commits under
`refs/pull/<n>/head`.

The earlier backlog was cleared on 2026-09-27, in two passes, taking the CSV from
64 rows to 20:

- All 33 `merged` / Delete branches, plus three `not merged` / Delete rows whose
  successors had already landed: `feature/RDH-population-directory-structure`
  and `feature/RDH-population-get-demographics`, redone as #290 and #291 into
  `feature/RDH-pop`, and `feature/contributing`, whose commits are drafts
  superseded by the CONTRIBUTING.md history on `main`.
- The remaining 8 `not merged` / Delete branches: two scratch branches, three
  superseded on `dev`/`main`, one stale revert, one one-off script, and
  `port-pr330-cleanup`, whose tip `6b98f54c` was shared with
  `fix/precinct-nearest-neighbor-drift`. Both branches are now gone; that commit
  stays reachable at `refs/pull/330/head`.

Every branch was checked for open-PR dependents first (see "Before deleting,
check for dependents"); none had any, and all 9 open PRs survived the sweep.
After that sweep, `ARCHIVE/original_code` was the only `merged` row left, and
`feature/docker-backup` was the only open question.

## Where things stand

### Open PRs — 5

| PR | Branch → base | Author | Notes |
|---|---|---|---|
| #54 | `feature/modular-distance-calculations` → `main` | orthorhombic | draft, opened 2024-09 |
| #56 | `OSM_GMaps_Compare` → `main` | jmlar | outside contributor, opened 2024-10 |
| #198 | `feature/CVAP` → `main` | Amasus | epic |
| #417 | `feature/401-tarrant-closure-analysis-docs` → `delivery/Monongalia_County` | Amasus | Tarrant closure analysis guide (#401) |
| #428 | `fix/416-record-model-run-origin` → `feature/driving-time-metric` | Amasus | records who and what made a model run (#416) |

**Merge order for the Monongalia epic is not tracked here.** It lives in
`docs/development/monongalia_cleanup_plan.md` on the epic. Do not re-derive it in
this file, and do not record a mergeable/conflicted verdict here: it goes stale
the moment the epic moves, and two copies disagreeing is worse than one.

### Epic branches — 3

The repo's hierarchy is `main <- dev <- epic <- feature`. An epic collects
feature branches until the whole piece of work is ready, then goes to `dev` as
one unit. So a feature stacked on an epic cannot merge to `dev` on its own, and
an epic with no PR of its own is not stalled for that reason alone.

| Epic | Milestone | PR |
|---|---|---|
| `delivery/Monongalia_County` | Monongalia County precinct extraction & distance flagging | none yet |
| `feature/CVAP` | CVAP integration (not a GitHub milestone, see above) | #198 → `main` |
| `feature/driving-time-metric` | `epic-driving-time-metric` | none yet |

`feature/driving-distance-tools` was the fourth epic. It merged to `dev` as #321
on 2026-09-26 (merge commit `96649feb`) and was deleted on `origin`, so it and
its last feature branch, `chore/321-drop-ticket-numbers`, are no longer epic or
open-PR rows. `chore/321-drop-ticket-numbers` was deleted in the 09-27 sweep;
its tip `6c7bc5d6` was an ancestor of `dev`.

Delivery branches can deliberately skip `dev`: `delivery/*` branches are
sometimes cut straight from `main` so a client delivery isn't tied to unrelated
`dev` work.

### Kept, not merged, no open PR — 4

Marked Keep in the CSV:

- `chore/branch-audit`: this audit. Not meant for `main`.
- `feature/279-distance-data-census-type` (CVAP integration): parked.
- `feature/OSM_GMaps_compare` (distinct from the 2024 `OSM_GMaps_Compare`): parked.
- `feature/RDH-pop` (RDH block-level population data): parked.

### Still to decide — 1

- `feature/docker-backup`: a backup of `feature/docker`.

## How to tell whether a branch's work landed

**This repo has no default merge strategy.** Some PRs are merged with a merge
commit, and some people sometimes squash. That mix is why git alone cannot tell
you whether work landed: a squash-merged branch never becomes an ancestor of its
target, so `git branch --no-merged` reports it as outstanding forever, while a
branch merged with a merge commit next to it looks fine. An earlier pass of this
audit was thrown off by exactly this and misread several branches' lineage.
GitHub PR history is the authoritative source.

Before marking a branch safe to delete, run two tests. Either one passing is
enough; a branch that fails both has commits that exist nowhere else.

1. **Ancestry against the real merge target.** `git merge-base --is-ancestor
   <branch> <target>`. The target is often an epic, not `dev` or `main`.
2. **Tip vs. the SHA GitHub merged.** Compare the branch's current tip to its
   merged PR's `headRefOid`. If they differ, commits were added after the merge.

Each test alone gives wrong answers. Ancestry misses squash merges. The head-SHA
test misses a branch that a later merge into its target swept up. Running both
also catches work committed to a branch *after* it merged: that is how
`feature/optimization_output_maps` was found holding #323 and #326, which never
reached the delivery branch until `9242535f` on 2026-09-08.

Ancestry can also say yes when the content is gone. A merge that is later
reverted leaves its commits in the target's history, so `--is-ancestor` passes,
but the revert removed their changes. Merging the same branch again does not
bring them back. Example: on 2026-07-12 `fix/anomally_flagging` carried the
driving-time commits (through `6af31427`) into `delivery/Monongalia_County`, and
the merge was reverted on 07-13 (`1fc586e6`). The epic's history still contains
those commits, but none of their code: there is no `apply_metric` in its
`python/`. When ancestry passes, still check that the content is there.

Three more checks that each prevented a wrong conclusion:

- **Did the content land?** Paths don't survive the R directory reorg or the
  `python/solver/` restructure. Grep for a distinctive function name or
  identifier from the diff instead.
- **A closed PR is not abandoned work.** The work is often redone on a new branch
  and merged under a new PR. Look for a later merged PR with a similar title, and
  compare dates.
- **Take parent branches from PR base refs.** Guessing parents from merge-base
  proximity was tried and gave confidently wrong answers. Where there is no PR,
  ask a human.

## Delete a branch when its work lands, not later

A branch that has delivered but still exists stays a valid PR base, and anything
merged into it afterwards is stranded one hop short of where it was headed.
`feature/optimization_output_maps` is the worked example:

- **2026-07-29** — #312 merged it into `delivery/Monongalia_County`. It was not
  deleted.
- **2026-07-31 to 08-05** — #329, #330, #332 and #334 were opened against it, by
  then an already-delivered branch.
- **2026-08-02** — #323 and #326 merged into it, reaching the epic only via the
  local merge `9242535f` on 09-08.
- **2026-09-23** — #329 merged into it, putting 20 reviewed commits on a branch
  with nothing to carry them onward. The 09-21 audit pass had marked the branch
  `merged` / Delete, which was true of its tip that day.
- **2026-09-27** — merged to the epic and deleted, which retargeted the three
  open PRs to the epic.

Deleting it at the first step would have prevented all of it, but not by
retargeting anything: #330, #332 and #334 were opened on 07-31 and 08-05, so a
deletion on 07-29 would have meant they were never based on a delivered branch
in the first place. Nothing would have needed rescuing.

Do not read that as "a later deletion would have retargeted them instead." The
09-27 deletion is the counter-example: #312 had merged back on 07-29, yet the
deletion closed the three PRs rather than retargeting them, because the branch
had taken #323, #326 and #329 in the meantime and no merged PR from it covered
that work. The automatic retarget is a convenience that fires on a narrow
condition, not a guarantee.

### Before deleting, check for dependents

A branch that is the base of an open PR must never be deleted outright,
whatever its `Status` says. Run this first, on every branch about to be
deleted:

```bash
gh pr list --state open --json number,headRefName,baseRefName \
  --jq '.[]|select(.baseRefName=="<branch>")'
```

- **Empty output** — no open PR depends on it; safe to delete.
- **Any rows** — retarget each one *before* deleting:
  `gh pr edit <n> --base <where the branch merged>`. Editing the base of an
  open PR is lossless and keeps reviews and comments.

Do this rather than trusting a note in the CSV: the answer changes every time
a PR merges or retargets, so a recorded value goes stale while the query cannot.
The `Merge notes` column is not the place for it.

Do not rely on GitHub to retarget the PR. On 2026-12-30,
`feature/377-precinct-workflow-docs` was deleted while it was the base of #417.
All of its work was covered by its merged PR #400, but GitHub still closed #417 in
the same second. #417 was reopened and retargeted to `delivery/Monongalia_County`
about a minute later. GitHub's record does not show how the branch was deleted.

If a PR has already closed this way, it is recoverable: push the deleted base
branch back at the SHA it was deleted at, `gh pr reopen <n>`, then retarget.
Reopening is refused while the base branch is missing, which is why the branch
has to come back first.

The audit consequence: a row saying `merged` is a statement about the tip on the
day it was checked, not a promise about the branch name. Re-check the tip of any
`merged` branch that still exists before acting on a Delete.

## Sources of truth

1. **[GitHub Milestones](https://github.com/Voting-Rights-Code/Equitable-Polling-Locations/milestones)**
   define the epics. Not branch names, not directory structure.
2. **GitHub PR history** (`gh pr list --state all --head <branch>`) tells you
   whether work shipped.
3. **Git** tells you only which branches exist and when they were committed to.
