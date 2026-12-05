import unittest
from unittest import mock

from automation.repository import pr_wait_ci
from automation.repository.pr_status import REPOSITORY

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OTHER = 'c67d50700000000000000000000000000000000a'
RUNS = f'{REPOSITORY}/actions/runs?head_sha={HEAD}&event=pull_request&per_page=100'
BRANCH = 'ciWait20261205'
PATHS = {
    'Repository checks': '.github/workflows/repository-checks.yml',
    'Pull request guards': '.github/workflows/pull-request-guards.yml',
}


def run(identifier, workflow, status, conclusion=None, created='2026-12-05T10:00:00Z', branch=BRANCH, name=None):
    return {
        'id': identifier,
        'name': name or workflow,
        'path': PATHS[workflow],
        'status': status,
        'conclusion': conclusion,
        'created_at': created,
        'head_sha': HEAD,
        'head_branch': branch,
    }


def passed(identifier, workflow, created='2026-12-05T10:00:00Z'):
    return run(identifier, workflow, 'completed', 'success', created)


class Timeline:
    def __init__(self, *snapshots):
        self.snapshots = snapshots
        self.sleeps = []

    def snapshot(self):
        return self.snapshots[min(len(self.sleeps), len(self.snapshots) - 1)]

    def sleep(self, seconds):
        self.sleeps.append(seconds)

    def gh(self, *arguments):
        if arguments == ('pr', 'view', '33', '--json', 'headRefOid,headRefName'):
            heads = self.snapshot().get('heads', [self.snapshot().get('head', HEAD)])
            self.reads = getattr(self, 'reads', 0) + 1
            return {'headRefOid': heads[min(self.reads, len(heads)) - 1], 'headRefName': BRANCH}
        if arguments == ('api', RUNS, '--paginate', '--slurp'):
            runs = self.snapshot().get('runs', [])
            return [{'workflow_runs': runs[:1]}, {'workflow_runs': runs[1:]}]
        raise AssertionError(f'unexpected gh call {arguments}')


class CiWaitTests(unittest.TestCase):
    def wait(self, timeline, **bounds):
        with mock.patch.object(pr_wait_ci, 'gh', timeline.gh):
            return pr_wait_ci.wait_for_ci('33', HEAD, sleep=timeline.sleep, **bounds)

    def test_both_workflows_passing_ends_the_wait(self):
        timeline = Timeline({'runs': [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]})
        self.assertEqual(self.wait(timeline), 'ci: passed')
        self.assertEqual(timeline.sleeps, [])

    def test_waits_until_both_workflows_have_a_completed_run(self):
        timeline = Timeline(
            {'runs': [passed(2, 'Pull request guards')]},
            {'runs': [run(1, 'Repository checks', 'in_progress'), passed(2, 'Pull request guards')]},
            {'runs': [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]},
        )
        self.assertEqual(self.wait(timeline), 'ci: passed')
        self.assertEqual(timeline.sleeps, [60, 60])

    def test_only_the_latest_run_of_each_workflow_counts(self):
        # The API lists the newest run first.
        runs = [
            passed(4, 'Pull request guards', '2026-12-05T10:06:00Z'),
            passed(3, 'Repository checks', '2026-12-05T10:05:00Z'),
            run(2, 'Pull request guards', 'completed', 'failure', '2026-12-05T10:00:00Z'),
            run(1, 'Repository checks', 'completed', 'cancelled', '2026-12-05T10:00:00Z'),
        ]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: passed')

    def test_runs_of_another_branch_at_the_same_commit_do_not_count(self):
        runs = [
            passed(1, 'Repository checks'),
            passed(2, 'Pull request guards'),
            run(3, 'Repository checks', 'completed', 'failure', '2026-12-05T10:10:00Z', branch='main'),
        ]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: passed')

    def test_a_workflow_that_fails_to_parse_is_reported(self):
        broken = run(2, 'Pull request guards', 'completed', 'failure', name='.github/workflows/pull-request-guards.yml')
        timeline = Timeline({'runs': [passed(1, 'Repository checks'), broken]})
        self.assertEqual(self.wait(timeline), 'ci: failed .github/workflows/pull-request-guards.yml 2 failure')

    def test_a_run_cancelled_by_a_new_push_reports_the_move(self):
        runs = [passed(1, 'Repository checks'), run(2, 'Pull request guards', 'completed', 'cancelled')]
        timeline = Timeline({'heads': [HEAD, OTHER], 'runs': runs})
        self.assertEqual(self.wait(timeline), f'ci: moved {OTHER}')

    def test_a_failed_latest_run_names_the_workflow_and_run(self):
        runs = [passed(1, 'Repository checks'), run(2, 'Pull request guards', 'completed', 'failure')]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: failed Pull request guards 2 failure')

    def test_runs_created_before_the_after_time_do_not_count(self):
        early = [passed(1, 'Repository checks', '2026-12-05T09:00:00Z'), passed(2, 'Pull request guards')]
        later = [*early, passed(3, 'Repository checks', '2026-12-05T10:10:00Z')]
        timeline = Timeline({'runs': early}, {'runs': later})
        self.assertEqual(self.wait(timeline, after='2026-12-05T09:30:00Z'), 'ci: passed')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_moved_head_ends_the_wait(self):
        timeline = Timeline({'head': OTHER, 'runs': []})
        self.assertEqual(self.wait(timeline), f'ci: moved {OTHER}')

    def test_an_empty_head_lookup_fails(self):
        timeline = Timeline({'head': ''})
        with self.assertRaisesRegex(RuntimeError, 'head lookup'):
            self.wait(timeline)

    def test_no_result_after_ninety_polls_a_minute_apart(self):
        timeline = Timeline({'runs': [run(1, 'Repository checks', 'queued')]})
        self.assertEqual(self.wait(timeline), 'ci: none')
        self.assertEqual(timeline.sleeps, [60] * 89)


if __name__ == '__main__':
    unittest.main()
