### Changed

- `make pr-wait-coderabbit` ends on a CodeRabbit `COMMENTED` review of the head that has a body. `make pr-status` names that review as CodeRabbit's verdict when the latest approval or change request does not cover the head, so a finished automatic review skips the request too.
- The cache repair commands in the build reference also cover `/cache/coverage-target`, which `make coverage` and `make check-patch-coverage` build into.
- The dependency runbook describes a Dependabot update that needs a code fix on its branch.
