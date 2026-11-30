import tempfile
import unittest
from pathlib import Path

from automation.testing.docker_mock import DockerMock, Response
from automation.tooling.tests.deployment_tests import run_make

PROJECT = 'family-mail'
MARKER_LISTING = ('volume', 'ls', '--quiet', '--filter', f'label=raicho.acceptance={PROJECT}')
STARTING_TARGETS = ('deploy-up', 'deploy-admin', 'deploy-connector-init', 'deploy-login-init')


class DeploymentMarkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-deployment-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def start(self, target, response):
        docker = DockerMock(tempfile.mkdtemp(dir=self.state), [response])
        result = run_make(
            target, RAICHO_PROJECT=PROJECT, RAICHO_STATE_DIRECTORY=str(self.state), PATH=docker.environment()['PATH']
        )
        self.assertNotEqual(result.returncode, 0)
        commands = docker.commands()
        self.assertIn(list(MARKER_LISTING), commands)
        self.assertEqual(commands[commands.index(list(MARKER_LISTING)) + 1 :], [])
        return result

    def test_a_marked_project_is_refused_without_advising_its_removal(self):
        for target in STARTING_TARGETS:
            with self.subTest(target=target):
                result = self.start(target, Response(MARKER_LISTING, output=f'{PROJECT}_acceptance\n'))
                self.assertIn(f'{PROJECT}_acceptance', result.stderr)
                self.assertIn('make clean removes', result.stderr)
                self.assertNotIn('run make clean', result.stderr)

    def test_a_failed_marker_listing_refuses_the_start(self):
        for target in STARTING_TARGETS:
            with self.subTest(target=target):
                self.start(target, Response(MARKER_LISTING, status=1))


if __name__ == '__main__':
    unittest.main()
