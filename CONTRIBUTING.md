# Contributing to Equitable Polling Locations

Welcome to Voting Rights Code! Thank you for considering contributing to this project. Whether you're fixing a bug, adding a feature, or improving documentation, your work helps ensure fair access to polling places for voters across communities.

**Equitable Polling Locations** is a Python optimization tool that selects equitable polling locations using the Kolm-Pollak (KP) distance metric. KP minimizes mean voter travel distance while penalizing inequality — higher sensitivity values weight equity more heavily. The model runs in Docker (Linux/amd64).

**Quick start:**

1. Read this guide (especially [Getting Started](#getting-started) and [Code Style](#code-style))
2. [Set up your development environment](#development-environment)
3. Pick an issue or propose a change
4. [Submit a pull request](#submitting-changes)

Questions? [Ask us on Discord](https://discord.com/channels/1106301559811350540/1106301560507609241).

## Table of Contents

<!-- toc -->

- [Getting Started](#getting-started)
- [Codebase Structure](#codebase-structure)
- [Development Environment](#development-environment)
  - [Docker (recommended)](#docker-recommended)
  - [Dev Container — VS Code or Zed (recommended for editor-integrated development)](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development)
  - [Local Development with Conda (optional)](#local-development-with-conda-optional)
  - [IDE Setup for Local Conda (optional)](#ide-setup-for-local-conda-optional)
  - [Database Setup (optional)](#database-setup-optional)
- [Code Style](#code-style)
  - [Python](#python)
  - [R](#r)
- [Testing](#testing)
  - [Unit Tests](#unit-tests)
  - [End-to-End (E2E) Tests](#end-to-end-e2e-tests)
- [Linting](#linting)
- [Submitting Changes](#submitting-changes)
  - [Branching](#branching)
  - [Pull Requests](#pull-requests)
  - [Code Review](#code-review)
  - [Merging](#merging)
- [Writing Documentation](#writing-documentation)
- [AI-Assisted Development](#ai-assisted-development)
  - [Claude Code](#claude-code)
  - [GitHub MCP Server](#github-mcp-server)
  - [Plugins](#plugins)
- [Getting Help](#getting-help)

<!-- tocstop -->


## Getting Started

Before contributing, you'll need a few tools installed.

### Docker (required)

Install one of the following container runtimes:

- **[Docker Desktop](https://www.docker.com/)** — works on macOS, Windows, and Linux
- **[OrbStack](https://orbstack.dev/)** (macOS only) — lighter weight and faster than Docker Desktop on Apple Silicon, with dynamic memory management

#### Memory configuration

The memory Docker needs depends on the work:

- **8 GB:** the solver on small and mid-size counties such as Monongalia County WV, the R analysis, and driving distances for small states. West Virginia's routing graph was built on a 16 GB laptop with Docker at WSL's default for that machine, 7.8 GB.
- **16 GB:** driving distances for larger states.
- **32 GB or more**, with `ORS_XMX=16g`: large counties, and large or many-border states such as Texas. The SCIP optimizer can use a lot of memory on large counties; Tarrant County TX uses around 46 GB.

Set the limit for your runtime:

**Docker Desktop:**

Docker Desktop reserves a fixed amount of RAM regardless of actual usage.

- **macOS:** Docker Desktop → Settings → Resources → Memory → set to the tier that matches your work
- **Windows (WSL):** Create or edit `%USERPROFILE%\.wslconfig` with the tier that matches your work (32 GB shown):
    ```ini
    [wsl2]
    memory=32GB
    ```
    Then restart WSL: `wsl --shutdown`
- **Linux:** Docker Desktop → Settings → Resources → Memory. Alternatively, if running Docker Engine directly (no Desktop), memory is unlimited by default — no configuration needed.

**OrbStack (macOS):**

OrbStack shares your Mac's memory dynamically — it grows and shrinks on demand rather than reserving a fixed block. By default there is no hard cap, but OrbStack may conservatively limit the VM. To check or increase:

```bash
# Check current setting
orb config show

# Set an explicit limit (in MiB) — 32 GB example
orb config set memory_mib 32768
orb restart
```

Verify inside the container with `free -h`. If your Mac has 64 GB of RAM, allocating 48 GB to OrbStack still leaves plenty for macOS and your editor.

### Git LFS

This repository uses [Git LFS](https://git-lfs.com/) for large data files.

1. Download and install Git LFS from [git-lfs.com](https://git-lfs.com/)
    - On Linux/macOS, if the standard install doesn't work, try `sudo ./install.sh` after downloading
2. Run `git lfs install` once before cloning
3. Clone the repository

### Configuration

1. Copy `settings_example.yaml` to `settings.yaml` in the project root
2. The settings file configures different environments (dev, prod, test) and their database connections
3. Additional environments may be configured as necessary

### Verify Your Installation

From the project root, run:

```bash
python run.py test
```

All tests should pass. See [Installation](docs/to_install.md) for full setup details.


## Codebase Structure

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
R/            # Post-optimization result analysis and visualization (see R/CLAUDE.md)
```

The `run.py` wrapper translates commands into Docker calls:

```
run.py <script_name> [args]  →  docker compose -f .devcontainer/docker-compose.yml run --rm app python -m python.scripts.<script_name> [args]
```

A single image powers both the dev container and the host-invoked `run.py` workflow, so editing `environment.yml` or `renv.lock` and rebuilding the image updates both paths at once.

See [Running the Program](docs/to_run.md) for full usage details and examples.


## Development Environment

### Docker (recommended)

Docker is the primary development method. All commands go through `run.py`, which handles Python dependencies, SCIP optimizer setup, and environment configuration inside the container.

```bash
# Run the model locally
python run.py model_run_cli -c NUM ./datasets/configs/<config_set>/<config_name>.yaml

# Run tests
python run.py test

# Run E2E tests
python run.py e2e_tests
```

The config path is a positional argument and accepts a glob — e.g. `./datasets/configs/<config_set>/*.yaml` runs every config in the set.

### Dev Container — VS Code or Zed (recommended for editor-integrated development)

The project ships with a [dev container](https://containers.dev/) config in `.devcontainer/` that gives you a fully-configured Linux environment (conda env with all Python deps, pytest, pylint, Claude Code, Git LFS, native arm64 on Apple Silicon, native amd64 on Windows/Intel) without installing anything locally beyond Docker and your editor. The conda env inside the container is the same one defined by `environment.yml`, so tests and lint behave identically to the Docker and local-conda workflows.

**Prerequisites:**

- Docker (see above)
- Either:
    - **VS Code** with the [Dev Containers extension](https://marketplace.visualstudio.com/items?itemName=ms-vscode-remote.remote-containers)
    - **Zed** (recent version with dev container support — see [Zed caveats](#zed-caveats) below)

**VS Code (recommended) — first open:**

1. Open the project folder in VS Code
2. When prompted "Folder contains a Dev Container configuration file", click **Reopen in Container** (or Command Palette → `Dev Containers: Reopen in Container`)
3. VS Code builds the image automatically on first open (~5-10 minutes; progress shown in the output panel). When `.devcontainer/Dockerfile` or `environment.yml` changes later, do not accept **Rebuild Container** from VS Code. Use the procedure under "Rebuilding after `.devcontainer/Dockerfile` or `environment.yml` changes" below.
4. On first container creation, `postCreateCommand` installs R packages (~15-20 min, runs in the background). You can use the editor while it runs; R-dependent workflows just won't be available until it finishes. Subsequent opens are instant (packages persist in a docker volume).
5. Recommended extensions (Python, Pylint, Debugpy) install automatically inside the container
6. Open any file under `python/tests/` — **▶ Run Test** and **🐞 Debug Test** buttons appear inline above each test function. Test Explorer populates in the sidebar.
7. If you commit from inside the container, check your git name and email: see "Git from inside the container" below.

#### Windows contributors — notes

The dev container works on native Windows (Docker Desktop with WSL2 backend, which is the default) without WSL-side VS Code. A few Windows-specific details:

- **Line endings:** git on Windows defaults to `core.autocrlf=true`, which would otherwise make every file look modified inside the Linux container. The committed `.gitattributes` forces LF in the working tree on all platforms, so this is handled automatically for fresh clones. If you cloned before `.gitattributes` was committed, run once: `git add --renormalize . && git commit -m "chore: renormalize line endings"`.
- **Git auth:** no Windows-specific setup needed. Contributors who want to run `git push/pull` from inside the container use `gh auth login` once (see [Git from inside the container](#git-from-inside-the-container-optional)) — same flow as macOS and Linux.
- **GCP auth:** no Windows-specific setup needed. gcloud authentication happens inside the container (see [Database Setup](#database-setup-optional)) — container-local, so host path differences between `%APPDATA%\gcloud` and `~/.config/gcloud` don't matter.

**Git from inside the container (optional):**

If you want to run `git push/pull` inside the container (rather than from your host terminal), authenticate with GitHub once via device flow. The container doesn't mount your host SSH keys — `gh` provides git credentials instead.

In the container's integrated terminal:

```bash
gh auth login          # pick GitHub.com → HTTPS → "Login with a web browser"
gh auth setup-git      # configures git to use gh as its credential helper
```

`gh auth login` prints a URL and a short code; open the URL in your host browser, paste the code, approve, and come back. Your gh token is saved in the `gh-config` docker volume and persists across container rebuilds — no re-login needed unless you explicitly wipe the volume.

Check that git knows your name and email:

```bash
git config user.name
git config user.email
```

VS Code copies them from your host. If a command prints nothing (for example in Zed, or in a container that was created from the host), set them one time. They are kept in the `git-config` volume:

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

After `gh auth setup-git`, any clone URL (HTTPS or SSH) works for pull/push from inside the container. Alternatively, run git commands from your host terminal as usual — the project files are shared between host and container either way.

**SSH caveat under VS Code.** The Dev Containers extension forwards your host's SSH agent socket into shells it spawns — you'll see `SSH_AUTH_SOCK` set in VS Code terminals but not in the container's base env (`docker exec equitable-polling-locations-app-1 env` shows nothing). That means `git clone git@github.com:...` and other SSH operations also work under VS Code, using your host's in-memory keys. Under Zed there is no such forwarding. The exact socket path varies by VS Code version and host OS; the forwarding behavior is stable, the path isn't. The `gh` HTTPS credential helper is the canonical recommendation because it works in both editors and doesn't depend on the host having an SSH agent running.

#### Zed caveats

Zed's dev container pipeline has a bug where `build:` in `docker-compose.yml` is effectively ignored — it extracts only the Dockerfile's `FROM` line and skips every `RUN`/`COPY` step after it. As a result Zed cannot build this project's image directly. **Workaround: pre-build the image manually from your host terminal before opening in Zed:**

```bash
docker compose -f .devcontainer/docker-compose.build.yml build
```

Then open the project in Zed — it will start a container from the pre-built image. One-time setup per Zed contributor: Command Palette → search for `toolchain` → choose `/opt/conda/envs/equitable-polls/bin/python`. Zed's test runner needs this to find `pytest`. Additional pytest and pylint tasks are available via Command Palette → `task: spawn` (defined in `.zed/tasks.json`).

The command above builds straight to the tag `latest`. Use it only for the first build, when you have no image yet. When `.devcontainer/Dockerfile` or `environment.yml` changes later, use the procedure under "Rebuilding after `.devcontainer/Dockerfile` or `environment.yml` changes" below, which tests the new image before it replaces the one in use.

VS Code's dev container extension does not have this bug — VS Code users have no manual pre-build step.

These caveats were written for an older Zed. They have not been checked again against a current Zed version; if Zed builds the image for you, the pre-build step is not needed.

#### Host-created container (the editor stays on the host)

You can also create the container from a host terminal and use your editor as a plain editor, with no dev-container mode. The container then does not depend on the editor: an editor restart does not touch it.

```text
host terminal ──▶ docker compose up -d ──▶ container (long-lived)
editor on the host ──▶ edits the files in the project folder (shared with the container)
one terminal ──▶ docker compose exec ──▶ a shell inside the container
```

1. Create the container, only when none exists:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml up -d
    ```

2. Run the setup script by hand, one time after each creation. No editor runs it for a host-created container:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml exec -u vscode app bash .devcontainer/post-create.sh
    ```

3. Open a shell in the container:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml exec -u vscode app bash
    ```

    The variables from the compose file (`PATH`, `CLAUDE_CONFIG_DIR`, and the others) are set in this shell.

4. For daily use, stop and start the container:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml stop
    docker compose -f .devcontainer/docker-compose.yml start
    ```

> **CAUTION:** `docker compose up -d` replaces a container when its configuration is different from the compose file, and everything that was installed by hand inside the old container is lost. Use `up -d` on purpose, after a change to the compose file or to the image. Otherwise use `start`.

> **CAUTION:** In this workflow, do not click **Reopen in Container** or **Rebuild Container** in the editor. The editor can replace the container that you created.

One launcher owns the long-lived container: the host terminal or the editor, not the two in turn.

**Verifying the container is ready:**

In the container's integrated terminal:

```bash
pytest --version       # should print: pytest 9.0.3
pylint --version       # should print: pylint 4.0.x
R --version            # should print: R version 4.3.x
claude --version       # should print a Claude Code version
ssh -T git@github.com  # should print: Hi <username>! You've successfully authenticated...
```

For R, also run the packages smoke test — but note that the R package install may still be running in the background on first open (see next subsection):

```bash
Rscript R/tests/r_smoke_test.R
```

**R: first-time setup**

R is configured automatically as part of the Dev Container flow — no manual setup steps beyond opening the project. Here's what happens and how to verify / troubleshoot:

1. **R binary + system libs** (`r-base`, `libgdal-dev`, `libproj-dev`, etc.) are installed during the image build. No action from you.

2. **R packages** install automatically on first container creation via `postCreateCommand`, which runs `bash .devcontainer/post-create.sh`. That script ends by calling `.devcontainer/run_r_install.sh`, which installs renv and runs `renv::restore()` against `renv.lock`. This takes **~15-20 minutes** the first time and runs in the background — you can use the editor for non-R work (Python tests, editing, terminal) while it finishes.

3. **Packages persist across container recreations** in a docker volume named `equitable-polling-locations_r-site-library`, so the 15-minute install only happens once per developer. Rebuilding the image does not wipe the volume.

**Verify R is ready:**

```bash
Rscript R/tests/r_smoke_test.R
```

Expected output: `OK: R 4.3.x with N packages loadable`, where N is the number of packages in `renv.lock`. The test reads the list from `renv.lock`, so the count changes when the lock file does.

**If the smoke test reports missing packages:**

Check whether the background install is still running:

```bash
ps -ef | grep Rscript | grep -v grep
```

- **Running:** wait for it to finish. The install writes its log to `/tmp/r-install.log`; `tail -f` it, or rerun the smoke test periodically.
- **Not running:** the install failed. It leaves a marker at `~/.r-install-failed` and the log at `/tmp/r-install.log`. Each new terminal repeats the warning until an install succeeds. A terminal without the warning does not prove that R works, so run the smoke test. Retry the install manually:
    ```bash
    bash .devcontainer/run_r_install.sh
    ```

**To force a clean R package reinstall** (e.g. if a package gets corrupted), wipe the docker volume from the **host terminal** and restart the container:

```bash
docker volume rm equitable-polling-locations_r-site-library
```

The next container start re-runs the full install.

**Adding or removing R packages** later — see [R Package Management](#r-package-management).

**Using R outside the Dev Container** — see [Working outside the Dev Container](#working-outside-the-dev-container).

**Rebuilding after `.devcontainer/Dockerfile` or `environment.yml` changes:**

The procedure builds the new image under a separate name, tests it, and only then switches. Run every command from a host terminal, in the repository root. The commands are the same in PowerShell on Windows and in a Mac or Linux terminal.

> **CAUTION:** Never run `docker compose down -v`. The `-v` option deletes the volumes that hold your logins (GitHub, Google Cloud, Claude Code) and the R packages.

> **CAUTION:** Every checkout and worktree on your machine uses the image tag `equitable-polling-locations-app:latest`. After step 5, all of them run on the new image, including branches that do not have the new `environment.yml`. A rebuild from an older branch moves the image back.

> **CAUTION:** After a pull that changes the files in `.devcontainer/`, VS Code can offer **Rebuild Container**. Do not accept it. That rebuild builds straight to `latest`, with no test and no way back. Dismiss the prompt and use the steps below.

Before step 1, check the names of your volumes:

```bash
docker volume ls
```

They must start with `equitable-polling-locations_`, for example `equitable-polling-locations_claude-state`. If they have another prefix, stop and ask a maintainer. The new container would not find volumes with another prefix, and your logins and R packages would look lost.

1. Keep the image that you have, so that you can go back:

    ```bash
    docker tag equitable-polling-locations-app:latest equitable-polling-locations-app:previous
    ```

2. Build the new image under a candidate tag, not `latest`:

    ```bash
    docker build -t equitable-polling-locations-app:candidate -f .devcontainer/Dockerfile .
    ```

3. Test the candidate through compose. The second compose file, `.devcontainer/docker-compose.candidate.yml`, replaces only the image name:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml -f .devcontainer/docker-compose.candidate.yml run --rm app python -c "import sys; print(sys.executable, sys.version)"
    docker compose -f .devcontainer/docker-compose.yml -f .devcontainer/docker-compose.candidate.yml run --rm app pytest -m "not e2e_db"
    ```

    Leave out `-m "not e2e_db"` to include the database tests, if you have the `test` environment and credentials.

    The first command must print `/opt/conda/envs/equitable-polls/bin/python`. Do not test with a plain `docker run`: in this image a bare `python` there is the base conda Python, not the project environment.

4. Close every session in the container: Claude Code, terminals, and the editor if it is attached. In VS Code, use **File → Close Remote Connection**.

    If your container was created before `CLAUDE_CONFIG_DIR` was set in the compose file, do the one-time check below the procedure now, before step 5.

5. Remove the container and make the candidate the image:

    ```bash
    docker compose -f .devcontainer/docker-compose.yml down
    docker tag equitable-polling-locations-app:candidate equitable-polling-locations-app:latest
    ```

    If the routing service (ORS) is running, `down` prints `Resource is still in use` for the network. That is expected. Go on to the next command.

6. Create the container again.
    - **Host-created container:** steps 1 and 2 of [Host-created container](#host-created-container-the-editor-stays-on-the-host).
    - **VS Code:** open the folder and choose **Reopen in Container**.
    - **Zed:** open the project. See [Zed caveats](#zed-caveats).

7. Check the new container. From the host, `docker ps` must show the container `equitable-polling-locations-app-1`. Then, in a shell inside the container:

    ```bash
    python --version       # the version in environment.yml
    claude --version
    gh auth status
    Rscript R/tests/r_smoke_test.R
    ```

    Claude Code must start with no login and must list your earlier sessions. If you use `run.py` from the host, one command that reads BigQuery must work.

    If you use the routing service (ORS), stop it and start it again from this checkout (`python run.py ors_down_cli`, then `python run.py ors_up_cli <state>`), so that the new container can reach it.

    The first time that the container has the `git-config` volume, set your name and email in the container. They are kept in the volume from then on:

    ```bash
    git config --global user.name "Your Name"
    git config --global user.email "you@example.com"
    ```

8. To go back, if a check fails: check out the branch that you had, then

    ```bash
    docker compose -f .devcontainer/docker-compose.yml down
    docker tag equitable-polling-locations-app:previous equitable-polling-locations-app:latest
    ```

    and create the container again (step 6).

**One time only, for a container that was created before `CLAUDE_CONFIG_DIR` was set in the compose file.** Before step 5, check where the Claude Code state file is:

```bash
docker exec -u vscode equitable-polling-locations-app-1 ls -la /home/vscode/.claude.json
```

If the output starts with `l`, the file is a link into the volume, and you have nothing to do. If it starts with `-`, the file is a plain file outside the volume. Copy it into the volume, or Claude Code starts as a first launch after the rebuild:

```bash
docker exec -u vscode equitable-polling-locations-app-1 cp -p /home/vscode/.claude.json /home/vscode/.claude/.claude.json
```

**File owner on a Linux host.** `.devcontainer/devcontainer.json` sets `"updateRemoteUserUID": false`, so the user `vscode` in the container keeps user ID 1000. On a Linux host where your user ID is not 1000, files that the container writes in the project folder belong to ID 1000 on the host. With normal folder permissions, the container user then cannot write in the project folder, and the setup script stops with a message. Build the image by hand with your own ID, before the first open: `docker compose -f .devcontainer/docker-compose.build.yml build --build-arg USER_UID=$(id -u) --build-arg USER_GID=$(id -g)`. For a later rebuild, add the same two `--build-arg` options to the `docker build` command in step 2 of the rebuild procedure. This path is not tested yet.

The R packages persist in a docker volume independently of the image, so they don't reinstall on image rebuild. To force a clean R reinstall: `docker volume rm equitable-polling-locations_r-site-library`.

**What's in the container:**

- Python 3.12 + the pinned conda env `equitable-polls` (pytest, pylint, geopandas, etc.) — baked into the image
- **R 4.3** + the project's R packages (`data.table`, `sf`, `ggplot2`, `bigrquery`, `lintr`, `styler`, `languageserver`, etc. — the pinned list is `renv.lock`) — R binary baked into image; packages installed on first container start and persisted in a docker volume
- `claude` CLI (for [Claude Code](#claude-code)), installed with the native installer so that it updates itself, and Node.js 22 for Claude Code plugins
- Git + Git LFS + `gh` CLI (GitHub CLI — used as git's credential helper for HTTPS operations; see [Git from inside the container](#git-from-inside-the-container-optional))
- **gcloud CLI + auth state** persisted in a docker volume (`gcloud-config`), isolated from host — run `gcloud auth application-default login --no-launch-browser` once per machine; credentials feed BigQuery and other GCP calls automatically via `GOOGLE_APPLICATION_CREDENTIALS`
- **gh auth state** persisted in a docker volume (`gh-config`), isolated from host — `gh auth login` once per machine, no host SSH keys needed
- **Git's global settings** (name, email) persisted in a docker volume (`git-config`) — set them once per machine with `git config --global`
- **Claude Code state** persisted in a docker volume (`claude-state`), isolated from host Claude — container auth, MCP servers, and plugins survive rebuilds and don't cross-contaminate with your host Claude install

**Using the container's integrated terminal:**

Both VS Code and Zed open the editor's integrated terminal *inside* the running container — no SSH, no `docker exec`, no prefixing commands with `docker compose run`. The conda env is already active on `PATH`, so you can run project tools directly.

How to open the terminal:

- **VS Code:** press ``Ctrl+` `` (backtick), or *View → Terminal*, or Command Palette → `Terminal: Create New Terminal`
- **Zed:** press ``Ctrl+` ``, or *View → Toggle Terminal*

To confirm the terminal is inside the container, the prompt should look like `vscode@<container-id>:/workspaces/Equitable-Polling-Locations $`. You can double-check with:

```bash
whoami       # prints: vscode
uname -a     # prints a Linux kernel (even on a Mac or Windows host)
pwd          # prints: /workspaces/Equitable-Polling-Locations
```

Common commands to run in the container terminal:

```bash
# Run tests
pytest                              # all unit + e2e tests
pytest python/tests/model_data_test.py
pytest python/tests/e2e/ -m e2e_csv

# Lint
pylint python/

# CLI scripts (the script runs in the same container, not a new one)
python -m python.scripts.model_run_cli -c 5 datasets/configs/testing/testing_config_no_bg.yaml

# Claude Code
claude

# Python REPL with the project env loaded
python
```

`run.py` also works inside the container — it detects `/.dockerenv` and runs commands directly instead of trying to spawn another container. So `python run.py test`, `python run.py lint`, `python run.py r_test`, and `python run.py <script_name>` all work identically whether you invoke them from the host or from inside the dev container. Use whichever is convenient.

### Local Development with Conda (optional)

> Skip this section if you're using Docker (the recommended path) — `run.py` already provides everything below inside the container.

Conda can be set up for local development without Docker. This is useful for IDE integration and debugging.

1. Install conda if you do not have it already
    - This project uses SCIP as an optimizer, which is easily installed using conda but not using pip
    - If you do not have conda installed already, use the relevant instructions [here](https://conda.io/projects/conda/en/latest/user-guide/install/index.html)
2. Create and activate the conda environment (on Windows, use Anaconda Prompt):
    ```bash
    conda env create -f environment.yml
    conda activate equitable-polls
    ```

#### Updating the conda environment

When `environment.yml` changes (a dependency is added, removed, or pinned to a new version), sync your local env rather than recreating it:

```bash
conda activate equitable-polls
conda env update -f environment.yml --prune
```

`--prune` removes packages that are no longer listed in `environment.yml`, keeping your env in lockstep with the file. If the update fails or the env drifts badly, fall back to a clean rebuild:

```bash
conda deactivate
conda env remove -n equitable-polls
conda env create -f environment.yml
```

Docker and Dev Container users: the conda env is baked into the image, so `environment.yml` changes are picked up at image rebuild. Follow the procedure under "Rebuilding after `.devcontainer/Dockerfile` or `environment.yml` changes" in the [Dev Container](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development) section: build under a candidate tag, test it, then switch. A rebuilt image benefits both the dev container and host-invoked `run.py` — they share one image.

### IDE Setup for Local Conda (optional)

> If you're using the [Dev Container](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development), skip this section — everything below is already configured automatically inside the container.

For inline diagnostics and type/lint feedback while editing against a local conda environment, point your IDE at the `equitable-polls` conda environment's Python interpreter. The editor will pick up Pylint from that environment along with the project's `.pylintrc`.

**VS Code:**

1. Install the [Python extension](https://marketplace.visualstudio.com/items?itemName=ms-python.python) and the [Pylint extension](https://marketplace.visualstudio.com/items?itemName=ms-python.pylint) (VS Code will prompt you — these are in `.vscode/extensions.json`)
2. Command Palette → `Python: Select Interpreter` → choose the `equitable-polls` conda environment
3. Pytest discovery and inline **▶ Run Test** / **🐞 Debug Test** buttons come from `.vscode/settings.json` (already committed)
4. The Pylint extension auto-detects `.pylintrc` at the project root

**Zed:**

1. Zed ships with Python language server support out of the box
2. Command Palette → select toolchain → choose the `equitable-polls` conda environment's Python interpreter
3. Project-level settings in `.zed/settings.json` and pytest/pylint tasks in `.zed/tasks.json` are already committed. See the [Zed Python docs](https://zed.dev/docs/languages/python) for additional options.

If you prefer running pylint outside the editor, use `python run.py lint` (see [Linting](#linting)).

### Database Setup (optional)

Database-backed workflows require GCP Application Default Credentials and a configured environment in `settings.yaml`.

- **Authenticate inside the container** via device flow. From the container's integrated terminal:
    ```bash
    gcloud auth application-default login --no-launch-browser
    ```
    gcloud prints a URL — open it in your host browser, approve the consent, copy the returned verification code, and paste it back in the container. Credentials are saved to the `gcloud-config` docker volume and persist across container rebuilds (re-authenticate only if you `docker volume rm` the volume).
- Use **scratch datasets** for development and testing — never develop directly against production
- Run `alembic upgrade head` to initialize or update the database schema

See [Database](docs/database.md) for full documentation on schema, imports, scratch dataset setup, and Alembic migrations.

### R Package Management

R packages are managed by [renv](https://rstudio.github.io/renv/). The repo's `renv.lock` is the canonical pinned package set (covers ~129 packages, including transitives). The dev container's `postCreateCommand` (`run_r_install.sh`) bootstraps renv and runs `renv::restore()` against `renv.lock` automatically, so no manual setup is needed inside the container.

**To add a new R package:**

```bash
Rscript -e 'renv::install("pkg-name")'
Rscript -e 'renv::snapshot()'    # captures the new state into renv.lock
```

Then commit `renv.lock`. The R smoke test (`python run.py r_test`) reads its package list from `renv.lock` directly, so there's no separate list to keep in sync.

**To update an existing R package:**

```bash
Rscript -e 'renv::install("pkg-name@x.y.z")'   # specific version
# or
Rscript -e 'renv::update("pkg-name")'           # latest compatible
Rscript -e 'renv::snapshot()'
```

Then commit `renv.lock`.

**Smoke-testing the R env:**

```bash
python run.py r_test
```

Loads every package in `renv.lock` and reports any that fail to load.


## Code Style

### Python

This project follows the [Google Python style guide](https://google.github.io/styleguide/pyguide.html) for all new code. Pylint (see `.pylintrc`) is the project's linter and should be run before merges via `python run.py lint`.

- **Indentation:** 4 spaces
- **Line length:** 120 characters maximum
- **Naming:** `snake_case` for functions and variables, `PascalCase` for classes, `UPPER_CASE` for constants
- **Readability over brevity:** Spell out variable names (`polling_location` not `pl`, `equity_score` not `eq_s`). Short names are acceptable only for loop counters and lambdas.

#### Docstrings

All new functions, methods, and classes must include a Google-style docstring:

```python
def example(value: int) -> str:
    """One-line summary of what the function does.

    Args:
        value: Description of the parameter.

    Returns:
        Description of the return value.

    Raises:
        ValueError: When and why it is raised.
    """
```

When code is changed or refactored, update any affected docstrings to stay accurate.

#### Comments

Inline comments should explain *why*, not restate *what* the code does. Keep them concise and follow PEP 8 (single space after `#`, sentence case).

### R

The R analysis scripts in `R/` follow the [tidyverse style guide](https://style.tidyverse.org/).

- **Naming:** `snake_case` for all names. Files: `snake_case.R`
- **Assignment:** Preferentially use `<-`. Only use `=` when `<-` will cause an error (E.g. when using named variables). 
- **Data manipulation:** This project uses data.table — use `dt[i, j, by]` idiom. Only use dplyr verbs when there is no way to perform the action using data.table.
- **Vectorize operations:** Avoid explicit loops for element-wise work. Use `seq_along(x)` / `seq_len(n)`, never `1:length(x)`.
- **Linting:** Lint with `lintr::lint()`. Format with `styler::style_file()`.


## Testing

### Unit Tests

Unit tests live in `python/tests/` and cover the solver, model data, config loading, and utilities. Run them via Docker:

```bash
python run.py test
```

Or locally with a conda environment:

```bash
pytest
```

If you're using the [Dev Container](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development), you can also run and debug individual tests directly from the editor via the **▶ Run Test** / **🐞 Debug Test** buttons that appear above each `def test_*` function.

The R code has no unit tests (yet).

### End-to-End (E2E) Tests

E2E tests exercise the full CLI scripts via subprocess, verifying that each command produces correct output files and database records. They live in `python/tests/e2e/`.

Test data is automatically templated from `datasets/polling/testing/` with a unique session ID per run, so multiple test runs (even concurrent ones) will not interfere with each other.

There are two categories of E2E tests:

- **CSV tests (`e2e_csv`)** — Test CSV-based workflows (`model_run_cli`, `auto_generate_config`). These always run and require no external dependencies.
- **DB tests (`e2e_db`)** — Test database-backed workflows (`db_import_*_cli`, `model_run_db_cli`). **Prerequisites:** a `test` environment configured in `settings.yaml` and valid GCP Application Default Credentials — see [Setting Up DB Tests](#setting-up-db-tests) below. Behavior when DB setup is missing depends on how the tests are invoked:
    - **Mixed runs** (e.g. `python run.py e2e_tests` with no marker, or `-m e2e_csv`): DB tests skip gracefully so offline development keeps working.
    - **DB-only runs** (e.g. `python run.py e2e_tests -m e2e_db`, or pointing pytest at a DB-only test file): missing `settings.yaml` or no `test:` entry **aborts the session with an error**. Opting into DB tests without configuring them is treated as a usage error, not silently skipped.
    - **Connection failures** when `settings.yaml` *is* configured (expired credentials, network issues, etc.): tests **error** rather than skip — a configured environment is an opt-in declaration that the DB should be reachable.

#### Running E2E Tests

Via Docker (recommended):

```bash
# All E2E tests
python run.py e2e_tests

# CSV tests only (no DB or GCP credentials required)
python run.py e2e_tests -m e2e_csv

# DB tests only (requires 'test' environment in settings.yaml + GCP credentials)
python run.py e2e_tests -m e2e_db

# Run a specific test file
python run.py e2e_tests python/tests/e2e/test_model_run_cli.py

# Verbose output
python run.py e2e_tests -v
```

Or locally with a conda environment:

```bash
pytest python/tests/e2e/
pytest python/tests/e2e/ -m e2e_csv
```

#### Inspecting E2E Outputs

By default the E2E suite cleans up every file and directory it generates after the session finishes. Pass `--keep-e2e-outputs` to skip the filesystem cleanup and inspect the inputs and outputs of each run — useful when a test fails and you want to look at what the solver actually produced, or when you want to reproduce a single run by hand.

```bash
# Host
python run.py e2e_tests -m e2e_csv --keep-e2e-outputs

# Dev container or local conda
pytest python/tests/e2e/ -m e2e_csv --keep-e2e-outputs
```

Each session is namespaced by a random ID `e2e_<6 hex chars>` and writes to four directories under `datasets/`:

| Path | Contents |
| --- | --- |
| `datasets/polling/e2e_<sid>/` | Inputs the run consumed: copied potential locations CSV plus 8 distance CSV variants |
| `datasets/driving/e2e_<sid>/` | Source driving distances CSV |
| `datasets/configs/e2e_<sid>/` | 8 generated YAML configs plus 1 autogen template (the inputs each test fed into the solver) |
| `datasets/results/e2e_<sid>_results/` | **Model outputs** — `_results.csv`, `_precinct_distances.csv`, `_residence_distances.csv`, `_edes.csv` for each variant |

The `_results/` directory is usually the most useful for debugging. To reproduce a single run by hand:

```bash
python run.py model_run_cli -c 1 ./datasets/configs/e2e_<sid>/e2e_<sid>_config_basic.yaml
```

The four directories are gitignored (see the `e2e_*` rules in `.gitignore`), so retained outputs will not show up in `git status` or be accidentally committed.

**Cleanup when you're done:**

```bash
rm -rf datasets/polling/e2e_* datasets/driving/e2e_* datasets/configs/e2e_* datasets/results/e2e_*_results
```

The flag does **not** affect database cleanup — the `e2e_db` session still purges its BigQuery rows at start and end as described in [Setting Up DB Tests](#setting-up-db-tests) below.

#### Setting Up DB Tests

To run the DB E2E tests:

1. Ensure `settings.yaml` has a `test` environment configured (see `settings_example.yaml`)
2. Ensure GCP Application Default Credentials are set up **inside the container** — see [Database Setup](#database-setup-optional) for the in-container `gcloud auth application-default login --no-launch-browser` flow. Credentials persist in the `gcloud-config` docker volume.
3. Run via `python run.py e2e_tests -m e2e_db` — whether invoked from the host or from inside the container, the tests pick up credentials from the volume automatically.

DB tests do not auto-clean their data — `e2e_`-prefixed rows accumulate in the test dataset across runs so they're available for manual inspection and feature-development work. Run an on-demand purge when the dataset gets bulky (no script ships with the repo today; a `bq query` against your test dataset filtered by `WHERE config_set LIKE 'e2e_%'` is the simplest interim approach).

**One test dataset per schema.** The dataset your `test` environment points at must match the migrations on the branch you test. The shared dataset for `dev` is `tests_dev`. Do not run migrations from a feature branch against it: the extra columns make `dev`'s import tests fail with `Column mismatch`. For a branch that adds a migration, create a dataset of its own (`bq mk --dataset <project>:<name>`) and add it to `settings.yaml` under its own environment name. Alembic picks its dataset from the `ENV` variable, so migrate with `ENV=<name> alembic upgrade head` from that branch. Point `test` at the new dataset while you work on the branch, and back at `tests_dev` when you are done.

### Pre-Merge Checklist

Before merging any change, run:

```bash
python run.py test
pylint python/
```

All tests and lints must pass.


## Linting

### Python

Pylint is bundled with the project's Python environment via `environment.yml`, so Docker and conda users get it automatically.

**Docker (recommended):**

```bash
python run.py lint
```

**Local conda environment:**

```bash
conda activate equitable-polls
pylint python/
```

**Other setups** (neither Docker nor conda): install Pylint manually, then run it:

```bash
pip install pylint
pylint python/
```

Pylint reads rules from `.pylintrc` at the project root (Google Python style).

- **Warnings are errors** — fix all Pylint warnings. Do not add `# pylint: disable` without a comment explaining why the suppression is necessary.
- pytest treats Python warnings as test failures (see `pytest.ini`). Do not pass `-W error`; it cancels the exceptions in that file.

### R

R, along with `lintr`, `styler`, and all the R packages used by the analysis scripts, is pre-installed inside the [Dev Container](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development).

#### Running R in the container

From the container's integrated terminal (``Ctrl+` ``):

```bash
# Interactive R REPL
R

# Run a one-off script
Rscript path/to/script.R

# Smoke-test that R and all packages are loadable
Rscript R/tests/r_smoke_test.R
```

#### Running R from the IDE

**Zed:** R tasks are pre-configured in `.zed/tasks.json`. Open the command palette (Cmd+Shift+P) → `task: spawn` → pick one:

| Task | What it does |
|------|-------------|
| **R: smoke test** | Verifies every package in `renv.lock` loads |
| **R: run current file** | Runs whichever `.R` file is open via `Rscript` |
| **R: lint current file** | Runs `lintr::lint()` against the open `.R` file |

Zed does not have inline R play buttons (no R language server integration); use tasks or the terminal REPL for interactive work.

**VS Code:** Install the [R extension](https://marketplace.visualstudio.com/items?itemName=REditorSupport.r) for syntax highlighting, an integrated R terminal, an inline plot pane, and send-to-REPL line execution. You can also run R scripts via the built-in terminal.

#### Running R from the host

From the **host** (Mac/Linux/WSL), you can invoke R in the dev container image without opening an editor:

```bash
# Smoke-test that R is set up correctly
python run.py r_test

# Run an R script inside a one-shot container
docker compose -f .devcontainer/docker-compose.yml run --rm app Rscript path/to/script.R
```

#### Linting and formatting

From an R session, `Rscript -e`, or the Zed lint task:

```r
lintr::lint("path/to/file.R")
styler::style_file("path/to/file.R")
```

#### Adding or updating R packages

See [R Package Management](#r-package-management). The pinned package set is `renv.lock`; add or update with `renv::install()` and `renv::snapshot()`, then commit `renv.lock`. The smoke test reads `renv.lock`, so there is no second list to edit.

#### Working outside the Dev Container

If you prefer a local R install, you have two options:

- **Pinned versions (recommended):** install renv, then restore the project's lock file into your library:
    ```r
    install.packages("renv")
    renv::restore()
    ```
- **Latest CRAN versions:** the convenience script at the repo root installs the project's direct dependencies without pinning:
    ```r
    source("install_r_packages.R")
    ```
    Its header explains that it is for local installs only and does not drive container builds.


## Submitting Changes

### Branching

Create a feature branch from `main` for your work. Check in with the team early to surface any unwritten requirements or overlapping work.

### Pull Requests

When your change is ready:

1. Ensure all tests pass (`python run.py test`)
2. Ensure lint passes (`pylint python/`)
3. Include tests for new features
4. Write a clear PR description explaining what changed and why

### Code Review

All pull requests require review by a maintainer from Voting Rights Code before merge.

- Request reviews early for larger features — don't wait until the entire feature is complete
- If polishing a feature for merging is not what you're up for, that's okay. Tag it, and someone will get to it eventually
- Reviewers: respond promptly and be realistic about what support you can provide

### Merging

- Do not merge into `main` until the code is polished
- All tests and lint must pass
- Larger features may require intermediate code reviews on feature branches before the final merge


## Writing Documentation

This is an open source project. Outside contributors treat anything in `main` as gospel — keep the repo authoritative.

- **Finalized decisions** go in `docs/development/decisions/` using ADR format ("Why we chose X over Y") — e.g. `0001-validate-verification-metrics-against-adversarial-examples.md`, on designing diagnostic checks for exploratory analysis work
- **Specs and plans** go on the originating issue or ticket, not as separate files in the repo
- **Do NOT commit** rough specs, exploratory plans, or in-progress design docs to the repo


## AI-Assisted Development

### Claude Code

You can run Claude Code either on your host system or inside the dev container. Use whichever fits your workflow; both work against the same repository.

**Inside the Dev Container (recommended if you already develop in-container):**

The `claude` CLI is pre-installed in the image (baked in at build time via `.devcontainer/Dockerfile`). To start it:

1. **Open the project in your editor in the container:**
    - **VS Code:** open the project folder → click *Reopen in Container* if prompted, or Command Palette → `Dev Containers: Reopen in Container`
    - **Zed:** open the project folder. Zed detects `.devcontainer/devcontainer.json` and attaches to (or builds) the container automatically. When it finishes, you'll be "inside" the container.
    - If this is the first time, the container will build (several minutes — conda solve + Node install + Claude install). Subsequent opens reuse the existing container and take seconds.

2. **Open the integrated terminal inside the container:**
    - Press ``Ctrl+` `` (backtick) in either editor. See [Using the container's integrated terminal](#dev-container--vs-code-or-zed-recommended-for-editor-integrated-development) for other ways to open it and how to verify you're inside the container.

3. **Start Claude Code:**
    ```bash
    claude              # interactive session
    claude --help       # command-line help
    ```
    On first run, Claude Code prompts you to authenticate via a browser. Follow the link it prints, log in, and paste the returned code back into the terminal. `Ctrl+D` or typing `/exit` ends the session.

**Your Claude Code state lives in an isolated docker volume** (`claude-state`), separate from your host's `~/.claude/`. Container and host can run different Claude versions, install different plugins, and authenticate independently without interfering with each other. The volume survives container recreations and image rebuilds, so you only need to log in once per machine (or once after `docker volume rm`).

- **First run in the container:** `claude` will prompt you to authenticate via browser. Log in once; subsequent runs read the saved auth from the volume.
- **Plugins and MCP servers installed on your host DO NOT appear in the container** (and vice versa). Install them separately inside the container via `/plugins` and `claude mcp add` if you need them in both places. See [GitHub MCP Server](#github-mcp-server) below for an example.
- **To reset the container's Claude state** (forget auth, plugins, MCP config): from the **host terminal**, `docker volume rm equitable-polling-locations_claude-state`, then restart the container. Next `claude` run will prompt for login again.
- **The Claude Code sandbox does not run inside the container.** `.claude/settings.json` turns the sandbox on, but the image does not have the two programs that the sandbox needs on Linux (`bubblewrap` and `socat`). Inside the container, Claude Code runs its commands without the sandbox, so the permission rules in `.claude/settings.json` are the only limit on them.

**On the host (alternative):**

Install Claude Code following the official instructions at [claude.ai/download](https://claude.ai/download). Use this if you prefer to keep AI tooling outside the container entirely. Host and container Claude installs are now fully independent — changes to one don't affect the other.

### GitHub MCP Server

Claude Code uses the GitHub MCP server to create and manage issues and pull requests. To set it up:

1. **Generate a fine-grained personal access token:**
    1. Go to [github.com/settings/tokens?type=beta](https://github.com/settings/tokens?type=beta)
    2. Click **Generate new token**
    3. Under **Repository access**, select **Only select repositories** and choose `Voting-Rights-Code/Equitable-Polling-Locations`
    4. Under **Permissions → Repository permissions**, grant:
        - **Issues** — Read and write
        - **Pull requests** — Read and write
    5. Click **Generate token** and copy it

2. **Add the MCP server to Claude Code:**

    ```bash
    claude mcp add github -s user -e GITHUB_PERSONAL_ACCESS_TOKEN="<your-token>" -- npx -y @modelcontextprotocol/server-github
    ```

    Using `-s user` keeps the token out of the repo (stored in `~/.claude/.mcp.json`).

3. **Verify:** Restart Claude Code and run `/mcp`. The `github` server should show as connected.

### Plugins

The following plugins from `claude-plugins-official` are declared in `.claude/settings.json`'s `enabledPlugins` block:

- **superpowers** — planning, code review, and development workflow skills
- **commit-commands** — commit, push, and PR shortcuts
- **pyright-lsp** — Python type checking and language server integration

`.devcontainer/post-create.sh` registers the `claude-plugins-official` marketplace and pre-installs these on first container boot, so they are ready the first time you run `claude`. A fresh `claude-state` volume has no marketplaces registered by default — without post-create.sh, the declared plugins would silently fail to resolve. To force a reinstall (e.g., after `docker volume rm equitable-polling-locations_claude-state`), rerun `bash .devcontainer/post-create.sh` inside the container or rebuild the container.

To see or manage the installed plugin set interactively, run `/plugins` inside a Claude session.


## Getting Help

- **Discord:** [Ask us on Discord](https://discord.com/channels/1106301559811350540/1106301560507609241) — we'd love to talk to you, even if you're just browsing
- **Check in early:** If you're unsure who else is working on a relevant part of the project, ask. If you don't understand how someone else is approaching a problem, ask them.
- **We ask for help when we need it, and get it.** Don't hesitate to reach out.
