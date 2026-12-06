"""Fail when a pull request changes more lines than one review can cover.

Lockfiles and the protocol generator's outputs do not count, because reviewers
check their sources instead. A file moved without edits counts nothing either,
unless the pull request re-creates its old path. A larger change needs the large-pull-request label and a
Size: line in the description that says why it cannot be split. Attributes
such as -diff make Git print a file as binary, and the generator's output rule
names the skipped files, so a change to either needs the label too.
"""

import os
from pathlib import PurePosixPath

from automation.repository.pr_context import description_references, git_output
from protocol.generator.outputs import DESTINATIONS, GENERATED_NAME

TARGET_LINES = 600
MAXIMUM_LINES = 1500
LARGE_LABEL = 'large-pull-request'
LOCKFILES = {'Cargo.lock', 'package-lock.json', 'automation/tooling/requirements.txt'}
GENERATED_FOLDERS = {str(folder) for folder in DESTINATIONS.values()}
# These files decide what the count skips, so a change to one needs the label.
COUNTING_RULES = {'protocol/generator/outputs.py'}


def uncounted(name):
    path = PurePosixPath(name)
    generated = str(path.parent) in GENERATED_FOLDERS and GENERATED_NAME.fullmatch(path.name)
    return bool(generated or name in LOCKFILES)


def check_committed_attributes(root):
    # git diff reads attributes from the working tree, so local edits would change a count of committed revisions.
    output = git_output('status', '--porcelain', '--untracked-files=all', '--', ':(glob)**/.gitattributes', root=root)
    if output.strip():
        raise ValueError('commit or remove the uncommitted .gitattributes changes before the size count')


def numstat_entries(output):
    # A rename prints its counts with an empty path, then the old and new paths as two more fields.
    fields = iter(output.split(b'\0'))
    for field in fields:
        if not field:
            continue
        added, deleted, path = field.split(b'\t', 2)
        names = [os.fsdecode(path)] if path else [os.fsdecode(next(fields)), os.fsdecode(next(fields))]
        yield added, deleted, names


def counted_lines(context, root):
    comparison = f'{context["base"]}...{context["head"]}'
    # Only exact renames count as moves, because similarity detection would make the count depend on a heuristic.
    output = git_output('diff', '--numstat', '-z', '--find-renames=100%', comparison, '--', root=root)
    total = 0
    counting_rule = None
    for added, deleted, names in numstat_entries(output):
        for name in names:
            if PurePosixPath(name).name == '.gitattributes' or name in COUNTING_RULES:
                counting_rule = counting_rule or name
        # Git prints a dash for each count of a binary file.
        if added == b'-' or uncounted(names[-1]):
            continue
        total += int(added) + int(deleted)
    return total, counting_rule


def has_size_reason(description):
    return any(reference[1] for reference in description_references(description, ('Size',)))


def check_pull_request_size(context, root):
    if context['base'] is None:
        print('pull-request-size: skipped, no comparison base')
        return None
    check_committed_attributes(root)
    count, counting_rule = counted_lines(context, root)
    if counting_rule or count > MAXIMUM_LINES:
        if LARGE_LABEL not in context['labels']:
            if counting_rule:
                cause = f'changes {counting_rule}, which decides what the count skips'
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
