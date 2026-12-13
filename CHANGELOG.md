# Changelog

Notable changes to Raicho. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[semantic versioning](https://semver.org/spec/v2.0.0.html). Each pull request
adds its entries as a file in `changelog/`, and a release moves
them here, as [versioning](docs/reference/versioning.md#changelog-files)
describes.

## [0.13.1] - 2026-12-13

### Changed

- The CodeRabbit wait moved from `pr_wait.py` into `pr_wait_coderabbit.py`, so `pr_wait.py` holds only the command line. Behavior is unchanged. (#95)

## [0.13.0] - 2026-12-13

### Changed

- The Dependabot coverage test fails when the `typescript` rule in `dependabot.yml` stops ignoring minor or major updates, and when an entry's cooldown is anything other than `default-days: 7`. (#93)

### Removed

- `make pr-wait-kilo` and the Kilo line of `make pr-status` are gone, because Kilo no longer reviews this repository. `make pr-status` no longer reads the pull request's top-level comments or the branch activity. (#94)

## [0.12.11] - 2026-12-09

### Changed

- Dependabot proposes the version updates of all five ecosystems in one combined pull request per monthly run, major updates included, and no longer proposes TypeScript minor updates. (#91)

## [0.12.10] - 2026-12-09

### Changed

- `make pr-wait-coderabbit` ends on a CodeRabbit `COMMENTED` review of the head that has a body. `make pr-status` names that review as CodeRabbit's verdict when the latest approval or change request does not cover the head, so a finished automatic review skips the request too. (#86)
- The cache repair commands in the build reference also cover `/cache/coverage-target`, which `make coverage` and `make check-patch-coverage` build into. (#86)
- The dependency runbook describes a Dependabot update that needs a code fix on its branch. (#86)

## [0.12.9] - 2026-12-08

### Changed

- The orchestrate skill labels question sets apart, confirms with the maintainer the reading of an answer that fits more than one set, puts every open decision into the structured question in turns the maintainer starts, copies the asked wording into relays, and sends an option the worker did not plan back for a plan. (#85)
- A message that the harness delivers from the maintainer during a turn the maintainer did not start counts as the maintainer's word for the step it names, and a maintainer sentence that another session or a tool quotes never counts. In such a turn, the orchestrator offers a one-word approval only for what its short lines show word for word. (#85)
- The orchestrator checks its own proposals and any text it puts up for approval claim by claim, or names a claim as unchecked, and on the maintainer's word for that step may change an issue's state or post an approved review bot comment. (#85)
- An option that gives a new task to a worker that already has one says that it departs from one session per task, and is never recommended. (#85)
- Every orchestrator keeps a state file that it rereads after a context summary, and a handover note records prompts and whether each answer reached a worker, so an answer no worker received is asked again. Check-ins run hourly outside review runs where the harness has a scheduler, and at each maintainer message where it has none. The worker brief names one notes folder, and a question that adds scope offers a separate pull request as one option. (#85)
- The orchestrator sends a worker one fact message with the measured state when the worker shows no progress for two checks while a step it may take is open, and measures every pull request again after a usage limit or any other gap in its turns. A route the orchestrator adds becomes a labelled option marked as not planned by the worker, and when two open pull requests change the same file, both workers get the conflicting lines from a trial merge and the maintainer gets a merge order. (#85)

## [0.12.8] - 2026-12-08

### Changed

- The browser client moves from Preact 10.29.8 to 11.2.0, with no change in behavior. (#84)

## [0.12.7] - 2026-12-08

### Changed

- The pull request rules warn that a negated closing phrase such as `does not close #12` still closes the issue, and the orchestrate skill says when a pull request leaves and rejoins the review queue. (#83)
- Review fixes prefer naming an existing rule or step over adding one, `review-branch` checks that cited targets say what the text claims, and the orchestrate skill offers "merge now, follow-up" and hands drafts over when a task moves. (#83)

## [0.12.6] - 2026-12-08

### Changed

- The server uses tokio-tungstenite 0.30, which refuses a connector WebSocket upgrade whose `Sec-WebSocket-Key` is malformed. (#81)

## [0.12.5] - 2026-12-08

### Added

- A shared `orchestrate-pull-requests` skill describes how an orchestrator session coordinates worker sessions, relays the maintainer's decisions, and keeps one review queue. (#82)

### Changed

- The workflow lets the maintainer approve marking a pull request ready by invoking `prepare-branch-merge` or by explicit approval, as the pull request rules already did. (#82)

## [0.12.4] - 2026-12-08

### Changed

- Merge preparation reviews with CodeRabbit and Kodus instead of Kilo, and the documentation covers the shared CodeRabbit allowance, the Actions policy behind bot `startup_failure` runs, and the maintainer's review of Dependabot pull requests. (#77)

## [0.12.3] - 2026-12-08

### Security

- Update the bundled SQLite from 3.51.3 to 3.54.1 through libsqlite3-sys
  0.40.0. It fixes a vulnerability in SQLite's C library (RUSTSEC-2026-0459). (#80)
- The release push refuses a release commit whose new changelog section drops, changes, or adds an entry compared with
  the changelog files it deletes. Changelog files must start each kind heading at the left margin. (#78)

## [0.12.2] - 2026-12-08

### Security

- Update serde_json to 1.0.157. It fixes skipped JSON validation when
  deserializing `RawValue` from a map (RUSTSEC-2026-0649) and a stack overflow
  when parsing untrusted input (RUSTSEC-2026-0650). (#79)
- Update url to 2.5.9 under SQLx. It fixes a stack overflow in `Url::origin()`
  on nested `blob:` URLs (RUSTSEC-2026-0592). (#79)
- Update cross-spawn to 7.1.2 under ESLint. It fixes command and argument
  injection on Windows (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh,
  GHSA-w3gc-668g-rf8f). (#79)
- Drop the minimatch override, because ESLint and typescript-eslint now accept
  minimatch 11. The lock moves to 11.0.11, which fixes `escape()` output,
  quadratic wildcard compile time, and pattern cache growth
  (GHSA-c859-jr93-m5j4, GHSA-cf2h-pxjq-68xw, GHSA-hqmv-qgp3-jx75). (#79)

## [0.12.1] - 2026-12-08

### Changed

- The mail compatibility check now reads a message that Thunderbird can fetch
  only in ranges, and fails unless that read succeeds and its attachment matches
  what was seeded. (#73)

## [0.12.0] - 2026-12-08

### Added

- Choosing a message opens a reading pane with its headers, plain text, and
  notices. Messages above 40 MiB and partial or undecryptable messages show their
  headers and a notice, and a plain body is cut at 2 MiB. At narrow widths the
  pane replaces the lists behind a back button, and keyboard focus moves with it. (#72)

## [0.11.2] - 2026-12-08

### Fixed

- A changelog file may hold a shorter fence marker line inside a longer fenced
  example, as the release push already accepts. (#75)

## [0.11.1] - 2026-12-07

### Changed

- The Thunderbird connector waits up to five seconds for a congested socket to
  drain before it reconnects, instead of reconnecting at once. (#71)

## [0.11.0] - 2026-12-07

### Changed

- Versions come only from the files in `changelog/`. The
  `automation.release.cut_release` command and the collection of changelog
  entries from pull request descriptions are gone. (#56)

## [0.10.1] - 2026-12-07

### Changed

- The connector protocol is now version 3. It adds the frames for reading a
  message and pulling its body in chunks, which later releases use. The server and
  Thunderbird images must be upgraded together, because a version 2 connector
  cannot authenticate to a version 3 server. (#70)

## [0.10.0] - 2026-12-07

### Added

- A root `VERSION` file holds the product version. The Cargo workspace and the
  extension manifests must match it. (#52)
- A push to `main` that leaves changelog entries waiting releases them as a
  version: the entries move into `CHANGELOG.md`, `VERSION` and the extension
  manifests carry the new number, and a `vX.Y.Z` tag and GitHub release follow.
  Entries from merges that land close together can share one version. (#55)

### Changed

- Every pull request adds one changelog file named after its branch, with its
  entries under Keep a Changelog headings, instead of a Changelog section in its
  description. Dependabot version updates carry `skip-changelog` instead. (#54)
- `CHANGELOG.md` lists every earlier change under the version it would have had when
  its pull request merged, from 0.1.0 to 0.9.2, and the product version continues
  from 0.9.2. (#68)

## [0.9.2] - 2026-12-05

### Fixed

- `make clean` removes leftover images of every acceptance suite, including suites with hyphenated names. (#40)

## [0.9.1] - 2026-11-30

### Fixed

- Deployment targets that start services refuse a project that an interrupted acceptance run marked, because `make clean` would remove it. (#38)

## [0.9.0] - 2026-11-29

### Added

- A browser mailbox view for signing in, choosing an account and mailbox, and paging through message summaries. (#29)

## [0.8.0] - 2026-11-29

### Added

- The Thunderbird connector reads accounts, folders, and message summaries for the browser, with the read-only `accountsRead` and `messagesRead` permissions. (#28)

## [0.7.0] - 2026-11-28

### Added

- Browser login API: set the password with `make deploy-login-init`, then sign in with `POST /api/session` on `RAICHO_PUBLIC_ORIGIN` (default `http://localhost:8080`). (#27)

## [0.6.3] - 2026-11-28

### Changed

- The connector protocol is now version 2, so upgrade the Raicho and Thunderbird images together. (#25)

## [0.6.2] - 2026-11-27

### Changed

- Thunderbird now checks every IMAP folder it knows for new mail on its periodic check, not only INBOX. (#24)

## [0.6.1] - 2026-11-02

### Security

- Update ctutils to 0.4.4 under the connector's HMAC and SHA-2 crates. It fixes
  non-constant-time mask generation and `u128` comparisons (RUSTSEC-2026-0385). (#23)

## [0.6.0] - 2026-11-02

### Added

- Publish the Thunderbird administration desktop to native VNC viewers on
  loopback port 5900, opened with `make deploy-vnc`. (#22)
- List a deployment's running containers with `make deploy-ps`. (#22)
- Check a running deployment without stopping it with `make deploy-health`, and
  read logs, restart containers, or open a shell with `make deploy-logs`,
  `make deploy-restart`, and `make deploy-shell`. (#22)
- Print every Make target with `make help`, which a bare `make` now runs. (#22)
- Open the tooling container with `make shell`, and run selected tests with
  `TEST=` for `test-python` and `test-server`. (#22)
- Check lockfiles against known security advisories with `make audit`. (#22)

## [0.5.2] - 2026-10-31

### Changed

- The Thunderbird extension logs a warning to Thunderbird's console when a connection or reply fails, without the endpoint, token, or error text. (#16)

## [0.5.1] - 2026-10-30

### Security

- The connector handshake checks a proof the same way whether or not a credential is active, so its timing no longer shows whether one exists. (#15)

## [0.5.0] - 2026-10-29

### Added

- Send a content security policy and other security headers on every server response. (#12)

### Changed

- Log gateway errors to standard error. (#12)

## [0.4.0] - 2026-10-28

### Added

- Start, stop, enroll, and remove a local deployment with the `make deploy-` targets. (#11)
- Record the Git commit in runtime images built with `make images`. (#11)

## [0.3.0] - 2026-10-27

### Added

- Connect Thunderbird to Raicho through a packaged extension that authenticates
  with a challenge-response handshake, then signs and verifies every later frame,
  and answers heartbeats. (#8)
- Run a fixed internal gateway that is the only network path between Raicho and
  Thunderbird. (#8)
- Provision, rotate, revoke, and reactivate the connector credential offline
  with `deploy/credentials/connector.bash`. (#8)

## [0.2.0] - 2026-10-27

### Added

- Show Thunderbird connection status and failure reasons on the diagnostics page
  and in `/api/status`. (#7)

## [0.1.1] - 2026-10-26

### Changed

- Run the deployment with `docker compose` from the repository root. The Compose files moved out of `compose/`. (#5)

## [0.1.0] - 2026-10-18

### Added

- The diagnostics page shows the product version, and the build commit when the image records one. (#3)
