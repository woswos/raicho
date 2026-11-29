# Thunderbird-first foundation

Status: stages 1 and 2 implementation and local Docker acceptance are complete.
Stage 2 CI integration is configured, with hosted results tracked on its implementation PR.
Stage 3 implementation and local Docker acceptance are complete and await review.
Later foundation stages require their own authorization.

The accepted constraints are recorded in the
[foundation decision](../../decisions/20261017-thunderbird-first-foundation.md) and
[SQLite decision](../../decisions/20261018-sqlite-application-state.md).

## Goal

Build a browser mail client for one person with multiple accounts, using a Rust server, a TypeScript web client, and a TypeScript Thunderbird extension. Docker Compose runs the complete application from the first working stage. Thunderbird owns mail storage, account connections, drafts, and filters. Raicho provides the web interface without creating another mail store or rule engine. The foundation is complete when the browser can read, search, organize, draft, and send test mail through Thunderbird, recover from container restarts, and demonstrate persistent Thunderbird data without persistent mail copies in Raicho.

## Approach

### Accepted scope and current state

- One user per deployment, with multiple browser sessions and email accounts. Multiple users deploy separate Compose projects with separate volumes, credentials, and ports. Shared tenancy is outside this plan.
- Rust powers the application server, with embedded SQLite for Raicho's operational state. Both the browser client and extension use TypeScript. Docker covers runtime, builds, development tooling, and validation from the beginning.
- Thunderbird is the primary and foreseeable mail backend. It owns its local stores and communication with upstream providers. Raicho does not become an SMTP/IMAP server or connect independently to those same accounts.
- Thunderbird owns filters and their execution. Raicho does not copy rule definitions, run a second filter engine, or edit Thunderbird's profile files directly.
- The repository began with branding, a static fictional-mail showcase, documentation, repository guards, and containerized code-quality tooling. Stage 1 provides the diagnostics runtime and independent Thunderbird image. Stage 2 adds authenticated connection control and separate mail experiments. Reuse the approved identity assets without treating showcase behavior as mail functionality.

Shared tooling was brought forward under the [code-quality decision](../../decisions/20261018-containerized-code-quality.md). Its [current commands](../../reference/build-test-generate.md) and [pins](../../coding/linting-and-formatting.md) are maintained alongside the application. Tooling fixtures and runtime acceptance provide separate evidence.

### Components and extensibility

```mermaid
flowchart LR
    Browser[TypeScript browser client] <--> Server
    subgraph Compose[Docker Compose deployment]
        Server[Rust server and compiled web assets] <--> Backend[Backend contract]
        Extension[TypeScript extension] <-->|Authenticated connector protocol| Backend
        Extension <--> Thunderbird[Thunderbird]
    end
    Server --- AppData[(SQLite application state)]
    Thunderbird --- Profile[(Thunderbird profile and mail)]
    Thunderbird <--> Providers[Email providers]
    Backend -. future adapters .-> Other[Other backends]
```

