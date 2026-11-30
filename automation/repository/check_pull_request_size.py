"""Fail when a pull request changes more lines than one review can cover.

Lockfiles and the protocol generator's outputs do not count, because reviewers
check their sources instead. A larger change needs the large-pull-request label and a
Size: line in the description that says why it cannot be split. Attributes
such as -diff make Git print a file as binary, so a change to .gitattributes
needs the label too.
"""

import os
import re
from pathlib import PurePosixPath

from automation.repository.pr_context import description_references, git_output
from protocol.generator.outputs import DESTINATIONS, GENERATED_NAME

TARGET_LINES = 600
MAXIMUM_LINES = 1500
LARGE_LABEL = 'large-pull-request'
LOCKFILES = re.compile(r'(?:^|/)(?:Cargo\.lock|package-lock\.json)$|^automation/tooling/requirements\.txt$')
GENERATED_FOLDERS = {str(folder) for folder in DESTINATIONS.values()}


def uncounted(name):
    path = PurePosixPath(name)
    generated = str(path.parent) in GENERATED_FOLDERS and GENERATED_NAME.fullmatch(path.name)
    return bool(generated or LOCKFILES.search(name))


def counted_lines(context, root):
    comparison = f'{context["base"]}...{context["head"]}'
    output = git_output('diff', '--numstat', '-z', '--no-renames', comparison, '--', root=root)
    total = 0
    attributes = False
    for entry in output.split(b'\0'):
        if not entry:
            continue
        added, deleted, path = entry.split(b'\t', 2)
        name = os.fsdecode(path)
        attributes = attributes or name.rsplit('/', 1)[-1] == '.gitattributes'
        # Git prints a dash for each count of a binary file.
        if added == b'-' or uncounted(name):
            continue
        total += int(added) + int(deleted)
    return total, attributes


def has_size_reason(description):
    return any(reference[1] for reference in description_references(description, ('Size',)))


def check_pull_request_size(context, root):
    if context['base'] is None:
        print('pull-request-size: skipped, no comparison base')
        return None
    count, attributes = counted_lines(context, root)
    if attributes or count > MAXIMUM_LINES:
        if LARGE_LABEL not in context['labels']:
            if attributes:
                cause = 'changes .gitattributes, which can hide lines from the count'
            else:
                cause = f'has {count} changed lines, above the {MAXIMUM_LINES} line limit'
            raise ValueError(
                f'the pull request {cause}. Split it, '
                f'or add the {LARGE_LABEL} label and a Size: line that says why it cannot be split.'
            )
        if not has_size_reason(context['description']):
            raise ValueError(f'the {LARGE_LABEL} label needs a Size: line that says why the change cannot be split')
        print(f'pull-request-size: {count} changed lines, allowed by the {LARGE_LABEL} label')
        return count
    note = f', above the {TARGET_LINES} line target' if count > TARGET_LINES else ''
    print(f'pull-request-size: {count} of {MAXIMUM_LINES} changed lines{note}')
    return count
