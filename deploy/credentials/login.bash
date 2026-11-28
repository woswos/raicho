#!/usr/bin/env bash
# Set the browser password or end browser sessions while Raicho is stopped.
set -euo pipefail

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd "${SCRIPT_DIRECTORY}/../.." && pwd)"
cd "${REPOSITORY_ROOT}"
# shellcheck source=deploy/credentials/state.bash
source "${SCRIPT_DIRECTORY}/state.bash"

OPERATION="${1:-}"
if [[ ${#} != 1 || ! ${OPERATION} =~ ^(init|reset|revoke|status)$ ]]; then
    echo 'Usage: bash deploy/credentials/login.bash init|reset|revoke|status' >&2
    exit 2
fi
select_deployment
claim_state_directory
COMPOSE=(docker compose -p "${PROJECT}" -f compose.yaml -f compose.login.yaml)

# An inherited export would hand the password to every later Docker command.
export -n PASSWORD CONFIRMATION
PASSWORD=''
if [[ ${OPERATION} == init || ${OPERATION} == reset ]]; then
    if [[ -t 0 ]]; then
        IFS= read -rsp 'New Raicho password (12 to 1024 bytes): ' PASSWORD
        echo
        IFS= read -rsp 'Repeat the password: ' CONFIRMATION
        echo
        if [[ ${PASSWORD} != "${CONFIRMATION}" ]]; then
            fail 'the passwords differ'
        fi
    else
        IFS= read -r PASSWORD || [[ -n ${PASSWORD} ]] || fail 'no password on standard input'
    fi
fi

restore() {
    if [[ -n ${RUNNING} ]]; then
        # A bare return inside a trap handler would report the status from before the trap.
        "${COMPOSE[@]}" up -d --no-deps --wait --wait-timeout 120 raicho || return 1
        echo 'Raicho restarted.'
    else
        echo 'Raicho remains stopped.'
    fi
}

# Bash runs a trap once the foreground command ends, so the one-off command finishes or stops first.
# shellcheck disable=SC2329 # The traps below call it.
interrupted() {
    trap '' INT TERM HUP
    echo 'Interrupted.' >&2
    restore || echo 'Raicho did not restart. Start it with make deploy-up.' >&2
    exit "${1}"
}

# The server holds SQLite's instance lock, so it stops for the command and restarts if it was running.
RUNNING="$("${COMPOSE[@]}" ps --quiet --status running raicho)"
trap 'interrupted 130' INT
trap 'interrupted 143' TERM
trap 'interrupted 129' HUP
STATUS=0
# A stop that fails may still have stopped Raicho, so it skips the command but not the restart.
if "${COMPOSE[@]}" stop raicho; then
    printf '%s\n' "${PASSWORD}" | "${COMPOSE[@]}" run --rm --no-deps -T login "${OPERATION}" || STATUS=${?}
else
    STATUS=${?}
fi
# Later signals are ignored, so the restart always gets its chance.
trap '' INT TERM HUP
if ! restore; then
    echo 'Raicho did not restart. Start it with make deploy-up.' >&2
    exit 1
fi
exit "${STATUS}"
