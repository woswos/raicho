import unittest
from unittest import mock

from automation.repository import pr_wait_ci
from automation.repository.pr_status import REPOSITORY

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OTHER = 'c67d50700000000000000000000000000000000a'
RUNS = f'{REPOSITORY}/actions/runs?head_sha={HEAD}&per_page=100'


def run(identifier, workflow, status, conclusion=None, created='2026-12-05T10:00:00Z'):
    return {
        'id': identifier,
        'name': workflow,
        'status': status,
        'conclusion': conclusion,
        'created_at': created,
        'head_sha': HEAD,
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
        if arguments == ('pr', 'view', '33', '--json', 'headRefOid'):
            return {'headRefOid': self.snapshot().get('head', HEAD)}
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
        runs = [
            run(1, 'Repository checks', 'completed', 'cancelled', '2026-12-05T10:00:00Z'),
            passed(3, 'Repository checks', '2026-12-05T10:05:00Z'),
            run(2, 'Pull request guards', 'completed', 'failure', '2026-12-05T10:00:00Z'),
            passed(4, 'Pull request guards', '2026-12-05T10:06:00Z'),
        ]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: passed')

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
