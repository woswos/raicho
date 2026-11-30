import tempfile
import unittest
from pathlib import Path

from automation.testing.docker_mock import DockerMock, Response
from automation.tooling.tests.deployment_tests import run_make

PROJECT = 'family-mail'
MARKER_LISTING = ('volume', 'ls', '--quiet', '--filter', f'label=raicho.acceptance={PROJECT}')
STARTING_TARGETS = ('deploy-up', 'deploy-admin', 'deploy-restart', 'deploy-connector-init', 'deploy-login-init')
# Parallel Make starts independent prerequisites together, so each target is also checked under -j.
JOB_OPTIONS = ((), ('-j4',))


class DeploymentMarkerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-deployment-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def start(self, target, response, job_options):
        docker = DockerMock(tempfile.mkdtemp(dir=self.state), [response])
        result = run_make(
            *job_options,
            target,
            RAICHO_PROJECT=PROJECT,
            RAICHO_STATE_DIRECTORY=str(self.state),
            PATH=docker.environment()['PATH'],
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(docker.commands(), [list(MARKER_LISTING)])
        return result

    def test_a_marked_project_is_refused_without_advising_its_removal(self):
        for target in STARTING_TARGETS:
            for job_options in JOB_OPTIONS:
                with self.subTest(target=target, job_options=job_options):
                    response = Response(MARKER_LISTING, output=f'{PROJECT}_acceptance\n')
                    result = self.start(target, response, job_options)
                    self.assertIn(f'{PROJECT}_acceptance', result.stderr)
                    self.assertIn('make clean removes', result.stderr)
                    self.assertNotIn('run make clean', result.stderr)

    def test_a_failed_marker_listing_refuses_the_start(self):
        for target in STARTING_TARGETS:
            for job_options in JOB_OPTIONS:
                with self.subTest(target=target, job_options=job_options):
                    self.start(target, Response(MARKER_LISTING, status=1), job_options)


if __name__ == '__main__':
    unittest.main()
