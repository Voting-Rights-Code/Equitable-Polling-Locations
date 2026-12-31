# Equitable Polling Locations

Python optimization tool that selects equitable polling locations using the Kolm-Pollak (KP) distance metric. KP minimizes mean voter travel distance while penalizing inequality via a sensitivity parameter `beta` — higher beta values weight equity more heavily. Runs in Docker (Linux/amd64).

## Setup

- Requires Docker and `git-lfs`. Docker memory: 8 GB runs the solver on small and mid-size counties, the R analysis, and driving distances for small states; 16 GB for larger states; 32 GB or more, with `ORS_XMX=16g`, for large counties and large or many-border states such as Texas. See "Memory configuration" in `CONTRIBUTING.md`.
- Copy `settings_example.yaml` → `settings.yaml` and configure environments
- GCP credentials required for DB-backed runs (mounted automatically via `run.py`)

See `docs/to_install.md` for full setup instructions.

## DevContainer

This project is designed to be developed inside the `.devcontainer/`. Full first-time setup instructions, volume layout, reset commands, and the Zed pre-build workaround are in `CONTRIBUTING.md` (sections: "Dev Container — VS Code or Zed" and "Git from inside the container"). Read those before opening the project for the first time.

## Rules

- **No compound shell commands** — never wrap commands in `cd && ...`, subshells `()`, redirects `2>&1`, or pipes `| grep`. Run simple commands directly (`python run.py test`); use Read/Grep tools to filter output.
- **No inline scripts** — never use Python/sed/awk heredoc scripts via Bash to edit code. Use the Edit tool. Let pylint find all sites, then fix each individually.
- **Warnings are errors** — fix all Pylint warnings before committing. Do not add `# pylint: disable` without a comment explaining why. pytest treats warnings as errors (see `pytest.ini`); do not pass `-W error`.
- **Readability over brevity** — spell out variable names (`polling_location` not `pl`, `equity_score` not `eq_s`). Short names only for loop counters and lambdas.
- **Conventional Commits** — format: `type(scope): description`. Types: `feat`, `fix`, `refactor`, `test`, `chore`, `docs`. Scope: module name (`solver`, `database`, `scripts`).
- **Before merging** — run `python run.py test` and `pylint python/`. All tests and lints must pass.
- **Plain language** — write everything that a person will read to ISO 24495-1: main point first, short sentences, familiar words, one word per meaning.
- **Summary first** — open every reply, doc, ticket, and PR with what it means for the reader, in words that a newcomer can follow. When I say I am not following, restate it in simpler words; do not add detail.
- **Name things, not numbers** — never a bare ID. Say what it is, then give the id: `the deliverable-folder ticket (#380)`. The same for commits, steps, and options.
- **Text that leaves the session** — before you draft a ticket, PR description, review reply, close comment, or anything I will paste, invoke the `team-writing` skill. Never say that a thing is done before it is done.

## Tickets, board, branches and PRs

