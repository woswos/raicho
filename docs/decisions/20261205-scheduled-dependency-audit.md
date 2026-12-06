# Run the dependency audit on a schedule

- Status: accepted
- Date: 2026-12-05
- Deciders: Barkin Simsek

## Context

The [dependency audit decision](20261102-dependency-audit.md) added
`make audit` and kept it out of CI, because its result changes with the
advisory database and not with the code. Nothing ran it on a schedule. A
general review on 2026-12-05 found that advisories went unnoticed until someone
ran the command by hand. Run that day, it reported nine advisories in
`Cargo.lock` and `package-lock.json`.

## Decision

- **Workflow.** `.github/workflows/dependency-audit.yml` runs `make audit` every
  Monday at 06:23 UTC and on manual dispatch. It never runs on pull requests or
  pushes, so an advisory cannot fail an unrelated change.
- **Permissions.** The scanning job's token can only read the repository
  contents, checkout keeps no credentials, and the workflow uses no repository secrets. A
  separate report job may also write issues. The scanner and its images never
  hold that permission, and the findings reach the report job only as data.
- **Cache.** The job reads the `tooling` image layers that `lint` saves on
  `main` and saves nothing, which keeps the
  [main-only cache policy](20261201-main-only-ci-cache-writes.md).
- **Notice.** The result lands in GitHub issues with the `dependency-audit`
  label, assigned to the repository owner. One issue lists the current
  advisories, is updated each week while they stand, and is closed when the
  audit passes. A scan that produces no report opens a separate issue instead,
  so an outage never reads as an advisory or as a fix. The run also fails, but
  the alert does not depend on GitHub's failure email.
- **Report data.** The scan writes OSV-Scanner's JSON report, and the scanning
  job classifies it. Findings reach the report job as job outputs through
  environment variables. Advisory IDs that match a plain pattern become
  osv.dev links, and every other value stays inside a code span, so text from
  the advisory database cannot run as a script or render as links or mentions.
- **Main only.** The report job runs only on `main`. A dispatch on another
  branch scans that branch but leaves the issues, which describe `main`, alone.

## Consequences

- **Timing.** The schedule avoids the top of the hour, when GitHub delays and
  sometimes drops scheduled runs.
- **Fixes.** A reported advisory still needs a separate dependency update. The
  workflow keeps failing every week until one lands. There is no ignore list,
  so an advisory without a fixed release keeps it failing until a separate
  change decides how to handle it.
- **First run.** The audit reports advisories today, so the first run on `main`
  opens the advisory issue.
- **Unproven parts.** Issue writes run only on `main`, by schedule or
  dispatch, so no pull request exercises them. Unit tests cover the
  classification, the issue text, and the choice of issue action.
- **Coverage.** The scan reads only the lockfiles that `make audit` names. Debian packages inside
  the images and the Thunderbird release are outside it.
