# Continuous integration

[repository-checks.yml](../../.github/workflows/repository-checks.yml) runs on
pushes to `main` and when a PR is opened, synchronized, reopened, or marked ready
for review.
[pull-request-guards.yml](../../.github/workflows/pull-request-guards.yml) runs the
PR guard on the same PR events and again when the description or labels change or
the PR returns to draft, so those edits rerun only the guard. Both workflows use a read-only
token and do not retain checkout credentials. A newer run of either workflow for the
same pull request cancels its older one. A run for a push to `main` or of the
version workflow is never cancelled once it starts. The [scheduled audit](#scheduled-audit) runs
outside both.

## Jobs

- `changes`: reports whether a PR changes anything other than Markdown files. The
  jobs below `pr-guards` in this list need its answer. Pushes to `main` always count as code.
- `lint`: repository integrity, every Python unit suite, language linting,
  formatting checks, TypeScript type checking, and runner fixture tests on
  pushes and PRs, including designs. `make lint` also checks protocol generation drift
  and lints every workflow file, the version workflow included.
  It first validates every runtime and fixture Compose configuration.
- `pr-guards`, in `pull-request-guards.yml`: PR context checks, including the
  changelog file every pull request adds.
- `application-test`: the `test-server`, `test-web`, `test-extension`, `test-mailprobe`,
  and `test-protocol` suites. `lint` runs the Python suites, so this job leaves them out.
- `runtime-test`: builds all runtime images, then checks unattended startup, HTTP isolation, SQLite/profile persistence,
  administrative network isolation and listener closure, and application readiness
  while Thunderbird is stopped, in a disposable project.
- `connector-test`: `make acceptance-connector`.
  PRs set `RAICHO_IDLE_SECONDS=120`, so they observe two idle minutes. Pushes to
  `main` observe the full ten.
- `credentials-test`: `make acceptance-credentials`, then `make acceptance-browsing`.
  It runs beside `connector-test`, because both spend most of their time waiting
  for production heartbeat intervals.
  The [acceptance scope](connector-acceptance.md#scope) lists what each verifies.
- `compatibility-test`: `make acceptance-mail`.
- `coverage`: on PRs, `make check-patch-coverage` against the PR base. It
  fails when fewer than 90 percent of changed, measured lines are covered. On
  pushes to `main` it runs `make coverage` instead when no Cargo cache matches
  its exact key, and a later step saves that build for later PRs.

The acceptance jobs run `make acceptance-runtime`, `make acceptance-connector`,
`make acceptance-credentials`, `make acceptance-browsing`, and
`make acceptance-mail`, each under `setsid`.
There are no image publication or deployment jobs. Releases are a separate
workflow described below. Runtime tests
use no accounts and remove only their job-specific resources, as
[acceptance cleanup](#acceptance-cleanup) describes.

Language jobs build the same pinned tooling image used locally. Runtime jobs
build the application images and use that tooling image for the smoke driver.
Compatibility runners also use it for Python mock services, fixture unit tests,
and the mail test extension build. Thunderbird and GreenMail retain their own
runtime images. Sources remain read-only, with separate cache/temp storage. No
formatter writes or lint fixes run in CI. Jobs run on GitHub-hosted
`ubuntu-24.04` runners, which provide Docker Engine with Compose and Buildx, Git,
GNU Make, Bash, `flock`, `setsid`, `timeout`, and the GitHub CLI. The version
workflow and the PR guard install Python 3.13 with `actions/setup-python`, and
the scheduled audit runs its standard-library report script on the runner's
`python3`.
Other language tools come from the image. Every job starts on a fresh machine,
so no image, volume, or Cargo artifact survives on the runner between jobs. Jobs
keep bind-mounted files in the runner's temporary directory. Exact
commands and pins are in [build, test, and generate](build-test-generate.md) and
[linting and formatting](../coding/linting-and-formatting.md).

Rust, TypeScript, and SQL checks cover the application sources. SQL linting and
format checks run in the existing `lint` job through the aggregate Make targets,
including SQL failure/formatting fixtures under `test-tooling`. They require no
database service and run even when application jobs are skipped.
Disposable runner
fixtures still verify discovery and failure behavior independently. Missing
project configuration fails rather than silently skipping application checks.
Automated checks do not claim visual verification of the administrative desktop.
Extension packaging and fixture regressions also run in `lint` through `test-python`.
The Rust workspace and extension application tests exercise the same
[connector contract fixtures](connector-contract.md). Source tests also exercise
authentication, session replacement, heartbeat timeouts, extension retries, and
diagnostics.
Rust credential persistence and CLI tests run in `application-test`. Python
automation suites, extension packaging, XPI inspection, mail probe fixture
regressions, secret-file/wrapper verification, Thunderbird process supervision and
generated-policy tests, and protocol generation regressions run through
`test-python`, from component-local `tests/` directories.
The [credential](connector-acceptance.md#credential-persistence),
[production connector](connector-acceptance.md#production-connector), and
[mail compatibility](mail-api-compatibility.md#running-the-experiment) runners use
the same commands locally and in their dedicated jobs. Each owns its disposable
project and traps exit, including failures, to remove its resources. A cancelled
job never reaches those traps, so its final step removes them instead.
The connector job allows 60 minutes, and credentials and compatibility allow 45 minutes, for cold
builds and runtime checks.
The [compatibility matrix](mail-api-compatibility.md#running-the-experiment) lists
the mail checks that stay manual. See [acceptance evidence](connector-acceptance.md)
for scope and limits.

## Failure triage

- **Compare signatures.** Compare a failure's test names and messages with
  recent runs on `main`, not its failure count. Different images or rerun modes
  make counts incomparable. A matching failure on `main` is evidence that the
  failure predates the branch, not proof of a flake. Investigate it before
  calling it a flake, because a branch can also make an existing failure worse.
- **Timeouts.** A job that ran until its `timeout-minutes` cap is hung, not slow.
- **Main-only workflows.** The [version workflow](#releases) and the
  [scheduled audit](#scheduled-audit) never run on pull requests, and the
  audit writes issues only on `main`, so a green pull request proves only that
  `make lint-workflows` and the workflow unit tests accept them statically.
  Reproduce their runtime behavior locally before merging.
  `automation/release/tests/push_tests.py` runs the fold, the commit, the
  bundle, and the push step's shell against a local bare repository, and
  `workflow_tests.py` checks the job structure. Token permissions, branch
  protection, the `release` environment, and the real credentials stay
  untested. The audit's issue writes rely on the unit tests of
  `automation/repository/audit_report.py`.

## Acceptance cleanup

A cancelled or timed-out job signals only the entry shell of the running step,
so an acceptance runner's own exit trap may never run. Each acceptance step runs
its Make target under `setsid`. Before creating any Docker resource, every
runner appends its process group and that group leader's start time, its own
process ID and start time, its Compose project, and any state directory to the
file named by `RAICHO_ACCEPTANCE_RECORD`, which the jobs keep in the runner's
temporary directory. Local runs set no record. A runner refuses a project that
already has containers, volumes, or networks without the acceptance marker, so
it does not record or mark a deployment that already exists. The
[name guard decision](../decisions/20261130-refuse-unmarked-acceptance-projects.md) describes the race that remains.

The last step of each acceptance job runs
[remove_recorded_projects.bash](../../automation/acceptance/remove_recorded_projects.bash)
with `if: always()`. For each entry it kills the recorded process group only
while its leader or runner still runs in that group with its recorded start
time, then removes the containers, volumes, and networks with the project's
Compose label, the images named after the project, and the state directory.
Once the containers, volumes, networks, and images are gone, it removes the
project's acceptance marker.
Containers, volumes, and networks that runners create outside Compose carry the
same label. The step refuses entries outside the disposable project and state
directory patterns and fails when anything remains. Locally, `make clean`
removes every project on the host that carries the acceptance marker, including
one still running, as [clean](build-test-generate.md#clean) describes. The [cancel cleanup
decision](../decisions/20261130-acceptance-cleanup-after-cancel.md) explains the
design.

## Caching

The [runtime stack decision](../decisions/20261130-foundation-runtime-stack.md#ci)
records why CI caches as it does, and the
[main-only cache decision](../decisions/20261201-main-only-ci-cache-writes.md)
why only pushes to `main` save.

Every image-building job creates a BuildKit container builder with
`docker/setup-buildx-action` and makes it the default. `docker/bake-action` then
builds the tooling image, and in the acceptance jobs the application images, with
the GitHub Actions cache as layer source. Each image has its own
cache scope, `tooling`, `raicho`, `gateway`, or `thunderbird`, because an export
replaces whatever its scope held. Every image-building job reads `tooling`.
`compatibility-test` also reads `thunderbird`, and the other acceptance jobs read
all three application scopes. Only pushes to
`main` export layers, from one job per scope: `lint` writes `tooling`, and
`runtime-test` writes the application scopes. On other events each
`cache-to` line of the bake `set` input renders as an empty line, which the
bake action skips, so check that behavior when updating `docker/bake-action`.
The later Compose and `docker build` commands run unchanged against the same
builder, so they reuse its warm layers. The builder loads every image into
Docker's image store.

`lint`, `application-test`, and `coverage` restore a Cargo cache with
`actions/cache/restore`, keyed by job, `Cargo.lock`, and `rust-toolchain.toml`, into
`raicho-cache` under the runner's temporary directory. Their Make steps set
`RAICHO_CACHE_DIRECTORY` to that folder, so Make binds it at `/cache` through
`automation/tooling/compose.cache.yaml`. The scheduled audit binds the same
folder to receive its JSON report. The other jobs use the named volume. CI
turns off incremental compilation. Every job that restores a Cargo cache also runs
on pushes to `main`, and only there does `actions/cache/save` store the folder,
when no cache matched its exact key. `coverage` builds on `main` only then.

GitHub keeps about 10 GB of caches per repository, shared by the Cargo caches and
the image layers, and evicts the least recently used, so a run after eviction
rebuilds cold, and the next push to `main` saves again. Pull requests save nothing, so a pull request
that changes a Dockerfile or a lockfile rebuilds those layers on every push, and
one that changes `Cargo.lock` starts its Cargo jobs from the older cache of `main`.

## Scheduled audit

[dependency-audit.yml](../../.github/workflows/dependency-audit.yml) runs
`make audit` every Monday at 06:23 UTC and on manual dispatch, never on pull
requests or pushes.

- **Jobs.** `audit` runs `make audit AUDIT_REPORT=/cache/osv-report.json` and
  classifies the JSON report with `automation.repository.audit_report` as passed,
  advisories, or error. `report` then records the result in issues, on `main` only.
- **Permissions.** The token reads repository contents only, checkout keeps no
  credentials, and the workflow uses no repository secrets. Only `report` also has
  `issues: write`. Findings reach it as job outputs through environment
  variables, never inside a `run:` script.
- **Cache.** It reads the `tooling` scope and saves nothing, so `lint` stays the
  only writer of that scope.
- **Issues.** Both kinds carry the `dependency-audit` label and are assigned to
  the repository owner. The workflow edits only open issues that it opened
  itself, found by label, author, and title.
  - "Dependency audit found advisories" lists up to 100 advisories with their
    lockfile, ecosystem, package, version, advisory ID, severity, and fixed
    versions. The
    run log lists all of them. Later runs replace the
    table and comment while the advisories stand, and a passing run closes it.
  - "Dependency audit could not run" means no report came out, because of an
    image build, the OSV API, or the timeout. It leaves the advisory issue
    alone, and the next run that produces a report closes it.
- **Failures.** The run also fails on advisories or an error, so the Actions
  tab shows the same result. The fix is a dependency update in its own pull
  request. There is no ignore list, so an advisory without a fixed release
  keeps the issue open until a separate change decides how to handle it.
- **Inactivity.** GitHub disables the schedule after 60 days without repository
  activity. Re-enable it in the Actions tab.
- **Delays.** GitHub can start a scheduled run hours after its cron time. A
  missing Monday morning run is not a failure until the day has passed.

The [scheduled audit decision](../decisions/20261205-scheduled-dependency-audit.md)
records the choices.

## Repository integrity

`make lint-repo` runs these guards, from modules in `automation/repository/`
unless named otherwise:

- **AGENTS references.** `AGENTS.md` must `@`-load the working agreement,
  workflow, key conventions, coding principles, and architecture documents.
  Every Markdown path with a directory part that it cites in a code span must
  be a regular file. A bare filename, such as `SKILL.md`, is not checked.
- **Names.** Directory names, documentation and source filenames, and database
  schema names. Dated plans must be directly in `docs/planning/active/` or
  `docs/planning/done/`, and dated decision records directly in
  `docs/decisions/`.
- **Skill metadata.** Each skill in `.agents/skills/` is a directory holding
  only `SKILL.md`, whose front matter names the directory and has a description.
- **Markdown links.** Every relative link resolves to a file or a directory in
  the repository, every image to a file, and every `#anchor` on a Markdown
  target to a heading. The [guard description](../coding/linting-and-formatting.md#scope-and-enforcement)
  lists the files it skips.
- **Decision record headers.** Each dated record has Status, Date, and Deciders
  lines, its Date equals the filename date prefix, its Status uses the template
  vocabulary, and every record it names after `amended by` or `superseded by`
  exists.
- **Product version.** `automation.release.version` checks the version in
  `VERSION`, and that the Cargo workspace version and the extension manifests
  share it.

The naming guards cover tracked and untracked non-ignored documentation,
including tracked paths missing from the worktree. The link guard reads only
the files present in the worktree. A missing cited instruction
file or malformed configuration fails the job. `make test-python` runs the
guards' policy tests, including changelog guard regressions, with every other
Python unit suite described in the
[command reference](build-test-generate.md#checks-and-formatting). These guards,
including the [naming guards](../coding/linting-and-formatting.md#scope-and-enforcement),
run in the `lint` job and are not bypassed by skip labels. The
[documentation review decision](../decisions/20261130-documentation-review-fixes.md)
records why links and decision record headers are guarded.

## PR context guards

The guard reads PR metadata from GitHub's event JSON as data. It uses explicit
base/head commit hashes, not the synthetic merge commit at `GITHUB_SHA`.
A full checkout supplies those objects, including fork history. The job runs
`python3 -B -m automation.repository.check_pr` with the runner's Python 3.13, because
the guard needs only Python, Git, and the hashed markdown-it-py wheels from
`automation/tooling/requirements.txt`, and a tooling image build would dominate
its runtime. `make lint-pr` runs the same module in the tooling image. Body, labels, and commit IDs are parsed as data and
never interpolated into shell commands. The changed-path comparison for the
guards' path checks uses `base...head`, disables rename detection to inspect
both sides of moves, and includes deletions. Missing or invalid context fails closed.

The description must contain exactly one standalone `Design:` or `Decision:`
line when a reference is required. The guard reads the description with
markdown-it-py and counts only lines of top-level paragraphs, after it removes
inline HTML comments. Lines in code blocks, HTML comments, list items, and
block quotes do not count.

- `Design: docs/planning/active/YYYYMMDD-slug.md` must name a regular Markdown
  file already present at the base commit. A `done/` path is also valid when that
  path already exists at the base. This verifies prior presence, not human approval.
- `Decision: docs/decisions/YYYYMMDD-slug.md` must name a regular Markdown file
  at the PR head commit. It may be introduced in the same PR.

A design PR changes at least one dated Markdown file directly in
`docs/planning/active/`, only such files, and adds its changelog file. All
changed paths must meet that rule. A local run with
no comparison base cannot claim this exemption.

For other PRs, a reference is unnecessary when every changed path is a
regular file whose name ends in `.md`. A symlink, script, or non-Markdown
path is not exempt.

A Dependabot pull request needs no reference and skips the word limit below
when the event's `pull_request.user.login` is `dependabot[bot]` and every
changed path is a dependency file: `Cargo.toml`, `Cargo.lock`, `package.json`,
`package-lock.json`, `automation/tooling/requirements.txt`, a `Dockerfile`, or
a `.yml` or `.yaml` file in `.github/workflows/`. The guard prints the
[Dependabot decision](../decisions/20261205-dependabot-version-updates.md) as its
reference. The changelog and size checks still apply. A local run has no event,
so it cannot claim this exemption.

Every pull request adds one changelog file, or carries `skip-changelog`, as
[versioning](versioning.md#changelog-files) describes. Dependabot version
updates carry the label through `labels:` in `dependabot.yml`. Without a
comparison base the local guard skips that check and says so.

The description may hold at most 400 words, counted from markdown-it-py's
CommonMark parse. HTML comments do not count, and neither does a top-level
`## Checklist` section, up to the next top-level level-one or level-two
heading. Link destinations, HTML tags, and tokens without a letter,
digit, or underscore, such as bullet markers, do not count either. Link text,
image alt text, and code do. The [word budget](../contributing/git-and-pull-requests.md#pull-requests)
asks for about 300.

The diff may change at most 1,500 lines, counted as added plus deleted lines
from `git diff --numstat` between the merge base and the head. Binary files,
`Cargo.lock`, `package-lock.json`, `automation/tooling/requirements.txt`, the
protocol generator's outputs, and pure moves, described below, do not count.
The generator's outputs are the files that `protocol/generator/outputs.py`
names as generated in its output folders. A larger pull request needs the
`large-pull-request` label and a standalone `Size:` line with a reason, read
like the `Design:` line. So does a change to any `.gitattributes` file,
because an attribute such as `-diff` makes Git count a file as binary, and a
change to `protocol/generator/outputs.py`, whose rule names the skipped
generated files. The guard notes a count above the 600 line target without
failing.

Only exact renames count as moves. A pure move counts nothing unless the pull
request re-creates the old path, and a moved and edited file counts as deleted
and added. A copy counts as added. The
[size rule](../contributing/git-and-pull-requests.md#pull-request-size)
explains the numbers, and the
[pull request size decision](../decisions/20261201-pull-request-size.md) and
the [exact renames decision](../decisions/20261206-exact-renames-in-size-count.md)
record them. Without a comparison base the local guard skips the count.

## Automated review

CodeRabbit and Kodus review pull requests outside CI, as the
[review bots decision](../decisions/20261208-review-bots.md) records. `.coderabbit.yaml` turns on
CodeRabbit approvals (`reviews.auto_approvals.enabled`,
which replaces the deprecated `request_changes_workflow`). CodeRabbit then
requests changes for blocking findings and approves once it has reviewed the
latest commit, its threads are resolved, and its checks pass. A top-level `@coderabbitai approve` comment also
approves, including from the pull request author. `prepare-branch-merge` posts
it only on the maintainer's explicit go, which it asks for at its
[stop triggers](../../.agents/skills/prepare-branch-merge/SKILL.md#stop-triggers).
Either approval satisfies the
one approving review that `main` requires. `main` dismisses an approval when a
push changes the pull request's diff, so that approval always covers the changes
being merged. The
[dependency update runbook](../operations/dependency-updates.md) covers the
review of Dependabot pull requests.
CodeRabbit's Ruff is off because
CodeRabbit runs a newer Ruff than the `required-version` pin in `pyproject.toml`
allows, so it fails without results. The `lint` job runs Ruff at the pinned
version. Its other checks keep their defaults.

CodeRabbit's included allowance belongs to the account, so every pull request
draws on it. CodeRabbit sets an hourly number of included reviews from the
past seven days of attempts, and each review body names it and how many
remain. CodeRabbit skips pull
requests that bots open, such as Dependabot's.

Kodus (`kody-ai[bot]`) reviews only on a top-level `@kody start-review`
comment. Each review runs as a `Kody Code Review` check, and the check's
summary is the only place that gives the reason for a skipped review. Its
ignore list and its "Kody rules" live in Kodus's settings, not in this
repository. [Merge preparation](../../.agents/skills/prepare-branch-merge/SKILL.md#kodus)
covers when to request it and when its approval covers a pull request.

CodeRabbit does not edit the description unless it holds a
`@coderabbitai summary` placeholder. `reviews.high_level_summary` stays on, and
`reviews.high_level_summary_in_walkthrough` puts the summary in the walkthrough
comment instead. A description edit fires the guard's `edited` trigger, and a
bot's rewrite can drop the `Decision:` line, so the template leaves the
placeholder out. The
[shared workflow decision](../decisions/20261130-adopt-shared-workflow.md#pull-requests) records this.

### Actions policy

A repository Actions policy, "CI restrict" (Settings → Actions → Policies),
lets only the listed actors start workflows: the owner, `dependabot[bot]`, and
two GitHub App installations added for the review bots. A run that any other actor starts
ends in `startup_failure` before any job starts, and its run page says "Actor
is not allowed to trigger Actions workflows". The API shows no annotation for
it. A new bot that edits descriptions or pushes needs an entry in the policy.
A pull request whose runs failed this way keeps them after the policy changes.
Closing and reopening it starts both workflows again on the same head.

## Labels

| Label                 | Effect                                                                                             |
| --------------------- | -------------------------------------------------------------------------------------------------- |
| `design`              | Validates planning-only changes and exempts the reference check.                                   |
| `skip-design-check`   | Bypasses the design-link requirement. Does not bypass planning-only enforcement on a `design` PR.  |
| `skip-test`           | Skips application, runtime, connector, credentials, compatibility, and coverage jobs.              |
| `skip-coverage-check` | Skips only the coverage job.                                                                       |
| `skip-changelog`      | Replaces the changelog file with a repair or nothing. Does not skip design, build, or test checks. |
| `large-pull-request`  | Allows a diff above 1,500 lines or a change to what it counts, with a `Size:` line and a reason.   |

## Skipped jobs

- A draft PR runs `changes`, `lint`, `pr-guards`, and `application-test`. It skips the
  four acceptance jobs and `coverage`. Marking the PR ready for review starts a full run.
- A PR that changes only files whose names end in `.md` runs `changes`, `lint`, and
  `pr-guards`. This matches the guard's documentation exemption.
- Pushes to `main` run every job, so a merged change is always fully checked.

Label changes and a change of the PR's base branch rerun only the guard. A label that
skips or restores other jobs takes effect on the next push. After a retarget, the
other checks run against the new base when a commit is pushed or the PR is closed and
reopened. Re-running an earlier run reuses its original merge commit.

The `design` label also skips all five application jobs and the coverage job. Each
test job builds its own prerequisites. The labels
do not bypass language linting, guard regression tests, or runner fixtures.

Repository integrity checks never skip because of a label. Every label in the
table exists on GitHub. Branch protection on `main`, a repository setting rather
than a workflow file, requires one approving review, resolved conversations, and
every job of both workflows as a status check: `changes`, `lint`,
`application-test`, `coverage`, `runtime-test`, `connector-test`,
`credentials-test`, `compatibility-test`, and `pr-guards`. A job that a label or
a Markdown-only change skips counts as passed. A draft cannot merge, and
marking it ready runs the jobs it skipped. PRs can change their own
workflow files, so this is a contributor workflow check rather than a
tamper-proof governance boundary. Admins are not enforced, so the release
commit that the version workflow pushes with the owner's token passes these
rules without a review.

Future image-publication checks belong to the
[foundation plan](../planning/active/20261017-thunderbird-first-foundation.md#future-ci-jobs)
and are not part of the current workflow.

## Releases

[version.yml](../../.github/workflows/version.yml) runs on every push to `main`
and by hand. It turns the waiting changelog files into one version, as
[versioning](versioning.md#releases) describes, in four jobs:

- **Fold.** Checks out the tip of `main`, installs the hashed markdown-it-py
  wheels, runs `automation.release.fold --write`, and has
  `automation.release.commit_and_tag` commit the release files and tag the
  commit. That module refuses a tag that is not `v` followed by a product
  version before it changes anything, so the tag can never act as a Git option
  or refspec. It hands the commit and the tag on as a Git bundle artifact. It holds
  no secret.
- **Push.** The only job in the `release` environment and the only one that
  receives `RELEASE_TOKEN`. It downloads the bundle and runs inline shell only:
  it refuses a tag that is not a version or does not name the release commit, a
  commit without exactly one parent, a `VERSION` other than the tag or other
  than the version the fold picks (`main`'s own version while `main` holds no
  released tag, and otherwise the bump of the highest kind among the deleted
  files), removed `CHANGELOG.md` lines, deleted files
  other than top-level changelog files, deletions without new `CHANGELOG.md`
  lines, any other file, and a `Cargo.toml`, `Cargo.lock`, or extension
  manifest that differs from `main`'s with only the new version written in, the
  way the fold writes it. So no dependency version can move and no versioned
  file can keep the old version. It also refuses a new section whose bullet
  lines differ from those of the deleted files on `main`, so a release cannot
  drop, change, or add an entry. That comparison ignores line endings, trailing
  blanks, the pull request number the fold appends, blank lines, and headings,
  so it does not check which kind heading holds a bullet, which number it
  carries, or the order of bullets. When `main` moved after the fold or
  during the push, it pushes nothing and succeeds, because the run for the
  newer push folds the same files, unless a manual run from another branch
  replaced that run, as the concurrency paragraph below describes. Otherwise it
  pushes `main` with a lease and
  the tag atomically, with hooks and global and system Git configuration turned
  off. It also refuses a release commit or tag that `raicho-release` did not
  make, and a file mode change.
- **Notes.** Runs after the other two unless the run was cancelled, with a
  read-only token. It lists the existing releases once and stops when that
  listing fails, so a tag counts as unreleased only when a successful listing
  lacks it.
  For every version tag that `main` contains and that has no GitHub release, it extracts that version's section from `CHANGELOG.md` on
  `main`, which also holds the sections of past tags on older merges, and hands the notes on as an artifact. A later run therefore repairs an
  earlier one. A tag whose section is missing from `CHANGELOG.md` on `main`
  stays unreleased until a pull request restores that section.
- **Publish.** The only job with `contents: write`. It runs when the notes
  upload succeeded, runs no repository code, skips releases that exist, and
  creates the missing ones from the notes, oldest version first, only for tags
  that `main` contains. An older version never takes Latest from a newer
  release. A tag without notes or a failed release fails the run without
  holding back the others.

One concurrency group never cancels a running run. A newer push can replace a
run that is still waiting, which loses nothing, because each run checks out the
current tip of `main` and folds every file there. A manual run from another
branch can replace it too, but skips the fold, so the files wait for the next
push to `main` or a manual run on `main`. The push with the owner's
token starts the workflow again. That run's fold finds no files, unless a pull
request merged in between brought new ones, which it then releases as the next
version. Its notes and publish jobs repair any missing release. The [release token procedure](../operations/release-token.md)
describes the token. The
[changelog files decision](../decisions/20261206-changelog-files.md) records
the trade-offs. Nothing builds or publishes images.

This workflow does not run on pull requests, so no pull request run proves it.
`automation/release/tests/push_tests.py` runs the fold, the commit, the bundle,
and the push step's shell against a local bare repository, and
`workflow_tests.py` checks the job structure.

See [GitHub events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)
and [delivery workflow](../contributing/workflow.md) for context.
