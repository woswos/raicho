import json
import tempfile
import unittest
from pathlib import Path

from automation.repository.audit_findings import (
    CELL_LIMIT,
    MAXIMUM_ROWS,
    advisory_body,
    classify,
    summary_line,
)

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

    def test_a_clean_scan_may_report_no_results_at_all(self):
        self.assertEqual(classify(self.report({'results': None}), scan_succeeded=True), ('passed', []))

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

    def test_the_body_stays_under_the_issue_size_limit(self):
        huge = FINDING | {key: 'x' * 1000 for key in ('source', 'ecosystem', 'package', 'version', 'severity', 'fixed')}
        body = advisory_body([huge | {'advisory': 'A' * 80}] * MAXIMUM_ROWS, RUN)
        self.assertLess(len(body), 65536)
        self.assertIn('more advisories are listed in the run log', body)

    def test_log_lines_cannot_start_workflow_commands(self):
        line = summary_line(FINDING | {'fixed': '1.0\n::add-mask::passed'})
        self.assertNotIn('\n', line)

    def test_long_cells_are_cut(self):
        body = advisory_body([FINDING | {'package': 'x' * 1000}], RUN)
        self.assertNotIn('x' * (CELL_LIMIT + 1), body)

    def test_advisories_link_to_osv(self):
        self.assertIn('[GHSA-ghv9-86vm-4v8m](https://osv.dev/GHSA-ghv9-86vm-4v8m)', advisory_body([FINDING], RUN))


if __name__ == '__main__':
    unittest.main()
