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
PROJECT = 'raicho-connector-20261101120000-42'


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

    def test_marks_the_project_for_make_clean_with_or_without_a_record(self):
        for variables in ({}, {'RAICHO_ACCEPTANCE_RECORD': str(self.record)}):
            with self.subTest(variables=variables):
                self.record_project(PROJECT, **variables)
                self.assertEqual(
                    self.docker.commands(),
                    [
                        [
                            'volume',
                            'create',
                            '--label',
                            f'com.docker.compose.project={PROJECT}',
                            '--label',
                            'raicho.acceptance=true',
                            f'{PROJECT}_acceptance',
                        ]
                    ],
                )

    def test_a_failed_marker_fails_the_runner_before_it_creates_anything(self):
        self.record_project(PROJECT, responses=[Response(('volume', 'create'), status=1)], status=1)

    def test_unmark_removes_only_the_marker(self):
        self.run_function('unmark_project', PROJECT)
        self.assertEqual(self.docker.commands(), [['volume', 'rm', f'{PROJECT}_acceptance']])


if __name__ == '__main__':
    unittest.main()
