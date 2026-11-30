"""Fail when a decision record's header breaks the template.

Readers find the current decision by following Status lines from record to
record, so a Date that disagrees with the filename, a status outside the
template vocabulary, or a named record that does not exist sends them astray.
"""

import re
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt

from automation.paths import REPOSITORY_ROOT
from automation.repository.check_doc_naming import DATED_NAME, markdown_names

DECISIONS = Path('docs/decisions')
FIELDS = ('Status', 'Date', 'Deciders')
FIELD = re.compile(r'(Status|Date|Deciders):(.*)')
PARSER = MarkdownIt('commonmark')
NAMED = r'`\d{8}-[a-z0-9]+(?:-[a-z0-9]+)*`'
STATUS = re.compile(
    rf'proposed|accepted|accepted, amended by {NAMED}(?:(?:, {NAMED})*,? and {NAMED})?|superseded by {NAMED}'
)


def header_fields(text):
    # The header is the bullet list above the first section, so read its items from the parse.
    fields = {}
    for token in PARSER.parse(text):
        if token.type == 'heading_open' and token.tag == 'h2':
            break
        match = FIELD.fullmatch(token.content) if token.type == 'inline' and token.level == 3 else None
        if match:
            fields.setdefault(match[1], []).append(match[2].strip())
    return fields


def record_failures(root, name):
    fields = header_fields((root / name).read_text())
    failures = []
    values = {}
    for field in FIELDS:
        found = fields.get(field, [])
        if len(found) != 1 or not found[0]:
            failures.append(f'header needs one nonempty "- {field}:" line')
        else:
            values[field] = found[0]
    stem = Path(name).stem
    expected = f'{stem[:4]}-{stem[4:6]}-{stem[6:8]}'
    if 'Date' in values and values['Date'] != expected:
        failures.append(f'Date {values["Date"]} must equal the filename date {expected}')
    status = values.get('Status')
    if status and not STATUS.fullmatch(status):
        failures.append(f'Status is not in the template vocabulary: {status}')
    elif status:
        for slug in re.findall(r'`([^`]+)`', status):
            if not (root / DECISIONS / f'{slug}.md').is_file():
                failures.append(f'Status names a missing record: {slug}')
    return [f'{name}: {failure}' for failure in failures]


def check_decision_records(root):
    root = Path(root).resolve()
    try:
        names = markdown_names(root, str(DECISIONS))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return [f'cannot list decision records: {error}']
    failures = []
    for name in names:
        path = Path(name)
        disk = root / path
        if path.parent != DECISIONS or not DATED_NAME.fullmatch(path.name) or disk.is_symlink() or not disk.is_file():
            continue
        try:
            failures.extend(record_failures(root, name))
        except (OSError, ValueError) as error:
            failures.append(f'cannot read decision record {name}: {error}')
    return failures


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    failures = check_decision_records(root)
    for failure in failures:
        print(f'FAIL: {failure}', file=sys.stderr)
    if failures:
        return 1
    print('decision-records check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
