import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT

ENTRYPOINT = REPOSITORY_ROOT / 'automation' / 'tooling' / 'entrypoint.bash'


@unittest.skipIf(os.geteuid() == 0, 'root can write any directory')
class EntrypointCacheTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-entrypoint-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)
        self.cargo_home = self.state / 'cargo'
        self.target = self.state / 'target'

    def run_entrypoint(self):
        environment = {
            **os.environ,
            'HOME': str(self.state / 'home'),
            'CARGO_HOME': str(self.cargo_home),
            'CARGO_TARGET_DIR': str(self.target),
        }
        return subprocess.run(
            ['bash', str(ENTRYPOINT), 'echo', 'ran'],
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    def lock(self, directory):
        directory.mkdir()
        directory.chmod(0o555)
        self.addCleanup(directory.chmod, 0o755)

    def test_an_unwritable_cargo_home_fails_before_the_command(self):
        self.lock(self.cargo_home)
        result = self.run_entrypoint()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('ran', result.stdout)
        self.assertIn(f'FAIL: Cargo cache directory {self.cargo_home} is not writable by UID', result.stderr)
        self.assertIn('build-test-generate.md', result.stderr)

    def test_an_unwritable_target_directory_fails_before_the_command(self):
        self.lock(self.target)
        result = self.run_entrypoint()
        self.assertEqual(result.returncode, 1)
        self.assertIn(f'FAIL: Cargo cache directory {self.target} is not writable by UID', result.stderr)

    def test_writable_or_missing_cache_directories_pass_the_cache_check(self):
        self.target.mkdir()
        result = self.run_entrypoint()
        self.assertNotIn('Cargo cache directory', result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'ran')


if __name__ == '__main__':
    unittest.main()
