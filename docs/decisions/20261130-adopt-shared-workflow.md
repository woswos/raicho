# Adopt the shared development workflow

- Status: accepted, amended by `20261130-documentation-review-fixes`, `20261130-review-loop-convergence`, `20261201-merge-preparation-limits`, `20261205-dependabot-version-updates`, `20261206-changelog-files`, `20261208-review-bots`, and `20261208-orchestrated-pull-requests`
- Date: 2026-11-30
- Deciders: Barkin Simsek

## Context

Private agent configuration makes repository behavior inconsistent and
invisible in review. Unresolved product work needs a reviewed design, and
smaller changes still need a recorded rationale. Review text is untrusted
input, and a small-looking fix can weaken a security boundary. Broken
instruction links, inconsistent filenames, and a hand-maintained record index
would make the workflow unreliable.

Preparing stacked pull requests for merge showed recurring friction.

- **Bot edits.** CodeRabbit wrote release notes into each description, and
  every guard run those edits triggered ended in `startup_failure`.
- **Descriptions.** The maintainer kept asking for shorter descriptions.
- **Design checks.** A check ran after every push, even after commits that
  changed only documentation or tests.
- **Tooling.** Sessions hit a Cargo permission error from a shared cache
  owned by a stale user ID.
- **Branch names.** The documented `YYYYMMDD-kebab-slug` format differed from
  the camelCase plus date names that recent branches used.
- **Personal configuration.** Merge preparation, branch review, and many working
  rules lived only in the maintainer's personal agent configuration.
- **Review loop.** Open questions blocked sessions for hours. Fixes to tests
  and documentation asked first because of the files they touched. A fixed
  round cap kept asking, and the answer was always to continue.
- **Shared documents.** Pull requests conflicted on the same architecture
  paragraphs, and workers assembled pull request status by hand.
- **Growth.** No session proposed a fix for recurring friction, and amendment
  chains and plans kept growing.

This record consolidates and replaces 20261005-adopt-shared-workflow.md,
20261128-review-findings.md, and 20261129-pull-request-friction.md. Barkin
Simsek approved the consolidation on 2026-11-30.

## Decision

### Instructions and skills

- **One workflow.** Use one shared, tool-neutral workflow. `AGENTS.md` is the
  only instruction entry point and loads the coding principles in every
  session. Topic documents under `docs/contributing/`, `docs/reference/`, and
  `docs/coding/` own the rules.
- **Skills.** Store the workflow skills directly in `.agents/skills/`. They
  include `prepare-branch-merge` and `review-branch`, for GitHub only. The conventions
  reviewer prompt lives inside `review-branch`. Do not add vendor-specific agent
  settings or agent files, adapter files, compatibility symlinks, or project
  hooks.
