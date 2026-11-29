"""Fail when a pull request description exceeds its word budget.

HTML comments and the Changelog and Checklist sections do not count, because
the template fills them and their length is fixed by policy, not prose.
"""

import re

MAXIMUM_WORDS = 350
EXCLUDED_SECTIONS = {'changelog', 'checklist'}


def counted_words(description):
    visible = re.sub(r'<!--.*?(?:-->|\Z)', ' ', description, flags=re.DOTALL)
    count = 0
    excluded = False
    for line in visible.splitlines():
        heading = re.fullmatch(r'##?[ \t]+(.*?)[ \t#]*', line.strip())
        if heading:
            excluded = heading[1].strip().lower() in EXCLUDED_SECTIONS
        if not excluded:
            count += sum(1 for token in line.split() if re.search(r'\w', token))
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
