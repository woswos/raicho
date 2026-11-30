# Remove acceptance deployments after a cancelled job

- Status: accepted
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

This record consolidates 20261101-acceptance-cleanup-after-cancel.md,
20261102-label-acceptance-containers.md, and
20261129-mark-acceptance-projects.md. Barkin Simsek approved the consolidation
on 2026-11-30.

- **Cancelled jobs.** On cancellation the runner sends SIGINT and then SIGTERM
  only to the entry shell of the running step. The acceptance runner below it
  never receives a signal and runs until the orphan sweep kills it at the end
  of the job, so its trap never runs. On 2026-10-27 two cancelled runs left
  connector deployments and credential state directories that the runner
  cannot delete on the self-hosted runner's Docker host.
- **Rejected options.** Running the runner with `exec` does not help, because
  its trap waits for a Docker command that can run for ten minutes, and GitHub
  kills the process tree ten seconds after the first signal. An `always()` step
  that only removes resources races with the orphaned runner, which can
  recreate a volume or containers after the step.
- **Resources outside Compose.** The credential fixture, the connector and
  runtime probes, and the connector's address holder start with plain
  `docker run`. A fixture can also mount the project's data volume before
  Compose creates it.
- **Name matching.** The deployment wrappers accept any lowercase project
  name, so a user deployment such as `raicho-family-mail-1-1` has the same
  shape as an acceptance project. When `make clean` matched project names, such
  a deployment could lose its SQLite volume. No name pattern can tell them apart.

## Decision

- **Process group.** Each acceptance step runs its Make target under `setsid`,
  which gives the runner its own process group.
- **Record.** Before it creates any Docker resource, a runner calls
  `record_project`. It appends its process group, the start time of the group
  leader, its own process ID and start time, its Compose project, and an
  optional state directory to the file in `RAICHO_ACCEPTANCE_RECORD`. The
  record lives in the runner's temporary directory, which the runner empties at
  the start of each job, so cleanup only reaches this job's projects. Local runs
  record nothing and keep their traps.
- **Marker.** `record_project` also marks the project before it creates
  anything else, in CI and locally. The marker is a volume named
  `<project>_acceptance` with the label `raicho.acceptance=<project>` and no
  Compose label, so removing a project's resources by their Compose label never
  removes it. Each runner removes the marker with `unmark_project` only after
  its own teardown succeeds.
- **Labels.** Containers, volumes, and networks that acceptance runners create
  outside Compose carry the project's Compose label.
  `prepare_credential_deployment` adds the label to every hardened `docker run`
  and creates the project's data volume with the project and volume labels
  before a fixture can mount it. The runtime probes and the connector's address
  holder carry the same label.
- **CI cleanup step.** The final step of each acceptance job runs with
  `if: always()` and handles every recorded entry.
  - It kills the recorded process group only while its leader or its runner
    still runs in that group with the recorded start time, because Linux can
    reuse an exited process's ID. The runner check covers a leader that was
    killed on its own while the runner kept going.
  - It removes the containers, volumes, and networks with the project's exact
    Compose label, the images in the project's repository, and the state
    directory. It finds resources by that label alone, not by name prefix.
  - It removes the marker last, only when the rest of the project is gone.
  - It refuses entries that name its own process group, a project outside the
    disposable naming pattern, or a directory that is not an acceptance state
    directory beside the record. The naming pattern serves only this refusal
    rule.
- **`make clean`.** It lists volumes with the `raicho.acceptance` label and
  removes those projects by their Compose label. It removes a project's marker
  only after every container, volume, and network of that project is gone. It
  does not match project names.

## Consequences

- **Cleanup coverage.** A cancelled or timed-out acceptance job leaves no
  containers, networks, volumes, project images, or state directories behind.
  The cleanup step and `make clean` find fixture, probe, and holder containers
  like any other project resource. Runner hosts need `setsid`.
- **User deployments.** User deployments never carry the `raicho.acceptance`
  label, so `make clean` cannot remove them, whatever their names.
- **Retries.** A runner interrupted before its teardown, or whose teardown
  failed, leaves the marker, and `make clean` then removes that project. A
  `make clean` that fails partway also keeps the marker, so the next run finds
  the project again.
- **Compose behavior.** Compose adopts the pre-created data volume without a
  warning, and `down --volumes` removes it. Compose ignores the labelled
  containers because they have no service label, so `down` leaves them to the
  runner's own cleanup or the cleanup step.
- **Older leftovers.** Projects from runs before the marker carry no marker,
  and `make clean` does not find them. Remove such a project by hand.
  - List its resources with `--filter label=com.docker.compose.project=<project>`
    on `docker container ls --all`, `docker volume ls`, and
    `docker network ls`, and remove the containers first. `docker compose down`
    ignores its fixture, probe, and holder containers.
  - Runs from before the labels may also have left unlabelled fixture
    containers and volumes. `--filter name=<project>_` lists their volumes and
    networks. Before removing anything, check with `docker inspect` which
    containers mount those volumes or attach to those networks, and remove only
    containers that belong to the acceptance run.
- **New runners.** A new acceptance runner must call `record_project` before
  creating Docker resources, give the project label to every container, volume,
  and network it creates outside Compose, and call `unmark_project` after a
  successful teardown. Otherwise cleanup misses its leftovers, or `make clean`
  finds a marker with nothing else left. The workflow tests check that its CI
  step uses `setsid` and the shared record.
