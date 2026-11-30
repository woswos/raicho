# Build, test, and generate

The static showcase has no build step or code generation. Its preview and export
procedure is maintained in the [showcase guide](../../assets/brand/showcase/README.md).

## Make

Run Make from the repository root, or with `-f` from anywhere. The host needs
Docker, Compose, Git, and GNU Make, but no language toolchains. On the host, each
target first builds the tooling image, which the Docker cache keeps quick when
nothing changed, then runs the same target inside the tooling container as the
caller's UID and GID. Targets that write files use the writable `format` service,
so rewritten files keep the caller's ownership. A linked Git worktree gets its
shared Git metadata mounted read-only at the same absolute path. When
`GITHUB_EVENT_PATH` is set, as in GitHub Actions, the event JSON is mounted too.
Inside the tooling container the same targets run directly. The image sets
`RAICHO_TOOLING_CONTAINER`, which selects that mode.
`automation/tooling/host.mk` and `automation/tooling/container.mk` hold the two
modes.

```bash
make lint test
```

Output stays short when commands succeed. Docker builds, Cargo, and the acceptance
suites' Docker commands print no progress. Each Rust, Node, and Python suite
prints one summary line, and the patch coverage gate only its totals. Formatters
and linters print only problems, except that shfmt lists the files it rewrites.
Guards still print one passed line each, and failures print in full.

Add `VERBOSE=1`, as in `make VERBOSE=1 lint`, to restore each tool's normal
output. The host passes it into the tooling container, where `automation/output.py`
drops the quiet flags of Ruff, SQLFluff, and Prettier and shows
markdownlint-cli2's progress. Node suites then use the
standard `spec` reporter, Python suites list every test, the patch coverage gate
prints its whole report, and Docker and Cargo show their progress. Python tests
run without `VERBOSE`, so its value cannot change what they check.

Each step prints one line when it starts and one with its duration when it
finishes, such as `building server` and `built server, took 12 seconds`. A failed
step prints `building server failed after 3 seconds` and keeps the command's exit
status. Aggregate targets such as `test` print only their steps' lines.
`automation/tooling/step.bash` writes these lines, colored when `TERM` names an
xterm terminal.

| Target                       | Behavior                                                                                                                                                                                          |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `help`                       | Print every target from `automation/tooling/help.txt`, then on the host the selected deployment's project, state directory, enrollment, and address, colored on xterm terminals. The default goal |
| `test`                       | Every source suite: Python, tooling fixtures, server, web, extension, mail probe, and protocol                                                                                                    |
| `lint`                       | Repository guards, language linters, spelling, formatting and type checks, and protocol generation drift                                                                                          |
| `format`                     | Rewrite files in the documented formatting scope                                                                                                                                                  |
| `generate`                   | Regenerate the committed protocol outputs                                                                                                                                                         |
| `coverage`                   | Line coverage of the source suites                                                                                                                                                                |
| `check-patch-coverage`       | Fail when changed lines are below the coverage threshold                                                                                                                                          |
| `benchmark`                  | Rust benchmarks, each compared with its previous run                                                                                                                                              |
| `audit`                      | Check every lockfile against known security advisories, with network access                                                                                                                       |
| `images`                     | Runtime images only                                                                                                                                                                               |
| `deploy-up`                  | Build the runtime images, then start or upgrade the deployment, on the host                                                                                                                       |
| `deploy-admin`               | `deploy-up` with the Thunderbird desktop, on the host                                                                                                                                             |
| `deploy-restart`             | Restart the deployment's containers, or `SERVICE=`, without rebuilding or recreating them, on the host                                                                                            |
| `deploy-down`                | Stop the deployment and keep its volumes, on the host                                                                                                                                             |
| `deploy-ps`                  | List the deployment's running containers, on the host                                                                                                                                             |
| `deploy-health`              | Summarize `/api/status` and the deployed commit against the checkout, on the host. It fails unless the connector is connected                                                                     |
| `deploy-logs`                | Show the deployment's logs with timestamps, for one `SERVICE=` and with `FOLLOW=1` when set, on the host                                                                                          |
| `deploy-shell`               | Open `sh` inside the deployment's `SERVICE=`, on the host                                                                                                                                         |
| `deploy-vnc`                 | Open `vncviewer` on the desktop that `deploy-admin` publishes, on the host                                                                                                                        |
| `deploy-clean`               | After you confirm, delete the deployment with its volumes and state directory, then run `clean`, on the host                                                                                      |
| `deploy-connector-<command>` | Build the runtime images, then run that [credential command](../operations/connector-credentials.md), on the host                                                                                 |
| `deploy-login-<command>`     | Build the runtime images, then run that [login command](../operations/browser-login.md), on the host                                                                                              |
| `acceptance`                 | Every disposable deployment suite, on the host                                                                                                                                                    |
| `shell`                      | Open Bash in the read-only `check` tooling container, on the host                                                                                                                                 |
| `clean`                      | Remove ignored build output, interrupted acceptance runs, and the tooling cache, on the host                                                                                                      |
| `mrproper`                   | `clean`, plus every Raicho container, network, and image, keeping deployment data, on the host                                                                                                    |
| `lint-pr`                    | PR metadata, design/decision policy, changelog, and description word limit guard                                                                                                                  |
| `pr-status`                  | Print the merge readiness of pull request `PR=`, on the host with `gh` and `python3`                                                                                                              |

