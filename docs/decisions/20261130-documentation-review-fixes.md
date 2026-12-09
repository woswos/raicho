# Guard documentation links and tighten the shared workflow

- Status: accepted, amended by `20261205-dependabot-version-updates`, `20261206-changelog-files`, and `20261208-automatic-coderabbit-reviews`
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

A review of the documentation and the shared skills on `main` found 54 defects
after two pull requests moved the skills and consolidated the decision records.
Several had one cause each.

- **Links.** Nothing in `make lint-repo` checked Markdown links. The only
  checker was a script inside the `compact-docs` skill, although two other
  skills told agents that `make lint-repo` verified links.
- **Record headers.** Two accepted records had been partly replaced by later
  ones and carried no marker, and nothing checked a record's Status, Date, or
  the records its Status names.
- **Always-loaded size.** The workflow document held 2,193 of the 4,495 words
  every agent loads, and three of its sections serve review rounds, process
  proposals, and compaction.
- **Design threshold.** "Non-trivial" had no test, and most implementation
  pull requests named a decision record instead of a design.
- **Reviewer waits.** `prepare-branch-merge` carried its polling loops inline
  and assumed CodeRabbit reviews only on request, while it also reviews when a
  pull request is marked ready and on each push.
- **Release notes.** The release cut joined the changelog file and the
  collected descriptions without merging headings of the same kind.
- **Repository settings.** Three documented labels did not exist, and `main`
  required no status check.

This record amends `20261130-adopt-shared-workflow`,
`20261130-containerized-code-quality`, and `20261130-product-versioning`.

## Decision

- **Link guard.** `automation.repository.check_links` runs under
  `make lint-repo` and fails on a relative link or image that does not
  resolve, or an anchor on a Markdown target that names no heading, as
  [linting and formatting](../coding/linting-and-formatting.md#scope-and-enforcement)
  describes. It parses with markdown-it-py, and the `compact-docs` skill no
  longer carries its own script.
- **Record guard.** `automation.repository.check_decision_records` runs under
  `make lint-repo` and checks the header rules of the
  [decision guide](README.md#conventions).
- **Immutability.** Accepted records change only in status and links.
  Compaction removes whole replaced records, and a surviving record still
  changes only in status and links. A
  consolidated record is dated by its consolidation and names the files it
  replaced. The maintainer granted a one-time exception to correct the Deciders
  line of four records to the decider's name.
- **On-demand rules.** The review findings, process improvement, and compaction
  rules live in [review and maintenance](../contributing/review-and-maintenance.md),
  which `AGENTS.md` names but does not load. The workflow keeps a pointer.
  `AGENTS.md` also names the shared skills and where to read them.
- **Design threshold.** A design pull request comes first when a change adds a
  component or subsystem, changes the connector protocol, the browser API
  contract, or the persisted schema, or is planned as more than one
  implementation pull request. Any other change that is not Markdown-only is
  one implementation pull request with a decision record.
- **Reviewer waits.** `make pr-wait-coderabbit` and `make pr-wait-kilo` hold
  the polling loops, with fixed bounds and one result line each.
  `prepare-branch-merge` reads CodeRabbit's standing verdict before it requests
  a review, and runs the design check before it marks a pull request ready.
- **Defined terms.** "Repository collaborators" means an `authorAssociation`
  of `OWNER`, `MEMBER`, or `COLLABORATOR`. The process improvement trigger no
  longer counts "an earlier session's notes", because the repository
  configures no place for them. A `process` issue is the cross-session record.
- **Automation first.** A step or check that code can do belongs in a guard, a
  Make target, or a script, and tools read Markdown with a parser instead of
  patterns, as the [coding principles](../coding/coding-principles.md#automation)
  state. The release code, the pull request reference reader, and the `AGENTS.md`
  reference guard read Markdown through markdown-it-py.
- **Documentation reviewer.** `review-branch` gains a documentation dimension.
- **Skill examples.** The `add-*` skill `examples` rule is removed, because no
  such skill exists.
- **Release notes.** The release cut merges entries of the same kind from both
  sources under one heading. An entry belongs in exactly one of the two places.
  The merge parses the written entries with markdown-it-py, which all three
  release workflows install from the hashed tooling lock. A kind section of
  the written body may hold only bullets at the left margin, and anything
  else stops the cut, because joining free text with bullets can change its
  meaning.
- **Repository settings.** The labels `skip-design-check`, `skip-test`, and
  `skip-coverage-check` exist. `main` requires every job of the
  `Repository checks` and `Pull request guards` workflows as a status check,
  besides one approving review and resolved conversations.

## Consequences

- **Broken links fail locally and in CI.** A document move must repoint its
  inbound links in the same change.
- **A status marker that names a record that does not exist fails
  `make lint-repo`.** A missing marker does not, so review still has to catch a
  record that a later one amends.
- **Agents load about 680 fewer words every session** and must open the
  on-demand document before acting on a review finding.
- **A skipped job counts as passed.** A pull request with a skip label or a
  Markdown-only change merges with the jobs it skips. A draft cannot merge,
  and marking it ready runs the jobs it skipped. A stuck or flaky required job
  blocks merges until it is rerun or the setting changes.
- **The wait targets exist only on branches that contain them.** Merge
  preparation rebases onto `main` first, so an older branch gains them there.
