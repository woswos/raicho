# Propose dependency updates with Dependabot

- Status: accepted, amended by `20261206-changelog-files`, `20261208-review-bots`, `20261208-preact-11`, `20261209-dependabot-code-fixes`, and `20261209-combined-dependabot-updates`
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
- **Manual pins.** Dependabot ignores image updates that must move with another
  file or that would leave a supported release line, and it reads no Compose
  files, because the compatibility matrix records the GreenMail digest. These,
  the checksummed downloads, the Thunderbird archive, and the Debian snapshot
  stay manual. [Dependency updates](../operations/dependency-updates.md) lists
  each pin and its reason.
- **Guard exemption.** When GitHub's event names `dependabot[bot]` as the
  author and every changed path is a dependency file, as the
  [PR context guards](../reference/ci-cd.md#pr-context-guards) list them, the PR
  guard accepts this record as the reference and skips the word limit. The
  changelog and size checks still apply.
- **Review.** CodeRabbit reviews and approves these pull requests like any
  other, as the runbook describes.
- **Workflow lint.** `make lint-workflows` also runs zizmor over
  `dependabot.yml`.

This amends the word budget in the
[shared workflow decision](20261130-adopt-shared-workflow.md), the reference
threshold in the [documentation review decision](20261130-documentation-review-fixes.md),
and the linted files in the [workflow linting decision](20261201-workflow-linting.md).

## Consequences

- **Exemption scope.** GitHub reserves `[bot]` logins, so another author cannot
  claim the exemption. The exemption checks file names, not content: any
  `Dockerfile`, `Cargo.toml`, or `package.json` at any path counts, new ones
  included, and so does any `.yml` or `.yaml` file in `.github/workflows/`. A
  collaborator who pushes such a change to a Dependabot branch, such as a new
  download step in a Dockerfile, gets the same guard output as a bot bump.
  Review of the diff is the check.
- **Changelog.** The `skip-changelog` label on Dependabot version updates,
  set through `labels:` in `dependabot.yml`, is the one standing exception to
  the changelog file rule of `20261206-changelog-files`. A security update that
  fixes an advisory drops the label and brings a `.patch.md` file. The runbook
  covers the cases.
- **Load.** A typical month brings four to six pull requests on the first day.
  They are not drafts, so each runs every check, and lockfile and Dockerfile
  changes rebuild their layers on every push.
- **First run.** GitHub reads `dependabot.yml` only from `main`. A pull request
  cannot show that the configuration works, and merging it starts the first
  round of updates at once.
- **Gaps.** Neither Dependabot nor `make audit` sees the Debian packages
  inside the images or newer Thunderbird releases. The runbook lists both as
  open follow-ups.
