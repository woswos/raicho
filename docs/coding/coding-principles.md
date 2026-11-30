# Coding principles

Engineering principles for Raicho. Concrete syntax and naming rules live in
[coding standards](coding-standards.md).

## Simplicity

Prefer code that is easy to read, debug, and change. Fix causes rather than
symptoms. Start with the smallest useful implementation and add complexity only
when a requirement calls for it.

- **Scope.** Before writing, list every place the change must reach: callers,
  tests, fixtures, configuration, and exports. Finish all of them. For a bug,
  search every caller first and fix the cause once, in the shared code.
- **Moved code.** Code that moves keeps its error handling and validation.
- **Known limits.** Mark a deliberate shortcut with
  `shortcut: <the limit>, <the condition that calls for the full version>`.
  Within an approved plan, ship the small version, name what it leaves out, and
  ask about the rest. When the user asks for the full version, build it without
  arguing again. A shortcut never leaves a caller, test, or fixture unfinished.
- **Checks.** Non-trivial logic, such as a branch, loop, parser, or security
  path, leaves the smallest runnable check that fails when the logic breaks: an
  assertion-based self-check or one small test in the owning suite. Add no new
  framework or fixture unless asked. A trivial one-liner needs no test.
- **Never cut.** Validation at trust boundaries, error handling that prevents
  data loss, security, and accessibility stay, however small the change.
- **Need first.** Before anything else, ask whether the change needs to exist.
  Then follow the order in [reuse](#reuse).
- **No speculative structure.** No interface with one implementation, factory
  for one product, configuration for a value that never changes, or scaffolding
  for later. Deletion beats addition, and boring beats clever.
- **Equal options.** When two options are the same size, take the one that
  is correct on more edge cases.

## Errors

Surface failures at their source with enough context to act. Do not swallow
errors or hide useful diagnostic information behind broad catch-all handlers.
Keep private mail and credentials out of diagnostics.

## Reuse

Take the first option that fully works: what the repository already has, then
the standard library or platform, then an installed dependency, and only then
the minimum new code. Platform features come before code, such as a native
`<input type="date">` over a picker library, CSS over JavaScript, or a database
constraint over application code. A one-liner that needs decoding is not short.
When two options both work, take the higher one and move on. Prefer a language's native API over
shelling out to a command, and say why each candidate does or does not apply. Follow
established local patterns. Never add a dependency for a few lines. Justify a new one and prefer maintained projects
with an established community. Decompose behavior into focused functions and
design boundaries for testing. Never depend on a sibling checkout
path, such as a `../other-repository` reference. CI and fresh clones lack it.
Prefer a Git submodule with a relative URL.

## Automation

Prefer code over manual steps. When a guard, a Make target, or a script can
check a rule or do a step, put it there, and have the document or skill name
the command instead of asking a person or an agent to do it by hand. Read
structured text, such as Markdown, JSON, YAML, or TOML, with a parser the
repository already uses, never with patterns or line matching. Repository
tools read Markdown with markdown-it-py. A reader that still matches lines
moves to the parser when it is next changed.

## Consistency

Give each rule one source. Generate vocabularies and limits that several
languages share from `protocol/`, pin shared algorithms with one test vector
that every implementation runs, and keep a single implementation of each
validation rule. Credential and login commands run from runtime images. The
tooling image is for development and tests, and also runs the `deploy-health`
and `deploy-clean` helpers.

## Collaboration

Raise unclear requirements and material design alternatives before proceeding.
Keep changes independently reviewable and ground decisions in the actual code.
