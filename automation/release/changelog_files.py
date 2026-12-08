"""Name and read the per-branch changelog files under changelog/.

A file holds Keep a Changelog kind headings with bullets and nothing else. The
fold moves the bullets into CHANGELOG.md and the GitHub release notes, so text
that would break or misbehave there is refused here.
"""

import itertools
import re
import unicodedata
from urllib.parse import urlsplit

from markdown_it import MarkdownIt

from automation.release.changelog import KINDS, source_lines
from automation.release.merge_numbers import SUBJECT_NUMBER

STEM = re.compile(r'[A-Za-z0-9._-]{1,100}')
FILE_NAME = re.compile(rf'(?P<stem>{STEM.pattern})\.(?P<kind>patch|minor|major)\.md')
# GitHub links a login after any character that is not part of a word, so only addresses pass.
MENTION = re.compile(r'(?<!\w)@[A-Za-z0-9][A-Za-z0-9-]*', re.ASCII)
ABSOLUTE_SCHEMES = ('http', 'https', 'mailto')
# Only visible text and ordinary spaces reach the release notes, so hidden, control, and format characters cannot.
ALLOWED_CATEGORIES = frozenset('LMNPS')
ALLOWED_SPACES = frozenset(' \u00a0\t\n\r')
# Default_Ignorable_Code_Point entries of this Unicode version that are letters or marks by category, and the blank
# Braille pattern. Python's unicodedata has no such property, so a test pins the version these ranges came from.
UNICODE_VERSION = '15.1.0'
INVISIBLE = frozenset(
    itertools.chain(
        (0x034F, 0x180F, 0x2800, 0x3164, 0xFFA0),
        range(0x115F, 0x1161),
        range(0x17B4, 0x17B6),
        range(0x180B, 0x180E),
        range(0xFE00, 0xFE10),
        range(0xE0100, 0xE01F0),
    )
)
# The release push checks every line it adds to CHANGELOG.md in shell with these patterns, as sed reads them.
RELEASE_CODE_SPANS = (re.compile(r'``(?:[^`]|`[^`])*``'), re.compile(r'`[^`]*`'))
RELEASE_AUTOLINK = re.compile(r'<(?:https?://|mailto:)[^ <>]*>')
RELEASE_LINK_OPENER = re.compile(r'\]\((?:https?://|mailto:)')
RELEASE_FENCE = re.compile(r' +(`{3,}|~{3,})(.*)')
# The default parser turns javascript: and data: links into text, so the reader parses without that filter.
PARSER = MarkdownIt('commonmark')
PARSER.validateLink = lambda url: True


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
        raise ValueError(
            f'{"changelog/" + name!r} is not named <branch>.patch.md, <branch>.minor.md, or <branch>.major.md.'
        )
    return match['stem'], match['kind']


def descendants(tokens):
    for token in tokens:
        yield token
        yield from descendants(token.children or ())


def check_characters(text, source):
    for character in text:
        visible = unicodedata.category(character)[0] in ALLOWED_CATEGORIES and ord(character) not in INVISIBLE
        if character not in ALLOWED_SPACES and not visible:
            raise ValueError(f'{source}: remove the character U+{ord(character):04X}.')


def check_inline(tokens, source):
    for child in descendants(tokens):
        # Entities such as &#x202E; decode only in the parse, so the decoded text is checked too.
        check_characters(child.content, source)
        for value in (child.attrs or {}).values():
            check_characters(str(value), source)
        if child.type == 'html_inline':
            raise ValueError(f'{source}: write Markdown instead of the HTML {child.content!r}.')
        if child.type in ('link_open', 'image'):
            target = child.attrGet('href') if child.type == 'link_open' else child.attrGet('src')
            if urlsplit(target or '').scheme not in ABSOLUTE_SCHEMES:
                raise ValueError(f'{source}: links need an http, https, or mailto URL, not {target!r}.')
        if child.type in ('text', 'code_block') and ('<' in child.content or '](' in child.content):
            # The release push refuses these outside code spans and fences, so a release would stop on them.
            where = 'a fenced block' if child.type == 'code_block' else 'backticks'
            raise ValueError(f'{source}: put text with < or ]( in {where}: {child.content!r}')
        if child.type == 'text':
            mention = MENTION.search(child.content)
            if mention:
                raise ValueError(
                    f'{source}: put {mention.group(0)} in backticks, or release notes notify that account.'
                )


