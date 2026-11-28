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
# Single-quoted .env values stay literal, and the others go through interpolate.
setting() {
    local name="${1}"
    local depth="${3:-0}"
    local value=''
    local double_quoted='^"([^"]*)"'
    local single_quoted="^'([^']*)'"
    # The depth limit stops a value that refers to itself, which Compose would leave empty.
    if [[ ${depth} -ge 8 ]]; then
        printf '%s' "${2}"
        return
    fi
    if [[ -n ${!name:-} ]]; then
        value="${!name}"
    elif [[ -f ${DEPLOYMENT_ENV_FILE:-} ]]; then
        value="$(sed -n -E "s/^[[:space:]]*(export[[:space:]]+)?${name}[[:space:]]*=[[:space:]]*//p" "${DEPLOYMENT_ENV_FILE}" | tail -n 1)"
        if [[ ${value} =~ ${single_quoted} ]]; then
            value="${BASH_REMATCH[1]}"
        elif [[ ${value} =~ ${double_quoted} ]]; then
            value="$(interpolate "${BASH_REMATCH[1]}" "${depth}")"
        else
            # An unquoted value ends at whitespace that starts a comment.
            value="${value%%[[:space:]]#*}"
            value="${value%"${value##*[![:space:]]}"}"
            value="$(interpolate "${value}" "${depth}")"
        fi
    fi
    printf '%s' "${value:-${2}}"
}

# Expands $NAME, ${NAME}, and ${NAME:-default} with nested defaults, and $$ to $, without evaluating the text.
# shellcheck disable=SC2016 # The patterns match a literal dollar sign.
interpolate() {
    local text="${1}"
    local depth="${2}"
    local output=''
    local name_pattern='^[A-Za-z_][A-Za-z0-9_]*'
    local reference_pattern='^([A-Za-z_][A-Za-z0-9_]*)(:-(.*))?$'
    while [[ -n ${text} ]]; do
        if [[ ${text} == '$$'* ]]; then
            output+='$'
            text="${text:2}"
        elif [[ ${text} == '${'* ]]; then
            # Find the brace that closes this reference, counting the nested ones.
            local level=1
            local index=2
            while [[ ${index} -lt ${#text} && ${level} -gt 0 ]]; do
                if [[ ${text:index:2} == '${' ]]; then
                    level=$((level + 1))
                    index=$((index + 2))
                    continue
                fi
                if [[ ${text:index:1} == '}' ]]; then
                    level=$((level - 1))
                fi
                index=$((index + 1))
            done
            if [[ ${level} -gt 0 ]]; then
                output+="${text}"
                break
            fi
            local inner="${text:2:index-3}"
            text="${text:index}"
            if [[ ! ${inner} =~ ${reference_pattern} ]]; then
                # Other operators, such as ${NAME-default} or ${NAME:?error}, are shown as written.
                output+="\${${inner}}"
                continue
            fi
            local has_default="${BASH_REMATCH[2]}"
            local default_text="${BASH_REMATCH[3]}"
            local resolved
            resolved="$(setting "${BASH_REMATCH[1]}" '' $((depth + 1)))"
            if [[ -z ${resolved} && -n ${has_default} ]]; then
                resolved="$(interpolate "${default_text}" $((depth + 1)))"
            fi
            output+="${resolved}"
        elif [[ ${text} == '$'* && ${text:1} =~ ${name_pattern} ]]; then
            output+="$(setting "${BASH_REMATCH[0]}" '' $((depth + 1)))"
            text="${text:$((1 + ${#BASH_REMATCH[0]}))}"
        else
            output+="${text:0:1}"
            text="${text:1}"
        fi
    done
    printf '%s' "${output}"
}
row address "${VALUE}" "$(setting RAICHO_PUBLIC_ORIGIN "http://localhost:$(setting RAICHO_PORT 8080)")"
