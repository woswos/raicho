# Containerized foundation runtime

- Status: accepted
- Date: 2026-11-30
- Deciders: project maintainer, Barkin Simsek

## Context

The foundation needed a runnable, persistent deployment before the extension
lifecycle experiment. The reviewed third-party Thunderbird images bundled older
application releases, so the maintainer requested an independently maintained
image.

- **Builds.** A later measurement found duplicate dependency copies in the local
  Cargo cache and no caching in CI. Different Cargo selections resolved
  different dependency features. Clippy used its own target directory, each
  integration test file linked its own binary, and the deploy image recompiled
  every dependency on any source or commit change. SQLx's compile-time macros
  built a second copy of SQLite for a single `migrate!` call.
- **Runners.** The self-hosted runner was removed. GitHub-hosted runners start
  empty, so without a layer cache every job would rebuild its images.
- **Administration.** Native viewers such as TigerVNC `vncviewer` speak plain RFB
  and cannot use the noVNC WebSocket endpoint.

This record consolidates 20261018-foundation-runtime-stack.md,
20261026-build-caching.md, 20261126-github-hosted-runners.md, and
20261102-native-vnc-administration.md. Barkin Simsek approved the consolidation
on 2026-11-30.

## Decision

### Application stack

- **Server.** Axum 0.8.9, Tokio 1.53.3, and tower-http 0.7.1 with the existing
  Rust toolchain. Cargo.lock is committed, and builds use locked dependencies.
- **Browser client.** TypeScript compiled with the existing TypeScript
  toolchain. It started as a framework-neutral diagnostics page, and the
  [browser UI framework decision](20261103-browser-ui-framework.md) later chose
  Preact.

### SQLite

- **Engine.** SQLx 0.9.0 with bundled SQLite. The lockfile pins libsqlite3-sys
  0.37.0 and SQLite 3.51.3. The bundle is used rather than Debian's older system
  library.
- **Migrator.** The server lists its migrations in code and builds the SQLx
  migrator without the `macros` feature.
- **Configuration.** One connection, WAL, FULL synchronous mode, foreign keys,
  and bounded pool and lock waits.
- **Initialization.** A separate process lock is acquired before
  initialization, because SQLx's SQLite migration locking is not implemented.
  Transactional migrations apply before serving and reject incompatible or
  damaged history. Each migration is atomic independently. Application tables
  arrive with their consuming features.

### Thunderbird image

- **Base.** Our own image from digest-pinned Debian Bookworm slim, not derived
  from a third-party Thunderbird image.
- **Contents.** The checksum-verified official Thunderbird 153.5.0 ESR archive,
  an internal X display, a small window manager, and opt-in administration
  through noVNC and native VNC. The Debian package snapshot and the noVNC
  release are pinned. Thunderbird self-updates are disabled.
- **Users.** Both application images run as UID/GID 10001 without a root
  initialization step.
- **Platform.** Linux amd64 only for now. Mozilla's selected release has no
  Linux ARM64 archive, so the parent distribution's ARM support is not a
  support claim.
- **Deployment.** Separate named volumes, loopback diagnostics, and an explicit
  administrative override.

### Administration

- **Without the override.** x11vnc does not run.
- **With `compose.admin.yaml`.** x11vnc listens on the container's interfaces at
  port 5900, and the override publishes it on host loopback as
  `RAICHO_VNC_PORT`, default 5900. websockify publishes noVNC on host loopback as
  `RAICHO_ADMIN_PORT`, default 6080. websockify already listens on every
  container interface. The isolation check proves that Raicho cannot reach the
  Thunderbird container's addresses, and the fixed gateway is the only other
  container on a Thunderbird network.
- **Commands.** `make deploy-vnc` opens `vncviewer` on the deployment computer
  against the published address and fails when the port is not published. It
  never starts or recreates Thunderbird. `make deploy-ps` lists the
  deployment's running containers with their published ports, so an
  administrator can see whether the override is active.

### Rust builds

- **One selection.** Every debug Cargo command uses
  `--workspace --all-targets --locked` in the shared target directory, because
  a different selection would resolve different dependency features and
  compile duplicate copies of them. The protocol generator runs from that
  directory. Clippy shares it for the root workspace. Nested workspaces keep
  their own directory, because Cargo's artifact hashes ignore a workspace's
  location.
- **Incremental builds.** Local builds are incremental. CI builds are not,
  because each run starts from a restored cache.
- **Test binaries.** The server's integration tests compile into two binaries.
  Tests that spawn processes run apart from the rest, because a child briefly
  holds the parent's open files, SQLite instance locks among them. Python test
  modules run in parallel worker processes.
- **Connector decoder.** The Rust decoder does not run `jsonschema` on every
  frame. The generated types already enforce the schema's types, lengths,
  patterns, and unknown-field rules, and the decoder checks the two bounds they
  miss. `jsonschema` is a test-only dependency in a conformance test over the
  shared fixtures.
