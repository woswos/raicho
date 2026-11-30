# Reduce pull request friction

- Status: accepted
- Date: 2026-11-29
- Deciders: Barkin Simsek

## Context

Seven stacked pull requests took 58.5 hours of wall time to prepare for merge,
with 88 pushes, 41 CodeRabbit review requests, and 48 design-check runs.

- CodeRabbit wrote its release notes into each description. Every such edit
  fired the guard's `edited` trigger, and all 60 of those bot-triggered guard
  runs ended in `startup_failure` with no jobs. Saved description files also
  drifted from GitHub.
- The maintainer asked for shorter descriptions seven times. Validation
  sections collected one design-check verdict per push.
- The workflow asked for a design check after every push, including commits
  that changed only documentation or tests.
- Every session hit a Cargo permission error from `make lint`. Files in the
  shared `raicho-tools_cache` volume belonged to a user ID that no longer runs
  the tooling.
- The documented branch format, `YYYYMMDD-kebab-slug`, differed from the
  camelCase plus date names that every recent branch used.
- Merge preparation, branch review, and many working rules the stack relied on
  lived only in the maintainer's personal agent configuration, where other
  contributors could not see or review them.
- The review loop stalled. Open questions blocked sessions for 6 hours 46
  minutes. Fixes to tests, messages, and documentation in authentication and
  connector pull requests asked first because of the files they touched. The
  five-round cap asked three times and the answer was always to continue.
  Each of the 88 pushes started CI, dismissed approvals, and spent reviewer
  allowance.
- Every pull request rewrote the same dense paragraphs of the architecture
  reference, and stack rebuilds hit conflicts there and in other shared
  documents.
- Workers assembled pull request status from the same `gh` queries by hand
  about 344 times.
- All of this friction surfaced only afterwards, from transcripts. No session
  proposed a fix, although the same problems recurred in every one.
- Decision records and plans only grow. Three amendment chains hold 3,170
  words, and two plans hold 8,439.

## Decision

- CodeRabbit no longer edits descriptions. `.coderabbit.yaml` keeps
  `reviews.high_level_summary` and moves the summary into the walkthrough
  comment.
- A description stays within about 300 words, not counting HTML comments and
  the Changelog and Checklist sections. The pull request guard fails above 400 words. Validation
  keeps only the latest design-check verdict.
- The design check runs on the current head before each review request. A
  rerun is skipped when every commit since the last verdict changes only
  documentation or tests, the `Design:` line names the same plan, and that
  plan is unchanged.
- The tooling entrypoint fails early with a repair hint when the Cargo cache is
  not writable by the caller.
- Branches are named as a camelCase feature name followed by the creation date
  in `YYYYMMDD` form, for example `mergeFrictionFixes20261129`.
- `prepare-branch-merge` and `review-branch` join the shared skills in
  `.agents/skills/`, for GitHub only. The conventions reviewer prompt lives
  inside `review-branch` rather than in a vendor-specific agent file. This
  amends the six-skill wording of the
  [adoption decision](20261005-adopt-shared-workflow.md).
- The repository documents now state the working rules the stack relied on:
  queued requests, CI trigger approval, validation and failure triage, pull
  request voice and attribution, prose and naming, local process safety,
  investigation hygiene, fresh state, live deployments, destructive cleanup
  and cleanup targets, secrets, issue writing, submodule pointers, branch
  deletion, skill precedence, and the
  [simplicity](../coding/coding-principles.md#simplicity) and
  [reuse](../coding/coding-principles.md#reuse) rules. `AGENTS.md` loads the
  coding principles in every session, as the personal hook did.
- [Review findings](../contributing/workflow.md#review-findings) ask first when
  a fix changes what the system accepts, stores, authenticates, or authorizes,
  cryptography, how credentials or keys are created, stored, or checked, CI
  configuration or how a guard behaves, or removes or weakens a test of any of
  these, or when it grants agents a new action or widens an approval rule.
  Editing a file in those areas without such a change needs no
  question. This amends the
  [review findings decision](20261128-review-findings.md).
- A finding that needs the user is parked while the round goes on, and parked
  questions are asked together at its end. Each round ends in one push. After
  an approval, only a failing check or a correctness or security defect
  justifies a push.
- `prepare-branch-merge` stops to ask when a round's findings do not shrink,
  when the same code needs a third fix, or when a reviewer repeats a declined
  finding, instead of after five rounds.
- Before any external review, `prepare-branch-merge` loops `review-branch` in a
  fresh context, once CI passes, until a run reports nothing above nit that
  is not declined for a concrete reason. Its
  findings count as a trusted reviewer's under the review findings rule.
- `make pr-status PR=N` prints a pull request's merge readiness from read-only
  `gh` queries on the host.
- The architecture reference keeps its current state and status as
  per-component bullets, so separate pull requests edit separate lines.
- Agents propose [process improvements](../contributing/workflow.md#process-improvements)
  when friction repeats, at a natural break and never blocking work. Approved
  proposals are tracked as GitHub issues labelled `process`.
- `compact-docs` [compacts](../contributing/workflow.md#compaction) records and
  plans on approval. An amendment chain becomes one consolidated record and
  the records it replaces are removed, with every link moved. Finished plan
  stages in `active/` and `done/` collapse in place to one-line outcomes. This
  relaxes the immutability rule in the [decision guide](README.md) and the
  follow-up-note rule for `done/` plans.

## Consequences

Bot edits no longer start guard runs that fail at startup. A long description
fails the guard until it is shortened, so the word budget is enforced rather
than repeated in review. Fewer design checks run on commits that cannot change
design adherence. A cache owned by another user fails with instructions instead
of a Cargo error. Existing branches keep their names. Raicho work no longer
depends on personal agent configuration for these skills and rules. Personal
copies may still serve other repositories, and the repository copies are
canonical for Raicho.

The review loop asks fewer and better grouped questions and pushes less often.
Real security, credential, and CI behavior changes still get a human decision.
A loop that stops converging asks sooner than five rounds, and one that
converges runs past five.

Recurring friction reaches the maintainer while it happens, with evidence,
rather than in a later review. Records and plans stay short enough to read,
at the cost of their original wording, which only Git history keeps.
