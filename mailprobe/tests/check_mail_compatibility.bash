#!/usr/bin/env bash
# Test fictional mail only in a fresh profile on an isolated Docker network.
set -euo pipefail

SCRIPT_DIRECTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPOSITORY_ROOT="$(cd "${SCRIPT_DIRECTORY}/../.." && pwd)"
cd "${REPOSITORY_ROOT}"
# shellcheck source=automation/acceptance/project_record.bash
source automation/acceptance/project_record.bash

NATIVE=false
if [[ ${#} == 1 && ${1} == --native ]]; then
    NATIVE=true
elif [[ ${#} != 0 ]]; then
    echo 'Usage: check_mail_compatibility.bash [--native]' >&2
    exit 2
fi

PROJECT="raicho-mail-$(date -u +%Y%m%d%H%M%S)-${RANDOM}"
record_project "${PROJECT}"
export RAICHO_TEST_TOOLING_IMAGE="${PROJECT}:tools"
export RAICHO_MAIL_TEST_IMAGE="${PROJECT}:thunderbird"
COMPOSE=(docker compose -p "${PROJECT}" -f mailprobe/compose.yaml)
if [[ ${NATIVE} == true ]]; then
    COMPOSE+=(-f mailprobe/compose.admin.yaml)
fi

cleanup() {
    local RESULT="${?}"
    trap - EXIT
    if [[ -n ${SAMPLER:-} ]]; then
        # Killing the exec client leaves the loop inside the container, so end it there too.
        "${COMPOSE[@]}" exec -T thunderbird touch /tmp/reading-load-done 2>/dev/null || true
        kill "${SAMPLER}" 2>/dev/null || true
    fi
    if [[ -n ${SAMPLES:-} ]]; then
        rm -f "${SAMPLES}"
    fi
    if ((RESULT != 0)); then
        "${COMPOSE[@]}" ps --all || true
        "${COMPOSE[@]}" run --rm driver evidence || true
        "${COMPOSE[@]}" logs --timestamps --no-color mail-proxy greenmail || true
        "${COMPOSE[@]}" run --rm --no-deps --entrypoint python3 thunderbird -B -m mailprobe.tests.profile.moz_log || true
    fi
    if "${COMPOSE[@]}" down --volumes --remove-orphans; then
        unmark_project "${PROJECT}" || RESULT=1
    else
        RESULT=1
    fi
    docker image rm "${RAICHO_MAIL_TEST_IMAGE}" "${RAICHO_TEST_TOOLING_IMAGE}" \
        >/dev/null 2>&1 || true
    exit "${RESULT}"
}

print_admin_url() {
    local CONTAINER ADMIN_ADDRESS
    CONTAINER="$("${COMPOSE[@]}" ps -q thunderbird)"
    ADMIN_ADDRESS="$(docker inspect --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "${CONTAINER}")"
    printf 'On the Linux Docker host, open http://%s:6080/vnc.html?autoconnect=true&resize=scale\n' "${ADMIN_ADDRESS}"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

docker build --platform linux/amd64 -f automation/tooling/Dockerfile \
    -t "${RAICHO_TEST_TOOLING_IMAGE}" .
docker build --platform linux/amd64 -f deploy/thunderbird/Dockerfile \
    -t "${RAICHO_MAIL_TEST_IMAGE}" .

"${COMPOSE[@]}" run --rm extension
"${COMPOSE[@]}" up -d --wait --wait-timeout 120 greenmail probe mail-proxy
"${COMPOSE[@]}" run --rm driver prepare
"${COMPOSE[@]}" up -d --wait --wait-timeout 120 thunderbird

if [[ $(docker network inspect --format '{{.Internal}}' "${PROJECT}_mail-test") != true ]]; then
    echo 'FAIL: Mail fixture network must deny external routing' >&2
    exit 1
fi
for SERVICE in greenmail probe mail-proxy thunderbird; do
    CONTAINER="$("${COMPOSE[@]}" ps -q "${SERVICE}")"
    NETWORK_NAME="$(docker inspect --format '{{range $NAME, $NETWORK := .NetworkSettings.Networks}}{{$NAME}}{{end}}' "${CONTAINER}")"
    if [[ ${NETWORK_NAME} != "${PROJECT}_mail-test" ]]; then
        echo "FAIL: ${SERVICE} must use only the isolated fixture network" >&2
        exit 1
    fi
    if [[ $(docker inspect --format '{{len .HostConfig.PortBindings}}' "${CONTAINER}") != 0 ]]; then
        echo "FAIL: ${SERVICE} must not publish host ports" >&2
        exit 1
    fi
done

"${COMPOSE[@]}" run --rm driver inventory
"${COMPOSE[@]}" run --rm driver drafts
if [[ ${NATIVE} == true ]]; then
    "${COMPOSE[@]}" run --rm driver command --action open_permission_page
    print_admin_url
    echo 'In Thunderbird, request the probe send permission and click Allow.'
    echo 'Press Enter after Thunderbird grants the messages.send permission.'
    read -r
    "${COMPOSE[@]}" run --rm driver permission_verify
    "${COMPOSE[@]}" run --rm driver delivery
fi
"${COMPOSE[@]}" run --rm driver synchronization_prepare
"${COMPOSE[@]}" stop thunderbird
"${COMPOSE[@]}" run --rm driver synchronization_seed
RESTARTED_AT="$(date +%s)"
"${COMPOSE[@]}" up -d --wait --wait-timeout 120 thunderbird
if [[ ${NATIVE} == true ]]; then
    echo 'After Thunderbird restarts, choose Later if it asks to send unsent messages.'
    echo 'Keep the queued fixture message in Outbox. Press Enter when the mail window is ready.'
    read -r
    "${COMPOSE[@]}" run --rm driver synchronization
else
    "${COMPOSE[@]}" run --rm driver synchronization --restarted-at "${RESTARTED_AT}"
fi
"${COMPOSE[@]}" run --rm driver restart

memory_file() {
    "${COMPOSE[@]}" exec -T thunderbird cat "/sys/fs/cgroup/${1}"
}

require_bytes() {
    if [[ ! ${1} =~ ^[0-9]+$ ]]; then
        echo "FAIL: Thunderbird reported a value that is not a whole number: ${1}" >&2
        exit 1
    fi
}

# Runs the concurrent load and records Thunderbird's peak cgroup memory beside it.
measure_load_memory() {
    local BASELINE PEAK LIMIT
    if ! BASELINE="$(memory_file memory.current)"; then
        echo 'Thunderbird has no cgroup v2 memory files here, so the load runs without memory evidence.'
        "${COMPOSE[@]}" run --rm driver reading_load
        "${COMPOSE[@]}" run --rm driver reading_memory --limit unavailable --busy-lines "${BUSY_LINES}"
        return
    fi
    require_bytes "${BASELINE}"
    SAMPLES="$(mktemp)"
    # One sampler inside the container reads every 200 ms for at most five minutes.
    # The loop's variables belong to the container's shell, so they stay in single quotes.
    # shellcheck disable=SC2016
    "${COMPOSE[@]}" exec -T thunderbird sh -c \
        'count=0; while [ ! -e /tmp/reading-load-done ] && [ "${count}" -lt 1500 ]; do
            cat /sys/fs/cgroup/memory.current; sleep 0.2; count=$((count + 1)); done' \
        >"${SAMPLES}" &
    SAMPLER="${!}"
    "${COMPOSE[@]}" run --rm driver reading_load
    "${COMPOSE[@]}" exec -T thunderbird touch /tmp/reading-load-done
    wait "${SAMPLER}"
    SAMPLER=
    PEAK="$(sort -n "${SAMPLES}" | tail -n 1)"
    rm -f "${SAMPLES}"
    SAMPLES=
    require_bytes "${PEAK}"
    LIMIT="$(memory_file memory.max)"
    if [[ ${LIMIT} != max ]]; then
        require_bytes "${LIMIT}"
    fi
    "${COMPOSE[@]}" run --rm driver reading_memory --baseline-bytes "${BASELINE}" --peak-bytes "${PEAK}" \
        --limit "${LIMIT}" --busy-lines "${BUSY_LINES}"
}

"${COMPOSE[@]}" run --rm driver reading_prepare
"${COMPOSE[@]}" run --rm driver reading
# Thunderbird logs this line when every IMAP connection is busy and a queued fetch cannot start.
BUSY_LINES="$("${COMPOSE[@]}" exec -T thunderbird sh -c \
    'cat /config/thunderbird-log* | grep -c "failed creating protocol instance" || true')"
require_bytes "${BUSY_LINES}"
measure_load_memory

if [[ ${NATIVE} == true ]]; then
    "${COMPOSE[@]}" run --rm driver native_prepare
    print_admin_url
    echo 'Open the selected draft in Thunderbird, verify the alias and attachment,'
    echo 'then follow the native_prepare instructions to edit and save it.'
    echo 'Press Ctrl+S and leave the compose window open. Press Enter here to verify it.'
    read -r
    "${COMPOSE[@]}" run --rm driver native_verify
    echo 'Fault injection may display native errors. Dismiss errors with OK, never Retry or Send Now.'
    "${COMPOSE[@]}" run --rm driver faults
    "${COMPOSE[@]}" run --rm driver settlement
else
    "${COMPOSE[@]}" run --rm driver record_skips
    echo 'Draft-only unattended run. Delivery, native editing, and faults were not run.'
fi

"${COMPOSE[@]}" run --rm driver evidence
"${COMPOSE[@]}" exec -T mail-proxy python3 -B -m unittest mailprobe.tests.proxy.mail_fixture_integration
echo 'Mail compatibility evidence collected. Removing the disposable deployment.'
