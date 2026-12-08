# Bound merge preparation waits and rounds

- Status: accepted, amended by `20261206-accepted-review-gaps`, `20261208-review-bots`, and `20261208-automatic-coderabbit-reviews`
- Date: 2026-12-01
- Deciders: Barkin Simsek

## Context

- **Rate limits.** On #38, CodeRabbit named waits of 10, 3, and 1 minutes,
  and the retries after 12 and 6 minutes were limited again. Both retries made
  15 minutes or more after a limit succeeded (16 minutes on #38, 15 minutes on
  #35).
- **Rounds.** Full reviews that CodeRabbit did not rate-limit numbered 16 on
  #35, 10 on #37, and 6 on #33. #33, #34, and #37 ended with an
  `@coderabbitai approve` comment that the maintainer authorized. Late rounds
  of prose-heavy pull requests found one or two minor issues each.
- **Kilo failures.** On #33, Kilo's check failed and its summary said "This
  review did not finish". `make pr-status` still printed "1 Issue Found" from
  an older summary that Kilo keeps in the same comment.
- **Severity repeats.** Fresh reviewers rate severity differently each round.
  On #33, round 2 repeated a declined round 1 finding as major instead of
  minor. Under the earlier rule, a higher severity alone also reopened a
  finding the maintainer had answered.
- **Trust.** Merge preparation runs the head's `make` targets on the host with
  the maintainer's `gh` login. Nothing recorded why that is acceptable.

## Decision

- **Rate-limit wait.** After a rate limit, `prepare-branch-merge` waits for
  the named time or 15 minutes, whichever is longer. A named wait above 60
  minutes still goes to the user.
- **Round cap.** After five completed full reviews without an approval, the
  skill stops and asks whether to post `@coderabbitai approve`, run one more
  round, or stop. It never posts the comment without the maintainer's go.
- **Answered findings.** A repeat of a finding the maintainer answered reopens
  it only with a failure scenario the answer did not address. A higher severity
  alone keeps the answer, and the ledger and the final report show the new
  severity. The shrink trigger still counts blockers and majors, without rows
  whose answer was kept.
- **Unfinished Kilo reviews.** The status comes only from Kilo's current
  summary. A review that did not finish goes to the user, because Kilo does
  not retry.
- **Trust boundary.** The skill refuses pull requests from forks, so only
  someone with write access pushed the head it runs. The maintainer trusts
  those collaborators' commits, and that is the reason running the head's
  targets with the maintainer's login is accepted.

This amends the review findings and merge preparation rules of
`20261130-review-loop-convergence`,
and the round cap replaces "There is no fixed round cap" in
`20261130-adopt-shared-workflow`.

## Consequences

- A rate limit costs at least 15 minutes, even when CodeRabbit names less.
- The maintainer decides at the cap instead of the loop running until the
  allowance runs out.
- Opening merge preparation to fork pull requests would need a new trust
  decision first.
