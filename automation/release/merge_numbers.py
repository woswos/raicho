"""Find the pull request number of a merged change from the commit subjects on main."""

import re
import subprocess

SUBJECT_NUMBER = re.compile(r'\(#(\d+)\)\s*$')
MERGE_NUMBER = re.compile(r'^Merge pull request #(\d+) ')


def numbers_in_subject(subject):
    numbers = []
    match = SUBJECT_NUMBER.search(subject)
    if match:
        numbers.append(match.group(1))
    match = MERGE_NUMBER.match(subject)
    if match:
        numbers.append(match.group(1))
    return numbers


def pull_request_number(root, path):
    # The latest first-parent commit that added the file is the merge of the pull request that wrote it.
    subject = subprocess.check_output(
        ['git', 'log', '--first-parent', '--diff-filter=A', '--max-count=1', '--format=%s', '--', path],
        cwd=root,
        stderr=subprocess.PIPE,
        text=True,
    ).strip()
    numbers = numbers_in_subject(subject)
    return numbers[0] if numbers else None
