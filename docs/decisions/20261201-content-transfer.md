# Pull message content in chunks over the signed session

- Status: accepted
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

Stage 4 moves message bodies and attachments from Thunderbird to the browser.
The [request decision](20261103-connector-requests.md) keeps every control
frame within 64 KiB and allows one reply per request. Protocol strings forbid
C0 control characters, and body text contains line breaks. Thunderbird 153.5.0
loads the whole raw message into memory for every body or attachment read, and
it keeps reading after Raicho cancels a request. The extension reconnects
whenever its socket buffers more than 64 KiB, so two large replies in a row
would end the session.

## Decision

Content travels as base64 chunks that the server pulls, as the
[stage 4 design](../planning/active/20261201-foundation-stage-four-reading.md#content-transfer)
describes.

- **Transfers.** A read opens a transfer in the adapter and returns a transfer
  cursor. The server pulls each chunk of at most 32 KiB with a request that
  names the expected offset, and ends early with a close request. Each chunk is
  one request and one reply.
- **Budgets.** A connector session holds at most four body transfers and two
  attachment transfers, separate from the open lists. Each counts until
  Thunderbird's read settles. A transfer with no pull for 30 seconds closes.
- **Limits.** Raw messages above 40 MiB, body parts above 2 MiB, and
  attachments above 25 MiB are refused or cut as the design states.
- **Send queue.** The extension's ordered send queue holds the next frame while
  its socket buffers more than `maximum_control_bytes`, and reconnects only
  when the buffer stays above that for the 5-second write bound.

## Consequences

Content reuses the existing queue, deadlines, cancellation, MACs, and
generation fencing, and no frame grows past 64 KiB. Base64 adds a third to
every transfer, and one chunk per round trip bounds throughput until
measurements call for pipelining. The send queue change replaces the stage 3
rule that reconnected on any buffered amount above the frame limit. This
record amends the request decision for content, while list requests keep its
rules.
