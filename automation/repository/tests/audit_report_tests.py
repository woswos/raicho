import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.audit_findings import CELL_LIMIT, MAXIMUM_ROWS, advisory_body, classify
from automation.repository.audit_report import ADVISORY_TITLE, ERROR_TITLE, LABEL, plan_actions

RUN = 'https://github.com/woswos/raicho/actions/runs/1'
CLEAN_REPORT = {'results': [{'source': {'path': '/workspace/Cargo.lock'}, 'packages': []}]}
FINDING_REPORT = {
    'results': [
        {
            'source': {'path': '/workspace/package-lock.json', 'type': 'lockfile'},
            'packages': [
                {
                    'package': {'name': 'cross-spawn', 'version': '7.0.6', 'ecosystem': 'npm'},
                    'groups': [{'ids': ['GHSA-ghv9-86vm-4v8m'], 'max_severity': '9.2'}],
                    'vulnerabilities': [
                        {
                            'id': 'GHSA-ghv9-86vm-4v8m',
                            'affected': [
                                {
                                    'package': {'name': 'cross-spawn', 'ecosystem': 'npm'},
                                    'ranges': [{'events': [{'introduced': '7.0.0'}, {'fixed': '7.1.0'}]}],
                                }
                            ],
                        }
                    ],
                }
            ],
        }
    ]
}
FINDING = {
    'source': 'package-lock.json',
    'ecosystem': 'npm',
    'package': 'cross-spawn',
    'version': '7.0.6',
    'advisory': 'GHSA-ghv9-86vm-4v8m',
    'severity': '9.2',
    'fixed': '7.1.0',
}


def bot_issue(number, title):
    return {'number': number, 'title': title, 'author': {'login': 'app/github-actions', 'is_bot': True}}


class ClassifyTests(unittest.TestCase):
    def report(self, content):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / 'osv-report.json'
        if content is not None:
            path.write_text(content if isinstance(content, str) else json.dumps(content))
        return path

    def test_a_clean_scan_passes(self):
        self.assertEqual(classify(self.report(CLEAN_REPORT), scan_succeeded=True), ('passed', []))

    def test_findings_are_advisories_with_their_fixed_versions(self):
        self.assertEqual(classify(self.report(FINDING_REPORT), scan_succeeded=False), ('advisories', [FINDING]))

    def test_anything_without_a_readable_report_is_a_scan_error(self):
        for content in (None, '{"results": [', '{"other": []}', '[]'):
            with self.subTest(content=content):
                self.assertEqual(classify(self.report(content), scan_succeeded=False), ('error', []))

    def test_fixed_versions_match_names_loosely_and_skip_commits(self):
        report = json.loads(json.dumps(FINDING_REPORT))
        package = report['results'][0]['packages'][0]
        package['package']['name'] = 'Cross_Spawn'
        package['vulnerabilities'][0]['affected'][0]['ranges'].append(
            {'type': 'GIT', 'events': [{'introduced': '0'}, {'fixed': 'a1b2c3d'}]}
        )
        (finding,) = classify(self.report(report), scan_succeeded=False)[1]
        self.assertEqual(finding['fixed'], '7.1.0')

    def test_a_failed_scan_without_findings_is_a_scan_error(self):
        self.assertEqual(classify(self.report(CLEAN_REPORT), scan_succeeded=False), ('error', []))


class RenderTests(unittest.TestCase):
    def test_database_text_cannot_inject_markdown_or_mentions(self):
        hostile = FINDING | {'package': 'a`b|c\n@woswos', 'advisory': 'GHSA-x](https://evil.example)'}
        body = advisory_body([hostile], RUN)
        self.assertIn('`abc @woswos`', body)
        # Inside a code span the brackets are text, not a link.
        self.assertIn('`GHSA-x](https://evil.example)`', body)
        self.assertNotIn('[GHSA-x]', body)
        self.assertIn(RUN, body)

    def test_long_lists_stop_at_the_row_limit(self):
        body = advisory_body([FINDING] * (MAXIMUM_ROWS + 5), RUN)
        self.assertEqual(body.count('| `package-lock.json` |'), MAXIMUM_ROWS)
        self.assertIn('5 more advisories', body)

    def test_long_cells_are_cut(self):
        body = advisory_body([FINDING | {'package': 'x' * 1000}], RUN)
        self.assertNotIn('x' * (CELL_LIMIT + 1), body)

    def test_advisories_link_to_osv(self):
        self.assertIn('[GHSA-ghv9-86vm-4v8m](https://osv.dev/GHSA-ghv9-86vm-4v8m)', advisory_body([FINDING], RUN))


