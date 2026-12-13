# Connector contract

The connector contract defines connection control and read-only mail requests.
The production Rust listener and TypeScript extension use its generated bindings
and boundary decoders for authentication, heartbeat, and request frames. The
[acceptance record](connector-acceptance.md) describes production validation and
the [connector plan](../planning/done/20261018-foundation-stage-two-connector.md)
records the approved design.

See [architecture](architecture.md) for component boundaries and
[mail API compatibility](mail-api-compatibility.md) for the separate experiment.
Mail payloads are limited to the account, identity, mailbox, message summary,
message, and transfer chunk results below. Message bodies travel as base64 chunks
of a transfer, and fixture commands do not belong in this contract. The backend kind is an identifier, not a Thunderbird-specific type,
but `thunderbird` is its only accepted value. The connector schema accepts any
lowercase identifier, while the server's authentication, the status schema, and
the connector credential table's `CHECK` constraint fix it. A second backend needs those changes and a migration that
rebuilds the table, because SQLite cannot alter a `CHECK` constraint.

Offline [credential provisioning](../operations/connector-credentials.md)
persists one active credential or a revoked record. The Rust `Credential::parse`
boundary derives two keys from the canonical 64-character lowercase hexadecimal
token. The stored key verifies the connector's proof, and the server key signs
the server's reply and keys every later frame. A database copy alone cannot
produce a connector proof. Combined with one captured `authenticate` frame and its
challenge, though, the stored key recovers the connector key, because the proof is
that key XOR an HMAC under the stored key, and the server key derives every
session key from the public transcript. Rotate the credential when the database
may have leaked. The token never crosses the connection, and an incoming frame
never enrolls a token. See the
[handshake decision](../decisions/20261026-thunderbird-connector.md#handshake) and
the [frame authentication decision](../decisions/20261026-thunderbird-connector.md#frame-authentication).

## Sources and generated outputs

- [Schema](../../protocol/schema/connector.schema.json): Draft 7, closed tagged
  objects and local definitions only. The generation guard restricts its vocabulary.
- [Limits](../../protocol/limits.json): shared constants, including frame sizes,
  authentication deadline, heartbeat timing, nesting, the largest wire integer,
  connection and transfer budgets, message and body size limits, and the
  WebSocket close codes the server sends.
- [Diagnostics](../../protocol/diagnostics.json): the backend states and error
  codes that the status API reports, and the decoder error codes. They generate
  Rust enums, including `ContractError`, and the TypeScript `ContractErrorCode`.
  Every protocol error code must also be a backend error, and every decoder error
  a protocol error code.
- [Status schema](../../protocol/schema/status.schema.json): the `/api/status`
  response. Its state and error lists must equal the diagnostics. It generates
  the browser's `web/src/status_generated.ts` types and bundled
  `status_validator_generated.js`, and shared documents in
  `protocol/fixtures/status/` run against the Rust and browser validators.
- [Browser API schema](../../protocol/schema/api.schema.json): the JSON documents
  that the session, preference, and mail routes return, including the message
  document with its plain text. It generates the browser's
  `web/src/api_generated.ts` types and bundled `api_validator_generated.js`. The
  server's route tests check every success body against its route's document and
  every error body against `ErrorDocument`. Only HEAD requests and 204, 404, and
  405 responses may have no body. Its handles are opaque and never Thunderbird
  identifiers.
- [Shared fixtures](../../protocol/fixtures/): the same accepted/rejected frames,
  phases, expected generations, and error codes run in both languages.
- [Rust crate](../../protocol/rust/src/lib.rs): generated types and limits, and a
  boundary decoder. The decoder relies on the generated types, which enforce the
  schema's types, lengths, patterns, and unknown-field rules, and checks the rules
  they miss itself: empty `capabilities`, every integer within zero and the
  largest wire integer, and no `null` values, which Serde would read as an omitted optional member. The
  Rust fixture test also runs every shared fixture through offline `jsonschema`
  validation, which is a test-only dependency, and fails when a frame that the schema
  rejects decodes.
- [TypeScript project](../../protocol/typescript/src/decode_frame.ts): generated
  types and limits with a bundled Ajv standalone validator. No runtime Ajv,
  network schema retrieval, Node imports, or dynamic code generation is required.
- [Generation scripts](../../protocol/generator/): Python orchestration,
  JavaScript generation, and the Rust generator in `protocol/generator/src/`.

The [test layout](project-structure.md#test-code) says where each part's tests
live. The TypeScript project is private ES modules and imports no Thunderbird
APIs. The extension imports those sources directly. Its XPI preserves the compiled
`extension/src/` and `protocol/typescript/src/` paths so browser module imports
resolve inside the archive. The background page remains at the archive root.
Protocol fixtures and tests are excluded from production packaging.

Use the boundary decoder on untrusted input. Deserializing a generated type or
calling the schema validator alone does not enforce frame size, phase, generation,
duplicate-member, or parsing rules. A valid authentication frame does not prove
that its proof is accepted. Wire structs omit Rust `Debug`, and decoder errors
contain fixed codes without rejected input. The generator renames typify's
single-letter parameters, so the generated Rust differs from typify's output.

## Envelopes and direction

Every envelope carries `type` and `protocol_version: 4`. Additional members and
unknown message types are rejected. The handshake accepts an empty capability
list only. Heartbeat is mandatory connection control, not an advertised mail feature.

| Type           | Direction and phase                                   | Fields beyond the common envelope                                                                                            |
| -------------- | ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `challenge`    | Server to connector, `challenge`                      | 256-bit server nonce                                                                                                         |
| `authenticate` | Connector to server, `authentication`                 | 256-bit client nonce and proof, backend kind/version, connector version, empty capabilities                                  |
| `welcome`      | Server to connector, `handshake`                      | Server-issued generation, server signature, empty capabilities. Both sides take heartbeat timing from `protocol/limits.json` |
| `ping`         | Server to connector, `server_control`                 | Current generation, bounded positive sequence, and frame MAC                                                                 |
| `pong`         | Connector to server, `client_control`                 | Current generation, echoed sequence, and frame MAC                                                                           |
| `error`        | Server to connector, challenge, handshake, or control | Enumerated code, generation and frame MAC only after negotiation                                                             |
| `request`      | Server to connector, `server_control`                 | Current generation, request identifier, one `operation`, and frame MAC                                                       |
| `cancel`       | Server to connector, `server_control`                 | Current generation, the request identifier to abandon, and frame MAC                                                         |
| `reply`        | Connector to server, `client_control`                 | Current generation, the request identifier, one `result`, and frame MAC                                                      |

A request names one operation: `list_accounts`, `list_mailboxes` with an account
handle, `list_messages` with a mailbox handle, `continue_list` and `close_list`
with a cursor, `read_message` with a message handle and the `plain` or `html` body
kind, or `read_transfer` with a transfer handle and the offset it expects and
`close_transfer` with a transfer handle. A reply carries one result: accounts with
their identities, mailboxes, or message summaries, the last two with an optional
cursor for the next page, `closed`, a message, a chunk, or an enumerated mail
error. A message carries its headers, To and Cc recipients, the HTML state,
attachment metadata with handles, notices, truncation flags, and a transfer with
the body's size. A chunk carries its offset, padded base64 data in complete four-character groups, with zero unused bits, that decodes to at most
`maximum_transfer_chunk_bytes`, and whether it is the last. Handles, cursors, and transfers are
22-character base64url tokens that the connector issues. The
[request decision](../decisions/20261103-connector-requests.md) records the list
frames and their bounds, and the
[content transfer decision](../decisions/20261201-content-transfer.md) the
reading frames.

The decoder rejects a challenge or handshake error carrying a generation or MAC.
A control frame requires the current generation and a MAC. A connector cannot send an error envelope.
Error codes contain no free-text details or echoed credential. Supported codes
are defined in the schema, rather than accepted as arbitrary strings.

## Integration semantics

The internal listener accepts only the exact connector path, a single canonical
`moz-extension://<UUID>` Origin, and no WebSocket subprotocol. Origin is an
additional boundary check, not a substitute for the credential.

```mermaid
sequenceDiagram
    participant Connector
    participant Server
    Server->>Connector: challenge with server nonce
    Connector->>Server: authenticate with client nonce and proof
    Note over Server: Verify proof and protocol before registration
    Server->>Connector: welcome with new generation and server signature
    Note over Connector: Verify signature before trusting the server
    Note over Server,Connector: Derive the session key from the server key, transcript, and generation
    Server->>Connector: ping with generation, sequence, and frame MAC
    Connector->>Server: pong with the same generation and sequence, and its own frame MAC
```

The server sends a fresh challenge as soon as the upgrade completes, then accepts
one authentication frame within the shared deadline. Both sides build the same
transcript from the two nonces and the authentication metadata, as defined in
`protocol/rust/src/authentication.rs` and `protocol/typescript/src/authentication.ts`
and pinned by `protocol/fixtures/authentication/vector.json`. The connector key
is an HMAC-SHA256 of a fixed label under the token, and the stored key is its
SHA-256. The proof is the connector key XOR an HMAC of the transcript under the
stored key. The server recovers the connector key, checks its hash against the
stored key in constant time, and signs the transcript with the server key. A
replayed proof fails because each connection has a new server nonce. The server
verifies the proof before issuing a fresh random 128-bit generation and
registering the connection. The generation belongs to this connection, is never a
durable backend identity, and changes on replacement. Fencing and stale cleanup
compare it. Startup with an active credential begins disconnected. An authenticated
replacement fences the prior session, whose cleanup cannot clear the new state.

## Frame authentication

After welcome, every frame carries a `mac`. Both sides derive the session key as
an HMAC-SHA256 under the server key of `raicho-connector-session`, the transcript,
and the generation, each on its own line. The connector derives the server key
from its token. A tampered welcome generation therefore yields a different key on
each side, so the first frame fails. Each frame's MAC is an HMAC-SHA256 under the
session key of `raicho-connector-frame`, the sender (`server` or `client`), the
sender's frame counter, and the canonical JSON of the frame without `mac`, each on
its own line. Counters start at zero after welcome, count every frame each side
sends, and never appear on the wire, so a replayed, reordered, reflected, or dropped
frame fails. Canonical JSON sorts object members and has no whitespace. Member names
are printable ASCII, numbers are integers, and strings contain no control characters
or unpaired surrogates, so both serializers escape only quotation marks and
backslashes and write every other character literally.
`protocol/rust/src/canonical_json.rs` and `protocol/typescript/src/channel.ts` implement
it, pinned by `protocol/fixtures/authentication/session.json`. The decoders check
the schema, phase, and generation first, then the MAC. A frame that fails the MAC
ends the session with `authentication_failed`. Frames are authenticated, not
encrypted, because the gateway between the networks has no outbound route (see
[network isolation](runtime.md#network-isolation)).

The server initiates heartbeat after welcome, with at most one outstanding ping.
Only its matching pong satisfies that ping. It uses the shared 15-second interval
and 45-second timeout and reconnects before sequence overflow. The decoder checks
generation and range, while the transport checks the outstanding sequence and
elapsed time.

An error is terminal for the connection. The connector trusts no close code and
no frame it cannot authenticate, so it retries with backoff after every close,
decoding failure, unauthenticated error, or MAC failure, and a spoofed endpoint or
injected frame cannot stop it. A wrong token therefore retries at the capped
interval while the server records `authentication_failed`. Only an authenticated
`session_replaced` error stops reconnect attempts, until Thunderbird restarts, so
two connectors with the same token do not compete. Transient disconnects use
exponential backoff with jitter capped at 30 seconds, reset after a valid heartbeat.
Managed policy changes require Thunderbird restart. No command or mail operation
is replayed.

The internal listener accepts the WebSocket upgrade itself with tokio-tungstenite,
without an HTTP framework. It holds at most nine sockets, one active session plus
twice the four pending authentications, so excess upgrades still receive a 503.
The upgrade request must fit 8 KiB. Requests for another path receive 404, and a
query, a missing or malformed `moz-extension` origin, or a subprotocol receives 403. One five-second deadline starts when the TCP connection is accepted and covers
the upgrade, the challenge, the 4 KiB authentication frame, and the credential
lookup. A credential lookup that fails or outlasts the deadline closes with
retryable `server_busy` instead of an authentication rejection. A connection lost without
a close frame is recorded as `disconnected`, and a frame over the transport limit
as `message_too_large`. The WebSocket allocation
limit is 64 KiB even before authentication, and control frames have the same
64 KiB limit. Writes are bounded to five seconds. The server's session task seals
frames into a queue of 33, two per pending request and one ping, and one writer
sends them in order while reads and deadlines continue. Each frame takes a queue
slot before it is sealed, and a frame that finds the queue full ends the session as
`disconnected` without consuming a MAC counter. When a session ends, the server sends
the frames already sealed before its error frame, within the same five seconds, so
the connector can authenticate the error frame's counter. The extension seals and sends
its frames in one ordered queue. A frame waits while the browser socket buffers more
than `maximum_control_bytes`, and the connector reconnects when the buffer stays
above that for the five-second write bound. A cancelled or unsent reply closes the
cursor or transfer it carried. Server
shutdown closes sessions before releasing database ownership.

## Requests

Only the session task writes to the socket. `Connector::request` places an
operation in that session's queue of `maximum_pending_requests`, and a full queue
fails at once as busy. With no session, or for a handle from another generation,
the request fails before it is queued. The session numbers requests from 1 and
keeps at most `maximum_pending_requests` awaiting a reply, reading the queue as
replies free room. Heartbeat, request deadlines, queued requests, and incoming
frames share one loop, so a pending request never delays a ping. A buffered frame is
read before a deadline fires, and after 16 reads in a row the loop serves due
deadlines and queued requests before it reads again.

Each request has a `request_timeout_ms` deadline. When it passes, the session
reports a timeout to the caller and sends `cancel`. A reply to a cancelled request
is ignored, while a reply to an identifier never sent ends the session with
`unexpected_message`. Ending the session for any reason fails every queued and
pending request as disconnected. Request identifiers stop at
`maximum_wire_integer`, and the server then closes the session with `server_busy`
so the connector reconnects. No request is retried after a failure, timeout, or
disconnect.

`raicho_server::mail::ConnectorBackend` maps these results to the backend-neutral
mail contract. It prefixes every handle and cursor with the session generation, so
a handle from an earlier connection fails as stale before any frame is sent. The
HTTP routes pass handles to the browser unchanged but keep backend cursors on the
server, as the [runtime reference](runtime.md#http-and-configuration) describes.
The production server uses this backend. It joins mailbox pages up to 1000
mailboxes per account and reports the rest as truncated. A mailbox page with a cursor must carry at least one mailbox.
Otherwise the backend fails the listing, and it also fails a listing whose
continuation fails. In both cases it requests a close of the list it was reading.
That close is not retried, so a close that fails, for example as busy, leaves the
list open until the connector's idle limit.

The backend reads a message with `read_message`, then pulls its body transfer one
chunk at a time with the offset it has received so far. The whole read has one
`request_timeout_ms` deadline, inside the browser's request timeout, and fails with
`backend_timeout` when it passes. It refuses a body above
`maximum_body_part_bytes`, a chunk at another offset, data that is not base64 or
passes the announced size, an empty chunk that is not the last, and a body that is
short or not UTF-8 once joined. Any failure, and a dropped HTTP handler, sends
`close_transfer`. Unlike a request, that close waits up to `request_timeout_ms`
for room in a full queue. The session also sends `close_transfer` without awaiting its
reply for a transfer in a reply it ignores, because the request timed out or its
caller went away. When the outbound frame queue is full, the session skips that
close instead of ending, and the extension's idle expiry frees the transfer. A caller that goes away after its reply arrived, but before it
read it, closes that reply's transfer through the request queue instead, which waits for room like a dropped read's close, so the full-queue skip does not apply to it.

## Thunderbird adapter

`extension/src/mail_adapter.ts` answers each request with standard Manifest V2
APIs: `accounts.list`, `folders.query` without root, unified, tag, or virtual
folders, and `messages.list` sorted by date descending with `continueList` and
`abortList`. A handle is a random token in a bounded in-memory registry of 20000,
and a new session clears it. Folder rename, move, and delete events invalidate
handles for that folder and its descendants, an account deletion invalidates the
account's handles, and message move and delete events invalidate those messages.
A stale or unknown handle returns `stale_handle` and never names another object.
A mailbox listing that a folder event overtakes while Thunderbird answers returns
`failed`.
A Thunderbird failure for a handle that still resolves returns `failed`.

A page holds at most 50 summaries or 200 mailboxes and stays under a byte budget
4 KiB below the frame limit, so long Unicode text never breaks a frame. The
account list has no pages, so a list over that budget answers `too_large`, which
the server reports to the browser as `backend_failed`. Text loses
control characters and unpaired surrogates and is cut to the schema's code point
limits. Dates are UTC with second precision, and a date outside the years 0000 to
9999 becomes the epoch. A messages cursor keeps
Thunderbird's list and the summaries not yet sent. At most
`maximum_open_lists` cursors exist, the oldest closes first, and one idle for
`list_idle_timeout_ms` closes at the next heartbeat, or when a list is opened or
continued, and aborts its Thunderbird list. The adapter also aborts the destination list of a message move,
which it never reads, and a list whose continuation fails. A list skips messages that moved or were deleted after
Thunderbird captured it. Thunderbird can report one move or deletion in several
pages, and each page takes effect when it arrives. When more than 20000 messages
move or are deleted while lists are open, the open message lists end with
`stale_cursor`, and a first page still waiting for Thunderbird answers
`stale_handle`. A folder event ends the folder's message lists with `stale_cursor`,
also while Thunderbird is still producing a page, and aborts the list it was
reading. It also ends a mailbox cursor whose remaining pages name that folder or
its parent. Mailbox handles are issued page by page.
Thunderbird's own
[synchronization](mail-api-compatibility.md#synchronization-and-folder-discovery)
decides which messages and folders a list can contain. A request cancelled before
sealing of its reply starts sends no reply, and neither does one whose connection
ends first. Either closes any cursor its result opened, as does a reply that
fails to seal or send. A reset or an account deletion during `accounts.list`
answers `failed` instead of issuing handles.

`read_message` calls `messages.get`, then `listInlineTextParts` and
`listAttachments`. A headers-only message answers the `partial` notice, and a
message above `maximum_raw_message_bytes` the `too_large` notice, both without a
body read. A message Thunderbird cannot decrypt answers `decryption_failed`. The
`plain` body is the first inline `text/plain` part, or the first `text/html` part
through `convertToPlainText`, cut before the first code point past
`maximum_body_part_bytes` with the `body_truncated` notice. The `html` body is the
first inline `text/html` part as it is, with no cut. A part past that limit leaves
the reply without a body, so only the plain text can be read. The HTML state is
`none`, `available`, or `oversized` past that limit. Recipients, then attachments,
fill the reply up to the page byte budget and set their truncation flags.
Attachment handles end with their message, folder, or account. A live handle
whose message Thunderbird no longer finds answers `stale_handle`.

At most `maximum_body_transfers` body reads and transfers exist at once, and a
read past them answers `busy`. A slot is held from the start of a read until both
list calls settle, because Thunderbird keeps reading after a cancel, and then
until its transfer closes. A transfer holds the body as read, so later message
events do not change it. `read_transfer` returns the next chunk only for the
offset it expects, and any other offset ends the transfer with
`invalid_request`. The last chunk, `close_transfer`, a reset, or
`transfer_idle_timeout_ms` without a pull closes it, checked again at each pull,
and an unknown transfer answers `stale_cursor`. Both idle limits use a monotonic
clock, so a change to the system time neither shortens nor stretches them.

## Versioning

Both sides require `protocol_version` to equal the shared limit exactly. There is
no negotiated range, because the server and Thunderbird images are built from one
commit and upgraded together, as the
[version policy](../decisions/20261026-thunderbird-connector.md#versioning)
records. A version mismatch fails before authentication with
`incompatible_version`, so a connector retries until both sides match. A protocol
change bumps the version and ships in one release of both images.

## Parsing and limits

Frame budgets count UTF-8 bytes, including whitespace, before JSON decoding.
The authentication phase uses its smaller budget. Every object key must be
printable ASCII. String values may contain any Unicode text except C0 control
characters (U+0000 to U+001F) and unpaired surrogates, whether written literally or
as escapes. Control fields keep their ASCII patterns in the schema. Either
character ends the session, so the connector replaces C0 controls and unpaired
surrogates in mail text before sending it, and truncates text by code points.
Mail text can still hold DEL, C1 controls, and bidirectional controls. Consumers
treat it as untrusted display text and escape or isolate it for their output.

Native WebSocket Ping/Pong frames are handled separately. They neither
authenticate a connection nor satisfy or extend the application heartbeat.
Binary application frames are rejected.

Reject duplicate object members, including keys spelled with equivalent JSON
escapes. Reject nesting deeper than the shared limit, measured with the root at
depth zero. Reject non-finite numbers and invalid JSON. These checks happen before
version classification. An unsupported positive integer version up to the
`maximum_wire_integer` limit, the largest signed 32-bit integer, produces
`incompatible_version`. Malformed versions produce `invalid_message`. Schema
validation precedes phase and generation checks.

Equivalent integral numeric spellings such as `1`, `1.0`, and `1e0` are accepted.
Rust normalizes validated integral values before generated-type deserialization.
Sequences stay at or below `maximum_wire_integer`, which the generator checks
against the schema. JavaScript represents every such integer exactly. Boundary,
decimal-rounding, duplicate, surrogate, and nesting regressions exercise agreement
between the two decoders.

## Generation and verification

```bash
make generate
make check-protocol test-protocol
```

Make runs generation in the writable service as described in
[build commands](build-test-generate.md#make). Generation builds
both language outputs in temporary directories before publishing changed files.
Every generated file name carries a `_generated` suffix, which separates it from the
hand-written sources in the same directory. Generation removes a committed generated
file that it no longer writes, and the check reports one. The check regenerates
and compares bytes without changing the checkout. The
Python entry point validates every source before either generator runs. Schema
constants must agree with the limits file. Remote, file, and missing references
fail before generation. Review schema, generated changes, and corpus together.

`make lint` includes generation drift checks. `test-protocol` runs the
independently compiled TypeScript protocol suite. `test-server` covers the Rust
protocol crate and generator with the rest of the workspace, and `test-extension`
covers the compiled extension, including shared contract fixtures.
Packaging tests require the production validator and exclude it from the separate
mail probe. The CSP test loads the standalone artifact with dynamic code
generation disabled. The [acceptance record](connector-acceptance.md) describes
the connector lifecycle checks that CI runs.
