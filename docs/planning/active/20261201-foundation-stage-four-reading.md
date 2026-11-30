# Foundation stage 4: read, download, and search

Status: design for review. Implementation starts after this plan merges.

## Goal

Complete stage 4 of the [foundation plan](20261017-thunderbird-first-foundation.md):
read messages, download attachments, and search, all through Thunderbird. The
browser shows a message as plain text or as sanitized HTML that cannot run
scripts or load remote content. Attachments stream to the browser within a size
limit, and search finds messages through Thunderbird's query with its declared
limitations. Raicho still stores no
mail. Stage 4 is done when the six slices below have shipped, the reading suite
in the [acceptance record](../../reference/connector-acceptance.md) passes
against fictional GreenMail mail, and the
[compatibility matrix](../../reference/mail-api-compatibility.md) records the
measured Thunderbird behavior behind every limit.

## Approach

### Grounding

- **Stage 3 base.** Protocol version 2 carries read-only list requests over the
  signed session. The adapter in `extension/src/mail_adapter.ts` issues
  generation-scoped message handles that nothing reads yet. The server's
  `mail` module, the routes in `server/src/http/mail_routes.rs`, and the Preact
  view in `web/src/mail_view.tsx` show summaries only.
- **Permissions.** The production extension already holds `messagesRead`, which
  covers every API below. Stage 4 adds no permission and no native prompt.
- **Brand.** The reading pane follows the showcase layout in
  `assets/brand/showcase/inbox.html` and the tokens in `assets/brand/tokens.css`.
- **Ownership.** Bodies and attachments exist only in request buffers on their
  way to the browser. No route caches them, and no log line carries them.

### Thunderbird evidence

The documentation for the pinned ESR Manifest V2 channel lists the APIs:
`messages.getFull`, `listInlineTextParts`, `listAttachments`,
`getAttachmentFile`, `query`, `continueList`, `abortList`, and
`messengerUtilities.convertToPlainText`. Reading the source of the pinned
Thunderbird 153.5.0 ESR (build `20261013011825`) answered what the
documentation leaves open:

- **Whole messages in memory.** Every body or attachment read streams the
  complete raw message into one string before parsing.
  `getAttachmentFile` then copies the attachment into a `File`. Memory grows
  with message size, so attachments need a size limit.
- **Read timeout.** Thunderbird fails a message stream that has not started
  after 20 seconds. Raicho's request deadline is 15 seconds, so a slow read
  reaches Raicho as a timeout first.
- **Search is a scan.** `messages.query` walks the local message databases one
  header at a time. It never asks the IMAP server and does not use Thunderbird's
  global index. Subject and body terms match with case-sensitive substring
  tests, and a body term streams and parses every candidate message.
- **Duplicates and order.** A query without folders walks every account root
  with its subfolders, and saved-search folders yield cached hits from other
  folders, so one message can appear twice. Results follow folder enumeration
  order, not date order.
- **Partial messages.** A headers-only message (POP3 partial download) has no
  body parts.

Protocol strings forbid C0 control characters, so body text, which contains
line breaks, travels base64-encoded like attachment bytes. Slice 1 records
these facts in the compatibility matrix as source inspection and replaces each
with a measurement where its probe covers it.

### Content transfer

- **Pull model.** A read opens a transfer in the adapter and returns its
  metadata and a transfer cursor. The server pulls chunks with `read_transfer`
  and ends early with `close_transfer`. Each chunk is one request and one reply,
  so the existing queue, deadlines, cancellation, and generation fencing apply
  unchanged.
- **Chunks.** Each chunk carries at most 32 KiB of raw bytes as base64, which
  stays well under the 64 KiB frame limit. The limit lives in
  `protocol/limits.json`.
- **Cursors.** Transfer cursors count toward the adapter's open-list budget and
  idle expiry, but an active transfer is never evicted to make room. An open
  past the budget answers `busy`. A transfer reads from the snapshot taken when
  it opened, so a message move after that does not change the bytes already
  promised.
- **Offsets.** Each `read_transfer` names the offset it expects. A mismatch
  fails the transfer, so a lost or repeated chunk cannot corrupt the content.
- **One chunk in flight.** The server keeps one outstanding chunk per transfer.
  `shortcut: one chunk per round trip, pipeline chunks when measured downloads are too slow.`
- **Raw message limit.** Thunderbird loads the whole raw message for every
  read, so the adapter checks the message size from `messages.get` first. A
  message above the raw limit returns its headers and a `too_large` notice
  without a body read. The limit is 40 MiB, enough for a 25 MiB attachment
  after base64 encoding, and slice 1 measures that Thunderbird can read a
  message of that size.
