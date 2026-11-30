"""Read Keep a Changelog sections and pull request changelog entries."""

import re

from automation.release.version import format_version, parse_version

KINDS = ('Added', 'Changed', 'Deprecated', 'Removed', 'Fixed', 'Security')
KIND_HEADING = re.compile(r'^### *(Added|Changed|Deprecated|Removed|Fixed|Security) *$')
# A backtick fence cannot hold a backtick after its opening run, so a one-line code span opens nothing.
FENCE = re.compile(r'^\s*(`{3,}(?=[^`]*$)|~{3,})')
MINOR_HEADING = re.compile(r'(?m)^### (?:Added|Removed)\s*$')


def section_body(text, marker):
    body = []
    collecting = False
    for line in text.splitlines():
        if line.startswith('## '):
            if collecting:
                break
            if marker in line:
                collecting = True
            continue
        if collecting:
            body.append(line)
    return '\n'.join(body).strip('\n')


def unreleased_body(text):
    return section_body(text, '[Unreleased]')


def release_notes(text, version):
    selected = version.removeprefix('v')
    parse_version(selected)
    notes = section_body(text, f'[{selected}]')
    if not notes:
        raise ValueError(f'no changelog section for {selected}')
    return notes + '\n'


def parse_description_entries(description, number=None):
    entries = {kind: [] for kind in KINDS}
    inside = False
    kind = ''
    entry = ''
    comment = False

    def flush():
        nonlocal entry
        text = entry.rstrip()
        if kind and text and not re.match(r'^[-*] *TODO:', text):
            suffix = f' (#{number})' if number else ''
            entries[kind].append(f'{text}{suffix}')
        entry = ''

    for line in description.splitlines():
        if '<!--' in line:
            comment = True
        if comment:
            if '-->' in line:
                comment = False
            continue
        if line.startswith('## '):
            flush()
            inside = re.match(r'^## *changelog\b', line, re.IGNORECASE) is not None
            kind = ''
            continue
        if not inside:
            continue
        if line.startswith('### '):
            flush()
            kind = ''
            if '|' in line:
                continue
            match = KIND_HEADING.match(line)
            if match:
                kind = match.group(1)
            continue
        if re.match(r'^[-*] ', line):
            flush()
            entry = line
            continue
        if line.strip() == '':
            flush()
            continue
        if entry:
            entry = f'{entry}\n{line}'
    flush()
    return {name: items for name, items in entries.items() if items}


def requests_minor(written, parsed):
    if parsed.get('Added') or parsed.get('Removed'):
        return True
    return MINOR_HEADING.search(written) is not None


def next_version(latest, minor, major):
    if latest is None:
        return '0.1.0', 'the first release'
    current_major, current_minor, current_patch = parse_version(latest)
    if major:
        version = format_version((current_major + 1, 0, 0))
        return version, 'asked for by hand'
    if minor:
        version = format_version((current_major, current_minor + 1, 0))
        return version, 'something was added or removed'
    version = format_version((current_major, current_minor, current_patch + 1))
    return version, 'fixes and changes only'


def written_sections(written):
    preamble = []
    kinds = {kind: [] for kind in KINDS}
    others = []
    lines = preamble
    fence = None
    for line in written.splitlines():
        marker = FENCE.match(line)
        heading = fence is None and marker is None
        if marker and fence is None:
            fence = marker[1]
        elif marker and marker[1].startswith(fence) and line.strip() == marker[1]:
            fence = None
        match = KIND_HEADING.match(line) if heading else None
        if match:
            lines = []
            kinds[match.group(1)].append(lines)
        elif heading and line.startswith('### '):
            lines = [line]
            others.append(lines)
        else:
            lines.append(line)
    return preamble, kinds, others


def release_section(written, parsed):
    preamble, kinds, others = written_sections(written)
    blocks = ['\n'.join(preamble)]
    for kind in KINDS:
        entries = ['\n'.join(lines).strip('\n') for lines in kinds[kind]]
        entries = [entry for entry in entries if entry] + (parsed.get(kind) or [])
        if entries:
            blocks.append(f'### {kind}\n\n' + '\n'.join(entries))
    blocks.extend('\n'.join(lines) for lines in others)
    return '\n\n'.join(block.strip('\n') for block in blocks if block.strip('\n'))


def date_changelog(original, version, today, section):
    parse_version(version)
    lines = original.splitlines()
    try:
        start = next(index for index, line in enumerate(lines) if line.startswith('## [Unreleased]'))
    except StopIteration as error:
        raise ValueError('CHANGELOG.md has no Unreleased heading') from error
    previous = []
    for index, line in enumerate(lines[start + 1 :]):
        if line.startswith('## ['):
            previous = lines[start + 1 + index :]
            break
    preamble = '\n'.join(lines[:start]).rstrip('\n')
    body = section.strip('\n')
    heading = f'## [Unreleased]\n\n## [{version}] - {today}'
    if body:
        heading = f'{heading}\n\n{body}'
    chunks = [chunk for chunk in (preamble, heading, '\n'.join(previous)) if chunk]
    return '\n\n'.join(chunks) + '\n'
