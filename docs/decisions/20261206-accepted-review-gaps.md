# Seed the review ledger with accepted gaps

- Status: accepted
- Date: 2026-12-06
- Deciders: Barkin Simsek

## Context

- **Checker reviews.** #40 added a name guard and ran 7 internal review rounds,
  because each fresh round found another corner the guard knowingly left.
- **Ledger timing.** The ledger reached `review-branch` only from round 2, so
  round 1 could not know which gaps the maintainer had already accepted.
- **Severity.** An accepted gap answers later repeats, so a gap rated too low
  could silence a later report of the same gap at a higher severity.

## Decision

- **Accepted gaps.** Before round 1, the maintainer may accept the gaps a new
  repository check or guard knowingly leaves, as `prepare-branch-merge` Step 4
  describes. Gaps in validation, authentication, or credentials are never
  accepted this way, and a repeat at a higher severity goes back to the
  maintainer.
- **Ledger from round 1.** Whenever the ledger exists, every round, round 1
  included, receives a copy of it.

This amends the ledger rule of `20261130-review-loop-convergence`, and the
answered findings rule of `20261201-merge-preparation-limits`, under which a
higher severity alone keeps an answer.

## Consequences

- Later rounds keep an accepted gap answered unless they name a failure
  scenario that its recorded scenario does not cover, or report it at a higher
  severity, which goes back to the maintainer.
- The question comes before any review, so round 1 waits for the answer.
