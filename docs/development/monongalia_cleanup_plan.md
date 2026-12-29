# Monongalia cleanup plan

What is left before `delivery/Monongalia_County` goes to `dev`.

**The board is the source.** This file is a copy of the board on **2026-12-29**. If the
two differ, the board is right. The precinct docs PR (#400) deletes this file.

> **Do not rebuild the dev container yet.** This branch does not have the Python 3.12
> container. The rebuild ticket (#434) has the steps. Until then, if VS Code offers
> **Rebuild Container**, decline it.

## Can be done now

| Ticket | Board column | What is left |
|---|---|---|
| The precinct docs (#377), in PR #400 | In Progress | Merge this branch in, delete this file, and get the approval. |
| Where the reviewed CSVs live (#372) | In Progress | Nothing. It lands with PR #400. |
| Merge `dev` into this branch, then rebuild the container (#434) | Backlog | Do the merge before driving-time reaches `dev` (#425). |

The Tarrant guide (#401, PR #417) is stacked on PR #400.

## After the driving-time work

| Step | Ticket | Board column | Waits for |
|---|---|---|---|
| 1 | Merge driving-time into `dev` (#425) | Backlog | #424, #386 |
| 2 | Release `dev` to `main` (#422) | Backlog | #425 |
| 3 | Merge `dev` into this branch, with a check (#423) | Backlog | #425 |
| 4 | Rerun Monongalia through the database (#435) | Backlog | #422, #423 |
| 5 | The precinct part of the column rename, then the final precinct run (#403) | Backlog | #423, #435 |
| 6 | Merge this branch into `dev` (#433) | Backlog | #403, #377, #435 |

> **CAUTION:** in step 3, a plain merge removes driving-time code, with no conflict. The
> merge ticket (#423) has the check.

**The final precinct run is part of step 5.** The test in #403 runs `extract_precincts.r`
on the results of step 4, and the script uploads its outputs to a new dated folder in the
bucket. Check that upload, and correct the precinct guide if the run makes it wrong. The
delivered files stay in their own folders.

**Proposed, not agreed:** migrate prod on the day of step 2, and do step 4 after it.
@Amasus proposed this to @abd1tus on 2026-12-28, in PR #414. The release ticket (#422)
has the full order.

## Decided

- The model inputs of the precinct analysis stay in git. The DB-inputs ticket (#379) is
  closed as "not planned".
- The flagged precincts, the long drive routes and the image of precincts 2, A and B
  were uploaded by hand on 2026-12-26 (#372). No upload code is added for them.
- Flagging is enough for precincts with no population, such as Monongalia_73 (#283).
- A second round of review is a known bug (#432, Icebox). This branch does not wait for it.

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

The rerun (#435) replaces these results with a run that is recorded in the database.

## Finished on this branch

These tickets are in "Pre-staged on feature branch". They close at a release:
#266, #267, #268, #269, #270, #271, #272, #276, #277, #282, #283, #297, #298, #340,
#376, #380.

#333 is already closed.
