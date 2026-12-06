### Added

- The diagnostics page shows the product version, and the build commit when the
  image records one. (#3)
- Show Thunderbird connection status and failure reasons on the diagnostics page
  and in `/api/status`. (#7)
- Connect Thunderbird to Raicho through a packaged extension that authenticates
  with a challenge-response handshake, then signs and verifies every later frame,
  and answers heartbeats. (#8)
- Run a fixed internal gateway that is the only network path between Raicho and
  Thunderbird. (#8)
- Provision, rotate, revoke, and reactivate the connector credential offline
  with `deploy/credentials/connector.bash`. (#8)
- Start, stop, enroll, and remove a local deployment with the `make deploy-`
  targets. (#11)
- Record the Git commit in runtime images built with `make images`. (#11)
- Send a content security policy and other security headers on every server
  response. (#12)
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
- Browser login API: set the password with `make deploy-login-init`, then sign
  in with `POST /api/session` on `RAICHO_PUBLIC_ORIGIN` (default
  `http://localhost:8080`). (#27)
- The Thunderbird connector reads accounts, folders, and message summaries for
  the browser, with the read-only `accountsRead` and `messagesRead`
  permissions. (#28)
- A browser mailbox view for signing in, choosing an account and mailbox, and
  paging through message summaries. (#29)

### Changed

- Run the deployment with `docker compose` from the repository root. The
  Compose files moved out of `compose/`. (#5)
- Log gateway errors to standard error. (#12)
- The Thunderbird extension logs a warning to Thunderbird's console when a
  connection or reply fails, without the endpoint, token, or error text. (#16)
- Thunderbird now checks every IMAP folder it knows for new mail on its periodic
  check, not only INBOX. (#24)
- The connector protocol is now version 2, so upgrade the Raicho and Thunderbird
  images together. (#25)

### Fixed

- Deployment targets that start services refuse a project that an interrupted
  acceptance run marked, because `make clean` would remove it. (#38)
- `make clean` removes leftover images of every acceptance suite, including
  suites with hyphenated names. (#40)

### Security

- The connector handshake checks a proof the same way whether or not a
  credential is active, so its timing no longer shows whether one exists. (#15)
- Update ctutils to 0.4.4 under the connector's HMAC and SHA-2 crates. It fixes
  non-constant-time mask generation and `u128` comparisons (RUSTSEC-2026-0385).
  (#23)
