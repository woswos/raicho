# Changelog files and a version per merge

## Goal

Replace the description-based changelog and the idle release cut with
per-branch changelog files and a version bump on every merge to `main`.

- **Entries.** Every pull request adds exactly one
  `changelog/<stem>.<kind>.md` file, named after its branch as
  [the name rule](#changelog-files) describes. The kind is `patch`, `minor`, or
  `major`. The file holds one or more bullets. A pull request without that file
  fails CI unless it carries the `skip-changelog` label.
- **Versions.** A workflow that runs only on `main` folds the files into
  `CHANGELOG.md`, bumps a new root `VERSION` file by the highest kind, tags
  `vX.Y.Z`, and publishes a GitHub release.
- **No Unreleased.** `CHANGELOG.md` holds only dated versions. Entries waiting
  for a version live in `changelog/` and nowhere else.

Done means the first fold on `main` has released `0.1.0` from the migrated
entries, a later merge with a `.patch.md` file has released `0.1.1`, and the
three old release workflows and the description reader are gone. The plan
moves to `done/` with stage 3, before those two releases exist, so the pull
request after them adds a dated evidence section to the finished plan with the
results of validation 9 and 10.

## Approach

The maintainer answered the design questions on 2026-12-05. Every answer
below is a decision, not an open choice.

### Changelog files

- **Name.** `changelog/<stem>.<kind>.md`. The stem is the pull request's head
  branch with every `/` replaced by `-`, so `claude/foo` becomes
  `claude-foo.minor.md`. The kind is read from the right, so dots in a branch
  name do not matter.
- **Allowed stems.** ASCII letters, digits, `.`, `_`, and `-` after the
  replacement, at most 100 bytes. Git allows a few other characters in branch
  names, such as `<`, `|`, `"`, and `!`, that are unsafe in file names on some
  systems. The guard asks for a branch rename in that case.
- **Collisions.** `claude/foo` and `claude-foo` map to the same stem, and so
  does a branch name reused before its earlier file was folded. The guard then
  sees a modified file instead of an added one, and its error says that an
  unfolded file with that name exists and asks for a branch rename.
- **Content.** Keep a Changelog kind headings (`### Added`, `### Changed`,
  `### Deprecated`, `### Removed`, `### Fixed`, `### Security`) with bullets
  at the left margin. Text a bullet holds, such as a nested list or a fenced
  example, is fine.
- **Rejected content.** A kind section that holds anything but bullets fails,
  as `sections.py` already rules for `[Unreleased]`. These rules are new:
  - Text before the first heading, any other heading, a `TODO:` bullet, and a
    file without any bullet fail. Today `sections.py` passes the first two
    through and `parse_description_entries` drops `TODO:` bullets silently.
  - A bare `@name` outside a code span fails, because it would notify that
    account each time a release publishes the bullet.
  - A relative link or image fails. A path that resolves from `changelog/`
    breaks once the fold moves the bullet into the root `CHANGELOG.md`, and
    release notes cannot resolve relative paths at all. Absolute URLs are fine.
  - The error messages name the changelog file instead of `CHANGELOG.md` and
    `[Unreleased]`.
- **Regular files.** The guard and the fold accept only a regular file, as the
  existing `regular_file_at` helper decides (mode `100644` or `100755`). A
  symbolic link could otherwise pull another file's text into the release.
- **Bump.** The file name alone decides the bump. The headings inside do not.
  A `.major.md` file needs no further confirmation than review of the diff.
  While the version is `0.x`, a major file releases `1.0.0`.
- **Empty folder.** No placeholder keeps `changelog/`. The guard and the fold
  treat a missing folder as empty.
- **File name rule.** The stems keep the branch's case. `check_doc_naming.py`
  reads only `docs/`, so it needs no change, and
  `documentation-organisation.md` gains a note that `changelog/` names follow
  branches.

### The guard

`automation/repository/check_changelog.py` is rewritten. The list of shipping
paths and the description reader go away. The file reader lives in
`automation/release/` and the guard imports it, so both use one set of rules.

- **Label.** `skip-changelog` skips the requirement to add a file. A pull
  request with the label and an added changelog file fails, because the fold
  would still bump.
- **Exactly one file.** Without the label, the pull request adds exactly one
  path under `changelog/`, and that path is the expected name. On a mismatch
  the guard prints the expected path. Modifying or deleting another file under
  `changelog/` fails.
- **`VERSION` stays with the fold.** Without the label, a pull request that
  changes `VERSION` fails. Only the fold commit changes it.
- **Repairs.** A pull request with `skip-changelog` may modify or delete
  existing changelog files and change `VERSION`, and adds none. That is how a
  wrong pending entry, an invalid file on `main`, or a `VERSION` that no longer
  matches the highest tag gets fixed. The label still needs the maintainer's
  approval, unless the standing approval below covers the pull request.
- **Every base.** The guard applies to every base branch. The
  [stacked pull request procedure](../../contributing/git-and-pull-requests.md#stacked-pull-requests)
  retargets each layer to `main` before it merges, so every layer reaches the
  fold and carries its own file. Against a lower branch, the three-dot diff
  shows only that layer's file. The retarget fires `edited`, which reruns the
  guard. Right after the retarget the diff against `main` still holds the lower
  layer's file too, so the guard fails until the lower layer merges and the
  upper branch is rebuilt onto `main`. That failure is expected.
- **Branch name.** `pr_context.py` reads `pull_request.head.ref` from the
  event. For `make lint-pr` it reads `PR_HEAD_REF`, then the current branch,
  and fails on a detached head instead of expecting a file named `HEAD`.
  `automation/tooling/compose.yaml` forwards `PR_HEAD_REF` into the tooling
  container, and `CLEARED_ENVIRONMENT` in `automation/testing/guard_fixtures.py`
  clears it for the guard tests.
- **Added paths.** `pr_context.py` gains a changed-path reader with Git status,
  so the guard can tell an added file from a modified one.
- **Who adds the label.** A label that relaxes a guard needs the maintainer's
  approval under the [CI trigger rule](../../contributing/workflow.md#implement-and-verify).
  The maintainer gave standing approval for two cases: planning-only `design`
  pull requests and Markdown-only pull requests. `workflow.md` records it.
  Every other use asks first, and so does removing the label from a Dependabot
  pull request.
- **Dependabot.** The planned Dependabot configuration sets `skip-changelog` on
  every update. For a security-relevant update the maintainer removes the label
  and pushes a `.patch.md` file to its branch, after which Dependabot stops
  rebasing that pull request. The same plan exempts Dependabot from the
  reference and word-limit guards by author. That exemption does not touch
  this guard.

### The fold

The fold replaces `cut_release.py`. It reads only the repository. With
`--write` it changes files but does not commit. It is split by concern:

- `automation/release/changelog_files.py` reads and validates one changelog
  file. The guard imports it.
- `automation/release/merge_numbers.py` finds the pull request number for a
  file from `git log`. It takes over the subject patterns of `pull_requests.py`.
- `automation/release/fold.py` chooses the version, renders the new
  `CHANGELOG.md` section, writes the versioned files, and deletes the folded
  files.

How it behaves:

- **Input.** Every `changelog/*.{patch,minor,major}.md` on the checked-out
  commit, validated by `changelog_files.py`. Any other name in `changelog/`
  fails the fold. An invalid file that reaches `main` blocks every release until
  a repair pull request merges.
- **Tags.** Only tags that match the version pattern of `version.py` and whose
  commit is an ancestor of `main` count. Others, such as `vfoo`, are ignored.
- **Version.** When no such tag exists, the fold releases `VERSION` unchanged.
  That covers the first release, `0.1.0`. Otherwise `VERSION` must equal the
  highest tag, or the fold fails, and the highest kind among the files bumps it.
  The fold job fetches every tag before it decides.
- **Pull request numbers.** For each file, the most recent first-parent commit
  on `main` that added it gives the number through the subject patterns
  `Merge pull request #N` and `(#N)`. The most recent one matters when a branch
  name is reused after an earlier fold. The number goes at the end of each
  bullet's first paragraph, as the description reader places it today, so a
  nested list or a fenced example after it stays intact. A bullet whose first
  paragraph already ends in `(#N)` keeps its number, which the migrated entries
  need.
- **Output.** A new `## [X.Y.Z] - YYYY-MM-DD` section goes above the previous
  version. Entries of the same kind from several files merge under one
  heading. `VERSION`, `Cargo.toml`, `Cargo.lock`, and the manifests under
  `extension/` get the new version without a check of their old value, so a
  stale manifest or crate is repaired at the next fold. `version_lock.py`
  changes for that: it rewrites every workspace entry in `Cargo.lock` instead
  of raising on an entry whose version differs. The folded files are deleted.
- **Repeated headings.** Every version repeats kind headings such as
  `### Added`. Markdownlint's default MD024 rule rejects duplicate headings
  anywhere in a file, so stage 1 sets `"MD024": { "siblings_only": true }` in
  `.markdownlint-cli2.jsonc`.
- **Reused code.** `changelog.py` (parser and notes), `sections.py` (bullet
  validation and merging), `version.py`, `version_lock.py`, and
  `commit_and_tag.py` (commit and annotated tag).

### `VERSION`

- **Source of truth.** The new root `VERSION` file holds the declared version.
  `automation.release.version` checks that the Cargo workspace version and
  every manifest under `extension/` outside `tests/` match it. A hand edit to
  one of them fails the existing lint check.
- **Server.** The server keeps reporting `CARGO_PKG_VERSION`, which the check
  keeps equal to `VERSION`. The extension manifests need the number anyway.

### The workflow

A new `.github/workflows/version.yml` replaces `auto-release.yml`,
`major-release.yml`, and `release.yml`. It has three jobs.

- **Triggers.** `push` with `branches: [main]`, which no tag push matches, and
  `workflow_dispatch`. A run in a fork does nothing, because the jobs require
  `github.repository == 'woswos/raicho'`.
- **Fold job.** No secret. Checks out the current tip of `main`, not the event
  commit, with full history and tags and `persist-credentials: false`. It
  installs the hash-pinned `markdown-it-py` and `mdurl` wheels and runs the
  fold. When files were folded, `commit_and_tag.py` stages an explicit list of
  files (the versioned files, `CHANGELOG.md`, and the deleted changelog files),
  commits `chore(release): vX.Y.Z`, and tags it. The job hands the commit and
  the tag to the push job as a Git bundle artifact.
- **Push job.** The only job in the `release` environment and the only one that
  sees `RELEASE_TOKEN`. It runs no repository code and no action after its
  checkout. In inline shell it fetches `main` fresh, unbundles the commit and
  the tag, and checks that the commit's parent is the current tip of `main`,
  that it changes only the allowed files, and that the tag names it and matches
  the version pattern. Then it pushes `main` and the tag atomically. Git runs
  with `-c core.hooksPath=/dev/null`, `GIT_CONFIG_GLOBAL=/dev/null`, and
  `GIT_CONFIG_NOSYSTEM=1`, and the token reaches Git only through the
  environment-read credential helper that `commit_and_tag.py` uses today, now
  inline. A job starts with a fresh environment, so nothing the fold job wrote
  to `$GITHUB_ENV` reaches it.
- **Release job.** Runs after the push job unless the run was cancelled, also
  when an earlier job failed, so a failing fold never blocks a repair. It has
  `contents: write` on the default token and no secret. Its checkout of `main`
  uses `fetch-depth: 0` with tags and `persist-credentials: false`. For every
  tag that the fold would count, a step that holds the token runs
  `gh release view` and, when the release is missing,
  `gh release create --verify-tag` with that version's section of
  `git show <tag>:CHANGELOG.md`.
  A run that pushed but failed before its release is repaired by any later run,
  even after newer versions.
- **Concurrency.** One workflow-level group, never cancelled while running, so
  the release jobs of two runs never race. GitHub keeps one pending run and
  drops older pending ones. Nothing is lost, because each run folds every file
  present at the tip of `main`.
- **No double bump.** The fold commit deletes the files in the same commit that
  changes `VERSION`. A rerun or the run that the fold commit itself starts
  finds no files and no tag without a release, then exits.
- **Rejected push.** When another merge lands first, the parent check or the
  atomic push fails and the run fails. The next push run, or a dispatched run,
  folds the files.
- **Only one consumer.** A repository-wide test fails when any workflow other
  than `version.yml` names `environment: release` or `RELEASE_TOKEN`.

### Credential: the owner's fine-grained token

The maintainer chose the owner's fine-grained token over a GitHub App, a deploy
key, or a bot pull request. The maintainer creates and stores the token. No
agent creates, reads, prints, or handles the value. Stage 3 adds the procedure
as `docs/operations/release-token.md`.

- **Secret name.** `RELEASE_TOKEN`, as today, stored only in a `release`
  environment whose deployment branches are limited to `main`. The procedure
  first checks with `gh secret list --repo woswos/raicho` that no
  repository-level `RELEASE_TOKEN` exists, then creates the environment, then
  stores the secret, because `gh secret set --env` fails without the
  environment.
- **Token scope.** Fine-grained token, resource owner `woswos`, repository
  access limited to `woswos/raicho`. Repository permission Contents: read and
  write. Metadata: read is added by GitHub and cannot be removed. Nothing else.
  Without the Workflows permission, GitHub rejects a push from this token that
  changes `.github/workflows/`.
- **Expiry and rotation.** 90 days. To rotate, create the new token, store it
  with `gh secret set RELEASE_TOKEN --repo woswos/raicho --env release` (which
  prompts for the value), then revoke the old token. An expired token makes the
  push job fail. The files stay in `changelog/`, and the next run after the
  rotation folds them.
- **Protection.** `main` uses classic branch protection with admins not
  enforced, so a push with the owner's token passes the review and status check
  rules. The maintainer already merges past the review rule this way. The token
  push is unverified until the first fold, or until the optional probe in
  validation 12. A rejected push means the owner bypass does not apply to the
  token, and the plan returns to the maintainer for the App option.
- **Risk and mitigations.**
  - The token lives for 90 days, acts as the owner, and can push any branch or
    tag of this repository past review.
  - The push job runs no repository code, disables hooks and global and system
    Git configuration, and starts from a fresh environment. That closes the
    hook, `BASH_ENV`, and `$GITHUB_ENV` paths that the
    [workflow linting decision](../../decisions/20261201-workflow-linting.md)
    and the internal review named.
  - The push job checks the bundled commit before it pushes, so a compromised
    fold job can at most push a wrong version of the allowed files.
  - The `release` environment keeps the secret from any workflow on another
    branch, and from the old `auto-release.yml`, which reads a repository
    secret and stays idle until stage 3 removes it.
  - Workflow permissions default to `contents: read`.
- **When the App is worth it.** Move to a GitHub App with a ruleset bypass when
  a second person gets write or admin access, when the maintainer wants admins
  enforced, after any suspected token leak, or when rotation every 90 days
  becomes a burden.

### Migration

- **Entries.** Stage 2 moves the `## [Unreleased]` bullets and the entries in
  the descriptions of merged pull requests into that stage's own changelog file
  as `.minor.md`. Validation 4 gathers the description entries, which keep
  their `(#N)` numbers. The stage 2 branch is rebased onto `main` before each
  read, so pull requests merged after its branch point count. The read runs
  again right before the stage merges, and the pull request shows the
  difference between the two reads.
- **Numbers for `[Unreleased]` bullets.** None of them ends in `(#N)` today,
  so the fold would give them the stage 2 number. Stage 2 appends each bullet's
  original number, found with `git log -S` on `CHANGELOG.md`, and lists the
  evidence in the pull request. A bullet without a traceable number is reviewed
  on its own.
- **Corrections.** The same file corrects three entries that were wrong when
  merged. #11 names `make deploy` for printing the deployment guide, but no
  `deploy` target exists, only `deploy-` targets. The #27 entry about routes
  answering `unsupported` describes a state that no release contained. The #28
  entry says "instead of `unsupported`", which compares against that state.
  Stage 2 rewords or drops each one with evidence. No merged description is
  edited.
- **Late entries.** The up-to-date rule is off, so a pull request whose guard
  passed under the old rules can merge after stage 2 without a new guard run.
  Before stage 3 merges, validation 4 reads the pull requests merged after the
  last `main` commit that the final stage 2 read covered. Every one needs a
  `changelog/` file or `skip-changelog`. Stage 3's own file takes any
  description entry left over.
- **Removal.** `## [Unreleased]` leaves `CHANGELOG.md`. The `## Changelog`
  section leaves the pull request template. The description reader leaves the
  guard. The word count in `check_description_length.py` stops excluding a
  Changelog section.

### Rejected alternatives

- **Bump inside each pull request.** No credential and no bot commit, but every
  pair of open pull requests conflicts on `VERSION` and `CHANGELOG.md`.
- **Fragment tools.** towncrier names fragments the same way but does not bump
  versions. changie and knope bump versions but do not know the extension
  manifests. The fold reuses most of the existing release code instead.
- **GitHub App, deploy key, or bot pull request.** The maintainer chose the
  owner token. The App remains the documented upgrade path.

### Costs

- **Many versions.** Every feature merge makes a minor version, so `0.x`
  numbers grow quickly.
- **Bot commits.** Every bumping merge adds a commit to `main` that touches
  `Cargo.toml`, so the repository checks run twice per merge. Local branches
  need a pull after each merge.
- **Old bases.** Open pull requests do not go stale, because the up-to-date
  rule is off. One case still breaks: a pull request built on an older base
  that adds a workspace crate or an extension manifest carries the older
  version. After it merges, the version check on `main` fails until the next
  fold rewrites every versioned file.
- **Cache churn.** Each fold changes `Cargo.lock`, which keys the Rust caches
  in `repository-checks.yml` and the dependency layer of the server image.
  Every bumping merge therefore starts cold Rust builds and adds entries to the
  10 GB Actions cache. Leaving the workspace versions out of the cache keys is
  possible later work, not part of this plan.
- **Rebase merges.** The repository allows them. A rebase merge puts the
  authors' own commit subjects on `main`, so its bullets get no number, or a
  `(#N)` that an author wrote, which may be wrong.
- **Release before checks.** The fold does not wait for the repository checks
  on `main`, so a release can come from a merge whose checks fail later. The
  pull request's required checks are the gate.
- **Untestable on pull requests.** The workflow runs only on `main`. Unit tests
  and a local bare repository cover the fold, the commit, and the bundle and
  push commands. The first real run follows the stage 3 merge.

## Documentation impact

Skills, `AGENTS.md`, and `README.md` do not describe the changelog flow, so
they need no change.

- **Stage 1.**
  - `docs/reference/versioning.md`: the declared version lives in `VERSION`.
  - `docs/reference/project-structure.md`: root `VERSION` and the fold modules.
  - `docs/reference/build-test-generate.md`: the fold dry run.
  - `docs/reference/ci-cd.md` and `docs/coding/linting-and-formatting.md`: the
    version check descriptions and the MD024 setting.
- **Stage 2.**
  - New `docs/decisions/20261205-changelog-files.md`. It supersedes
    `20261130-product-versioning`, whose Status line becomes
    ``superseded by `20261205-changelog-files` ``, and restates what stays
    valid from it, such as the 0 to 65535 component limit and the
    `skip-changelog` name.
  - Status-line amendments: `20261130-documentation-review-fixes` (release
    notes) and `20261130-adopt-shared-workflow` (its word budget excludes the
    Changelog section).
  - `docs/reference/versioning.md`: changelog files, kinds, the guard, the
    label, repairs, the bump rule, the removal of the description rules, and a
    "Cutting a release" section that no longer describes `[Unreleased]`.
  - `docs/contributing/git-and-pull-requests.md`: the changelog paragraph, the
    word budget bullet, the queued follow-up rule, which extends the one file,
    and the design pull request steps, which add `--label skip-changelog`.
  - `.github/PULL_REQUEST_TEMPLATE/design.md`: the same label.
  - `docs/contributing/workflow.md`: standing approval for `skip-changelog` on
    planning-only and Markdown-only pull requests.
  - `docs/contributing/documentation-organisation.md`: the `changelog/` name
    note.
  - `docs/reference/ci-cd.md`: the `pr-guards` job bullet, the changelog guard
    text, the description length text, and the label table.
  - `docs/reference/build-test-generate.md`: the `lint-pr` environment
    variables, with `PR_HEAD_REF`.
  - `docs/reference/project-structure.md`: the `changelog/` folder.
  - `docs/reference/architecture.md`: its Status section links the superseded
    record.
  - `docs/planning/active/20261201-foundation-stage-four-reading.md`: its
    Changelog bullet names the old rule.
  - `.github/pull_request_template.md` (the Changelog section and the word
    count comment), the `check_description_length.py` docstring and error text,
    the `CHANGELOG.md` preamble, and `automation/tooling/help.txt`.
- **Stage 3.**
  - New `docs/operations/release-token.md` with the token procedure, listed in
    `docs/reference/project-structure.md`.
  - Status-line amendments: `20261201-workflow-linting` (release workflows and
    secret scope) and `20261130-foundation-runtime-stack` (its coverage
    trade-offs name `auto-release.yml`).
  - `docs/reference/ci-cd.md`: the introduction, the Jobs sentence on changelog
    release workflows, the `lint` bullet, the runner sentence on release
    workflows installing Python, the branch protection paragraph (the owner
    token pushes past it), the Releases section, and the main-only workflows.
  - `docs/reference/versioning.md`: the release section.
  - `docs/reference/build-test-generate.md`: the Releases section.
  - This plan moves to `docs/planning/done/` in the stage 3 commit.

## Open questions

None blocking. The maintainer confirms one detail at the start of stage 3:

- **Release environment.** The plan stores `RELEASE_TOKEN` only in a `release`
  environment limited to `main`, which the maintainer creates. A plain
  repository secret would let the old `auto-release.yml` wake up before stage 3
  removes it, and would let a workflow on any branch read the token.

## Stages

The test lists name the cases. The Approach sections give the rules behind
them.

- [ ] Stage 1: `VERSION` and the fold modules.
  - Delivers: `VERSION` with `0.1.0` as the source of truth in
    `automation/release/version.py`, the MD024 setting, the `version_lock.py`
    rewrite, and `changelog_files.py`, `merge_numbers.py`, and `fold.py` with
    the fold's dry run and `--write`. The old workflows and the old guard stay
    in place, so nothing changes for contributors yet.
  - Tests first: new `automation/release/tests/fold_tests.py` and
    `changelog_files_tests.py` for the bump choice, the first release without
    tags, ignored tags, a `VERSION` that differs from the highest tag, number
    suffixes from merge subjects, a reused branch name, kept `(#N)` numbers, a
    bullet with a nested list, invalid files and names, a symbolic link, a bare
    `@name`, a relative link, a stale manifest, a stale workspace crate in
    `Cargo.lock`, a missing folder, the new section above the previous one, two
    versions with the same kind passing markdownlint, and the deleted files.
    `version_tests.py` gains the `VERSION` agreement cases.
  - Documentation: the stage 1 items above.
  - Quality gate: validation 1 to 3 and 6.
  - Size: about 600 changed lines.
  - Stop for review.
- [ ] Stage 2: guard switch and migration.
  - Delivers: the rewritten guard, `PR_HEAD_REF` forwarding, the templates, the
    documentation, and every waiting entry in the stage's own
    `changelog/<stem>.minor.md`. From this merge on, every pull request needs a
    file or the label.
  - Why one pull request: the guard that stops reading descriptions, the entries
    that leave the descriptions, and the file that holds them must land
    together. The stage's own guard run already needs its file, and a split
    would leave a window in which merged entries are read by neither path.
  - Tests first: `changelog_guard_tests.py` is rewritten for a missing file,
    the label, the label with a file, a repair with the label, a wrong name
    with the expected path, two files, a modified or deleted file, an unfolded
    file with the same name, a symbolic link, a `VERSION` change, invalid
    content, `/` in the branch name, a disallowed character, an overlong stem,
    a detached head, and a base other than `main`. `protocol_changelog_tests.py`
    is deleted with the shipping list. `description_length_tests.py` drops the
    Changelog exclusion case. The fixtures of the other suites that run the
    whole `check_pr`, such as `guard_cli_tests`, `pr_guard_tests`,
    `pr_reference_tests`, `pr_label_tests`, and `pull_request_size_tests`, gain
    a changelog file or the label and a head branch name.
  - Migration: validation 4 gathers the description entries. The `[Unreleased]`
    numbers and the corrections for #11, #27, and #28 go in with their evidence
    in the pull request description.
  - Documentation: the stage 2 items above.
  - Quality gate: validation 1 to 5.
  - Size: about 750 changed lines, above the 600 line target and below the
    1,500 line limit.
  - Stop for review.
- [ ] Stage 3: the workflow and the cleanup.
  - Delivers: `version.yml` with its three jobs. It deletes the three old
    workflows, `cut_release.py`, `pull_requests.py`, `collection_tests.py`,
    and `pull_requests_tests.py`. `version_tests.py` loses its `cut_release`
    and `pull_requests` cases and keeps the rest. In `changelog.py`,
    `unreleased_body`, `date_changelog`, `requests_minor`, `next_version`, and
    `parse_description_entries` go, and `source_lines`, `top_headings`,
    `section_body`, and `release_notes` stay. In `sections.py`, the
    `[Unreleased]` wording goes and the bullet checks stay.
    `commit_and_tag.py` loses the push and the token, and stages the explicit
    file list.
  - Why one pull request: the new workflow and the removal of the old ones must
    land together, so `main` never has two release paths or none.
  - Before the merge: the maintainer creates the `release` environment and the
    token by the new procedure, and validation 4 runs for pull requests merged
    since stage 2.
  - Tests first: `workflow_tests.py` is rewritten for `version.yml`. It checks
    the triggers, the repository condition, `contents: read` by default,
    `contents: write` only on the release job, `RELEASE_TOKEN` and the
    `release` environment only on the push job, no repository code or action
    in the push job after its checkout, the disabled hooks and Git
    configuration there, `persist-credentials: false` on every checkout, the
    release job's tags and condition, pinned actions, and the workflow-level
    concurrency group. A repository-wide test covers the single consumer.
    `push_tests.py` runs the push job's shell against a local bare repository
    for a good bundle, a stale parent, a disallowed file, and a bad tag.
  - Changelog: the stage's own file is `.minor.md`. It records that each merge
    now publishes a versioned GitHub release.
  - Documentation: the stage 3 items above.
  - Quality gate: validation 1 to 3, 6, and 7.
  - Size: about 1,000 changed lines, of which about 600 are deletions. Above
    the 600 line target and below the 1,500 line limit.
  - Stop for review.

## Validation

Validation 1 and 2 have standing approval. Every other command needs the
maintainer's approval by number.

1. `make lint-repo` on every branch, the design pull request too.
2. `make test-python TEST=<module>` for each new or rewritten test module,
   before the implementation (red) and after (green).
3. `make test-python` and `make lint` on each stage head before the push.
4. Migration read, in two steps, so no token reaches repository code.
   - `gh api` saves the descriptions and labels of the pull requests in the
     range to JSON files in the session scratchpad.
   - Python in a throwaway virtual environment there, with the hashed
     `markdown-it-py` and `mdurl` lines installed as the workflows do, parses
     the files with the stage's reader and prints the entries. It has no token
     and writes nothing in the repository.
   - Stage 2 range: every merge subject on `main`, read from the stage 2 branch
     after its rebase onto `main`.
   - Stage 3 range: the merge subjects on `main` after the last commit that the
     final stage 2 read covered.
5. Stage 2: `make lint-pr` with `PR_DESCRIPTION` holding the `Design:` line,
   `PR_BASE_SHA`, `PR_HEAD_SHA`, and `PR_HEAD_REF` set to a name other than the
   current branch. Once without the matching file (expect a changelog failure
   that names the expected path) and once with it (expect a pass).
6. Stage 1 and 3: a dry run of the fold on a scratch copy of the stage head
   with sample changelog files and a sample tag, in the tooling image. It must
   print the expected next version.
7. Stage 3: `make lint-workflows` for actionlint and zizmor on `version.yml`.
8. Push each stage branch and open it as a draft pull request. Draft CI runs.
9. After the stage 3 merge, read-only: `gh run list` and `gh run view` for the
   first `version.yml` run, then `gh release view v0.1.0`, each with
   `--repo woswos/raicho`. After a fetch, `git show origin/main:VERSION` must
   print `0.1.0`, `git show origin/main:CHANGELOG.md` must hold a dated `0.1.0`
   section, and `git ls-tree origin/main changelog/` must list nothing.
10. After the next merge with a `.patch.md` file, the same read-only checks for
    `v0.1.1`. The version must grow by exactly one patch step, and the second
    run that the fold commit starts must report nothing to fold.
11. Only when a fold run failed or did not start:
    `gh workflow run version.yml --repo woswos/raicho --ref main`. It needs
    approval each time.
12. Optional, run by the maintainer before the stage 3 merge: push with the new
    token to a throwaway branch that carries the same classic protection, then
    delete the branch and its protection. The maintainer enters the token with
    `read -rs RELEASE_TOKEN && export RELEASE_TOKEN`, so it never lands in
    shell history, pushes through the same credential helper as the push job,
    and unsets the variable afterward. `release-token.md` uses the same entry
    step. Creating the protection is a settings change that only the
    maintainer makes.

## Notes

- [Product versioning decision](../../decisions/20261130-product-versioning.md):
  the design this replaces.
- [Workflow linting decision](../../decisions/20261201-workflow-linting.md):
  the credential helper and the remaining token risk.
- [Versioning reference](../../reference/versioning.md): today's rules.
- Overlap: #41 rewrites the `versioning.md` paragraphs on correcting merged
  descriptions, which stage 2 removes. #50 adds a tag check to
  `commit_and_tag.py`, which stage 3 keeps. The Dependabot configuration is
  planned in a separate session and not yet in the repository.
