# Lint GitHub workflows with actionlint and zizmor

- Status: accepted, amended by `20261205-dependabot-version-updates` and `20261206-changelog-files`
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

- **No workflow checks.** Prettier formatted the workflow files, but nothing
  checked their expressions, step references, scripts, or security.
- **Release workflows.** `auto-release.yml`, `major-release.yml`, and
  `release.yml` never run on pull requests, so a broken edit to them surfaces
  only on `main` or on a tag.
- **Template expansion.** Those workflows expanded 16 step outputs with
  `${{ }}` inside `run:` scripts. The values are computed versions, so the
  risk was low, but the [CI reference](../reference/ci-cd.md#pr-context-guards)
  already forbids that pattern for pull request data.

## Decision

- **actionlint.** It checks workflow syntax, expression types, and step
  references, and runs ShellCheck on `run:` scripts. It does not treat step
  outputs as untrusted.
- **zizmor.** It audits workflows for security problems, including template
  expansion of step outputs in scripts. It runs with `--offline`, so the check
  needs no GitHub token and gives the same result locally and in CI.
- **Both.** Neither covers the other's checks, so `make lint-workflows` runs
  both, and `make lint` includes it.
- **Pins.** The tooling image adds the actionlint release archive by SHA-256,
  like typos. zizmor is a binary wheel with no Python dependencies, so it joins
  the hashed `automation/tooling/requirements.txt`.
- **Release scripts.** Step outputs reach the scripts through `env:` variables.
- **Release token.** The release checkouts set `persist-credentials: false`.
  Besides the step that checks the token is set, only the step that runs
  `automation.release.commit_and_tag` receives `RELEASE_TOKEN`. That module's
  Git credential helper reads it from the environment and offers it
  only to `https://github.com`. The two cut workflows give the default token
  read-only contents access, because nothing writes with it.
- **Exceptions.** A deliberate exception to a zizmor audit carries an inline
  `# zizmor: ignore[<audit>]` comment, with the reason on the line above.

It amends the tooling image of
[containerized code quality](20261130-containerized-code-quality.md) and the
release workflows of [product versioning](20261130-product-versioning.md).

## Consequences

- **Coverage.** A pull request that edits a release workflow now gets a static
  check, and unit tests cover the release commit, the atomic push, and the
  credential helper's scope. Only the real push with `RELEASE_TOKEN` and the
  `release.yml` run on the new tag wait for a release.
- **Online audits.** Audits that need the GitHub API, such as known vulnerable
  action versions, do not run.
- **Updates.** New zizmor or actionlint releases can add findings, so an upgrade
  may need workflow fixes or new inline exceptions.
- **Remaining token risk.** Earlier release steps, such as `pip install` and
  the release code, no longer receive the token or find it in `.git/config`.
  They share the workspace with the push step, so code on `main` could still
  plant a Git hook or a `BASH_ENV` file that runs there with the token.
- **Secret scope.** `RELEASE_TOKEN` stays a plain repository secret, so a
  workflow pushed on any branch can still read it and push to `main`. A
  deployment environment limited to `main` would close that, and belongs with
  the release path work.
