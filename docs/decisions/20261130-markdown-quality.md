# Lint and format Markdown

- Status: accepted
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

Most of the repository's rules live in Markdown: agent instructions, skills,
decision records, plans, and references. The
[code-quality decision](20261018-containerized-code-quality.md) kept Prettier
off Markdown, so nothing checked these files. Review rounds kept finding
Markdown structure defects by hand, such as code fences that did not close,
stray blank lines, and unaligned tables. The description guard and the
`compact-docs` link checker each needed CommonMark rules written by hand.

## Decision

- markdownlint-cli2, pinned in `package.json`, lints every discovered `.md`
  file with `.markdownlint-cli2.jsonc` as `make lint-markdown`, part of
  `make lint`.
- Prettier formats the same files as `format-markdown` and
  `format-check-markdown`, part of `make format` and `make format-check`. Prose
  wrapping is preserved, and code inside fences is left as written.
- Every markdownlint rule applies except line length and the first-line
  heading rule. The README may use the HTML elements of its logo block.
- Font provenance under `assets/brand/fonts/` stays verbatim, outside both
  tools, as `.prettierignore` already keeps it.
- Repository tools that read Markdown, the description guard and the
  `compact-docs` link checker, parse it with markdown-it-py instead of by hand.
  The guard job installs it from the hashed tooling lock.

This amends the Markdown boundary of the
[code-quality decision](20261018-containerized-code-quality.md).

## Consequences

Markdown defects fail `make lint` locally and in CI instead of reaching review.
Tables are aligned, and list continuation lines take Prettier's indentation,
which changed 19 files without changing how any of them renders.
