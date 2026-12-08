### Added

- A shared `orchestrate-pull-requests` skill describes how an orchestrator session coordinates worker sessions, relays the maintainer's decisions, and keeps one review queue.

### Changed

- The workflow lets the maintainer approve marking a pull request ready by invoking `prepare-branch-merge` or by explicit approval, as the pull request rules already did.
