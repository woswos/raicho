"""Find the pull request number of a merged change from the commit subjects on main."""

import re
import subprocess

SUBJECT_NUMBER = re.compile(r'\(#(\d+)\)\s*$')
MERGE_NUMBER = re.compile(r'^Merge pull request #(\d+) ')


def numbers_in_subject(subject):
    # A merge subject names the pull request first, and its branch name may end in (#N) too.
    match = MERGE_NUMBER.match(subject)
    if match:
        return [match.group(1)]
    match = SUBJECT_NUMBER.search(subject)
    return [match.group(1)] if match else []


def pull_request_number(root, path):
    # The latest first-parent commit that added the file is the merge of the pull request that wrote it.
    # Following renames keeps that number when a labeled repair renames the file to another kind.
    subject = subprocess.check_output(
        ['git', 'log', '--first-parent', '--follow', '--diff-filter=A', '--max-count=1', '--format=%s', '--', path],
        cwd=root,
        text=True,
    ).strip()
    numbers = numbers_in_subject(subject)
    return numbers[0] if numbers else None
