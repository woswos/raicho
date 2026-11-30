import ast
import unittest

from automation.quality.python_names import python_bindings
from automation.quality.short_names import failures

SOURCE = """\
import os as o
from pathlib import Path as P
a = 1
self.b = 2
for c in range(3):
    pass
def d(e, *f, **g):
    global h
lambda i: i
[j for j in range(1)]
class K:
    pass
try:
    pass
except ValueError as l:
    pass
match value:
    case [m, *n]:
        pass
    case {**r}:
        pass
def generic[T](value: T) -> T:
    return value
_ = os.environ
length, total = 1, 2
print(x.y, z)
"""


def names(source):
    return failures('example.py', python_bindings(ast.parse(source)))


class PythonNameTests(unittest.TestCase):
    def test_every_binding_form_is_found_and_uses_are_not(self):
        found = names(SOURCE)
        self.assertEqual(
            sorted(line.rsplit(' ', 1)[1] for line in found),
            sorted('o P a b c d e f g h i j K l m n r T'.split()),
        )
        self.assertEqual(found[:2], ['example.py:1: o', 'example.py:2: P'])

    def test_findings_list_in_line_order(self):
        source = '\n' * 9 + 'z = 1\n'
        self.assertEqual(names('a = 1\n' + source), ['example.py:1: a', 'example.py:11: z'])

    def test_names_of_two_or_more_letters_pass(self):
        self.assertEqual(names('ok = 1\n_ = ok\n'), [])


if __name__ == '__main__':
    unittest.main()
