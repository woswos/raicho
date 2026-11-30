import ast

from automation.quality.short_names import failures, report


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


def check_python(root, sources):
    found = []
    for source in sources:
        found.extend(failures(source, python_bindings(ast.parse((root / source).read_text(), str(source)))))
    report(found)
