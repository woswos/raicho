<!-- Replace the Design path with the approved plan already on the PR base. For standalone work, replace it with a Decision line naming an existing or new decision record. Remove the line when the change is Markdown-only or carries skip-design-check with its reason. Delivery policy is in docs/contributing/workflow.md and docs/reference/ci-cd.md. Keep the description within about 300 words, not counting comments, Changelog, and Checklist. The PR guard fails above 400. Keep the diff within about 600 changed lines. Above 1,500, or for a .gitattributes or generator output rule change, the guard needs the large-pull-request label and a Size: line with the reason. -->

## Description

Design: docs/planning/active/YYYYMMDD-slug.md

<!-- Lead with the observed symptom, then the cause, then the fix, then any incidental cleanup. Keep reference lines outside comments and code fences. -->

## Changelog

<!-- One real bullet under one heading. The pipe heading and the TODO line do not count. Use the "skip-changelog" label when an operator would notice nothing. -->

### Added | Changed | Deprecated | Removed | Fixed | Security

- TODO: replace with what an operator can notice.

## Validation

<!-- State what was actually checked and what was not run. Keep only the latest design-check verdict and its open gaps. -->

## Checklist

- [ ] The design is already merged, or the Decision line names an existing or new decision record, or the change is Markdown-only or carries `skip-design-check` with its reason.
- [ ] Tests or the plan's explicit asset/documentation checks cover the change.
- [ ] Any design deviation is recorded in the planning document.
- [ ] Architecture documentation reflects any changed subsystem connections.
- [ ] The latest `verify-against-design` verdict is in Validation, or the description has no `Design:` line.

## Related links
