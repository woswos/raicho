import json

from automation.quality.files import run
from automation.quality.short_names import check_sources

ASSIGNING_OPERATORS = {'=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '&=', '|=', '^=', '++', '--'}
# `${NAME:=value}` and `${NAME=value}` assign NAME when it is unset.
ASSIGNING_EXPANSIONS = {':=', '='}
# Each built-in binds names through its arguments: options whose value is a name, options that take another value,
# and which operands are names.
BINDING_BUILTINS = {
    'read': ({'a'}, {'d', 'i', 'n', 'N', 'p', 't', 'u'}, slice(None)),
    'mapfile': (set(), {'d', 'n', 'O', 's', 'u', 'C', 'c'}, slice(None)),
    'readarray': (set(), {'d', 'n', 'O', 's', 'u', 'C', 'c'}, slice(None)),
    'getopts': (set(), set(), slice(1, 2)),
    'printf': ({'v'}, set(), None),
    'wait': ({'p'}, set(), None),
}


# The file name makes shfmt name the source in a parse error.
def bash_tree(root, text, name):
    arguments = ['shfmt', '--language-dialect', 'bash', '--filename', str(name), '--to-json']
    output = run(arguments, root, capture=True, stdin=text)
    return json.loads(output.stdout)


# Quotes change nothing about a name, so a quoted single literal counts as one. shfmt omits an empty Value and
# splits an unquoted `NAME[0]` into adjacent literals.
def literal(word):
    parts = word.get('Parts', []) if isinstance(word, dict) else []
    if len(parts) == 1 and parts[0].get('Type') == 'SglQuoted':
        return parts[0]['Left']['Line'], parts[0].get('Value', '')
    if len(parts) == 1 and parts[0].get('Type') == 'DblQuoted':
        parts = parts[0].get('Parts', [])
    if parts and all(part.get('Type') == 'Lit' for part in parts):
        return parts[0]['ValuePos']['Line'], ''.join(part.get('Value', '') for part in parts)
    return None


# An array element such as `a[0]` parses as a parameter expansion of the array.
def arithmetic_target(word):
    parts = word.get('Parts', []) if isinstance(word, dict) else []
    if len(parts) == 1 and parts[0].get('Type') == 'ParamExp':
        return parts[0]['Param']['ValuePos']['Line'], parts[0]['Param']['Value']
    return literal(word)


# A built-in or a declaration can target an array element such as `NAME[0]`, which binds NAME.
def variable(word):
    line, text = word
    return line, text.partition('[')[0]


def option_bindings(word, remaining, name_options, value_options):
    line, cluster = word
    for position, letter in enumerate(cluster[1:], start=1):
        if letter in name_options or letter in value_options:
            # The rest of the cluster is the value, or else the next argument is.
            attached = cluster[position + 1 :]
            value = (line, attached) if attached else next(remaining, None)
            if letter in name_options and value:
                yield variable(value)
            return


def command_words(arguments):
    words = [literal(argument) for argument in arguments]
    # `builtin read` and `command read` run the same built-in, while `command -v` only looks a name up.
    while words and words[0] and words[0][1] in {'builtin', 'command'}:
        words = words[1:]
        if words and words[0] and words[0][1] in {'-v', '-V'}:
            return []
        if words and words[0] and words[0][1] == '-p':
            words = words[1:]
    return words


def builtin_bindings(arguments):
    words = command_words(arguments)
    if not words or words[0] is None or words[0][1] not in BINDING_BUILTINS:
        return
    name_options, value_options, name_operands = BINDING_BUILTINS[words[0][1]]
    remaining = iter(words[1:])
    operands = []
    named = []
    for word in remaining:
        # Like Bash, option parsing ends at the first operand or at `--`.
        if word is None or word[1] == '-' or not word[1].startswith('-'):
            operands = [word, *remaining]
        elif word[1] == '--':
            operands = list(remaining)
        else:
            named.extend(option_bindings(word, remaining, name_options, value_options))
    yield from named
    # `read -a NAME` assigns every word to NAME, and Bash ignores the name operands.
    if name_operands is not None and not named:
        yield from (variable(operand) for operand in operands[name_operands] if operand)


def bash_bindings(node):
    if isinstance(node, list):
        for item in node:
            yield from bash_bindings(item)
        return
    if not isinstance(node, dict):
        return
    name = node.get('Name')
    if isinstance(name, dict) and isinstance(name.get('Value'), str):
        yield name['ValuePos']['Line'], name['Value']
    elif node.get('Type') == 'CoprocClause' and (coprocess := literal(name)):
        yield coprocess
    elif node.get('Naked') and (declared := literal(node.get('Value'))) and not declared[1].startswith('-'):
        # shfmt keeps a quoted `local "NAME=value"` as one word, so the name ends at `=`, `+=`, or `[`.
        yield variable((declared[0], declared[1].partition('=')[0].removesuffix('+')))
    descriptor = node.get('N')
    # `{NAME}>file` stores a new file descriptor in NAME.
    if isinstance(descriptor, dict) and str(descriptor.get('Value', '')).startswith('{'):
        yield descriptor['ValuePos']['Line'], descriptor['Value'].strip('{}')
    # shortcut: a quoted `let` expression is a string in shfmt's tree and stays unchecked, until a script needs one.
    if node.get('Type') in {'BinaryArithm', 'UnaryArithm'} and node.get('Op') in ASSIGNING_OPERATORS:
        target = arithmetic_target(node.get('X'))
        if target:
            yield target
    if node.get('Type') == 'ParamExp' and (node.get('Exp') or {}).get('Op') in ASSIGNING_EXPANSIONS:
        yield node['Param']['ValuePos']['Line'], node['Param']['Value']
    if node.get('Type') == 'CallExpr':
        yield from builtin_bindings(node.get('Args', []))
    for value in node.values():
        yield from bash_bindings(value)


def check_bash(root, sources):
    check_sources(root, sources, lambda source, text: bash_bindings(bash_tree(root, text, source)))
