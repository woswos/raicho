"""Report the single-letter names that the Python and Bash name checks find.

The naming rule allows no single-letter names, and neither Ruff nor ShellCheck
has a rule for name length. Both checks read a syntax tree, so they never guess
from text patterns, and share this filter and failure format.
"""


def short(name):
    return len(name) == 1 and name.isidentifier() and name != '_'


def failures(source, bindings):
    return [f'{source}:{line}: {name}' for line, name in sorted(set(bindings)) if short(name)]


def check_sources(root, sources, bindings):
    found = []
    for source in sources:
        found.extend(failures(source, bindings(source, (root / source).read_text())))
    if found:
        raise ValueError('single-letter names break the naming rule:\n' + '\n'.join(found))
