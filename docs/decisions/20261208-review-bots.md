# Review with CodeRabbit and Kodus, and handle Dependabot pull requests by hand

- Status: accepted, amended by `20261208-automatic-coderabbit-reviews`
- Date: 2026-12-08
- Deciders: Barkin Simsek

## Context

The [shared workflow decision](20261130-adopt-shared-workflow.md) and the
[merge preparation limits decision](20261201-merge-preparation-limits.md) made
CodeRabbit and Kilo the configured review bots, and `prepare-branch-merge`
waited for both. Between 2026-12-05 and 2026-12-08, merge preparation of the
pull requests from #47 on showed that this no longer matched the repository.

- **Kilo.** Its reviews ended in "provider rejected the request" on five pull
  requests in a row. The maintainer skipped it and then disconnected it from
  the repository. The skill still named it on 41 lines and kept its status as
  an exit condition, so every merge preparation stopped at Kilo.
- **Kodus.** The maintainer installed Kodus (`kody-ai[bot]`) and turned off
  its automatic reviews. It reviews on a `@kody start-review` comment. Nothing
  in the repository named it.
- **Kodus coverage.** Kodus skips the files on its own ignore list, such as
  `automation/release/`, Dockerfiles, `package.json`, and `package-lock.json`.
  One approval listed `Cargo.toml` and not `Cargo.lock`. A skipped review
  gives its reason only in its check run.
- **CodeRabbit allowance.** The included allowance belongs to the account.
  Several pull requests prepared at once ran into rate limits, and a request
  that CodeRabbit answered with "Review triggered" was rate limited a minute
  later. Automatic reviews after a push spent the same allowance.
- **Dependabot.** The [Dependabot decision](20261205-dependabot-version-updates.md)
  said CodeRabbit reviews and approves Dependabot pull requests. CodeRabbit
  skipped every one of them ("Review skipped: bot user not eligible for
  review"), and Kodus ignores the dependency files they change. Preact
  updates arrived with `skip-changelog` although Preact ships to browsers, so
  they could reach a release without an entry.

## Decision

- **Review bots.** CodeRabbit and Kodus are the configured review bots. Their
  findings follow the [review findings](../contributing/review-and-maintenance.md#review-findings)
  rule. Kilo is no longer a reviewer, and the skill and documents do not wait
  for it.
- **Kodus.** `prepare-branch-merge` requests one Kodus review per head, once
  CI has passed on it. A Kodus approval covers the pull request only when its
  file table lists every changed file. The report names the files it left out
  and the reason for a skipped review.
- **CodeRabbit queue.** When several pull requests wait for a CodeRabbit
  review, the one closest to merge requests first, and the others wait. A
  request counts as accepted only when no rate-limit reply follows it.
- **Dependabot pull requests.** The maintainer reviews and approves them.
  After the maintainer pushes to a Dependabot branch, someone other than the
  author of that push reviews it.
- **Preact updates.** Preact is a development dependency in `package.json`
  but ships in the browser bundle, so its updates arrive with `skip-changelog`.
  The maintainer removes the label and adds a `.patch.md` file, as for an
  advisory fix.

This amends the review bots of the
[shared workflow decision](20261130-adopt-shared-workflow.md), the unfinished
Kilo reviews of the [merge preparation limits decision](20261201-merge-preparation-limits.md),
and the review rule and the changelog exception of the
[Dependabot decision](20261205-dependabot-version-updates.md).

## Consequences

- **Leftover code.** `make pr-wait-kilo`, the Kilo line of `make pr-status`,
  and their tests remain until a later change removes them. No document or
  skill tells anyone to use them.
- **Kodus settings.** The Kodus ignore list and its "Kody rules" live in
  Kodus's own settings, not in the repository. A finding that cites one is
  checked against the repository's documents like any other.
- **Dependabot load.** Every Dependabot pull request waits for the
  maintainer, because no bot approves it.
