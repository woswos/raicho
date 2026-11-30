"""Fail when a pull request description exceeds its word budget.

HTML comments and the Changelog and Checklist sections do not count, because
the template fills them and their length is fixed by policy, not prose.
"""

import re

from markdown_it import MarkdownIt

MAXIMUM_WORDS = 400
EXCLUDED_SECTIONS = {'changelog', 'checklist'}
SECTION_LEVELS = {'h1', 'h2'}
INLINE_TEXT = {'text', 'code_inline'}
INLINE_BREAKS = {'softbreak', 'hardbreak', 'html_inline'}


def words_in(text):
    return sum(1 for token in text.split() if re.search(r'\w', token))


def inline_text(token):
    parts = []
    for child in token.children or []:
        if child.type in INLINE_TEXT:
            parts.append(child.content)
        elif child.type == 'image':
            # An image's alt text is parsed into children, so a comment inside it is skipped like elsewhere.
            parts.append(inline_text(child))
        elif child.type in INLINE_BREAKS:
            parts.append(' ')
    return ''.join(parts)


def counted_words(description):
    tokens = MarkdownIt('commonmark').parse(description)
    count = 0
    excluded = False
    for index, token in enumerate(tokens):
        if token.type == 'heading_open' and token.tag in SECTION_LEVELS and token.level == 0:
            excluded = inline_text(tokens[index + 1]).strip().lower() in EXCLUDED_SECTIONS
        elif excluded:
            continue
        elif token.type == 'inline':
            count += words_in(inline_text(token))
        elif token.type in {'fence', 'code_block'}:
            count += words_in(token.content)
        elif token.type == 'html_block':
            # shortcut: an unclosed comment hides text only to the end of its block here, while a browser
            # hides everything up to the next -->. That only overcounts. Track comments across blocks if it matters.
            visible = re.sub(r'<!--.*?(?:-->|\Z)', ' ', token.content, flags=re.DOTALL)
            count += words_in(re.sub(r'<[^>]*>', ' ', visible))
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
