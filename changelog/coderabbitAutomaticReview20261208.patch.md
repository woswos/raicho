### Changed

- `make pr-wait-coderabbit` ends on a CodeRabbit `COMMENTED` review of the head that has a body, so `prepare-branch-merge` waits for an automatic review that is still running before it requests a full one. `make pr-status` names that review as CodeRabbit's verdict when it covers the head and no approval or change request does, so a finished automatic review skips the request too.
- The five-review stop of `prepare-branch-merge` also counts automatic CodeRabbit reviews that a round took as its verdict.
- The cache repair commands in the build reference also cover `/cache/coverage-target`, which `make coverage` and `make check-patch-coverage` build into.
- The dependency runbook describes a Dependabot update that needs a code fix on its branch.
