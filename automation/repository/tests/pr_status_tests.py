import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.pr_status import summarize
from automation.testing.docker_mock import DockerMock, Response

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OLD_HEAD = 'c67d50700000000000000000000000000000000a'
REPOSITORY = 'repos/{owner}/{repo}'


def pull_request():
    return {
        'number': 33,
        'state': 'OPEN',
        'isDraft': True,
        'headRefName': 'mergeFrictionFixes20261129',
        'headRefOid': HEAD,
        'baseRefName': 'main',
        'mergeStateStatus': 'BLOCKED',
        'reviewDecision': 'CHANGES_REQUESTED',
        'statusCheckRollup': [
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'SUCCESS',
            },
            {
                '__typename': 'CheckRun',
                'name': 'coverage',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'FAILURE',
            },
            {
                '__typename': 'CheckRun',
                'name': 'pr-guards',
                'workflowName': 'Pull request guards',
                'status': 'IN_PROGRESS',
                'conclusion': '',
            },
            {'__typename': 'StatusContext', 'context': 'CodeRabbit', 'state': 'SUCCESS'},
        ],
    }


def collected():
    return {
        'pull': pull_request(),
        'comparison': {'ahead_by': 14, 'behind_by': 2},
        'threads': [
            {
                'isResolved': True,
                'path': 'a.md',
                'line': 1,
                'comments': {'nodes': [{'author': {'login': 'kilo-code-bot'}, 'url': 'https://example.test/1'}]},
            },
            {
                'isResolved': False,
                'path': 'docs/reference/ci-cd.md',
                'line': 42,
                'comments': {'nodes': [{'author': {'login': 'coderabbitai'}, 'url': 'https://example.test/2'}]},
            },
        ],
        'reviews': [
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'CHANGES_REQUESTED',
                'commit_id': OLD_HEAD,
                'submitted_at': '2026-11-29T10:00:00Z',
            },
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T12:00:00Z',
            },
        ],
        'comments': [
            {
                'user': {'login': 'kilo-code-bot[bot]'},
                'updated_at': '2026-11-29T13:00:00Z',
                'body': '<!-- kilo-review -->\n**Status:** No Issues Found | **Recommendation:** Merge\n',
            },
        ],
        'pushed_at': '2026-11-29T12:30:00Z',
    }


class SummarizeTests(unittest.TestCase):
    def test_reports_every_readiness_signal(self):
        report = '\n'.join(summarize(collected()))
        for expected in (
            'pull request #33: open, draft, head f449bb4 on mergeFrictionFixes20261129',
            'base main: 14 ahead, 2 behind',
            'merge state BLOCKED, review decision CHANGES_REQUESTED',
            'checks: 2 passed, 1 failed, 1 pending, 0 skipped',
            '  passed   CodeRabbit',
            '  failed   coverage (Repository checks)',
            '  pending  pr-guards (Pull request guards)',
            'threads: 1 unresolved of 2',
            '  docs/reference/ci-cd.md:42 coderabbitai https://example.test/2',
            'CodeRabbit: CHANGES_REQUESTED on c67d507, not the head',
            'Kilo: No Issues Found | Recommendation: Merge, covers the head',
        ):
            self.assertIn(expected, report)

    def test_a_newer_run_of_the_same_job_replaces_the_cancelled_one(self):
        data = collected()
        data['pull']['statusCheckRollup'] = [
            {
                '__typename': 'CheckRun',
                'name': 'pr-guards',
                'workflowName': 'Pull request guards',
                'status': 'COMPLETED',
                'conclusion': 'SUCCESS',
                'startedAt': '2026-11-29T14:18:57Z',
            },
            {
                '__typename': 'CheckRun',
                'name': 'pr-guards',
                'workflowName': 'Pull request guards',
                'status': 'COMPLETED',
                'conclusion': 'CANCELLED',
                'startedAt': '2026-11-29T14:18:54Z',
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 1 passed, 0 failed, 0 pending, 0 skipped', report)
        self.assertNotIn('failed   pr-guards', report)

    def test_a_queued_rerun_replaces_the_completed_run_before_it(self):
        data = collected()
        data['pull']['statusCheckRollup'] = [
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'FAILURE',
                'startedAt': '2026-11-29T14:18:57Z',
            },
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'QUEUED',
                'conclusion': '',
                'startedAt': None,
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 0 passed, 0 failed, 1 pending, 0 skipped', report)

    def test_missing_reviewers_and_stale_kilo(self):
        data = collected()
        data['reviews'] = []
        data['comments'][0]['updated_at'] = '2026-11-29T12:00:00Z'
        data['threads'] = []
        report = '\n'.join(summarize(data))
        self.assertIn('CodeRabbit: no verdict', report)
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, older than the head push', report)
        self.assertIn('threads: 0 unresolved of 0', report)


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
