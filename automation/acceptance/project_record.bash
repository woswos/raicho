# shellcheck shell=bash
# Sourced by acceptance runners and remove_recorded_projects.bash, which reads what they record.

GROUP_FIELD=2
START_FIELD=19
ACCEPTANCE_LABEL=raicho.acceptance
PROJECT_LABEL=com.docker.compose.project

# Prints one /proc/PID/stat field, counted after the command name because that name may contain spaces.
process_field() {
    local STATUS FIELDS
    STATUS="$(cat "/proc/${1}/stat" 2>/dev/null)" || return 1
    read -r -a FIELDS <<<"${STATUS##*) }"
    echo "${FIELDS[${2}]}"
}

# Prints the resources of a project that no runner marked. A marked project is an interrupted acceptance run.
# Compose adopts an unlabelled volume or network by its name, so names count too.
unmarked_resources() {
    local PROJECT="${1}" MARKER KIND
    MARKER="$(docker volume ls --quiet --filter "label=${ACCEPTANCE_LABEL}=${PROJECT}")" || return 1
    if [[ -n ${MARKER} ]]; then
        return 0
    fi
    docker container ls --all --quiet --filter "label=${PROJECT_LABEL}=${PROJECT}" || return 1
    for KIND in volume network; do
        docker "${KIND}" ls --quiet --filter "label=${PROJECT_LABEL}=${PROJECT}" || return 1
        docker "${KIND}" ls --quiet --filter "name=${PROJECT}_" || return 1
    done
}

# A cancelled CI step kills only its entry shell and leaves the runner without its cleanup.
record_project() {
    local UNMARKED
    # Marking a user deployment's name would let make clean and the CI cleanup remove its data.
    UNMARKED="$(unmarked_resources "${1}")" || return 1
    if [[ -n ${UNMARKED} ]]; then
        echo "FAIL: ${1} already has Docker resources without the ${ACCEPTANCE_LABEL} marker; choose another project name" >&2
        return 1
    fi
    if [[ -n ${RAICHO_ACCEPTANCE_RECORD:-} ]]; then
        local GROUP START RUNNER_START
        GROUP="$(process_field "$$" "${GROUP_FIELD}")" || return 1
        # A zero start time matches no process, so cleanup then identifies the group by this runner alone.
        START="$(process_field "${GROUP}" "${START_FIELD}")" || START=0
        RUNNER_START="$(process_field "$$" "${START_FIELD}")" || return 1
        printf '%s\t%s\t%s\t%s\t%s\t%s\n' "${GROUP}" "${START}" "$$" "${RUNNER_START}" "${1}" "${2:-}" \
            >>"${RAICHO_ACCEPTANCE_RECORD}" || return 1
    fi
    # make clean removes only marked projects, because a user deployment can share their name shape.
    # The marker has no Compose label, so removing the project's resources leaves it until the last step.
    docker volume create --label "${ACCEPTANCE_LABEL}=${1}" "${1}_acceptance" >/dev/null
}

# Runners call this only after their own teardown succeeds, so make clean still finds what a failed one left.
unmark_project() {
    docker volume rm "${1}_acceptance" >/dev/null
}
