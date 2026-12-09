# Give a Dependabot update that needs a code fix a changelog entry

- Status: accepted
- Date: 2026-12-09
- Deciders: Barkin Simsek

## Context

The [Dependabot decision](20261205-dependabot-version-updates.md) lets version
updates carry `skip-changelog` and exempts them from the reference and word
limit while every changed path is a dependency file. It names two cases that
drop the label: a security update that fixes an advisory, and, through the
[review bots decision](20261208-review-bots.md), a Preact update.

Pull request 81 updated typify, and the protocol generator no longer built. The
fix went onto the Dependabot branch and changed the generator and the
generated bindings. The pull request then changed files that are not
dependency files, and the change reached code that ships.

## Decision

- **Code fixes.** When a Dependabot update needs a code change to build or
  pass its tests, the fix goes onto the Dependabot branch. The maintainer
  removes `skip-changelog`, the branch gets a `.patch.md` file named after it,
  and the description gets a `Decision:` line and stays within the word limit.

This amends the changelog exception of the
[Dependabot decision](20261205-dependabot-version-updates.md).

## Consequences

- **Guard.** The pull request guard needs no change. A pull request that
  changes a file other than a dependency file already loses the exemption, so
  the reference and word limit apply. The changelog guard still accepts
  `skip-changelog` on a Dependabot pull request that changes code, so removing
  the label stays a manual step.
- **Rebasing.** Dependabot stops rebasing a branch that someone else pushed to,
  so later updates to the group need a new pull request or a manual rebase.
