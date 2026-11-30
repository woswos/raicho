# Foundation Stage 2: Thunderbird connector

Status: approved design [PR #2](https://github.com/woswos/raicho/pull/2) merged on
2026-10-18. All six implementation slices and local Docker acceptance are complete.
CI runs the same unattended commands. Hosted results are tracked on the implementation PR.
Mail compatibility limitations remain gates before dependent compose work. See
[acceptance evidence](../../reference/connector-acceptance.md).

## Goal

Complete Stage 2 of the [foundation plan](../active/20261017-thunderbird-first-foundation.md)
with an unattended, authenticated connection between the packaged Thunderbird
extension and Raicho. Demonstrate installation, upgrades, bounded recovery,
credential management, and diagnostic status against the pinned Thunderbird
image. Record draft and send API behavior using disposable local mail fixtures.
Acceptance requires review of the evidence and unresolved API limitations.

## Approach

### Scope and repository grounding

Keep the accepted single-user Rust/SQLite architecture and Thunderbird ownership
boundary in the foundation plan. This stage adds `extension/`, `protocol/`,
connector modules under `server/src/`, application-state migrations and queries,
and a gateway recipe under `deploy/`. Extend the root Compose files, the
diagnostics in `web/`, Docker tooling, and CI as needed.

The existing `deploy/thunderbird/runtime.py` owns Thunderbird startup and
will gain policy preparation. The Rust server never mounts or edits its profile.
Production Stage 2 exposes connection diagnostics only. Mail probes and their permissions
belong to a separate test artifact. Browser login, mailbox APIs, rendering, and
production compose workflows remain in their later foundation stages.

### Extension packaging and lifecycle

Use a Manifest V2 persistent background page on Thunderbird 153.5.0 ESR. Both
manifest versions are supported, but MV3 event pages can suspend while idle.
Keep the implementation restart-safe without relying on undocumented keepalive
behavior. MV3 can be reconsidered with separate lifecycle evidence.

Build TypeScript and a deterministic XPI in Docker. Use a stable extension ID,
a versioned local XPI path, and `ExtensionSettings` with `force_installed` and
`updates_disabled: true`. Verify that this combination actually upgrades an
existing profile. Do not assume replacing the image activates the new XPI.

Read endpoint and credential configuration through `messenger.storage.managed`.
Before starting Thunderbird, generate the complete policy file atomically with
mode `0600` in its private runtime tmpfs directory. Preserve existing policies.
A baked symlink at the normal policy path points to this generated file. Policy
loading through the symlink and permanent unsigned installation are explicit
tests against the pinned image. Credentials never enter image layers or XPIs.
Managed storage does not provide change events in Thunderbird. Reload policy by
restarting Thunderbird, as the credential procedure does, rather than relying
on a dynamic configuration notification.

### Connector route

```mermaid
flowchart LR
    Browser[Browser diagnostics] -->|HTTP| Server[Raicho Rust server]
    Extension[Extension inside Thunderbird] -->|WebSocket| Gateway[Gateway]
    Gateway -->|Dedicated internal listener| Server
    Server --- Database[(Raicho SQLite)]
```

Add a fixed Nginx gateway as a third production Compose service. Raicho stays on
`application`, Thunderbird stays on `thunderbird`, and only the gateway joins both.
The gateway has no published port, data volume, credentials, or mail logic. It is
trusted infrastructure with access to Thunderbird's network. This arrangement
preserves the existing protection against direct access from Raicho.

Proxy only the exact `/connector/v1` WebSocket route to the dedicated Rust
listener. Reject alternative paths, arbitrary destinations, and `CONNECT`.
Keep the connector unavailable on the browser-facing HTTP listener. Disable
payload logging and caching. Pin the proxy image and run it without root or
capabilities, with a read-only filesystem and bounded temporary storage.

Configure upstream DNS refresh for recreated Raicho containers, using Docker's
resolver and Nginx dynamic upstream resolution. Align proxy timeouts with the
heartbeat. A shared network for both core services would expose other ports.
A Unix-socket proxy would add shared-volume and socket recovery requirements,
so it is not the initial deployment.

### Protocol and credentials

Use JSON Schema as the language-neutral contract under `protocol/`. Generate
Rust and TypeScript bindings with `typify` and `json-schema-to-typescript`.
Validate messages with Rust `jsonschema` and build-time Ajv standalone validators
in the extension. Use a small schema vocabulary supported by both generators,
local references only, pinned dependencies, and generated-output drift checks.
Shared valid and invalid fixtures must exercise both implementations.

The implemented [control contract](../../reference/connector-contract.md) uses
Draft 7, empty capabilities, strict duplicate-member rejection, bounded JSON
depth, printable ASCII control fields, and phase/generation validation. Its Ajv
standalone output is bundled with build-only esbuild so Thunderbird needs no
runtime imports or dynamic code generation. The production listener and extension
now call these decoders, with separate credential verification before registration.

Define authentication, protocol negotiation, capabilities, heartbeat, connection
generation, and error messages. Advertise only implemented capabilities. Keep
production mail commands outside this stage. Initial defaults to validate are a
five-second authentication deadline, a 4 KiB authentication message, 64 KiB
control messages, and bounded connection counts, buffers, and queues. Reject
invalid versions and messages before registering an active connector.

Authenticate with a random 256-bit per-installation token through a
challenge-response proof that never sends the token, and never put it in URLs or
subprotocol names. Compare credential digests in constant time.
Origin checks supplement authentication and reject ordinary browser origins.
Determine the extension's actual Origin behavior in the lifecycle experiment.
Private same-host Compose traffic uses `ws://`. Remote connectors require a
separate design with verified `wss://` transport.

A Docker-based setup command creates an ignored host secret file without
printing it, before starting services that require it. Mount the raw credential
read-only into Thunderbird and the one-off provisioning command. The normal
server needs only the SQLite digest. Verify host-file permissions and readability
by UID 10001, since file-backed Compose secrets do not remap ownership or mode.
The host secret and generated Thunderbird policy necessarily contain plaintext.

Add explicit `connector init`, `connector rotate`, and `connector revoke`
operations using the existing exclusive database lock while Raicho is stopped.
Normal startup never imports a credential or re-enrolls a revoked one. Rotation
stops both core services, prepares the replacement file, updates the database,
and recreates the services before verifying the new credential. File replacement
and SQLite changes are separate operations. Define fail-closed repair steps for
interruption or mismatch, preserving the last committed configuration until
verification. Never silently accept both old and new credentials.

An explicit `connector reactivate` recovery operation may enroll a different
token after revocation. Normal initialization and rotation retries cannot clear
revocation. Preserve the previous host configuration separately while preparing
the replacement, and verify the fresh token before recreating services. The
[credential runbook](../../operations/connector-credentials.md) defines the
implemented file states and interruption recovery.

Persist backend configuration and credential digests/revocation state, without
mail data. Keep active connections and generations in memory. Each authenticated
replacement fences the previous connection, and stale cleanup cannot clear the
new session. Restart begins disconnected regardless of persisted metadata.
Network failures use exponential backoff with jitter capped at 30 seconds.
Credential/protocol rejection stops retries until configuration changes or the
extension restarts. Detect stale connections using bounded heartbeat timeouts.

### Mail API experiment

Use GreenMail 2.1.14, pinned by digest, for SMTP and IMAP fixtures. The disposable
test deployment replaces internet-capable network memberships with isolated
internal networks. It publishes no mail ports and uses fictional accounts only.
The test Thunderbird fixture owns account/profile initialization. Production
Raicho never gains profile access. Test code and extra mail permissions must be
absent from the production XPI.

Probe the background `messages.saveMessage()` and `messages.sendMessage()` APIs
documented since Thunderbird 153.0. The published ESR API pages currently name
153.3.1 ESR, so actual 153.5.0 image behavior is the acceptance evidence. Use
explicit `sendLater` and `sendNow` modes. Sent means submission to the outgoing
server, not proof of delivery to a recipient.

The experiment established that `messages.send` is optional-only and needs
native consent on the pinned runtime. Keep unattended draft checks separate
from the interactive sending checks. Record native-tab selection when needed
to make IMAP drafts queryable after restart. Neither behavior establishes a
production permission or folder-initialization strategy. See the
[compatibility matrix](../../reference/mail-api-compatibility.md).

Draft creation does not establish draft replacement. `compose.beginNew(id)`
documents editing as a new message. Test reopening and resaving explicitly for
duplicates and stale identities. A native UI reopen/edit/resave check proves
interoperability only, not programmatic support. If the API cannot perform the
required operation, record the limitation and seek a design decision before the
dependent compose work. Do not silently substitute save-new/delete-old behavior.

## Open questions

These experiment gates have the following bounded outcomes:

- The pinned image loads generated policy, activates the XPI without a viewer,
  and upgrades it on an existing profile. See [lifecycle evidence](#lifecycle-fixture-evidence).
- Origin is `moz-extension://<profile-specific UUID>`. The persistent MV2
  background passes idle and reconnection checks. See
  [production acceptance](../../reference/connector-acceptance.md).
- Native draft reopen/edit/resave works. Standard programmatic replacement
  remains unproven, and background saves can duplicate drafts. This remains a
  design gate before dependent compose work, not an implemented capability.
- SMTP submission and Sent-copy success are separate. The API returned success
  despite an injected copy failure. Lost results retain `unknown` and are never
  automatically replayed. See the [compatibility matrix](../../reference/mail-api-compatibility.md).

Future dependent work must resolve the recorded API limitations. Stop and revise
its design if it requires a mail replica, privileged Experiment, host daemon,
or a wider trust boundary.

## Stages

Each slice includes focused tests before behavioral implementation, a working
tree, and a review checkpoint. Follow the [delivery workflow](../../contributing/workflow.md)
for commit and continuation authorization. Proposed targets below become real
with their corresponding slice, and run through Docker locally and in CI.

- [x] Stage 1: Prove packaging and lifecycle.
      Outcome: shipped in #8 (`1b1e0be`), evidence in [lifecycle fixture evidence](#lifecycle-fixture-evidence).
- [x] Stage 2: Run the mail API compatibility experiment.
      Outcome: shipped in #9 (`e50b439`), evidence in the [mail API compatibility matrix](../../reference/mail-api-compatibility.md).
- [x] Stage 3: Define the minimal connector contract.
      Outcome: shipped in #6 (`129077d`), recorded in the [connector contract](../../reference/connector-contract.md).
- [x] Stage 4: Implement credential provisioning and persistence.
      Outcome: shipped in #7 (`bbbd63d`) and #8 (`1b1e0be`), procedure in the [credential runbook](../../operations/connector-credentials.md), evidence in [acceptance evidence](#acceptance-evidence).
- [x] Stage 5: Connect production services and diagnostics.
      Outcome: shipped in #7 (`bbbd63d`) and #8 (`1b1e0be`), evidence in [acceptance evidence](#acceptance-evidence).
- [x] Stage 6: Integrate CI and record acceptance evidence.
      Outcome: shipped in #8 (`1b1e0be`) and #9 (`e50b439`), evidence in the [acceptance record](../../reference/connector-acceptance.md).

## Validation

The existing implementation checks are:

```bash
docker compose -f automation/tooling/compose.yaml build
docker compose -f automation/tooling/compose.yaml run --rm check \
  make lint format-check typecheck test-python test-tooling build-app test-app test-mailprobe test-protocol
bash automation/acceptance/connector/check_connector.bash
bash automation/acceptance/credentials/check_credentials.bash
bash mailprobe/tests/check_mail_compatibility.bash
```

The extension is included in `build-app` and `test-app`, while protocol drift runs
under `lint`. `test-protocol` also runs the independently compiled TypeScript
protocol suite. Host runners orchestrate Docker outside the read-only tooling
container, which has no Docker socket. They own uniquely named disposable
projects, never use personal profiles or provider credentials, and clean up
only their own resources. The existing CI labels and independent readiness
are preserved. The [acceptance record](../../reference/connector-acceptance.md)
separates local results, configured CI coverage, and earlier manual evidence.

The original design PR needed documentation and PR-policy checks only. The
implementation slices additionally ran the source and runtime checks above.

## Lifecycle fixture evidence

Stage 1 used a separate fixture extension with a persistent MV2 background page,
only the `storage` permission, and a temporary lifecycle protocol carrying
version, session, and sequence metadata. It ran in the production Thunderbird
image on an isolated internal network with its own profile and generated token,
without host ports or a desktop viewer. On 2026-10-18, Linux amd64 with
Thunderbird 153.5.0 ESR, UID/GID 10001, and a read-only root observed:

| Check                               | Observed result                                                                                                                                           |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clean permanent installation        | Unsigned extension 0.1.0 connected and sent two heartbeats over 20 seconds.                                                                               |
| Managed settings and policy symlink | Authentication used the runtime token. Policy path, mode 0600, directory mode 0700, force installation, and disabled automatic updates passed inspection. |
| Persistent background idle          | Nine heartbeats over 90 seconds, with one background session and one connection.                                                                          |
| Container restart                   | A new background session connected with version 0.1.0. The profile marker remained.                                                                       |
| Image upgrade on the same profile   | Version 0.1.1 connected with a new background session. The profile marker remained.                                                                       |
| Origin                              | `moz-extension://<profile-specific UUID>`, unchanged across restart and upgrade.                                                                          |

The first real-image run showed that websockify rejects text frames. The fixture
listener then adapted text frames to its pinned decoder. Production transport
never used that listener.

## Acceptance evidence

The first local acceptance ran on 2026-10-18. It used Linux amd64, Thunderbird
153.5.0 ESR, build
`20261013011825`, source stamp `9d5971ae648b0d17ab57509dcdcb0a06d3fdbe14`,
and production extension 0.2.0. The image-packaged XPI SHA-256 is
`a79470ab63de7d277cec9cf9ba655062294f72c7f26a3278ca240678550154b2`.
The proxy used the digest-pinned Nginx version in its Dockerfile.

Before publication, this stage integrated the product-versioning work from PR #3.
Default production and probe manifests shared the declared product version,
then 0.1.0. Versions 0.2.0 and 0.1.2 and the XPI checksum above identify the
earlier local artifacts. The implementation PR's CI repeated unattended acceptance
against the product-aligned builds. Explicit lifecycle upgrade versions remained
test overrides.

| Check                                 | Local result                                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Source and generated contract         | Lint, formatting, type checks, protocol drift, tooling fixtures, application builds, and Rust/browser/production/lifecycle/mail probe tests passed.                                                                                                                                                                                                                                                     |
| Repository and acceptance regressions | 107 tests passed, including idle session changes/stalls, token/mail leakage, archive boundaries, CI coverage/labels, and cleanup on termination.                                                                                                                                                                                                                                                        |
| Thunderbird supervision and policy    | 26 tests passed.                                                                                                                                                                                                                                                                                                                                                                                        |
| Basic runtime                         | Unconfigured startup, HTTP routing, SQLite/profile persistence across recreation, real-IP administrative isolation, listener closure, and readiness with Thunderbird stopped passed.                                                                                                                                                                                                                    |
| Production connector                  | One generation remained connected for 600 seconds, heartbeat count 1 to 41. Invalid-token/mail-payload rejection preserved the active session. Restart/recreation of every service, network interruption, changed Raicho IP without proxy recreation, browser-route isolation, and real-IP administrative isolation passed. Logs, diagnostics, and SQLite retained neither raw token nor mail canaries. |
| Credential operations                 | Provisioning, persistence, rotation interruption at both publication points, revocation/restart rejection, explicit reactivation, file access, and token exclusion passed.                                                                                                                                                                                                                              |
| Separate lifecycle fixture            | 20 fixture tests and unattended 0.1.0 installation, 90-second same-session idle, restart, and 0.1.1 upgrade preserving the profile passed.                                                                                                                                                                                                                                                              |
| Unattended mail experiment            | 51 fixture tests, draft/identity/attachment checks, and rediscovery after restart passed. Native and delivery-dependent phases reported `not_run`.                                                                                                                                                                                                                                                      |

Stage 5 had an unclassified rejection and a failed network recovery attempt.
Native WebSocket Ping/Pong rejection was independently reproduced and fixed,
but the earlier failures lacked evidence to establish their cause. Preserve
that uncertainty rather than attributing those failures to the later fix.
Neither failure recurred in the final Stage 5 or Stage 6 suites.

The full interactive mail experiment ran phase by phase on probe 0.1.1,
including native consent, native editing, restart, delivery faults, and final
settlement. The complete default runner then passed on probe 0.1.2 with the
folder-selection follow-up. Containerized validation also passed 51 fixture
Python tests, 15 probe TypeScript tests, and 65 repository tests including the
production/probe packaging boundary. These local results are not a CI run.
The final acceptance rerun also passed unattended drafts and restart with probe
0.1.2. All three restart queries found their draft before the folder-selection
fallback, unlike the earlier run. This does not remove the previously observed
synchronization dependency or establish a general background discovery strategy.

## Notes

- Review follow-up: authentication became a challenge-response that keeps the
  token off the wire and proves the server. See the
  [handshake decision](../../decisions/20261026-thunderbird-connector.md#handshake).
- Review follow-up: the gateway moved to two internal networks so its dynamic
  upstream lookup cannot fall back to outside DNS. See the
  [network decision](../../decisions/20261026-thunderbird-connector.md#network-isolation).
- Review follow-up: credential and protocol rejection does not stop retries. The
  connector retries with capped backoff and stops only on an authenticated
  `session_replaced`. See
  [frame authentication](../../decisions/20261026-thunderbird-connector.md#frame-authentication).
- Review follow-up: the Rust decoder does not run `jsonschema` on every frame, and
  `jsonschema` is a test-only dependency. See
  [Rust builds](../../decisions/20261130-foundation-runtime-stack.md#rust-builds).
- Review follow-up: the lifecycle fixture was removed after production
  acceptance gained the runtime policy, profile persistence, and same-profile
  upgrade checks. Its results remain in the section above.
- Fixture follow-up: the [shared test image decision](../../decisions/20261130-compose-layout-and-sql-quality.md#tooling-image)
  replaces the dedicated mail-probe image recipe. Python fixture sources now live
  under `tests/`, and their helpers use the same tooling image as language checks.
- Publication integration: merged main's product-versioning work from PR #3.
  Production and probe defaults now follow the declared product version 0.1.0.
  Historical experiment versions remain identified in their evidence records.
  Diagnostics retain both connector state and product/build provenance.
- CI resource follow-up: a constrained Docker build reproduced linker failure
  with its 3 GiB temporary filesystem full. Check containers now default to no
  Rust debug symbols or incremental output, with explicit local overrides.
- CI network follow-up: the changed-IP fixture precreates its disposable
  application network with an explicit, Docker-selected subnet. Older Docker
  engines reject address reservation on automatically configured networks.
  Compose adopts and removes this project-labeled network. Production network
  configuration is unchanged.
- Rename follow-up (2026-11-02): the connector and credential runners in the
  validation commands above are now `automation/acceptance/connector/run.bash`
  and `automation/acceptance/credentials/run.bash`.
- Current [architecture](../../reference/architecture.md), [runtime](../../reference/runtime.md),
  [build commands](../../reference/build-test-generate.md), and [runtime stack ADR](../../decisions/20261130-foundation-runtime-stack.md).
- [Thunderbird 153.5.0 ESR release](https://www.thunderbird.net/en-US/thunderbird/153.5.0esr/releasenotes/),
  [manifest support](https://developer.thunderbird.net/add-ons/mailextensions/supported-manifest-keys),
  and [MV3 lifecycle](https://developer.thunderbird.net/add-ons/whats-new/manifest-v3).
- [Enterprise extension policies](https://thunderbird.github.io/policy-templates/policies/esr153/#extensionsettings)
  and [official managed-storage example](https://github.com/thunderbird/webext-examples/blob/master/manifest_v2/managedStorage/readme.md).
- [ESR MV2 messages API](https://webextension-api.thunderbird.net/en/esr-mv2/messages.html)
  and [compose API](https://webextension-api.thunderbird.net/en/esr-mv2/compose.html).
- [Docker bridge isolation](https://docs.docker.com/engine/network/drivers/bridge/),
  [Compose secret permissions](https://docs.docker.com/reference/compose-file/services/#secrets),
  [Nginx WebSockets](https://nginx.org/en/docs/http/websocket.html), and
  [dynamic upstream resolution](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#server).
- [Typify](https://github.com/oxidecomputer/typify),
  [JSON Schema to TypeScript](https://github.com/bcherny/json-schema-to-typescript),
  [Rust JSON Schema validation](https://docs.rs/jsonschema/latest/jsonschema/),
  and [Ajv standalone validators](https://ajv.js.org/standalone.html).
- [GreenMail](https://greenmail-mail-test.github.io/greenmail/) supplies disposable
  IMAP/SMTP fixtures. It is not a production Raicho mail backend.
