# Foundation stage 4: read, download, and search

Status: design for review. Implementation starts after this plan merges.

## Goal

Complete stage 4 of the [foundation plan](20261017-thunderbird-first-foundation.md):
read messages, download attachments, and search, all through Thunderbird. The
browser shows a message as plain text or as sanitized HTML that cannot run
scripts or load remote content. Attachments stream to the browser within a size
limit, and search finds messages through Thunderbird's query with its declared
limitations. Raicho still stores no mail. Stage 4 is done when the six slices
below have shipped, the extended browsing suite in the
[acceptance record](../../reference/connector-acceptance.md) passes against
fictional GreenMail mail, and the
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

### Thunderbird evidence

The documentation for the pinned Extended Support Release (ESR) Manifest V2
channel lists the APIs: `messages.getFull`, `listInlineTextParts`,
`listAttachments`, `getAttachmentFile`, `query`, `continueList`, `abortList`,
and `messengerUtilities.convertToPlainText`. Reading the source of the pinned
Thunderbird 153.5.0 ESR (build `20261013011825`) answered what the
documentation leaves open:

- **Whole messages in memory.** Every body or attachment read streams the
  complete raw message into one string before parsing.
  `getAttachmentFile` then copies the attachment into a `File`. Memory grows
  with message size, so reads need size limits and a concurrency budget.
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
- **Line breaks.** Protocol strings forbid C0 control characters, so body
  text, which contains line breaks, travels base64-encoded like attachment
  bytes.
- **Evidence kind.** Slice 1 records these facts in the compatibility matrix as
  source inspection and replaces each with a measurement where its probe covers
  it.

### Content transfer

- **Pull model.** A read opens a transfer in the adapter and returns its
  metadata and a transfer cursor. The server pulls chunks with `read_transfer`
  and ends early with `close_transfer`. Each chunk is one request and one reply,
  so the existing queue, deadlines, cancellation, and generation fencing apply
  unchanged.
- **Chunks.** Each chunk carries at most 32 KiB of raw bytes as base64, which
  stays well under the 64 KiB frame limit. The limit lives in
  `protocol/limits.json`.
- **Offsets.** Each `read_transfer` names the offset it expects. A mismatch
  fails the transfer, so a lost or repeated chunk cannot corrupt the content.
- **One chunk in flight.** The server keeps one outstanding chunk per transfer.
  `shortcut: one chunk per round trip, pipeline chunks when measured downloads are too slow.`
- **Transfer budget.** At most six transfers exist per connector session, four
  for bodies and two for attachments. They have their own budget, separate from
  the 16 open lists, so a download never evicts a mailbox or search cursor and
  a list never evicts a transfer. An open past the budget answers `busy`.
- **Reads in flight.** Thunderbird keeps reading after Raicho cancels a
  request. Each budget therefore counts a Thunderbird read until its promise
  settles, not only open transfers.
- **Orphaned transfers.** A transfer that no pull has touched for 30 seconds,
  two request deadlines, closes in the adapter, which bounds how long an
  abandoned transfer holds its budget. Two server paths free the slot at once
  instead: `close_transfer` for a transfer cursor in a reply the server ignores
  because its request timed out or was cancelled, and a guard in every route
  that opens a transfer, which closes it when the HTTP handler is dropped.
- **Snapshot.** A transfer reads from the snapshot taken when it opened, so a
  message move after that does not change the bytes already promised.
- **Raw message limit.** The adapter checks the message size from
  `messages.get` before any read. A message above 40 MiB returns its headers
  and a `too_large` notice without a body read. 40 MiB fits a 25 MiB
  attachment after base64 encoding, and slice 1 measures that Thunderbird can
  read a message of that size.
- **Extension send queue.** The extension now reconnects whenever its socket
  buffers more than `maximum_control_bytes`, which two chunk replies exceed.
  Its ordered queue instead holds the next frame until the buffer drops below
  that limit, and reconnects only when the buffer stays above it for the
  5-second write bound. The content transfer decision records this change to
  the stage 3 rule.
