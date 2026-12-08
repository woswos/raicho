# Count automatic CodeRabbit reviews before requesting one

- Status: accepted
- Date: 2026-12-08
- Deciders: Barkin Simsek

## Context

- **Automatic reviews.** CodeRabbit reviews a pull request on its own when it
  is marked ready and on each push. Those reviews spend the same included
  allowance as a requested full review, as the
  [review bots decision](20261208-review-bots.md) records.
- **Missed verdicts.** `make pr-wait-coderabbit` ended only on an `APPROVED`
  or `CHANGES_REQUESTED` review, or on a reply to a request. An automatic
  review that finished as `COMMENTED` with findings never ended it, so
  `prepare-branch-merge` requested a full review of a head that CodeRabbit had
  just reviewed.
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
- **Wait first.** When `make pr-status` lists the head's CodeRabbit check as
  pending, `prepare-branch-merge` runs the wait with `SINCE` set to the time of
  the push. It takes only a review as the verdict, and on any other result it
  requests a full review at once, because a reply since the push can answer an
  earlier request.
- **Standing verdict.** When no `APPROVED` or `CHANGES_REQUESTED` review
  covers the head, `make pr-status` names a `COMMENTED` review of the head
  with a body as CodeRabbit's verdict. A finished automatic review then skips
  the request too, because the skill reads that line before it requests one.
- **Round cap.** The stop after five CodeRabbit reviews without an approval
  counts every review that a round took as its verdict, automatic ones
  included, because they spend the same allowance as requested ones.

This amends the reviewer waits rule of the
[documentation review decision](20261130-documentation-review-fixes.md), under
which `prepare-branch-merge` reads CodeRabbit's standing verdict before it
requests a review, and the round cap of the
[merge preparation limits decision](20261201-merge-preparation-limits.md).

## Consequences

- **Quick approvals.** The wait can return a `COMMENTED` review seconds before
  CodeRabbit approves the same head. The round's `make pr-status` snapshot,
  taken after both reviewers report, shows the approval.
- **Known limit.** A clean automatic review can submit no review at all and
  only edit CodeRabbit's summary comment. On pull request 83 the automatic
  review of `cac65bba` submitted none, and the approval came only after an
  open thread was resolved. An automatic review that fails or
  hits the rate limit after its check was listed as pending submits none
  either. In these cases the wait runs its 60 polls, and the full review
  request follows.
