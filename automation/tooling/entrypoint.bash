#!/usr/bin/env bash
set -euo pipefail

for CACHE_DIRECTORY in "${CARGO_HOME}" "${CARGO_TARGET_DIR}"; do
    if [[ -e ${CACHE_DIRECTORY} && ! -w ${CACHE_DIRECTORY} ]]; then
        echo "FAIL: Cargo cache directory ${CACHE_DIRECTORY} is not writable by UID $(id -u)." >&2
        echo "It belongs to UID $(stat -c %u "${CACHE_DIRECTORY}")." >&2
        echo 'See "Cargo cache permission errors" in docs/reference/build-test-generate.md.' >&2
        exit 1
    fi
done

for CONFIGURATION in package.json package-lock.json .npmrc eslint.config.mjs; do
    if ! cmp -s "/workspace/${CONFIGURATION}" "/opt/quality/${CONFIGURATION}"; then
        echo "FAIL: ${CONFIGURATION} changed. Run make on the host, which rebuilds the image first." >&2
        exit 1
    fi
done
if ! cmp -s /workspace/automation/tooling/requirements.txt /opt/quality/requirements.txt; then
    echo 'FAIL: Python tool dependencies changed. Run make on the host, which rebuilds the image first.' >&2
    exit 1
fi
mkdir -p "${HOME}" "${CARGO_HOME}"
exec "${@}"