Use Axum and Tokio for one server process serving browser assets, APIs, and connector traffic. The extension initiates an outbound WebSocket through a fixed internal gateway to a dedicated Rust listener, preserving the separate service networks. The [connector contract](../../reference/connector-contract.md) defines the implemented control transport. On 2026-10-26 the [direct connector listener decision](../../decisions/20261026-thunderbird-connector.md#listener) moved connector upgrades from Axum to tokio-tungstenite. The server remains available when Thunderbird is disconnected and reports backend status separately from its own readiness.

Keep browser APIs independent of Thunderbird. Define a versioned, language-neutral connector schema with runtime validation and generated or mechanically checked Rust/TypeScript types. Implement the Thunderbird adapter and a small mock backend first. Use ordinary Rust modules/traits for bundled adapters and the protocol for external connectors. A dynamic plugin loader, additional production backends, and full JMAP implementation are outside this foundation.

The future mail contract will cover accounts and identities, mailbox memberships, message summaries/content, attachments, search, flags, moves, drafts, and sending. Protocol version 2 carries authentication, heartbeat, and read-only requests for accounts, mailboxes, and message summaries. Advertise optional capabilities and permissions per account/mailbox, distinguishing unsupported operations from temporary disconnection. Keep provider-specific objects behind the adapter. JMAP is a modeling reference, not a wire-protocol commitment.

Use opaque backend-scoped handles with an explicit connection generation. Thunderbird message IDs are transient, and folder IDs change after rename/move. Stale handles must fail and trigger re-resolution/refetch after these changes or a restart, never select another object silently. Do not use a Message-ID header as a universal primary key. Scope query cursors to their session. Reconnects reconcile current state rather than assuming events form a replayable journal.

Bound pagination, message/frame sizes, attachment transfers, and queues. Include request correlation, deadlines, cancellation, per-item mutation results, and explicit error categories. Distinguish rejected, queued, sent, and unknown send outcomes. A disconnected request may have completed in Thunderbird, so do not automatically replay mutations or resend mail after uncertainty.

### Ownership and persistence

| Storage            | Owner and persistent mount               | Allowed contents                                                                                                                                                           |
| ------------------ | ---------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `raicho-data`      | Rust server, `/var/lib/raicho`           | SQLite database and its journal/WAL files: login/session state, application preferences, backend configuration, connector credential digests, and schema migration records |
| `thunderbird-data` | Thunderbird only, `/config` in our image | Profile, mail stores, accounts, provider credentials, filters, drafts, extension state                                                                                     |

Use named volumes by default and document equivalent bind mounts. Only one Thunderbird process owns a profile. Any mail-store paths configured outside its profile must also be explicitly mounted and included in backups. The Rust container never mounts the profile. Container recreation must preserve both volumes, while separate installations must not share them.

Run SQLite inside the Rust process, with its database and any journal/WAL files together under `/var/lib/raicho` on a local filesystem. Network filesystems such as NFS/SMB are outside the supported deployment. Thunderbird and the browser access Raicho state only through server APIs. Keep database access in a focused Rust persistence module, separate from the mail-backend contract. SQLite is the sole application database in this foundation.

Introduce versioned schema migrations with database initialization in stage 1, then add application tables with the stages that use them. Application readiness requires successful initialization and migration to a supported schema. Reject migration failures or unsupported schemas without replacing existing data. Keep write transactions short and handle contention from multiple browser sessions within the server.

Raicho does not persist message headers, bodies, attachments, draft content, search indexes, or filter definitions. This also excludes a mailbox catalogue, mail flags, and a persistent message-handle mapping. Request/render buffers and bounded in-memory handles are transient implementation necessities. Keep payloads out of logs, traces, disk spools, and application caches. Stream attachments with limits rather than creating a second on-disk store. Explicit user downloads are normal client exports.

Search runs through Thunderbird's supported query facilities. Draft saves and archive actions operate on Thunderbird's configured folders and policies. Unsaved compose content exists only in browser memory until saved through Thunderbird. Show a draft as saved only after Thunderbird acknowledges it. If required draft or search behavior is unavailable through the selected API, report the limitation and resolve the design before implementing it elsewhere. Filter management initially uses Thunderbird's administrative desktop. A future web editor must operate on Thunderbird's rules through a verified API.

With Thunderbird disconnected, the web UI still loads and reports status. Previously rendered content may remain temporarily in memory, clearly stale, but mail operations and new mail retrieval are unavailable. There is no offline mailbox, independent retention service, or server-side send queue. Upstream-provider outages may still permit access to mail Thunderbird has downloaded, according to its own account settings.

Serve sensitive responses with `Cache-Control: no-store`. Do not persist mail in browser storage or service-worker caches, and clear in-memory mail on logout. Thunderbird's existing archive behavior remains authoritative. A mounted profile provides persistence, not a new backup or source-deletion retention guarantee.

### Container operation and access

Compose starts `raicho`, `thunderbird`, and the fixed `gateway`. SQLite is embedded in `raicho` and needs no separate database service. Build the browser and XPI in a Node stage and the server in a Rust stage, then ship only required runtime artifacts. Reuse the pinned development toolchains and pin application dependency lockfiles, SQLite dependency/version, base-image digests, and the tested Thunderbird/extension combination. Contributors need Docker and Compose for the documented commands, without host Rust, Node, SQLite, or Thunderbird installations.

Build our own Thunderbird image directly from Debian with the official ESR archive, Xvfb, Openbox, and opt-in noVNC administration. The maintainer chose independent packaging after the image comparison. Pin the base digest, package snapshot, and downloaded archives. Keep the browser desktop for account setup, OAuth prompts, filter editing, and recovery. Publish its port only through an explicit local/admin override. The default user interface is Raicho. Stage 2 packages the extension in this image and verifies policy-based installation and upgrade on a persistent profile.

Stage 1 uses separate Compose bridge networks for Raicho and Thunderbird, both with provider internet access. Review identified that a shared network allowed Raicho to reach Thunderbird's administrative listener despite its loopback host publication. The separation closes that path. Stage 2 preserves this boundary through the fixed gateway and authenticates sessions independently of browser login. Only diagnostics are exposed on loopback. Connector credential provisioning is implemented. Before mail access, implement a single-user login, protected session cookies, and mutation CSRF/origin checks. Document HTTPS through a reverse proxy for remote use. Internal health checks must not depend on Thunderbird being connected.

Graceful shutdown, connection backoff, and reconciliation handle ordinary restarts. Persisted profiles need stopped-profile backup/restore procedures, including external mail directories. Test upgrades with disposable profiles before migration. Do not assume rolling back an image also rolls back profile changes. No existing personal profile is imported or mounted during foundation tests.

Back up Raicho's SQLite state separately using a database-supported consistent backup, or stop the Rust server before copying the complete state directory with any journal/WAL files. Copying only a live database file is not a supported backup. Restore with the Rust server stopped and verify the schema and operational state before serving requests. Document backup and recovery before schema upgrades, since rolling back a server image does not undo a migration. Stage 7 verifies restoration of both Raicho state and Thunderbird data.

### Source layout

Stage 1 introduces `server/` for the Rust application, persistence and migrations, `web/` for TypeScript diagnostics, application recipes under `containers/`, runtime Compose files, and an opt-in administrative override. Stage 2 adds `extension/` for Thunderbird integration and `protocol/` for connector schemas. Keep `assets/brand/` as the identity source. Update reference/coding docs, Make targets, CI, and ADRs with the stages that introduce actual behavior.

Follow the current [placement guide](../../reference/project-structure.md#placement-rules)
as later stages add code. Shared development commands and their support modules
are grouped under `automation/`. Component-specific builders and tests remain
with their sources, each deployed service's recipe, runtime code, and operational
helpers under `deploy/`, and protocol generation under `protocol/generator/`.
On 2026-10-26 the [repository layout decision](../../decisions/20261026-repository-layout.md)
replaced the stage 1 split between `containers/`, `runtime/`, and `compose/`.

### Approved stage 1 implementation

The [runtime stack decision](../../decisions/20261018-foundation-runtime-stack.md)
records Axum/Tokio, SQLx with bundled SQLite, Linux amd64, and independent
Thunderbird packaging. The approved implementation sequence is:

1. Rust configuration, health/status routes, process lock, SQLite initialization,
   and migration failure tests. Add executable build/test targets with sources.
2. Framework-neutral TypeScript diagnostics, branded assets, runtime response
   validation, and bounded polling tests.
3. Separate application and Thunderbird images, persistence volumes, local
   administration, nonroot operation, and bounded process shutdown.
4. Containerized application and runtime CI checks, preserving repository guards.
5. Disposable HTTP/profile/database recreation checks, browser inspection, and
   documentation reconciliation before the stage 2 review checkpoint.

Exact commands and runtime settings live in
[build commands](../../reference/build-test-generate.md) and
[local operation](../../operations/local-runtime.md). Tests use no personal
profiles, credentials, or provider sends. No commit or push is authorized by
the stage implementation approval.

## Open questions

- Stage 1 stack choices are resolved in the runtime decision above. ARM64 requires a separately validated packaging route.
- Stage 2 resolves installation/upgrade, background lifetime, reconnect, credential provisioning, and administrative isolation for the pinned MV2 runtime. The [acceptance record](../../reference/connector-acceptance.md) defines the tested scope and remaining mail API limits. It does not establish MV3 behavior or future-version support.
- Stage 3 gates are resolved by the [browser authentication](../../decisions/20261103-browser-authentication.md), [UI framework](../../decisions/20261103-browser-ui-framework.md), and [mail synchronization](../../decisions/20261103-mail-synchronization.md) decisions. Before stage 4: select the safe message-rendering approach. Ground that choice in the browser client and brand assets.
- Before stages 4 and 6: record supported search, draft, and send semantics for the pinned Thunderbird version, including attachment limits and any native compose interaction. Do not claim the newest background-send API exists in an older container image.
- These are implementation gates, not reopened product choices. Resolve each before its dependent stage. If a solution requires a mail replica, duplicated filters, a privileged Experiment, or a separate host daemon, stop and propose a revised design.

## Stages

Each stage includes focused behavioral tests where applicable and ends with a review checkpoint before the next stage. Commands for unimplemented stages remain proposed until their services exist. Stage 1 commands are implemented in the [build reference](../../reference/build-test-generate.md). Use the existing tooling services for language and repository checks, and add application checks to CI in the stage that introduces them. Future build, test, and coverage labels are listed under [Future CI jobs](#future-ci-jobs). Keep test profiles and local mail fixtures isolated from personal accounts.

- [x] Stage 1: Boot the containerized foundation.
      Add the Rust health/status server, framework-neutral TypeScript diagnostic page, multi-stage images, application Compose services, separate volumes, and administrative override. Extend the existing developer commands and CI with application build/test checks. Add the Cargo and TypeScript project configuration with the first sources so the existing language runners become active. Initialize SQLite through the persistence module with versioned migrations and schema readiness checks. Pin application dependencies/images and document current versus target architecture.
      Verification: validate Compose, build/start a disposable deployment, open diagnostics, inspect Thunderbird through the administrative endpoint, and recreate containers to check profile and SQLite persistence and startup without a viewer. Exercise fresh database initialization, migration success/failure, and rejection of unsupported schemas without data loss.
      Quality gate: `docker compose config --quiet`, `docker compose build`, and Rust format/Clippy, TypeScript type/build, repository checks, and focused persistence/migration tests inside tooling containers. Record image/version/platform evidence. Stop for review of the runnable foundation and stage 2 experiment.
      Debrief (2026-10-18): implemented Rust/SQLite diagnostics, the TypeScript page, and our own Debian-based Thunderbird image as explicitly requested. All 88 repository/tooling/application/supervisor tests and quality checks passed in Docker. Disposable recreation preserved SQLite contents and Thunderbird preferences, Raicho remained ready with Thunderbird stopped, and browser inspection confirmed desktop/mobile diagnostics and the native administrative desktop. No extension or mail workflow is claimed. Stage 2 awaits review.
- [x] Stage 2: Prove the extension lifecycle and connector.
      Implementation follows the completed [connector design](../done/20261018-foundation-stage-two-connector.md), including packaging, lifecycle, production protocol, gateway, credentials, and separate mail experiments.
      Package/install the extension, authenticate its outbound connection, define the minimal versioned handshake/capability schema, and report connection state in diagnostics. Add migrations for Raicho-owned connector configuration and pairing state in SQLite. Keep mail APIs unavailable to the browser. Exercise the selected version's draft/send APIs against local test infrastructure to identify incompatibilities early.
      Verification: extension activation without a viewer, invalid credentials/protocol rejection, idle-background behavior, restart either container, network interruption, bounded backoff, credential persistence/rotation, draft save/reopen/edit/resave, and queued versus sent outcomes. Record limitations and resolve the lifecycle/transport gate.
      Quality gate: containerized Rust/TypeScript checks and focused protocol/recovery tests. No real-provider sends. Stop for review of protocol evidence, pairing design, and compatibility matrix.
      Debrief (2026-10-18): completed all six connector slices and their local Docker
      acceptance. Production extension 0.2.0 maintained one authenticated generation
      for 600 seconds, then passed service/network recovery, changed-IP routing,
      administrative isolation, and privacy checks. Credential recovery, separate
      lifecycle upgrades, unattended mail compatibility, and source/tooling checks
      passed. CI invokes the same unattended commands. Earlier native consent,
      draft-editing, and sending-fault evidence remains separate. Programmatic draft
      replacement, synchronization behavior, and uncertain sending remain gates
      before dependent mail workflows. See [acceptance](../../reference/connector-acceptance.md).
- [x] Stage 3: Deliver authenticated account and mailbox browsing.
      Implement single-user login, session protection, the backend contract, Thunderbird adapter, mock backend, account identities, mailbox listing, and paginated message summaries in the selected UI framework. Enforce ownership through session-scoped cursors and generation-scoped handles. Per-mailbox capabilities wait for stage 5, as the 2026-11-03 note records. Add SQLite migrations for login/session state and application preferences within the ownership boundary above.
      Verification: login/logout, unauthorized browser/connector access, the persisted theme preference and session revocation across restarts, concurrent browser sessions, mailbox pagination, mock-adapter substitution, stale handles after restart/message move/folder rename, disconnect status, and absence of mail data in SQLite/logs/browser persistence.
      Quality gate: containerized checks and contract/authentication tests, then browser smoke checks against disposable mail fixtures. Stop for review of the first useful mailbox view.
      Implementation slices (2026-11-03), each a stacked draft pull request:
  1. Synchronization gate: the restart experiment, the Thunderbird policy default, and the three gate decisions.
  2. Protocol version 2: request, cancel, and reply frames for read-only operations, Unicode mail text, shared fixtures, and regenerated vectors.
  3. Server transport: the session-owned request queue, pending replies, deadlines, cancellation, the backend contract, and the generated browser API types.
  4. Browser login: password and session migrations, offline login commands, origin checks, the theme preference, and session-protected mail routes tested against a mock backend.
  5. Thunderbird adapter: `accountsRead` and `messagesRead`, transient handles invalidated by Thunderbird events, byte-bounded pages, and bounded cursors.
  6. Mailbox view: Preact login, account and mailbox selection, summaries, pagination, and explicit states.
  7. Acceptance: a disposable browsing deployment, its CI step, and documentation reconciliation.
     A message handle has no consumer until stage 4. Stage 3 checks message staleness, and folder staleness after a rename, move, or deletion, through adapter tests and cursor pages that drop moved messages.
     Debrief (2026-11-03): delivered the seven slices as stacked draft pull requests. The synchronization experiment
     found that only Thunderbird's periodic check refreshes folders other than INBOX, and only with
     `check_all_folders_for_new`, which the policy now defaults on. Folders that exist only on the server stay
     unknown until the desktop expands the account. Protocol version 2 carries read-only requests within the
     64 KiB frame limit, and a session-owned queue multiplexes them with heartbeat. Login, sessions, the theme
     preference, and protected mail routes passed their server tests against a mock backend. The adapter passed
     tests for event-driven staleness and byte-bounded pages. `make acceptance-browsing` passed against
     GreenMail through the production stack: 120 summaries in three pages, two sessions, stale handles after a
     Thunderbird restart, persistence across a Raicho restart, revocation, and no mail in Raicho's logs or
     database files. Browser inspection covered login, paging, light and dark themes, a 375-pixel layout,
     the disconnected state, and reload after reconnect, and it found an encoding fault in mail route paths,
     which is fixed and covered by a test. Automated acceptance does not stop Thunderbird while a browser
     watches, so the disconnected state and the reload after reconnect rest on that inspection and the server's
     error-category tests. Message bodies, search, and mutations remain for stages 4 and 5.
- [ ] Stage 4: Read messages, download attachments, and search.
      Extend the UI using the existing brand, implement safe plain/HTML message views with isolated sanitized HTML and remote content blocked by default, bounded attachment transfer, and Thunderbird-backed search with declared limitations.
      Verification: malicious HTML fixtures, blocked scripts/remote content, MIME/attachment handling, cancellation/size limits, search pagination, multi-account results, stale views, and no persisted mail cache.
      Quality gate: containerized checks, rendering/query tests, and browser accessibility/responsive checks. Stop for review of usable read/search workflows and privacy behavior.
- [ ] Stage 5: Organize mail through Thunderbird.
      Add read/unread, supported tags, move, trash, and archive operations with capability checks and explicit partial failures. Display results after Thunderbird reconciliation. Keep its existing filters and archive policy authoritative.
      Verification: folder changes and native Thunderbird filters reflected in the browser, same-message actions from two browser sessions, partial failures, stale handles, and disconnect after submission without automatic replay.
      Quality gate: containerized checks and mutation integration tests with disposable folders/messages. Stop for review of organization behavior and the absence of a second rule engine.
- [ ] Stage 6: Compose, save drafts, reply, and send.
      Add identity selection, replies/forwarding, bounded uploads, Thunderbird-owned drafts and sending, and honest queued/sent/unknown states. Surface unsupported behavior rather than adding a Raicho draft store or outbox.
      Verification: draft save/reopen in Thunderbird, attachments, selected sender, rejected/queued/sent outcomes, unsaved changes, restart during compose, and an uncertain send that never causes an automatic duplicate. Use an isolated mail service, not personal accounts.
      Quality gate: containerized checks and compose/send integration tests. Stop for review of the minimum daily mail workflow and any API-driven limitations.
- [ ] Stage 7: Verify operations and finish the foundation.
      Document setup, HTTPS, filter administration, mount ownership, SQLite and Thunderbird backups/restores, schema upgrades/recovery, pinned upgrades, and independent installations. Verify CI runs the same containerized checks and reconcile reference docs/ADRs with implemented behavior.
      Verification: clean-host Compose startup, full browser workflow, restart/recreate, consistent SQLite backup and restore of operational state, stopped-profile backup and restore, schema upgrade/recovery, rejected incompatible extension versions, and two isolated deployments. Inspect the SQLite database and logs after the workflow for forbidden mail data.
      Quality gate: documented containerized check suite, end-to-end fixture workflow, containerized `make lint-repo`, and `git diff --check`. Review evidence and limitations, then move this plan to `docs/planning/done/` with the final implementation commit.

## Future CI jobs

Stage 1 implements application build and test jobs with the label behavior
below. The connector stage adds the patch-coverage gate. Image publication
remains future work. Changelog releases
are specified in the [versioning reference](../../reference/versioning.md).
Use the same commands locally and in CI, and do not add empty jobs.

- `design` pull requests skip future application build, test, coverage, and release jobs. Repository integrity checks still run.
- `skip-test` skips test jobs and jobs that depend on them.
- `skip-coverage-check` skips only the patch-coverage gate.
- Expose patch coverage through `make check-patch-coverage`. Require 90% of changed executable lines, excluding tests, generated files, and vendored code.

Repository integrity checks never skip because of a label.

## Notes

- 2026-10-26 coverage: `make coverage` measures Rust, TypeScript, and Python in the tooling image, and `make check-patch-coverage` enforces the 90% gate above in a PR-only CI job. The [patch coverage decision](../../decisions/20261026-repository-layout.md#patch-coverage) records the tools and exclusions. Against `main`, the connector pull request covered 90% of its changed, measured lines.

- 2026-10-26 architecture review, guidance for stage 3: route mail commands over the authenticated session channel through a request channel attached to the active connection, so HTTP handlers can send a request and await its reply without owning the socket. Add a Thunderbird adapter layer in the extension that keeps Thunderbird objects behind the backend contract. Design the command messages in `protocol/schema/` and the browser mail API next to the [status contract](../../decisions/20261026-protocol-contracts.md#status-api). Treat the mail probe's dispatcher and command session as evidence about Thunderbird's APIs, not as code to promote, because they use an unauthenticated test protocol. None of this is built before stage 3, because nothing would use it yet.

- 2026-10-26 protocol review, stage 3 prerequisites: the session's `Channel` has one owner, so every outbound frame must come from the session task. Send requests through a bounded queue into that task, keep a map of pending replies keyed by a request `id` carried in the mail envelope, and add the queue as a third branch of the heartbeat loop's `select!`. Settle large content before designing the mail schema: `maximum_control_bytes` (64 KiB) is both the WebSocket message limit and the schema limit, so message bodies and attachments need a separate limit or chunking. Generate the browser mail API from a schema, as the status API is, rather than writing its types by hand.

- 2026-11-03 stage 3 gates: Thunderbird reports only folders it already knows. A folder other than INBOX refreshes when the desktop opens it, when an idle IMAP connection waits in it, or when the check at login or the periodic check covers it, and those checks skip Trash unless the desktop marks it. A change that leaves the unseen count, total message count, and next UID unchanged, such as a star, stays stale until the desktop opens the folder. The [synchronization decision](../../decisions/20261103-mail-synchronization.md) sets `check_all_folders_for_new` as a policy default and rules out native-tab selection. Control frames keep the 64 KiB limit. Stage 3 cuts each summary text field to the schema's code point limits and keeps every page under a byte budget below the frame limit, so one summary always fits a frame, and stage 4 sends bodies and attachments as chunks within that limit instead of raising it. Listing accounts, mailboxes, and summaries works the same for every account and mailbox, so stage 3 enforces ownership through session-scoped cursors and generation-scoped handles but advertises no capabilities. Its contract still separates `unsupported` from a disconnected backend. Per-mailbox capabilities arrive in stage 5 with the first operations that differ between mailboxes, such as move and delete.

- 2026-11-28 stage 3 transport review: a request write that stalled across the pong deadline left the pong unread and ended a healthy session. The session task now seals frames into a bounded queue of 33, two per pending request and one ping, and one writer future sends them while reads and deadlines continue. This replaces the earlier rule that neither endpoint keeps an application send queue. A frame that finds the queue full means another frame waited unsent longer than a request deadline, and it ends the session as `disconnected`. Frames are sealed when they are queued, so an ending session sends the frames already sealed before its error frame. Otherwise a replaced connector could not authenticate `session_replaced` and would keep retrying. Each frame takes its queue slot before it is sealed, so a full queue never consumes a counter, and the loop reads at most 16 frames in a row before it serves due deadlines and queued requests. The [connector contract](../../reference/connector-contract.md) records the queue.
- 2026-11-28 stage 3 production mail wiring: slice 4 runs the mail routes against a mock backend in tests, and the production mail backend answers every request `unsupported`, because the production extension ends its session on any request frame. The routes return that error, except that a cursor route answers `stale_cursor`, because no cursor is ever issued. Slice 5 must switch the server to `ConnectorBackend` with the adapter, so routes again tell a disconnected backend apart from an unsupported operation.
- 2026-11-28 stage 3 mailbox limit: the server returns at most 1000 mailboxes per account. When the connector holds more, it closes the rest of the list and sets the API's `truncated` flag. The slice 6 mailbox view must show that the list is incomplete instead of presenting it as every folder. The [connector contract](../../reference/connector-contract.md) records the limit.
- 2026-11-29 stage 3 extension send queue: slice 5 answers requests concurrently, and frame MACs count frames in order, so the extension seals and sends pongs and replies through one ordered queue. This replaces the extension half of the earlier rule that neither endpoint keeps an application send queue. The queue has no limit of its own. Every reply answers a request the server sent, and the server admits at most `maximum_pending_requests` at a time, but a request that timed out frees its slot while the extension may still queue and send its reply, which the server then ignores. The extension reconnects when its socket buffers more than `maximum_control_bytes`, instead of whenever it holds buffered data. A reply is dropped, before sealing starts, when the server cancelled its request or its connection ended, and the extension then closes any cursor the result opened. A cancel that arrives once sealing has started has no effect. The [connector contract](../../reference/connector-contract.md) records the queue.
- 2026-11-29 stage 3 acceptance cleanup: slice 7 widened `make clean`'s project name pattern for `raicho-connector-browsing-*`, and review found that a user deployment with the same name shape would lose its volumes. Acceptance runners now mark each project with a labelled volume, and `make clean` removes only marked projects. The [marker decision](../../decisions/20261129-mark-acceptance-projects.md) records it.

- Repository grounding: [architecture](../../reference/architecture.md), [project structure](../../reference/project-structure.md), [delivery workflow](../../contributing/workflow.md), and [brand guide](../../../assets/brand/README.md).
- Authoritative API references: [supported Thunderbird APIs](https://developer.thunderbird.net/add-ons/mailextensions/supported-webextension-api), [messages and transient IDs](https://webextension-api.thunderbird.net/en/mv3/messages.html), [folder IDs](https://webextension-api.thunderbird.net/en/mv3/folders.html#mailfolderid), [compose API](https://webextension-api.thunderbird.net/en/mv3/compose.html), [Manifest V3 lifecycle](https://developer.thunderbird.net/add-ons/whats-new/manifest-v3), and [extension deployment policies](https://thunderbird.github.io/policy-templates/policies/esr140/#extensionsettings). Recheck against the selected release.
- Deployment references: [jlesage image](https://github.com/jlesage/docker-thunderbird), [LinuxServer image](https://docs.linuxserver.io/images/docker-thunderbird/), [profile ownership/backups](https://support.mozilla.org/en-US/kb/profiles-where-thunderbird-stores-user-data), [Compose networking](https://docs.docker.com/compose/how-tos/networking/), and [multi-stage builds](https://docs.docker.com/build/building/multi-stage/).
- Design references: [Axum](https://docs.rs/axum/latest/axum/), [Tokio](https://tokio.rs/tokio/tutorial), [JMAP core](https://www.rfc-editor.org/rfc/rfc8620.html), and [JMAP mail](https://www.rfc-editor.org/rfc/rfc8621.html). These guide the proposed implementation and do not select a frontend framework or require full JMAP support.
- SQLite references: [deployment suitability](https://sqlite.org/whentouse.html), [consistent backups](https://sqlite.org/backup.html), and [filesystem and journal requirements](https://sqlite.org/howtocorrupt.html). The selected Rust integration must preserve these guarantees.
- Stage 1 approval includes source checks, application tests, Docker builds, disposable startup/recreation, and browser inspection. The maintainer authorized publication with the Compose/SQL follow-up. Later foundation stages remain subject to stage-specific approval.