- **Versions.** Each feature slice that adds operations bumps
  `protocol_version` once. Both images ship from one commit, as the
  [version policy](../../decisions/20261026-thunderbird-connector.md#versioning)
  requires.

### Reading

- **Operation.** `read_message` takes a message handle and a body kind. The
  reply carries the subject, author, To and Cc recipients, date, a transfer for
  the requested body, the HTML state, the attachment list with attachment
  handles, and notices for a partial message, failed decryption, or a message
  above the raw limit. Slice 2 adds the `plain` kind, and slice 3 adds `html`
  with its own protocol bump.
- **Call sequence.** The adapter calls `messages.get`, then
  `listInlineTextParts` and `listAttachments`. Each list call streams the whole
  raw message, so one `read_message` costs two streams, and the read budget
  counts it as one read until both settle. Slice 1 times the whole sequence on
  the 25 and 40 MiB messages.
- **HTML state.** The reply reports `none`, `available`, or `oversized`, so the
  view can choose plain text before it loads the frame. The name differs from
  the `too_large` notice and error code, which refuse a whole message or
  attachment.
- **Two reads for HTML.** `shortcut: an HTML message takes two read_message calls, one per route, because nothing caches the body between them, combine them when slice 1 shows the double read is too slow.`
  The view retries a `busy` message route once before it reports the failure.
- **Reply budget.** Recipients and attachments fill the reply up to a byte
  budget 4 KiB below the frame limit, as stage 3 pages do, and set `truncated`
  flags for the rest.
- **Attachment handles.** An attachment handle records its account, folder, and
  message. The adapter's folder, account, and message forget paths remove it,
  so a moved or deleted message answers `stale_handle` for its attachments too.
- **Missing messages.** A live handle whose message Thunderbird no longer finds
  answers `stale_handle`, not `failed`, so an IMAP expunge that fires no move or
  delete event still reads as stale. Slice 1 probes which events an expunge
  fires.
- **Body selection.** The adapter takes the first inline `text/plain` and the
  first inline `text/html` part. When only HTML exists, the plain text comes
  from `convertToPlainText`.
  `shortcut: further inline text parts are not shown, show them when the slice 1 probe finds them common.`
- **Body limit.** Each body part is limited to 2 MiB of UTF-8. A larger plain
  part arrives cut at a code point boundary with a truncation notice. A larger
  HTML part reports `oversized`, and the view shows plain text.
- **Browser route.** `GET /api/mail/messages/{message}` returns the
  `read_message` result with the plain text as a document in
  `protocol/schema/api.schema.json`. Plain text renders as escaped JSX text with
  preserved line breaks.
- **Staleness.** A moved or deleted message answers `stale_handle`, and the view
  says so instead of showing another message. With Thunderbird disconnected, the
  open message stays visible and is marked stale.

### HTML rendering

- **Layers.** The maintainer chose server-side sanitization in a sandboxed
  document. The sanitizer and the frame sandbox each stop scripts. The document
  policy blocks every remote load, also from CSS, which the sanitizer does not
  parse.
- **Sanitizer.** The server sanitizes with ammonia, which parses with
  html5ever, inside `spawn_blocking`, so a large document never stalls other
  routes. Scripts, frames, objects, embeds, forms, `<svg>`, `<math>`, image
  maps, event attributes, and `javascript:` URLs are removed. Relative and
  protocol-relative URLs are removed, so no link or image resolves against
  Raicho's origin. Inline `style` attributes and `<style>` elements stay for
  fidelity, so `<style>` is taken out of ammonia's default list of tags whose
  content it drops.
- **Links.** Links keep `http`, `https`, and `mailto` targets. The sanitizer
  drops any author `target` and sets `target="_blank"` with
  `rel="noopener noreferrer"`, so no link navigates the frame itself.
- **Images.** An attribute filter removes remote and `cid:` references from
  `src`, `srcset`, `<picture>` sources, and the `background` attribute and keeps
  the alternative text, which the browser shows in place of the image. A rule
  in the document's base style marks those images as blocked. `data:` images
  within the body limit stay, and `data:` links do not.
- **Document route.** `GET /api/mail/messages/{message}/document` returns the
  sanitized HTML as `text/html; charset=utf-8` with its own policy:
  `sandbox allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'`.
  It also sends `X-DNS-Prefetch-Control: off`, because the policy does not
  cover DNS prefetch of link hosts.
- **Document errors.** A stale, busy, failed, or oversized read returns a fixed
  error document under the same policy, which the frame shows. The route
  therefore answers HTML, not the JSON `ErrorDocument` that the connector
  contract requires of other routes, and its route tests name that exemption.
- **Frame.** The reading pane loads the route in an `<iframe>` with
  `sandbox="allow-popups allow-popups-to-escape-sandbox"` and a title. Without
  `allow-scripts` or `allow-same-origin`, the document runs no script and
  cannot reach the application's origin, cookies, or APIs.
- **Light frame in dark mode.** The frame keeps a light color scheme in both
  themes, as Thunderbird does, because most mail HTML assumes a white page and
  sets dark text without a background.
- **Client rules.** The browser never handles raw mail HTML, so the ESLint ban
  on raw HTML sinks in `web/src` stays.
- **Remote content.** Remote content stays blocked with no per-message opt-in
  in stage 4. The view always states that remote content is blocked.

The DOMPurify alternative was rejected. A `srcdoc` document inherits the
application's policy, which blocks inline styles. Relaxing that policy weakens
every page, and it adds an npm dependency to the client that handles login.
Plain text alone would leave most formatted mail hard to read, so it stays only
as the fallback view.

### Attachments

- **Operation.** `open_attachment` takes an attachment handle and returns its
  name, content type, size, and a transfer cursor. The adapter reads it with
  `getAttachmentFile` within the attachment share of the transfer budget.
- **Limit.** An attachment above 25 MiB fails with `too_large` before its
  transfer opens. The server also rejects an opened size above the limit,
  because it does not trust the size the extension reports, and stops a
  transfer whose bytes pass it. The browser API gains a `too_large` error code
  with status 413, so the view can tell it from a backend fault. The view also
  disables the download of an attachment whose listed size is above the limit.
- **Download route.** `GET /api/mail/attachments/{attachment}` streams chunks
  into the response as they arrive, with no disk spool. `Content-Length` comes
  from the opened size. Every download is sent as `application/octet-stream`
  with `Content-Disposition: attachment`, `nosniff`, and the policy `sandbox`,
  so no attachment renders inside Raicho's origin.
- **Download mechanism.** The view starts each download from an
  `<a download>` link, so the browser streams it to disk, offers its own cancel,
  and keeps the page when the server answers `busy`, `too_large`, or a stale
  handle. Slice 4's browser check confirms that in Firefox and Chromium.
- **File names.** Path separators, C0 and C1 controls, and bidirectional
  controls are removed from file names in the download header and in the
  attachment list. The header carries an RFC 6266 `filename*` and an ASCII
  `filename` fallback whose quotation marks and backslashes are replaced. Names
  are cut to 255 bytes, and an empty name becomes `attachment`. The repository
  has no header helper for this, so slice 4 adds it with its tests.
- **Integrity.** The server counts the bytes it streams and holds back the
  final chunk until the transfer has ended and the count equals the opened
  size. It sends that chunk only then. A transfer that fails midway, ends with
  a different count, or delivers bytes past the opened size aborts the response
  body with an error instead, so the connection resets and the browser reports
  a failed download, never a complete-looking file. An empty attachment has no
  final chunk to hold back, so the server sends its headers only after the
  transfer has ended with a count of zero.
- **Cancellation.** When the browser aborts the download, the server drops the
  stream, and the route's guard closes the transfer.

### Search

- **Matching.** Search runs through `messages.query`, as the foundation plan
  requires, and keeps Thunderbird's case-sensitive matching. The maintainer
  deferred case-insensitive search on 2026-12-01. Subject and message text match
  as substrings. Author and recipients go through Thunderbird's address
  parsing, which slice 1 measured to ignore letter case. The view states the
  matching rule next to the search field.
- **Operation.** `search_messages` takes a scope, one field, and a query of 1 to
  256 code points. A scope is a mailbox handle, an account handle, or every
  account. The field is subject, author, recipients, or message text, and each
  maps to the `queryInfo` member of the same meaning. Thunderbird combines
  members with AND, so one field per search keeps the result what the view
  says.
- **Query validation.** The route rejects a query with C0 control characters,
  or outside the length bounds, as `invalid_request` before encoding it. Such
  text would otherwise make the extension reject the frame and end the session.
  A body with an unpaired surrogate escape fails JSON parsing as a bad request.
- **Folders.** The adapter passes an explicit list of real folders to
  `messages.query` with `includeSubFolders` off. Saved-search, unified, and tag
  folders are left out, as stage 3 leaves them out of mailbox lists, so no
  message appears twice.
- **Message text.** Message-text search is limited to the mailbox scope.
  Thunderbird streams and parses every message it checks, one at a time, so its
  cost grows with the mailbox size. The raw message limit does not apply inside
  that scan, because Thunderbird runs it.
- **One scan at a time.** The adapter runs one message-text scan per connector
  session. With `returnMessageListId`, `messages.query` returns at once while
  the scan continues, so the scan counts until its message list completes or
  `abortList` confirms the abort, not until the query call returns. A second
  scan answers `busy` until then. Slice 1 measures how long `abortList` takes
  to stop a scan.
- **Busy searches.** When a new search answers `busy` because an earlier scan
  is still stopping, the view retries once a second for up to 10 seconds, then
  says that a search is already running. A newer search in the same tab
  cancels any pending retry of an older one, so an older search can never
  replace the newer search's cursor.
- **Search owners.** Each tab creates a random search identifier when the page
  loads and sends it with every search. On the server, a new search closes only
  the previous search cursor of the same browser session and search
  identifier, so a search in one tab never ends a search in another tab. Cursor
  routes still check the browser session as they do in stage 3.
- **Pages.** The adapter starts the query with `returnMessageListId`, so the
  first reply does not wait for a full page. Results reuse summary pages under
  the stage 3 byte budget, `continue_list`, and `close_list`. The adapter
  answers each page within 10 seconds, below the request deadline, and may
  answer an empty page with a cursor while Thunderbird keeps scanning. A
  Thunderbird call that is still running when the budget ends is not abandoned.
  The next `continue_list` awaits it. The browser continues automatically while
  pages are empty, for at most two minutes, then offers to keep searching.
- **Staleness.** A search cursor keeps its folder set. A rename, move, or
  deletion of any folder in that set, or deletion of an account that owns one,
  ends it with `stale_cursor`. Message moves and deletions drop results as they
  do in stage 3 lists.
- **Order.** The view says that results follow Thunderbird's folder order.
- **Browser route.** `POST /api/mail/search` takes the scope, field, query, and
  search identifier as a JSON body, so the query never appears in a URL or a reverse proxy access
  log. The origin guard already covers POST, and the body fits the 8 KiB limit.
  It returns a summary page with a server-held cursor, which the existing
  `/api/mail/cursors/{cursor}` route continues.

### Privacy and limits

- **No persistence.** Bodies and attachments exist only in request buffers on
  their way to the browser. No route caches bodies, documents, or attachments.
  The browser keeps mail only in memory and clears it at logout.
- **Response headers.** The message, document, attachment, and search routes
  send `Cache-Control: no-store` and `Referrer-Policy: no-referrer`. The GET
  routes answer HEAD with 405, so HEAD never starts a Thunderbird read. The
  global header layer in `server/src/http.rs` overrides the policy on every
  response today, so slice 3 applies it to every route except the document and
  attachment routes, which set their own. Every other route keeps
  `frame-ancestors 'none'`.
- **Logs.** Search queries, subjects, file names, and content never reach logs.
- **Declared limitations.** This list is what the view and the acceptance record
  state to the user. Encrypted messages show what Thunderbird decrypts and a
  notice when it cannot. Partial messages show headers only. Inline `cid:`
  images, remote content, further inline text parts, case-insensitive search,
  and date-ordered search results are not available in stage 4. Downloaded
  files stay on the user's device after logout, like any browser download.

## Documentation impact

These rules apply to every slice, and each slice's Documentation line names
only the documents beyond them:

- **Current state.** A slice that adds behavior updates the current state, the
  target architecture sentence about missing bodies and search, and the
  "Implemented" status bullet in [architecture](../../reference/architecture.md).
  It also updates the status lines in `README.md` and `AGENTS.md`, the
  "not implemented" sentence in the [local runtime procedure](../../operations/local-runtime.md),
  and the limits sentence in the [acceptance record](../../reference/connector-acceptance.md).
- **Protocol and routes.** A slice that adds operations updates the
  [connector contract](../../reference/connector-contract.md). A slice that adds
  routes updates every affected part of the [runtime reference](../../reference/runtime.md):
  the route list, the error table, the framing and body limit paragraphs, the
  cursor paragraph, and its statements about planned features.
- **Changelog.** Each slice adds its changelog file, as
  [versioning](../../reference/versioning.md#changelog-files) describes.
- **Verification.** Every slice checks its documents against the final
  implementation and runs `make lint-repo`, which checks local links and
  decision record headers.

## Open questions

The maintainer settled the design questions on 2026-12-01:

- **Rendering.** Server-side sanitization in a sandboxed document.
- **Remote content.** Always blocked in stage 4.
- **Inline `cid:` images.** A placeholder in stage 4.
- **Case.** Case-insensitive search is deferred.
- **Message text search.** One mailbox at a time.
- **Limits.** 25 MiB per attachment, 2 MiB per body part, and 40 MiB per raw
  message.
- **Slices.** One slice per feature.

Slice 1 answered these, except the two that the 2026-12-06 note defers:

- **Offline storage.** Does `getFull` fetch a message that is not stored
  offline from the IMAP server, and how long does it take? This decides the
  reading notices in slice 2, which owns this question.
- **Read cost.** How long and how much memory do 1, 10, and 25 MiB attachments
  take in `getAttachmentFile`, and the whole `read_message` call sequence on
  the 25 and 40 MiB messages? If 25 MiB cannot finish inside the request
  deadline, slice 4 lowers the limit. Slice 4 also owns the memory question.
- **Peak memory.** What is Thunderbird's peak memory with every transfer budget
  full and a message-text scan running, compared with the container's memory?
- **MIME shapes.** What do `listInlineTextParts` and `listAttachments` return
  for `multipart/alternative`, `multipart/related` with `cid:` images, nested
  `message/rfc822`, and ISO-8859-1 or quoted-printable bodies?
- **Expunge.** Which events does Thunderbird fire when another client expunges
  a message?
- **Search cost.** How long does a message-text scan take over the 120-message
  fixture mailbox, how long does `messages.query` take to return its first
  page, how large are its pages, and how long does `abortList` take to stop a
  scan? Do author and recipient terms match regardless of letter case?

If any answer requires a mail replica, duplicated filters, a privileged
Experiment, or a separate host daemon, implementation stops for a revised
design.

## Stages

Each slice is one stacked draft pull request that ends in a working tree and a
review checkpoint. The plan says slice where the template says stage, because
stage 4 is itself a stage of the foundation plan.

- [x] Slice 1: Reading gate.
      Outcome: shipped in #47, evidence in the [compatibility matrix](../../reference/mail-api-compatibility.md#reading-attachments-and-search) and the [message rendering](../../decisions/20261201-message-rendering.md) and [content transfer](../../decisions/20261201-content-transfer.md) decisions.
      Add a reading scenario to the mail probe and its driver. It seeds two
      accounts, fictional messages with the MIME shapes above, attachments of
      1, 10, and 25 MiB, one message above the 40 MiB raw limit, one message
      that is not stored offline, and the 120-message mailbox. It records
      reads, the `read_message` call sequence timings, a message-text scan,
      query pages, `abortList` latency, author and recipient case behavior, the
      events of an expunge by another client, and peak memory with every
      budget full and a message-text scan running. Record the source-inspection
      facts and the measured results in the compatibility matrix, marked by
      evidence kind. Add the rendering decision record, which names ammonia,
      and the content transfer decision record.
      Documentation: compatibility matrix and its running section for the
      reading scenario, the mail compatibility row and run times in the
      acceptance record, the two decision records, the
      [request decision](../../decisions/20261103-connector-requests.md) Status
      line as amended by the transfer record, and the foundation plan's open
      questions, with the rendering gate resolved and the stage 6 half of the
      semantics gate left open.
      Testing: probe unit tests, driver tests, and the unattended runner, which
      CI already runs.
      Quality gate: `make lint`, `make test-mailprobe`, `make test-python`, and
      `make acceptance-mail`. Stop for review of the evidence and any limit it
      changes.
- [x] Slice 2: Plain-text reading.
      Protocol version 3 with `read_message` for the `plain` kind,
      `read_transfer`, and `close_transfer`, shared fixtures, and regenerated
      bindings. The adapter reads bodies within the raw limit and the transfer
      budget, issues attachment handles, and expires idle transfers. The
      extension send queue waits for its socket to drain. The server
      reassembles body transfers within the 2 MiB limit, validates UTF-8 across
      chunk boundaries, closes ignored and dropped transfers, and serves the
      message route. The reading pane shows headers, plain text, and notices,
      with a back button at narrow widths.
      Documentation: the connector contract's opening, which says bodies do not
      belong in the contract, and its browser API schema bullet.
      Testing: decoder fixtures for the new frames and a reply at the byte
      budget. Adapter tests with a mock Thunderbird API for body selection,
      truncation, the HTML state, the raw limit, the transfer budget counted
      until both list calls settle, idle expiry, attachment handle
      invalidation, a missing message on a live handle, partial messages,
      offset mismatch, cancellation, and two concurrent chunk replies under the
      send queue. Connector backend tests for the pull loop: offsets, base64,
      the 2 MiB cap, UTF-8 across chunks, and closes on failure and drop. Route
      tests against the mock backend, with the new route in the unauthenticated
      route test and HEAD answering 405. Web tests for the view's states and the
      single `busy` retry.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing` to show that both images still agree, and
      browser inspection in light, dark, and 375-pixel layouts. Stop for review
      of the first readable message.
- [ ] Slice 3: Sanitized HTML.
      Protocol version 4 adds the `html` body kind. Add ammonia, the sanitizer
      module, and the document route with its headers and error document. The
      reading pane loads it in the sandboxed frame when the HTML state is
      `available` and offers the plain-text view.
      Documentation: [project structure](../../reference/project-structure.md)
      for the sanitizer module.
      Testing: decoder and adapter tests for the `html` kind and its
      `oversized` state. A malicious HTML corpus with a case for every removal
      in the HTML rendering section, plus author `target` attributes, relative
      and protocol-relative URLs, `<svg>` and `<math>` with `<style>` namespace
      confusion, CSS `url()` and `@import`, meta refresh, and a deeply nested
      2 MiB document. Server tests assert the sanitized output, that sanitizing
      it again changes nothing, that no kept `<style>` text contains `</style`,
      the document route's own headers and charset, its error document, the
      route in the unauthenticated route test, and the unchanged policy on
      every other route. Browser inspection confirms that no script runs and
      that the network panel shows no request to a remote host. DNS prefetch
      rests on the header test, because the panel does not show it.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`, `make audit`,
      `make acceptance-browsing`, and browser inspection with accessibility
      checks for the frame title and keyboard focus. Stop for review of
      rendering and privacy.
- [ ] Slice 4: Attachments.
      Protocol version 5 with `open_attachment`. The adapter reads attachments
      within the limit and the attachment share of the transfer budget. The
      browser API gains `too_large`. The server streams the download route,
      checks the opened size and the byte count, and closes transfers on
      abort. The reading pane lists attachments with name, type, and size.
      Documentation: the compatibility matrix with the measured 25 MiB transfer
      time, and reverse proxy buffering and timeout guidance for streamed
      downloads in the [browser login procedure](../../operations/browser-login.md).
      Testing: adapter tests for the limit, the budget, and cancellation.
      Connector backend tests for the attachment pull loop. Route tests for
      streaming, `Content-Length`, an opened size above the limit, a short and
      an overrun count and a midway failure that reset the connection, the final
      chunk held until the transfer ends, an empty attachment whose transfer
      fails before the headers go out, abort,
      HEAD, the unauthenticated route test, the `too_large` status, the
      headers of an attachment declared `text/html`, and file name cleaning
      with a right-to-left override name, quotation marks, a long name, and an
      empty name. Web tests for the attachment list and the disabled download
      above the limit.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing`, and a browser download check in Firefox and
      Chromium that covers a success, each error status, and the 25 MiB
      transfer time. Stop for review of transfer behavior.
- [ ] Slice 5: Search.
      Protocol version 6 with `search_messages`. The adapter builds the folder
      list, maps the field to `messages.query`, pages within its budget, and
      holds the one-scan rule. The server adds the search route with query
      validation, server-held cursors, and the close of the previous search
      for the same tab's search identifier. The browsing fixture gains its
      second account. The view creates its search identifier, retries a `busy`
      search, and adds a search field, a scope choice, a field choice with
      message text only in mailbox scope, and the matching, order, and
      limitation notes.
      Documentation: the compatibility matrix for measured search behavior,
      and the search route in the `forbidden_origin` list of the
      [browser login procedure](../../operations/browser-login.md).
      Testing: adapter tests for the field mapping, folder exclusion, the
      mailbox-only rule, the one-scan rule held until the message list
      completes or its abort is confirmed, empty pages, stale cursors after events on any folder in the set
      and after account deletion, and cancellation. Route tests for query
      validation with C0 controls, an unpaired surrogate escape, and empty and
      long queries, for cursor ownership, for a new search that closes only
      the cursor with the same search identifier while another identifier's
      search in the same browser session stays open, and for the route in the
      unauthenticated, origin, `Sec-Fetch-Site`, and content type tests. Web
      tests for automatic continuation and its two-minute limit, and for the
      `busy` retry, its 10-second limit, and its cancellation by a newer
      search in the same tab.
      Quality gate: `make lint`, `make check-protocol`, `make test-protocol`,
      `make test-server`, `make test-extension`, `make test-web`,
      `make acceptance-browsing`, and browser inspection. Stop for review of
      search results across two accounts.
- [ ] Slice 6: Acceptance.
      Extend the browsing acceptance suite, which CI already runs, with
      reading, HTML, attachment, and search scenarios against fictional
      GreenMail mail in two accounts. Check `no-store` headers, the absence of
      mail in SQLite, logs, and browser storage, a stale message after the test
      driver moves it over IMAP in a folder where Thunderbird holds an idle
      connection, and cancellation of a large download. Record the stage 4
      outcome.
      Documentation: the foundation plan's stage 4 outcome line, this plan's
      Status line, and the move of this plan to `docs/planning/done/` with its
      relative links and the foundation plan's link to it updated.
      Testing: the extended acceptance suite locally and in CI.
      Quality gate: `make lint`, `make test`, and `make acceptance-browsing`.
      Stop for review of usable read and search workflows and privacy behavior.

## Validation

- **This design.** `make lint-repo` and `git diff --check`. CI runs the
  repository and pull request guards.
- **Implementation slices.** Each slice's Testing line says what its checks
  cover, and its quality gate lists the commands. An approved slice authorizes
  the tests it names, as the [workflow](../../contributing/workflow.md#implement-and-verify)
  describes.
- **Coverage.** CI's patch coverage gate requires 90% of changed executable
  lines in every implementation slice.

## Notes

- 2026-12-05 slice 1 results. The
  [compatibility matrix](../../reference/mail-api-compatibility.md#reading-attachments-and-search)
  records the reading gate evidence.
  - **Limits.** Every limit in this design holds. A 43.8 MiB message read well
    inside the request deadline, so the 40 MiB raw limit leaves headroom for
    slower disks and providers, and the 25 MiB attachment limit stands.
  - **Parts.** Nested messages and `cid:` images arrive as attachments, as the
    body selection and placeholder rules assume.
  - **Offline reads.** The run cannot tell whether a message that is not
    stored offline came from an IMAP fetch or from the preview that
    Thunderbird fetches at the new-mail check. Slice 2's reading notices treat
    such a read as an ordinary read.
  - **Memory.** The probe measured memory only for the concurrent load, not per
    attachment size.
  - **Read call.** The probe times `listInlineTextParts` rather than `getFull`,
    because the reading operation uses that call.
- 2026-12-06 slice 1 gate: the maintainer closed slice 1 with two items
  deferred, because slice 1's probe cannot answer them without a design
  change. Slice 2 owns the offline-read question and treats such a read as an
  ordinary read. Slice 4 measures memory per attachment size before it sets
  the attachment budget. The read failures during sync came from a GreenMail
  2.1.14 bug and need no product rule, as the
  [reads during sync](../../reference/mail-api-compatibility.md#reading-attachments-and-search)
  row records. Slice 2 adds a read that forces a chunked fetch of a large
  message before offline sync stores it, since no run tested that on 2.1.16.
- 2026-12-07 slice 2 split: slice 2 ships as three stacked pull requests,
  because a protocol bump rewrites every shared fixture and both authentication
  vectors, and the slice as one change measured about 3,300 counted lines. The
  maintainer chose stacked parts under the size guard. The first part carries
  protocol version 3 with its fixtures and bindings, and the adapter answers the
  new operations with `unsupported`. The second adds the adapter's reading,
  transfers, and send queue. The third adds the server's pull loop, the message
  route, the reading pane, the documentation, and the quality gate, and checks
  this slice off. The forced chunked read from the 2026-12-06 note stays part of
  slice 2.
- 2026-12-07 slice 2 review decisions: the maintainer approved these changes to
  the third part.
  - **Read deadline.** Each chunk keeps its own request deadline, and the whole
    message read, `read_message` and every pull, also ends after one 15-second
    request deadline with `backend_timeout`. So the browser's 20-second timeout
    always sees the server's answer.
  - **Reading pane.** The pane abandons a read that another message, closing,
    or leaving the view replaces, offers no retry for a stale message but asks
    for it to be reopened from the list, and keeps keyboard focus inside it at
    narrow widths and across a retry. It shows no
    attachment list, which slice 4 adds with downloads.
- 2026-12-07 forced chunked read: the maintainer gave the forced chunked read
  its own fourth stacked part, after the third. It reads a message in the
  `reader` account, which keeps no offline copies, so Thunderbird can fetch it
  only in ranges, and the fault proxy counts those ranges. That part records
  the `make acceptance-mail` result in the compatibility matrix and checks
  this slice off, in place of the third part. Review then tightened the check
  after the recorded run, so that run covers an earlier version of it. A later
  run passed before review anchored the range pattern to `FETCH` commands,
  which Thunderbird's ranges also match, and the matrix records it without its
  range count, which was not captured.
- 2026-12-07 slice 2 inspection: the browser inspection of the third part
  found one cosmetic defect. At 375 pixels the reading pane's focus ring sits
  flush against its content, and the back button overlaps it. The maintainer
  moved the fix to slice 3, whose browser inspection checks it.
- 2026-12-08 slice 2 review fixes: the maintainer approved two more changes to
  the third part.
  - **Full outbox.** The `close_transfer` for an ignored reply falls outside the
    outbound frame queue's bound. When that queue is full, the session skips
    the close instead of ending, and the adapter's 30-second idle expiry frees
    the transfer. The orphaned transfers rule above holds otherwise.
  - **Stale message.** The loaded list still holds a moved message's old
    handle, so the pane asks the reader to choose its mailbox again to reload
    the list before reopening it.
- 2026-12-13 slice 3 split: slice 3 ships as four stacked pull requests,
  because a protocol bump rewrites every shared fixture and both authentication
  vectors, and the slice as one change measures about 2,350 counted lines. The
  first part carries protocol version 4 with the `html` body kind, its
  fixtures and bindings, and the adapter's HTML read. The second adds the
  sanitizer module with its malicious corpus. The third adds the server's HTML
  read, the document route, and its headers. The fourth adds the sandboxed
  frame in the reading pane, the focus ring fix from the 2026-12-07
  inspection, the browsing fixture's HTML message, the documentation, and the
  quality gate, and checks this slice off.
- The foundation plan's [stage 6 identity note](20261017-thunderbird-first-foundation.md#notes)
  records that identity handles survive deletion of the identity. Nothing in
  stage 4 reads identity handles.
- References: [ESR Manifest V2 messages API](https://webextension-api.thunderbird.net/en/esr-mv2/messages.html),
  [messenger utilities](https://webextension-api.thunderbird.net/en/esr-mv2/messengerUtilities.html),
  [message lists guide](https://webextension-api.thunderbird.net/en/esr-mv2/guides/messageLists.html),
  [ammonia](https://docs.rs/ammonia/latest/ammonia/),
  [iframe sandbox](https://html.spec.whatwg.org/multipage/iframe-embed-object.html#attr-iframe-sandbox),
  and [CSP sandbox](https://www.w3.org/TR/CSP3/#directive-sandbox).
