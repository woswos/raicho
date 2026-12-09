# Count automatic CodeRabbit reviews before requesting one

- Status: accepted
- Date: 2026-12-08
- Deciders: Barkin Simsek

## Context

- **Automatic reviews.** CodeRabbit reviews a pull request on its own when it
  is marked ready and on each push. Those reviews spend the same included
  allowance as a requested full review, as the
  [review bots decision](20261208-review-bots.md) records.
- **Missed verdicts.** `make pr-status` named only an `APPROVED` or
  `CHANGES_REQUESTED` review as CodeRabbit's verdict. An automatic review that
  finished as `COMMENTED` with findings did not count, so `prepare-branch-merge`
  requested a full review of a head that CodeRabbit had just reviewed.
  `make pr-wait-coderabbit` did not end on such a review either.
- **Bodies.** Across pull requests 1 to 83, all 201 CodeRabbit `COMMENTED`
  reviews without a body were thread replies, and all 22 with a body were
  reviews with findings or failed checks. The body tells them apart. The state
  and the author do not.
- **Follow-ups.** 11 of the 22 were followed by an `APPROVED` or
  `CHANGES_REQUESTED` review of the same commit, 3 of them within 8 seconds.

## Decision

- **Verdict.** A CodeRabbit review of the head submitted after `SINCE` ends
  the wait when it is `APPROVED`, `CHANGES_REQUESTED`, or `COMMENTED` with a
  body. The latest `APPROVED` or `CHANGES_REQUESTED` review wins over a
  `COMMENTED` one.
- **Standing verdict.** When the latest `APPROVED` or `CHANGES_REQUESTED` review
  does not cover the head, `make pr-status` names a `COMMENTED` review of the
  head with a body, when one exists, as CodeRabbit's verdict. A finished
  automatic review then skips the request too, because the skill reads that line
  before it requests one.

This amends the reviewer waits rule of the
[documentation review decision](20261130-documentation-review-fixes.md), under
which `prepare-branch-merge` reads CodeRabbit's standing verdict before it
requests a review.

## Consequences

- **Quick approvals.** The wait can return a `COMMENTED` review seconds before
  CodeRabbit approves the same head. The round's `make pr-status` snapshot,
  taken after both reviewers report, usually shows the approval. When
  CodeRabbit approves after that snapshot, a later `make pr-status` run shows
  it, unless a newer `APPROVED` or `CHANGES_REQUESTED` review of another commit
  follows.