Component targets run one piece of those. The build and test pieces are
`build-server`, `build-web`, `build-extension`, `test-server`, `test-web`,
`test-extension`, `test-mailprobe`, `test-protocol`, `test-python`, and
`test-tooling`. The lint pieces are `lint-repo`, `lint-bash`, `lint-python`,
`lint-javascript`, `lint-typescript`, `lint-rust`, `lint-sql`, `lint-markdown`,
and `lint-spelling`. `format` and `format-check` each have `-bash`, `-python`,
`-javascript`, `-rust`, `-sql`, and `-markdown` variants, alongside `format-spelling` and `typecheck`. Protocol
bindings use `generate-protocol` and `check-protocol`.
The `-javascript` formatting variants also cover TypeScript, JSON, and YAML. The acceptance
suites run one at a time as `acceptance-runtime`, `acceptance-connector`,
`acceptance-credentials`, `acceptance-browsing`, and `acceptance-mail`.

## Tooling image

The image supplies Bash, Python, Make, Node, Rust, the selected quality and
coverage tools, and Python test fixtures. Its build-context allowlist is
`automation/tooling/Dockerfile.dockerignore`. Fixture sources come from the
component-local directories listed in [project structure](project-structure.md#test-code).
The tooling entrypoint lives at `automation/tooling/entrypoint.bash`.

The entrypoint also compares `package.json`, `package-lock.json`, `.npmrc`,
`eslint.config.mjs`, and `automation/tooling/requirements.txt` with the image
copies. `.npmrc` disables install scripts, audits, and funding messages for every
`npm ci` in the tooling and runtime images. A mismatch stops the command with a rebuild instruction, preventing stale
installed dependencies or lint rules. Make on the host rebuilds the image first,
so the mismatch only appears when the container runs without it.

The `check` service mounts the repository read-only. Tool caches and temporary
outputs live outside that mount. Cargo's registry and build output persist in the
`raicho-tools_cache` volume at `/cache`, which the `check` and `format` services
share, so repeated runs reuse downloads and compiled dependencies. Cargo locks the
cache, so concurrent runs wait for each other. When `RAICHO_CACHE_DIRECTORY` is set,
as [CI](ci-cd.md#caching) does, `automation/tooling/compose.cache.yaml` binds that folder at `/cache`
instead. A relative path resolves from the directory where `make` runs. Nothing
sweeps old artifacts out of the cache. `make clean` removes the named volume, and
the next build fills it again. It removes a `RAICHO_CACHE_DIRECTORY` folder only
when the repository ignores it, as other ignored output; delete any other folder
yourself to reset it. Other temporary output lives on each
container's own `/tmp` and disappears with it. The service does not mount the Docker socket or start
application services, so Make inside the container never launches nested
containers.

### Cargo cache permission errors

- **Symptom.** A target stops with `FAIL: Cargo cache directory /cache/cargo is
not writable by UID ...`, or Cargo reports a permission error on a file under
  `/cache/cargo/registry/cache/`.
- **Cause.** The Compose project name is fixed at `raicho-tools`, so the main
  checkout and every worktree share the one `raicho-tools_cache` volume. Make runs
  the tools as the caller's UID and GID. After a run under another UID, the cache
  belongs to that UID and later callers cannot add downloads or build output.
- **Check.** Print the owners without changing anything:

  ```bash
  docker run --rm --network none --user 0:0 -v raicho-tools_cache:/cache:ro --entrypoint stat raicho-tools:local -c '%u:%g %n' /cache/cargo /cache/target
  ```

- **Workaround.** Set `RAICHO_CACHE_DIRECTORY` to a private folder, for example
  `RAICHO_CACHE_DIRECTORY=/tmp/raicho-cache make lint`. The first run compiles
  from cold.
- **Repair.** Give the cache back to the caller and keep it warm:

  ```bash
  docker run --rm --network none --user 0:0 -v raicho-tools_cache:/cache --entrypoint chown raicho-tools:local -R "$(id -u):$(id -g)" /cache/cargo /cache/target
  ```

  When `RAICHO_CACHE_DIRECTORY` is set, the cache is that folder instead.
  Export it in this shell first, then repair only its Cargo folders:

  ```bash
  docker run --rm --network none --user 0:0 --mount type=bind,source="$(realpath "$RAICHO_CACHE_DIRECTORY")",target=/cache --entrypoint chown raicho-tools:local -R "$(id -u):$(id -g)" /cache/cargo /cache/target
  ```

  Removing the volume with `docker volume rm raicho-tools_cache` also works, and
  the next build fills it from cold. `make clean` removes it too, along with the
  other output it lists below.

## Checks and formatting

```bash
make lint test-python test-tooling
make format
```

`lint-repo` runs the repository guards, including file, directory, skill, and
database naming. `format-check` checks the selected source and configuration
formatting without edits, and `typecheck` runs the TypeScript compiler with no
emitted output. `test-tooling` runs disposable passing and failing Rust,
TypeScript, SQL, and Markdown fixtures that exercise the runners. `lint-sql` checks owned
SQLite source for syntax and configured lint rules, `format-check-sql` compares
each SQL source with its formatted output, and `format-sql` rewrites the sources
using formatting rules only.

`lint-markdown` runs markdownlint-cli2 over every discovered `.md` file, and
`format-check-markdown` and `format-markdown` run Prettier over the same
files. Prettier keeps prose wrapping and code inside fences as written.

`lint-spelling` runs typos over the same files and reports one line per known
misspelling. `make format-spelling` applies its corrections. `make format`
leaves spelling alone, because a correction changes words in code and prose
and needs its own review. Add accepted false positives to `.typos.toml`.

The guards in `automation/repository/` are Python module entry points. Their
optional repository-root argument defaults to the repository containing the
script. Explicit roots are normalized to absolute paths from the caller's
working directory. PR guards resolve a relative `GITHUB_EVENT_PATH` against
that repository root. The Make targets above remain the normal interface.
See [automation placement](project-structure.md#automation) for the module layout
and invocation convention.

`TEST` narrows a test run. For `test-python` it holds space-separated `unittest`
names, such as `make test-python TEST=automation.tooling.tests.help_tests`, and
replaces discovery. For `test-server` it is the filter passed to `cargo test`, as
in `make test-server TEST=heartbeat`. A filter that matches no test fails. Other
suites ignore it, and tests never see it.

`test-python` runs one `unittest` discovery of `*_tests.py` from the repository
root, then runs each discovered module in its own worker process, as
`automation/build/python_suite.py` schedules them. Modules therefore share no interpreter state, and a test
must not depend on another module's side effects. Discovery enters only Python
packages, so every directory on a test's import path needs an `__init__.py`. The suites cover repository policy including
changelog guards, quality discovery, extension and mail probe packaging, mail
probe fixtures, releases, the operational credential wrapper, the Thunderbird
runtime, protocol generation, and acceptance-driver support.

Rust compilation is checked by Clippy under `lint`. While Rust or TypeScript
sources are absent, their runners explicitly report not applicable. Once owned
sources appear, missing tools, manifests, or TypeScript configuration fail.
Add the application configuration with its first source files. Fixtures in
`test-tooling` prove runner behavior, not application correctness.

For SQL alone, use `make lint-sql format-check-sql` or `make format-sql`. SQL
checks need no database connection. Applied migration files must retain
their original bytes, as explained in the [runtime reference](runtime.md#sqlite-initialization-and-migrations).

A new or changed Rust dependency also changes `Cargo.lock`. The `check` service
mounts the checkout read-only and builds use `--locked`, so refresh the lockfile
through the writable service, with the caller's UID and GID, first:

```bash
LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" \
docker compose -f automation/tooling/compose.yaml run --rm format cargo metadata --format-version 1
```

The exact scope and pins are in
[linting and formatting](../coding/linting-and-formatting.md). CI never runs
automatic fixes. Repository integrity checks, `lint-repo` and `test-python`,
retain standing approval during implementation under
[workflow](../contributing/workflow.md). A plain commit
request does not authorize checks, formatting, or hooks.

## Dependency audit

```bash
make audit
```

The [dependency audit decision](../decisions/20261102-dependency-audit.md)
records what `audit` scans, its network access, and why CI does not run it.

## Pull request checks

The `lint-pr` target runs the PR policy guard. GitHub supplies `GITHUB_EVENT_PATH`.
For local use, provide `PR_BASE_SHA` and `PR_HEAD_SHA` as full commit hashes,
`PR_DESCRIPTION` as text, and `PR_LABELS` as a comma-separated list of label names.
The base and head commits must already exist locally. References are checked in
those commits, so a new uncommitted ADR cannot satisfy a check against `HEAD`.
No network fetch occurs. This example uses an existing committed decision:

```bash
PR_BASE_SHA="$(git rev-parse origin/main)" \
PR_HEAD_SHA="$(git rev-parse HEAD)" \
PR_DESCRIPTION="Decision: docs/decisions/20261130-adopt-shared-workflow.md" \
PR_LABELS="" \
make lint-pr
```

Without a local base, the guard conservatively requires a design or decision.
A `design` label needs both commits to prove that only planning docs changed.
GitHub event metadata always takes precedence over local overrides.

When `GITHUB_EVENT_PATH` is set, Make adds `automation/tooling/compose.ci.yaml`,
which bind-mounts the event JSON read-only at `/tmp/github-event.json`. This
override requires `GITHUB_EVENT_PATH` to be an absolute path to an existing host
file. The checkout supplies the base/head Git objects.

`make pr-status PR=33` runs `automation/repository/pr_status.py` on the host,
because the tooling image has no `gh` login. It needs `gh`, signed in to GitHub,
and `python3`. Every call is a read-only query.

- **Head.** State, draft flag, head commit and branch, and commits ahead of and
  behind the base.
- **Merge.** Merge state and review decision.
- **Checks.** The latest run of each job on the head, with counts.
- **Threads.** Unresolved review threads with their path, author, link, and
  thread ID.
- **Reviewers.** The latest CodeRabbit verdict and the commit it covers, and
  Kilo's status line with whether it covers the latest push.

## Application tooling

```bash
make test
```

`test` runs every source suite, building what each one needs. `build-server`,
`build-web`, and `build-extension` build one component without testing it. There
is no aggregate `build` target: `make images` builds the deliverables. The Rust
build selection and target directory are described below. The browser build uses `tsc`, copies public files and
the selected identity assets, and bundles `web/src/main.tsx` and Preact into `main.js`
with esbuild. `test-web` then runs Node's built-in tests against the compiled modules. The
tooling image links `/node_modules` to its packages, so builds in `/workspace`
resolve them as image builds do. The web builder is `web/build.mjs`, and extension packaging
uses `extension/build.mjs`. Both run on Node alone. The shared dispatcher remains in
`automation/build/application.py`. All temporary build output stays
outside the source mount.

Tooling defaults to no Rust debug symbols, keeping the build cache small, and to
incremental compilation, which halves a typical edit and rebuild. CI turns
incremental output off in `compose.ci.yaml`. These settings affect check containers, not release images. Set
`CARGO_PROFILE_DEV_DEBUG=2` or `CARGO_PROFILE_TEST_DEBUG=2` before running Make
for debugger symbols, or `CARGO_INCREMENTAL=0` to match CI.

Every debug Cargo command uses the same `--workspace --all-targets --locked`
selection and the shared target directory: builds, tests, Clippy, and the protocol
generator, which `check-protocol` runs from that directory. `generate-protocol`
builds only the generator, because the consumers may not compile until they
receive the bindings it writes. The [runtime stack decision](../decisions/20261130-foundation-runtime-stack.md#rust-builds) explains
the shared selection.

`make images`, which the `deploy-` targets run first, builds the runtime images
with `docker compose build`. This compiles release artifacts and installs the independently packaged Thunderbird runtime.
The server image compiles its dependencies first, against placeholder workspace
sources, in a layer that depends only on the Cargo manifests and `Cargo.lock`. A
later layer copies the real sources and applies `RAICHO_COMMIT`. A source change or
a new commit then recompiles only the workspace crates, in seconds rather than
minutes. A new workspace target in a manifest needs its placeholder in
`deploy/raicho/Dockerfile`, or that layer fails to build.
The image recipes pin base digests and downloaded artifacts. The Thunderbird
image also builds the XPI with TypeScript and the deterministic Node packager.
See [local runtime](../operations/local-runtime.md) for Compose
startup, administration, persistence checks, and cleanup.

`automation/tooling/compose.yaml` remains a development-only configuration and does
not start the application. Application state belongs to the runtime volumes, not the
checkout. Control-contract generation is described below.

## Acceptance

```bash
make acceptance
```

`acceptance` needs Docker on the host and runs each disposable deployment suite in
turn. `acceptance-runtime` runs `automation/acceptance/runtime/run.bash`,
which builds a `raicho-runtime-...` project with the test overlay, checks startup,
persistence across recreation, administrative isolation, and readiness while
Thunderbird is stopped, then removes the project. It uses `COMPOSE_PROJECT_NAME`
when set, as CI does, and refuses the `raicho` project. The connector, credential,
and mail runners are described below. Each suite owns uniquely named resources, so
the suites can also run concurrently from separate shells.

## Clean

```bash
make clean
make mrproper
```

`clean` runs `automation/tooling/clean.bash` on the host. It removes:

- Files that the repository's own `.gitignore` files ignore, such as `target/`,
  `dist/`, `node_modules/`, and `__pycache__/`, except `.raicho/`. Files ignored
  only by global or `.git/info/exclude` rules stay.
- Containers, volumes, and networks of interrupted acceptance projects. Each
  runner marks its project with a `<project>_acceptance` volume labelled
  `raicho.acceptance=<project>`, and `make clean` removes only marked projects, so a
  deployment with a similar name is never touched. The marker goes last, so a failed
  clean finds the project again. Images named
  `raicho-<suite>-<timestamp>-<number>` are removed too.
  CI jobs remove their own projects through
  [acceptance cleanup](ci-cd.md#acceptance-cleanup) instead.
- Acceptance state directories named `raicho-<suite>.XXXXXXXX` under `TMPDIR` or
  `/tmp`. Fixture files owned by root are removed through `raicho-tools:local`.
- The `raicho-tools_cache` volume with Cargo's downloads and build output, unless a
  container is using it.

It keeps the `raicho-tools:local`, `raicho-server:local`, `raicho-gateway:local`,
and `raicho-thunderbird:local` images, and never touches the `raicho` deployment,
its volumes, or `.raicho/`. Like `mrproper` and `deploy-clean`, it fails when Docker
cannot list resources.

`mrproper` runs `automation/tooling/mrproper.bash`. It stops and removes the
containers and networks of the `raicho` deployment, of every deployment with a
`.raicho/<project>` directory, of every other Compose project whose working-directory
label lies in this checkout, such as a deployment that was never enrolled, and of the
`raicho-tools` project, including running tooling containers. It then runs every
`clean` step and removes the four project images. An image that another project's
container still uses is kept and reported. Deployment volumes and `.raicho/` are
never removed.

Neither target prunes the Docker build cache, which the default builder cannot
limit to one project. The next `make` rebuilds the tooling image.

## Local processes

Contributors run their own browsers, dev servers, and other sessions on the same
host. An agent may stop a process it started and whose pid or process group it
saved. Any other process, including a stray without a saved pid, is stopped
only after the checks below and the user's go.

- **No broad kills.** Never `pkill -f` a bare application name such as
  `firefox` or `chrome`. To find a stray, match a unique scratch path, then
  check its owner, `/proc/<pid>/cwd`, and `/proc/<pid>/cmdline` before asking
  to `kill` it.
- **Self-matching.** `pkill -f "<pattern>"` inside an agent's shell tool also
  matches that tool's own `bash -c` command line and kills it. Kill by pid file
  when possible, or loop over `pgrep -f "<pattern>"` with the `/proc` check.
- **Dev servers.** Start one with
  `setsid sh -c 'echo "$$" > "$1"; shift; exec "$@"' sh <scratch>/server.pid <command> > <scratch>/server.log 2>&1 < /dev/null &`
  and stop it with `kill -- -"$(cat <scratch>/server.pid)"` once the pid file is
  not empty and `/proc/<pid>/cmdline` still names the server. The shell writes
  its own pid, which stays the session leader through `exec`, so the file is
  right whether or not job control is on. Killing only the parent leaks forked
  children that hold ports.

## Coverage

```bash
make coverage
PR_BASE_SHA="$(git rev-parse origin/main)" make check-patch-coverage
```

`coverage` runs the Rust workspace tests, the protocol, web, and extension
TypeScript suites, and the `test-python` and `test-tooling` suites with coverage
instrumentation. It prints line coverage for each measured source file. Rust builds
with `-C instrument-coverage` into its own target directory in the cache, and the
image's LLVM tools merge and export the profiles. TypeScript test builds emit source
maps, so Node's built-in coverage reports lines of the `.ts` sources. The XPI never
contains source maps. coverage.py measures Python, including subprocesses and the
guard copies that tests run from temporary repositories, with its settings under
`[tool.coverage]` in `pyproject.toml`. The lcov reports stay in
`/tmp/raicho-coverage` inside the container.

Tests, benchmarks, generated files, dependencies, the acceptance drivers in
`automation/acceptance/`, and the `mailprobe/` test artifact are not measured. A
source that no test loads, such as a browser entry point, is absent from the
reports rather than reported as uncovered.

`check-patch-coverage` runs `coverage`, then diff-cover over the reports. It fails
when fewer than 90 percent of the changed, measured lines are covered, and lists
the uncovered lines. The threshold is `fail_under` under `[tool.diff_cover]` in
`pyproject.toml`. The comparison base is the PR base from the GitHub event or
`PR_BASE_SHA`, otherwise the merge base with `origin/main`. Uncommitted changes
count. The [patch coverage decision](../decisions/20261130-compose-layout-and-sql-quality.md#patch-coverage)
records the tool choices.

## Benchmarks

```bash
make benchmark
```

`benchmark` runs every Rust benchmark target with `cargo bench`, using
[Criterion](https://github.com/criterion-rs/criterion.rs) under the
[benchmark decision](../decisions/20261026-rust-benchmarks.md). Each benchmark
prints its time range, its change from the previous run, and any outliers.
Criterion keeps those baselines in the Cargo cache, so `make clean` resets them,
except in a `RAICHO_CACHE_DIRECTORY` folder that the repository does not ignore. Its progress lines appear only with `VERBOSE=1` or when the run fails.

`protocol/rust/benches/frames.rs` measures the connector's per-frame work:
decoding an authentication and a ping frame, sealing and opening a ping through
`Channel`, and computing and verifying a client proof. `make lint` checks
benchmark code with Clippy, and `make test` runs each benchmark once as a test,
so a broken benchmark fails before anyone times it. CI does not run benchmarks,
because shared runners make timings too noisy to compare.

## Connector contract

```bash
make generate
make check-protocol test-protocol
```

`generate`, which runs `generate-protocol`, builds both generators into temporary
output, then updates committed bindings, limits, diagnostics, and the standalone
validator. Python orchestration and JavaScript generation scripts live in
`protocol/generator/`, and the Rust generator in `protocol/generator/src/`.
`check-protocol` compares fresh output without editing sources and runs under
`lint` in CI. `test-protocol` runs the independently compiled TypeScript protocol
tests. The Rust contract and generator tests run with the workspace under
`test-server`.
`make test` includes `test-protocol` with the application and extension suites.
See the [contract reference](connector-contract.md)
for sources, parsing rules, and integration responsibilities.

## Credential persistence

```bash
make test-server lint-repo lint-sql format-check-sql acceptance-credentials
```

The source checks cover credential state transitions, token-file recovery and
safety, and the live connection check in `server/tests/`.
The host runner owns a disposable Docker deployment and checks the actual
provisioning, rotation, revocation, restart, file permissions, and mount boundary.
The [credential runbook](../operations/connector-credentials.md) documents the
operator commands under `deploy/credentials/` and recovery states. Successful
provisioning requires a live authenticated heartbeat before removing the
previous token file.

## Production connector

```bash
make test-server test-extension test-web acceptance-connector
```

The host runner owns a fresh `raicho-connector-...` deployment and credentials.
It tests authenticated heartbeat, restart and recreation of all three services,
network interruption, changed server IP without proxy recreation, rejected proofs,
proxy route restrictions, the separate browser listener, and administrative
isolation by actual container IP. It checks logs, database contents, and mount
boundaries before removing its resources. It uses the production XPI and no
provider accounts. Before recovery tests it inspects the actual packaged XPI and
observes one authenticated generation for at least 600 seconds, requiring ongoing
heartbeat progress. A reconnect, counter reset, or heartbeat stall fails the check.
Rejected payloads carry fictional mail canaries. The runner checks that those
canaries and the raw token are absent from logs, diagnostics, and SQLite, and
rejects unexpected application tables. It checks the Thunderbird runtime policy
and a profile sentinel across restarts. Finally it builds the production XPI as
version 65535.0.0 into a disposable volume, mounts it over the image's extension
directory, and requires the same profile to activate that version and reconnect.
It runs unchanged in CI's `connector-test` job, and the credential runner in `credentials-test`. See [acceptance evidence](connector-acceptance.md).

The connector runner takes about 14 minutes, ten of them its idle
observation. `RAICHO_IDLE_SECONDS` shortens that observation, as CI does on PRs. The
credential runner takes about 5 minutes and the mail runner about 2, after cached
image builds. Each owns a uniquely named project and networks, so they can run
concurrently. They run unchanged from a linked worktree, which tests a fixed
commit while editing continues in another checkout.

## Extension packaging

```bash
make build-extension test-extension typecheck test-python
```

The packager stores sorted, uncompressed archive entries with fixed timestamps
and modes. Its reproducibility and version tests run under `test-python`.
`build-extension` uses disposable output. To export an XPI, mount an empty
output directory into the tooling container and run
`node extension/build.mjs --output /output/raicho.xpi`. The `--version` option overrides the manifest
version, as the connector upgrade check does. No test modules or credentials
enter the archive.

## Releases

Product versions are cut from the changelog. The commands and the bump rules
are in [versioning](versioning.md). A dry run writes nothing:

```bash
python3 -B -m automation.release.cut_release
```

Authorization follows [workflow](../contributing/workflow.md). CI behavior is
documented in [CI](ci-cd.md), and runtime details in [runtime](runtime.md).

## Mail API compatibility

```bash
make test-mailprobe acceptance-mail
bash mailprobe/tests/check_mail_compatibility.bash --native
```

The separate `test-mailprobe` target compiles and tests the fixture extension.
It is not part of `build-extension` and does not change the production XPI. The host runner builds
temporary tags for the tooling image and the normal Thunderbird image. The
tooling image runs the controller, SMTP/IMAP fault proxy, and test driver as
`mailprobe.tests` package modules. Their unit suites run under `test-python`. A one-off tooling service builds the mail test XPI into a
disposable artifact volume. Thunderbird mounts it read-only over its production
extension directory, with volume copy-up disabled, and mounts the profile setup
package read-only under `/opt/fixture/`. Only Thunderbird loads its own NSS library to seed credentials.
GreenMail retains its pinned upstream image. There is no separate mail-probe
image recipe. The runner cleans up its own images, containers, networks, and volumes.
The default run covers drafts and restart. After the scenarios, the runner checks
fault proxy submission, rejection, lost acknowledgment, and Sent-copy rejection
against GreenMail from inside the proxy container. `--native` also requires a
browser on the Linux Docker host for the sending permission and native draft
checkpoints. The probe modules compile with the shared production configuration
parser, so the mail probe XPI keeps their `mailprobe/src/` paths. CI's
`application-test` job tests the probe TypeScript sources, `lint` runs its Python
suites, and `compatibility-test` runs the unattended experiment. The
[compatibility matrix](mail-api-compatibility.md#running-the-experiment) records
limits, results, and the checks that unattended runs skip.
