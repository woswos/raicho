### Changed

- The pull request rules warn that a negated closing phrase such as `does not close #12` still closes the issue, and the orchestrate skill says when a pull request leaves and rejoins the review queue.
- Review fixes prefer existing rules over new branches, `review-branch` checks that cited targets say what the text claims, merge preparation waits for CodeRabbit's automatic review before requesting one, and the orchestrate skill offers "merge now, follow-up" and hands drafts over when a task moves.
