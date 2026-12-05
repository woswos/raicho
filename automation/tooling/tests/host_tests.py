import os
import subprocess
import tempfile
import unittest

from automation.paths import REPOSITORY_ROOT
from automation.tooling.tests.deployment_tests import SELECTION, dry_run


class HostMakeTests(unittest.TestCase):
    def test_a_relative_cache_directory_resolves_from_the_callers_directory(self):
        host = {name: value for name, value in os.environ.items() if name not in SELECTION}
        with tempfile.TemporaryDirectory() as directory:
            cache = subprocess.run(
                [
                    'make',
                    '--no-print-directory',
                    '-f',
                    str(REPOSITORY_ROOT / 'Makefile'),
                    '--eval',
                    'print-cache: ; @printf "%s" "$$RAICHO_CACHE_DIRECTORY"',
                    'print-cache',
                ],
                cwd=directory,
                env=host | {'RAICHO_CACHE_DIRECTORY': 'cache'},
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            self.assertEqual(cache, os.path.join(os.path.realpath(directory), 'cache'))

    def test_a_shell_opens_in_the_read_only_tooling_container(self):
        commands = dry_run('shell')
        self.assertRegex(commands, r'step\.bash tooling-image docker compose .* build\n')
        self.assertRegex(commands, r' run --rm(?: --volume \S+)? check bash\n$')

    def test_the_review_waits_run_on_the_host_with_quoted_arguments(self):
        module = 'python3 -B -m automation.repository.pr_wait'
        commands = dry_run('pr-wait-coderabbit', PR='33', SINCE="2026-11-30T10:00:00Z'", HEAD_SHA='f449bb4')
        self.assertIn(f"{module} coderabbit '33' '2026-11-30T10:00:00Z'\\''' 'f449bb4'\n", commands)
        self.assertNotIn('docker', commands)
        commands = dry_run('pr-wait-kilo', PR='33', HEAD_SHA='f449bb4')
        self.assertIn(f"{module} kilo '33' 'f449bb4'\n", commands)
        self.assertNotIn('docker', commands)
        commands = dry_run('pr-wait-kilo', PR='33', HEAD_SHA='f449bb4', AFTER="2026-11-30T10:00:00Z'")
        self.assertIn(f"{module} kilo '33' 'f449bb4' '2026-11-30T10:00:00Z'\\'''\n", commands)
        commands = dry_run('pr-wait-ci', PR='33', HEAD_SHA='f449bb4', AFTER='2026-11-30T10:00:00Z')
        self.assertIn(f"{module} ci '33' 'f449bb4' '2026-11-30T10:00:00Z'\n", commands)
        self.assertNotIn('docker', commands)


if __name__ == '__main__':
    unittest.main()
