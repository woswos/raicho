#!/bin/bash
# Commits a cut release, tags it, and pushes main and the tag together with RELEASE_TOKEN.
set -euo pipefail

tag="${1:?usage: commit_and_tag.bash <tag>}"
git config user.name "raicho-release"
git config user.email "raicho-release@users.noreply.github.com"
git add CHANGELOG.md Cargo.toml Cargo.lock
if [ -d extension ]; then
    git add --update -- extension
fi
git commit -m "chore(release): ${tag}"
git tag -a "${tag}" -m "${tag}"
# The helper reads the token from the environment, so it never reaches the arguments or .git/config.
# shellcheck disable=SC2016
git -c 'credential.https://github.com.helper=!f() { echo username=x-access-token; echo "password=${RELEASE_TOKEN}"; }; f' \
    push --atomic origin HEAD:main "${tag}"
