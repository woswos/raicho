#!/usr/bin/env bash
# Print the target guide, then the deployment that the deploy- targets select when Make names one.
set -euo pipefail

HEADING="${COLOR_CYAN:-}"
COMMAND="${COLOR_GREEN:-}"
VALUE="${COLOR_YELLOW:-}"
RESET="${COLOR_RESET:-}"

sed -E \
    -e "s/^# (.*)$/${HEADING}\1${RESET}/" \
    -e "s/make [a-z<>-]+/${COMMAND}&${RESET}/g" \
    -e "s/(RAICHO|COMPOSE|PR)_[A-Z_]+|(VERBOSE|FOLLOW)=1|(TEST|SERVICE)=/${VALUE}&${RESET}/g" \
    "$(dirname "${BASH_SOURCE[0]}")/help.txt"

if [[ -z ${DEPLOYMENT_PROJECT:-} ]]; then
    exit 0
fi

row() {
    printf '  %-18s %s%s%s\n' "${1}" "${2}" "${3}" "${RESET}"
}

echo
printf '%s%s%s\n' "${HEADING}" 'Current deployment' "${RESET}"
row project "${VALUE}" "${DEPLOYMENT_PROJECT}"
row 'state directory' "${VALUE}" "${DEPLOYMENT_STATE}"
if [[ -n ${DEPLOYMENT_ENROLLED:-} ]]; then
    row connector "${COMMAND}" enrolled
else
    row connector "${VALUE}" 'not enrolled'
fi
# Compose prefers the shell over the .env file, and its default also replaces an empty value.
# It expands $NAME, ${NAME}, and ${NAME:-default} in unquoted and double-quoted values, never in single quotes.
setting() {
    local name="${1}"
    local depth="${3:-0}"
    local value=''
    local literal=''
    local double_quoted='^"([^"]*)"'
    local single_quoted="^'([^']*)'"
    # shellcheck disable=SC2016 # The pattern matches a literal dollar sign.
    local reference='\$\{([A-Za-z_][A-Za-z0-9_]*)(:-([^}]*))?\}|\$([A-Za-z_][A-Za-z0-9_]*)'
    # The depth limit stops a value that refers to itself, which Compose would leave empty.
    if [[ ${depth} -ge 8 ]]; then
        printf '%s' "${2}"
        return
    fi
    if [[ -n ${!name:-} ]]; then
        value="${!name}"
    elif [[ -f ${DEPLOYMENT_ENV_FILE:-} ]]; then
        value="$(sed -n -E "s/^(export[[:space:]]+)?${name}=//p" "${DEPLOYMENT_ENV_FILE}" | tail -n 1)"
        if [[ ${value} =~ ${single_quoted} ]]; then
            value="${BASH_REMATCH[1]}"
            literal=1
        elif [[ ${value} =~ ${double_quoted} ]]; then
            value="${BASH_REMATCH[1]}"
        else
            # An unquoted value ends at whitespace that starts a comment.
            value="${value%%[[:space:]]#*}"
            value="${value%"${value##*[![:space:]]}"}"
        fi
        if [[ -z ${literal} ]]; then
            local expanded=''
            while [[ ${value} =~ ${reference} ]]; do
                local match="${BASH_REMATCH[0]}"
                local referenced="${BASH_REMATCH[1]:-${BASH_REMATCH[4]}}"
                expanded+="${value%%"${match}"*}$(setting "${referenced}" "${BASH_REMATCH[3]}" $((depth + 1)))"
                value="${value#*"${match}"}"
            done
            value="${expanded}${value}"
        fi
    fi
    printf '%s' "${value:-${2}}"
}
row address "${VALUE}" "$(setting RAICHO_PUBLIC_ORIGIN "http://localhost:$(setting RAICHO_PORT 8080)")"
