# Let the internal review loop converge

- Status: accepted, amended by `20261201-merge-preparation-limits` and `20261206-accepted-review-gaps`
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

The internal loop of `prepare-branch-merge` runs `review-branch` in a fresh
context each round, so every review is unanchored. Its stop triggers fired on
both pull requests that used it first, #33 and #34.

- **No memory.** A fresh run does not know which findings earlier rounds
  declined. In #34, 11 of the 29 second-round findings above nit repeated a
  first-round decline, and in #33, 7 of 42 repeated a decline or a parked
  question. Each repeat fired the repeated-decline trigger.
- **Sampling.** Every run reviews the whole diff and finds rows earlier runs
  missed. Some were real: two majors in #33 and one lost evidence limit in #34
  sat on lines the first round had already reviewed. A loop that reviews only
  the diff since the last round would have hidden them.
- **Nits in the count.** #33 grew from 53 to 66 rows only through nits. Above
  nit it went from 43 to 42.
- **Consolidated records.** In #34, the worker declined 14 trims of
  consolidated records as separate `compact-docs` proposals. The maintainer
  then chose to trim them in that pull request.

## Decision

- **Ledger.** `prepare-branch-merge` keeps a ledger of every row above nit
  that the loop reported, with its decision. From the second round on, it passes the ledger to
  `review-branch`.
- **Unanchored reviewers.** Only the last step of `review-branch` reads the
  ledger, after every reviewer and the decision record check have finished.
  It moves rows that repeat a ledger row to a separate Repeats table. A
  repeat stays among the new rows when its severity is higher, when it names
  a failure scenario that the reason or answer of a declined or answered row
  does not address, or when its earlier fix did not hold.
- **Ask once.** A repeat of a declined row is parked and asked once. A repeat
  of a row the user answered keeps that answer, in both review loops. A
  repeat of a declined or answered row that returns with a higher severity or
  a new failure scenario is parked too. The loop does not exit while a parked question waits. Repeats
  get their own table each round and appear in the final report.
- **Shrinking.** The loop's shrink trigger compares only new rows above nit:
  their count and their number of blockers and majors. The severity check
  stays, because the growth of majors in #33 came from real defects.
- **Compaction.** A record that is new on a branch, such as a consolidated
  record, is that branch's own record for `review-branch`. Its duplicate and
  bloat rows are findings of that pull request, and a trim that removes
  decision content is asked first.

This amends the review findings, merge preparation, and compaction rules of
`20261130-adopt-shared-workflow`.

## Consequences

No declined finding is dropped without the user seeing it, and none is asked
twice unless it returns with a higher severity or a new failure scenario. Replayed against the recorded rounds in #35, #34 continues past round 2
instead of stopping, while #33 still stops at round 2 on its new majors.
Later rounds still review the whole diff, so they keep finding missed rows,
and the loop converges only as those run out. Triage takes longer, because
every row is looked up before it is decided.
