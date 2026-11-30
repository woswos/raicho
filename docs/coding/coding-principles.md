# Coding principles

Engineering principles for Raicho. Concrete syntax and naming rules live in
[coding standards](coding-standards.md).

## Simplicity

Prefer code that is easy to read, debug, and change. Fix causes rather than
symptoms. Start with the smallest useful implementation and add complexity only
when a requirement calls for it.

- **Scope.** Before writing, list every place the change must reach: callers,
  tests, fixtures, configuration, and exports. Finish all of them.
- **Moved code.** Code that moves keeps its error handling and validation.
- **Known limits.** Mark a deliberate shortcut with
  `shortcut: <the limit>, <the condition that calls for the full version>`.
- **Checks.** Non-trivial logic, such as a branch, loop, parser, or security
  path, leaves the smallest runnable check that fails when the logic breaks.
- **Never cut.** Validation at trust boundaries, error handling that prevents
  data loss, security, and accessibility stay, however small the change.

## Errors

Surface failures at their source with enough context to act. Do not swallow
errors or hide useful diagnostic information behind broad catch-all handlers.
Keep private mail and credentials out of diagnostics.

## Reuse

Use existing utilities and established local patterns before adding alternatives.
Decompose behavior into focused functions and design boundaries for testing.
Prefer the standard library. Justify a new dependency and prefer maintained
projects with an established community. Never depend on a sibling checkout
path, such as a `../other-repository` reference. CI and fresh clones lack it.
Prefer a Git submodule with a relative URL.

## Consistency

Give each rule one source. Generate vocabularies and limits that several
languages share from `protocol/`, pin shared algorithms with one test vector
that every implementation runs, and keep a single implementation of each
validation rule. Operational commands run from runtime images. The tooling
image is for development and tests only.

## Collaboration

Raise unclear requirements and material design alternatives before proceeding.
Keep changes independently reviewable and ground decisions in the actual code.
