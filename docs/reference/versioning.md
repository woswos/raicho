# Versioning

Raicho has one product version. The changelog decides when it changes, and a
tag named `vMAJOR.MINOR.PATCH` is a release. The
[versioning decision](../decisions/20261130-product-versioning.md) and the
[changelog files decision](../decisions/20261206-changelog-files.md) record why.

## See also

- [Git and pull requests](../contributing/git-and-pull-requests.md) covers the
  changelog file expected in a pull request.
- [Continuous integration](ci-cd.md) covers the release workflows and the
  `skip-changelog` label.
- [Runtime](runtime.md) covers the status fields and `RAICHO_COMMIT`.
- [Build, test, and generate](build-test-generate.md) covers the local commands.

## Principles

The declared version lives in the root `VERSION` file. The Cargo workspace
package version and every tracked `extension/**/manifest.json` outside `tests/`
must match it. Each component is an integer from 0 to 65535 with no leading
zeros, because that is what a Thunderbird extension manifest can store.

`0.9.2` is the current declared version. `CHANGELOG.md` lists the versions
from `0.1.0` to `0.9.2`, one for each merged pull request that had a changelog
entry. A `vX.Y.Z` tag on each original merge commit marks them as released.

## Changelog files

`CHANGELOG.md` follows Keep a Changelog and holds only dated versions. Entries
waiting for a version live in `changelog/`, one file per pull request.

- **Name.** `changelog/<stem>.<kind>.md`. The stem is the head branch with every
  `/` replaced by `-`, in ASCII letters, digits, `.`, `_`, and `-`, at most 100
  characters. Rename a branch that does not fit. The kind is `patch`, `minor`,
  or `major`, and it alone decides the bump.
- **Content.** Kind headings at level three (`### Added`, `### Changed`,
  `### Deprecated`, `### Removed`, `### Fixed`, `### Security`) with bullets at
  the left margin that start with a `-` marker, and at least one bullet. A bullet keeps what its list item
  holds, such as a nested list or a fenced example, and starts with text. Text
  before the first heading, other headings at any depth, text between bullets,
  `TODO:` bullets, HTML, reference definitions, links and images without an
  `http`, `https`, or `mailto` URL, a bare `@name` outside a code span, and a
  line after a bullet's first that is neither empty nor indented by two spaces
  fail. The release push cannot tell a `<` or `](` from HTML or a link, so both
  fail outside code spans and fenced examples, also in link titles, link URLs,
  and indented code, and in text even when an entity spells them. The `](`
  that opens an absolute link and an autolink such as `<https://example.com>`
  pass. Any
  character other than letters, marks, digits, punctuation, symbols, and
  ordinary spaces fails as well, even when an entity spells it, because the
  bullets move into `CHANGELOG.md` and the GitHub release notes. A file holds
  at most 32 KiB of UTF-8.
- **Guard.** `automation/repository/check_changelog.py` requires every pull
  request to add exactly one such file under its own name, for every base
  branch. Documentation, Markdown-only, and planning-only `design` pull
  requests are no exception, so every merge without the label brings an entry. A `design` pull
  request may hold its changelog file next to its plans. The guard refuses a
  file over 32 KiB, changes to other changelog files and to `VERSION`, and new
  sections in `CHANGELOG.md`, which only a release adds. It also refuses a
  removed or demoted version section, while a corrected date still passes.
