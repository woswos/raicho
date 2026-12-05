# Changelog files and a version per merge

## Goal

Replace the description-based changelog and the idle release cut with
per-branch changelog files and a version bump on every merge to `main`.

- **Entries.** Every pull request adds exactly one
  `changelog/<branch>.<kind>.md` file, where the kind is `patch`, `minor`, or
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
moves to `done/` with stage 3, before those two releases exist, so a dated
follow-up note in the finished plan records the results of validation 9 and 10.

## Approach

The maintainer answered the design questions on 2026-12-05. Every answer
below is a decision, not an open choice.

### Changelog files

- **Name.** `changelog/<stem>.<kind>.md`. The stem is the pull request's head
  branch with every `/` replaced by `-`, so `claude/foo` becomes
  `claude-foo.minor.md`. The kind is read from the right, so dots in a branch
  name do not matter.
- **Allowed stems.** Letters, digits, `.`, `_`, and `-` after the replacement.
  Git allows a few other characters in branch names, such as `<`, `|`, `"`, and
  `!`, that are unsafe in file names on some systems. The guard asks for a
  branch rename in that case.
- **Content.** Keep a Changelog kind headings (`### Added`, `### Changed`,
  `### Deprecated`, `### Removed`, `### Fixed`, `### Security`) with bullets
  at the left margin. Text a bullet holds, such as a nested list or a fenced
  example, is fine.
- **Rejected content.** A kind section that holds anything but bullets fails,
  as `sections.py` already rules for `[Unreleased]`. These rules are new: text
  before the first heading, any other heading, a `TODO:` bullet, and a file
  without any bullet fail. Today `sections.py` passes the first two through and
  `parse_description_entries` drops `TODO:` bullets silently. The error messages
  name the changelog file instead of `CHANGELOG.md` and `[Unreleased]`.
- **Bump.** The file name alone decides the bump. The headings inside do not.
  A `.major.md` file needs no further confirmation than review of the diff.
  While the version is `0.x`, a major file releases `1.0.0`.
- **Placeholder.** `changelog/.gitkeep` keeps the folder when no file waits.
  Stage 2 adds it. The guard and the fold ignore it.

### The guard

`automation/repository/check_changelog.py` is rewritten. The list of shipping
paths and the description reader go away. The file reader lives in
`automation/release/` and the guard imports it, so both use one set of rules.

- **Label.** `skip-changelog` skips the check. A pull request with the label
  and an added changelog file fails, because the fold would still bump.
- **Exactly one file.** Apart from `.gitkeep`, the pull request adds exactly
  one path under `changelog/`, and that path is the expected name. On a
  mismatch the guard prints the expected path. Modifying or deleting another
  file under `changelog/` fails.
