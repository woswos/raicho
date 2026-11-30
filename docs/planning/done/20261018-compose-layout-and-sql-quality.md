# Compose layout and SQL quality

## Goal

Group Compose configurations under `compose/` and check SQLite source with the
same Docker tooling locally and in CI. Existing foundation work is preserved
as separate prerequisite commits in the requested pull request.

## Approach

Move all five Compose files together, resolve build contexts and checkout mounts
relative to their new directory, and name the default runtime project `raicho`.
Explicit project overrides isolate separate deployments and disposable CI runs.
The maintainer accepts fresh volumes and requires no compatibility or migration.

Install SQLFluff 4.4.0 and hash-pinned dependencies in the shared tooling image.
Use a single SQLite/raw configuration for linting and formatting. Check owned
`.sql` files through existing Git discovery. Formatting checks parse and format
temporary copies, comparing bytes without changing sources. Extract the four
production queries to `server/queries/` with compile-time Rust embedding so
the checker covers actual application SQL. Test fixture strings remain inline.

## Open questions

None blocking. Both stages, the validation below, commits, and a new GitHub PR
were explicitly authorized on 2026-10-18. Foundation stages after stage 1 remain
outside this work.

## Stages

- [x] Stage 1: Group Compose files.
      Outcome: shipped in #1 (`eae671b`), choices in the [Compose and SQL decision](../../decisions/20261130-compose-layout-and-sql-quality.md), and #5 later moved the files under the [repository layout decision](../../decisions/20261130-compose-layout-and-sql-quality.md).
- [x] Stage 2: Add SQL linting and formatting.
      Outcome: shipped in #1 (`eae671b`), choices in the [Compose and SQL decision](../../decisions/20261130-compose-layout-and-sql-quality.md).

## Validation

From the repository root, validate each Compose configuration with
`docker compose -f compose/<file>.yaml config --quiet`, using the runtime base
before admin/test overrides and the tooling base before the CI override.

```bash
docker compose -f compose/compose.tools.yaml build
docker compose -f compose/compose.tools.yaml run --rm check \
  make lint format-check typecheck test-tooling test-server
docker compose -f compose/compose.yaml build
git diff --check
```

Apply necessary formatting through the writable Docker service only. Check
documentation links and stale root Compose paths. Exercise the existing
[disposable runtime procedure](../../operations/local-runtime.md) for HTTP
checks, recreation, and SQLite/profile persistence. Clean up only that
test project's resources. The CI lint job uses the same aggregate targets.

## Notes

- [Foundation plan](../active/20261017-thunderbird-first-foundation.md): prerequisite runtime.
- [Compose and SQL decision](../../decisions/20261130-compose-layout-and-sql-quality.md): accepted choices.
- [SQLFluff](https://pypi.org/project/sqlfluff/4.4.0/): selected release.
- [SQLFluff CLI](https://docs.sqlfluff.com/en/stable/reference/cli/): check and format behavior.
