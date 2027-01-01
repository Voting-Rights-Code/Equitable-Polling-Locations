#!/usr/bin/env bash
#
# R-package install wrapper used by postCreateCommand in devcontainer.json.
# Bootstraps renv (one-line install.packages()), then runs renv::restore()
# against renv.lock — the project's canonical pinned package set — into
# /usr/local/lib/R/site-library. The previous inline `|| echo ...` swallowed
# failures silently — a killed or errored install left the R library
# half-built while postCreate reported success. This wrapper:
#
#   - writes a full log to /tmp/r-install.log (for diagnosing the next failure)
#   - on failure, writes a loud banner into the marker file
#     ~/.r-install-failed, prints it to stderr, and adds one line to ~/.bashrc.
#     That line shows the banner in each new terminal while the marker exists
#   - on success, removes the marker, so that new terminals show nothing. The
#     line in ~/.bashrc stays; without a marker it does nothing
#   - always exits 0 so a broken R library does not block the container from
#     coming up (the same non-blocking intent as the original `|| echo`)
#
# Run manually with: bash .devcontainer/run_r_install.sh

set -u

LOG=/tmp/r-install.log
MARKER="${HOME}/.r-install-failed"
BASHRC="${HOME}/.bashrc"
# A full path, so that the retry command in the banner works from any folder.
SCRIPT="$(realpath "${BASH_SOURCE[0]}")"
# Each new terminal runs this line from the end of ~/.bashrc. Keep the `if` form:
# without a marker, `[[ ... ]] && printf ...` ends with status 1. The terminal
# then starts with an error status, and a `set -e` shell that reads ~/.bashrc
# again stops.
BASHRC_LINE='if [[ $- == *i* && -t 2 && -f ~/.r-install-failed ]]; then printf "%s\n" "$(< ~/.r-install-failed)" >&2; fi  # added by run_r_install.sh'

if (
    sudo Rscript -e 'install.packages("renv", repos = "https://cloud.r-project.org")' \
        && sudo Rscript -e 'renv::restore(library = "/usr/local/lib/R/site-library", prompt = FALSE)'
   ) 2>&1 | sudo tee "$LOG"; then
    status="${PIPESTATUS[0]}"
else
    status="${PIPESTATUS[0]}"
fi

if [ "$status" -eq 0 ]; then
    rm -f "$MARKER"
    exit 0
fi

cat > "$MARKER" <<BANNER

################################################################################
# R PACKAGE INSTALL FAILED on $(date -Iseconds) (exit $status)
#
# The R environment is incomplete. Scripts in R/ will fail to load packages.
# Full output: $LOG
#
# To retry:
#     bash $SCRIPT
#
# This message shows in each new terminal until an install succeeds.
# After a repair by hand, remove it with: rm $MARKER
################################################################################

BANNER

if ! grep -qsxF "$BASHRC_LINE" "$BASHRC"; then
    # The newline in front keeps the line separate when the file does not end
    # with one.
    printf '\n%s\n' "$BASHRC_LINE" >> "$BASHRC"
fi

cat "$MARKER" >&2

exit 0
