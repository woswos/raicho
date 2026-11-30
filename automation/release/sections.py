"""Merge the written changelog entries with the entries collected from pull requests.

It parses the written body with markdown-it-py, because only a Markdown parse
tells a kind heading from the same text inside a fence, an indented code block,
or a list item. The release workflows install the parser for this module, and
the rest of the release code stays on the standard library.
"""

from markdown_it import MarkdownIt

from automation.release.changelog import KIND_HEADING, KINDS

PARSER = MarkdownIt('commonmark')


def heading_lines(written):
    tokens = PARSER.parse(written)
    return {token.map[0] for token in tokens if token.type == 'heading_open' and token.tag == 'h3' and token.level == 0}


def written_sections(written):
    headings = heading_lines(written)
    preamble = []
    kinds = {kind: [] for kind in KINDS}
    others = []
    lines = preamble
    for number, line in enumerate(written.split('\n')):
        match = KIND_HEADING.match(line.strip()) if number in headings else None
        if match:
            lines = []
            kinds[match.group(1)].append(lines)
        elif number in headings:
            lines = [line]
            others.append(lines)
        else:
            lines.append(line)
    return preamble, kinds, others


def joined(entries):
    # A bullet continues the list above it. Any other block needs a blank line, or it joins the block before it.
    text = entries[0]
    for entry in entries[1:]:
        text += ('\n' if entry.startswith('- ') else '\n\n') + entry
    return text


def release_section(written, parsed):
    preamble, kinds, others = written_sections(written)
    blocks = ['\n'.join(preamble)]
    for kind in KINDS:
        entries = ['\n'.join(lines).strip('\n') for lines in kinds[kind]]
        entries = [entry for entry in entries if entry] + (parsed.get(kind) or [])
        if entries:
            blocks.append(f'### {kind}\n\n' + joined(entries))
    blocks.extend('\n'.join(lines) for lines in others)
    return '\n\n'.join(block.strip('\n') for block in blocks if block.strip('\n'))
