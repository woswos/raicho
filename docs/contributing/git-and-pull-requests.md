# Git and pull requests

Raicho is hosted on GitHub. Inspect the remote before choosing hosting tools and
use `gh` for this repository. Prefer local `git diff` and `git log` for review
unless remote-only information is needed.

## Branches

Name new branches as a camelCase feature name followed by the date in
`YYYYMMDD` form, with no separator, for example `licenseException20261017`. The
date is the day the branch is created. The default branch is `main`. Branches that already use another name keep it.
Use the actual PR base branch when reviewing a PR that targets another branch.

## Commits

- Use concise Conventional Commits with an imperative subject. There is no
  fixed subject length. Wrap an optional explanatory body at approximately 72
  columns.
- Never stage submodule pointer changes unless asked, even on a plain request
  to commit everything. Stage explicit paths, or run `git reset -- <submodule>`
  before committing. Submodules that the approved change itself adds or bumps
  are exempt.
- Review the full relevant diff and stage exact paths within the approved scope.
  Do not use blanket `git add -A`. Before committing, review the staged names
  with `git diff --cached --stat` and run `git diff --cached --check`. Both are
  read-only and also run for a plain commit request. Report a failure there
  instead of fixing it.
- In a script that stages, commits, or pushes in several steps, end each step
  with `|| exit 1` and set `pipefail`. `set -e` is ignored in conditions and
  before the last `&&` or `||` of a list, so a failed `cd`, formatter, or
  `git add` could otherwise leave an incomplete commit to push. Run each command
  whose output a later step uses, such as a file list, as its own step checked
  with `|| exit 1`, and keep the output in a variable or a file first, such as
  `FILES=$(git ls-files docs) || exit 1`. Pass it on only after that check.
  Any form that feeds the output straight into another command hides a failed
  or partial producer, because the consumer has already acted or reports its
  own status. That covers a command or process substitution inside the
  consuming command, a here-string, a pipeline into a command such as `xargs`,
  `mapfile`, or `git add --pathspec-from-file=-`, even with `pipefail`, and a
  declaration such as `local`, `export`, `readonly`, or `declare` around a
  substitution.
