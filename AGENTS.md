# Raicho agent instructions

Raicho is a browser interface for Thunderbird. Its containerized foundation
provides a Rust/SQLite server and a Preact browser client alongside Thunderbird.
Its packaged extension connects through an authenticated control protocol,
reports connection health, and answers read-only requests for accounts, mailboxes,
message summaries, and plain-text messages, which the browser client shows after
sign-in. HTML bodies, attachments, search, and mail changes are still planned.

Read the documents below before working in this repository. The `@` lines are
file references. If your agent does not expand them automatically, open each
file explicitly. Rules live in these topic documents, not in this entry point.
The always-loaded workflow covers planning, implementation, and documentation updates.

## Always loaded

@docs/contributing/working-agreement.md
@docs/contributing/workflow.md
@docs/contributing/key-conventions.md
@docs/coding/coding-principles.md
@docs/reference/architecture.md

## Open when the task needs them

- Git branches, commits, pull requests, and issues: `docs/contributing/git-and-pull-requests.md`
- Documentation placement: `docs/contributing/documentation-organisation.md`
- Review findings, process improvements, and compaction: `docs/contributing/review-and-maintenance.md`
- Repository layout, automation, and placement rules: `docs/reference/project-structure.md`
- Commands, and starting, stopping, or killing local processes: `docs/reference/build-test-generate.md`
- Shared Rust/TypeScript protocol sources: `docs/reference/connector-contract.md`
- CI and pull request guards: `docs/reference/ci-cd.md`
- Coding and naming conventions, and prose rules for docs, commits, pull requests, and issues: `docs/coding/coding-standards.md`
- Formatters and linters: `docs/coding/linting-and-formatting.md`
- Shared skills `compact-docs`, `execute-doc-housekeeping`, `execute-plan-stage`, `orchestrate-pull-requests`,
  `prepare-branch-merge`, `review-branch`, `review-plan-doc`, `verify-against-design`, `write-evergreen-doc`, and `write-plan-doc`: when the
  harness does not list them, read `SKILL.md` in the skill's directory under `.agents/skills/`.
  [Precedence](docs/contributing/working-agreement.md#precedence) covers personal skills with the same name.
