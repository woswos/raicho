---
name: write-plan-doc
description: Write a staged planning document for a change that needs a design pull request, before implementation. Produces docs/planning/active/YYYYMMDD-slug.md with a goal, approach, open questions, and an ordered checklist of stages. Trigger when the user asks to plan a change that meets the design-first threshold in docs/contributing/workflow.md.
---

# write-plan-doc

Turn a feature brief into a durable planning document that survives context
resets and lets any contributor (or a fresh session) pick up the work.

## When to use

Use it when the change needs a design pull request under the
[design-first threshold](../../../docs/contributing/workflow.md#design-first-delivery):
it adds a component or subsystem, changes the connector protocol, the browser
API contract, or the persisted schema, or is planned as more than one
implementation pull request.

Skip it for any other change. Plan inline and implement after approval.

## Steps

1. Clarify the goal with the user. Ask about scope, constraints, and what
   "done" looks like. Do not start writing until the goal is clear and the
   document edits are approved under `docs/contributing/workflow.md`.
2. Investigate the relevant code so the plan is grounded in what exists. Cite
   the packages/files involved (names, not line numbers). Assess documentation
   impact using the [documentation workflow](../../../docs/contributing/workflow.md#documentation-with-implementation).
3. Write `docs/planning/active/<YYYYMMDD>-<slug>.md` using the structure below.
   Prefix the filename with today's date (`YYYYMMDD`). The slug is kebab-case.
   Design stages to be minimal and incrementally complex, with each stage
   including documentation work, explicit testing tasks, and quality gates.
4. Offer a critique pass: re-read the plan adversarially (or invoke the
   `review-plan-doc` skill) and surface risks, missing stages, ordering
   problems, and whether business value is front-loaded. Fold approved fixes in.
5. Present the plan to the user and get explicit approval before any code.
6. Open the `design` pull request as
   [pull requests](../../../docs/contributing/git-and-pull-requests.md#pull-requests)
   describes, with only the dated planning documents in it. Implementation
   starts after it merges.

## Document structure

    # <Feature title>

    ## Goal
    One paragraph: what we're building and why. What "done" means.

    ## Approach
    The chosen design and the key trade-offs. Note rejected alternatives briefly.

    ## Documentation impact
    Name affected documents and instructions, their required updates, and the
    stages that own them. Explain if no documentation changes are needed.

    ## Open questions
    Anything unresolved that needs a decision. Resolve before implementation.

    ## Stages
    - [ ] Stage 1: <smallest shippable, verifiable step>
          Brief description of what this stage delivers.
    - [ ] Stage 2: ...
          Each stage is independently reviewable and ends in a working tree.

    Each stage should include:
    - The core implementation work
    - Documentation: affected files, updates, and verification, or why none are needed
    - Testing: explicit tests or manual verification steps
    - Quality gate: linting, type checking, or build validation as applicable
    - A stopping point for review before proceeding to the next stage

    ## Validation
    The commands that check each stage, and what each one covers.

    ## Notes
    Links to related PRs, design docs, deep-dive docs.

## Conventions

- **Stage design**: Start with a minimal working version that delivers value,
  then layer complexity. Each stage should be small enough to review and commit
  in one cycle, within the
  [pull request size](../../../docs/contributing/git-and-pull-requests.md#pull-request-size)
  target. Front-load business value so partial completion remains useful.
- **Stage flow**: End each stage in a working tree. Include testing tasks and
  quality gates as part of the stage, not after.
- Keep stages small and ordered so each approved stage is one implementation
  and commit cycle.
- No source line-number references, name symbols and files.
- Follow `docs/contributing/documentation-organisation.md` for placement and naming.
- Implementation of stages is the `execute-plan-stage` skill's job, not this one.
