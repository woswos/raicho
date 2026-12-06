# Versioning

Raicho has one product version. The changelog decides when it changes, and a
tag named `vMAJOR.MINOR.PATCH` is a release. The
[versioning decision](../decisions/20261130-product-versioning.md) records why.

## See also

- [Git and pull requests](../contributing/git-and-pull-requests.md) covers the
  changelog text expected in a pull request.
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

## Changelog entries

`CHANGELOG.md` follows Keep a Changelog. Entries wait under `## [Unreleased]`
until a release dates them.

A pull request can instead put its entries in a `## Changelog` section of its
description. Use one of these headings: Added, Changed, Deprecated, Removed,
Fixed, Security. A bullet under that heading becomes the release note, with
the pull request number added after its first paragraph when the release is
cut. A bullet carries everything its list item holds, such as a nested list or
a second paragraph. It must start at the left margin and with text.
HTML comments outside bullets, a heading that lists several kinds separated by
`|`, a bullet that starts with `TODO:`, and anything else that is not a bullet
are ignored. A comment written inside a bullet stays part of that entry, so
keep notes for reviewers outside the bullets.

Each entry goes in exactly one of those two places. The release cut joins the
`CHANGELOG.md` entries with the entries collected from merged descriptions, and
merges entries of the same kind under one heading. Under a kind heading,
`## [Unreleased]` may hold only bullets that start at the left margin. A
paragraph, a subheading, a code block, or an indented bullet there stops the
cut with an error that names the heading, because
joining free text with collected bullets can change what it means. Text a
bullet holds, such as a nested list or a fenced example, is fine.

A merged description stays a release note until the next cut, so an entry
must still hold when that release ships. When a later pull request makes an
entry wrong while the old pull request has not shipped in a release yet, which
includes every pull request before the first release, fix it in one of two
ways. A released entry stays as it is, and the later
change gets its own entry. Every push to `main` can cut a release, including
the merge of the later pull request, so do the last step right before that
merge, with no other merge in between and no Auto release run in progress or
queued:

- **Edit the description.** Edit the merged description that holds the entry.
  The cut reads the edited text, unless the old pull request carries
  `skip-changelog`, so move the entries in that case. Move them too when the
  later pull request changes shipping code and has no entry of its own,
  because its changelog guard then needs the `CHANGELOG.md` change.
- **Move the entries.** In the later pull request, move every entry of the
  old description that still ships to `CHANGELOG.md`, corrected where needed,
  and drop the ones that never will. With the user's approval, as the
  [CI trigger rule](../contributing/workflow.md#implement-and-verify)
  requires, label the old pull request `skip-changelog`. The cut then ignores
  all of the old description's entries.

If the later merge does not happen, undo the description edit, or remove the
label if this correction added it, before any other merge, and repeat the step
when the merge is retried.

Anything an operator can notice needs an entry. The changelog guard,
`automation/repository/check_changelog.py`, treats these paths as shipping:

- Rust sources in `server/src/` and `protocol/rust/src/`.
- SQL in `server/queries/` and `server/migrations/`.
- TypeScript, JavaScript, and CSS in `web/src/`, and HTML, CSS, and SVG in
  `web/public/`.
- TypeScript and JavaScript in `protocol/typescript/src/`.
- Manifests and TypeScript, HTML, and CSS sources under `extension/`.
- Every file under `deploy/`, which holds the image recipes, runtime code
  and configuration, and the credential wrapper.

Paths in a `tests/` directory, names ending in `_tests.py` or `_test.rs` or
containing `.test.`, `.dockerignore` filters, and Markdown files never ship. The
root Compose files, documentation, repository tooling, and tests need no entry.
The mail probe in `mailprobe/` is a test artifact outside these paths, so its
manifest and source are exempt. The `skip-changelog` label skips the check when
a change is genuinely invisible. Any update to `CHANGELOG.md` in the same pull
request also satisfies the check.

Write `Unreleased` entries against the last release, not the branch history.
Describe what an operator gains, loses, or must do differently. Do not record
moves, renames, or refactors that happen entirely within the pull request,
because no release ever contained the earlier state. The kinds chosen also set
the version bump, so a feature listed only under Changed ships as a patch.

Added or Removed selects the next minor version. Every other kind selects the
next patch. A major bump is never inferred. Ask for it with
`python3 -B -m automation.release.cut_release --major` or the major-release
workflow, which requires the confirmation text `MAJOR` and must be dispatched on
`main`.

## Folding changelog files

`automation.release.fold` turns the files in `changelog/` into the next
version. The [changelog files decision](../decisions/20261206-changelog-files.md)
records the design. The changelog guard does not ask for these files yet, and
no workflow runs the fold yet, because the auto-release workflow still runs
the cut below. Entries still follow the rules above, and the fold refuses to
fold files while `CHANGELOG.md` has an Unreleased section.

- **Names.** A file is `changelog/<stem>.<kind>.md`. The stem is the branch
  name with every `/` replaced by `-`, in ASCII letters, digits, `.`, `_`, and
  `-`, at most 100 characters. The kind is `patch`, `minor`, or `major`.
- **Content.** Kind headings at level three, such as `### Added`, with bullets
  at the left margin that start with text, and at least one bullet. Text before
  the first heading, other headings at any depth, text between bullets, `TODO:`
  bullets, HTML, reference definitions, links and images without an `http`,
  `https`, or `mailto` URL, and a bare `@name` outside a code span fail. So does
  any character other than letters, marks, digits, punctuation, symbols, and
  ordinary spaces, also when an entity spells it. The bullets move into
  `CHANGELOG.md` and the GitHub release notes, so hidden text must not. A file
  holds at most 32 KiB and must be UTF-8.
- **Version.** With no version tag that `HEAD` contains, the fold releases
  `VERSION` unchanged. Otherwise `VERSION` must equal the highest such tag, and
  the highest kind among the files bumps it.
- **Output.** A dated section goes above the previous version, with the pull
  request number from the merge that added each file after each bullet's first
  paragraph. A bullet whose first paragraph already ends in `(#N)` keeps it,
  and a file added
  outside a pull request merge gets no number. `--write` stores the
  version in `VERSION`, `Cargo.toml`, `Cargo.lock`, and the extension
  manifests, whatever version they held, and deletes the folded files.
- **Refusals.** The fold stops before any change when `CHANGELOG.md` still has
  an Unreleased section or already a section for the new version, or when
  `changelog/` is a link or holds another name, a link, or an invalid file.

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
uncommitted. On a push to `main`, the auto-release workflow does the same thing
and then commits, tags, and pushes, but only when `RELEASE_TOKEN` is set. The
release commit and tag are pushed atomically: if either ref is rejected, neither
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
