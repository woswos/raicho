# Connector acceptance

Connector acceptance runs the production connector, the credential procedure,
mailbox browsing, and the mail compatibility experiment in disposable Docker
deployments. See the
[contract](connector-contract.md), [build commands](build-test-generate.md),
[CI jobs](ci-cd.md), and [credential procedure](../operations/connector-credentials.md).
The dated results of the first acceptance are in the
[connector plan](../planning/done/20261018-foundation-stage-two-connector.md#acceptance-evidence).

## Scope

Every runner uses a uniquely named disposable project, fresh Thunderbird
profile, and generated fixture credentials. Connector checks use control traffic
and fictional rejection canaries, without mail accounts. Browsing and the separate
mail experiment use fictional GreenMail accounts on an internal network. No personal
profile or provider credential is used. Each runner marks its project for
`make clean`, then removes its owned containers, volumes, networks, temporary
credentials, and fixture image tags. It removes the marker only once its Docker
teardown succeeds. In CI a final
step removes them after a cancellation or timeout, as
[acceptance cleanup](ci-cd.md#acceptance-cleanup) describes.

| Runner               | Verifies                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| -------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Production connector | Packaged XPI contents, runtime policy, one authenticated generation through the idle observation, rejected proofs and mail-canary payloads, restart and recreation of every service, network interruption, a changed Raicho address without gateway recreation, internal connector networks, browser-route and administrative isolation, a same-profile upgrade, and absence of the token and canaries from logs, diagnostics, and SQLite.                                                                                 |
| Credential procedure | Provisioning, persistence, rotation interruption at both publication points, revocation and restart rejection, explicit reactivation, file access, and token exclusion.                                                                                                                                                                                                                                                                                                                                                    |
| Mailbox browsing     | Offline password provisioning, rejection without a session, two concurrent sessions and logout, the fixture account's identities and inbox, 120 summaries paginated newest first without overlap, cursors confined to their session, `backend_disconnected` answers from the accounts, messages, and cursor routes while Thunderbird is stopped, stale handles and cursors once it restarts, session and theme persistence across a Raicho restart, revocation, and absence of mail from Raicho's logs and database files. |
| Mail compatibility   | Fixture tests, draft, identity, and attachment checks, rediscovery after restart, body, attachment, and search reads across two accounts with their timings and the peak memory of their concurrent load, and fault proxy integration. Native and delivery-dependent phases report `not_run` without `--native`.                                                                                                                                                                                                           |

## CI and reproduction

The workflow invokes the same commands used locally:

```bash
make lint test acceptance
```

`make acceptance` also runs the runtime suite, which CI's `runtime-test` job runs
as `make acceptance-runtime`. It checks unconfigured startup, persistence,
administrative isolation, and independent readiness. Source regression tests
check CI runner coverage and label policy. Local command success does not
establish a hosted GitHub Actions result.

## Limits

- Production reads accounts, mailboxes, summaries, and plain-text messages.
  HTML bodies, attachments, search, mutations, and compose are planned in the
  [foundation plan](../planning/active/20261017-thunderbird-first-foundation.md).
- Browsing acceptance covers the fixture's INBOX. Stale handles after a message
  move or folder rename need Thunderbird-side changes that production permissions
  exclude, so the [adapter tests](connector-contract.md#thunderbird-adapter) cover
  them. Web tests check when the mail view decides to warn about a disconnection
  and to reload after a reconnect. The view's wiring of those decisions and its
  rendering are checked by inspecting the running page.
- The [mail compatibility matrix](mail-api-compatibility.md#running-the-experiment)
  records the manual send-consent, native draft-editing, and fault evidence, and
  what CI repeats.
- Standard programmatic draft replacement remains unproven. Native editing works,
  background saves can create duplicates, and restart discovery can require native
  folder selection. Resolve these gates before dependent mail workflows.
- A send result does not prove Sent-copy success. Lost results remain `unknown`
  and are never automatically replayed.
- The idle observation lasts ten minutes locally and on pushes to `main`. PRs
  observe two minutes, as [CI](ci-cd.md#jobs) describes.
- The connector runner requires a heartbeat on its first and final connection
  checks, during the idle observation, and after the rejected proofs. After each
  restart, recreation, and network recovery it requires only a new authenticated
  session, so those steps do not each wait a heartbeat interval.
- The ten-minute observation is bounded evidence for this pinned runtime and
  persistent MV2 background. It is not evidence for MV3 or future releases.

## Production connector

```bash
make test-server test-extension test-web acceptance-connector
```

The host runner owns a fresh `raicho-connector-...` deployment and credentials,
uses the production XPI, and needs no provider accounts. Beyond the
[scope](#scope) above, it checks these details:

- **Idle observation.** Before the recovery tests it observes one authenticated
  generation for at least 600 seconds and requires ongoing heartbeat progress. A
  reconnect, counter reset, or heartbeat stall fails the check.
  `RAICHO_IDLE_SECONDS` shortens the observation, as CI does on pull requests.
- **Isolation.** It checks proxy route restrictions, the separate browser
  listener, and administrative isolation by actual container IP, and checks
  logs, database contents, and mount boundaries before removing its resources.
- **Stored data.** It rejects unexpected application tables, and checks the
  Thunderbird runtime policy and a profile sentinel across restarts.
- **Upgrade.** It builds the production XPI as version 65535.0.0 into a
  disposable volume, mounts it over the image's extension directory, and requires
  the same profile to activate that version and reconnect.

It runs unchanged in CI's `connector-test` job.

## Credential persistence

```bash
make test-server lint-repo lint-sql format-check-sql acceptance-credentials
```

The source checks in `server/tests/` cover credential state transitions,
token-file recovery and safety, and the live connection check. The host runner
owns a disposable Docker deployment and checks the actual provisioning,
rotation, revocation, restart, file permissions, and mount boundary. Successful
provisioning requires a live authenticated heartbeat before it removes the
previous token file. The [credential runbook](../operations/connector-credentials.md)
documents the operator commands under `deploy/credentials/` and the recovery
states. The runner runs unchanged in CI's `credentials-test` job.

## Run times

After cached image builds, the connector runner takes about 14 minutes, ten of
them its idle observation. The credential runner takes about 5 minutes and the
mail runner about 3, a minute more than before its reading scenario. The
runners also run unchanged from a linked worktree, which tests a fixed commit
while editing continues in another checkout.
