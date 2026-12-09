# Combine Dependabot version updates into one pull request

- Status: accepted
- Date: 2026-12-09
- Deciders: Barkin Simsek

## Context

The [Dependabot decision](20261205-dependabot-version-updates.md) gave each
ecosystem one group for minor and patch updates and one for major updates. The
run of 2026-12-06 opened nine version update pull requests and the run of
2026-12-08 four. Each ran every check and waited for the maintainer, because no
bot approves them.

GitHub's multi-ecosystem groups combine the updates of several ecosystems in
one pull request. Its documentation says that a member entry needs `patterns`,
and that `commit-message`, `milestone`, `target-branch`, and
`pull-request-branch-name` can only be set on the group.

## Decision

- **Combined group.** One multi-ecosystem group named `dependencies` holds all
  five entries with `patterns: ['*']`, so a run combines their version updates
  into one pull request. It replaces the per-ecosystem groups for minor and
  patch updates and for major updates.
- **Major updates.** Major updates arrive in the combined pull request. A major
  update that cannot merge is held back with an `ignore` rule and its reason in
  `dependabot.yml`, and [dependency updates](../operations/dependency-updates.md)
  lists it under manual pins.
- **Schedule.** The group runs monthly and holds the only schedule. The
  seven-day cooldown and the `ignore` rules stay on each entry.
- **Security updates.** Security updates stay outside the combined group. Each
  entry keeps its `security` group.
- **Commit prefix.** The group sets `build` with the dependency scope for every
  ecosystem, GitHub Actions included.
- **Labels.** The group and every entry set `skip-changelog`.
- **Preact and code fixes.** npm stays in the group. A combined pull request
  that holds a Preact update, an advisory fix, or a code fix loses
  `skip-changelog` and gets a `.patch.md` file, a `Decision:` line, and a
  description within the word limit.
- **TypeScript minors.** Dependabot also ignores minor updates of `typescript`.
  typescript-eslint 8 accepts only TypeScript below 6.1, and one failing update
  now holds every ecosystem.

This amends the configuration and the load of the
[Dependabot decision](20261205-dependabot-version-updates.md) and the
TypeScript rule of the [Preact 11 decision](20261208-preact-11.md).

## Consequences

- **Blocked batch.** One update that fails holds the month's updates of all
  five ecosystems until it is fixed on the branch or ignored. An `ignore` rule
  merges into `main` and starts another run.
- **Titles and labels.** GitHub Actions version updates lose the `ci` prefix. A
  Preact update no longer shows in the title, so the maintainer reads the
  update list. The combined pull request may carry only one ecosystem label.
- **Checked before the merge.** The pinned zizmor accepts the file. Public
  repositories run the same shape, with no `schedule` on members, a `security`
  group beside `multi-ecosystem-group`, and `prefix` with `include: scope` on
  the group.
- **Not documented.** GitHub's documentation does not say that a member may
  omit `schedule`, that `groups` may sit beside `multi-ecosystem-group`, which
  keys `commit-message` takes on a group, that security updates stay out of the
  group, how `cooldown` and `ignore` act inside it, or whether a digest-only
  image update joins it. GitHub reads `dependabot.yml` only from `main`, so the
  first runs after the merge are the check, and the runbook is corrected from
  what they show.
- **Upstream issues.** In `dependabot/dependabot-core`, issues 13648 and 15349
  (labels), 16783 (pull requests opened before an entry joined a group), and
  12903 and 12957 (rebase and recreate) are open.