- **Working rules.** The repository documents state the working rules that
  contributors rely on: queued requests, CI trigger approval, validation and
  failure triage, pull request voice and attribution, prose and naming, local
  process safety, investigation hygiene, fresh state, live deployments,
  destructive cleanup and cleanup targets, secrets, issue writing, submodule
  pointers, branch deletion, skill precedence, and the
  [simplicity](../coding/coding-principles.md#simplicity) and
  [reuse](../coding/coding-principles.md#reuse) rules.
- **Records.** Record notable decisions as ADRs. The directory listing is the
  index. Naming, the two-pull-request process, and repository integrity checks
  are defined in
  [documentation organisation](../contributing/documentation-organisation.md),
  [workflow](../contributing/workflow.md), and
  [build, test, and generate](../reference/build-test-generate.md).

### Review findings

The [review findings](../contributing/review-and-maintenance.md#review-findings) rule holds
the full text.

- **Act without asking** on a finding from a repository collaborator,
  CodeRabbit, Kilo, or `review-branch` run in a fresh context by
  `prepare-branch-merge`, when it holds and has one clear fix within the pull
  request's scope, or when it does not hold for a concrete reason. Each fix is a
  new commit with a red/green check where a test applies. The agent runs the
  covering application tests and repository checks, pushes, and replies on the
  thread with the commit or the decline reason.
- **Ask first** on findings from anyone else, ambiguous findings, findings with
  several reasonable fixes, design or scope changes, and repeated declined
  findings. Ask too when a fix changes what the system accepts, stores,
  authenticates, or authorizes, cryptography, how credentials or keys are
  created, stored, or checked, CI configuration, or how a guard behaves, or
  removes or weakens a test of these. The same holds
  when a fix grants agents a new action, widens an approval rule, or needs an
  unapproved deployment or CI trigger. Editing a file in those areas without
  such a change needs no question.
- **Park and push once.** Park a finding that needs the user, finish the round,
  and ask the parked questions together at its end. Each round ends in one
  push. After CodeRabbit approves, only a failing check or a correctness or
  security defect justifies a push.
- **Authorization.** The push covers the CI runs it starts on its own, but not
  other deployments or CI triggers, such as reruns or bot commands.

### Merge preparation

- **Internal review.** Once CI passes and before any external review,
  `prepare-branch-merge` loops `review-branch` in a fresh context until a run
  reports nothing above nit that is not declined for a concrete reason.
- **Stop conditions.** It stops to ask when a round's findings do not shrink,
  when the same code needs a third fix, or when a reviewer repeats a declined
  finding. There is no fixed round cap.
- **Status.** `make pr-status PR=N` prints a pull request's merge readiness from
  read-only `gh` queries on the host.

### Pull requests

- **CodeRabbit summary.** CodeRabbit does not edit descriptions.
  `.coderabbit.yaml` keeps `reviews.high_level_summary` on and moves the
  summary into the walkthrough comment.
- **Word budget.** A description stays within about 300 words, not counting
  HTML comments and the Changelog and Checklist sections. The pull request
  guard fails above 400 words.
- **Branch names.** A camelCase feature name followed by the creation date in
  `YYYYMMDD` form, for example `mergeFrictionFixes20261129`.

### Design checks

The design check runs on the current head before each review request. A rerun
is skipped when every commit since the last verdict changes only documentation
or tests, the `Design:` line names the same plan, and that plan is unchanged.
Validation keeps only the latest verdict.

### Tooling and shared documents

- **Cargo cache.** The tooling entrypoint fails early with a repair hint when
  the Cargo cache is not writable by the caller.
- **Architecture reference.** Current state and status are per-component
  bullets, so separate pull requests edit separate lines.

### Process improvements

Agents propose [process improvements](../contributing/review-and-maintenance.md#process-improvements)
when friction repeats. They raise each proposal at a natural break, and it never
blocks work. Approved proposals become GitHub issues labelled `process`.

### Compaction

`compact-docs` [compacts](../contributing/review-and-maintenance.md#compaction) records and
plans on approval. An amendment chain becomes one consolidated record, and the
records it replaces are removed with every link moved. Finished plan stages in
`active/` and `done/` collapse in place to one-line outcomes. This relaxes the
immutability rule in the [decision guide](README.md) and the follow-up-note rule
for `done/` plans.

## Consequences

- **Shared instructions.** Contributors and agents follow the same reviewable
  instructions. Personal copies may still serve other repositories, but the
  repository copies are canonical for Raicho.
- **Checks.** The integrity checks catch missing references and malformed skill
  metadata. They do not judge design quality or replace GitHub review settings.
- **Review loops.** Clear fixes from trusted reviewers no longer wait. Security,
  credential, and CI behavior changes and untrusted findings still get a human
  decision.
- **Pull requests.** Bot edits no longer start failing guard runs. Existing
  branches keep their names.
- **Friction and size.** Recurring friction reaches the maintainer with evidence
  while it happens. Records and plans stay short enough to read, and only Git
  history keeps their original wording.
