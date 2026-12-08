# Coordinate parallel pull requests through an orchestrator session

- Status: accepted
- Date: 2026-12-08
- Deciders: Barkin Simsek

## Context

From 2026-12-01 to 2026-12-08, one agent session coordinated worker sessions
that prepared pull requests #44 to #80 and the releases v0.10.0 to v0.12.3. The
[shared workflow decision](20261130-adopt-shared-workflow.md) describes one
agent working with the maintainer. It says nothing about several sessions that
pass decisions between them. The run showed where that gap hurts.

- **Relayed approvals.** The maintainer answered in the orchestrator's session,
  and workers acted on those answers. Nothing said whether a relayed answer
  counts as the maintainer's approval, or whether it lets a worker do what its
  own permission check refused.
- **Shared review allowance.** Several workers requested CodeRabbit reviews
  for their own pull requests, and the account's allowance ran out.
- **Patch loops.** Review rounds that patched a shell parser or a scripted
  wait found a new corner each time. Replacing the script with a simpler
  design ended the loops on #77 and #78. Patching did not converge on #55.
- **Blocking questions.** Two multi-hour stalls came from questions that
  blocked a session, opened in turns that a worker or a schedule started.

## Decision

- **Roles.** An orchestrator session starts one worker session per task,
  verifies reports against GitHub and Git, relays decisions, and keeps the
  review queue. It never edits the repository, approves a plan, or merges.
  Workers follow the [workflow](../contributing/workflow.md) unchanged.
- **Relayed approvals.** A decision the orchestrator relays in quotes, with the
  question as the maintainer saw it, counts as the maintainer's approval of
  that step. It never overrides a session's permission check. A refused action
  goes back to the maintainer with the exact command.
- **Review queue.** One queue for all pull requests, closest to merge first.
  Pull requests become ready one at a time in queue order, and a ready pull
  request below the top holds its next push, because each push and each ready
  event starts an automatic review.
- **Ready approval.** Only the maintainer approves marking a pull request
  ready, by invoking `prepare-branch-merge` or by explicit approval. The
  [pull request rules](../contributing/git-and-pull-requests.md#pull-requests)
  already allowed both. The two workflow sentences that named only the
  invocation now say the same.
- **Simplify option.** When review findings do not shrink, the options for the
  maintainer include a simpler design next to another patch.
- **Skill.** `orchestrate-pull-requests` holds the procedure, the check-in and
  worker brief templates, and the maintainer's working preferences as
  changeable defaults.

This amends the [shared workflow decision](20261130-adopt-shared-workflow.md)
with the orchestrator and worker roles.

## Consequences

- **Harness differences.** Sessions, scheduling, notifications, and structured
  questions depend on the agent harness. The skill names them generically and
  falls back to plain messages.
- **Load.** The maintainer still approves each plan, so parallel workers wait
  on the maintainer more often. The orchestrator batches questions to keep the
  number of interruptions down.
- **Preferences.** The working preferences are one maintainer's defaults. A
  contributor who orchestrates differently changes that section, not the
  rules.
