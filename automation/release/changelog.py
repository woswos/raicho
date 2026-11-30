"""Read Keep a Changelog sections and pull request changelog entries.

Headings, bullets, and code look alike line by line, so every reader works from
the markdown-it-py parse and cuts the source lines that the parse maps.
"""

import re

from markdown_it import MarkdownIt

from automation.release.version import format_version, parse_version

KINDS = ('Added', 'Changed', 'Deprecated', 'Removed', 'Fixed', 'Security')
PARSER = MarkdownIt('commonmark')


def source_lines(text):
    return re.split(r'\r\n?|\n', text)


def top_headings(tokens, tag):
    return [
        (token.map[0], token.map[1], tokens[index + 1].content)
        for index, token in enumerate(tokens)
        if token.level == 0 and token.type == 'heading_open' and token.tag == tag
    ]


def spaced(line, marker):
    # The parse counts a tab as four columns from where it stands, so a tab in the margin, or after the marker
    # of an item, becomes spaces before the margin is cut. Otherwise the cut would move its tab stop.
    text = line.lstrip(' \t')
    head = len(line) - len(text)
    if marker and text:
        head += 1 + len(text[1:]) - len(text[1:].lstrip(' \t'))
    return line[:head].expandtabs(4) + line[head:]


def outdented(lines):
    # The lines of one list item, which may sit up to three spaces in. Entries from different lists join at the
    # margin, or one would nest in another.
    moved = [spaced(line, marker=number == 0) for number, line in enumerate(lines)]
    indent = len(moved[0]) - len(moved[0].lstrip(' '))
    return [line[min(indent, len(line) - len(line.lstrip(' '))) :] for line in moved]


def section_body(text, marker):
    headings = top_headings(PARSER.parse(text), 'h2')
    found = next(((start, body) for start, body, title in headings if marker in title), None)
    if found is None:
        return ''
    lines = source_lines(text)
    end = next((start for start, body, title in headings if start > found[0]), len(lines))
    return '\n'.join(lines[found[1] : end]).strip('\n')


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
    lines = source_lines(description)
    tokens = PARSER.parse(description)
    suffix = f' (#{number})' if number else ''
    entries = {kind: [] for kind in KINDS}
    inside = False
    kind = ''
    bullets = False
    for index, token in enumerate(tokens):
        if token.level == 0 and token.type == 'heading_open':
            title = tokens[index + 1].content
            if token.tag in ('h1', 'h2'):
                inside = token.tag == 'h2' and re.match(r'changelog\b', title, re.IGNORECASE) is not None
                kind = ''
            elif token.tag == 'h3' and inside:
                kind = title if title in KINDS else ''
        elif token.level == 0 and token.type in ('bullet_list_open', 'ordered_list_open'):
            bullets = token.type == 'bullet_list_open'
        elif token.level == 1 and token.type == 'list_item_open' and bullets and kind:
            lead = tokens[index + 1]
            if lead.type != 'paragraph_open' or tokens[index + 2].content.startswith('TODO:'):
                continue
            item = outdented(lines[token.map[0] : token.map[1]])
            # The number follows the lead text, because the item may end inside a code block.
            last = lead.map[1] - token.map[0] - 1
            item[last] = f'{item[last].rstrip()}{suffix}'
            entries[kind].append('\n'.join(item).rstrip())
    return {name: items for name, items in entries.items() if items}


def requests_minor(written, parsed):
    if parsed.get('Added') or parsed.get('Removed'):
        return True
    return any(heading[2] in ('Added', 'Removed') for heading in top_headings(PARSER.parse(written), 'h3'))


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


def date_changelog(original, version, today, section):
    parse_version(version)
    headings = top_headings(PARSER.parse(original), 'h2')
    start = next((line for line, body, title in headings if title.startswith('[Unreleased]')), None)
    if start is None:
        raise ValueError('CHANGELOG.md has no Unreleased heading')
    lines = source_lines(original)
    if lines[-1] == '':
        lines.pop()
    following = next((line for line, body, title in headings if line > start), len(lines))
    preamble = '\n'.join(lines[:start]).rstrip('\n')
    body = section.strip('\n')
    heading = f'## [Unreleased]\n\n## [{version}] - {today}'
    if body:
        heading = f'{heading}\n\n{body}'
    chunks = [chunk for chunk in (preamble, heading, '\n'.join(lines[following:])) if chunk]
    return '\n\n'.join(chunks) + '\n'
