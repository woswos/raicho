"""Read Keep a Changelog sections.

Headings, bullets, and code look alike line by line, so every reader works from
the markdown-it-py parse and cuts the source lines that the parse maps.
"""

import re

from markdown_it import MarkdownIt

from automation.release.version import parse_version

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


def section_body(text, marker):
    headings = top_headings(PARSER.parse(text), 'h2')
    found = next(((start, body) for start, body, title in headings if marker in title), None)
    if found is None:
        return ''
    lines = source_lines(text)
    end = next((start for start, body, title in headings if start > found[0]), len(lines))
    return '\n'.join(lines[found[1] : end]).strip('\n')


def release_notes(text, version):
    selected = version.removeprefix('v')
    parse_version(selected)
    notes = section_body(text, f'[{selected}]')
    if not notes:
        raise ValueError(f'no changelog section for {selected}')
    return notes + '\n'
