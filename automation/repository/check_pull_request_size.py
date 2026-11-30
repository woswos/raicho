"""Fail when a pull request changes more lines than one review can cover.

Lockfiles and generated files do not count, because reviewers check their
sources instead. A larger change needs the large-pull-request label and a
Size: line in the description that says why it cannot be split.
"""

import os
import re

from automation.repository.pr_context import PARSER, git_output, visible_text

TARGET_LINES = 600
MAXIMUM_LINES = 1500
LARGE_LABEL = 'large-pull-request'
UNCOUNTED = re.compile(
    r'(?:^|/)(?:Cargo\.lock|package-lock\.json)$|_generated(?:\.\w+)+$|^automation/tooling/requirements\.txt$'
)


def counted_lines(context, root):
    comparison = f'{context["base"]}...{context["head"]}'
    output = git_output('diff', '--numstat', '-z', '--no-renames', comparison, '--', root=root)
    total = 0
    for entry in output.split(b'\0'):
        if not entry:
            continue
        added, deleted, path = entry.split(b'\t', 2)
        # Git prints a dash for each count of a binary file.
        if added == b'-' or UNCOUNTED.search(os.fsdecode(path)):
            continue
        total += int(added) + int(deleted)
    return total


def size_reason(description):
    tokens = PARSER.parse(description)
    for index, token in enumerate(tokens):
        if token.level != 0 or token.type != 'paragraph_open':
            continue
        for line in visible_text(tokens[index + 1]).split('\n'):
            match = re.fullmatch(r'Size:[ \t]*(.*)', line.strip())
            if match and match[1].strip():
                return match[1].strip()
    return None


def check_pull_request_size(context, root):
    if context['base'] is None:
        print('pull-request-size: skipped, no comparison base')
        return None
    count = counted_lines(context, root)
    if count > MAXIMUM_LINES:
        if LARGE_LABEL not in context['labels']:
            raise ValueError(
                f'{count} changed lines, above the {MAXIMUM_LINES} line limit. Split the pull request, '
                f'or add the {LARGE_LABEL} label and a Size: line that says why it cannot be split.'
            )
        if size_reason(context['description']) is None:
            raise ValueError(f'the {LARGE_LABEL} label needs a Size: line that says why the change cannot be split')
        print(f'pull-request-size: {count} changed lines, allowed by the {LARGE_LABEL} label')
        return count
    note = f', above the {TARGET_LINES} line target' if count > TARGET_LINES else ''
    print(f'pull-request-size: {count} of {MAXIMUM_LINES} changed lines{note}')
    return count
