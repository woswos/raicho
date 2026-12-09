# Build, test, and generate

The static showcase has no build step or code generation. Its preview and export
procedure is maintained in the [showcase guide](../../assets/brand/showcase/README.md).

## Make

Run Make from the repository root, or with `-f` from anywhere. The host needs
Docker, Compose, Git, and GNU Make, but no language toolchains. On the host, every
target that the tooling container runs, such as the checks, tests, builds,
formatters, and generators, first runs `tooling-image`. That target builds the
tooling image, which the Docker cache keeps quick when nothing changed. Make
then runs the same target inside the tooling container as the
caller's UID and GID. `shell`, `deploy-health`, and `deploy-clean` also run
`tooling-image` first. The other host targets run on the host without it.
Targets that write files use the writable `format` service,
so rewritten files keep the caller's ownership. A linked Git worktree gets its
shared Git metadata mounted read-only at the same absolute path. When
`GITHUB_EVENT_PATH` is set, as in GitHub Actions, the event JSON is mounted too.
Inside the tooling container the same targets run directly. The image sets
`RAICHO_TOOLING_CONTAINER`, which selects that mode.
`automation/tooling/host.mk` and `automation/tooling/container.mk` hold the two
modes.

`automation/tooling/deployment.mk` holds the `deploy-` targets, which only the
host loads. Each acts on one deployment. Its project is `RAICHO_PROJECT`, then
`COMPOSE_PROJECT_NAME`, then `raicho`, and its state directory is
`RAICHO_STATE_DIRECTORY`, otherwise `.raicho/<project>` in this checkout. When
that state directory holds `credentials/`, `deploy-up` and `deploy-admin` add
`compose.credentials.yaml`. `make help` prints the selected project, state
directory, enrollment, and address. The [credential](../operations/connector-credentials.md)
and [login](../operations/browser-login.md) runbooks describe the
`deploy-connector-` and `deploy-login-` commands.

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
drops the quiet flags of Ruff, SQLFluff, Prettier, and zizmor and shows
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

`make help`, the default goal, prints the target catalog from
`automation/tooling/help.txt`, so this document describes only behavior that the
catalog leaves out. The `-javascript` formatting variants also cover TypeScript,
JSON, and YAML.

## Tooling image

