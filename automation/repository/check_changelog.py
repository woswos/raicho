"""Require one changelog file per pull request, named after its branch.

The file is changelog/<stem>.<kind>.md, where the stem is the head branch with
"/" replaced by "-" and the kind is patch, minor, or major. The release
workflow folds it into CHANGELOG.md on main. The "skip-changelog" label is a
rare exception that Dependabot version updates carry. Any other use needs the
maintainer's approval, so the guard names who carries it. A labeled pull
request may repair pending files and VERSION instead of adding one.
"""

import os
import subprocess
import sys
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.release.changelog import PARSER, top_headings
from automation.release.changelog_files import parse_name, read_entries, stem_for_branch
from automation.release.fold import MAXIMUM_FILE_BYTES
from automation.repository.pr_context import changed_entries, git_output, load_context, regular_file_at

FOLDER = 'changelog/'
DEPENDABOT = 'dependabot[bot]'


def check_file(context, path, root):
    name = path.removeprefix(FOLDER)
    if '/' in name:
        raise ValueError(f'{path!r}: changelog files sit directly in {FOLDER}.')
    parse_name(name)
    if not regular_file_at(context['head'], path, root):
        raise ValueError(f'{path!r} must be a regular file.')
    size = int(git_output('cat-file', '-s', f'{context["head"]}:{path}', root=root))
    if size > MAXIMUM_FILE_BYTES:
        raise ValueError(f'{path!r} is larger than {MAXIMUM_FILE_BYTES} bytes.')
    text = git_output('show', f'{context["head"]}:{path}', root=root).decode()
    read_entries(text, path, None)


def section_versions(commit, root):
    try:
        text = git_output('show', f'{commit}:CHANGELOG.md', root=root).decode()
    except subprocess.CalledProcessError:
        return set()
    # A section is known by its [version] part, so correcting its date adds no section.
    return {title.split(']', 1)[0] + ']' for line, body, title in top_headings(PARSER.parse(text), 'h2')}


def check_changelog_sections(context, root):
    # Only the release commit adds a version section, and the fold refuses an Unreleased one.
    fork = git_output('merge-base', context['base'], context['head'], root=root).decode().strip()
    added = section_versions(context['head'], root) - section_versions(fork, root)
    if added:
        raise ValueError(f'CHANGELOG.md gains sections only from a release: {", ".join(map(repr, sorted(added)))}')


def waiting_stems(context, root):
    output = git_output('ls-tree', '-z', '--name-only', context['base'], '--', FOLDER, root=root)
    return {parse_name_or_none(os.fsdecode(name)) for name in output.split(b'\0') if name}


def check_pull_request_changelog(context, root):
    changes = changed_entries(context, root)
    if changes is None:
        print('changelog: skipped, no comparison base')
        return
    if any(path == 'CHANGELOG.md' for status, path in changes):
        check_changelog_sections(context, root)
    added = [path for status, path in changes if path.startswith(FOLDER) and status == 'A']
    deleted = {parse_name_or_none(path) for status, path in changes if path.startswith(FOLDER) and status == 'D'}
    others = [path for status, path in changes if path.startswith(FOLDER) and status != 'A']
    if 'skip-changelog' in context['labels']:
        # A repair may rename a pending file to another kind, which Git reports as a delete and an add.
        new = [path for path in added if parse_name_or_none(path) not in deleted]
        released = deleted - waiting_stems(context, root)
        if released:
            raise ValueError(
                f'A repair may change only waiting changelog files, and these are already released: {sorted(released)!r}'
            )
        if new:
            raise ValueError(
                'A pull request labeled skip-changelog adds no changelog file, because the release would still '
                f'fold it. Remove the label or the file: {", ".join(map(repr, new))}'
            )
        for status, path in changes:
            if path.startswith(FOLDER) and status != 'D':
                check_file(context, path, root)
        print('changelog: skipped via skip-changelog label')
        if context['author'] != DEPENDABOT:
            author = context['author'] or 'an unknown author'
            print(f"changelog: skip-changelog on a pull request by {author} needs the maintainer's approval")
        return
    if any(path == 'VERSION' for status, path in changes):
        raise ValueError('Only the release commit changes VERSION. A repair needs the skip-changelog label.')
    if not context['branch']:
        raise ValueError('Set PR_HEAD_REF to the branch name, because HEAD is detached.')
    stem = stem_for_branch(context['branch'])
    expected = f'{FOLDER}{stem}.<patch|minor|major>.md'
    if stem in waiting_stems(context, root):
        raise ValueError(
            f'A changelog file for {stem} still waits for a release from an earlier pull request on this branch '
            'name, so rename the branch.'
        )
    if others:
        raise ValueError(
            'Only the release commit and labeled repairs change existing changelog files: '
            f'{", ".join(map(repr, others))}'
        )
    if len(added) != 1 or parse_name_or_none(added[0]) != stem:
        found = ', '.join(map(repr, added)) or 'none'
        raise ValueError(f'Add exactly one changelog file named {expected}. Found: {found}')
    check_file(context, added[0], root)
    print(f'changelog: {added[0]}')


def parse_name_or_none(path):
    try:
        return parse_name(path.removeprefix(FOLDER))[0]
    except ValueError:
        return None


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    try:
        check_pull_request_changelog(load_context(root), root)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