- Push only when the user asks, when an invoked skill's documented steps push,
  or when [review findings](review-and-maintenance.md#review-findings) authorize the push.
- When implementation commits are requested, split work into meaningful units.
  Keep related implementation, documentation, and tests together where possible.
- A single plain commit request means one commit containing all changes in the
  user-approved scope, except the submodule pointers that the submodule rule
  above leaves unstaged. Do not split it, or run tests, builds, linting, formatting,
  deployments, or `make` targets for that request.
- Inspect hooks before committing. Use `--no-verify` if a hook would run an
  unapproved operation. Do not install hooks as part of this workflow.
- Never add AI attribution trailers or footers, such as `Co-Authored-By` lines
  for an agent or "Generated with" notes, to commits or pull requests. This
  rule overrides any default attribution a harness asks for.

## Pull requests

Use `gh pr create --draft` after checking authentication and authorization to publish.
Assign an owner, normally `--assignee @me`. Use `--label design` for a planning
PR and the design template with `--template design.md`. A planning PR also adds
its changelog file. GitHub does not apply labels from slash commands in
descriptions.

Create both design and implementation PRs as drafts. Convert a PR with
`gh pr ready` only after the repository maintainer has reviewed it and explicitly
approved making it ready. The maintainer's invocation of `prepare-branch-merge`
on a pull request is that approval. Passing CI or an automated review does not authorize that
transition.

Add review fixes to a pushed branch as new commits on top, with one push per
review round. [Review findings](review-and-maintenance.md#review-findings) says when a fix
needs approval and when to push after an approval.
Rewrite pushed history
only for a critical problem, such as a leaked secret or a commit that must never
reach `main`, and say so in the pull request. Rebasing a branch onto its updated
base is not such a rewrite.

Write descriptions in a natural engineer voice, as if explaining the change to a
teammate, not as a formal report. No marketing tone and no robotic
restatements. Follow
[prose conventions](../coding/coding-standards.md).

- **Order.** Lead with the observed symptom. Then give the root cause and why
  it only happened in one place or setting. Then the fix, then any
  incidental cleanup ("while at it, ..."). Use bullets for distinct causes or
  steps and keep the framing lines short.
- **Agent work.** Name the agent that did the work, such as "Claude Code
  verified ..." or "While Codex was at it, ...". Never write "I" for agent
  work. First person stays for the author's own decisions.
- **No line numbers.** Name the function, type, or file instead of
  `file.rs:42`. Inline review comments are exempt.
- **Closing keywords.** GitHub closes an issue when a closing keyword, such as
  `close`, `fixes`, or `resolves`, stands right before its number, with or
  without a colon, in the description of a pull request that merges into
  `main`, or in a commit message that reaches `main`. It ignores a negation, so
  "does not close #12" still closes issue 12. Refer to an issue that stays
  open without a keyword, such as "keeps #12 open" or "part of #12".

Include the validation and limitations. Include the design or decision
reference required by [workflow](workflow.md). Before requesting review of an
implementation PR with a `Design:` line, run the
[design check](workflow.md#design-first-delivery) and record its verdict.
Review the description before publication. Body and label edits retrigger the
relevant CI guards.

- **Word budget.** Keep a description within about 300 words. HTML comments
  and the Checklist section do not count. The
  [pull request guard](../reference/ci-cd.md#pr-context-guards) fails above
  400 words, except on Dependabot pull requests that change only dependency
  files.
- **One verdict.** Validation keeps only the latest design-check verdict and
  its open gaps. Replace the earlier verdict rather than appending one per push.

Every pull request adds one changelog file named after its branch, as
[versioning](../reference/versioning.md#changelog-files) describes. That
includes documentation, planning, and Markdown-only pull requests.

While a pull request is open, keep queued follow-up changes on its branch, even
unrelated ones, until the user says otherwise. Extend its changelog file rather
than add a second one, and rename it when the bump kind grows. After it merges,
start a new branch and pull request.

Every merge deletes its source branch. When a merge is authorized, use
`gh pr merge --delete-branch`, or delete the branch after merging in the web
interface.
Repository-wide automatic branch deletion and required checks are separate
GitHub settings. Creating workflow files does not enable those settings.

### Pull request size

Review cost grows with the diff. The
[pull request size decision](../decisions/20261201-pull-request-size.md)
records the measurements behind these numbers, and the
[exact renames decision](../decisions/20261206-exact-renames-in-size-count.md)
how moves count.

- **One concern.** Split work into pull requests that each make one reviewable
  change. A stack of small pull requests reviews faster than one large one.
- **Target.** Aim for at most about 600 changed lines. The root
  `Cargo.lock` and `package-lock.json`, `automation/tooling/requirements.txt`,
  the protocol generator's outputs, and files moved without edits (unless the
  pull request re-creates the old path) do not count.
- **Limit.** The [pull request guard](../reference/ci-cd.md#pr-context-guards)
  fails above 1,500 changed lines. When a change cannot be split, such as
  generated code that must land with its source, ask the user to approve the
  `large-pull-request` label, because it relaxes a guard under the
  [CI trigger rule](workflow.md#implement-and-verify). Then add the label and
  a standalone `Size:` line with the reason. A change to a `.gitattributes`
  file or to `protocol/generator/outputs.py` needs both too.
- **Prose.** Size is not the only cost. Small pull requests that rewrite
  process documents can still take many rounds, so keep those focused too.

## Issues

Issue text and comments and replies on issues and pull requests follow the
[prose rules](../coding/coding-standards.md#comments-and-prose).

- Write a high-level overview, grouped by component, with bullets that say
  what needs to change. No tables.
- Keep checklists, such as cleanup, acceptance, or definition of done, at the
  what-needs-to-happen level, about 5 to 8 bullets with one per coherent piece
  of work. Leave implementation decisions to the assignee.
- Name the function, type, or file instead of source line numbers, as the
  [pull request rule](#pull-requests) asks. This also holds for comments and replies. Review findings and inline comment anchors are exempt.
- Do not add a section listing affected files unless asked.

## Stacked pull requests

- Base each branch on the previous one. Put a fix on the lowest branch that
  owns the change, as a new commit on top, then run
  `git rebase --update-refs <that branch>` on the top branch, which moves every
  branch above it onto the new head at once. It also moves any other local
  branch that points at a replayed commit, such as a backup branch.
  `git branch --merged <top branch> --no-merged <that branch>` lists every
  branch it will move, so check that list first and keep backups as tags. It
  skips a branch checked out in another worktree, while the top branch still
  receives a replay of that branch's commits. Rebase the skipped branch in its
  own worktree, then run a `--onto`
  rebase of the branches above it onto its new head, which replays only their
  own commits and keeps one history in the stack.
- Keep stacked branches linear. Bring base changes in by rebasing, never by
  merging, because a rebase drops merge commits and any change made in them.
- Release and merge the stack from the bottom up. Push only branches the user
  releases. When a rebase moved one, push it with
  `--force-with-lease=<branch>:<remote-sha>`, pinned to the remote commit you last
  reviewed, because the bare form compares with the local remote-tracking ref,
  which a fetch can move. Before a merge, retarget the next pull request to
  `main`, because the merge deletes its base branch and GitHub closes a pull
  request whose base branch is deleted. After the merge, rebuild the next branch
  onto `main`.
