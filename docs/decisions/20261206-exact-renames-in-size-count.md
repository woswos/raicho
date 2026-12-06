# Count exact renames as moves in the size guard

- Status: accepted
- Date: 2026-12-06
- Deciders: Barkin Simsek

## Context

- **Moves.** With rename detection off, a pull request that only moves files
  counted every moved line twice, as deleted and added.
- **Heuristics.** Git's default rename detection pairs files by similarity and
  stops pairing past `diff.renameLimit`, so the count would depend on a
  threshold and on local configuration.

## Decision

- **Exact renames.** The size guard detects only exact renames, with
  `--find-renames=100%`, so a pure move counts nothing, unless the same pull
  request re-creates the old path. A moved and edited file still counts as
  deleted and added, and a copy counts as added.
- **Counting rules.** A rename from or to `.gitattributes` or the generator's
  output rule still needs the `large-pull-request` label.

This amends the moves rule of `20261201-pull-request-size`.

## Consequences

- Exact renames match by content, so the count does not depend on
  `diff.renameLimit` or on the Git version. Git 2.39 and 2.47 gave the same
  count.
- A move that also changes one line counts in full.