class PlanTests(unittest.TestCase):
    def plan(self, outcome, open_issues, findings=()):
        return plan_actions(outcome, list(findings), open_issues, RUN, 'woswos')

    def test_new_advisories_open_one_labeled_issue(self):
        (action,) = self.plan('advisories', [], [FINDING])
        self.assertEqual(action[:7], ['issue', 'create', '--title', ADVISORY_TITLE, '--label', LABEL, '--assignee'])

    def test_standing_advisories_update_the_open_issue(self):
        actions = self.plan('advisories', [bot_issue(7, ADVISORY_TITLE)], [FINDING])
        self.assertEqual([action[:3] for action in actions], [['issue', 'edit', '7'], ['issue', 'comment', '7']])

    def test_a_passing_audit_closes_both_issues(self):
        actions = self.plan('passed', [bot_issue(7, ADVISORY_TITLE), bot_issue(8, ERROR_TITLE)])
        self.assertEqual([action[:3] for action in actions], [['issue', 'close', '7'], ['issue', 'close', '8']])

    def test_a_scan_error_leaves_the_advisory_issue_alone(self):
        actions = self.plan('error', [bot_issue(7, ADVISORY_TITLE)])
        self.assertEqual(actions[0][:4], ['issue', 'create', '--title', ERROR_TITLE])
        self.assertTrue(all('7' not in action for action in actions))
        actions = self.plan('error', [bot_issue(7, ADVISORY_TITLE), bot_issue(8, ERROR_TITLE)])
        self.assertEqual([action[:3] for action in actions], [['issue', 'comment', '8']])

    def test_a_working_scan_closes_the_error_issue(self):
        actions = self.plan('advisories', [bot_issue(8, ERROR_TITLE)], [FINDING])
        self.assertIn(['issue', 'close', '8'], [action[:3] for action in actions])

    def test_issues_by_people_are_never_touched(self):
        people = [
            {'number': 9, 'title': ADVISORY_TITLE, 'author': {'login': 'woswos', 'is_bot': False}},
            {'number': 10, 'title': ADVISORY_TITLE, 'author': {'login': 'app/github-actions', 'is_bot': False}},
        ]
        (action,) = self.plan('advisories', people, [FINDING])
        self.assertEqual(action[:2], ['issue', 'create'])

    def test_duplicate_issues_keep_the_newest_and_close_the_rest(self):
        # gh lists the newest issue first.
        issues = [bot_issue(12, ADVISORY_TITLE), bot_issue(7, ADVISORY_TITLE)]
        actions = self.plan('advisories', issues, [FINDING])
        self.assertEqual(
            [action[:3] for action in actions],
            [['issue', 'edit', '12'], ['issue', 'comment', '12'], ['issue', 'close', '7']],
        )
        actions = self.plan('passed', issues)
        self.assertEqual([action[:3] for action in actions], [['issue', 'close', '12'], ['issue', 'close', '7']])

    def test_an_unknown_outcome_counts_as_a_scan_error(self):
        (action,) = self.plan('', [])
        self.assertEqual(action[:4], ['issue', 'create', '--title', ERROR_TITLE])


# Stands in for gh: records each call and answers the issue listing.
MOCK_GH = """#!/bin/sh
printf '%s\\n' "$*" >> "$GH_CALLS"
if [ "$1 $2" = "issue list" ]; then cat "$GH_LISTING"; fi
"""


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        gh = self.directory / 'gh'
        gh.write_text(MOCK_GH)
        gh.chmod(0o755)
        (self.directory / 'listing.json').write_text(json.dumps([bot_issue(7, ADVISORY_TITLE)]))

    def run_module(self, *arguments, **environment):
        variables = os.environ | {
            'PATH': f'{self.directory}:{os.environ["PATH"]}',
            'PYTHONPATH': str(REPOSITORY_ROOT),
            'GH_CALLS': str(self.directory / 'calls'),
            'GH_LISTING': str(self.directory / 'listing.json'),
            'GITHUB_OUTPUT': str(self.directory / 'outputs'),
            'RUN_URL': RUN,
            'REPOSITORY_OWNER': 'woswos',
        }
        command = [sys.executable, '-B', '-m', 'automation.repository.audit_report', *arguments]
        return subprocess.run(command, env=variables | environment, capture_output=True, text=True)

    def calls(self):
        return (self.directory / 'calls').read_text().splitlines()

    def test_classify_writes_the_job_outputs(self):
        report = self.directory / 'osv-report.json'
        report.write_text(json.dumps(FINDING_REPORT))
        result = self.run_module('classify', str(report), 'failure')
        self.assertEqual(result.returncode, 0, result.stderr)
        outputs = dict(line.split('=', 1) for line in (self.directory / 'outputs').read_text().splitlines())
        self.assertEqual(outputs['outcome'], 'advisories')
        self.assertEqual(json.loads(outputs['findings']), [FINDING])
        # The issue table stops at a row limit, so the log lists every finding.
        self.assertIn('package-lock.json npm cross-spawn 7.0.6 GHSA-ghv9-86vm-4v8m', result.stdout)

    def test_classify_says_why_a_report_is_unreadable(self):
        report = self.directory / 'osv-report.json'
        report.write_text('{"results": [{"packages": []}]}')
        result = self.run_module('classify', str(report), 'success')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('unreadable report', result.stderr)
        self.assertIn("'source'", result.stderr)

    def test_report_updates_the_open_issue(self):
        result = self.run_module('report', AUDIT_OUTCOME='advisories', AUDIT_FINDINGS=json.dumps([FINDING]))
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = self.calls()
        self.assertTrue(calls[0].startswith('issue list --label dependency-audit --state open'))
        self.assertTrue(calls[1].startswith('issue edit 7 --body'))

    def test_unreadable_findings_count_as_a_scan_error(self):
        result = self.run_module('report', AUDIT_OUTCOME='advisories', AUDIT_FINDINGS='{"not": "a list"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.calls()[1].startswith(f'issue create --title {ERROR_TITLE}'))

    def test_unknown_commands_print_the_usage(self):
        result = self.run_module('publish')
        self.assertEqual(result.returncode, 2)
        self.assertIn('usage:', result.stderr)


if __name__ == '__main__':
    unittest.main()
