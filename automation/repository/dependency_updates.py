"""Recognize Dependabot pull requests that change only dependency files.

Dependabot cannot write a Decision line or keep its release notes under the
word limit, so the standing decision record covers these pull requests.
"""

DEPENDABOT = 'dependabot[bot]'
DECISION_RECORD = 'docs/decisions/20261205-dependabot-version-updates.md'
DEPENDENCY_FILE_NAMES = {'Cargo.toml', 'Cargo.lock', 'package.json', 'package-lock.json', 'Dockerfile'}
DEPENDENCY_PATHS = {'automation/tooling/requirements.txt'}


def is_dependency_file(path):
    if path in DEPENDENCY_PATHS or path.rsplit('/', 1)[-1] in DEPENDENCY_FILE_NAMES:
        return True
    return path.startswith('.github/workflows/') and path.endswith(('.yml', '.yaml'))


def is_dependency_update(context, paths):
    return context['author'] == DEPENDABOT and bool(paths) and all(is_dependency_file(path) for path in paths)
