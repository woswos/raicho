# Mail API compatibility experiment

This records standard Thunderbird mail API behavior observed with a separate
probe extension, as designed in the
[connector plan](../planning/done/20261018-foundation-stage-two-connector.md).
Results apply to the versions below, not supported product capabilities.
Browser compose remains outside this experiment. The production extension's
read-only requests are described in the
[connector contract](connector-contract.md#thunderbird-adapter).

## Versions and isolation

| Component                | Tested version                                                                                                                                                                    |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Thunderbird              | 153.5.0 ESR, Linux amd64                                                                                                                                                          |
| Thunderbird build ID     | `20261013011825`                                                                                                                                                                  |
| Thunderbird source stamp | `9d5971ae648b0d17ab57509dcdcb0a06d3fdbe14`                                                                                                                                        |
| Mail probe               | 0.1.1 full interactive experiment, 0.1.2 unattended restart follow-up, 2026-11-03 synchronization follow-up, 2026-12-05 reading follow-up, persistent Manifest V2 background page |
| GreenMail                | 2.1.16, Linux amd64, from 2026-12-06. Earlier rows used 2.1.14                                                                                                                    |
| GreenMail image digest   | `sha256:39769604c6b0d0281d23bbb1c2238bf18f05f7bcfb7a7a79a70a10ddb4af8576`                                                                                                         |

The [test Compose deployment](../../mailprobe/compose.yaml) creates a fresh
Thunderbird profile, fictional accounts, disposable credentials, and an internal
Docker network. It has no route to real mail providers or published ports. The
optional [administration override](../../mailprobe/compose.admin.yaml) enables
the desktop listener only inside that fixture network.

The separate [probe extension](../../mailprobe/manifest.json) calls
standard Thunderbird APIs. It takes the production extension ID, so the unchanged
Thunderbird image installs it through the same managed policy and configuration.
A [test controller](../../mailprobe/tests/probe/control_server.py)
issues correlated commands without replaying them after disconnects. The
[mail proxy](../../mailprobe/tests/proxy/fault_server.py) forwards SMTP and IMAP
to GreenMail and injects bounded failures. Direct
[IMAP inspection](../../mailprobe/tests/proxy/mail_inspect.py) checks the fictional
mail independently of the extension's result. Only the test profile initializer
accesses the fixture profile. Raicho's server has no profile access.

The production XPI retains its separate manifest and excludes mail probe modules,
permissions, fixture accounts, and message content. Packaging tests enforce that
boundary. This deployment is not a production mail backend or connector protocol.

## Observed behavior of Thunderbird 153.5.0 ESR

| Operation                                     | Evidence and current result                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Background plain-text draft save              | Observed a correct draft in GreenMail after `messages.saveMessage()`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| HTML draft, attachment, selected identity     | Observed HTML, the small attachment, and `alias@raicho.test` in the saved draft.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Save result identity                          | Successful saves can return `{mode: "draft", messages: []}`. The message can be found by query after Thunderbird settles. An empty result is not proof that no draft was saved.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Programmatic reopen                           | `compose.beginNew(existingMessageId)` opens composition type `new`. The original draft remains. This does not establish in-place draft editing.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Repeated background save                      | Two calls created two drafts. No replacement operation was inferred.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| Repeated save in the same compose tab         | One edited draft after two saves, with the second body stored. The first saved numeric ID then returned `Message not found`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Draft rediscovery after Thunderbird restart   | Folder plus RFC Message-ID located drafts. Numeric IDs changed. The unattended run needed one native-tab folder selection through the standard API after its initial query returned empty.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Folder discovery                              | `Sent` and `Trash` existed on the server before Thunderbird first started, and the extension never saw them. Thunderbird listed only folders it had created or opened, such as `Drafts` and a folder made through `folders.create`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Background synchronization after restart      | Mail appended to INBOX and `Projects` while Thunderbird was stopped, and again while it ran. No folder was selected. Three runs per setting under a one-minute check interval. After restart, both folders matched within 7 seconds with `check_all_folders_for_new`, and `Projects` within 16 seconds through offline auto-sync without it. With offline download also off, `Projects` stayed empty for 150 seconds. While Thunderbird ran, a folder with an idle IMAP connection matched within 1 second, and other folders within 56 seconds through the periodic check. Without `check_all_folders_for_new`, `Projects` stayed empty for 330 seconds. Earlier runs, including two CI failures, lost folder updates to the fixture network's link loss. |
| Native reopen, edit, and resave               | Native Edit opened type `draft`. Editing Subject/body and pressing Ctrl+S left one replacement and zero original-subject drafts. The alias and attachment digest were preserved.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| Permission to send                            | `messages.send` is optional-only in this runtime and requires an explicit native permission grant. Force installation does not grant it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `sendLater` and Thunderbird-owned queue       | Message remained in Local Folders/Outbox across restart. No recipient delivery. Startup asked whether to send unsent mail, and the native check chose Later.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Immediate send                                | Exactly one fixture arrival with alias, HTML, and attachment digest verified. API returned `sendNow`, RFC Message-ID, and an empty copy list.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| Invalid input                                 | Probe rejected a non-string subject. Thunderbird rejected missing recipients and an unknown identity.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| SMTP rejection                                | One injected recipient rejection, zero SMTP acceptances and deliveries. Native error dialog appeared. The observer timed out at 30 seconds with `unknown`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| Lost connector result                         | Test controller discarded the successful response and disconnected. Reconnection occurred, with exactly one SMTP acceptance and arrival. Caller retained `unknown`, no replay.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Lost SMTP acceptance acknowledgment           | Proxy accepted one real submission and dropped its reply. Recipient received one message, while the observer timed out with `unknown`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| SMTP acceptance followed by Sent-copy failure | One acceptance and one rejected Sent APPEND, one recipient arrival, zero Sent copies. API nevertheless returned success, `sendNow`, RFC Message-ID, and `messages: []`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |

### Interpreting draft results

Inspection of `ext-messages.js` inside the pinned Thunderbird `omni.ja` explains
the empty save result. `MsgOperationWrapper` collects saved Message-IDs and
`msgsClassified` notifications separately. Its return value includes only saved
messages classified before the operation promise resolves. It filters missing
headers without turning a successful save into an error. The fixture therefore
checks settled Thunderbird queries and independent IMAP evidence. It must not
automatically repeat a save merely because the returned header list is empty.

On restart, query-only attempts remained empty for the 30-second observation
window. The successful unattended follow-up first recorded an empty query, then
selected Drafts once through MV2 `mailTabs.update({displayedFolder: folderId})`.
Subsequent queries found all three target drafts without saving again. The
evidence records `initial_matches` and `folder_selection_required` per draft.
This requires a native mail tab, but no viewer or manual click.

Pinned-runtime source inspection shows ordinary `messages.query()` enumerating
cached folder messages, without an IMAP refresh. Its `online` branch applies to
NNTP. Folder synchronization explains the observed selection dependency, but
the experiment does not establish a general background IMAP discovery strategy.
Native-tab selection changes Thunderbird's UI. Record that dependency before
building mailbox discovery, rather than editing its mail database.

### Synchronization and folder discovery

The unattended synchronization scenario stops Thunderbird, appends a message to
INBOX and `Projects` over IMAP, starts it again, and never selects a folder. In
the unattended run its 150-second deadline starts when the host script starts
Thunderbird, so the time to connect and list folders counts against it. The
native run starts the deadline when the driver runs, after the operator confirms
the restarted mail window, so operator time does not count.

Thunderbird checks INBOX at login, and every other checked folder at the same
time. A folder counts as checked when `check_all_folders_for_new` is true or the
folder's properties mark it for new-mail checks. While Thunderbird runs, a
cached connection that waits in IMAP IDLE reports new mail in its selected
folder at once. Another folder is refreshed when the desktop opens it, or by the
periodic new-mail check when it is checked. Offline auto-sync, which Thunderbird
enables by default with offline download, also updates every offline folder
once after startup. It did not run again in 330 seconds while Thunderbird ran. The forced check
skips Trash unless it is marked, so mail that another client moves into Trash
appears after the desktop opens that folder. The check compares the server's
unseen count, total message count, and next UID with the local database and
updates the folder only when one of them differs. A read or unread change triggers
the update only when it moves the unseen count. Offsetting read and unread
changes, and star or tag changes, leave those values unchanged and stay stale
until the desktop opens the folder. The
production policy sets `mail.server.default.check_all_folders_for_new` as a
default preference. Thunderbird's account wizard writes `check_new_mail`, the
check interval, and `login_at_startup` for each server, but not this preference,
so the default reaches new accounts. A per-account setting in the desktop still
overrides it. Mail that reaches a folder other than INBOX while Thunderbird runs
can therefore appear up to one check interval later when the account checks for
new mail and keeps the default, and later when Thunderbird skips a check because
the server is busy or waits for a password. An account that sets the preference
to false leaves its unmarked folders unchecked after the startup auto-sync, so
their later mail waits for the desktop to open them. Thunderbird's default
interval is 10 minutes.

The fixture network has no default route. Gecko reports that as a link loss
about one second after each start and, while it manages offline status, aborts
every IMAP connection. A folder update cut off after Thunderbird recorded the
server's counts stays stale, because later checks see no change. The fixture
profile therefore turns off `network.manage-offline-status` and
`offline.autoDetect`. Thunderbird applies the second over the first after
startup, so both are needed. Production Thunderbird keeps provider internet
access, so its network has a default route.

IMAP folder discovery is a separate limit. The pinned `about3Pane.js` asks the
server to discover mailboxes when a person expands the account in the folder pane.
No WebExtension API starts that discovery, and `folders.query` and
`accounts.list` report only folders that Thunderbird already knows. Under
Thunderbird's default `using_subscription` setting, discovery lists only
subscribed folders. A folder that another client creates therefore appears after
the desktop subscribes to it, or after the account stops showing only subscribed
folders, and the account is expanded again. The fixture account turns
subscriptions off, so the unattended run does not cover the default setting.
Raicho shows the folders Thunderbird reports and does not select folders in a
native tab. See the [synchronization decision](../decisions/20261103-mail-synchronization.md).

The edit-as-new result does not authorize a save-new/delete-old replacement
strategy. Native draft interoperability and a standard programmatic replacement
operation are separate acceptance gates. Dependent compose work needs a design
decision if the latter remains unsupported.

### Submission, copies, and uncertainty

A successful send result establishes submission, not successful Sent storage.
The primary Sent-copy failure above was not reported as an API error. Do not
infer copy success from an empty `messages` list or infer non-submission from a
timeout. Native error dialogs can also delay a background operation's result.
The fixture dismissed an SMTP rejection report without requesting a retry.

The controller and extension never replay a command after losing its result.
Fault counters independently prove the injected conditions were exercised.
The final observation checks all four submitted subjects again after 30 seconds,
requiring exactly one arrival per subject and no queued or rejected deliveries.
This is bounded experimental evidence, not a universal delivery guarantee.

### Reading, attachments, and search

The reading scenario gives the evidence behind the
[reading design](../planning/active/20261201-foundation-stage-four-reading.md).
Each row names its evidence kind. Source inspection read `ext-messages.js` and
`ExtensionMessages.sys.mjs` inside the pinned `omni.ja`. Measured rows come from
the unattended run of 2026-12-05 on one Linux workstation, after fixes that
made the load phase report failed reads and the abort its own timing. Two runs
on 2026-12-01 gave figures within a few hundred milliseconds of these for the
reads, attachments, and scans. The fixture network is internal, so the timings
exclude a real provider's latency. CI's run of 2026-12-06 on a GitHub-hosted
runner, with the sync wait and the run-failing assertions, passed with slower
figures: every read settled in 8 seconds, the seven load operations each took
at most 8.6 seconds, the abort 118 ms, and memory peaked at 1,403 from 899 MiB.

| Operation                   | Evidence kind and result                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Whole-message reads         | Source inspection: every body or attachment read streams the complete raw message into one string before parsing. Measured: `listInlineTextParts` took 2.5 seconds on a 39.7 MiB message, 2.3 seconds on a 43.8 MiB message, and 0.6 seconds on a 34.2 MiB message. `listAttachments` took 1.0, 1.0, and 0.6 seconds on the same messages.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Attachment bytes            | Measured: `getAttachmentFile` returned 1, 10, 25, and 29 MiB attachments with the seeded SHA-256 digest. In that run the probe timed the `getAttachmentFile` call alone, which took 26 ms, 154 ms, 339 ms, and 398 ms. The current probe also times the byte copy and the digest. The probe did not measure memory per attachment size.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Read timeout                | Source inspection: a message stream that has not started after 20 seconds fails, which is longer than Raicho's 15-second request deadline. No run reached it.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Message not stored offline  | Measured: in a second account with offline download and offline auto-sync off, `listInlineTextParts` returned the body in 51 ms. The run does not separate an IMAP fetch from the preview that Thunderbird fetches at the new-mail check.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| Partial messages            | Source inspection: a headers-only message from a POP3 partial download has no body parts. The fixture has no POP3 account.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `multipart/alternative`     | Measured: `listInlineTextParts` returned the `text/plain` part, then the `text/html` part.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `multipart/related`         | Measured: the plain and HTML parts are inline text parts. The `cid:` image is an attachment with an empty name, part `1.2.2`, and its content ID.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Nested `message/rfc822`     | Measured: the nested message is an attachment named `ForwardedMessage.eml`, and its text is not an inline text part of the outer message. Its reported size of 23 bytes counts the body without headers.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ISO-8859-1 quoted-printable | Measured: the inline text part arrived decoded with its umlauts intact.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Search source               | Source inspection: `messages.query` walks Thunderbird's local message databases one header at a time. It never asks the IMAP server and does not use the global search index.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Search case                 | Measured: a lower-case subject term found nothing, while lower-case author and recipient terms matched mixed-case addresses. Source inspection: subject and body terms use case-sensitive substring tests.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Search pages                | Measured: with `returnMessageListId`, `messages.query` returned the list in 1 to 2 ms. An author query over two INBOX folders returned its first and only page in 9 ms. A subject query over 120 messages returned pages of 100 and 20.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| Message-text scan           | Measured: a body scan took 48 ms over 120 small messages and 1.78 seconds over an INBOX holding about 133 MiB. Source inspection: the scan streams and parses every candidate message, one at a time.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `abortList`                 | Measured: an abort 200 ms into the INBOX body scan returned in 9 ms, and the list ended 9 ms after the abort began.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| Two accounts                | Measured: an author query over explicit INBOX folders of two accounts returned 10 messages with no duplicates. Source inspection: a query without folders also walks saved-search folders, which can return a message twice, and results follow folder order.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| Reads during sync           | Measured: with GreenMail 2.1.14, reads of the 13.7 to 43.8 MiB messages answered `Error reading message` in four of twelve runs, when Thunderbird fetched them in 64 KiB chunks before offline sync stored them whole. GreenMail 2.1.14 omitted the space RFC 3501 requires before the literal in partial `FETCH` replies (`BODY[]<0>{65536}`), so Thunderbird read every chunk as empty. Every chunked fetch in the failing runs failed, 398 of 398 in one. GreenMail issue 1114 fixed this in 2.1.16, now pinned, and a raw probe saw the space on the wire. It was a fixture bug and needs no product rule. The proving run stored every large message whole before reading it, so the reading scenario also reads a 2.7 MiB message from `reader`, which Thunderbird can fetch only in ranges. In the 2026-12-07 run against 2.1.16, which the orchestrating session ran at the maintainer's request, that read fetched 44 ranges on the reader's connections without an error. The settled reads of the same message, also fetched in ranges, found its body marker, and its attachment matched the seed. Every read settled in 6 seconds. Busy-connection lines alone, 36 there, broke no read. |
| Expunge by another client   | Measured: Thunderbird fired `messages.onDeleted` 44 seconds after the expunge, at the one-minute fixture check. Afterwards `messages.get` and `listInlineTextParts` answered `Message not found`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| Concurrent load             | Measured: all seven operations succeeded at once, and the run's evidence lists no error for any of them, nested ones included. The runner now fails when any of them reports one. Each body read spans `messages.get`, `listInlineTextParts`, and `listAttachments`, and each attachment read spans `getAttachmentFile`, the byte copy, and the digest, and all seven ran at once, so these figures are longer than the single-call rows above. Body reads of 39.7, 34.2, and 13.7 MiB messages and a small one took 5.0, 4.2, 0.8, and 0.02 seconds. Attachment reads of 25 and 29 MiB took 1.9 and 3.1 seconds, and the INBOX body scan took 6.2 seconds. The Thunderbird container's cgroup memory, which includes page cache and was sampled every 200 ms, peaked at 1,734 MiB from a baseline of 1,339 MiB. The fixture sets no memory limit.                                                                                                                                                                                                                                                                                                                                                    |

## Running the experiment

The [host runner](../../mailprobe/tests/check_mail_compatibility.bash) orchestrates
Docker builds, uniquely named disposable services, and cleanup:

```bash
make test-mailprobe acceptance-mail
bash mailprobe/tests/check_mail_compatibility.bash --native
```

- **Fixture extension.** `test-mailprobe` compiles and tests the fixture
  extension. It is not part of `build-extension` and does not change the
  production XPI. The probe modules compile with the shared production
  configuration parser, so the mail probe XPI keeps their `mailprobe/src/` paths.
- **Images.** The runner builds temporary tags for the tooling image and the
  normal Thunderbird image. GreenMail keeps its pinned upstream image, and there
  is no separate mail probe image recipe. The tooling image runs the controller,
  SMTP/IMAP fault proxy, and test driver as `mailprobe.tests` package modules,
  whose unit suites run under `test-python`.
- **Mounts.** A one-off tooling service builds the mail test XPI into a
  disposable artifact volume. Thunderbird mounts it read-only over its
  production extension directory, with volume copy-up disabled, and mounts the
  profile setup package read-only under `/opt/fixture/`. Only Thunderbird loads
  its own NSS library to seed credentials.
- **Cleanup.** The runner removes its own images, containers, networks, and
  volumes.
- **Reading.** The reading scenario seeds the MIME shapes, attachments of 1 to
  32 MiB, 120 messages in a `Bulk` folder, and two messages in a second account,
  `reader`, which keeps no offline copies. One of them, with a 2 MiB
  attachment, can only be fetched in ranges. The fault proxy counts the
  partial body fetches on the reader's own IMAP connections, and the run fails unless that read fetched in ranges
  without an error, its body carries the fixture marker, and a later read of
  its attachment matches the seed. It records read,
  search, expunge, and load evidence. While the load phase runs, a sampler inside the
  Thunderbird container reads its cgroup v2 `memory.current` every 200 ms.
  Where the container has no cgroup v2 memory files, the load still runs and
  the evidence records memory as unavailable.

The default run covers unattended draft checks, restart, and reading. After
the scenarios, the runner checks fault proxy submission, rejection, lost
acknowledgment, and Sent-copy rejection against GreenMail from inside the proxy
container. The native run adds the desktop permission checkpoint, sending
scenarios, and native draft interoperability, and needs a browser on the Linux
Docker host for those checkpoints. Grant `messages.send` through Thunderbird's permission UI when
prompted. The native flow is interactive and is not evidence of unattended
permission granting. No real account, personal profile, or provider credential
belongs in either run.

CI's `application-test` job tests the probe TypeScript sources, `lint` runs its
Python suites, and `compatibility-test` runs the default unattended runner,
including the synchronization and reading scenarios. CI explicitly skips
consent-dependent delivery, native editing, and interactive fault checks.
Their observations above remain the separately recorded manual evidence. Some
unattended runs find every restarted draft before the folder-selection fallback,
so that synchronization dependency is intermittent rather than resolved. The
[connector plan](../planning/done/20261018-foundation-stage-two-connector.md#acceptance-evidence)
records the individual runs.

The controller stores observations only in the disposable fixture volume. A
failed run prints the evidence collected so far before cleanup, with the mail
proxy and GreenMail logs and Thunderbird's IMAP and new-mail check log without
authentication lines. The proxy logs only connection events and command names.
Review its
evidence before cleanup and update this matrix with actual results. A timeout
or disconnected observer remains `unknown` unless separate evidence establishes
what happened. No scenario automatically resends an uncertain operation.

## References

- [Thunderbird messages API](https://webextension-api.thunderbird.net/en/esr-mv2/messages.html)
  documents background save/send operations. The published page identifies
  153.3.1 ESR, so runtime observations above take precedence for this experiment.
- [Thunderbird compose API](https://webextension-api.thunderbird.net/en/esr-mv2/compose.html)
  distinguishes composition windows from background operations.
- [Thunderbird folders API](https://webextension-api.thunderbird.net/en/esr-mv2/folders.html)
  and [mailTabs API](https://webextension-api.thunderbird.net/en/esr-mv2/mailTabs.html)
  describe folder inspection and native tab selection.
- [GreenMail](https://greenmail-mail-test.github.io/greenmail/) supplies the
  disposable SMTP and IMAP endpoints.