def read_entries(text, source, number):
    """Return the bullets of one changelog file by kind, with the pull request number appended."""
    check_characters(text, source)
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
    fenced = {line for fence in tokens if fence.type == 'fence' for line in range(*fence.map)}
    entries = {}
    kind = None
    for index, token in enumerate(tokens):
        if token.level != 0 and token.type == 'heading_open':
            raise ValueError(f'{source}: a bullet cannot hold a heading: {lines[token.map[0]].strip()}')
        if token.level == 0 and token.type == 'heading_open':
            title = tokens[index + 1].content
            if token.tag != 'h3' or title not in KINDS:
                raise ValueError(
                    f'{source}: "{lines[token.map[0]]}" is not one of the kind headings {", ".join(KINDS)}.'
                )
            # The release push tells headings from bullet text only by a # at the left margin.
            if not lines[token.map[0]].startswith('#'):
                raise ValueError(f'{source}: start each kind heading at the left margin: {lines[token.map[0]].strip()}')
            kind = title
        elif token.level == 0 and token.map and not (token.type == 'bullet_list_open' and kind):
            raise ValueError(
                f'{source}: only bullets may follow a kind heading, so move or reword: {lines[token.map[0]]}'
            )
        elif token.type == 'list_item_open' and token.level == 1:
            entries.setdefault(kind, []).append(read_item(tokens, index, lines, source, number, fenced))
    if not entries:
        raise ValueError(f'{source}: add at least one bullet under a kind heading.')
    return entries


def read_item(tokens, index, lines, source, number, fenced):
    token = tokens[index]
    item = lines[token.map[0] : token.map[1]]
    lead = tokens[index + 1]
    if not item[0].startswith('- '):
        raise ValueError(f'{source}: start each bullet with "- " at the left margin: {item[0].strip()}')
    if item[0][:1].isspace():
        raise ValueError(f'{source}: start each bullet at the left margin: {item[0].strip()}')
    if lead.type != 'paragraph_open':
        raise ValueError(f'{source}: start each bullet with a sentence: {item[0].strip()}')
    check_release_lines(item, source)
    # The push reads any such line as a fence, so one that Markdown keeps as text, such as the end of a code span
    # that the fold then follows with the pull request number, would open a fence the push never sees close.
    for position, line in enumerate(item):
        if RELEASE_FENCE.fullmatch(line) and token.map[0] + position not in fenced:
            raise ValueError(f'{source}: keep a fence marker inside a fenced block: {line.strip()!r}')
    lead_text = tokens[index + 2].content
    if lead_text.startswith('TODO:'):
        raise ValueError(f'{source}: replace the placeholder bullet: {item[0].strip()}')
    last = lead.map[1] - token.map[0] - 1
    if number and not SUBJECT_NUMBER.search(lead_text):
        item[last] = f'{item[last].rstrip()} (#{number})'
    return '\n'.join(item).rstrip()


def check_release_lines(lines, source):
    """Refuse a bullet line that the release push would refuse once the fold adds it to CHANGELOG.md."""
    fence = ''
    for index, line in enumerate(lines):
        if not line:
            continue
        if not line.startswith('- ' if index == 0 else '  '):
            raise ValueError(f'{source}: indent each continuation line by two spaces: {line!r}')
        marker = RELEASE_FENCE.fullmatch(line)
        if marker:
            run, rest = marker.groups()
            if not fence:
                fence = run
            elif run[0] == fence[0] and len(run) >= len(fence) and not rest.strip(' \t'):
                fence = ''
            continue
        if fence:
            continue
        plain = line
        for span in RELEASE_CODE_SPANS:
            plain = span.sub('', plain)
        plain = RELEASE_LINK_OPENER.sub(']', RELEASE_AUTOLINK.sub('', plain))
        if '<' in plain or '](' in plain:
            raise ValueError(
                f'{source}: put < or ]( in backticks or a fenced block, not in a link title or URL: {line!r}'
            )
    if fence:
        # The release push reads the fences of all bullets in one pass, so an open one would flip the next bullet.
        raise ValueError(f'{source}: close each fenced block inside its bullet: {lines[0]!r}')