- **Every base.** The guard applies to every base branch. The
  [stacked pull request procedure](../../contributing/git-and-pull-requests.md#stacked-pull-requests)
  retargets each layer to `main` before it merges, so every layer reaches the
  fold and carries its own file. Against a lower branch, the three-dot diff
  shows only that layer's file. The retarget fires `edited`, which reruns the
  guard.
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

A new module, `automation/release/fold.py`, replaces `cut_release.py`. It
reads only the repository. With `--write` it changes files but does not
commit.

- **Input.** Every `changelog/*.{patch,minor,major}.md` on the checked-out
  commit. It validates each file with the same reader the guard uses. Any other
  name in `changelog/` except `.gitkeep` fails the fold. An invalid file that
  reaches `main` blocks every release until a fix merges, which the guard makes
  unlikely.
- **Version.** When tag `v` plus `VERSION` does not exist, the fold releases
  `VERSION` unchanged. That covers the first release, `0.1.0`. Otherwise the
  highest kind among the files bumps `VERSION`.
- **Pull request numbers.** For each file, the most recent first-parent commit
  on `main` that added it gives the number through the subject patterns that
  `pull_requests.py` already reads (`Merge pull request #N` and `(#N)`). The
  most recent one matters when a branch name is reused after an earlier fold.
  The number follows the lead text of each bullet. A bullet that already ends
  in `(#N)` keeps its number, which the migrated entries need. A rebase merge
  has no number in its subject, so its bullets get none.
- **Output.** A new `## [X.Y.Z] - YYYY-MM-DD` section goes above the previous
  version. Entries of the same kind from several files merge under one
  heading. `VERSION`, `Cargo.toml`, `Cargo.lock`, and the extension manifests
  get the new version. The folded files are deleted.
- **Reused code.** `changelog.py` (parser, bullet reader, notes), `sections.py`
  (bullet validation and merging), `version.py`, `version_lock.py`, and
  `commit_and_tag.py` (commit, annotated tag, atomic push, credential helper).

### `VERSION`

- **Source of truth.** The new root `VERSION` file holds the declared version.
  `automation.release.version` checks that the Cargo workspace version and
  every tracked extension manifest outside `tests/` match it. A hand edit to
  one of them fails the existing lint check.
- **Server.** The server keeps reporting `CARGO_PKG_VERSION`, which the check
  keeps equal to `VERSION`. The extension manifests need the number anyway.

### The workflow

A new `.github/workflows/version.yml` replaces `auto-release.yml`,
`major-release.yml`, and `release.yml`.

- **Triggers.** `push` with `branches: [main]`, which no tag push matches, and
  `workflow_dispatch`. A run in a fork does nothing, because the jobs require
  `github.repository == 'woswos/raicho'`.
- **Fold job.** Checks out the current tip of `main`, not the event commit,
  with full history and tags and `persist-credentials: false`. It installs the
  hash-pinned `markdown-it-py` and `mdurl` wheels and runs the fold. When files
  were folded, `commit_and_tag.py` commits `chore(release): vX.Y.Z`, tags it,
  and pushes `main` and the tag atomically. Only that push step receives
  `RELEASE_TOKEN`.
- **Release job.** Runs after the fold job with `contents: write` on the
  default token and no secret. It fetches tags, checks out the tip of `main`,
  and reads `VERSION`. When tag `v` plus `VERSION` exists without a GitHub
  release, it runs `gh release create --verify-tag` with that version's section
  of `CHANGELOG.md` at the tag. Any later run repairs a run that pushed but
  failed before the release.
- **Concurrency.** One workflow-level group, never cancelled while running, so
  the release jobs of two runs never race. GitHub keeps one pending run and
  drops older pending ones. Nothing is lost, because each run folds every file
  present at the tip of `main`.
- **No double bump.** The fold commit deletes the files in the same commit that
  changes `VERSION`. A rerun that finds no files does nothing.
- **Rejected push.** When another merge lands first, the atomic push fails and
  the run fails. The next push run, or a dispatched run, folds the files.
- **Loop.** The fold commit is pushed with the owner token, so it starts this
  workflow and the repository checks again. The second fold finds no files and
  an existing release, then exits.

### Credential: the owner's fine-grained token

The maintainer chose option C. The maintainer creates and stores the token.
No agent creates, reads, prints, or handles the value. Stage 3 adds the
procedure as `docs/operations/release-token.md`.

- **Secret name.** `RELEASE_TOKEN`, as today. The credential helper in
  `commit_and_tag.py` carries over unchanged. It offers the token only to
  `https://github.com` and reads it from the environment, so it never reaches
  the arguments or `.git/config`.
- **Where it lives.** Only in a `release` environment whose deployment branches
  are limited to `main`. The old `auto-release.yml` reads a repository secret
  and no environment, so it cannot wake up and cut a release from the old
  descriptions before stage 3 removes it. The maintainer creates the
  environment before storing the secret, because `gh secret set --env` fails
  without it.
- **Token scope.** Fine-grained token, resource owner `woswos`, repository
  access limited to `woswos/raicho`. Repository permission Contents: read and
  write. Metadata: read is added by GitHub and cannot be removed. Nothing else.
  Without the Workflows permission, GitHub rejects a push from this token that
  changes `.github/workflows/`.
- **Expiry and rotation.** 90 days. To rotate, create the new token, store it
  with `gh secret set RELEASE_TOKEN --repo woswos/raicho --env release` (which
  prompts for the value), then revoke the old token. An expired token makes the
  push step fail. The files stay in `changelog/`, and the next run after the
  rotation folds them.
- **Protection.** `main` uses classic branch protection with admins not
  enforced, so a push with the owner's token passes the review and status check
  rules. The maintainer already merges past the review rule this way. The token
  push is unverified until the first fold, or until the optional probe in
  validation 12. A rejected push means the owner bypass does not apply to the
  token, and the plan returns to the maintainer for the App option.
- **Trade-off.** The token lives for 90 days, acts as the owner, and can push
  any branch or tag of this repository past review. Anything that runs in the
  fold job before the push step can plant a Git hook or a `BASH_ENV` file that
  the push step then runs with the token. The
  [workflow linting decision](../../decisions/20261201-workflow-linting.md)
  records that risk today.
- **Mitigations.** The token reaches only the push step. Before it, the fold
  job runs the pinned `checkout` and `setup-python` actions, the hash-pinned
  wheel install, and repository code from `main`. Workflow permissions default
  to `contents: read`. The `release` environment keeps the secret from any
  workflow on another branch, which closes the gap that the workflow linting
  decision names.
- **When the App is worth it.** Move to a GitHub App with a ruleset bypass when
  a second person gets write or admin access, when the maintainer wants admins
  enforced, after any suspected token leak, or when rotation every 90 days
  becomes a burden.

### Migration

- **Entries.** Stage 2 moves the `## [Unreleased]` bullets and the entries in
  the descriptions of merged pull requests into that stage's own changelog file
  as `.minor.md`. A one-off read through the existing `collect_entries`
  gathers the description entries, which keep their `(#N)` numbers. The read
  runs again right before the stage merges, so a description edited later is
  not lost.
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
  Before stage 3 merges, the read runs again for pull requests merged since
  stage 2. Every one needs a `changelog/` file or `skip-changelog`. Stage 3's
  own file takes any description entry left over.
- **Removal.** `## [Unreleased]` leaves `CHANGELOG.md`. The `## Changelog`
  section leaves the pull request template. The description reader leaves the
  guard. The word count in `check_description_length.py` stops excluding a
  Changelog section.
- **First release.** No `v0.1.0` tag exists, so the first fold releases `0.1.0`
  with the migrated entries and any file merged before it.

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
  need a pull after each merge. Open pull requests do not go stale, because
  the up-to-date rule is off.
- **Cache churn.** Each fold changes `Cargo.lock`, which keys the Rust caches
  in `repository-checks.yml` and the dependency layer of the server image.
  Every bumping merge therefore starts cold Rust builds and adds entries to the
  10 GB Actions cache. Leaving the workspace versions out of the cache keys is
  possible later work, not part of this plan.
- **Rebase merges.** The repository allows them, and their bullets get no pull
  request number.
- **Release before checks.** The fold does not wait for the repository checks
  on `main`, so a release can come from a merge whose checks fail later. The
  pull request's required checks are the gate.
- **Untestable on pull requests.** The workflow runs only on `main`. Unit tests
  and a local bare repository cover the fold, the commit, and the push. The
  first real run follows the stage 3 merge.

## Documentation impact

- **Stage 1.** `docs/reference/versioning.md` (the declared version lives in
  `VERSION`), `docs/reference/project-structure.md` (root `VERSION`, the fold
  module), and `docs/reference/build-test-generate.md` (the fold dry run).
- **Stage 2.**
  - New `docs/decisions/20261205-changelog-files.md`. It supersedes
    `20261130-product-versioning` and restates what stays valid from it, such
    as the 0 to 65535 component limit and the `skip-changelog` name.
  - Status-line amendments: `20261130-documentation-review-fixes` (release
    notes), `20261201-workflow-linting` (release workflows and secret scope),
    and `20261130-adopt-shared-workflow` (its word budget excludes the
    Changelog section).
  - `docs/reference/versioning.md`: changelog files, kinds, the guard, the
    label, the bump rule, and the removal of the description rules.
  - `docs/contributing/git-and-pull-requests.md`: the changelog paragraph, the
    word budget bullet, and the queued follow-up rule, which extends the one
    file.
  - `docs/contributing/workflow.md`: standing approval for `skip-changelog` on
    planning-only and Markdown-only pull requests.
  - `docs/reference/ci-cd.md`: the changelog guard text, the description length
    text, and the label table.
  - `docs/reference/build-test-generate.md`: the `lint-pr` environment
    variables, with `PR_HEAD_REF`.
  - `docs/reference/project-structure.md`: the `changelog/` folder.
  - `.github/pull_request_template.md` (the Changelog section and the word
    count comment), the `check_description_length.py` docstring and error text,
    the `CHANGELOG.md` preamble, and `automation/tooling/help.txt`.
- **Stage 3.**
  - New `docs/operations/release-token.md` with the token procedure.
  - Status-line amendment of `20261130-foundation-runtime-stack`, whose
    coverage trade-offs name `auto-release.yml`.
  - `docs/reference/ci-cd.md`: the introduction, the `lint` bullet, the
    Releases section, and the main-only workflows.
  - `docs/reference/versioning.md`: the release section.
  - `docs/reference/build-test-generate.md`: the Releases section.
  - `docs/reference/architecture.md` only if its tooling summary names the
    release workflows. Stage 3 checks.
  - This plan moves to `docs/planning/done/` in the stage 3 commit.

## Open questions

None blocking. The maintainer confirms one detail at the start of stage 3:

- **Release environment.** The plan stores `RELEASE_TOKEN` only in a `release`
  environment limited to `main`, which the maintainer creates. A plain
  repository secret would let the old `auto-release.yml` wake up before stage 3
  removes it, and would let a workflow on any branch read the token.

## Stages

- [ ] Stage 1: `VERSION` and the fold module.
  - Delivers: `VERSION` with `0.1.0` as the source of truth in
    `automation/release/version.py`, and `automation/release/fold.py` with its
    dry run and `--write`. The old workflows and the old guard stay in place,
    so nothing changes for contributors yet.
  - Tests first: new `automation/release/tests/fold_tests.py` for the bump
    choice, the release without a matching tag, number suffixes from merge
    subjects, a reused branch name, kept `(#N)` numbers, invalid files and
    names, the new section above the previous one, and the deleted files.
    `version_tests.py` gains the `VERSION` agreement cases.
  - Documentation: the stage 1 items above.
  - Size: about 500 changed lines.
  - Stop for review.
- [ ] Stage 2: guard switch and migration.
  - Delivers: the rewritten guard, `PR_HEAD_REF` forwarding, the template, the
    documentation, `changelog/.gitkeep`, and every waiting entry in the stage's
    own `changelog/<branch>.minor.md`. From this merge on, every pull request
    needs a file or the label.
  - Tests first: `changelog_guard_tests.py` is rewritten for a missing file,
    the label, the label with a file, a wrong name with the expected path, two
    files, a modified or deleted file, invalid content, `/` in the branch name,
    a disallowed character, a detached head, a base other than `main`, and
    `.gitkeep`. `protocol_changelog_tests.py` is deleted with the shipping
    list. `description_length_tests.py` drops the Changelog exclusion case.
  - Migration: validation 4 gathers the description entries. The `[Unreleased]`
    numbers and the corrections for #11, #27, and #28 go in with their evidence
    in the pull request description.
  - Documentation: the stage 2 items above.
  - Size: about 650 changed lines.
  - Stop for review.
- [ ] Stage 3: the workflow and the cleanup.
  - Delivers: `version.yml`, and deletes the three old workflows,
    `cut_release.py`, `pull_requests.py` except the subject patterns that move
    into the fold, and their tests. `commit_and_tag.py` adds `VERSION` and the
    deleted changelog files to the release commit.
  - Before the merge: the maintainer creates the `release` environment and the
    token by the new procedure, and validation 4 runs again for pull requests
    merged since stage 2.
  - Tests first: `workflow_tests.py` is rewritten for `version.yml`. It checks
    the triggers, the repository condition, `contents: read` by default,
    `contents: write` only on the release job, `RELEASE_TOKEN` only in the push
    step, `persist-credentials: false`, pinned actions, the workflow-level
    concurrency group, the release job's checkout of `main`, and the `release`
    environment. `push_tests.py` covers `VERSION` and the deleted files in the
    release commit.
  - Changelog: the stage's own file is `.minor.md`. It records that each merge
    now publishes a versioned GitHub release.
  - Documentation: the stage 3 items above.
  - Size: about 900 changed lines, of which about 600 are deletions. Above the
    600 line target and below the 1,500 line limit.
  - Stop for review.

## Validation

Each command needs the maintainer's approval by number unless the note says it
has standing approval.

1. `make lint-repo` on every branch, the design pull request too. Standing
   approval.
2. `make test-python TEST=<module>` for each new or rewritten test module,
   before the implementation (red) and after (green). Standing approval.
3. `make test-python` and `make lint` on each stage head before the push.
   `make test-python` has standing approval.
4. Stage 2 and stage 3, migration read: with `GITHUB_REPOSITORY=woswos/raicho`
   and `GH_TOKEN` from `gh auth token`, a one-off Python call of
   `automation.release.pull_requests.collect_entries` on the repository root,
   printing the entries. It reads merged descriptions through the GitHub API
   and writes nothing. It runs right before each of the two merges.
5. Stage 2: `make lint-pr` with `PR_BASE_SHA`, `PR_HEAD_SHA`, and `PR_HEAD_REF`
   set to a name other than the current branch, once without the matching file
   (expect a failure that names the expected path) and once with it.
6. Stage 1 and 3: `python3 -B -m automation.release.fold` as a dry run on the
   stage head. It reads the repository and prints the next version.
7. Stage 3: `make lint-workflows` for actionlint and zizmor on `version.yml`.
8. Push each stage branch and open it as a draft pull request. Draft CI runs.
9. After the stage 3 merge, read-only: `gh run list` and `gh run view` for the
   first `version.yml` run, then `gh release view v0.1.0`, each with
   `--repo woswos/raicho`. Expect `VERSION` at `0.1.0`, a dated `0.1.0`
   section, and only `.gitkeep` in `changelog/`.
10. After the next merge with a `.patch.md` file, the same read-only checks for
    `v0.1.1`. The version must grow by exactly one patch step, and the second
    run that the fold commit starts must report nothing to fold.
11. Only when a fold run failed or did not start:
    `gh workflow run version.yml --repo woswos/raicho --ref main`. It needs
    approval each time.
12. Optional, run by the maintainer before the stage 3 merge: push with the new
    token to a throwaway branch that carries the same classic protection, then
    delete the branch and its protection. It turns the bypass assumption into
    evidence. Creating the protection is a settings change that only the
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
