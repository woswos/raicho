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
The marker is a volume named `<project>_acceptance` with the label
`raicho.acceptance=<project>` and no Compose label, so removing a project's
resources by their Compose label never removes it. Each runner removes the marker
with `unmark_project` only after its own teardown succeeds. `make clean` lists
volumes with the `raicho.acceptance` label and removes those projects by their
Compose label. It removes a project's marker only after every container, volume,
and network of that project is gone. It no longer matches project names. The CI
cleanup step keeps the name pattern as its refusal rule for record entries, and it
removes the marker last, only when the rest of the project is gone.

This amends the [label decision](20261102-label-acceptance-containers.md), whose
label-based discovery `make clean` applied to name-matched projects, and the
[cancel cleanup decision](20261101-acceptance-cleanup-after-cancel.md). Local runs
still record nothing, but they now create the marker.

## Consequences

User deployments never carry the label, so `make clean` cannot remove them,
whatever their names. A runner interrupted before its teardown, or whose teardown
failed, leaves the marker, and `make clean` then removes that project. A `make clean`
that fails partway also keeps the marker, so the next run finds the project again.
Projects left by runs before this change carry no marker, so `make clean` no longer
finds them. Remove such a project by hand. Its fixture, probe, and holder
containers were started with `docker run`, so `docker compose down` ignores them.
Find every resource with `--filter label=com.docker.compose.project=<project>` on
`docker container ls --all`, `docker volume ls`, and `docker network ls`, and
remove the containers first. Runs from before the label decision may also have left
unlabelled fixture containers and volumes. Their volumes and networks start with
`<project>_`, so `--filter name=<project>_` lists them. Before removing anything,
check with `docker inspect` which containers mount those volumes or attach to those
networks, and remove only containers that belong to the acceptance run. A new
acceptance runner must call `record_project` before creating Docker resources and
`unmark_project` after a successful teardown, or `make clean` either misses its
leftovers or finds a marker with nothing else left.
