# Foundation runtime

Raicho provides diagnostics, persistent application initialization, browser
login, and an authenticated connection to the packaged Thunderbird extension.
Session-protected routes list accounts, mailboxes, and message summaries, and
read one message's plain text, through a backend-neutral contract. Later mail operations are planned in the
[foundation plan](../planning/active/20261017-thunderbird-first-foundation.md).

See [architecture](architecture.md) for ownership,
[runtime decision](../decisions/20261130-foundation-runtime-stack.md) for choices,
[local operation](../operations/local-runtime.md) for startup and fixture checks,
and [build commands](build-test-generate.md) for source validation.

## Images and storage

`deploy/raicho/Dockerfile` builds browser assets and the Rust executable in
separate stages. Its Debian runtime includes the executable, selected brand
assets, compiled web files, and an explicit HTTP health probe. Its build-context
allowlist excludes profile data, repository metadata, and unrelated artwork.

`deploy/thunderbird/Dockerfile` builds directly from Debian. It installs the
official Mozilla archive, Xvfb, Openbox, DBus, and optional noVNC/websockify support.
Its supervisor starts Thunderbird without a viewer, terminates the other children
if a required child exits, and forwards shutdown. The health check verifies
processes and the internal display. A desktop HTTP response alone is insufficient.
These modules live beside the image recipe in `deploy/thunderbird/` as
`runtime.py`, `supervisor.py`, `policy.py`, `managed_settings.py`, and
`health_check.py`. The image installs them as the `/opt/raicho/thunderbird/`
package and runs `python3 -m thunderbird.runtime` and
`python3 -m thunderbird.health_check`. The
operational credential wrapper lives in `deploy/credentials/`, with its tests
under `tests/`. Its token-file and live-check services run the
`raicho-server connector files` and `connector wait` subcommands from the server
image. The [credential runbook](../operations/connector-credentials.md) documents
their use.

`raicho-server connector` takes one of these subcommands:

| Subcommand                                         | Effect                                                                                         |
| -------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `init --token-file PATH`                           | Enrolls the token in `PATH` as the first credential                                            |
| `rotate --token-file NEW --current-token-file OLD` | Replaces the active credential `OLD` with `NEW`                                                |
| `verify --token-file PATH`                         | Succeeds only when `PATH` holds the active credential                                          |
| `reactivate --token-file PATH`                     | Enrolls a new token after revocation                                                           |
| `revoke`                                           | Revokes the credential                                                                         |
| `status`                                           | Prints `connector: <state>`, where the state is `unconfigured`, `active`, or `revoked`         |
| `wait`                                             | Waits up to 90 seconds for an authenticated connection with a heartbeat                        |
| `files init\|rotate\|reactivate DIRECTORY`         | Prepares a pending token and prints `pending`, or prints `current` when no new token is needed |
| `files publish DIRECTORY`                          | Makes the pending token current and keeps any old one as previous                              |
| `files finish DIRECTORY`                           | Removes the previous token after a rotation                                                    |
| `files check DIRECTORY`                            | Succeeds only when the directory holds a current token alone                                   |

The database subcommands read `RAICHO_DATA_DIR`, and `wait` polls `raicho:8080`.

`raicho-server login` takes `init`, `reset`, `revoke`, or `status`. `init` and
`reset` read the password from standard input and drop only one final line feed,
and `reset` and `revoke` end every
browser session. The [login runbook](../operations/browser-login.md) runs them
through `compose.login.yaml`.

Base images use digests, support packages use the 20261018 Debian snapshot, and
downloaded application assets use checksums. Installed OS packages are recorded
in `/opt/raicho/packages.tsv` inside the Raicho and Thunderbird images. Runtime
support is Linux amd64.

`deploy/gateway/Dockerfile` pins an Nginx Alpine image by digest.
Its routing configuration lives in `deploy/gateway/nginx.conf`. It writes no access
log and sends warnings and errors to standard error, which `docker compose logs`
shows. The connector token never crosses the gateway, so its logs cannot contain it.
The gateway runs as UID/GID 10001 with a read-only root, bounded temporary storage,
no data or secret mounts, and no published port.

| Service       | Named volume       | Container path                               |
| ------------- | ------------------ | -------------------------------------------- |
| `raicho`      | `raicho-data`      | `/var/lib/raicho`                            |
| `thunderbird` | `thunderbird-data` | `/config`, with profile at `/config/profile` |

