# Driving-time cleanup plan

What is left before `feature/driving-time-metric` goes to `dev`.

**The board is the source.** This file is a copy of the board on **2026-12-29**. If the
two differ, the board is right. The merge ticket (#425) deletes this file.

> **Do not rebuild the dev container yet.** The Monongalia branch does not have the
> Python 3.12 container. The rebuild ticket (#434) has the steps. Until then, if VS Code
> offers **Rebuild Container**, decline it.

## Order of work

| Step | Ticket | Board column | Waits for |
|---|---|---|---|
| 1 | The column rename (#307), in PR #414 | In Progress | |
| 2 | Test a driving-time run through the database (#424), on a test dataset | Backlog | #307 |
| 3 | Fix the buffered-extract test and the pylint backlog on `dev` (#386) | This week | |
| 4 | Merge driving-time into `dev` (#425) | Backlog | #424, #386 |
| 5 | Release `dev` to `main` (#422) | Backlog | #425 |

The Monongalia work continues after step 5: see `docs/development/monongalia_cleanup_plan.md`
on `delivery/Monongalia_County`.

**Proposed, not agreed:** migrate prod on the day of step 5, and rerun Monongalia after
it (#435). @Amasus proposed this to @abd1tus on 2026-12-28, in PR #414. The release
ticket (#422) has the full order. This replaces the earlier plan, which put the rerun
before step 4. Do not migrate prod before the proposal is agreed.

## Other open tickets for this branch

**To discuss:** @Amasus would like #405 to be fixed before step 4. This is not agreed yet.
The other four do not hold up step 4. Each one goes in if it is ready in time. The merge
ticket (#425) records this.

| Ticket | Board column | Note |
|---|---|---|
| A run does not record who made it, from which commit, or from which distance data (#416) | Backlog | PR #428 is open against this branch. |
| Model runs use old cached distance data with no warning (#405) | This week | To discuss: fix it before step 4? |
| The test driving data has no durations (#415) | Backlog | |
| A penalized run with `log_distance: true` stops with an `OverflowError` (#430) | Backlog | Older than #307. |
| The `edes` table has no `distance_type` when `beta` is 0 (#431) | Backlog | Older than #307. |

## Finished on this branch

These tickets are in "Pre-staged on feature branch". They close at the release (#422):
#227 (the epic), #228, #230, #231, #234, #294, #295, #303, #392, #409, #411.

#229 and #336 are already closed.
