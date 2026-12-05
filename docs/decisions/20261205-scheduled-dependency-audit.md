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
- **Permissions.** The workflow token can only read the repository contents,
  checkout keeps no credentials, and the workflow uses no secrets.
- **Cache.** The job reads the `tooling` image layers that `lint` saves on
  `main` and saves nothing, which keeps the
  [main-only cache policy](20261201-main-only-ci-cache-writes.md).
- **Notice.** A failed run is the alert. GitHub emails scheduled-workflow
  failures to whoever last changed the cron line or last re-enabled the
  workflow. No issue is opened, because
  that would need write permission.

## Consequences

- **Timing.** The schedule avoids the top of the hour, when GitHub delays and
  sometimes drops scheduled runs.
- **Inactivity.** GitHub disables scheduled workflows in a public repository
  after 60 days without activity. Re-enabling it in the Actions tab restarts
  the schedule.
- **Fixes.** A reported advisory still needs a separate dependency update. The
  workflow keeps failing every week until one lands. There is no ignore list,
  so an advisory without a fixed release keeps it failing until a separate
  change decides how to handle it.
- **Other failures.** An OSV API outage, a failed image build, or the timeout
  also fails the run, so the log tells an advisory from an infrastructure
  failure.
- **Coverage.** The scan reads only the three lockfiles. Debian packages inside
  the images and the Thunderbird release are outside it.
