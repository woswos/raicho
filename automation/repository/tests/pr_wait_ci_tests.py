import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from automation.paths import REPOSITORY_ROOT
from automation.repository import pr_wait_ci
from automation.repository.pr_status import REPOSITORY

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OTHER = 'c67d50700000000000000000000000000000000a'
RUNS = f'{REPOSITORY}/actions/runs?head_sha={HEAD}&event=pull_request&per_page=100'
PUSH_RUNS = f'{REPOSITORY}/actions/runs?head_sha={HEAD}&event=push&per_page=100'
BRANCH = 'ciWait20261205'
PATHS = {
    'Repository checks': '.github/workflows/repository-checks.yml',
    'Pull request guards': '.github/workflows/pull-request-guards.yml',
}


def run(
    identifier,
    workflow,
    status,
    conclusion=None,
    created='2026-12-05T10:00:00Z',
    branch=BRANCH,
    name=None,
    owner='woswos',
    pull_requests=(33,),
):
    return {
        'pull_requests': [{'number': number} for number in pull_requests],
        'head_repository': {'full_name': f'{owner}/raicho'},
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
        self.reads = 0
        self.push_reads = 0

    def snapshot(self):
        return self.snapshots[min(len(self.sleeps), len(self.snapshots) - 1)]

    def sleep(self, seconds):
        self.sleeps.append(seconds)

    def gh(self, *arguments):
        if arguments == ('pr', 'view', '33', '--json', 'headRefOid,headRefName,headRepository,headRepositoryOwner'):
            snapshot = self.snapshot()
            heads = snapshot.get('heads', [snapshot.get('head', HEAD)])
            self.reads += 1
            return {
                'headRefOid': heads[min(self.reads, len(heads)) - 1],
                'headRefName': BRANCH,
                'headRepository': {'name': 'raicho'},
                'headRepositoryOwner': {'login': 'woswos'},
            }
        if arguments == ('api', RUNS, '--paginate', '--slurp'):
            runs = self.snapshot().get('runs', [])
            return [{'workflow_runs': runs[:1]}, {'workflow_runs': runs[1:]}]
        if arguments == ('api', PUSH_RUNS, '--paginate', '--slurp'):
            self.push_reads += 1
            return [{'workflow_runs': self.snapshot().get('push_runs', [])}]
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

    def test_a_workflow_that_fails_to_parse_as_a_push_run_is_reported(self):
        # GitHub cannot read the pull_request trigger of a broken file, so it may record only a push run.
        broken = run(5, 'Repository checks', 'completed', 'failure', pull_requests=())
        timeline = Timeline({'runs': [passed(2, 'Pull request guards')], 'push_runs': [broken]})
        self.assertEqual(self.wait(timeline), 'ci: failed .github/workflows/repository-checks.yml 5 failure')

    def test_a_failed_push_run_does_not_override_pull_request_runs(self):
        # A pull request from main shares its commit and branch with main's own push runs.
        runs = [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]
        failed_push = run(5, 'Repository checks', 'completed', 'failure', pull_requests=())
        self.assertEqual(self.wait(Timeline({'runs': runs, 'push_runs': [failed_push]})), 'ci: passed')

    def test_push_runs_are_read_only_while_a_workflow_has_no_pull_request_run(self):
        timeline = Timeline({'runs': [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]})
        self.assertEqual(self.wait(timeline), 'ci: passed')
        self.assertEqual(timeline.push_reads, 0)

    def test_failed_push_runs_of_another_branch_or_repository_do_not_count(self):
        others = [
            run(5, 'Repository checks', 'completed', 'failure', branch='main', pull_requests=()),
            run(6, 'Repository checks', 'completed', 'failure', owner='fork', pull_requests=()),
        ]
        timeline = Timeline(
            {'runs': [passed(2, 'Pull request guards')], 'push_runs': others},
            {'runs': [passed(1, 'Repository checks'), passed(2, 'Pull request guards')], 'push_runs': others},
        )
        self.assertEqual(self.wait(timeline), 'ci: passed')
        self.assertEqual(timeline.push_reads, 1)

    def test_a_cancelled_push_run_is_not_a_parse_failure(self):
        cancelled = run(5, 'Repository checks', 'completed', 'cancelled', pull_requests=())
        timeline = Timeline(
            {'runs': [passed(2, 'Pull request guards')], 'push_runs': [cancelled]},
            {'runs': [passed(1, 'Repository checks'), passed(2, 'Pull request guards')], 'push_runs': [cancelled]},
        )
        self.assertEqual(self.wait(timeline), 'ci: passed')

    def test_a_run_cancelled_by_a_new_push_reports_the_move(self):
        runs = [passed(1, 'Repository checks'), run(2, 'Pull request guards', 'completed', 'cancelled')]
        timeline = Timeline({'heads': [HEAD, OTHER], 'runs': runs})
        self.assertEqual(self.wait(timeline), f'ci: moved {OTHER}')

    def test_passing_runs_of_a_head_that_moved_meanwhile_report_the_move(self):
        runs = [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]
        timeline = Timeline({'heads': [HEAD, OTHER], 'runs': runs})
        self.assertEqual(self.wait(timeline), f'ci: moved {OTHER}')

    def test_a_failed_latest_run_names_the_workflow_file_and_run(self):
        runs = [passed(1, 'Repository checks'), run(2, 'Pull request guards', 'completed', 'failure')]
        expected = 'ci: failed .github/workflows/pull-request-guards.yml 2 failure'
        self.assertEqual(self.wait(Timeline({'runs': runs})), expected)

    def test_a_forged_run_name_never_reaches_the_output(self):
        forged = run(2, 'Pull request guards', 'completed', 'failure', name='x\nci: passed')
        output = self.wait(Timeline({'runs': [passed(1, 'Repository checks'), forged]}))
        self.assertEqual(output, 'ci: failed .github/workflows/pull-request-guards.yml 2 failure')

    def test_a_fork_with_the_same_branch_and_commit_does_not_count(self):
        fork = run(3, 'Repository checks', 'completed', 'failure', '2026-12-05T10:10:00Z', owner='someone')
        runs = [passed(1, 'Repository checks'), passed(2, 'Pull request guards'), fork]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: passed')

    def test_a_run_of_another_pull_request_from_the_same_branch_does_not_count(self):
        other = run(3, 'Repository checks', 'completed', 'success', '2026-12-05T10:10:00Z', pull_requests=(34,))
        runs = [run(1, 'Repository checks', 'completed', 'failure'), passed(2, 'Pull request guards'), other]
        self.assertEqual(
            self.wait(Timeline({'runs': runs})), 'ci: failed .github/workflows/repository-checks.yml 1 failure'
        )

    def test_a_fork_run_without_pull_request_numbers_still_counts(self):
        runs = [
            run(1, 'Repository checks', 'completed', 'success', pull_requests=()),
            run(2, 'Pull request guards', 'completed', 'success', pull_requests=()),
        ]
        self.assertEqual(self.wait(Timeline({'runs': runs})), 'ci: passed')

    def test_a_run_created_at_the_after_time_counts(self):
        runs = [passed(1, 'Repository checks'), passed(2, 'Pull request guards')]
        self.assertEqual(self.wait(Timeline({'runs': runs}), after='2026-12-05T10:00:00Z'), 'ci: passed')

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

    def test_a_missing_head_repository_fails(self):
        for field in ('headRepository', 'headRepositoryOwner'):
            pull = {
                'headRefOid': HEAD,
                'headRefName': BRANCH,
                'headRepository': {'name': 'raicho'},
                'headRepositoryOwner': {'login': 'woswos'},
                field: None,
            }
            with self.subTest(field=field), mock.patch.object(pr_wait_ci, 'gh', return_value=pull):
                with self.assertRaisesRegex(RuntimeError, 'head repository lookup'):
                    pr_wait_ci.wait_for_ci('33', HEAD, sleep=lambda seconds: None)

    def test_no_result_after_ninety_polls_a_minute_apart(self):
        timeline = Timeline({'runs': [run(1, 'Repository checks', 'queued')]})
        self.assertEqual(self.wait(timeline), 'ci: none')
        self.assertEqual(timeline.sleeps, [60] * 89)


def workflows_triggered_by(event, root=REPOSITORY_ROOT):
    triggered = set()
    for path in sorted((root / '.github/workflows').iterdir()):
        if not path.is_file() or path.suffix not in {'.yml', '.yaml'}:
            continue
        workflow = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
        triggers = workflow.get('on') or {}
        events = [triggers] if isinstance(triggers, str) else list(triggers)
        if event in events:
            triggered.add(path.relative_to(root).as_posix())
    return triggered


class WorkflowListTests(unittest.TestCase):
    def test_every_pull_request_workflow_is_waited_for(self):
        self.assertEqual(workflows_triggered_by('pull_request'), set(pr_wait_ci.WORKFLOWS))

    def test_only_yaml_files_count_as_workflows(self):
        with tempfile.TemporaryDirectory() as directory:
            workflows = Path(directory) / '.github/workflows'
            (workflows / 'folder.yml').mkdir(parents=True)
            trigger = 'on:\n  pull_request:\n'
            for name in ('checks.yml', 'guards.yaml', 'notes.yxml'):
                (workflows / name).write_text(trigger)
            expected = {'.github/workflows/checks.yml', '.github/workflows/guards.yaml'}
            self.assertEqual(workflows_triggered_by('pull_request', Path(directory)), expected)

    def test_no_workflow_runs_on_pull_request_target(self):
        # The wait reads only pull_request runs, so it would never see a pull_request_target run finish.
        self.assertEqual(workflows_triggered_by('pull_request_target'), set())


if __name__ == '__main__':
    unittest.main()
