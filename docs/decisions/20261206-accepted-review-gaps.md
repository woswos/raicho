# Seed the review ledger with accepted gaps

- Status: accepted
- Date: 2026-12-06
- Deciders: Barkin Simsek

## Context

- **Checker reviews.** #40 added a name guard and ran 7 internal review rounds,
  because each fresh round found another corner the guard knowingly left.
- **Ledger timing.** The ledger reached `review-branch` only from round 2, so
  round 1 could not know which gaps the maintainer had already accepted.

## Decision

- **Accepted gaps.** When a pull request adds a checker or guard,
  `prepare-branch-merge` lists the gaps it knowingly leaves, each with a
  failure scenario, and asks the maintainer with round 1's questions. Each
  accepted gap enters the ledger as row `R0#<number>` with its scenario.
- **Ledger from round 1.** Whenever the ledger exists, every round, round 1
  included, receives a copy of it.

This amends the ledger rule of `20261130-review-loop-convergence`.

## Consequences

- Later rounds keep an accepted gap answered unless they name a failure
  scenario that its recorded scenario does not cover.
- A gap the maintainer does not accept becomes a fix in the same pull request.
