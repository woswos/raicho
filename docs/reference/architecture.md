# Architecture

The [foundation decision](../decisions/20261017-thunderbird-first-foundation.md)
records the accepted product constraints. The
[SQLite decision](../decisions/20261018-sqlite-application-state.md) selects
application-state storage. The
[foundation plan](../planning/active/20261017-thunderbird-first-foundation.md)
is the specification for components, the connector, persistence, containers,
and implementation stages. This document separates the existing prototype
from that target.

## Current state

- **Services.** Docker Compose runs a Rust server and an independently built
  Thunderbird container.
- **Server.** The server serves the Preact browser client and initializes
  SQLite with backend configuration and keys derived from the connector token.
  Its status reports the [product version](versioning.md) and the build commit.
- **Thunderbird.** Thunderbird owns a separate profile volume. Its internal
  display starts without a viewer, and a local override enables browser and
  native VNC administration.
- **Networks.** Separate Compose networks prevent Raicho from reaching
  Thunderbird's administrative listeners. Both retain provider internet access.
- **Thunderbird extension.** The image includes a TypeScript extension with a
  persistent background page and generated enterprise policy. It is inactive
  without managed configuration. With provisioned credentials it connects
  outbound through a fixed Nginx gateway to a separate Rust WebSocket listener.
  The gateway is the only path between the two services.
  [Network isolation](runtime.md#network-isolation) describes its networks.
- **Browser login.** The browser displays authenticated connection status. One
  offline-provisioned password signs browsers in. For browser login, SQLite
  keeps the password's hash instead of the password, session token digests, and
  the theme preference.
- **Mail browsing.** Session-protected routes list accounts, mailboxes, and
  message summaries and read one message, and they reject state changes from
  any origin other than `RAICHO_PUBLIC_ORIGIN`. The server sends those requests
  to the extension, which answers them through Thunderbird's read-only mail
  APIs. A message body travels as base64 chunks that the server pulls and joins
  in memory. The browser shows accounts, mailboxes, paginated summaries, and a
  message's headers and plain text, and keeps them only in memory.
- **Mail compatibility fixture.** A separate test-only extension and disposable
  GreenMail deployment exercise mail API compatibility. A fixed SMTP/IMAP fault
  proxy and test controller run on an internal network with a fresh fictional
  profile. These Python helpers share the development tooling image.
  Thunderbird uses its normal runtime image with read-only mounts for the mail
  test extension and profile setup code.
- **Production XPI.** The production XPI reads accounts, mailboxes, and message
  summaries but cannot compose, send, or change mail, and it has no probe
  commands. See the [versioned compatibility matrix](mail-api-compatibility.md)
  for observed behavior and the native consent and draft-editing gates.
- **Connector contract.** The [connector contract](connector-contract.md)
  provides a shared control schema, generated Rust/TypeScript bindings, and
  bounded decoders under `protocol/rust/` and `protocol/typescript/`, used by
  the server and production extension. It carries authentication, heartbeat,
  and read-only mail requests, and every frame after the handshake carries a
  MAC under a per-session key.
- **Mail backend.** The session task is the only socket writer: mail backend
  callers queue requests to it and await replies. The server's `mail` module
  defines a backend-neutral contract, and its connector backend scopes every
  handle to the session generation. The separate mail probe remains a test
  artifact.
- **Credentials.** Offline credential commands run through the operational
  wrapper in `deploy/credentials/`, whose steps are server subcommands. Only the
  one-off provisioner and Thunderbird receive read-only raw tokens, and ordinary
  server startup never imports them. The
  [credential procedure](../operations/connector-credentials.md) covers
  locking, token files, and recovery.
- **Runtime.** The [runtime reference](runtime.md) describes endpoints,
  storage, migrations, image packaging, and configuration.
- **Showcase.** The existing showcase in `assets/brand/` remains a separate
  static concept with fictional in-memory messages.
- **Tooling.** Shared Docker tooling runs language, application, coverage, and
  repository checks, and packages the Python mocks and drivers used by
  disposable tests. Component-specific builders and acceptance drivers live
  with their sources. Cross-component build dispatch, connector/runtime
  acceptance, and shared development commands live in responsibility-based
  `automation/` packages, while protocol generation belongs to
  `protocol/generator/`. The
  [shared test image decision](../decisions/20261130-compose-layout-and-sql-quality.md#tooling-image)
  records that boundary. Fixtures and runtime tests live beside their owning
  components, as described in [project structure](project-structure.md#test-code).
- **Dependencies.** Dependabot proposes monthly version updates. The
  [dependency update runbook](../operations/dependency-updates.md) lists the
  pins that stay manual.
- **SQL.** SQLFluff checks standalone production SQL embedded into the Rust
  executable, with the same tooling image locally and in CI. See the
  [Compose and SQL decision](../decisions/20261130-compose-layout-and-sql-quality.md).

```mermaid
flowchart LR
    Browser[Preact browser client] -->|Session cookie| Server[Rust HTTP server]
    Server --> State[(SQLite metadata)]
    Login[Offline login command] --> State
    Provisioner[Offline credential command] --> State
    Token[Private host token] --> Provisioner
    Token --> Thunderbird
    Admin[Optional local browser or VNC desktop] -.-> Display[Internal display]
    Display --> Thunderbird[Thunderbird]
    Thunderbird --> Profile[(Thunderbird profile)]
    Thunderbird -->|Accounts, folders, summaries, messages| Extension[Packaged extension]
    Extension -->|WebSocket| Gateway[Fixed internal gateway]
    Gateway --> Listener[Rust connector listener]
    Listener --> State
    Listener -->|Connection diagnostics| Server
    Server -->|Read-only mail requests| Listener
```

## Target architecture

One Rust application server serves a TypeScript browser client and its API. A
TypeScript extension inside Thunderbird connects outbound to that server. Docker
Compose runs the server and Thunderbird as separate services with separate
volumes. One person owns each deployment. SQLite runs inside the Rust process
and stores application state in the Raicho volume.

Thunderbird owns messages, accounts, provider credentials, drafts, and filters.
Raicho keeps login, preferences, and connector credentials in SQLite, and does
not persist mail or run a second filter engine. The browser talks to a Raicho mail
contract. Thunderbird-specific objects stay in the extension adapter.

HTML bodies, attachments, search, mail changes, and compose are still missing.
They will use the same gateway and control transport as the read-only requests.

The foundation plan holds the target component diagram, storage rules, backup
requirements, and stage gates. The
[mail API compatibility matrix](mail-api-compatibility.md) records mail API limitations.
Runtime diagnostics derive connector status from authenticated sessions and
heartbeats, never from a profile file or desktop listener.

## Status

- **Accepted decisions.** Language choice, Docker deployment, single-user
  scope, Thunderbird ownership, SQLite application storage, and
  [product versioning](../decisions/20261130-product-versioning.md) are
  accepted decisions.
- **Runtime stack.** The
  [runtime stack decision](../decisions/20261130-foundation-runtime-stack.md)
  selects Axum, Tokio, SQLx, the initial SQLite configuration, and the
  independently built Thunderbird image.
- **Connector listener.** The
  [direct connector listener decision](../decisions/20261026-thunderbird-connector.md#listener)
  keeps Axum for the public listener and accepts connector WebSockets with
  tokio-tungstenite.
- **Connector plan.** The
  [connector plan](../planning/done/20261018-foundation-stage-two-connector.md)
  selects MV2 packaging, managed configuration, a fixed internal gateway, and a
  versioned authenticated protocol. The mail compatibility fixture and control
  contract have separate implementations.
- **Implemented.** Credential persistence, offline provisioning, production
  control transport, gateway, and connection diagnostics are implemented. So
  are browser login, the session-protected mail routes, plain-text reading over
  chunked transfers, and the Thunderbird adapter that answers them.
- **Tests.** Route tests use a mock backend, and adapter tests use a mock
  Thunderbird API. Browsing acceptance runs the routes, connector, and adapter
  together against fictional GreenMail mail. Dedicated CI jobs run the source
  and unattended acceptance commands described in the
  [acceptance record](connector-acceptance.md).
- **Showcase.** The static showcase remains a design reference.

[Build, test, and generate](build-test-generate.md) describes the development
commands.

See [project invariants](../contributing/key-conventions.md) and the
[architecture update rule](../contributing/workflow.md#design-changes-and-completion).
