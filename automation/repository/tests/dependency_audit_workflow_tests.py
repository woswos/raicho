import unittest

import yaml

from automation.paths import REPOSITORY_ROOT

WORKFLOW_DIRECTORY = REPOSITORY_ROOT / '.github/workflows'
AUDIT_WORKFLOW = WORKFLOW_DIRECTORY / 'dependency-audit.yml'
CACHE_WRITING_WORKFLOW = 'repository-checks.yml'


def load(path):
    return yaml.load(path.read_text(), Loader=yaml.BaseLoader)


def steps(workflow):
    return [step for job in workflow['jobs'].values() for step in job['steps']]


class DependencyAuditWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.workflow = load(AUDIT_WORKFLOW)

    def test_the_audit_runs_only_on_a_weekly_schedule_or_by_hand(self):
        self.assertEqual(set(self.workflow['on']), {'schedule', 'workflow_dispatch'})
        schedules = self.workflow['on']['schedule']
        self.assertEqual(len(schedules), 1)
        minute, hour, day_of_month, month, day_of_week = schedules[0]['cron'].split()
        # GitHub delays and can drop scheduled runs at the top of the hour.
        self.assertNotEqual(int(minute), 0)
        self.assertTrue(hour.isdigit())
        self.assertEqual((day_of_month, month), ('*', '*'))
        self.assertTrue(day_of_week.isdigit())

    def test_the_audit_reads_the_repository_and_nothing_else(self):
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        for name, job in self.workflow['jobs'].items():
            with self.subTest(job=name):
                self.assertNotIn('permissions', job)
        for step in steps(self.workflow):
            if step.get('uses', '').startswith('actions/checkout@'):
                self.assertEqual(step['with']['persist-credentials'], 'false')
        self.assertNotIn('secrets.', AUDIT_WORKFLOW.read_text())

    def test_the_audit_runs_the_local_command(self):
        commands = [step['run'] for step in steps(self.workflow) if 'run' in step]
        self.assertIn('make audit', commands)

    def test_only_the_repository_checks_write_caches(self):
        for path in sorted(WORKFLOW_DIRECTORY.glob('*.yml')):
            if path.name == CACHE_WRITING_WORKFLOW:
                continue
            for step in steps(load(path)):
                with self.subTest(workflow=path.name, step=step.get('name', step.get('uses'))):
                    action = step.get('uses', '').split('@')[0]
                    self.assertNotIn(action, {'actions/cache', 'actions/cache/save'})
                    self.assertNotIn('cache-to', step.get('with', {}).get('set', ''))


if __name__ == '__main__':
    unittest.main()
