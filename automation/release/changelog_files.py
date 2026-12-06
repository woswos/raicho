"""Name and read the per-branch changelog files under changelog/.

A file holds Keep a Changelog kind headings with bullets and nothing else. The
fold moves the bullets into CHANGELOG.md and the GitHub release notes, so text
that would break or misbehave there is refused here.
"""

import re
from urllib.parse import urlsplit

from automation.release.changelog import KINDS, PARSER, source_lines

STEM = re.compile(r'[A-Za-z0-9._-]{1,100}')
FILE_NAME = re.compile(rf'(?P<stem>{STEM.pattern})\.(?P<kind>patch|minor|major)\.md')
NUMBER_SUFFIX = re.compile(r'\(#\d+\)$')
# A GitHub login after a space or punctuation, not inside a word or an address.
MENTION = re.compile(r'(?<![\w@./-])@[A-Za-z0-9][A-Za-z0-9-]*')
ABSOLUTE_SCHEMES = ('http', 'https', 'mailto')


def stem_for_branch(branch):
    stem = branch.replace('/', '-')
    if not STEM.fullmatch(stem):
        raise ValueError(
            f'Branch {branch!r} cannot name a changelog file. Use ASCII letters, digits, '
            '".", "_", "-", and "/", at most 100 characters, and rename the branch.'
        )
    return stem


def parse_name(name):
    match = FILE_NAME.fullmatch(name)
    if not match:
        raise ValueError(f'changelog/{name} is not named <branch>.patch.md, <branch>.minor.md, or <branch>.major.md.')
    return match['stem'], match['kind']


def inline_children(tokens):
    for token in tokens:
        for child in token.children or ():
            yield child
            yield from inline_children([child])


def check_inline(tokens, source):
    for child in inline_children(tokens):
        if child.type == 'html_inline':
            raise ValueError(f'{source}: write Markdown instead of the HTML {child.content!r}.')
        if child.type in ('link_open', 'image'):
            target = child.attrGet('href') if child.type == 'link_open' else child.attrGet('src')
            if urlsplit(target or '').scheme not in ABSOLUTE_SCHEMES:
                raise ValueError(f'{source}: use an absolute URL instead of the relative link {target!r}.')
        elif child.type == 'text':
            mention = MENTION.search(child.content)
            if mention:
                raise ValueError(
                    f'{source}: put {mention.group(0)} in backticks, or release notes notify that account.'
                )


def read_entries(text, source, number):
    """Return the bullets of one changelog file by kind, with the pull request number appended."""
    lines = source_lines(text)
    references = {}
    tokens = PARSER.parse(text, references)
    # A reference definition would also turn matching headings of CHANGELOG.md, such as [0.2.0], into links.
    if references.get('references'):
        raise ValueError(f'{source}: write links inline instead of as reference definitions.')
    html = next((token for token in tokens if token.type == 'html_block'), None)
    if html:
        raise ValueError(f'{source}: write Markdown instead of the HTML {html.content.strip()!r}.')
    check_inline(tokens, source)
    entries = {}
    covered = set()
    kind = None
    for index, token in enumerate(tokens):
        if token.level != 0 or not token.map or token.type.endswith('_close') or token.type == 'inline':
            continue
        covered.update(range(*token.map))
        if token.type == 'heading_open':
            title = tokens[index + 1].content
            if token.tag != 'h3' or title not in KINDS:
                raise ValueError(
                    f'{source}: "{lines[token.map[0]]}" is not one of the kind headings {", ".join(KINDS)}.'
                )
            kind = title
        elif token.type == 'bullet_list_open' and kind:
            continue
        else:
            raise ValueError(
                f'{source}: only bullets may follow a kind heading, so move or reword: {lines[token.map[0]]}'
            )
    # A top-level reference definition leaves no token, so every source line must belong to a block.
    for line_index, line in enumerate(lines):
        if line.strip() and line_index not in covered:
            raise ValueError(f'{source}: only bullets may follow a kind heading, so move or reword: {line.strip()}')
    for index, token in enumerate(tokens):
        if token.type == 'heading_open' and token.level == 0:
            kind = tokens[index + 1].content
        if token.type != 'list_item_open' or token.level != 1:
            continue
        item = lines[token.map[0] : token.map[1]]
        lead = tokens[index + 1]
        if item[0][:1].isspace():
            raise ValueError(f'{source}: start each bullet at the left margin: {item[0].strip()}')
        if lead.type != 'paragraph_open':
            raise ValueError(f'{source}: start each bullet with a sentence: {item[0].strip()}')
        if tokens[index + 2].content.startswith('TODO:'):
            raise ValueError(f'{source}: replace the placeholder bullet: {item[0].strip()}')
        last = lead.map[1] - token.map[0] - 1
        if number and not NUMBER_SUFFIX.search(item[last].rstrip()):
            item[last] = f'{item[last].rstrip()} (#{number})'
        entries.setdefault(kind, []).append('\n'.join(item).rstrip())
    if not entries:
        raise ValueError(f'{source}: add at least one bullet under a kind heading.')
    return entries
