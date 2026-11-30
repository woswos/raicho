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

from automation.release.changelog import KIND_HEADING, KINDS

PARSER = MarkdownIt('commonmark')


def bullets(kind, lines, blocks):
    for block in blocks:
        if block.type != 'bullet_list_open':
            found = lines[block.map[0]].strip()
            raise ValueError(
                f'CHANGELOG.md: "### {kind}" under [Unreleased] may hold only bullets, so move or reword: {found}'
            )
    return '\n'.join(lines[blocks[0].map[0] : blocks[-1].map[1]]).strip('\n') if blocks else ''


def written_sections(written):
    lines = written.split('\n')
    blocks = [token for token in PARSER.parse(written) if token.level == 0 and token.map]
    headings = [block.map[0] for block in blocks if block.type == 'heading_open' and block.tag == 'h3']
    kinds = {kind: [] for kind in KINDS}
    others = []
    for start, end in pairwise([*headings, len(lines)]):
        match = KIND_HEADING.match(lines[start].strip())
        if match:
            inside = [block for block in blocks if start < block.map[0] < end]
            kinds[match.group(1)].append(bullets(match.group(1), lines, inside))
        else:
            others.append('\n'.join(lines[start:end]))
    preamble = '\n'.join(lines[: headings[0]] if headings else lines)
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