- **Label.** `skip-changelog` replaces the file, and it is a rare exception.
  Dependabot version updates carry it through their configuration. Any other
  use needs the maintainer's approval each time, as the
  [CI trigger rule](../contributing/workflow.md#implement-and-verify) says, and
  the guard prints who carries it. A labeled pull request adds no changelog
  file, and may repair pending changelog files or `VERSION` instead, which
  includes renaming a pending file to another kind. A file the base branch has
  already released is not pending, even when an older branch still holds it.
  For a Dependabot security
  update the maintainer removes the label and pushes a `.patch.md` file to the
  branch.
- **Stacks.** Each stacked pull request carries its own file. Right after a
  retarget to `main` the diff still holds the lower layer's file, so the guard
  fails until the lower layer merges and the branch is rebuilt.
- **Reused names.** A file waits until the next release folds it. A pull
  request from a branch name whose file of any kind still waits fails and needs
  another branch name.

Write entries against the last release, not the branch history. Describe what
an operator gains, loses, or must do differently. Do not record moves, renames,
or refactors that happen entirely within the pull request, because no release
ever contained the earlier state. Pick `minor` when something is added or
removed, `patch` for fixes and other changes, and `major` only for a break
the maintainer agreed to. While the version is `0.x`, a `major` file releases
`1.0.0`.

## Folding changelog files

`automation.release.fold` turns the files in `changelog/` into the next
version. The [changelog files decision](../decisions/20261206-changelog-files.md)
records the design.

- **Input.** The files and rules of [changelog files](#changelog-files).
- **Version.** With no version tag that `HEAD` contains, the fold releases
  `VERSION` unchanged. Otherwise `VERSION` must equal the highest such tag, and
  the highest kind among the files bumps it.
- **Output.** A dated section goes above the previous version, with the pull
  request number from the merge that added each file after each bullet's first
  paragraph. A bullet whose first paragraph already ends in `(#N)` keeps it and
  gets no other, and a file added outside a pull request merge gets no number.
  `--write` stores the version in `VERSION`, `Cargo.toml`, `Cargo.lock`, and
  the extension manifests, whatever version they held, and deletes the folded
  files.
- **Refusals.** The fold stops before any change when `CHANGELOG.md` still has
  an Unreleased section or already a section for the new version, when
  `changelog/` is a link or holds another name, a link, or an invalid file,
  when a release file is a link, or when the clone is shallow.

```bash
python3 -B -m automation.release.fold
python3 -B -m automation.release.fold --write
```

## Cutting a release

The cutter only reads the repository and rewrites files. Committing, tagging,
and pushing stay outside it, so a dry run is safe. Run these module commands from
the repository root:

```bash
python3 -B -m automation.release.cut_release
python3 -B -m automation.release.cut_release --write
```

`--write` dates `CHANGELOG.md` and stores the new version in `VERSION`,
`Cargo.toml`, `Cargo.lock`, and any extension manifests. It leaves the changes
uncommitted. `CHANGELOG.md` has no Unreleased section, so when the merged pull
request descriptions it reads hold no Changelog entry, the cut finds nothing to
release, exits successfully, and changes nothing. A description entry makes
`--write` fail, because no Unreleased heading is left to date, and so does a
failed read of the descriptions. Until the version workflow
replaces it, as the [changelog files decision](../decisions/20261206-changelog-files.md)
plans, files in `changelog/` wait without a release.
On a push to `main`, the auto-release workflow does the same thing and then
commits, tags, and pushes, but only when `RELEASE_TOKEN` is set. The release
commit and tag are pushed atomically: if either ref is rejected, neither
advances. Without that token the workflow reports that nothing was released.

The tag push runs the release workflow, which publishes the matching changelog
section as GitHub release notes. It does not build or publish images. Pushing
a `v*` tag by hand uses that same notes path.

Pull request descriptions are read only when `GITHUB_REPOSITORY` and a token
are present and `gh` is installed. A local dry run otherwise uses only the
Unreleased section, and it says so. When collecting descriptions, an API error
or incomplete metadata stops the cut before release files are changed. An HTTP
404 skips a commit reference that does not identify a pull request. Each response
provides both the description and labels, so a failed label read cannot silently
ignore `skip-changelog`.

```bash
python3 -B -m automation.release.notes 0.1.0
```

That command prints one dated section and fails when the section is missing.

## Builds

The diagnostics status reports `version` from the declared product version and
`commit` from `RAICHO_COMMIT`. Compose passes that argument into the server
image. `make images`, which the `deploy-` targets run, sets it to
the full `HEAD` commit, with a `-dirty` suffix when tracked files have uncommitted
changes. A `RAICHO_COMMIT` set in the environment takes precedence:

```bash
make images
```

Building with Compose directly leaves it unset unless you pass it, and the commit
is then `unknown`, which the page shows as the version alone. The value is
compiled in, so each new commit recompiles the workspace crates but not their
dependencies, as the [runtime stack decision](../decisions/20261130-foundation-runtime-stack.md#rust-builds) describes.

The commit text must fit in 80 characters, which a full git object name does.
The page rejects a longer value.
