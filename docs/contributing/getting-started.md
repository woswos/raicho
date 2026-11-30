# Getting started as a contributor

Anyone can contribute to Raicho. The [README](../../README.md) states what the
repository contains today and what a product change requires. The
[working agreement](working-agreement.md) and [workflow](workflow.md) are the
rules for that work. For AI-assisted work, read [AGENTS.md](../../AGENTS.md).
It loads the always-on documents and names the ones to open for a specific task.

## Agent loading

Use `AGENTS.md` as the repository instruction entry point. Agents that do not
expand its `@` file references must open each named document explicitly. If the
agent does not discover the entry point, start the session with:

> Read AGENTS.md and the documents it loads before working in this repository.
> Open the task-specific documents it names when the work needs them.
> What is your working agreement?

Confirm the answer cites `docs/contributing/working-agreement.md` and the
documents the task requires. This loading instruction does not grant approval
to edit files.

## Shared skills

The shared skills live directly in `.agents/skills/<name>/SKILL.md`. They cover
planning, stage execution, documentation, design checks, branch review, merge
preparation, and compaction of decision records and plans.
There is no compatibility symlink or vendor-specific settings file. Agents that
do not discover that directory can read the named skill explicitly when needed.
Personal configuration, and personal skills that share a name or trigger with
a repository skill, must respect
[precedence](working-agreement.md#precedence).

## Current repository checks

Install Docker with Compose and GNU Make, and clone the repository with Git.
The tooling image installs x86-64 binaries and sets no platform, so build and
run it on an x86-64 host. On another architecture, such as ARM, it has to be
built and run as `linux/amd64`, for example with
`DOCKER_DEFAULT_PLATFORM=linux/amd64` and Docker's emulation, which is not
tested.
Language tools run inside the pinned tooling image, which Make builds and runs for
each target. Versions and commands are recorded in
[build, test, and generate](../reference/build-test-generate.md).

```bash
make lint test
```

`make shell` opens the tooling container, and `make test-python TEST=<module>`
runs one test module.

## Application development

The [foundation plan](../planning/active/20261017-thunderbird-first-foundation.md)
introduces the application incrementally. Start with the
[local runtime procedure](../operations/local-runtime.md). Use disposable
profiles and no personal accounts for tests.
[Architecture](../reference/architecture.md#current-state) states what works
today and what is planned.
