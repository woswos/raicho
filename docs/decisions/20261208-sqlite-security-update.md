# Bundle SQLite 3.54.1

- Status: accepted
- Date: 2026-12-08
- Deciders: Barkin Simsek

## Context

The [runtime stack decision](20261130-foundation-runtime-stack.md) bundles
SQLite through libsqlite3-sys 0.37.0, which ships SQLite 3.51.3. The
[scheduled audit](20261205-scheduled-dependency-audit.md) reported
RUSTSEC-2026-0459 against it, a vulnerability in SQLite's C library that
libsqlite3-sys 0.39.0 fixes.

## Decision

- **Pin.** The workspace pins libsqlite3-sys 0.40.0, the latest release, which
  bundles SQLite 3.54.1. SQLx 0.9.1 accepts libsqlite3-sys below 0.41.
- **Unchanged.** SQLx, the bundle in place of Debian's system library, and the
  SQLite configuration stay as the runtime stack decision describes.

## Consequences

- **Version checks.** The server tests and runtime acceptance assert the
  bundled version, so they move to 3.54.1 with the pin.
- **Next update.** Moving past libsqlite3-sys 0.40 needs an SQLx release that
  accepts it.
