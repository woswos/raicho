import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

from automation.acceptance.tests.project_record_tests import unrecorded_environment
from automation.paths import REPOSITORY_ROOT
from automation.testing.docker_mock import DockerMock, Response

RUNTIME_RUNNER = REPOSITORY_ROOT / 'automation/acceptance/runtime/run.bash'
CREDENTIAL_DEPLOYMENT = REPOSITORY_ROOT / 'automation/acceptance/credential_deployment.bash'
RUNTIME_PROJECT = 'raicho-runtime-20261201120000-1'
TEARDOWN = ('down', '--volumes', '--remove-orphans')


def is_teardown(command):
    return set(TEARDOWN) <= set(command)


class RunnerCleanupTests(unittest.TestCase):
    """A marker removed before the teardown would hide what a failed teardown left from make clean."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-runner-cleanup-test-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def run_failed(self, command, *responses, **variables):
        docker = DockerMock(self.directory / 'docker', responses)
        result = subprocess.run(
            command,
            cwd=REPOSITORY_ROOT,
            env=unrecorded_environment(docker, **variables),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertNotEqual(result.returncode, 0, result.stderr)
        return docker.commands()

    def run_runtime(self, *responses):
        return self.run_failed(
            ['bash', str(RUNTIME_RUNNER)],
            Response(('build',), status=1),
            *responses,
            COMPOSE_PROJECT_NAME=RUNTIME_PROJECT,
        )

    def run_credential(self, *responses):
        temporary = self.directory / 'temporary'
        temporary.mkdir()
        script = (
            f'REPOSITORY_ROOT={shlex.quote(str(REPOSITORY_ROOT))}\n'
            f'source {shlex.quote(str(CREDENTIAL_DEPLOYMENT))}\n'
            'prepare_credential_deployment credentials\n'
            'install_cleanup\n'
            'false'
        )
        commands = self.run_failed(['bash', '-euo', 'pipefail', '-c', script], *responses, TMPDIR=str(temporary))
        marker = next(
            command[-1]
            for command in commands
            if command[:2] == ['volume', 'create'] and command[-1].endswith('_acceptance')
        )
        return commands, marker.removesuffix('_acceptance')

    def assert_marker_removed_after_teardown(self, commands, project):
        teardown = next(index for index, command in enumerate(commands) if is_teardown(command))
        self.assertLess(teardown, commands.index(['volume', 'rm', f'{project}_acceptance']))

    def assert_marker_kept(self, commands, project):
        self.assertTrue(any(is_teardown(command) for command in commands))
        self.assertNotIn(['volume', 'rm', f'{project}_acceptance'], commands)

    def test_runtime_runner_removes_its_marker_after_the_teardown(self):
        self.assert_marker_removed_after_teardown(self.run_runtime(), RUNTIME_PROJECT)

    def test_runtime_runner_keeps_its_marker_when_the_teardown_fails(self):
        self.assert_marker_kept(self.run_runtime(Response(TEARDOWN, status=1)), RUNTIME_PROJECT)

    def test_credential_deployment_removes_its_marker_after_the_teardown(self):
        self.assert_marker_removed_after_teardown(*self.run_credential())

    def test_credential_deployment_keeps_its_marker_when_the_teardown_fails(self):
        self.assert_marker_kept(*self.run_credential(Response(TEARDOWN, status=1)))


if __name__ == '__main__':
    unittest.main()
