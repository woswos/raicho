# Containerize code quality tools

- Status: accepted
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

Contributors and CI need the same checks for the repository guards, the
JavaScript showcase, the accepted Rust and TypeScript foundation, and the
Markdown that holds most of the repository's rules, without installing each
language toolchain on the host. While nothing checked Markdown, review rounds
found its structure defects by hand, such as code fences that did not close,
stray blank lines, and unaligned tables. The description guard and the
`compact-docs` link checker each needed CommonMark rules written by hand.

This record consolidates and replaces 20261018-containerized-code-quality.md
and 20261130-markdown-quality.md. Barkin Simsek approved the consolidation on
2026-11-30.

## Decision

- **Image.** Use one pinned Docker tooling image locally and in GitHub Actions.
  Keep repository guards and their regression tests in that image.
- **Code tools.** Use ShellCheck and shfmt for Bash, Ruff and Ruff format for
  Python, Clippy and rustfmt for Rust, and ESLint with typescript-eslint and
  Prettier for JavaScript and TypeScript. Use TypeScript's compiler for type
  checking.
- **Markdown tools.** markdownlint-cli2, pinned in `package.json`, lints every
  discovered `.md` file with `.markdownlint-cli2.jsonc` as `make lint-markdown`,
  part of `make lint`. Prettier formats the same files as `format-markdown` and
  `format-check-markdown`, part of `make format` and `make format-check`. Prose
  wrapping is preserved, and code inside fences is left as written.
- **Markdown rules.** Every markdownlint rule applies except line length and the
  first-line heading rule. The README may use the HTML elements of its logo
  block.
- **Markdown parsing.** Repository tools that read Markdown, the description
  guard and the `compact-docs` link checker, parse it with markdown-it-py
  instead of by hand. The guard job installs it from the hashed tooling lock.
- **Modes.** Checks mount sources read-only. Formatting is a separate writable
  command. CI checks formatting without rewriting files.
- **Exclusions.** Do not add commit hooks or a Python type checker, and do not
  format generated assets or vendor files. Font provenance under
  `assets/brand/fonts/` stays verbatim, outside both Markdown tools, as
  `.prettierignore` keeps it.

## Consequences

- **Prerequisite.** Docker and Compose are the shared tooling prerequisite.
  Tool versions and configurations stay with the image and lockfiles.
- **Markdown.** Markdown defects fail `make lint` locally and in CI instead of
  reaching review. Tables are aligned, and list continuation lines take
  Prettier's indentation. Adopting the formatter changed 19 files without
  changing how any of them renders.
