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

## Decision

- CodeRabbit no longer edits descriptions. `.coderabbit.yaml` turns off
  `reviews.high_level_summary` and puts the summary in the walkthrough comment.
- A description stays within about 300 words, not counting the changelog
  bullet and checklist. The pull request guard fails above 350 words. Validation
  keeps only the latest design-check verdict.
- The design check runs on the current head before each review request. A
  rerun is skipped when every commit since the last verdict changes only
  documentation or tests.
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
  request voice and attribution, prose and naming, and local process safety.

## Consequences

Bot edits no longer start guard runs that fail at startup. A long description
fails the guard until it is shortened, so the word budget is enforced rather
than repeated in review. Fewer design checks run on commits that cannot change
design adherence. A cache owned by another user fails with instructions instead
of a Cargo error. Existing branches keep their names. Raicho work no longer
depends on personal agent configuration for these skills and rules. Personal
copies may still serve other repositories, and the repository copies are
canonical for Raicho.
