# Refuse acceptance projects that a deployment already uses

- Status: accepted
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

- **Name reuse.** The runtime acceptance runner accepts any
  `COMPOSE_PROJECT_NAME` except `raicho`. Given the name of a user deployment,
  `record_project` marked that deployment with the `raicho.acceptance` label.
  Its own teardown, `make clean`, and the CI cleanup step then removed the
  deployment's containers, volumes, and networks.
- **Earlier record.** The
  [cancel cleanup decision](20261130-acceptance-cleanup-after-cancel.md) says
  that user deployments never carry the marker, whatever their names. CodeRabbit
  found on pull request #34 that the runners did not make this true.
- **Generated names.** The connector, credential, browsing, and mail runners
  generate a project name from the suite, a timestamp, and a random number, so
  only the runtime runner takes a name from its caller.

## Decision

- **Guard.** `record_project` lists the project's resources before it writes
  the record entry or the marker. It refuses the project when a container,
  volume, or network carries the project's Compose label, or when a volume or
  network name contains `<project>_`. Compose adopts a volume or network named
  `<project>_<name>` even without its label. Docker's name filter matches any
  part of a name, so the guard can refuse more names than it needs to. A failed
  listing also refuses the project.
- **Interrupted runs.** A project that already carries the marker passes the
  guard, so a rerun under the same name removes what an interrupted run left.
- **One place.** Every runner marks its project only through `record_project`,
  so the guard covers all of them. A runner that refuses stops before it
  installs its cleanup, so it never removes the project it refused.
- **Deployments.** The marker stays after a failed teardown until a rerun or
  `make clean` removes the project. The deployment targets take their project
  from `RAICHO_PROJECT`, then from `COMPOSE_PROJECT_NAME`, which the runtime
  runner also reads. `make deploy-up`, `make deploy-admin`,
  `make deploy-restart`, and the `deploy-connector-` and `deploy-login-`
  targets start services, so they refuse a project that carries the marker
  before they build anything. The refusal names the marker volume
  and does not suggest `make clean`, which would remove the deployment. A
  failed listing also refuses the start.

## Consequences

- **User deployments.** An acceptance runner no longer marks a project that
  already has resources, and the deployment targets never start a marked one,
  so the earlier record's statement about user deployments holds for
  deployments that the Make targets start.
- **Race.** Docker cannot check and create a project in one step. A deployment
  that starts in the moment between a runner's check and its marker is not
  protected. Only an explicit runtime project name makes this possible.
- **Plain Compose.** A deployment started with `docker compose` directly, not
  through the Make targets, skips the deployment check.
- **Cancelled guard.** The runner writes its record entry only after the
  guard. A CI step cancelled while the guard lists resources leaves the runner
  unrecorded, so the cleanup step cannot stop it. The orphan sweep at the end
  of the job still kills it.
- **Older markers.** The guard trusts a marker that a run placed before this
  change. Such a project was already marked for `make clean`, so trusting it
  adds no exposure.
- **Older leftovers.** `make clean` removes state directories named
  `raicho-<suite>.XXXXXXXX` and images named
  `raicho-<suite>-<timestamp>-<number>` by their names, with or without a
  marker. The manual procedure in the earlier record therefore covers only
  containers, volumes, and networks.
