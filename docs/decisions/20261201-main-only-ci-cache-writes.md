# Save CI caches only from pushes to main

- Status: accepted
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

The [runtime stack decision](20261130-foundation-runtime-stack.md#ci) has
every image-building job read and write the GitHub Actions cache. A general
review on 2026-12-01 found the repository at GitHub's 10 GB cache cap:

- **Size.** The cache held 9.995 GiB in 3,796 entries, and the oldest entry
  had last been read three days earlier, so GitHub evicted entries constantly.
- **Pull request refs.** 4.96 GiB sat on pull request refs, 4.92 GiB of it on
  closed ones. A pull request can restore caches saved on `main` but not
  another pull request's, so these entries only served later pushes to the same
  pull request.
- **Layer writes.** Every job exported its image layers with `mode=max` on
  pull requests too. Most of those writes were intermediate server and web
  build layers, which change with every source push, so a later push rarely
  reused them. Seven jobs wrote the same `tooling` scope, four the same
  `thunderbird` scope, and three each of the `raicho` and `gateway` scopes.
- **Cargo caches.** `actions/cache` saves after any miss, so a pull request
  that changed `Cargo.lock` saved its own copy of each job's Cargo cache, 0.85
  GiB for one pull request.

## Decision

- **Image layers.** Only pushes to `main` export layers. `lint` writes the
  `tooling` scope, and `runtime-test` writes the `raicho`, `gateway`, and
  `thunderbird` scopes. Every job still reads its scopes, so pull requests
  start from the layers of `main`.
- **Cargo caches.** Jobs restore with `actions/cache/restore` and save with
  `actions/cache/save` only on pushes to `main` that missed the exact key.
- **No cleanup workflow.** Pull requests write nothing, so nothing needs
  deleting when one closes.

`mode=min` on pull requests was rejected. The tooling image installs its
Python and npm dependencies in its final stage, so a pull request that changes
those lockfiles would still write those layers on every push.

## Consequences

- **Size.** Measured before this change, a normal push to `main` wrote 10 to
  80 MiB of layers, and a lockfile merge wrote 330 to 680 MiB. `main` held
  5.04 GiB, under the cap without pull request entries.
- **Lockfile pull requests.** A pull request that changes a Dockerfile or a
  lockfile rebuilds those layers on every push. Measured on `main` merges, a
  `Cargo.lock` change took the application image step from about 40 seconds
  to 134 to 147 seconds per acceptance job. An npm and pip lockfile change
  took the tooling step from 21 to 56 seconds to 47 to 92 seconds. A
  `Cargo.lock` pull request's Cargo jobs also start from the older Cargo cache
  of `main` on every push. On the `Cargo.lock` merge, that took `lint` from 145
  to 185 seconds. Drafts skip the acceptance jobs.
- **Existing entries.** Entries already on closed pull request refs stay until
  GitHub evicts them or the maintainer deletes them.
