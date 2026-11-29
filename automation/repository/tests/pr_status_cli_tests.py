import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.pr_status import REPOSITORY
from automation.repository.tests import pr_status_tests as fixtures
from automation.testing.docker_mock import DockerMock, Response

HEAD = fixtures.HEAD
OLD_HEAD = fixtures.OLD_HEAD


def collected():
    return fixtures.collected()


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-pr-status-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def run_status(self, gh, *arguments):
        return subprocess.run(
            [sys.executable, '-B', '-m', 'automation.repository.pr_status', *arguments],
            cwd=REPOSITORY_ROOT,
            env=gh.environment(),
            capture_output=True,
            text=True,
            check=False,
        )

    def test_queries_gh_read_only_and_prints_the_report(self):
        data = collected()
        activity = [
            {'after': OLD_HEAD, 'timestamp': '2026-11-29T09:00:00Z'},
            {'after': HEAD, 'timestamp': data['pushed_at']},
        ]
        threads = [
            {'data': {'repository': {'pullRequest': {'reviewThreads': {'nodes': [thread]}}}}}
            for thread in data['threads']
        ]
        gh = DockerMock(
            self.state,
            (
                Response(('pr', 'view'), output=json.dumps(data['pull'])),
                Response((f'{REPOSITORY}/compare/main...{HEAD}',), output=json.dumps(data['comparison'])),
                Response(('graphql',), output=json.dumps(threads)),
                Response((f'{REPOSITORY}/pulls/33/reviews',), output=json.dumps([data['reviews']])),
                Response((f'{REPOSITORY}/issues/33/comments',), output=json.dumps([data['comments']])),
                Response(
                    (f'{REPOSITORY}/activity?ref=refs/heads/mergeFrictionFixes20261129&per_page=100',),
                    output=json.dumps(activity),
                ),
            ),
            status=1,
            name='gh',
        )
        result = self.run_status(gh, '33')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, covers the head', result.stdout)
        self.assertIn('threads: 1 unresolved of 2', result.stdout)
        commands = gh.commands()
        graphql = next(command for command in commands if 'graphql' in command)
        self.assertIn('--paginate', graphql)
        self.assertIn('endCursor', ' '.join(graphql))
        self.assertEqual(len(commands), 6)
        for command in commands:
            self.assertNotIn('--method', command)
            self.assertNotIn('-X', command)

    def test_gh_failure_fails_with_its_message(self):
        gh = DockerMock(self.state, (Response(('pr', 'view'), status=1, error='no pull requests found'),), name='gh')
        result = self.run_status(gh, '33')
        self.assertEqual(result.returncode, 1)
        self.assertIn('FAIL: gh pr view failed: no pull requests found', result.stderr)

    def test_rejects_a_non_numeric_pull_request(self):
        gh = DockerMock(self.state, name='gh')
        result = self.run_status(gh, '33; rm')
        self.assertEqual(result.returncode, 1)
        self.assertIn('FAIL: expected one pull request number', result.stderr)
        self.assertEqual(gh.commands(), [])


if __name__ == '__main__':
    unittest.main()
