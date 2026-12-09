import unittest

from automation.repository.pr_status_summary import summarize

HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OLD_HEAD = 'c67d50700000000000000000000000000000000a'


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
                'id': 'PRRT_example',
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
            '  docs/reference/ci-cd.md:42 coderabbitai https://example.test/2 PRRT_example',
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
                'startedAt': '0001-01-01T00:00:00Z',
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 0 passed, 0 failed, 1 pending, 0 skipped', report)

    def test_a_run_cancelled_while_queued_does_not_hide_a_later_success(self):
        data = collected()
        data['pull']['statusCheckRollup'] = [
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'CANCELLED',
                'startedAt': '0001-01-01T00:00:00Z',
                'completedAt': '2026-11-29T14:00:00Z',
            },
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'SUCCESS',
                'startedAt': '2026-11-29T14:05:00Z',
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 1 passed, 0 failed, 0 pending, 0 skipped', report)

    def test_a_same_second_tie_keeps_the_later_job(self):
        data = collected()
        data['pull']['statusCheckRollup'] = [
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'SUCCESS',
                'startedAt': '2026-11-29T14:05:00Z',
                'detailsUrl': 'https://github.com/owner/repository/actions/runs/20/job/2002',
            },
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'CANCELLED',
                'startedAt': '2026-11-29T14:05:00Z',
                'detailsUrl': 'https://github.com/owner/repository/actions/runs/10/job/1001',
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 1 passed, 0 failed, 0 pending, 0 skipped', report)

    def test_a_late_cancellation_does_not_hide_the_newer_job(self):
        data = collected()
        data['pull']['statusCheckRollup'] = [
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'CANCELLED',
                'startedAt': '0001-01-01T00:00:00Z',
                'completedAt': '2026-11-29T14:06:00Z',
                'detailsUrl': 'https://github.com/owner/repository/actions/runs/10/job/1001',
            },
            {
                '__typename': 'CheckRun',
                'name': 'lint',
                'workflowName': 'Repository checks',
                'status': 'COMPLETED',
                'conclusion': 'SUCCESS',
                'startedAt': '2026-11-29T14:05:00Z',
                'detailsUrl': 'https://github.com/owner/repository/actions/runs/20/job/2002',
            },
        ]
        report = '\n'.join(summarize(data))
        self.assertIn('checks: 1 passed, 0 failed, 0 pending, 0 skipped', report)

    def test_deleted_accounts_and_empty_bodies_do_not_match_a_reviewer(self):
        data = collected()
        data['reviews'].append(
            {'user': None, 'state': 'APPROVED', 'commit_id': HEAD, 'submitted_at': '2026-11-29T15:00:00Z'}
        )
        data['comments'].append({'user': None, 'updated_at': '2026-11-29T15:00:00Z', 'body': None})
        data['comments'].append(
            {'user': {'login': 'kilo-code-bot[bot]'}, 'updated_at': '2026-11-29T15:00:00Z', 'body': None}
        )
        report = '\n'.join(summarize(data))
        self.assertIn('CodeRabbit: CHANGES_REQUESTED on c67d507, not the head', report)
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, covers the head', report)

    def test_a_dismissed_review_is_not_the_standing_verdict(self):
        data = collected()
        data['reviews'].append(
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'DISMISSED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
            }
        )
        self.assertIn('CodeRabbit: CHANGES_REQUESTED on c67d507, not the head', '\n'.join(summarize(data)))

    def test_a_commented_review_of_the_head_with_a_body_is_the_standing_verdict(self):
        data = collected()
        data['reviews'].append(
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
                'body': '**Actionable comments posted: 1**',
            }
        )
        self.assertIn('CodeRabbit: COMMENTED on f449bb4, the head, 2026-11-29T16:00:00Z', '\n'.join(summarize(data)))

    def test_a_commented_review_of_the_head_without_a_body_is_not_the_standing_verdict(self):
        data = collected()
        data['reviews'].append(
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
                'body': '',
            }
        )
        self.assertIn('CodeRabbit: CHANGES_REQUESTED on c67d507, not the head', '\n'.join(summarize(data)))

    def test_a_decided_review_of_the_head_wins_over_a_newer_commented_review(self):
        data = collected()
        data['reviews'] += [
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'APPROVED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T15:00:00Z',
            },
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
                'body': '**Actionable comments posted: 1**',
            },
        ]
        self.assertIn('CodeRabbit: APPROVED on f449bb4, the head, 2026-11-29T15:00:00Z', '\n'.join(summarize(data)))

    def test_a_commented_review_of_the_head_follows_a_later_verdict_on_another_commit(self):
        data = collected()
        data['reviews'] += [
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'APPROVED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T09:00:00Z',
            },
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'CHANGES_REQUESTED',
                'commit_id': OLD_HEAD,
                'submitted_at': '2026-11-29T12:00:00Z',
            },
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
                'body': '**Actionable comments posted: 1**',
            },
        ]
        self.assertIn('CodeRabbit: COMMENTED on f449bb4, the head, 2026-11-29T16:00:00Z', '\n'.join(summarize(data)))

    def test_a_later_verdict_on_another_commit_wins_over_an_approval_of_the_head(self):
        data = collected()
        data['reviews'] += [
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'APPROVED',
                'commit_id': HEAD,
                'submitted_at': '2026-11-29T09:00:00Z',
            },
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'CHANGES_REQUESTED',
                'commit_id': OLD_HEAD,
                'submitted_at': '2026-11-29T12:00:00Z',
            },
        ]
        self.assertIn(
            'CodeRabbit: CHANGES_REQUESTED on c67d507, not the head, 2026-11-29T12:00:00Z', '\n'.join(summarize(data))
        )

    def test_a_commented_review_of_another_commit_is_not_the_standing_verdict(self):
        data = collected()
        data['reviews'].append(
            {
                'user': {'login': 'coderabbitai[bot]'},
                'state': 'COMMENTED',
                'commit_id': OLD_HEAD,
                'submitted_at': '2026-11-29T16:00:00Z',
                'body': '**Actionable comments posted: 1**',
            }
        )
        self.assertIn('CodeRabbit: CHANGES_REQUESTED on c67d507, not the head', '\n'.join(summarize(data)))

    def test_a_kilo_summary_from_the_push_second_covers_the_head(self):
        data = collected()
        data['comments'][0]['updated_at'] = data['pushed_at']
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, covers the head', '\n'.join(summarize(data)))

    def kilo_status(self, current, older):
        data = collected()
        data['comments'][0]['body'] = (
            f'<!-- kilo-review -->\n\n## Code Review Summary\n\n{current}\n\n'
            '<!-- kilo-review-history -->\n<details>\n'
            '<summary><b>Previous Review Summaries</b> (2 snapshots, latest commit c9a234b)</summary>\n\n'
            f'<!-- kilo-review-history-entry -->\n### Previous review (commit c9a234b)\n\n{older}\n</details>\n'
        )
        return '\n'.join(summarize(data))

    def test_an_unfinished_kilo_review_ignores_older_snapshots(self):
        report = self.kilo_status(
            '**This review did not finish.** Your provider rejected the request.',
            '**Status:** 1 Issue Found | **Recommendation:** Address before merge',
        )
        self.assertIn('Kilo: review did not finish, covers the head', report)
        self.assertNotIn('1 Issue Found', report)

    def test_a_finished_kilo_review_ignores_an_older_unfinished_snapshot(self):
        report = self.kilo_status(
            '**Status:** No Issues Found | **Recommendation:** Merge',
            '**This review did not finish.** Your provider rejected the request.',
        )
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, covers the head', report)

    def test_a_quoted_history_marker_does_not_cut_the_current_summary(self):
        report = self.kilo_status(
            'An issue quotes `<!-- kilo-review-history -->` inline.\n\n**Status:** 1 Issue Found',
            '**Status:** No Issues Found | **Recommendation:** Merge',
        )
        self.assertIn('Kilo: 1 Issue Found, covers the head', report)

    def test_a_quoted_kilo_status_does_not_count(self):
        report = self.kilo_status(
            '**Status:** 1 Issue Found | **Recommendation:** Address before merge\n\n'
            'An issue quotes `**Status:** No Issues Found` and `**This review did not finish.**`.',
            '**Status:** No Issues Found | **Recommendation:** Merge',
        )
        self.assertIn('Kilo: 1 Issue Found | Recommendation: Address before merge, covers the head', report)

    def test_missing_reviewers_and_stale_kilo(self):
        data = collected()
        data['reviews'] = []
        data['comments'][0]['updated_at'] = '2026-11-29T12:00:00Z'
        data['threads'] = []
        report = '\n'.join(summarize(data))
        self.assertIn('CodeRabbit: no verdict', report)
        self.assertIn('Kilo: No Issues Found | Recommendation: Merge, older than the head push', report)
        self.assertIn('threads: 0 unresolved of 0', report)


if __name__ == '__main__':
    unittest.main()
