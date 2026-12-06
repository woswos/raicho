# Limit pull request size

- Status: accepted, amended by `20261206-exact-renames-in-size-count`
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

- **Cost.** The counts below are added plus deleted lines from #19 to #38,
  without lockfiles and generated files. Apart from #35, pull requests under
  600 lines drew 0 to 8 review threads and at most 7 CodeRabbit reviews. Those
  above 2,000 lines drew 7 to 84 threads, and #27, #33, and #37 needed 27 to 29
  CodeRabbit reviews.
- **Other causes.** #24 (833 lines) and #35 (275 lines of process prose) also
  took many rounds, so size explains most but not all of the cost.
- **Exceptions.** #25 changed 1,618 lines around generated protocol code and
  needed 4 reviews. Some changes cannot be split.

## Decision

- **Target.** A pull request aims for about 600 changed lines.
- **Limit.** The pull request guard fails above 1,500 changed lines. It counts
  added plus deleted lines between the merge base and the head, and skips
  binary files, the root `Cargo.lock` and `package-lock.json`, the hashed
  tooling requirements, and the protocol generator's outputs, which its own
  output rule names.
- **Escape.** The `large-pull-request` label with a standalone `Size:` line
  that gives the reason lets a larger change pass. The label relaxes a guard,
  so adding it needs the user's approval. A change to `.gitattributes` or to
  the generator's output rule needs both too, because either decides what
  the count skips.
- **Moves.** Rename detection is off, so a moved file counts as deleted and
  added.

## Consequences

- At 1,500 lines the guard would have stopped 8 of the 20 pull requests from
  #19 to #38. Five of them were among the 7 that drew 18 or more CodeRabbit
  reviews.
- Large work lands as stacks, which the stacked pull request rules already
  cover.
- Other generated files count until the generator's output rule or the
  guard's lockfile list names them.
