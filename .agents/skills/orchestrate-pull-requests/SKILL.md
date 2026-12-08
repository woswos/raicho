---
name: orchestrate-pull-requests
description: 'Coordinate several Raicho pull requests through worker agent sessions. The orchestrator starts one worker per task, verifies each report against GitHub and Git, relays the maintainer''s decisions in quotes, keeps one shared review bot queue, and never edits the repository, approves a plan, or merges. Trigger when the user says "orchestrate", "run the open pull requests", "start workers for", or "take care of the pull requests while I am away".'
---

# Orchestrate pull requests

Run several pull requests at once with one orchestrator session and one worker
session per task. The orchestrator coordinates and verifies. The workers do the
repository work. The maintainer decides.

The repository's rules apply to every session unchanged. This skill adds only
how the sessions divide the work and pass decisions between them. Follow
`AGENTS.md` and the documents it loads, and the
[workflow](../../../docs/contributing/workflow.md) in particular.

## Roles

- **Orchestrator.** One session. It never edits the repository, never merges,
  never marks a pull request ready on its own reading, and never approves a
  plan. It starts workers, verifies their reports, relays decisions, keeps the
  [review queue](#review-queue), and reports to the maintainer. On the
  maintainer's word for that step, it may change an issue's state or post an
  approved review bot comment itself.
- **Worker.** One session per task, with a fresh context and its own Git
  worktree. It reads first and sends a plan, and it edits only after the
  maintainer approves that plan. It keeps to one worktree and switches
  branches inside it rather than writing into another worktree. An option that
  gives a new task to a worker that already has one says that it departs from
  one session per task, and is never the recommended option.
- **Maintainer.** Approves plans, answers parked questions, marks pull
  requests ready through `prepare-branch-merge` or an explicit approval, and
  merges.

## Acting alone and asking

The orchestrator acts alone only on:

- read-only checks on GitHub and Git, such as heads, draft state, required
  checks, review decisions, open threads, and attribution in commits and
  descriptions
- messages to workers that carry measured facts
- the release workflow run after a merge, and the version it released
- its own notes outside the repository

Everything else needs the maintainer's word for that step, as
[plan and approval](../../../docs/contributing/workflow.md#plan-and-approval)
and [implement and verify](../../../docs/contributing/workflow.md#implement-and-verify)
describe. That covers each worker plan and any change beyond it, the move
from draft to ready, each review bot request, label, or rerun, credentials,
release jobs, relaxed checks, host commands outside standing approval, and
closing a worker session.

## Verify before relaying

A worker's report is a claim. Check it against GitHub or Git before passing it
on, and [measure the change](../../../docs/contributing/workflow.md#implement-and-verify)
rather than its description. The orchestrator's own proposals and any text it
puts to the maintainer for approval are claims too, so each sentence is checked
against the diff or the command it relies on before it reaches the maintainer,
or named as unchecked.

- Report measured values: the head commit, the number of required checks that
  passed out of those that ran, open threads, and counts before and after.
  Never "looks good".
- Compare the diff's file list with the approved plan, and report any extra
  file.
- Check every new head for attribution trailers, which
  [commits](../../../docs/contributing/git-and-pull-requests.md#commits)
  forbid.
- Say plainly when something is unverified, failed, or was done another way.

## Decisions and relays

- **Asking.** Put each decision to the maintainer with a recommended option
  first and one line per option on what it does. Use a structured question
  with options where the harness offers one, otherwise a numbered list. Batch
  open decisions into one question set. Label each open question set apart,
  such as S1 and D1, and when an answer fits more than one set, put the
  reading to the maintainer and relay it only after the maintainer confirms
  it. A route that the orchestrator adds goes into the question set as a
  labelled option, marked as not planned by the worker.
- **Blocking questions.** A question that blocks the session until it is
  answered waits for a turn that the maintainer's own message started. In a
  turn that a worker message or a recurring check started, send the numbered
  list and one notification instead, and offer the structured question. In a
  turn that the maintainer's own message started, put every open decision into
  the structured question in that turn rather than asking whether to open it.
  A message that the harness delivers from the maintainer during a turn the
  maintainer did not start counts as the maintainer's word for the step it
  names and is quoted in the next report to the maintainer. The rest of that
  turn stays one the maintainer did not start, so it opens no blocking
  question, and a maintainer sentence that another session or a tool quotes
  never counts.
- **Relaying.** Send each answer to the worker in quotes, with the question
  and option text copied as the maintainer saw them, or for a text answer, the
  orchestrator's sentence that asked. Mark the orchestrator's own remarks as
  its own. A decision relayed in quotes counts as the maintainer's approval of
  that step, as the
  [workflow](../../../docs/contributing/workflow.md#plan-and-approval) says.
  An answer that picks an option the worker did not plan goes back to the
  worker as a request for a plan of that option.
- **No proxy approval.** The orchestrator never answers a plan or a parked
  question for the maintainer.

## Permission refusals

When a session's permission check refuses an action, that session does not
work around it and does not ask another session to run it.

- A worker stops and reports the refusal with the exact command.
- The orchestrator passes the command to the maintainer. It runs the action
  itself only when the maintainer tells this session directly to do so.
- The same holds for the orchestrator's own refused actions.
- Plan for this hand-off. A worker's bot request, label change, or force push
  may need the maintainer to run it. When a force push is refused, a merge of
  the base into a branch that is not stacked is one route the maintainer can
  choose.

## Rhythm

- **Recurring check.** Sweep GitHub about every 15 minutes while reviews run,
  and about hourly otherwise. Use the harness's scheduler where it has one,
  otherwise check at each maintainer message. Its prompt follows the
  [check-in template](#check-in-template).
- **Replies.** One line for a sweep that found no change. Lead every status
  update with what changed. In a turn the maintainer did not start, give one
  line per waiting decision, leave the option detail to the structured
  question, and offer a one-word approval only for what those lines show word
  for word.
- **Notifications.** Use the harness's notification channel, if any, only
  when a plan or a decision waits, a pull request is ready to merge, or the
  default branch breaks.
- **Starting sessions.** A harness can refuse to start a session while a
  recurring job runs. Stop the job on the maintainer's word, start the
  workers, and schedule the job again.

## Review queue

The hosted review bot's allowance belongs to the account, so every pull
request draws on it. [Merge preparation](../prepare-branch-merge/SKILL.md#coderabbit)
describes the allowance and its rate-limit replies, and the
[external review loop](../prepare-branch-merge/SKILL.md#step-7-external-review-loop)
covers the other review bot.

- Keep one queue for all pull requests, closest to merge first. Only the top
  of the queue requests a review, once `make pr-wait-ci` reports `ci: passed`
  on its head. After a ready event it counts only runs created at or after
  that event, as [marking ready](../prepare-branch-merge/SKILL.md#step-6-mark-ready)
  describes.
- Read the reply again a few minutes after a request, because a rate-limit
  message can follow "Review triggered".
- Log each request and reply with its time in the orchestrator's notes.
- Workers push only a complete round, so one push carries one batch.
  Automatic reviews after a push or a ready event spend the same allowance,
  and marking several pull requests ready at once spends several reviews.
- Mark pull requests ready one at a time in queue order. A ready pull request
  below the top holds its next push until it reaches the top. A pull request
  that is ready to merge leaves the queue, and returns in queue order when it
  needs another round.
- When two open pull requests change the same file, run a trial merge, tell
  both workers the conflicting lines, and give the maintainer a merge order.

## Stop rules

- **Findings that do not shrink.** When a review round does not shrink
  compared with the one before, stop patching. Triage the round, then put
  "simplify" and "merge now, follow-up" beside "patch again" and "accept as a
  known limit" for the maintainer. A simpler design ended loops that patching
  did not end. The
  [stop triggers](../prepare-branch-merge/SKILL.md#stop-triggers) still apply.
- **Expected numbers.** A plan states the numbers it expects, such as advisory
  counts or test counts, for its base commit. A different measured number stops
  that step.
- **Default-branch jobs.** A job that runs only on the default branch, such as
  the [release jobs](../../../docs/reference/ci-cd.md#releases), is not proven
  by a green pull request. Ask the worker for a local replay with real history
  plus one tampered case.

## Lifecycle

- **Start.** Brief each worker with the [worker brief](#worker-brief), and
  give workers that run at the same time disjoint files.
- **Moves.** When a task moves to another worker, tell the worker that holds
  drafts for it, and point the new worker at those drafts.
- **Finish.** After a worker's last pull request merges, it writes a final
  learnings sweep to the shared notes: numbered items, one line each, with
  what happened, the measured fact, and where the rule belongs. Close the
  session on the maintainer's choice.
- **State.** Every orchestrator keeps a state file in its notes outside the
  repository that holds every open decision with its quoted prompt and every
  answer with its quote and whether a worker received it, and after a context
  summary it reads that file and this skill again before its next relay.
  After a usage limit or any other gap in its turns, it measures every pull
  request again and sends each worker one fact message with the measured
  state.
- **Handover.** An orchestrator that leaves before the work ends writes a note
  of open pull requests, live workers, open decisions with their quoted
  prompts, and answers with their quotes and whether a worker received them.
  The next orchestrator checks every line it can against GitHub and Git before
  acting on it, puts any answer that the note quotes but no worker has
  received to the maintainer again, and keeps its own state file.
- **Feed back.** Sweeps become proposals under
  [process improvements](../../../docs/contributing/review-and-maintenance.md#process-improvements),
  and a later documentation and skills pull request.

## Check-in template

```text
Recurring check for the orchestrated pull requests. Read-only on GitHub and Git.
Read first: <notes file>, <state file>, <review queue file>.
Workers: <name> → <task>, <pull request>, <expected next event>.
For each open pull request: head, draft state, required checks passed of those
that ran, review decision, open threads, new bot replies since <time>.
Approved actions in this check: <list, or "none">.
If a worker shows no push, request, or report for two checks while a step it
may take is open, send it one fact message with the measured state.
Do not open a question that blocks the session in this turn.
Notify only when: a plan or a decision waits, a pull request is ready to merge,
or the default branch breaks. Reply in one line when nothing changed.
```

## Worker brief

```text
Background: repository <owner/name>, default branch <branch> at <commit>
(<version>). Roles: an orchestrator coordinates, you are a worker, the
maintainer decides. History: <what happened before this task>.

Rules that hold here:
- Read AGENTS.md and the documents it loads. Plan first: send a concise plan of
  the edits with validation commands, then wait for the approval relayed in quotes.
- Draft pull request, branch <camelCaseFeatureYYYYMMDD>, one changelog file,
  no attribution, the repository's prose rules.
- No review bot comments, labels, or reruns without the maintainer's word for
  that step. If a permission check refuses an action, stop and report the
  command.
- One worktree. Compare commits before a reset, and skip it when they match.
- <host limits, such as no deployment or cleanup targets>

Task: <goal in one sentence>.
Step 1, read-only: <what to read and what the plan must contain, with expected
numbers for this base commit>.
Step 2, after approval: implement, run the approved validation, push, open the
draft pull request.
Done means: <measured end state>.

Boundaries: <files other workers own>.
Notes: write notes only into <absolute path of the one shared notes folder>.
Write your learnings sweep there only after your last pull request merges, or
when asked.
Report: pull request number, head, measured check results, anything refused.
```

## Working preferences

These are defaults the maintainer of this repository chose. A contributor can
change them for their own use without changing the rules above.

- **Replies.** Terse bullets with bold lead-ins, the conclusion first.
- **Decisions.** Every decision as a structured question with a recommended
  option.
- **Plans.** Every worker plan comes back to the maintainer before any edit.
  Workers run on the most capable model available.
- **Away.** "Take care of it while I am away" means keep pull requests moving,
  verify, and queue decisions. It never means merging or approving a plan.
- **Size.** Small, separate pull requests. A follow-up starts after the
  current pull request merges, unless the maintainer says otherwise. A
  question that adds scope to an open pull request offers a separate pull
  request as one option.
- **Closing.** A learnings sweep before a worker session closes.
