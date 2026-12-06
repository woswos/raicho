"""Decide which pull request guards apply, then run them.

The design and skip-design-check labels, Markdown-only changes, and Dependabot
updates of dependency files exempt a pull request from the design link, so the
exemptions are checked in one place before the design link, changelog,
description length, and size guards run. Dependabot updates also skip the
description length guard, because their descriptions hold upstream release notes.
"""

import re
import subprocess
import sys
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.check_changelog import FOLDER, check_pull_request_changelog
from automation.repository.check_description_length import check_description_length
from automation.repository.check_design_link import check_design_reference
from automation.repository.check_pull_request_size import check_pull_request_size
from automation.repository.dependency_updates import DECISION_RECORD, is_dependency_update
from automation.repository.pr_context import (
    changed_entries,
    load_context,
    regular_file_in_change,
)

PLAN = re.compile(r'docs/planning/active/\d{8}-[a-z0-9]+(?:-[a-z0-9]+)*\.md')


def evaluate_pr(root):
    context = load_context(root)
    changes = changed_entries(context, root)
    paths = None if changes is None else [path for status, path in changes]
    dependency_update = is_dependency_update(context, paths)
    if 'design' in context['labels']:
        if not paths:
            raise ValueError('design PR needs a comparison base and at least one changed plan')
        statuses = {path: status for status, path in changes}
        invalid = [
            path
            for path in paths
            if not PLAN.fullmatch(path) and not (path.startswith(FOLDER) and statuses[path] == 'A')
        ]
        if not any(PLAN.fullmatch(path) for path in paths):
            raise ValueError('design PR needs at least one plan in docs/planning/active/')
        if invalid:
            raise ValueError('design PR changes non-planning paths: ' + ', '.join(map(repr, invalid)))
        for path in paths:
            if not regular_file_in_change(context, path, root):
                raise ValueError(f'design PR path is not a regular document: {path!r}')
        print('PR labeled design: planning-only diff verified, design-link guard exempt')
    elif 'skip-design-check' in context['labels']:
        print('design-link: skipped via skip-design-check label')
    elif paths is not None and all(path.endswith('.md') for path in paths):
        irregular = [path for path in paths if not regular_file_in_change(context, path, root)]
        if irregular:
            raise ValueError('changed Markdown path is not a regular file: ' + ', '.join(map(repr, irregular)))
        print('design-link: skipped, PR changes Markdown documentation only')
    elif dependency_update:
        print(f'design-link: Dependabot dependency update, covered by {DECISION_RECORD}')
    else:
        path = check_design_reference(context, root)
        print(f'design-link check passed: {path}')
    check_pull_request_changelog(context, root, changes)
    if dependency_update:
        print('description-length: skipped, Dependabot writes release notes into the description')
    else:
        check_description_length(context)
    check_pull_request_size(context, root)


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    try:
        evaluate_pr(root)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    print('pr-guards: all applicable guards passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
