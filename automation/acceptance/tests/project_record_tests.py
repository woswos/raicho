import os
import shlex
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from automation.acceptance.tests.process_fixture import start_time
from automation.paths import REPOSITORY_ROOT
from automation.testing.docker_mock import DockerMock, Response

RECORDER = REPOSITORY_ROOT / 'automation/acceptance/project_record.bash'
RUNTIME_RUNNER = REPOSITORY_ROOT / 'automation/acceptance/runtime/run.bash'
CREDENTIAL_DEPLOYMENT = REPOSITORY_ROOT / 'automation/acceptance/credential_deployment.bash'
PROJECT = 'raicho-connector-20261101120000-42'
PROJECT_FILTER = f'label=com.docker.compose.project={PROJECT}'
MARKER_FILTER = f'label=raicho.acceptance={PROJECT}'
MARK = ['volume', 'create', '--label', f'raicho.acceptance={PROJECT}', f'{PROJECT}_acceptance']
GUARD = [
    ['volume', 'ls', '--quiet', '--filter', MARKER_FILTER],
    ['container', 'ls', '--all', '--quiet', '--filter', PROJECT_FILTER],
    ['volume', 'ls', '--quiet', '--filter', PROJECT_FILTER],
    ['volume', 'ls', '--quiet', '--filter', f'name={PROJECT}_'],
    ['network', 'ls', '--quiet', '--filter', PROJECT_FILTER],
    ['network', 'ls', '--quiet', '--filter', f'name={PROJECT}_'],
]


class ProjectRecordTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-record-test-')
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.record = self.directory / 'record'

    def run_function(self, function, *arguments, responses=(), status=0, **variables):
        self.docker = DockerMock(tempfile.mkdtemp(prefix='raicho-docker-'), responses)
        self.addCleanup(shutil.rmtree, self.docker.directory)
        environment = {
            name: value for name, value in self.docker.environment().items() if name != 'RAICHO_ACCEPTANCE_RECORD'
        }
        script = f'source {shlex.quote(str(RECORDER))}\n{function} "$@"\necho "$$"'
        result = subprocess.run(
            ['bash', '-euo', 'pipefail', '-c', script, 'record', *arguments],
            env=environment | variables,
            check=False,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        self.errors = result.stderr
        return result.stdout.strip()

    def record_project(self, *arguments, **variables):
        return self.run_function('record_project', *arguments, **variables)

    def test_records_the_runner_process_group_with_its_project(self):
        state = '/tmp/raicho-connector.Ab3dE5gH'
        workers = [
            self.record_project(PROJECT, state, RAICHO_ACCEPTANCE_RECORD=str(self.record)),
            self.record_project('raicho-ci-123-1', RAICHO_ACCEPTANCE_RECORD=str(self.record)),
        ]
        group = os.getpgrp()
        lines = [line.split('\t') for line in self.record.read_text().splitlines()]
        self.assertEqual(
            [fields[:3] for fields in lines], [[str(group), start_time(group), worker] for worker in workers]
        )
        self.assertTrue(all(fields[3].isdigit() and fields[3] != '0' for fields in lines))
        self.assertEqual([fields[4:] for fields in lines], [[PROJECT, state], ['raicho-ci-123-1', '']])

    def test_records_nothing_without_a_record_path(self):
        self.record_project(PROJECT)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_marks_the_project_for_make_clean_only_after_finding_it_unused(self):
        for variables in ({}, {'RAICHO_ACCEPTANCE_RECORD': str(self.record)}):
            with self.subTest(variables=variables):
                self.record_project(PROJECT, **variables)
                self.assertEqual(self.docker.commands(), [*GUARD, MARK])

    def test_refuses_a_project_with_unmarked_resources(self):
        for listing in GUARD[1:]:
            with self.subTest(listing=listing):
                self.record_project(
                    PROJECT,
                    responses=[Response(tuple(listing), output='user-resource-id\n')],
                    status=1,
                    RAICHO_ACCEPTANCE_RECORD=str(self.record),
                )
                self.assertIn(PROJECT, self.errors)
                self.assertIn('raicho.acceptance', self.errors)
                self.assertNotIn(MARK, self.docker.commands())
                self.assertFalse(self.record.exists())

    def test_reruns_a_marked_project_with_leftovers(self):
        self.record_project(
            PROJECT,
            responses=[
                Response(('volume', 'ls', '--quiet', '--filter', MARKER_FILTER), output='marker-id\n'),
                Response(('ls', PROJECT_FILTER), output='leftover-id\n'),
            ],
            RAICHO_ACCEPTANCE_RECORD=str(self.record),
        )
        self.assertEqual(self.docker.commands(), [GUARD[0], MARK])
        self.assertEqual(len(self.record.read_text().splitlines()), 1)

    def test_a_failed_listing_refuses_the_project(self):
        self.record_project(
            PROJECT,
            responses=[Response(('container', 'ls'), status=1)],
            status=1,
            RAICHO_ACCEPTANCE_RECORD=str(self.record),
        )
        self.assertNotIn(MARK, self.docker.commands())
        self.assertFalse(self.record.exists())

    def test_a_failed_marker_fails_the_runner_before_it_creates_anything(self):
        self.record_project(PROJECT, responses=[Response(('volume', 'create'), status=1)], status=1)

    def test_unmark_removes_only_the_marker(self):
        self.run_function('unmark_project', PROJECT)
        self.assertEqual(self.docker.commands(), [['volume', 'rm', f'{PROJECT}_acceptance']])

    def test_runtime_runner_refuses_a_user_deployment_name_before_any_teardown(self):
        user_project = 'family-mail'
        user_volume = Response(
            ('volume', 'ls', '--quiet', '--filter', f'label=com.docker.compose.project={user_project}'),
            output=f'{user_project}_raicho-data\n',
        )
        docker = DockerMock(self.directory / 'docker', [user_volume])
        environment = {
            name: value for name, value in docker.environment().items() if name != 'RAICHO_ACCEPTANCE_RECORD'
        }
        result = subprocess.run(
            ['bash', str(RUNTIME_RUNNER)],
            env=environment | {'COMPOSE_PROJECT_NAME': user_project},
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(user_project, result.stderr)
        commands = docker.commands()
        self.assertTrue(commands)
        self.assertTrue(all(command[1] == 'ls' for command in commands), commands)

    def test_a_refused_credential_deployment_leaves_no_state_directory(self):
        temporary = self.directory / 'temporary'
        temporary.mkdir()
        docker = DockerMock(self.directory / 'docker', [Response(('container', 'ls'), output='user-container-id\n')])
        environment = {
            name: value for name, value in docker.environment().items() if name != 'RAICHO_ACCEPTANCE_RECORD'
        }
        script = f'source {shlex.quote(str(CREDENTIAL_DEPLOYMENT))}\nprepare_credential_deployment credentials'
        result = subprocess.run(
            ['bash', '-euo', 'pipefail', '-c', script],
            cwd=REPOSITORY_ROOT,
            env=environment | {'TMPDIR': str(temporary)},
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn('raicho-credentials-', result.stderr)
        self.assertEqual(list(temporary.iterdir()), [])
        self.assertTrue(all(command[1] == 'ls' for command in docker.commands()), docker.commands())


if __name__ == '__main__':
    unittest.main()
