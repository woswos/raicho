# Version the product from the changelog

- Status: accepted, amended by `20261130-documentation-review-fixes`, `20261201-workflow-linting`, and `20261206-changelog-files`
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

This record consolidates 20261018-product-versioning.md and
20261026-skip-changelog-label.md. Barkin Simsek approved the consolidation on
2026-11-30.

- **Starting point.** Raicho reported `0.1.0` from the Cargo workspace with no
  tag, changelog, or rule for when that number changes.
- **Extension format.** A Thunderbird extension manifest version has three
  numeric components, each from 0 to 65535 with no leading zeros.
- **Needs.** The product needs one changelog, a semantic version chosen from
  the kind of change, and a release from `main` only when an operator can
  notice something. Major bumps stay a human decision. The release commit and
  the tag stay separate from any build that publishes artifacts.
- **Label naming.** The other labels that turn checks off, such as
  `skip-design-check` and `skip-test`, use the `skip-` prefix.

## Decision

- **Declared version.** The declared product version is the Cargo workspace
  package version. Extension manifests must match it.
- **Changelog.** `CHANGELOG.md` is the release record. Pull request
  descriptions can carry the same entries. Added or Removed entries select the
  next minor version. Any other entry selects the next patch. `--major` is the
  only way to bump the major version. The first release is `0.1.0` while no
  version tag exists.
- **Skip label.** The `skip-changelog` label lets a pull request skip the
  changelog entry check. The pull request guard and release-note collection
  recognize only that name. The GitHub label was renamed from `no changelog`
  rather than recreated, so pull requests that carried it keep it.
- **Release cut.** `automation/release/cut_release.py` calculates the next
  version and, with `--write`, dates the changelog and stores the version in the
  manifests and Cargo lockfile. It does not commit, tag, or push.
- **Release workflows.** GitHub Actions workflows commit, tag, and push when
  `RELEASE_TOKEN` is configured. A tag push publishes GitHub release notes from
  the changelog. These workflows do not publish container images or binaries.
- **Reported version.** The server reports the declared version and the build
  commit. Image builds record `RAICHO_COMMIT`. An unset commit is `unknown`.

## Consequences

- **One number.** One number identifies the server and the packaged extension.
  The extension format rules out pre-release suffixes, so development builds
  keep the last declared version and distinguish themselves by commit.
- **Idle cuts.** Automatic cuts stay idle until a `RELEASE_TOKEN` can push to
  `main` and push tags.
- **Label.** Workflow files do not create the `skip-changelog` label. A pull
  request labeled with the old name no longer skips the check.
- **Missing section.** A release with no changelog section fails before notes
  are published.
- **Future work.** Image publication remains future work.
