import ast
import json
import subprocess
import unittest

from automation.quality.short_names import bash_bindings, failures, python_bindings

PYTHON_SOURCE = """\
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

BASH_SOURCE = """\
A=1
local B C=2
declare -a D=(1)
export E
for F in 1; do :; done
select G in a; do :; done
H() { :; }
(( I = 1 ))
for ((J = 0; J < 1; J++)); do :; done
read -r -a L M
read -rp prompt N
mapfile -t O <file
getopts ab P
printf -v Q '%s' value
LONG=1
read -r -p x NAMED
printf '%s' R
echo "${S}" "$U"
"""


def bash_tree(source):
    result = subprocess.run(
        ['shfmt', '--language-dialect', 'bash', '--to-json'], input=source, capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


class ShortNameTests(unittest.TestCase):
    def test_python_bindings_cover_every_binding_form_and_skip_uses(self):
        found = failures('example.py', python_bindings(ast.parse(PYTHON_SOURCE)))
        names = sorted(line.rsplit(' ', 1)[1] for line in found)
        expected = sorted('o P a b c d e f g h i j K l m n r T'.split())
        self.assertEqual(names, expected)
        self.assertIn('example.py:3: a', found)

    def test_bash_bindings_cover_assignments_loops_functions_and_builtins(self):
        found = failures('example.bash', bash_bindings(bash_tree(BASH_SOURCE)))
        names = sorted(line.rsplit(' ', 1)[1] for line in found)
        self.assertEqual(names, sorted('A B C D E F G H I J L M N O P Q'.split()))
        self.assertIn('example.bash:10: L', found)

    def test_names_of_two_or_more_letters_pass(self):
        self.assertEqual(failures('example.py', python_bindings(ast.parse('ok = 1\n_ = ok\n'))), [])
        self.assertEqual(failures('example.bash', bash_bindings(bash_tree('OK=1\nfor ITEM in 1; do :; done\n'))), [])


if __name__ == '__main__':
    unittest.main()
