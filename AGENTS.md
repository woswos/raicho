# Raicho agent instructions

Raicho is a browser interface for Thunderbird. Its containerized foundation
provides a Rust/SQLite server and a Preact browser client alongside Thunderbird.
Its packaged extension connects through an authenticated control protocol,
reports connection health, and answers read-only requests for accounts, folders,
and message summaries, which the browser client lists after sign-in. Message
bodies and mail changes are still planned.

Read the documents below before working in this repository. The `@` lines are
file references. If your agent does not expand them automatically, open each
file explicitly. Rules live in these topic documents, not in this entry point.
The always-loaded workflow covers planning, implementation, and documentation updates.

## Always loaded

@docs/contributing/working-agreement.md
@docs/contributing/workflow.md
@docs/contributing/key-conventions.md
@docs/reference/architecture.md

## Open when the task needs them

- Git branches, commits, pull requests, and issues: `docs/contributing/git-and-pull-requests.md`
- Documentation placement: `docs/contributing/documentation-organisation.md`
- Engineering principles, before writing or changing code: `docs/coding/coding-principles.md`
- Repository layout, automation, and placement rules: `docs/reference/project-structure.md`
- Commands, and starting, stopping, or killing local processes: `docs/reference/build-test-generate.md`
- Shared Rust/TypeScript protocol sources: `docs/reference/connector-contract.md`
- CI and pull request guards: `docs/reference/ci-cd.md`
- Coding and naming conventions, and prose rules for docs, commits, pull requests, and issues: `docs/coding/coding-standards.md`
- Formatters and linters: `docs/coding/linting-and-formatting.md`
