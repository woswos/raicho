# Propose dependency updates with Dependabot

- Status: accepted
- Date: 2026-12-05
- Deciders: Barkin Simsek

## Context

Raicho pins every dependency: lockfiles for Cargo and npm, a hashed Python
tooling lock, GitHub Actions by commit, base images by digest, and downloads by
checksum. A general review on 2026-12-05 found that nothing proposed updates,
so base images and Thunderbird received patches only when someone bumped them
by hand. The pinned Thunderbird extended support release (ESR) was three
point releases behind.

Renovate was considered. Its regular expression managers could also update the
download URLs. The maintainer chose Dependabot, which needs no app
installation, and a manual list for what it cannot update.

The pull request guards did not fit Dependabot. Its descriptions cannot be
templated, so they carry no `Decision:` line. Measured on 30 merged grouped
Dependabot pull requests from public repositories, 26 exceeded the 400 word
limit because of the upstream release notes, and none held a changelog entry.

## Decision

- **Configuration.** `.github/dependabot.yml` proposes monthly updates for
  Cargo, npm, the Python tooling lock, GitHub Actions, and the Dockerfile base
  images, with a seven-day cooldown. Each ecosystem has one group for minor and
  patch updates, one for major updates, and one for security updates.
- **Ignored pins.** Dependabot ignores the Rust image, whose tag must match
  `rust-toolchain.toml`, the Ruff image, whose tag must match `pyproject.toml`,
  minor and major Python image updates, which need a new wheel lock, and minor
  and major Nginx updates, because odd minor versions are mainline releases.
- **Compose files.** No `docker-compose` entry exists, so Dependabot leaves the
  GreenMail image alone. The compatibility matrix records its tested digest.
- **Manual list.** The ignored pins, GreenMail, the checksummed downloads, the
  Thunderbird archive, and the Debian snapshot stay manual in
  [dependency updates](../operations/dependency-updates.md).
- **Guard exemption.** When GitHub's event names `dependabot[bot]` as the
  author and every changed path is a dependency file, as the
  [PR context guards](../reference/ci-cd.md#pr-context-guards) list them, the PR
  guard accepts this record as the reference and skips the word limit. The
  changelog and size checks still apply.
- **Review.** CodeRabbit reviews and approves these pull requests like any
  other.
- **Workflow lint.** `make lint-workflows` also runs zizmor over
  `dependabot.yml`.

This amends the word budget in the
[shared workflow decision](20261130-adopt-shared-workflow.md) and the reference
threshold in the [documentation review decision](20261130-documentation-review-fixes.md).

## Consequences

- **Exemption scope.** GitHub reserves `[bot]` logins, so another author cannot
  claim the exemption. The exemption checks file names, not content: any
  `Dockerfile`, `Cargo.toml`, or `package.json` at any path counts, new ones
  included, and so does any workflow file. A collaborator who pushes such a
  change to a Dependabot branch, such as a new download step in a Dockerfile,
  gets the same guard output as a bot bump. Review of the diff is the check.
- **Changelog.** An image update under `deploy/` still needs a Changelog bullet
  or the `skip-changelog` label before merge, so release notes keep image
  patches. Dependabot may rewrite the description and drop the bullet, and the
  guard then fails again. When a later changelog design replaces the
  description entries, the Dependabot exception moves to that design.
- **Load.** A typical month brings four to six pull requests on the first day.
  They are not drafts, so each runs every check, and lockfile and Dockerfile
  changes rebuild their layers on every push.
- **First run.** GitHub reads `dependabot.yml` only from `main`. A pull request
  cannot show that the configuration works, and merging it starts the first
  round of updates at once.
- **Gaps.** Neither Dependabot nor `make audit` sees the Debian packages
  inside the images or newer Thunderbird releases. The runbook lists both as
  open follow-ups.
