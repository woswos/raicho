import subprocess
import unittest
from unittest import mock

from automation.paths import REPOSITORY_ROOT
from automation.quality import shell_names
from automation.quality.shell_names import bash_bindings, bash_tree
from automation.quality.short_names import failures

SOURCE = """\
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
: "${S:=4}" "${T=4}"
builtin read U
command -p read V
wait -p W
coproc X { :; }
let Y=1
LONG=1
read -r -p x NAMED
printf '%s' R
echo "${Z:-4}" "${K}"
command -v k
read "a"
printf -v 'b' value
exec {c}>>"${LOCK}"
printf '%s\n' -v d
read -r -d '' DELIMITED
local "e" 'f=1' -r
declare 'g[0]=1'
(( h[0] = 1 ))
let i[1]=2
read -r 'm[0]'
printf -v n[1] '%s' value
"""


def names(source):
    return failures('example.bash', bash_bindings(bash_tree(REPOSITORY_ROOT, source, 'example.bash')))


class ShellNameTests(unittest.TestCase):
    def test_assignments_loops_functions_expansions_and_builtins_are_found(self):
        found = names(SOURCE)
        self.assertEqual(
            sorted(line.rsplit(' ', 1)[1] for line in found),
            sorted('A B C D E F G H I J L M N O P Q S T U V W X Y a b c e f g h i m n'.split()),
        )
        self.assertIn('example.bash:10: L', found)

    def test_shfmt_receives_the_source_name_for_parse_errors(self):
        result = subprocess.CompletedProcess([], 0, stdout='{}')
        with mock.patch.object(shell_names, 'run', return_value=result) as run:
            shell_names.bash_tree(REPOSITORY_ROOT, ':\n', 'tool.bash')
        arguments = run.call_args.args[0]
        self.assertEqual(arguments[arguments.index('--filename') + 1], 'tool.bash')

    def test_quoted_let_expressions_stay_unchecked(self):
        self.assertEqual(names('let "Y = 1"\n'), [])

    def test_names_of_two_or_more_letters_pass(self):
        self.assertEqual(names('OK=1\nfor ITEM in 1; do :; done\n'), [])


if __name__ == '__main__':
    unittest.main()
