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

- **Every language.** `make lint` rejects single-letter names in Rust,
  JavaScript, TypeScript, SQL, Python, and Bash, with an existing linter rule
  where one exists: Clippy, ESLint, and SQLFluff. The schema naming guard now
  also rejects one-letter table, column, index, view, and trigger names.
- **Syntax trees.** Ruff and ShellCheck have no such rule, so `lint-python` and
  `lint-bash` read each source's syntax tree, from Python's own parser and from
  `shfmt --to-json`. Reading text with patterns would break the
  [automation principle](../coding/coding-principles.md#automation).
- **Generated Rust.** The protocol generator renames typify's single-letter
  parameters and stops on a single-letter binding or type parameter it cannot
  rename safely.
- **One coverage list.** [Linting and formatting](../coding/linting-and-formatting.md#single-letter-names)
  lists what each check covers and its known gaps.

## Consequences

- **Known gaps.** Some forms stay unchecked. The linting reference lists them
  with the reason for each.
- **Generator upkeep.** A typify upgrade that emits a new single-letter name
  needs a new entry in the generator's replacement table.
- **Same pull request.** The pull request that adds these checks also widens
  `make clean`'s disposable image pattern, which the
  [acceptance project guard decision](20261130-refuse-unmarked-acceptance-projects.md)
  describes.