- **Deploy image.** Rust dependencies compile in a layer that depends only on
  the manifests and lockfile, against placeholder workspace sources. A later
  layer compiles the real sources with `RAICHO_COMMIT`.
- **Make targets.** There is no Make `build` target. `make images` builds the
  deliverables, and the test and lint targets build what they check.

### CI

- **Runners.** Every job runs on `ubuntu-24.04`. The cancel cleanup steps stay,
  because a re-run attempt and local runs still benefit and the tests assert
  them.
- **Cargo cache.** Each job restores a Cargo cache with `actions/cache` into a
  folder under the runner's temporary directory and binds it instead of the
  named volume. `actions/cache` saves only paths on the runner. Its per-job
  keys keep builds with different flags, such as coverage instrumentation, from
  replacing each other's artifacts, and the folder keeps CI apart from local
  runs that share the host's named volume. The folder lives under the
  temporary directory, because the runner shares only its work directory with
  the Docker host.
- **Coverage on `main`.** The coverage job also runs on pushes to `main`,
  because a pull request can restore caches saved on `main` but not another
  pull request's. There it builds only on a cache miss, because `actions/cache`
  saves nothing after an exact key hit.
- **Image layers.** Image-building jobs create a BuildKit container builder as
  the default builder, with `default-load=true` so existing Compose and
  `docker build` commands keep loading images. `docker/bake-action` warms that
  builder from the GitHub Actions cache and writes new layers back. The
  acceptance scripts are unchanged.
- **Pull request guard.** The guard runs its module with the runner's Python
  instead of the tooling image.
- **Jobs.** `application-test` runs only the suites that `lint` does not run.
  Compose configuration validation runs in `lint`, and `runtime-test` builds
  every runtime image. There is no `application-build` job or `skip-build`
  label.
- **Credentials and connector.** The credential runner has its own
  `credentials-test` job beside `connector-test`. Its heartbeat waits stay,
  because they belong to the operator's credential command. The connector
  runner's recovery steps wait for a new authenticated session without a
  heartbeat. Its first and final checks still wait for one.

Three rules trade coverage on pull requests for time:

- Draft pull requests skip the acceptance jobs and `coverage`. Marking a pull
  request ready runs them.
- Pull requests that change only Markdown files skip every application job.
- Pull requests observe two idle minutes in the connector runner. Pushes to
  `main` and local runs keep ten.

## Consequences

- **Packaging.** Contributors need Docker and Compose rather than host language
  toolchains. The repository owns Thunderbird packaging, process supervision,
  dependency updates, and startup checks. Updates replace images rather than
  mutable packages inside running containers. Bind mounts require explicit
  ownership preparation.
- **SQLite.** SQLx avoids handwritten async database and migration
  infrastructure. Its bundle is not the newest SQLite release, so engine
  changes need explicit review. Future backup and restore work must recheck
  engine fixes and test consistent recovery. New migrations need an entry in
  the migration list, and a test enforces it.
- **Administration.** Administrators can use a native viewer as well as a
  browser. Neither port has a password, so both must stay on host loopback.
  Viewing from another computer needs an SSH tunnel or a desktop session on the
  deployment computer. The runtime acceptance check covers both ports. They are
  published only on loopback, unreachable from Raicho by Thunderbird's container
  addresses, and closed after the override is removed. A second deployment on
  the same host needs its own `RAICHO_VNC_PORT`.
- **Builds.** A source edit relinks two test binaries instead of one per file.
  A new commit recompiles only the workspace crates in the deploy image. New
  server tests are modules of an existing test binary. New workspace targets
  need a placeholder in the deploy Dockerfile. Nothing sweeps old Cargo
  artifacts automatically. `make clean` resets the named cache volume.
- **CI caches.** CI jobs reuse compiled dependencies until `Cargo.lock` or the
  toolchain changes, or GitHub evicts the cache. Image layers share GitHub's
  10 GB cache limit with the Cargo caches, and a run after eviction rebuilds
  cold. Jobs run in parallel, and nothing needs pruning.
- **Coverage trade-offs.** A draft can hide an acceptance or coverage failure
  until it is marked ready. A heartbeat fault that appears only after two idle
  minutes surfaces on `main` after the merge instead of on the pull request.
  Pushes to `main` run every job in full, but they do not hold a release back.
  `auto-release.yml` starts on the same push and can tag a release while those
  jobs still run.
- **Cost.** Standard hosted runners are free for public repositories, so these
  cuts shorten feedback rather than a bill while the repository stays public.
- **Connector listener.** The
  [listener decision](20261026-thunderbird-connector.md#listener) narrows the
  Axum choice for connector traffic only.

See [runtime reference](../reference/runtime.md),
[foundation plan](../planning/active/20261017-thunderbird-first-foundation.md),
[Mozilla ESR artifacts](https://archive.mozilla.org/pub/thunderbird/releases/153.5.0esr/),
[SQLx migrations](https://docs.rs/crate/sqlx-sqlite/0.9.0/source/src/migrate.rs), and
[SQLite releases](https://www.sqlite.org/changes.html).