The runtime Compose project defaults to `raicho`. Each additional deployment
needs its own project name and distinct host ports. The `deploy-` Make targets
read `RAICHO_PROJECT`, then `COMPOSE_PROJECT_NAME`, as
[credential setup](../operations/connector-credentials.md#setup-and-commands)
describes. A direct `docker compose` command ignores `RAICHO_PROJECT` and needs
`-p <name>` or `COMPOSE_PROJECT_NAME`. Compose prefixes volume names with the project name. Neither service
mounts the other's data. Both run as UID/GID 10001, with read-only roots and
temporary storage in `/tmp`. New named volumes inherit the image directory ownership. SQLite and
Thunderbird profiles require local filesystems and exclusive instance ownership.

For bind mounts, prepare separate empty directories owned by UID/GID 10001 and
mode 0700, then replace the corresponding volume sources in a local override.
Do not point tests at a personal profile or share paths between deployments.
External Thunderbird mail directories require their own explicit mounts.

## HTTP and configuration

| Path                                     | Meaning                                                                              |
| ---------------------------------------- | ------------------------------------------------------------------------------------ |
| `/health/live`                           | HTTP process responds                                                                |
| `/health/ready`                          | Initialization succeeded and the application database responds                       |
| `/api/status`                            | Readiness, product version, build commit, database status, and connector diagnostics |
| `/api/session`                           | `POST` signs in, `GET` reports the session, and `DELETE` signs out                   |
| `/api/preferences`                       | `GET` and `PUT` the deployment's theme                                               |
| `/api/mail/accounts`                     | Accounts and their identities                                                        |
| `/api/mail/accounts/{account}/mailboxes` | One account's mailboxes                                                              |
| `/api/mail/mailboxes/{mailbox}/messages` | The first page of a mailbox's message summaries                                      |
| `/api/mail/cursors/{cursor}`             | The next page of summaries                                                           |
| `/api/mail/messages/{message}`           | One message's headers, plain text, attachment list, and notices                      |
| `/`                                      | Static browser client                                                                |

`HEAD` on the first summary page, cursor, and message routes answers `405` with
`Allow: GET`, because those `GET` requests issue or consume single-use cursors or
read a whole message from Thunderbird.

`/api` and `/health` responses use `Cache-Control: no-store`. Page files use
`no-cache`, so browsers revalidate them after an upgrade, because their names carry
no version. Every response sends `Content-Security-Policy: default-src 'self';
base-uri 'none'; form-action 'none'; frame-ancestors 'none'; object-src 'none'`,
`X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`, so the page
runs only its own files and cannot be framed. Unknown API paths and missing assets
return 404, including `/connector/v1` on this listener. Stopping Thunderbird does
not make Raicho unready. Backend status is `unconfigured`, `disconnected`,
`connected`, `revoked`, or `unavailable`. Diagnostics include the current session
generation, accepted heartbeat count, and a fixed error code, never a token or
raw socket error. The browser client polls status every 15 seconds while visible
and shows the connection beside every view.

The client is a Preact page bundled into `main.js`. It signs in, applies the theme
preference, lists each account's mailboxes with special folders first, and shows
summaries newest first with a button for older pages. Choosing a summary opens a
reading pane with the headers, the plain text, and notices, which replaces the
lists behind a back button at narrow widths, where keyboard focus moves into the
pane, also when the window narrows, and back to the summary. A busy read is retried once. Opening another message,
closing the pane, or leaving the view abandons the read in progress, and a moved
or deleted message, or one a reconnect made stale, asks for its mailbox to be chosen again to reload the list before it is reopened, instead of offering a retry. Loading, empty, error, stale, and disconnected states each have their
own message, and an open message stays visible while Thunderbird is disconnected. A stale mailbox or cursor
offers a reload instead of reusing the old handle, and a reconnect reloads the
mailboxes. Mail lives only in the page's memory, and signing out discards it.
Sign-out finishes only when the server confirms it. Otherwise the view stays
signed in and explains the failure. The
client uses no browser storage or service worker, which ESLint enforces.

[`protocol/schema/status.schema.json`](../../protocol/schema/status.schema.json)
is the response contract, including the 503 body that reports `unavailable` when
the application database does not respond. The server's HTTP tests validate real
responses against it, the page validates every response with a generated
validator, and the connector acceptance check reads its expected members from it.
When the database is unavailable, the page still shows the connector state. See
the [status contract decision](../decisions/20261026-protocol-contracts.md#status-api).

`version` is the declared product version. `commit` is `RAICHO_COMMIT` when the
image was built with that argument, and `unknown` otherwise. The browser client's
footer shows the version alone when the commit is unknown, beside the SQLite
version or a notice that the database is unavailable. See
[versioning](versioning.md).

`RAICHO_BIND` defaults to `0.0.0.0:8080` inside the container,
`RAICHO_DATA_DIR` to `/var/lib/raicho`, and `RAICHO_WEB_DIR` to
`/usr/share/raicho/web`. Compose publishes Raicho on host loopback using
`RAICHO_PORT`, default 8080.

`RAICHO_PUBLIC_ORIGIN` is the browser origin, which Compose defaults to
`http://localhost:${RAICHO_PORT}`. Startup drops a scheme's default port, as
browsers do, so `RAICHO_PORT=80` gives `http://localhost`. It rejects a path, an
IP address host in another form than the canonical one browsers send, or an
`http` origin whose host is not loopback. Health and status routes are
public. `POST /api/session` signs in without a cookie, and logout succeeds without
a current session. The other session, preference, and mail routes require the
session cookie that sign-in sets, and answer `401` with
`{"error":"unauthenticated"}` without it. Every `/api` request other than `GET` or
`HEAD` must carry that exact `Origin`, and `Sec-Fetch-Site: same-origin` when it
sends that header, or it fails with `forbidden_origin`.
Each one except the logout `DELETE`, which has no body, must also send a JSON
content type, or it fails with `invalid_request`. Sign-in and preference writes read
at most 8 KiB of body, and a larger body fails with `invalid_request`, as does a mail
route path that is not UTF-8.
[`protocol/schema/api.schema.json`](../../protocol/schema/api.schema.json) defines
every document these routes return, and errors carry an enumerated code in the
body `{"error":"<code>"}` with this HTTP status:

| Code                                                                                | Status |
| ----------------------------------------------------------------------------------- | ------ |
| `invalid_request`                                                                   | 400    |
| `unauthenticated`, `invalid_password`                                               | 401    |
| `forbidden_origin`                                                                  | 403    |
| `stale_handle`, `stale_cursor`                                                      | 409    |
| `unsupported`                                                                       | 422    |
| `rate_limited`, with `Retry-After` in seconds                                       | 429    |
| `backend_failed`                                                                    | 502    |
| `login_unconfigured`, `storage_unavailable`, `backend_disconnected`, `backend_busy` | 503    |
| `backend_timeout`                                                                   | 504    |

The production mail backend sends each mail request to the connected extension,
as the [connector contract](connector-contract.md#requests) describes. Route tests
run against a mock backend instead.

Mail routes pass opaque handles to the backend. A summary page replaces the
backend's cursor with a random 32-character lowercase hex cursor that only its own
session can use once, and a session keeps at most 4 of them among 16 overall,
each for 5 minutes. Logout drops that session's cursors, and a page request that
fails drops the cursor it used. Both ask the backend to close the backend cursors
without waiting for it, so the close is best effort and may not happen. Mail in a response is never written to
SQLite or logs. The [login runbook](../operations/browser-login.md) covers
cookies, expiry, and HTTPS.

`RAICHO_CONNECTOR_BIND` defaults to `0.0.0.0:8082` and serves only the internal
WebSocket route `/connector/v1`. Compose never publishes it. Authentication and
transport bounds are defined in the [connector contract](connector-contract.md).

`RAICHO_ADMIN_ENABLED=true` starts remote desktop support. Only
`compose.admin.yaml` enables it. It publishes noVNC on loopback port
`RAICHO_ADMIN_PORT`, default 6080, and x11vnc on loopback port `RAICHO_VNC_PORT`,
default 5900, for native viewers. This administrative interface has no application
authentication or VNC password. Keep it local, close it by recreating Thunderbird
without the override, and use the Raicho page for diagnostics. The
[administration decision](../decisions/20261130-foundation-runtime-stack.md#administration) records
the second port. For use from another computer, the
[login runbook](../operations/browser-login.md#origin-and-https) documents the reverse
proxy procedure. End-to-end verification of remote operation is part of the operations
work in the [foundation plan](../planning/active/20261017-thunderbird-first-foundation.md#stages).

## Extension installation

The image builds the extension from `extension/` and installs its versioned XPI
through `ExtensionSettings`. The stable ID is `connector@raicho`. Runtime startup
generates `/tmp/raicho-runtime/policies.json` atomically with mode 0600 under a
0700 directory. The normal Thunderbird policy path is a baked symlink to it.
The policy preserves `DisableAppUpdate`, uses `force_installed`, and disables
extension background updates. Image updates own the XPI version. It also sets
`mail.server.default.check_all_folders_for_new` as a default, not locked,
preference, so the periodic check of an account that checks for new mail and
keeps the default covers every known IMAP folder, and Trash only when its folder
properties enable the check. An account that sets the preference to false checks
only INBOX and marked folders. The
[synchronization decision](../decisions/20261103-mail-synchronization.md) explains why.

Without connector configuration the extension is inactive. The credentials override
sets `RAICHO_CONNECTOR_ENDPOINT` and `RAICHO_CONNECTOR_TOKEN_FILE` together.
The runtime reads a 64-character lowercase hexadecimal token from that file and
provides endpoint/token through managed storage. Partial or invalid configuration
fails before Thunderbird starts. Neither value is baked into an image or XPI.
The [credential procedure](../operations/connector-credentials.md) provisions
the production token and SQLite keys. The credentials override mounts the
file into Thunderbird and selects `ws://gateway:8081/connector/v1`.
Managed policy is read at startup. Thunderbird does not support managed-storage
change events, so policy changes require restarting Thunderbird. The credential
wrapper force-recreates it. The connector retries every failure except an
authenticated `session_replaced`, which stops it until Thunderbird restarts, as the
[credential procedure](../operations/connector-credentials.md#a-connector-that-stops-retrying)
describes.

The production MV2 extension shares the [declared product version](versioning.md)
and uses the `storage`, `accountsRead`, and `messagesRead` permissions. Its
persistent background authenticates, answers heartbeat, and lists accounts,
mailboxes, and message summaries for read-only requests. It has no compose, send,
move, or delete permission. No probe code enters the production XPI. The
[production connector check](connector-acceptance.md#production-connector) covers
installation, managed policy, restart, and a same-profile upgrade.

## Network isolation

Raicho and the smoke driver use the project-scoped `application` bridge network.
Thunderbird uses a separate `thunderbird` bridge network. Both use Docker's
default NAT isolation and retain internet egress, but Raicho cannot reach
Thunderbird's container IP or administrative listener. Do not join the two
services to a shared network or enable direct routing around this boundary.
The gateway joins only the internal `connector-application` network, shared with
Raicho, and the internal `connector-thunderbird` network, shared with
Thunderbird. It has no egress, and Docker never forwards its DNS queries to
outside resolvers. See the
[network decision](../decisions/20261026-thunderbird-connector.md#network-isolation).
It accepts an exact WebSocket upgrade
at `/connector/v1` and forwards to `raicho:8082`. Alternate paths, queries, methods,
and arbitrary destinations are rejected. Docker DNS is re-resolved so a changed
Raicho IP requires no gateway recreation. HTTP access logs are disabled.

The administrative override publishes both of its ports only on host loopback.
Inside the container, websockify and x11vnc listen on every interface, which
Raicho cannot reach. Use Docker Engine 28 or newer, since older versions have a
[localhost publication limitation](https://docs.docker.com/engine/network/port-publishing/).
The [disposable checks](../operations/local-runtime.md#disposable-automated-checks)
verify loopback access to each port, denial from Raicho to the actual Thunderbird
IP, and listener closure after removing the override.

## SQLite initialization and migrations

The application opens `raicho.sqlite3`, with its WAL and shared-memory files in
the same directory. SQLx uses a single connection, WAL, FULL synchronous mode,
foreign keys, and five-second busy/acquire timeouts. These waits do not establish
a general SQL execution deadline. Never hold a connection while awaiting a mail
backend. The instance lock stays held for the process lifetime.

The connector migration records backend configuration and credential state.
The browser login migration adds the password's Argon2id hash, session token
digests with their creation, use, and expiry times, and the theme preference. No
mail data is stored. Add versioned SQL files under
`server/migrations/` with the feature that uses them, following the
[sequential filename convention](../coding/coding-standards.md#source-filenames),
and list each one in `server/src/persistence/migrations.rs` with its version and
the file name's description. The server embeds them without SQLx's compile-time
macros, which would build a second copy of SQLite. A unit test fails when a file
is missing from that list, and another pins the checksums of applied migrations.
Name their tables, columns, indexes, views, and triggers in
[snake_case](../coding/coding-standards.md#database-names).
Embedded migration changes trigger recompilation. Do not rename, renumber, or
edit an applied migration, including formatting or whitespace, because SQLx
checks its version and checksums its bytes. Format new migrations before
applying them. Missing versions,
checksum changes, failed migrations, and invalid databases prevent startup.
A failed migration rolls back itself and its bookkeeping, not previously
successful migrations in that batch. The application never resets a failed database.

Production queries live in `server/queries/` and are embedded with `include_str!`
at compile time. They need no runtime SQL file mount. SQL linting and formatting
are described in [tooling conventions](../coding/linting-and-formatting.md).

Upgrade a disposable profile/database before replacing a real installation.
Stop the server before copying the complete state directory, including journal
files, unless using a supported consistent SQLite snapshot. Stop Thunderbird
before copying its complete profile and external mail directories. Image rollback
does not reverse database or profile migrations. Automated restore procedures
are planned in the [foundation plan](../planning/active/20261017-thunderbird-first-foundation.md).
