import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.pr_status import REPOSITORY
from automation.testing.docker_mock import DockerMock, Response

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
SINCE = '2026-11-30T10:00:00Z'
CHECK_RUNS = f'{REPOSITORY}/commits/{HEAD}/check-runs?per_page=100'


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-pr-wait-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def run_wait(self, gh, *arguments):
        return subprocess.run(
            [sys.executable, '-B', '-m', 'automation.repository.pr_wait', *arguments],
            cwd=REPOSITORY_ROOT,
            env=gh.environment(),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def assert_read_only(self, gh):
        for command in gh.commands():
            self.assertNotIn('--method', command)
            self.assertNotIn('-X', command)
            self.assertNotIn('comment', command)

    def test_prints_one_coderabbit_verdict_line(self):
        reviews = [
            {
                'id': 11,
                'state': 'APPROVED',
                'submitted_at': '2026-11-30T10:05:00Z',
                'commit_id': HEAD,
                'user': {'login': 'coderabbitai[bot]'},
            }
        ]
        gh = DockerMock(
            self.state,
            (Response((f'{REPOSITORY}/pulls/33/reviews',), output=json.dumps([reviews])),),
            status=1,
            name='gh',
        )
        result = self.run_wait(gh, 'coderabbit', '33', SINCE, HEAD)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'verdict: 11 APPROVED\n')
        self.assert_read_only(gh)

    def test_prints_one_kilo_line(self):
        comments = [
            {
                'id': 21,
                'body': '<!-- kilo-review -->\nsummary',
                'created_at': '2026-11-30T09:00:00Z',
                'updated_at': '2026-11-30T09:05:00Z',
                'user': {'login': 'kilo-code-bot[bot]'},
            }
        ]
        gh = DockerMock(
            self.state,
            (
                Response(
                    (CHECK_RUNS,),
                    output=json.dumps(
                        [
                            {
                                'check_runs': [
                                    {
                                        'status': 'completed',
                                        'head_sha': HEAD,
                                        'started_at': '2026-11-29T00:00:00Z',
                                        'app': {'slug': 'kilo-code-bot'},
                                    }
                                ]
                            }
                        ]
                    ),
                ),
                Response((f'{REPOSITORY}/issues/33/comments',), output=json.dumps([comments])),
            ),
            status=1,
            name='gh',
        )
        result = self.run_wait(gh, 'kilo', '33', HEAD)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'kilo: 21\n')
        self.assert_read_only(gh)

    def test_prints_one_ci_line(self):
        runs = [
            {
                'id': run_id,
                'name': name,
                'path': f'.github/workflows/{file}',
                'status': 'completed',
                'conclusion': 'success',
                'created_at': '2026-12-05T10:00:00Z',
                'head_sha': HEAD,
                'head_branch': 'feature',
                'head_repository': {'full_name': 'woswos/raicho'},
            }
            for run_id, name, file in (
                (1, 'Repository checks', 'repository-checks.yml'),
                (2, 'Pull request guards', 'pull-request-guards.yml'),
            )
        ]
        gh = DockerMock(
            self.state,
            (
                Response(
                    ('headRefOid,headRefName,headRepository,headRepositoryOwner',),
                    output=json.dumps(
                        {
                            'headRefOid': HEAD,
                            'headRefName': 'feature',
                            'headRepository': {'name': 'raicho'},
                            'headRepositoryOwner': {'login': 'woswos'},
                        }
                    ),
                ),
                Response(('--slurp',), output=json.dumps([{'workflow_runs': runs}])),
            ),
            status=1,
            name='gh',
        )
        result = self.run_wait(gh, 'ci', '33', HEAD)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'ci: passed\n')
        self.assert_read_only(gh)

    def test_gh_failure_fails_with_its_message(self):
        gh = DockerMock(self.state, (Response((CHECK_RUNS,), status=1, error='No commit found'),), name='gh')
        result = self.run_wait(gh, 'kilo', '33', HEAD)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertIn(f'FAIL: gh api {CHECK_RUNS} failed: No commit found', result.stderr)

    def test_rejects_malformed_input_before_any_gh_call(self):
        gh = DockerMock(self.state, name='gh')
        for arguments, message in (
            (
                ('coderabbit', '33; rm', SINCE, HEAD),
                'make pr-wait-coderabbit PR=33 SINCE=2026-11-30T10:00:00Z HEAD_SHA=',
            ),
            (('coderabbit', '0', SINCE, HEAD), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', '2026-11-30 10:00:00', HEAD), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', '2026-13-30T10:00:00Z', HEAD), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', '', HEAD), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', SINCE), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', SINCE, HEAD[:7]), 'make pr-wait-coderabbit'),
            (('coderabbit', '33', SINCE, HEAD.upper()), 'make pr-wait-coderabbit'),
            (('kilo', '33', HEAD, HEAD), 'make pr-wait-kilo'),
            (('kilo', '33', HEAD, '2026-11-30 10:00'), 'make pr-wait-kilo'),
            (('kilo', '33', HEAD[:7]), 'make pr-wait-kilo PR=33 HEAD_SHA='),
            (('kilo', '33', HEAD.upper()), 'make pr-wait-kilo'),
            (('kilo', '', HEAD), 'make pr-wait-kilo'),
            (('review', '33', SINCE), 'make pr-wait-coderabbit'),
            (('kilo', '33'), 'make pr-wait-kilo'),
            (('ci', '33', HEAD[:7]), 'make pr-wait-ci PR=33 HEAD_SHA='),
            (('ci', '33', HEAD, 'yesterday'), 'make pr-wait-ci'),
        ):
            with self.subTest(arguments=arguments):
                result = self.run_wait(gh, *arguments)
                self.assertEqual(result.returncode, 1)
                self.assertIn('FAIL: expected', result.stderr)
                self.assertIn(message, result.stderr)
        self.assertEqual(gh.commands(), [])


if __name__ == '__main__':
    unittest.main()
