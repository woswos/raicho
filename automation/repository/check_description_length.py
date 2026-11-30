"""Fail when a pull request description exceeds its word budget.

HTML comments and the Changelog and Checklist sections do not count, because
the template fills them and their length is fixed by policy, not prose.
"""

import re

MAXIMUM_WORDS = 400
EXCLUDED_SECTIONS = {'changelog', 'checklist'}
# CommonMark: a backtick fence's info string has no backticks, and a closing fence has nothing after its marker.
OPENING_FENCE = re.compile(r' {0,3}(`{3,}(?=[^`]*$)|~{3,})')
CLOSING_FENCE = re.compile(r' {0,3}(`{3,}|~{3,})[ \t]*')
ATX_HEADING = re.compile(r'##?[ \t]+(.*?)[ \t#]*')
SETEXT_UNDERLINE = re.compile(r' {0,3}(=+|-+)[ \t]*')
# A line that cannot be the text of a Setext heading: a list item, a quote, or indented code.
NOT_PARAGRAPH = re.compile(r' {0,3}([-+*]|\d{1,9}[.)])([ \t]|$)| {0,3}>| {4}|\t')


def closes(line, fence):
    marker = CLOSING_FENCE.fullmatch(line)
    return bool(marker) and marker[1][0] == fence[0] and len(marker[1]) >= len(fence)


def words_in(line):
    return sum(1 for token in line.split() if re.search(r'\w', token))


def counted_words(description):
    visible = re.sub(r'<!--.*?(?:-->|\Z)', ' ', description, flags=re.DOTALL)
    count = 0
    excluded = False
    fence = None
    # The last paragraph line, which a Setext underline turns into a heading, and whether its words counted.
    paragraph = None
    for line in visible.splitlines():
        heading = None
        candidate = False
        if fence:
            if closes(line, fence):
                fence = None
        elif opening := OPENING_FENCE.match(line):
            fence = opening[1]
        elif paragraph and SETEXT_UNDERLINE.fullmatch(line):
            text, counted = paragraph
            heading = text
            now_excluded = text.lower() in EXCLUDED_SECTIONS
            if counted and now_excluded:
                count -= words_in(text)
            elif not counted and not now_excluded:
                count += words_in(text)
        elif atx := ATX_HEADING.fullmatch(line.strip()):
            heading = atx[1]
        else:
            candidate = bool(line.strip()) and not NOT_PARAGRAPH.match(line)
        if heading is not None:
            excluded = heading.strip().lower() in EXCLUDED_SECTIONS
        if not excluded:
            count += words_in(line)
        paragraph = (line.strip(), not excluded) if candidate else None
    return count


def check_description_length(context):
    count = counted_words(context['description'])
    if count > MAXIMUM_WORDS:
        raise ValueError(
            f'description has {count} words, above the {MAXIMUM_WORDS} word limit. '
            'Comments, Changelog, and Checklist do not count. '
            'Shorten it to about 300 words.'
        )
    print(f'description-length: {count} of {MAXIMUM_WORDS} words')
