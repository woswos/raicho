<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/logos/mark-dark.svg">
    <img src="assets/brand/logos/mark.svg" alt="Raicho bird" width="120">
  </picture>
</p>

<h1 align="center">Raicho</h1>

<p align="center">Your Thunderbird, anywhere.</p>

<p align="center">
  <a href="#getting-started">Getting started</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#contributing">Contributing</a>
</p>

Raicho is a browser interface for Thunderbird, designed to let you use your
mail from other computers while Thunderbird keeps your accounts, messages,
and filters. The goal is to run Raicho and Thunderbird together on your own
machine and open your mail in a browser wherever you work.

> **In development.** The containerized foundation runs a Rust/SQLite server,
> a Preact browser client, and our own Thunderbird image. After browser login,
> the client lists accounts, mailboxes, and message summaries, which the packaged
> extension reads from Thunderbird over an authenticated control connection.
> Reading message bodies and changing mail are not implemented yet.

## Why Raicho

Thunderbird brings your email accounts and local mail together in one place.
Accessing that setup from another computer currently means using a remote
desktop or maintaining another mail client.

Raicho aims to give that same Thunderbird instance a browser interface.
Thunderbird remains responsible for your mail and filters, so your existing
setup stays at the center of the experience.

## What it looks like

The inbox below is an **interface concept with fictional messages**. Its
interactions use sample data, and it does not connect to an email account.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/previews/inbox-dark.png">
  <img src="assets/brand/previews/inbox-light.png" alt="Raicho inbox concept showing folders, fictional messages, and a reading pane">
</picture>

The [showcase guide](assets/brand/showcase/README.md) explains how to preview
the concept locally, including light and dark themes and the mobile layout.
The [brand guide](assets/brand/README.md) covers the logo, colors, and typography.

## Getting started

Install Git, GNU Make, and Docker with Compose, then clone the repository. On
Linux amd64, build and start the foundation from the repository root:

```bash
make deploy-up
```

Set a browser password with `make deploy-login-init`, then open
<http://localhost:8080> to sign in. Thunderbird starts without a viewer,
with its profile in a separate persistent volume. The connector starts
unconfigured. Run `make deploy-connector-init` to establish its authenticated
connection, as the [credential setup](docs/operations/connector-credentials.md)
describes. `make deploy-down` stops it and keeps its data, and `make help` lists
every target. The
[local runtime guide](docs/operations/local-runtime.md) covers optional browser
and VNC administration, disposable profiles, persistence checks, and stopping services.

Run development checks and tests with GNU Make:

```bash
make lint test
```

Make builds the tooling image and runs each target inside it. The image provides
the language tools and Python test fixtures, so host language toolchains are not
required, and it does not start runtime services. The tooling image installs
x86-64 binaries and sets no platform, so build and run it on an x86-64 host.
On another architecture it has to be built and run as `linux/amd64`, for
example with `DOCKER_DEFAULT_PLATFORM=linux/amd64` and Docker's emulation,
which is not tested.

See [build, test, and generate](docs/reference/build-test-generate.md) for
formatting, additional checks, and Git worktree setup.

## Architecture

The application has three components:

- A **TypeScript browser client** for reading and managing mail.
- A **Rust server** that serves the client and connects it to a mail backend.
  Embedded SQLite stores Raicho's login, preferences, and connector state.
- A **TypeScript extension inside Thunderbird** that connects to the server.
  Thunderbird owns mail, drafts, account credentials, and filters.

Docker Compose runs the server and Thunderbird as separate services with
persistent volumes. Each deployment serves one person. The planned backend boundary
allows other implementations later, with Thunderbird as the initial focus.

The [architecture guide](docs/reference/architecture.md) explains the current
and planned systems. The
[foundation plan](docs/planning/active/20261017-thunderbird-first-foundation.md)
records the implementation stages and open choices.

## Contributing

Anyone can contribute. Start with the
[contributor guide](docs/contributing/getting-started.md) and
[delivery workflow](docs/contributing/workflow.md). Substantial changes begin
with a design pull request before implementation.

The [project structure](docs/reference/project-structure.md) describes the
repository layout and where new files belong. Repository guards enforce the
[naming conventions](docs/coding/coding-standards.md). Make remains the developer
command interface, backed by Python modules and substantive Bash orchestration.

[AGENTS.md](AGENTS.md) is the entry point for AI-assisted work, and
[decision records](docs/decisions/README.md) explain the project's choices.

## License

[MIT](LICENSE). The bundled Geologica font files are licensed separately under
the [SIL Open Font License 1.1](assets/brand/fonts/OFL.txt).