- **Reads in flight.** Thunderbird keeps reading after Raicho cancels a request.
  Body and attachment budgets therefore count Thunderbird reads until their
  promise settles, not only open transfers.
- **Versions.** Each feature slice that adds operations bumps
  `protocol_version` once. Both images ship from one commit, as the
  [version policy](../../decisions/20261026-thunderbird-connector.md#versioning)
  requires.

### Reading

- **Operation.** `read_message` takes a message handle and a body kind, `plain`
  or `html`. The reply carries the subject, author, To and Cc recipients, date,
  a transfer for the requested body, whether an HTML part exists, the attachment
  list with attachment handles, and notices for a partial message, failed
  decryption, or a message above the raw limit. The message route asks for
  `plain`, and the document route asks for `html`, so both arrive in protocol
  version 3.
- **Reply budget.** Recipients and attachments fill the reply up to a byte
  budget 4 KiB below the frame limit, as stage 3 pages do, and set `truncated`
  flags for the rest.
- **Reads per session.** At most four body reads run in Thunderbird at once.
  Another read answers `busy`.
- **Body selection.** The adapter takes the first inline `text/plain` and the
  first inline `text/html` part from `listInlineTextParts`. When only HTML
  exists, the plain text comes from `convertToPlainText`. Further inline text
  parts are a declared limitation until the slice 1 probe shows how often
  Thunderbird returns them.
- **Body limit.** Each body part is limited to 2 MiB of UTF-8. A larger plain
  part arrives cut at a code point boundary with a truncation notice. A larger
  HTML part is not rendered, and the view falls back to plain text.
- **Browser route.** `GET /api/mail/messages/{message}` returns the header
  fields, the plain text, the HTML flag, attachment metadata, and notices as a
  document in `protocol/schema/api.schema.json`. Plain text renders as escaped
  JSX text with preserved line breaks.
- **Staleness.** A moved or deleted message answers `stale_handle`, and the view
  says so instead of showing another message. With Thunderbird disconnected, the
  open message stays visible and is marked stale. Logout clears it.

### HTML rendering

The maintainer chose server-side sanitization in a sandboxed document. Two
layers protect the client. The sanitizer and the frame sandbox each stop
scripts. The document policy blocks every remote load. That also covers loads
from CSS, which the sanitizer does not parse.

- **Sanitizer.** The server sanitizes with [ammonia](https://github.com/rust-ammonia/ammonia),
  which parses with html5ever. Scripts, frames, objects, embeds, forms, event
  attributes, and `javascript:` URLs are removed. Inline `style` attributes and
  `<style>` elements stay for fidelity, so `<style>` is taken out of ammonia's
  default list of tags whose content it drops. Links keep `http`, `https`, and
  `mailto` targets and open in a new browsing context with
  `rel="noopener noreferrer"`.
- **Images.** Remote and `cid:` references in `src`, `srcset`, `<picture>`
  sources, and the `background` attribute become text placeholders that keep
  the alternative text. `data:` images within the body limit stay.
- **Document route.** `GET /api/mail/messages/{message}/document` returns the
  sanitized HTML with its own policy:
  `sandbox allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'`.
  It also sends `no-store`, `nosniff`, and `no-referrer`. Every other route
  keeps the current policy and `frame-ancestors 'none'`. The global header
  layer in `server/src/http.rs` overrides the policy on every response today,
  so slice 3 applies it to every route except the document route.
- **Frame.** The reading pane loads the route in an `<iframe>` with the same
  `sandbox` tokens and a title. Without `allow-scripts` or `allow-same-origin`,
  the document runs no script and cannot reach the application's origin,
  cookies, or APIs.
- **Light frame in dark mode.** The frame keeps a light color scheme in both
  themes, as Thunderbird does, because most mail HTML assumes a white page and
  sets dark text without a background.
- **Client rules.** The browser never handles raw mail HTML, so the ESLint ban
  on raw HTML sinks in `web/src` stays.
- **Remote content.** Remote content stays blocked with no per-message opt-in
  in stage 4. The view always states that remote content is blocked.

Rejected options:

- **Plain text only.** Safe, but most newsletters and formatted mail become hard
  to read. Plain text remains the fallback view.
- **DOMPurify in a `srcdoc` frame.** A `srcdoc` document inherits the
  application's policy, which blocks inline styles. Relaxing that policy weakens
  every page, and it adds an npm dependency to the client that handles login.

### Attachments

- **Operation.** `open_attachment` takes an attachment handle and returns its
  name, content type, size, and a transfer cursor. The adapter reads it with
  `getAttachmentFile`.
- **Limit.** An attachment above 25 MiB fails with `too_large` before its
  transfer opens. The server also stops a transfer whose decoded bytes pass that
  limit. At most two attachment reads or transfers run per connector session,
  counted until Thunderbird's read settles. Together with the raw message limit
  this bounds the adapter's attachment memory. A third download answers `busy`,
  which the route returns as 503 and the view reports as "Too many downloads,
  try again shortly".
- **Download route.** `GET /api/mail/attachments/{attachment}` streams chunks
  into the response as they arrive, with no disk spool. `Content-Length` comes
  from the opened file's size. Every download is sent as
  `application/octet-stream` with `Content-Disposition: attachment`, an RFC 6266
  `filename*` and an ASCII `filename` fallback, `nosniff`, a `sandbox` policy,
  and `no-store`, so no attachment renders inside Raicho's origin.
- **File names.** Path separators, C0 and C1 controls, and bidirectional
  controls are removed from file names in the download header and in the
  attachment list.
- **Cancellation and failure.** When the browser aborts the download, the server
  drops the stream and closes the transfer. A transfer that fails midway aborts
  the response body with an error, so the connection resets and the browser
  reports a failed download instead of a short file.

### Search

Search runs through `messages.query`, as the foundation plan requires, and
keeps Thunderbird's matching. The maintainer deferred case-insensitive search on
2026-12-01, because Thunderbird 153.5.0 offers no such option and matching in
the adapter would change the foundation plan's ownership rule.

- **Operation.** `search_messages` takes a scope, one field, and a query of at
  most 256 code points. A scope is a mailbox handle, an account handle, or every
  account. The field is subject, author, recipients, or message text, and each
  maps to the `queryInfo` member of the same meaning. Thunderbird combines
  members with AND, so one field per search keeps the result what the view
  says.
- **Folders.** The adapter passes an explicit list of real folders to
  `messages.query` with `includeSubFolders` off. Saved-search, unified, and tag
  folders are left out, as stage 3 leaves them out of mailbox lists, so no
  message appears twice.
- **Matching.** Subject and message text match case-sensitively as substrings.
  Author and recipients go through Thunderbird's address parsing, and slice 1
  measures their case behavior. The view states the matching rule next to the
  search field.
- **Message text.** Message-text search is limited to the mailbox scope.
  Thunderbird streams and parses every message it checks, one at a time, so its
  cost grows with the mailbox size. The raw message limit does not apply inside
  that scan, because Thunderbird runs it.
- **Pages.** The adapter starts the query with `returnMessageListId`, so the
  first reply does not wait for a full page. Results reuse summary pages under
  the stage 3 byte budget, `continue_list`, and `close_list`. The adapter
  answers each page within 10 seconds, below the request deadline, and may
  answer an empty page with a cursor while Thunderbird keeps scanning. A
  Thunderbird call that is still running when the budget ends is not abandoned.
  The next `continue_list` awaits it. The browser continues automatically while
  pages are empty, for at most two minutes, then offers to keep searching.
- **Order.** Results arrive in Thunderbird's folder order, not by date. The view
  says so.
- **Browser route.** `POST /api/mail/search` takes the scope and query as a
  JSON body, so the query never appears in a URL or a reverse proxy access log.
  The origin guard already covers POST, and the body fits the 8 KiB limit. It
  returns a summary page with a server-held cursor, which the existing
  `/api/mail/cursors/{cursor}` route continues.

### Privacy and limits

- **No persistence.** No route caches bodies, documents, or attachments. Sensitive
  responses carry `Cache-Control: no-store`. The browser keeps mail only in
  memory and clears it at logout.
- **Logs.** Search queries, subjects, file names, and content never reach logs.
- **Declared limitations.** Encrypted messages show what Thunderbird decrypts
  and a notice when it cannot. Partial messages show headers only. Inline `cid:`
  images, remote content, further inline text parts, case-insensitive search,
  and date-ordered search results are not available in stage 4.

## Documentation impact

- **Slice 1.** The [compatibility matrix](../../reference/mail-api-compatibility.md)
  gains the source-inspection facts, the reading probe results, and the search
  semantics. Two new decision records cover rendering and content
  transfer. The transfer record states that it amends the
  [request decision](../../decisions/20261103-connector-requests.md). The
  [build reference](../../reference/build-test-generate.md) describes any new
  runner scenario.
- **Slices 2 to 5.** Each updates the [connector contract](../../reference/connector-contract.md)
  for its operations and limits, the [runtime reference](../../reference/runtime.md)
  for its routes and headers, the current state in
  [architecture](../../reference/architecture.md), and the status lines in
  `README.md` and `AGENTS.md`. Slice 2 rewrites the contract's opening, which
  says bodies and attachments do not belong in it. Slice 3 records the ammonia
  dependency in the rendering decision, passes `make audit`, and updates
  [project structure](../../reference/project-structure.md) if the sanitizer
  becomes its own module. Slice 4 adds reverse proxy buffering and timeout
  guidance for streamed downloads to the
  [browser login procedure](../../operations/browser-login.md).
- **Slice 6.** The [acceptance record](../../reference/connector-acceptance.md),
  the [CI reference](../../reference/ci-cd.md), and the foundation plan's stage 4
  outcome line. The final commit moves this plan to `docs/planning/done/`.
- **Verification.** Every slice checks its documents against the final
  implementation and runs `make lint-repo`, which checks local links and
  decision record headers.

## Open questions

The maintainer settled the design questions on 2026-12-01:

- **Rendering.** Server-side sanitization in a sandboxed document.
- **Remote content.** Always blocked in stage 4.
- **Inline `cid:` images.** A placeholder in stage 4.
- **Case.** Search keeps Thunderbird's case-sensitive matching. Case-insensitive
  search is deferred.
- **Message text search.** One mailbox at a time.
- **Limits.** 25 MiB per attachment, 2 MiB per body part, and 40 MiB per raw
  message.
- **Slices.** One slice per feature.

Slice 1 must still answer these before the dependent slices start:

- **Offline storage.** Does `getFull` fetch a message that is not stored
  offline from the IMAP server, and how long does it take? This decides the
  reading notices in slice 2.
- **Attachment cost.** How long and how much memory do 1, 10, and 25 MiB
  attachments take in `getAttachmentFile`, and a body read of the same
  messages? If 25 MiB cannot finish inside the request deadline, slice 4 lowers
  the limit and the plan records why. The same runs set the raw message limit.
- **MIME shapes.** What do `listInlineTextParts` and `listAttachments` return
  for `multipart/alternative`, `multipart/related` with `cid:` images, nested
  `message/rfc822`, and ISO-8859-1 or quoted-printable bodies?
- **Search cost.** How long does a message-text scan take over the 120-message
  fixture mailbox, how long does `messages.query` take to return its first
  page, and how large are its pages? Do author and recipient terms match
  regardless of letter case?

If any answer requires a mail replica, duplicated filters, a privileged
Experiment, or a separate host daemon, implementation stops for a revised
design.

## Stages

Each slice is one stacked draft pull request with tests written before the
behavior, a working tree, and a review checkpoint. Application tests and
deployments run only with the maintainer's approval of each command.

- [ ] Slice 1: Reading gate.
      Add a reading scenario to the mail probe and its driver. It seeds
      fictional messages with the MIME shapes above, attachments of 1, 10, and
      25 MiB, one message above the 40 MiB raw limit, and two accounts, then
      records reads, timings, and query pages.
      Record the source-inspection facts and the measured results in the
      compatibility matrix, marked by evidence kind. Add the rendering and
      content transfer decision records.
      Documentation: compatibility matrix, the two decision records, and the
      build reference when the runner gains an option.
      Testing: probe unit tests, driver tests, and the unattended runner, which
      CI already runs.
      Quality gate: `make lint`, `make test-mailprobe`, `make test-python`, and
      `make acceptance-mail`. Stop for review of the evidence and any limit it
      changes.
- [ ] Slice 2: Plain-text reading.
      Protocol version 3 with `read_message` for both body kinds,
      `read_transfer`, and `close_transfer`, shared fixtures, and regenerated
      bindings. The adapter reads bodies within the raw limit and the read
      budget, and issues attachment handles. The server reassembles body
      transfers within the 2 MiB limit, validates UTF-8, and serves the message
      route. The reading pane shows headers, plain text, and notices, with a
      back button at narrow widths.
      Documentation: connector contract, runtime reference, architecture,
      `README.md`, and `AGENTS.md`.
      Testing: decoder fixtures for the new frames and a reply at the byte
      budget, adapter tests with a mock Thunderbird API for body selection,
      truncation, the raw limit, the read budget, partial messages, stale
      handles, offset mismatch, and cancellation, server route tests against the
      mock backend, and web tests for the view's states.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing` to show that both images still agree, and
      browser inspection in light, dark, and 375-pixel layouts. Stop for review
      of the first readable message.
- [ ] Slice 3: Sanitized HTML.
      Add ammonia, the sanitizer module, and the document route with its
      headers. The reading pane loads it in the sandboxed frame and offers the
      plain-text view.
      Documentation: runtime reference, architecture, the rendering decision
      record, `README.md`, and `AGENTS.md`.
      Testing: a malicious HTML corpus with scripts, event attributes,
      `javascript:` and `data:` links, forms, frames, SVG scripts, CSS `url()`
      and `@import`, meta refresh, and remote and `cid:` images in `src`,
      `srcset`, `<picture>`, and `background`. Server tests assert the sanitized
      output, the document route's own policy, and the unchanged policy on every
      other route. Browser inspection confirms that no script runs and that no
      request leaves for a remote host, even from CSS.
      Quality gate: `make lint`, `make test-server`, `make test-web`,
      `make audit`, and browser inspection with accessibility checks for the
      frame title and keyboard focus. Stop for review of rendering and privacy.
- [ ] Slice 4: Attachments.
      Protocol version 4 with `open_attachment`. The adapter reads attachments
      within the limit and the per-session transfer budget. The server streams
      the download route and closes transfers on abort. The reading pane lists
      attachments with name, type, and size.
      Documentation: connector contract, runtime reference, architecture,
      `README.md`, and `AGENTS.md`.
      Testing: adapter tests for the limit, the budget counted until reads
      settle, non-eviction, and cancellation, server tests for streaming,
      `Content-Length`, a failure that resets the connection, abort, file name
      cleaning with a right-to-left override name, and headers, and web tests
      for the attachment list and the `busy` message.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing`, and a browser download check that records the
      25 MiB transfer time. Stop for review of transfer behavior.
- [ ] Slice 5: Search.
      Protocol version 5 with `search_messages`. The adapter builds the folder
      list, maps the field to `messages.query`, and pages within its budget.
      The server adds the search route with server-held cursors. The view adds
      a search field, a scope choice, a field choice with message text only in
      mailbox scope, and the matching, order, and limitation notes.
      Documentation: connector contract, runtime reference, architecture,
      compatibility matrix for measured search behavior, `README.md`, and
      `AGENTS.md`.
      Testing: adapter tests for the field mapping, folder exclusion, the
      mailbox-only message-text rule, empty pages, stale cursors after folder events, and cancellation, server
      tests for the route and cursor ownership, and web tests for automatic
      continuation and its two-minute limit.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing`, and browser inspection. Stop for review of
      search results across two accounts.
- [ ] Slice 6: Acceptance.
      Extend the browsing acceptance suite with reading, HTML, attachment, and
      search scenarios against fictional GreenMail mail in two accounts. Check
      `no-store` headers, the absence of mail in SQLite, logs, and browser
      storage, a stale message after a move in the desktop, and cancellation of
      a large download. Add its CI step and record the stage 4 outcome.
      Documentation: acceptance record, CI reference, architecture, the
      foundation plan's stage 4 outcome line, and the move of this plan to
      `docs/planning/done/`.
      Testing: the extended acceptance suite locally and in CI.
      Quality gate: `make lint`, `make test`, and `make acceptance-browsing`.
      Stop for review of usable read and search workflows and privacy behavior.

## Validation

- **This design.** `make lint-repo` and `git diff --check`. CI runs the
  repository and pull request guards.
- **Source checks.** `make lint` and `make test` cover formatting, generated
  protocol drift, Rust, TypeScript, and Python suites in the tooling image.
- **Protocol.** `make check-protocol` and `make test-protocol` compare generated
  bindings and run the shared fixtures in both languages.
- **Thunderbird evidence.** `make acceptance-mail` runs the unattended probe
  scenarios. Slice 1 adds the reading scenario to them.
- **End to end.** `make acceptance-browsing` runs the production stack against
  GreenMail. Slices that bump the protocol run it to show that both images still
  agree, and slice 6 extends it.
- **Coverage.** CI's patch coverage gate requires 90% of changed executable
  lines in every implementation slice.
- **Dependencies.** `make audit` checks the ammonia addition in slice 3.

## Notes

- The foundation plan's [stage 6 identity note](20261017-thunderbird-first-foundation.md#notes)
  records that identity handles survive deletion of the identity. Nothing in
  stage 4 reads identity handles.
- References: [ESR Manifest V2 messages API](https://webextension-api.thunderbird.net/en/esr-mv2/messages.html),
  [messenger utilities](https://webextension-api.thunderbird.net/en/esr-mv2/messengerUtilities.html),
  [message lists guide](https://webextension-api.thunderbird.net/en/esr-mv2/guides/messageLists.html),
  [ammonia](https://docs.rs/ammonia/latest/ammonia/),
  [iframe sandbox](https://html.spec.whatwg.org/multipage/iframe-embed-object.html#attr-iframe-sandbox),
  and [CSP sandbox](https://www.w3.org/TR/CSP3/#directive-sandbox).
