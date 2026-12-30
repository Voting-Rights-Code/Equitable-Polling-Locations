#!/usr/bin/env bash
#
# Entry point for devcontainer.json's postCreateCommand. Consolidates what
# was previously a long `&&`-chained inline string. Benefits:
#
#   1. Output is tee'd to /tmp/post-create.log. Zed does not surface
#      postCreateCommand stdout/stderr anywhere in its UI, so the log is
#      the canonical place to diagnose first-boot failures.
#   2. Volume mount points are self-healed at runtime. The Dockerfile
#      pre-creates and chowns /home/vscode/.claude and /home/vscode/.config
#      subdirs, but fresh named volumes can mount as root:root depending on
#      Docker version, and image-time ownership does not always propagate.
#   3. Best-effort plugin pre-install so a fresh claude-state volume doesn't
#      leave declared plugins silently unresolved on first `claude` run.
#
# Rerun manually at any time to re-apply: `bash .devcontainer/post-create.sh`
# inside the container (e.g. after `docker volume rm`-ing one of the auth
# volumes).

set -euo pipefail

exec > >(tee -a /tmp/post-create.log) 2>&1
echo "=== post-create.sh starting at $(date -Iseconds) ==="

# ---------------------------------------------------------------------------
# Volume mount-point self-heal
# ---------------------------------------------------------------------------
# Named volumes (claude-state, gh-config, gcloud-config) can first-mount as
# root:root. sudo here is the passwordless grant from the Dockerfile's
# sudoers entry for vscode. The .keep files ensure each volume has at
# least one vscode-owned entry, which helps Docker propagate ownership on
# subsequent mounts.
sudo mkdir -p /home/vscode/.claude \
              /home/vscode/.config/gh \
              /home/vscode/.config/git \
              /home/vscode/.config/gcloud
sudo touch /home/vscode/.claude/.keep \
           /home/vscode/.config/gh/.keep \
           /home/vscode/.config/git/.keep \
           /home/vscode/.config/gcloud/.keep
sudo chown -R vscode:vscode /home/vscode/.claude /home/vscode/.config

# Claude Code's state file (.claude.json) needs no handling here. The compose
# file sets CLAUDE_CONFIG_DIR=/home/vscode/.claude, so Claude Code keeps the
# file inside the claude-state volume.

# ---------------------------------------------------------------------------
# git plumbing
# ---------------------------------------------------------------------------
# safe.directory handles the UID-mismatch git reports when the repo is
# mounted from a host with a different owner. lfs install/pull happens
# here (not at image time) because it needs the bind-mounted repo.
# --replace-all with --fixed-value keeps exactly one line for the workspace:
# the global git config is in the git-config volume, so a plain --add would
# write one more identical line on every run.
WORKSPACE="${CONTAINER_WORKSPACE_FOLDER:-/workspaces/Equitable-Polling-Locations}"

# The container user must be able to write in the project folder. On a Linux
# host whose user ID is not 1000 it cannot: see "File owner on a Linux host"
# in CONTRIBUTING.md.
if [ ! -w "$WORKSPACE" ]; then
    echo "ERROR: the user $(id -un) (ID $(id -u)) cannot write in $WORKSPACE."
    echo "On a Linux host whose user ID is not 1000, build the image with your own ID."
    echo "See \"File owner on a Linux host\" in CONTRIBUTING.md."
    exit 1
fi

git config --global --replace-all --fixed-value safe.directory "$WORKSPACE" "$WORKSPACE"

# An editor can copy the host's git settings (name, email) into ~/.gitconfig.
# Git ignores that file, because GIT_CONFIG_GLOBAL points at the git-config
# volume. So include it from the volume's settings. A missing file is not an
# error. The include is added only when the volume has no name yet: added
# after a name, it would let the host's name replace the one in the volume.
if [ -z "$(git config --global user.name)" ] \
    && ! git config --global --get-all include.path | grep -qxF "$HOME/.gitconfig"; then
    git config --global --add include.path "$HOME/.gitconfig"
fi
git lfs install --local --force
git lfs pull

# ---------------------------------------------------------------------------
# gh credential helper
# ---------------------------------------------------------------------------
# If the gh-config volume already has a valid auth (from a previous
# container) wire gh up as git's HTTPS credential helper automatically.
# Otherwise leave a hint; the contributor runs `gh auth login` themselves
# in an interactive terminal and re-runs `gh auth setup-git` after.
if gh auth status >/dev/null 2>&1; then
    gh auth setup-git
else
    echo "gh not authenticated yet — run 'gh auth login' inside the container,"
    echo "then 'gh auth setup-git' to wire it as git's credential helper."
fi

# ---------------------------------------------------------------------------
# Claude Code marketplace + plugin pre-install
# ---------------------------------------------------------------------------
# A fresh claude-state volume has no marketplaces registered (not even
# claude-plugins-official — the default `enabledPlugins` entries in
# .claude/settings.json silently fail to resolve until a marketplace is
# added). Registering + installing here means the first `claude` run
# works out of the box.
#
# Best-effort: wrapped in a subshell with `|| echo …` so plugin-install
# failures (network hiccup, CLI change, etc.) do NOT block the rest of
# post-create from running. The declared plugins in settings.json remain,
# so contributors will just see the interactive prompt on first use
# instead of the pre-installed state.
(
    claude plugin marketplace add anthropics/claude-plugins-official \
        && claude plugin marketplace update
) || echo "WARNING: the claude-plugins-official marketplace was not registered. The plugin installs below will fail (check /tmp/post-create.log)."

# One install command for each plugin: `claude plugin install` takes one
# plugin, and it ignores any further names with no error. A failure of one
# plugin does not stop the others.
for plugin in superpowers commit-commands pyright-lsp; do
    claude plugin install "${plugin}@claude-plugins-official" \
        || echo "WARNING: the ${plugin} plugin was not installed. It is still declared in .claude/settings.json, so Claude will prompt you on first use."
done

# ---------------------------------------------------------------------------
# R package install (slow — runs last so it does not block anything above)
# ---------------------------------------------------------------------------
# Delegates to run_r_install.sh, which writes its own /tmp/r-install.log,
# drops a failure marker at ~/.r-install-failed on error, and always exits 0
# so a broken R library does not block container startup.
bash .devcontainer/run_r_install.sh

echo "=== post-create.sh complete at $(date -Iseconds) ==="
