# Release past changes as versions and keep the release push free of repository code

- Status: accepted
- Date: 2026-12-07
- Deciders: Barkin Simsek

## Context

The [changelog files decision](20261206-changelog-files.md) moved every entry
written before the changelog files into one migration file, so the first fold
would have released all of Raicho's history as a single version. No version was
ever cut, so `CHANGELOG.md` held only an Unreleased section and `VERSION` still
said `0.1.0`.

That decision also gives the release push to a job that runs no repository
code. That job cannot use the repository's Markdown parser, which the coding
principles ask for, and the repository now lets `dependabot[bot]`,
`coderabbitai[bot]`, and `kody-ai[bot]` start workflows.

## Decision

- **Past versions.** Every merged pull request with a changelog entry becomes
  one version in `CHANGELOG.md`, in merge order and dated with its merge date
  in UTC. The old rule picks the bump: Added or Removed makes a minor version,
  anything else a patch, starting at `0.1.0`. Pull requests with
  `skip-changelog` or no entry make no version. The history ends at `0.9.2`,
  and `VERSION`, Cargo, and the extension manifests carry it. The #3, #11,
  #27, and #28 corrections still apply, and each bullet keeps its number.
- **Past tags.** The maintainer tags each of those versions on its original
  merge commit before the version workflow first runs. The first run then
  publishes their GitHub releases. Files at those commits still say `0.1.0`.
- **Release push checks.** The push job checks the release commit with shell
  line checks instead of the Markdown parser. The exception holds only while
  that job checks out and runs no repository code. The `release` environment's
  `main` limit, not a job condition, keeps the token from runs on other refs,
  including runs those bots start.

## Consequences

The migration file is no longer needed: its bullets live in the past versions,
and the next fold continues from `0.9.2`. Without the past tags the fold treats
its first run as the first release, finds a `0.9.2` section already in
`CHANGELOG.md`, and refuses, so nothing is released until the tags exist.
