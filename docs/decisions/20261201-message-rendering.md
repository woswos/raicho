# Render mail HTML as a sanitized, sandboxed document

- Status: accepted
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

Stage 4 shows message bodies in the browser. Mail HTML is untrusted. It can
carry scripts, forms, tracking images, and CSS that loads remote resources. The
browser client runs under `default-src 'self'`, and an ESLint rule keeps raw
HTML sinks out of `web/src`. The foundation plan requires isolated, sanitized
HTML with remote content blocked by default. The
[stage 4 design](../planning/active/20261201-foundation-stage-four-reading.md#html-rendering)
compared three options:

- **Plain text only.** Safe, but most formatted mail becomes hard to read.
- **DOMPurify in a `srcdoc` frame.** A `srcdoc` document inherits the
  application's policy, which blocks the inline styles that mail relies on.
  Relaxing it weakens every page and adds an npm dependency to the client that
  handles login.
- **Server-side sanitization in a sandboxed document.** The server serves the
  sanitized HTML from its own route with its own policy.

## Decision

The server sanitizes mail HTML with [ammonia](https://github.com/rust-ammonia/ammonia)
and serves it from a document route under its own policy:
`sandbox allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'`.
The reading pane shows that route in an `<iframe>` with the same sandbox tokens
and no `allow-scripts` or `allow-same-origin`.

- **Sanitizer.** Ammonia removes scripts, frames, objects, embeds, forms, SVG,
  MathML, image maps, event attributes, `javascript:` URLs, and relative URLs.
  It keeps inline styles and `<style>` elements, and forces links into a new
  browsing context.
- **Remote content.** Remote and `cid:` images become placeholders. Remote
  content stays blocked, with no opt-in, until a later decision adds one.
- **Plain text.** Plain text stays available as the fallback view.
- **Document route.** The route also sends `X-DNS-Prefetch-Control: off`,
  `Cache-Control: no-store`, and `Referrer-Policy: no-referrer`. The sanitizer
  drops `data:` links and keeps only `data:` images.

## Consequences

Two independent layers protect the client. The sanitizer and the sandbox each
stop scripts, and the document policy blocks remote loads, including those
from CSS, which ammonia does not parse. The application policy and the ESLint
rule stay unchanged, because the browser never handles raw mail HTML.

The server gains the ammonia dependency, which `make audit` covers, and holds a
body in memory while it sanitizes. The document route needs its own response
headers, so the global policy layer skips it. Mail that depends on remote
images or scripts renders incompletely, and inline images show as placeholders
until a later stage handles them.
