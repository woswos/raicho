# Authenticate one browser user with an offline password

- Status: accepted
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

Stage 3 exposes account names, mailbox names, and message summaries to the
browser. One person owns each deployment and may use several browsers. The
foundation plan requires login, protected session cookies, and mutation
CSRF and origin checks before mail access, and HTTPS through a reverse proxy
for remote use. A first-run setup page would let whoever reaches the port first
claim the deployment. Host access already controls the connector credential.

This record consolidates 20261103-browser-authentication.md and
20261128-login-commands-stop-raicho.md. Barkin Simsek approved the
consolidation on 2026-11-30.

## Decision

### Password

- **Offline commands.** An operator sets the single login password offline.
  `make deploy-login-init`, `make deploy-login-reset`, and
  `make deploy-login-revoke` run `raicho-server login` subcommands against the
  database, as the connector credential commands do.
- **Raicho stop only.** The commands stop only the Raicho service, because the
  subcommand needs only the Raicho database, whose SQLite instance lock the
  running server holds. They restart Raicho only when it was running before.
  Thunderbird and the gateway keep running.
- **Input.** On a terminal the host prompts without echo. Without one it reads
  one line from standard input. Either way the password reaches the command on
  standard input.
- **Storage.** Passwords have 12 to 1024 bytes and no composition rules. SQLite
  stores an Argon2id PHC string at OWASP's baseline or above (19 MiB, two
  passes, one lane).
- **Recovery.** Reset replaces the password and revokes every session. There is
  no email or question-based recovery, and the browser cannot change the
  password yet.

### Sessions

- **Token.** A successful login creates a 256-bit random token. The cookie
  carries the token, and SQLite stores only its SHA-256 digest with its
  creation, last use, and expiry times.
- **Lifetime.** A session expires after 7 days without use or 30 days after
  login. Last use is written at most every 5 minutes.
- **Limit.** At most 32 sessions exist, so a new login removes the oldest.
- **Ending.** Logout deletes its session, and `revoke` deletes all of them.
- **Throttle.** Failed logins share one in-memory counter. Five failures within
  a minute block every login until the oldest failure is a minute old. One
  password hash runs at a time.

### Origin and cookies

- **Origin.** `RAICHO_PUBLIC_ORIGIN` names the browser origin, and Compose
  defaults it to `http://localhost:${RAICHO_PORT}`. Startup rejects an `http`
  origin unless its host is loopback.
- **Cookie name.** With an `https` origin the cookie is `__Host-raicho_session`
  and `Secure`. On loopback HTTP it is `raicho_session` without `Secure`,
  because browsers differ on `Secure` and `__Host-` cookies there.
- **Cookie scope.** Both use `HttpOnly`, `SameSite=Strict`, and `Path=/`
  without a `Domain` attribute, so the cookie is host-only. Browsers do not
  isolate cookies by port, so loopback deployments that share a host name share
  this cookie, and any service the browser contacts on that host receives it.
  Run one Raicho per host name.
- **State changes.** Every request other than GET or HEAD must send that exact
  `Origin`, and `Sec-Fetch-Site: same-origin` when the browser sends that
  header. Each one except a body-less logout `DELETE` must also send a JSON
  content type. GET requests change no stored state except a session's last use
  and the removal of expired sessions.

### Routes and transport

- **Transport.** Raicho serves HTTP on loopback. Remote use goes through a
  reverse proxy that terminates TLS and sets HSTS.
- **Routes.** `/health` and `/api/status` stay public, so the login page can
  show the Thunderbird connection. Mail and preference routes require a
  session.
- **Preference.** The deployment's theme preference (`system`, `light`, or
  `dark`) lives in SQLite and applies to every session.

## Consequences

- **Operations.** Setting or resetting the password needs host access and a
  brief stop of the Raicho service. Thunderbird keeps its connection to the
  providers meanwhile, and the connector reconnects once Raicho restarts.
- **Database copies.** A database copy cannot replay a session, because it
  holds only token digests.
- **Cross-site requests.** The origin check and `SameSite=Strict` replace a
  CSRF token, and they rely on browsers that send `Origin` with every non-GET
  request. A deployment reached by several host names needs one canonical
  origin.
- **Later options.** Built-in TLS, password changes in the browser, and a
  sign-out-everywhere button remain possible later.
- **Lockout.** The throttle blocks the correct password too, so anyone who can
  reach the origin can hold the owner out for a minute at a time. That is accepted while the origin is
  loopback-only, and a remote deployment needs per-source throttling at its
  reverse proxy.
