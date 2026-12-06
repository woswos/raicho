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

    def test_only_the_report_job_may_write_issues(self):
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        jobs = self.workflow['jobs']
        self.assertEqual(set(jobs), {'audit', 'report'})
        self.assertNotIn('permissions', jobs['audit'])
        self.assertEqual(jobs['report']['permissions'], {'contents': 'read', 'issues': 'write'})
        for step in steps(self.workflow):
            if step.get('uses', '').startswith('actions/checkout@'):
                self.assertEqual(step['with']['persist-credentials'], 'false')
        # The parsed workflow leaves comments out, so only real expressions count.
        self.assertIsNone(re.search(r'\bsecrets\b', json.dumps(self.workflow)))
        self.assertIsNone(re.search(r'github\.token', json.dumps(jobs['audit'])))

    def test_scan_results_reach_scripts_only_as_data(self):
        # A finding comes from an outside database, so no expression may expand inside a script.
        for step in steps(self.workflow):
            with self.subTest(step=step.get('name', step.get('uses'))):
                self.assertNotIn('${{', step.get('run', ''))

    def test_the_audit_runs_the_local_command_and_reports_every_outcome(self):
        commands = [step['run'] for step in self.workflow['jobs']['audit']['steps'] if 'run' in step]
        self.assertIn('make audit AUDIT_REPORT=/cache/osv-report.json', commands)
        report = self.workflow['jobs']['report']
        self.assertEqual(report['needs'], 'audit')
        # A failed audit job must still be reported, a cancelled run must not open an issue,
        # and a dispatch on another branch must not touch the issues that describe main.
        self.assertEqual(report['if'], "${{ !cancelled() && github.ref == 'refs/heads/main' }}")
        self.assertIn('automation.repository.audit_report report', json.dumps(report['steps']))


if __name__ == '__main__':
    unittest.main()
