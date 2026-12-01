# Coding standards

These rules apply to the application, static showcase, and repository tooling.
The [foundation decision](../decisions/20261017-thunderbird-first-foundation.md)
selects Rust for the server and TypeScript for the browser client and Thunderbird
extension. The server uses Axum/Tokio and SQLx. The browser client uses Preact
components written in TSX, as the
[browser UI framework decision](../decisions/20261103-browser-ui-framework.md)
records. See
[architecture](../reference/architecture.md) for the accepted direction and
implementation status.

## Naming and structure

Use descriptive English words and properly segmented identifiers. Segment the
words of an all-lowercase identifier correctly rather than relying only on
camelCase boundaries. Never use
single-letter names. The rule covers loop counters, error values, and
temporaries, for example `index` not `i` and `error` not `e`. A bare `_` for a value that is
never read is not a name. `make lint` enforces the rule, as
[single-letter names](linting-and-formatting.md#single-letter-names) describes.
Use `referenceURI` in existing JavaScript lower-camel identifiers, `ReferenceURI`
for exported PascalCase names, and `reference_uri` in Python. Prefer full words
over unexplained abbreviations, while retaining standard protocol acronyms.

Use lower camel case for JavaScript variables/functions, upper snake case for
Bash variables, and snake case for Python identifiers. Use `mock`, not `fake`,
when naming test doubles. Name helper scripts and modules after their role
within their directory, which already supplies the project and component. Do not
repeat the project name or the directory name, as in
`automation/repository/check_pr.py`, `automation/acceptance/connector/checks.py`,
or `extension/build.mjs`. Their locations follow the
[automation placement guide](../reference/project-structure.md#automation).
Python modules that run inside containers are packages too, such as
`deploy/thunderbird/policy.py` and `mailprobe/tests/probe/driver.py`, so the same
rule applies there. See the [helper naming decision](../decisions/20261026-naming-conventions.md#helper-files)
and the [repository layout decision](../decisions/20261130-compose-layout-and-sql-quality.md).
Document filenames follow
[documentation organisation](../contributing/documentation-organisation.md#naming).

Keep files focused on one concern. Split them by functionality at approximately
150 lines or when they hold multiple concerns, unless stronger existing
conventions apply. Keep search, navigation, and review mapped to one concern.
File locations follow the [repository placement rules](../reference/project-structure.md#placement-rules).

## Source filenames

Use lowercase `snake_case` source filenames across languages, such as
`status_poller.ts` and `count_migrations.sql`. Separate words with one underscore.
Numeric prefixes are allowed. Files directly in `server/migrations/` use a
unique four-digit sequence starting at `0000`, followed by a descriptive
snake_case name, such as `0000_connector_credentials.sql`. Increment the
sequence for each new migration, without using a date. The source naming guard
checks the format and rejects duplicate versions. See the
[migration naming decision](../decisions/20261026-naming-conventions.md#migrations).

The naming guard covers Rust (`.rs`), Python (`.py`, `.pyi`), Bash (`.sh`, `.bash`
and extensionless shell scripts), JavaScript (`.js`, `.mjs`, `.cjs`, `.jsx`),
TypeScript (`.ts`, `.tsx`, `.mts`, `.cts`), SQL (`.sql`), HTML (`.html`), and
CSS (`.css`). Extensions must also be lowercase.

Conventional suffixes are allowed after a snake_case stem: `.test` and `.spec`
for JavaScript/TypeScript, `.d` for TypeScript declarations, `.config` for
JavaScript/TypeScript tool configuration, and `.module` for CSS. Preserve
Python's `__init__` and `__main__` module names, `.eslintrc.js`, `.eslintrc.cjs`,
`.prettierrc.js`, `.prettierrc.cjs`, and `.prettierrc.mjs`. Additional tool-required
exceptions belong in the guard and its tests, rather than a general exemption
for dotted filenames.

The guard checks tracked and non-ignored untracked paths. Tracked names with
source extensions are checked even when missing from the worktree. Extensionless
scripts require a readable shell shebang. Stage a rename to remove its old name
from the index before running it. Dependency/build directories and historical
references use the [tooling exclusions](linting-and-formatting.md#scope-and-enforcement).
Documentation, configuration data, and artwork filenames retain their
existing naming conventions. See the
[decision](../decisions/20261018-source-filename-convention.md) for rationale.

## Directory names

Use ASCII lowercase letters and digits only for every owned directory name
inside the repository, so each name matches `[a-z0-9]+`. Join words without separators,
such as `mailprobe`. This includes source, documentation,
and asset directories. Skill directories use kebab-case instead, as the
[skill rules](../contributing/documentation-organisation.md#skills) define.
The exact reserved tool paths `.agents`,
`.github`, and `.github/PULL_REQUEST_TEMPLATE` are exceptions. Their other
descendants follow the normal rule.

The directory guard checks parents of tracked and non-ignored untracked paths,
including tracked paths missing from the worktree. Stage directory renames before
running it so removed names leave the index. Dependency/build directories and
historical references use the [tooling exclusions](linting-and-formatting.md#scope-and-enforcement).
The [directory naming decision](../decisions/20261026-naming-conventions.md#directories)
records the rationale and migration.

## Database names

Name every table, column, index, view, and trigger in lowercase `snake_case`:
lowercase letters and digits in words separated by one underscore, with a
letter first and at least two characters, such as `connector_credentials.stored_key`. Never quote an identifier
to admit spaces, capitals, or a leading digit. `make lint-repo` applies
`server/migrations/` in order to an in-memory SQLite database and checks every
name the migrations introduce. Each failure names the migration that introduced it.
SQLite's own `sqlite_` objects and the SQLx `_sqlx_migrations` table are not
created by migrations and are outside the rule. See the
[database naming decision](../decisions/20261026-naming-conventions.md#database-identifiers).

## Comments and prose

Default to no comments. Explain only a non-obvious reason, not the code itself,
architecture narration, or roadmap state. Guard headers explain why the check
exists.

Prose in documentation, skills, commit messages, pull requests, issues, and
comments and replies on issues and pull requests follows these rules. Syntax inside code and commands is exempt.

- **Punctuation.** No em dashes or semicolons. Use periods, commas, or
  parentheses instead. Arrows (→) are fine.
- **No participial tails.** Never attach a comma plus verb-ing clause, as in
  "The guard failed, blocking the merge." Use a separate sentence, a relative
  clause, or a prepositional phrase. This rule also covers comments and
  messages in code.
- **Bullets.** Prefer short bullets under bold labels over dense paragraphs.
- **Sentence case.** Capitalize only the first word and proper nouns in
  headings, titles, and sentences.
- **Abbreviations.** Spell them out in prose, such as repository rather than
  repo. Keep established technical and product names, such as HTTP, CI, and
  GitHub. "PR" (pull request) and "ADR" (architecture decision record) are
  also allowed. When it is unclear whether a technical acronym counts, ask.

## Current language idioms

Use semantic HTML, accessible controls, and the existing CSS/JavaScript style
within each showcase file. Keep demo data in its separate module. Avoid new
runtime dependencies for these static pages. New application framework choices
need a design decision first.

Repository guards are Python module entry points. Use standard-library APIs for
JSON, file paths, and structured Git process arguments. Do not evaluate
user-controlled text as code. Module invocation follows the
[automation guide](../reference/project-structure.md#automation). Root and
event-path handling follows
[build, test, and generate](../reference/build-test-generate.md#checks-and-formatting).

Bash tooling uses `set -euo pipefail`, braces around parameter expansions, and
upper-snake-case variables. Check commands inside explicit conditionals when
aggregating failures.

Each guard prints `FAIL:` diagnostics to stderr and exits nonzero on failure.
Report actionable messages identifying the path or condition.

Rust uses edition 2024, snake_case functions/modules, and PascalCase types.
Propagate failures with context rather than panicking in application paths.
Keep SQLite operations inside persistence modules and HTTP payloads separate
from database implementation details. Use temporary fixture databases in tests.
Production SQL belongs in `server/queries/*.sql` and is embedded at compile
time with `include_str!`. Keep migration SQL in `server/migrations/` and preserve
the [migration invariants](../reference/runtime.md#sqlite-initialization-and-migrations).
Use the [SQL tooling conventions](linting-and-formatting.md) for style.

Browser TypeScript in `web/src/` uses strict checking and explicit `.js`
imports for emitted ES modules. Write views as Preact components in TSX.
Validate JSON at the boundary and bound asynchronous
polling. ESLint enforces two rules there:

- **No browser storage.** Mail must not persist in the browser, so the client
  never uses `localStorage`, `sessionStorage`, IndexedDB, or the cache APIs.
- **No raw HTML.** Render mail text as JSX text, which Preact escapes. Never
  use `dangerouslySetInnerHTML`, `innerHTML`, `document.write`, or another raw
  HTML sink.

Test logic modules with Node's built-in runner.

## Error messages

Use concise sentences describing the failed operation and useful context.
Follow existing error-format conventions within a subsystem. In log and error
format strings, put the error value last: the description, then the context
fields, then the error, as in
`warn!("failed to accept connection, will retry in {delay:?}: {error}")`. Never include
account secrets or private message content. General error-handling principles
live in [coding principles](coding-principles.md#errors).
