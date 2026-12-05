import json
import re
import unittest

import yaml

from automation.paths import REPOSITORY_ROOT

AUDIT_WORKFLOW = REPOSITORY_ROOT / '.github/workflows/dependency-audit.yml'


def load(path):
    return yaml.load(path.read_text(), Loader=yaml.BaseLoader)


def steps(workflow):
    # A job that calls a reusable workflow has no steps.
    return [step for job in workflow['jobs'].values() for step in job.get('steps', [])]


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
        # The parsed workflow leaves comments out, so only real expressions count.
        self.assertIsNone(re.search(r'\bsecrets\b|github\.token', json.dumps(self.workflow)))

    def test_the_audit_runs_the_local_command(self):
        commands = [step['run'] for step in steps(self.workflow) if 'run' in step]
        self.assertIn('make audit', commands)


if __name__ == '__main__':
    unittest.main()
