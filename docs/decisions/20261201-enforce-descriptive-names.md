# Enforce the single-letter name ban in every language

- Status: accepted
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

- **Unchecked rule.** The [coding standards](../coding/coding-standards.md#naming-and-structure)
  ban single-letter names with no exception, but no check enforced the ban.
  `server/src/error.rs` declared `Result<T>`, and the typify output in the
  generated Rust contract held 73 single-letter parameters (`D`, `e`, and `f`).
- **Options for the gap.** The ban could exempt generic type parameters and
  generated code, or the code could follow the rule. The maintainer chose to
  rename and then to enforce the rule in CI.
- **Missing linter rules.** Clippy, ESLint, and SQLFluff have rules for name
  length. Ruff and ShellCheck do not.

## Decision

- **Rust.** Clippy's `min_ident_chars` lint denies single-letter names for
  every workspace member, and `clippy.toml` removes its default exceptions.
- **JavaScript and TypeScript.** ESLint's `id-length` rule allows only `_`, and
  `@typescript-eslint/naming-convention` rejects single-letter type parameters.
- **SQL.** SQLFluff's `AL06` rule needs table aliases of at least two
  characters.
- **Python and Bash.** `lint-python` and `lint-bash` read each source's syntax
  tree, from Python's own parser and from `shfmt --to-json`, and fail on any
  single-letter binding. Reading text with patterns would break the
  [automation principle](../coding/coding-principles.md#automation).
- **Generated Rust.** The protocol generator renames typify's single-letter
  parameters and stops generation on any single-letter binding it cannot rename
  safely, so a typify upgrade fails at generation, not later in Clippy.

## Consequences

- **Coverage limits.** SQL column aliases and quoted `let` expressions in Bash
  stay unchecked, because no rule or syntax tree exposes them.
  [Linting and formatting](../coding/linting-and-formatting.md#single-letter-names)
  lists what each check covers.
- **Generator upkeep.** A typify upgrade that emits a new single-letter name
  needs a new entry in the generator's replacement table.
- **Same pull request.** The pull request that adds these checks also widens
  `make clean`'s disposable image pattern, which the
  [acceptance project guard decision](20261130-refuse-unmarked-acceptance-projects.md)
  describes.