GitHub holds the state of all work. Read it from there each time. Do not keep a plan or a to-do list in a repo file or in a memory. The reasons for these rules are in the process ticket (#408).

**Tickets**

- **Work that is still to do** goes on an open ticket. A decision goes in a comment on the ticket that it changes, on the same day.
- **Ticket bodies** — do not rewrite them. When the design changes, add a dated section at the end.
- **New tickets** — propose the "blocked by" links, and a milestone if one fits. A person accepts them. Many tickets need no milestone, for example a general bug fix. A ticket gets the milestone of an epic only if its work ships on the epic branch.
- **Merge tickets** — a merge between branches gets its own ticket when other work waits for it. Routine merges need no ticket.
- **Closing** — do not close a ticket by hand when its code merges. The release PR from `dev` into `main` lists "Closes #N" for each finished ticket, and GitHub closes them. Close as "not planned" only when we will never do the work, and give the reason in one line.

**Board columns**

| Column | Meaning |
|---|---|
| Icebox | Projects that are further in the future, and parked work |
| Backlog | Work to finish before `dev` merges into `main`. New tickets start here. |
| This week | Work for this week, about 3 tickets for each person |
| In Progress | Work that has started |
| Pre-staged on feature branch | The code is on an epic branch |
| Staged on dev | The code is on `dev` |
| Done | The ticket is closed |

- **Card moves** — the person who merges a PR moves the card of its ticket, or their Claude session does. Move it only when the PR says "Finishes #N". A PR that says "Part of #N" does not move the card.
- **Epic into `dev`** — move the cards of its milestone that are in "Pre-staged on feature branch" to "Staged on dev". Leave its other cards where they are.
- **Discuss label** — marks a ticket for the weekly meeting. The card stays in its column. Remove the label when the item is decided.

**Branches and PRs**

- **Draft PR first** — when you create a branch, open an empty draft PR immediately, before the work starts. GitHub needs one commit to open a PR, so make an empty one (`git commit --allow-empty`) and push it. You do not need to ask before this first push. The draft has a title and one line that names the ticket. Its base is the parent of the branch. Ask if the parent is not clear. Check that the description is complete when the PR leaves draft.
- **Merge commits only** — do not squash or rebase a PR to merge it.
- **Merged branches** — GitHub deletes the branch of a merged PR. When you create an epic branch, add it to the ruleset "Protect dev and epic branches from deletion". After its last merge, remove it from the ruleset and delete it.
- **Parked work** — keep its draft PR open, and move its ticket to Icebox.

## Commands

**Detect your runtime first.** Behavior differs by environment:

- **Inside the dev container** — the file `/.dockerenv` exists, and/or the working directory is `/workspaces/Equitable-Polling-Locations`. The conda env `equitable-polls` is already active on `PATH`, so `pytest`, `pylint`, and `python -m python.scripts.<name>` work directly. `run.py` also works inside the container — it detects `/.dockerenv` and executes commands without any Docker wrapper. Do NOT call `docker compose` directly from inside the container.
- **On the host (macOS/Linux/WSL with Docker running)** — use `run.py` (the canonical wrapper) or `docker compose -f .devcontainer/docker-compose.yml run --rm app ...` directly. The project has a single image used by both the dev container and host invocations.
- **On the host with a local conda env** — activate `equitable-polls` and run `pytest` / `pylint` directly.

**Run the model (local files):**
```bash
# Host (via Docker)
python run.py model_run_cli -c NUM ./datasets/configs/<config_set>/<config_name>.yaml
python run.py model_run_db_cli -e ENV -c NUM config_set/config_name

# Inside dev container
python -m python.scripts.model_run_cli -c NUM ./datasets/configs/<config_set>/<config_name>.yaml
python -m python.scripts.model_run_db_cli -e ENV -c NUM config_set/config_name
```
Add `-vv` for verbose logging.

**Tests:**
```bash
# Host (via Docker)
python run.py test                         # all unit + e2e tests
python run.py e2e_tests                    # e2e only
python run.py e2e_tests -m e2e_csv        # CSV only, no DB required
python run.py e2e_tests -m e2e_db         # DB only, needs settings.yaml + GCP creds

# Inside dev container (or host with local conda env)
pytest                                     # all unit + e2e tests
pytest python/tests/e2e/                   # e2e only
pytest python/tests/e2e/ -m e2e_csv        # CSV only
```

Append `--keep-e2e-outputs` to any e2e command to retain session outputs under `datasets/{polling,driving,configs,results}/e2e_*` for manual inspection (gitignored). Cleanup: `rm -rf datasets/polling/e2e_* datasets/driving/e2e_* datasets/configs/e2e_* datasets/results/e2e_*_results`. See "Inspecting E2E Outputs" in CONTRIBUTING.md for full details.

**Lint:**
```bash
# Host (via Docker)
python run.py lint

# Inside dev container (or host with local conda env)
pylint python/
```

**R environment smoke test:**
```bash
# Host (via Docker)
python run.py r_test

# Inside dev container
Rscript R/tests/r_smoke_test.R
```
R is installed in the project image (see `.devcontainer/Dockerfile`). R package versions are pinned in `renv.lock` (the single source of truth, equivalent to `environment.yml` for Python). To add a new R package, run `Rscript -e 'renv::install("pkg-name")'` then `Rscript -e 'renv::snapshot()'`, and commit `renv.lock`. See "R Package Management" in `CONTRIBUTING.md`.

**Local dev (optional, requires conda):**
```bash
conda env create -f environment.yml
conda activate equitable-polls
```

See `docs/to_run.md` for full usage details.

## Architecture

```
python/
  solver/     # KP optimization core: config, data prep, penalties, solver, results
  scripts/    # CLI entry points (model_run_cli, model_run_db_cli, db_import_*, etc.)
  database/   # SQLAlchemy BigQuery ORM + Alembic migrations
  utils/      # Env handling, GCP credentials, directory constants
  tests/      # pytest suite; fixtures in conftest.py
    e2e/      # End-to-end CLI tests (subprocess-based, session-isolated)
run.py        # Docker wrapper; auto-discovers scripts in python/scripts/
datasets/     # Data by county: configs, polling locations, distances
```

`run.py <script_name> [args]` → `docker compose -f .devcontainer/docker-compose.yml run --rm app python -m python.scripts.<script_name> [args]`

## Documentation Strategy

This is an open source project. Keep the repo authoritative:

- **Finalized decisions** → `docs/development/decisions/` (ADR format: "Why we chose X over Y")
- **Design specs** → add to the originating ticket, not as a separate ticket
- **Follow-on work that waits on a PR** → a new ticket, "blocked by" the first ticket
- **Do NOT commit** rough specs, exploratory plans, or in-progress design docs to the repo
- Outside contributors treat anything in `main` as gospel — keep it clean

## R Analysis Toolkit (`R/`)

Post-optimization result analysis and visualization scripts. See `R/CLAUDE.md` for conventions.

## Backend API (`python/`)

Python solver and API. See `python/CLAUDE.md` for conventions.
