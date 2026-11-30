"""Fail on single-letter names that Python or Bash sources bind.

The naming rule allows no single-letter names, and neither Ruff nor ShellCheck
has a rule for name length. Python's own parser and shfmt's syntax tree show
every binding, so the check never guesses from text patterns.
"""

import ast
import json

from automation.quality.files import run

ASSIGNING_OPERATORS = {'=', '+=', '-=', '*=', '/=', '%=', '**=', '<<=', '>>=', '&=', '|=', '^=', '++', '--'}
# Each built-in binds names through its arguments: options whose value is a name, options that take another value,
# and which operands are names.
BINDING_BUILTINS = {
    'read': ({'a'}, {'d', 'i', 'n', 'N', 'p', 't', 'u'}, slice(None)),
    'mapfile': (set(), {'d', 'n', 'O', 's', 'u', 'C', 'c'}, slice(None)),
    'readarray': (set(), {'d', 'n', 'O', 's', 'u', 'C', 'c'}, slice(None)),
    'getopts': (set(), set(), slice(1, 2)),
    'printf': ({'v'}, set(), slice(0, 0)),
}


def short(name):
    return len(name) == 1 and name.isidentifier() and name != '_'


def python_bindings(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            yield node.lineno, node.id
        elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            yield node.lineno, node.attr
        elif isinstance(node, ast.arg):
            yield node.lineno, node.arg
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.TypeVar, ast.ParamSpec)):
            yield node.lineno, node.name
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.TypeVarTuple)) and node.name:
            yield node.lineno, node.name
        elif isinstance(node, ast.MatchMapping) and node.rest:
            yield node.lineno, node.rest
        elif isinstance(node, ast.alias):
            yield node.lineno, node.asname or node.name.partition('.')[0]
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            yield from ((node.lineno, name) for name in node.names)


def literal(word):
    parts = word.get('Parts', []) if isinstance(word, dict) else []
    if len(parts) == 1 and parts[0].get('Type') == 'Lit':
        return parts[0]['ValuePos']['Line'], parts[0]['Value']
    return None


def option_bindings(word, words, name_options, value_options):
    line, cluster = word
    for position, letter in enumerate(cluster[1:], start=1):
        if letter in name_options or letter in value_options:
            # The rest of the cluster is the value, or else the next argument is.
            attached = cluster[position + 1 :]
            value = (line, attached) if attached else next(words, None)
            if letter in name_options and value:
                yield value
            return


def builtin_bindings(arguments):
    command = literal(arguments[0]) if arguments else None
    if command is None or command[1] not in BINDING_BUILTINS:
        return
    name_options, value_options, name_operands = BINDING_BUILTINS[command[1]]
    words = (literal(argument) for argument in arguments[1:])
    operands = []
    for word in words:
        if word is None or word[1] == '-' or not word[1].startswith('-'):
            operands.append(word)
        elif word[1] == '--':
            operands.extend(words)
        else:
            yield from option_bindings(word, words, name_options, value_options)
    yield from (operand for operand in operands[name_operands] if operand)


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
    if node.get('Type') in {'BinaryArithm', 'UnaryArithm'} and node.get('Op') in ASSIGNING_OPERATORS:
        target = literal(node.get('X'))
        if target:
            yield target
    if node.get('Type') == 'CallExpr':
        yield from builtin_bindings(node.get('Args', []))
    for value in node.values():
        yield from bash_bindings(value)


def failures(source, bindings):
    return [f'{source}:{line}: {name}' for line, name in sorted(set(bindings)) if short(name)]


def check_python(root, sources):
    found = []
    for source in sources:
        found.extend(failures(source, python_bindings(ast.parse((root / source).read_text(), str(source)))))
    report(found)


def check_bash(root, sources):
    found = []
    for source in sources:
        output = run(['shfmt', '--language-dialect', 'bash', '--to-json'], root, True, (root / source).read_text())
        found.extend(failures(source, bash_bindings(json.loads(output.stdout))))
    report(found)


def report(found):
    if found:
        raise ValueError('single-letter names break the naming rule:\n' + '\n'.join(found))
