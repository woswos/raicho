"""Merge the written changelog entries with the entries collected from pull requests.

Joining arbitrary Markdown under one heading can change what it means, so a
kind section of the written body may hold only bullets, and anything else stops
the cut. It parses the body with markdown-it-py, because only a Markdown parse
tells a kind heading or a bullet from the same text inside a fence, an indented
code block, or a list item. The release workflows install the parser for this
module, and the rest of the release code stays on the standard library.
"""

from itertools import pairwise

from markdown_it import MarkdownIt

from automation.release.changelog import KINDS

PARSER = MarkdownIt('commonmark')


def bullets(kind, lines, start, end, blocks):
    lists = [block for block in blocks if block.type == 'bullet_list_open' and start < block.map[0] < end]
    listed = {number for block in lists for number in range(*block.map)}
    # A link reference definition leaves no block, so every line is checked, not every block.
    for number in range(start + 1, end):
        if lines[number].strip() and number not in listed:
            found = lines[number].strip()
            raise ValueError(
                f'CHANGELOG.md: "### {kind}" under [Unreleased] may hold only bullets, so move or reword: {found}'
            )
    return '\n'.join(lines[lists[0].map[0] : lists[-1].map[1]]).strip('\n') if lists else ''


def written_sections(written):
    lines = written.split('\n')
    tokens = PARSER.parse(written)
    blocks = [token for token in tokens if token.level == 0 and token.map]
    headings = {
        token.map[0]: tokens[index + 1].content
        for index, token in enumerate(tokens)
        if token.level == 0 and token.type == 'heading_open' and token.tag == 'h3'
    }
    kinds = {kind: [] for kind in KINDS}
    others = []
    for start, end in pairwise([*headings, len(lines)]):
        kind = headings[start]
        if kind in KINDS:
            kinds[kind].append(bullets(kind, lines, start, end, blocks))
        else:
            others.append('\n'.join(lines[start:end]))
    preamble = '\n'.join(lines[: min(headings, default=len(lines))])
    return preamble, kinds, others


def release_section(written, parsed):
    preamble, kinds, others = written_sections(written)
    sections = [preamble]
    for kind in KINDS:
        entries = [entry for entry in kinds[kind] if entry] + (parsed.get(kind) or [])
        if entries:
            sections.append(f'### {kind}\n\n' + '\n'.join(entries))
    sections.extend(others)
    return '\n\n'.join(section.strip('\n') for section in sections if section.strip('\n'))
