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


class RunnerRefusalTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-refusal-test-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def run_refused(self, command, response, **variables):
        self.docker = DockerMock(self.directory / 'docker', [response])
        result = subprocess.run(
            command,
            cwd=REPOSITORY_ROOT,
            env=unrecorded_environment(self.docker, **variables),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        docker_commands = self.docker.commands()
        self.assertTrue(docker_commands)
        self.assertTrue(all(docker_command[1] == 'ls' for docker_command in docker_commands), docker_commands)
        return result

    def test_runtime_runner_refuses_a_user_deployment_name_before_any_teardown(self):
        user_volume = Response(
            ('volume', 'ls', '--quiet', '--filter', 'label=com.docker.compose.project=family-mail'),
            output='family-mail_raicho-data\n',
        )
        result = self.run_refused(['bash', str(RUNTIME_RUNNER)], user_volume, COMPOSE_PROJECT_NAME='family-mail')
        self.assertIn('family-mail', result.stderr)

    def test_a_refused_credential_deployment_leaves_no_state_directory(self):
        temporary = self.directory / 'temporary'
        temporary.mkdir()
        script = f'source {shlex.quote(str(CREDENTIAL_DEPLOYMENT))}\nprepare_credential_deployment credentials'
        result = self.run_refused(
            ['bash', '-euo', 'pipefail', '-c', script],
            Response(('container', 'ls'), output='user-container-id\n'),
            TMPDIR=str(temporary),
        )
        self.assertIn('raicho-credentials-', result.stderr)
        self.assertEqual(list(temporary.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