The image supplies Bash, Python, Make, Node, Rust, the selected quality and
coverage tools, and Python test fixtures. Its build-context allowlist is
`automation/tooling/Dockerfile.dockerignore`. Fixture sources come from the
component-local directories listed in [project structure](project-structure.md#test-code).
The tooling entrypoint lives at `automation/tooling/entrypoint.bash`.

The entrypoint also compares `package.json`, `package-lock.json`, `.npmrc`,
`eslint.config.mjs`, and `automation/tooling/requirements.txt` with the image
copies. `.npmrc` disables install scripts, audits, and funding messages for every
`npm ci` in the tooling and runtime images. A mismatch stops the command with a rebuild instruction, so stale
installed dependencies or lint rules never run. Make on the host rebuilds the image first,
so the mismatch appears when the container runs without it, or when another
worktree rebuilds the shared image, as
[configuration changed in another worktree](#configuration-changed-in-another-worktree)
describes.

The `check` service mounts the repository read-only. Tool caches and temporary
outputs live outside that mount. Cargo's registry and build output persist in the
`raicho-tools_cache` volume at `/cache`, which the `check` and `format` services
share, so repeated runs reuse downloads and compiled dependencies. Cargo locks the
cache, so concurrent runs wait for each other. When `RAICHO_CACHE_DIRECTORY` is set,
as [CI](ci-cd.md#caching) does, `automation/tooling/compose.cache.yaml` binds that folder at `/cache`
instead. A relative path resolves from the directory where `make` runs. Nothing
sweeps old artifacts out of the cache. `make clean` removes the named volume, and
the next build fills it again. It removes a `RAICHO_CACHE_DIRECTORY` folder only
when the repository ignores it, as other ignored output. Delete any other folder
yourself to reset it. Other temporary output lives on each
container's own `/tmp` and disappears with it. The service does not mount the Docker socket or start
application services, so Make inside the container never launches nested
containers.

### Cargo cache permission errors

- **Symptom.** A target stops with `FAIL: Cargo cache directory /cache/cargo is
not writable by UID ...`, or Cargo reports a permission error on a file under
  `/cache/cargo/registry/cache/`, or under `/cache/coverage-target` in
  `make coverage` or `make check-patch-coverage`.
- **Cause.** The Compose project name is fixed at `raicho-tools`, so the main
  checkout and every worktree share the one `raicho-tools_cache` volume. Make runs
  the tools as the caller's UID and GID. After a run under another UID, the cache
  belongs to that UID and later callers cannot add downloads or build output.
- **Check.** Print the owners without changing anything:

  ```bash
  docker run --rm --network none --user 0:0 -v raicho-tools_cache:/cache:ro --entrypoint stat raicho-tools:local -c '%u:%g %n' /cache/cargo /cache/target /cache/coverage-target
  ```

- **Workaround.** Set `RAICHO_CACHE_DIRECTORY` to a private folder, for example
  `RAICHO_CACHE_DIRECTORY=/tmp/raicho-cache make lint`. The first run compiles
  from cold.
- **Repair.** Give the cache back to the caller and keep it warm:

  ```bash
  docker run --rm --network none --user 0:0 -v raicho-tools_cache:/cache --entrypoint chown raicho-tools:local -R "$(id -u):$(id -g)" /cache/cargo /cache/target /cache/coverage-target
  ```

  When `RAICHO_CACHE_DIRECTORY` is set, the cache is that folder instead.
  Export it in this shell first, then repair only its Cargo and coverage folders:

  ```bash
  docker run --rm --network none --user 0:0 --mount type=bind,source="$(realpath "$RAICHO_CACHE_DIRECTORY")",target=/cache --entrypoint sh raicho-tools:local -c 'mkdir -p /cache/coverage-target && chown -R "$1" /cache/cargo /cache/target /cache/coverage-target' sh "$(id -u):$(id -g)"
  ```

  `chown` and `stat` report a folder that does not exist yet, such as
  `/cache/coverage-target` before the first `make coverage` or
  `make check-patch-coverage`, and exit with status 1. They still handle the other folders.
  The repair for `RAICHO_CACHE_DIRECTORY` creates `/cache/coverage-target` first.

  Removing the volume with `docker volume rm raicho-tools_cache` also works, and
  the next build fills it from cold. `make clean` removes it too, along with the
  other output it lists below.

### Configuration changed in another worktree

- **Symptom.** A target stops with `FAIL: eslint.config.mjs changed`, the
  same message for `package.json`, `package-lock.json`, or `.npmrc`, or
  `FAIL: Python tool dependencies changed`, although this checkout did not
  change that file.
- **Cause.** Every checkout builds the same `raicho-tools:local` image, and
  another worktree rebuilt it from different files. Other image inputs, such
  as tool pins, can change the same way without a failure, so a run can use
  another checkout's tooling, as the
  [right checkout](../contributing/workflow.md#implement-and-verify) rule
  warns.
- **Fix.** Run the target again, which rebuilds the image from this checkout.
  Avoid running `make` targets that use the tooling container in two worktrees
  with different tooling inputs at the same time.

## Checks and formatting

```bash
make lint test-python test-tooling
make format
```

`lint-repo` runs the repository guards, including file, directory, skill, and
database naming. `format-check` checks the selected source and configuration
formatting without edits, and `typecheck` runs the TypeScript compiler with no
emitted output. `test-tooling` runs disposable passing and failing Bash, Python,
JavaScript, Rust, TypeScript, SQL, Markdown, spelling, and workflow fixtures that exercise the runners. `lint-sql` checks owned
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

`lint-workflows` runs actionlint and then zizmor over `.github/workflows/`, and
zizmor also over `.github/dependabot.yml`.
actionlint checks workflow syntax, expressions, and step references, and runs
ShellCheck on `run:` scripts. zizmor runs its offline security audits. Both
fail the target on any finding.

The guards in `automation/repository/` are Python module entry points. Their
optional repository-root argument defaults to the repository containing the
script. Explicit roots are normalized to absolute paths from the caller's
working directory. PR guards resolve a relative `GITHUB_EVENT_PATH` against
that repository root. The Make targets remain the normal interface.
See [automation placement](project-structure.md#automation) for the module layout
and invocation convention.

`TEST` narrows a test run. For `test-python` it holds space-separated `unittest`
names, such as `make test-python TEST=automation.tooling.tests.help_tests`, and
replaces discovery. For `test-server` it is the filter passed to `cargo test`, as
in `make test-server TEST=heartbeat`. A filter that matches no test fails. Other
suites ignore it, and tests never see it.

`test-python` runs one `unittest` discovery of `*_tests.py` from the repository
root, then runs the discovered modules across a pool of forked workers, as
`automation/build/python_suite.py` schedules them. A module can follow another
in the same worker, so a test must not depend on another module's side effects
or on their absence. Discovery enters only Python
packages, so every directory on a test's import path needs an `__init__.py`. The suites cover repository policy including
changelog guards, quality discovery, extension and mail probe packaging, mail
probe fixtures, releases, the operational credential wrapper, the Thunderbird
runtime, protocol generation, and acceptance-driver support.

Rust compilation is checked by Clippy under `lint`. A Rust source outside every
Cargo manifest, a workspace without `Cargo.lock`, or a TypeScript source outside
every `tsconfig` project fails the run. Fixtures in `test-tooling` prove runner
behavior, not application correctness.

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
automatic fixes.

### Checks with standing approval

`make lint-repo` and `make test-python` keep standing approval during
implementation under [workflow](../contributing/workflow.md#implement-and-verify).
They read the checkout without changing it. On the host both first rebuild the
shared `raicho-tools:local` tooling image, which other checkouts and worktrees of
this repository also use. A plain commit
request does not authorize checks, formatting, or hooks.

## Dependency audit

```bash
make audit
```

`AUDIT_REPORT=<path inside the tooling container>` writes OSV-Scanner's JSON
report there instead of printing the table. The scheduled audit uses
`/cache/osv-report.json`, which lands in `RAICHO_CACHE_DIRECTORY` when that is
set.

The [dependency audit decision](../decisions/20261102-dependency-audit.md)
records what `audit` scans and its network access. The
[scheduled audit](ci-cd.md#scheduled-audit) runs the same command weekly, and
its [decision](../decisions/20261205-scheduled-dependency-audit.md) records why
pull requests do not run it.

## Pull request checks

The `lint-pr` target runs the PR policy guard. GitHub supplies `GITHUB_EVENT_PATH`.
For local use, provide `PR_BASE_SHA` and `PR_HEAD_SHA` as full commit hashes,
`PR_DESCRIPTION` as text, and `PR_LABELS` as a comma-separated list of label names.
`PR_HEAD_REF` names the branch whose changelog file the guard expects. Without
it the guard uses the current branch, and a detached `HEAD` fails.
The base and head commits must already exist locally. References are checked in
those commits, so a new uncommitted ADR cannot satisfy a check against `HEAD`.
No network fetch occurs. This example uses an existing committed decision:

```bash
PR_BASE_SHA="$(git rev-parse origin/main)" \
PR_HEAD_SHA="$(git rev-parse HEAD)" \
PR_DESCRIPTION="Decision: docs/decisions/20261130-adopt-shared-workflow.md" \
PR_LABELS="" \
PR_HEAD_REF="$(git branch --show-current)" \
make lint-pr
```

Without a local base, the guard conservatively requires a design or decision,
and it skips the size count. With a base, a branch above the size limit, or one
that changes a `.gitattributes` file or `protocol/generator/outputs.py`, fails unless `PR_LABELS` holds `large-pull-request` and the
description has a `Size:` line with a reason.
A `design` label needs both commits to prove that only planning docs and the
changelog file changed.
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
- **Reviewers.** CodeRabbit's verdict and the commit it covers. That is the
  latest `APPROVED` or `CHANGES_REQUESTED` review of any commit. When it is
  missing or covers another commit, a `COMMENTED` review of the head with a
  body takes its place when one exists. A Kilo line follows it. Kilo no longer
  reviews this repository, so ignore that line, as the
  [review bots decision](../decisions/20261208-review-bots.md) says.

Two more read-only host targets, run through `automation/repository/pr_wait.py`,
wait for CI and CodeRabbit. They need the same `gh` and `python3`, and
poll once a minute. Each prints exactly one result line on stdout. On an error
it prints a `FAIL:` line on stderr and exits nonzero, and Make adds its own
error line after that, so act on the line that starts with the result's name or
`FAIL:` rather than on the last line. The CI wait lives in `pr_wait_ci.py`.

- **CI.** `make pr-wait-ci PR=<number> HEAD_SHA=<full commit hash>` polls at
  most 90 times until the latest `Repository checks` and `Pull request guards`
  pull request runs of the head branch and repository on that commit are
  complete. It drops a run that names only other pull requests, but GitHub
  lists every open pull request of the head branch on each run, so two open
  pull requests from the same branch at the same commit cannot be told apart.
  It keys runs by workflow file, so a workflow that fails to parse is
  reported, also when GitHub records it only as a failed push run of the head
  branch for a workflow with no pull request run, and prints that file rather than the run name, which the pull
  request controls. With `AFTER=<UTC time>` it counts only runs created at or
  after that time. It prints `ci: passed`,
  `ci: failed <workflow file> <run id> <conclusion>` for the first failing
  workflow, `ci: moved <commit>` when the pull request head changed, or
  `ci: none` when not every workflow's latest run completed within 90 polls.
- **CodeRabbit.**
  `make pr-wait-coderabbit PR=<number> SINCE=<UTC timestamp> HEAD_SHA=<full commit hash>`,
  with a timestamp such as `2026-11-30T10:00:00Z`, polls at most 60 times for a
  verdict after `SINCE`. It counts only reviews of that commit, and a
  `COMMENTED` review only when it has a body. An `APPROVED` or
  `CHANGES_REQUESTED` review listed in the same poll wins over a `COMMENTED`
  one. It counts only replies that CodeRabbit created at or after `SINCE`.
  It prints
  `verdict: <review id> <STATE>`, `verdict: finished without a review`,
  `verdict: rate limited`, or `verdict: none`.

`make pr-wait-kilo` waits for Kilo, which no longer reviews this repository.
Kodus has no wait target, and
[merge preparation](../../.agents/skills/prepare-branch-merge/SKILL.md#kodus)
polls its check instead.

## Application tooling

```bash
make test
```

`test` runs every source suite and builds what each one needs. `build-server`,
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

Tooling defaults to no Rust debug symbols, which keeps the build cache small, and to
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
when set, as CI does, and refuses the `raicho` project and any project that already
has Docker resources without the acceptance marker. The runner accepts a project
that already carries the marker, so two runs started under the same explicit
name share one project, and the first to finish removes it from under the other.
[Connector acceptance](connector-acceptance.md) describes the connector,
credential, and browsing runners, and the
[compatibility matrix](mail-api-compatibility.md#running-the-experiment) the mail
runner. Each suite owns uniquely named resources, so the suites can also run
concurrently from separate shells or worktrees. A [clean](#clean) on the same
host removes them all, including runs still in progress.

## Clean

```bash
make clean
make mrproper
```

`clean` runs `automation/tooling/clean.bash` on the host. It checks no liveness
and acts on the whole host, not only this checkout, so each run needs its own
approval under the [cleanup rule](../contributing/workflow.md#implement-and-verify).
It removes:

- Files that the repository's own `.gitignore` files ignore, such as `target/`,
  `dist/`, `node_modules/`, and `__pycache__/`, except `.raicho/` and the root
  `.env` file. Files ignored
  only by global or `.git/info/exclude` rules stay.
- Containers, volumes, and networks of every marked acceptance project on this
  host, including one still running in another shell or worktree. Each
  runner marks its project with a `<project>_acceptance` volume labelled
  `raicho.acceptance=<project>`, and `make clean` removes only marked projects, so a
  deployment with a similar name is never touched. A runner refuses a project name
  that already has unmarked resources, and the deployment targets that start
  services refuse a marked project. A deployment that starts between a runner's
  check and its marker is not protected, as the
  [name guard decision](../decisions/20261130-refuse-unmarked-acceptance-projects.md) describes. The marker
  goes last, so a failed clean finds the project again. Images named
  `raicho-<suite>-<timestamp>-<number>` are removed too.
  CI jobs remove their own projects through
  [acceptance cleanup](ci-cd.md#acceptance-cleanup) instead.
- Every directory named `raicho-*.????????` under `TMPDIR` or `/tmp` that the
  caller owns, such as the acceptance state directories, including those of a
  run still in progress. Fixture files owned by root are removed through
  `raicho-tools:local`.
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

`benchmark` runs every Rust benchmark target with `cargo bench` and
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

The version workflow folds the changelog files into a version on `main`. The
rules are in [versioning](versioning.md). A dry run of the fold writes nothing:

```bash
python3 -B -m automation.release.fold
```

Authorization follows [workflow](../contributing/workflow.md). CI behavior is
documented in [CI](ci-cd.md), and runtime details in [runtime](runtime.md).
