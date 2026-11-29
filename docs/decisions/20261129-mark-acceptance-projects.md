# Mark acceptance projects for make clean

- Status: accepted
- Date: 2026-11-29
- Deciders: Barkin Simsek

## Context

`make clean` removed every Compose project whose name matched
`raicho-<suite>-<number>-<number>`, volumes included. The deployment wrappers
accept any lowercase project name, so a user deployment such as
`raicho-family-mail-1-1` matched and could lose its SQLite volume. Browsing
acceptance widened the pattern to multi-word suites, which widened that exposure.
No name pattern can tell an acceptance project from a user deployment of the same
shape.

## Decision

`record_project` marks every acceptance project before it creates anything else.
The marker is a volume named `<project>_acceptance` with the project's Compose
label and the `raicho.acceptance=true` label. Each runner removes the marker with
`unmark_project` only after its own teardown succeeds. `make clean` lists volumes
with the `raicho.acceptance` label and removes only those projects, by their
Compose label. It no longer matches project names. The CI cleanup step keeps the
name pattern as its refusal rule for record entries, and it removes the marker with
the rest of each recorded project.

This amends the [label decision](20261102-label-acceptance-containers.md), which
had `make clean` find projects by name.

## Consequences

User deployments never carry the label, so `make clean` cannot remove them,
whatever their names. A runner interrupted before its teardown, or whose teardown
failed, leaves the marker, and `make clean` then removes that project. A new
acceptance runner must call `record_project` before creating Docker resources and
`unmark_project` after a successful teardown, or `make clean` either misses its
leftovers or finds a marker with nothing else left.
