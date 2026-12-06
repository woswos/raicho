# Collect changelog entries in files and release every merge

- Status: accepted, amended by `20261207-past-versions-and-release-checks`
- Date: 2026-12-06
- Deciders: Barkin Simsek

## Context

The [product versioning decision](20261130-product-versioning.md) collected
entries under `## [Unreleased]` in `CHANGELOG.md` and in a `## Changelog`
section of each pull request description, and cut a release from both.

- **Never ran.** The cut needs a token that can push to protected `main`. No
  such token existed, so no release was ever cut and every entry waited under
  Unreleased.
- **Wrong entries.** Entries in merged descriptions stayed release notes until
  the next cut. Later changes made some of them wrong (#11, #27, #28), and the
  only fix was to edit a merged description.
- **Two places.** An entry could live in the file or in the description, and the
  cut had to join them.
- **Request.** Barkin Simsek asked on 2026-12-05 for a `changelog/` folder with
  one file per pull request named after its branch, a workflow on `main` that
  updates `CHANGELOG.md` and a `VERSION` file, semantic versioning, and no
  Unreleased section.

## Decision

- **Changelog files.** Every pull request adds exactly one
  `changelog/<stem>.<kind>.md`. The stem is the head branch with `/` replaced by
  `-`, limited to ASCII letters, digits, `.`, `_`, and `-`, at most 100
  characters.
  The kind is `patch`, `minor`, or `major` and alone decides the bump. The file
  holds Keep a Changelog kind headings with at least one bullet.
- **Content rules.** Bullets move into `CHANGELOG.md` and GitHub release notes,
  so the reader works from allow-lists: only letters, marks, digits,
  punctuation, symbols, and ordinary spaces, and only `http`, `https`, and
  `mailto` links. HTML, reference definitions, nested headings, bare `@name`
  mentions, `TODO:` bullets, and any text outside kind sections are refused.
  Some letters and marks are invisible, such as Hangul fillers and variation
  selectors. The reader refuses them from a list taken from Unicode 15.1, which
  the Python 3.13 of the tooling image ships. Python has no such property, so a
  test pins that version. When the image's Python moves to a newer Unicode, the
  test fails until someone checks the list against that version's
  Default_Ignorable_Code_Point entries.
- **Every pull request.** Documentation-only, Markdown-only, and planning-only
  `design` pull requests carry a file too, usually `.patch.md`. The maintainer
  wants to skip the changelog as rarely as possible.
- **Exception.** The `skip-changelog` label is the only exception, and a rare
  one. Dependabot version updates carry it through their configuration. Any
  other use needs the maintainer's approval each time, like any label that
  relaxes a guard. A Dependabot security update loses the label and gets a
  `.patch.md` file pushed to its branch. A pull request with the label may
  repair existing changelog files and `VERSION`.
- **Pull request numbers.** The fold appends the number of the merged pull
  request after each bullet's first paragraph. A bullet whose first paragraph
  already ends in `(#N)` keeps that number and gets no other, which the
  migrated entries need. The maintainer chose this on 2026-12-06.
- **Version.** The root `VERSION` file is the source of truth. The Cargo
  workspace version and the extension manifests must match it, and the release
  commit changes all of them together.
- **Releases.** Every push to `main` that leaves changelog files becomes one
  version: the fold dates a new section, bumps `VERSION` by the highest kind,
  deletes the files, tags `vX.Y.Z`, and publishes a GitHub release. With no
  version tag yet, the first fold releases `VERSION` unchanged. Only version
  tags that `main` contains count. `CHANGELOG.md` has no Unreleased section.
- **Unchanged.** As in the product versioning decision, one version covers the
  server and the packaged extension, each component is an integer from 0 to
  65535 because a Thunderbird manifest stores no more, the server reports that
  version with the build commit, and the label keeps the `skip-changelog` name.
- **Push credential.** The push uses the maintainer's fine-grained token,
  limited to this repository with Contents read and write and a 90-day expiry, stored as
  `RELEASE_TOKEN` in an environment limited to `main`. Only a push job that
  runs no repository code receives it. Classic protection does not enforce
  administrators, so the owner's token can push the release commit past review.
  For the same reason the push job checks the release commit with shell line
  checks instead of the repository's Markdown parser. This exception holds only
  while that job checks out and runs no repository code. The `main` limit on the
  environment, not a job condition, keeps the token from runs on other refs,
  including those that `dependabot[bot]`, `coderabbitai[bot]`, and
  `kody-ai[bot]` start.
- **Migration.** The Unreleased bullets and the entries in merged descriptions
  move into one changelog file with their original pull request numbers, and
  the wrong #11, #27, and #28 entries are corrected there instead of in the
  descriptions.
- **Delivery.** The change lands in more than one pull request. The first adds
  `VERSION` and the fold module. Later ones switch the guard, migrate the
  entries, and replace the release workflows. The Dependabot configuration
  that sets the label lands with Dependabot itself.

## Consequences

- **One place.** An entry lives in one reviewed file and cannot drift in a
  merged description.
- **Many versions.** Every feature merge makes a minor version, so `0.x`
  numbers grow quickly.
- **Bot commits.** Each bumping merge adds a release commit to `main` that
  changes `Cargo.lock`, so CI runs twice per merge and the Rust caches start
  cold.
- **Documentation merges.** A documentation-only merge also becomes a patch
  version, with a tag, a GitHub release, a release commit, and a second run of
  the repository checks on `main`, about 16 minutes on 2026-12-05. The
  maintainer chose that on 2026-12-06 over exempting such pull requests.
- **Old bases.** A pull request built on an older base can bring a crate or an
  extension manifest at an older version. The version check on `main` fails
  until the next fold rewrites every versioned file.
- **Token risk.** The token lives for 90 days, acts as the owner, and can push
  past review. A GitHub App with a ruleset bypass replaces it when a second
  person gets write access, when administrators should be enforced, after a suspected
  leak, or when rotation becomes a burden.
- **Untestable on pull requests.** The release workflow runs only on `main`.
  Unit tests and local bare repositories cover the fold, the commit, and the
  push. The first real run follows the merge that adds it.
- **Lint.** Markdownlint refuses duplicate headings only among siblings,
  because every version repeats kind headings.
