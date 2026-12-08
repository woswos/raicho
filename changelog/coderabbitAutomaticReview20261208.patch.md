### Changed

- `make pr-wait-coderabbit` ends on a CodeRabbit `COMMENTED` review of the head that has a body, so `prepare-branch-merge` waits for an automatic review that is still running before it requests a full one.
