import unittest
from unittest import mock

from automation.repository import pr_wait
from automation.repository.pr_status import REPOSITORY

SINCE = '2026-11-30T10:00:00Z'
HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OTHER = 'c67d50700000000000000000000000000000000a'
PUSHED = '2026-11-30T09:00:00Z'
CODERABBIT = 'coderabbitai[bot]'
KILO = 'kilo-code-bot[bot]'
CHECK_RUNS = f'{REPOSITORY}/commits/{HEAD}/check-runs?per_page=100'


def review(identifier, state, submitted_at, author=CODERABBIT, commit=HEAD, body=None):
    fields = {
        'id': identifier,
        'state': state,
        'submitted_at': submitted_at,
        'commit_id': commit,
        'user': {'login': author},
    }
    if body is not None:
        fields['body'] = body
    return fields


def check_run(status, slug='kilo-code-bot', name='Kilo Code Review', head=HEAD, started='2026-11-30T09:15:00Z'):
    return {'name': name, 'status': status, 'head_sha': head, 'started_at': started, 'app': {'slug': slug}}


def comment(identifier, body, created_at, updated_at=None, author=CODERABBIT):
    return {
        'id': identifier,
        'body': body,
        'created_at': created_at,
        'updated_at': updated_at or created_at,
        'user': {'login': author},
    }


class Timeline:
    def __init__(self, *snapshots):
        self.snapshots = snapshots
        self.sleeps = []
        self.endpoints = []
        self.calls = []

    def snapshot(self):
        return self.snapshots[min(len(self.sleeps), len(self.snapshots) - 1)]

    def sleep(self, seconds):
        self.sleeps.append(seconds)

    def pages(self, endpoint):
        self.endpoints.append(endpoint)
        if endpoint == f'{REPOSITORY}/pulls/33/reviews':
            return self.snapshot().get('reviews', [])
        if endpoint == f'{REPOSITORY}/issues/33/comments':
            return self.snapshot().get('comments', [])
        raise AssertionError(f'unexpected endpoint {endpoint}')

    def gh(self, *arguments):
        self.calls.append(arguments)
        if arguments == ('api', CHECK_RUNS, '--paginate', '--slurp'):
            check_runs = self.snapshot().get('check_runs', [])
            return [{'check_runs': check_runs[:1]}, {'check_runs': check_runs[1:]}]
        raise AssertionError(f'unexpected gh call {arguments}')


class CodeRabbitTests(unittest.TestCase):
    def wait(self, timeline, **bounds):
        with mock.patch.object(pr_wait, 'all_pages', timeline.pages), mock.patch.object(pr_wait, 'gh', timeline.gh):
            return pr_wait.wait_for_coderabbit('33', SINCE, HEAD, sleep=timeline.sleep, **bounds)

    def test_a_decided_review_ends_the_wait_at_once(self):
        timeline = Timeline({'reviews': [review(11, 'APPROVED', '2026-11-30T10:05:00Z')]})
        self.assertEqual(self.wait(timeline), 'verdict: 11 APPROVED')
        self.assertEqual(timeline.sleeps, [])

    def test_a_decided_review_of_another_commit_does_not_end_the_wait(self):
        stale = review(11, 'APPROVED', '2026-11-30T10:05:00Z', commit=OTHER)
        timeline = Timeline({'reviews': [stale]})
        self.assertEqual(self.wait(timeline, polls=3, interval=5), 'verdict: none')
        self.assertEqual(timeline.sleeps, [5, 5])

    def test_the_same_review_of_the_head_ends_the_wait(self):
        stale = review(11, 'APPROVED', '2026-11-30T10:05:00Z', commit=OTHER)
        timeline = Timeline({'reviews': [stale]}, {'reviews': [stale, review(12, 'APPROVED', '2026-11-30T10:06:00Z')]})
        self.assertEqual(self.wait(timeline), 'verdict: 12 APPROVED')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_finished_reply_ignores_a_review_of_another_commit(self):
        timeline = Timeline(
            {
                'reviews': [review(13, 'COMMENTED', '2026-11-30T10:07:00Z', commit=OTHER)],
                'comments': [comment(31, 'Full review finished.', SINCE, '2026-11-30T10:08:00Z')],
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: finished without a review')

    def test_older_commented_and_foreign_reviews_do_not_end_the_wait(self):
        ignored = [
            review(1, 'CHANGES_REQUESTED', '2026-11-30T09:59:59Z'),
            review(2, 'APPROVED', SINCE),
            review(3, 'COMMENTED', '2026-11-30T10:01:00Z'),
            review(4, 'APPROVED', '2026-11-30T10:01:00Z', author='someone'),
            review(5, 'DISMISSED', '2026-11-30T10:02:00Z'),
            {'id': 6, 'state': 'APPROVED', 'submitted_at': '2026-11-30T10:03:00Z', 'user': None},
        ]
        timeline = Timeline(
            {'reviews': ignored},
            {'reviews': ignored + [review(12, 'CHANGES_REQUESTED', '2026-11-30T10:09:00Z')]},
        )
        self.assertEqual(self.wait(timeline), 'verdict: 12 CHANGES_REQUESTED')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_commented_review_with_a_body_ends_the_wait(self):
        reply = review(3, 'COMMENTED', '2026-11-30T10:01:00Z', body='')
        findings = review(
            14,
            'COMMENTED',
            '2026-11-30T10:05:00Z',
            body='<!-- coderabbit-ai-generated:v1 -->\n\n**Actionable comments posted: 1**',
        )
        timeline = Timeline({'reviews': [reply]}, {'reviews': [reply, findings]})
        self.assertEqual(self.wait(timeline, polls=3, interval=5), 'verdict: 14 COMMENTED')
        self.assertEqual(timeline.sleeps, [5])

    def test_the_latest_decided_review_is_the_verdict(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(11, 'CHANGES_REQUESTED', '2026-11-30T10:05:00Z'),
                    review(12, 'APPROVED', '2026-11-30T10:06:00Z'),
                ]
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: 12 APPROVED')

    def test_a_finished_review_takes_the_latest_review_since_the_request(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(9, 'APPROVED', '2026-11-30T09:00:00Z'),
                    review(13, 'COMMENTED', '2026-11-30T10:07:00Z', body='<!-- coderabbit-ai-generated:v1 -->'),
                ],
                'comments': [comment(31, '<!-- x -->\nFull review finished.', SINCE, '2026-11-30T10:08:00Z')],
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: 13 COMMENTED')

    def test_a_thread_reply_is_not_the_finished_verdict(self):
        timeline = Timeline(
            {
                'reviews': [review(3, 'COMMENTED', '2026-11-30T10:07:00Z', body='')],
                'comments': [comment(31, 'Full review finished.', SINCE, '2026-11-30T10:08:00Z')],
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: finished without a review')

    def test_a_review_submitted_during_a_poll_is_read_after_the_finished_reply(self):
        endpoints = []

        def pages(endpoint):
            endpoints.append(endpoint)
            if endpoint.endswith('/reviews'):
                return [review(12, 'APPROVED', '2026-11-30T10:05:00Z')] if endpoints.count(endpoint) > 1 else []
            return [comment(21, 'Full review finished', SINCE, '2026-11-30T10:06:00Z')]

        with mock.patch.object(pr_wait, 'all_pages', pages):
            verdict = pr_wait.wait_for_coderabbit('33', SINCE, HEAD, sleep=lambda seconds: None)
        self.assertEqual(verdict, 'verdict: 12 APPROVED')

    def test_a_decided_review_wins_over_a_later_reply_after_the_finished_reply(self):
        endpoints = []

        def pages(endpoint):
            endpoints.append(endpoint)
            if endpoint.endswith('/reviews'):
                later = [
                    review(12, 'APPROVED', '2026-11-30T10:05:00Z'),
                    review(14, 'COMMENTED', '2026-11-30T10:07:00Z'),
                ]
                return later if endpoints.count(endpoint) > 1 else []
            return [comment(21, 'Full review finished', SINCE, '2026-11-30T10:06:00Z')]

        with mock.patch.object(pr_wait, 'all_pages', pages):
            verdict = pr_wait.wait_for_coderabbit('33', SINCE, HEAD, sleep=lambda seconds: None)
        self.assertEqual(verdict, 'verdict: 12 APPROVED')

    def test_a_dismissed_review_is_not_the_finished_verdict(self):
        timeline = Timeline(
            {
                'reviews': [review(13, 'DISMISSED', '2026-11-30T10:05:00Z')],
                'comments': [comment(21, 'Full review finished', SINCE, '2026-11-30T10:06:00Z')],
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: finished without a review')

    def test_a_finished_review_without_a_review_says_so(self):
        timeline = Timeline({'comments': [comment(31, 'Full review finished.', SINCE, '2026-11-30T10:08:00Z')]})
        self.assertEqual(self.wait(timeline), 'verdict: finished without a review')

    def test_a_reply_to_an_earlier_request_does_not_end_the_wait(self):
        earlier = [
            comment(30, 'Full review finished.', '2026-11-30T09:59:59Z', '2026-11-30T10:06:00Z'),
            comment(31, 'Rate limit exceeded.', '2026-11-30T09:59:59Z', '2026-11-30T10:06:00Z'),
        ]
        self.assertEqual(self.wait(Timeline({'comments': earlier}), polls=2, interval=5), 'verdict: none')

    def test_an_older_finished_reply_does_not_end_the_wait(self):
        timeline = Timeline({'comments': [comment(30, 'Full review finished.', '2026-11-29T08:00:00Z')]})
        self.assertEqual(self.wait(timeline, polls=2, interval=5), 'verdict: none')

    def test_a_rate_limit_reply_ends_the_wait(self):
        timeline = Timeline(
            {'comments': [comment(29, 'Rate limit exceeded', '2026-11-30T09:59:00Z', '2026-11-30T10:01:00Z')]},
            {'comments': [comment(32, 'You hit the Rate Limit. Retry in 20 minutes.', SINCE)]},
        )
        self.assertEqual(self.wait(timeline), 'verdict: rate limited')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_review_submitted_during_a_poll_wins_over_a_rate_limit_reply(self):
        endpoints = []

        def pages(endpoint):
            endpoints.append(endpoint)
            if endpoint.endswith('/reviews'):
                return [review(12, 'APPROVED', '2026-11-30T10:05:00Z')] if endpoints.count(endpoint) > 1 else []
            return [comment(32, 'You hit the Rate Limit. Retry in 20 minutes.', SINCE)]

        with mock.patch.object(pr_wait, 'all_pages', pages):
            verdict = pr_wait.wait_for_coderabbit('33', SINCE, HEAD, sleep=lambda seconds: None)
        self.assertEqual(verdict, 'verdict: 12 APPROVED')

    def test_a_commented_review_submitted_during_a_poll_wins_over_a_rate_limit_reply(self):
        endpoints = []
        findings = review(14, 'COMMENTED', '2026-11-30T10:05:00Z', body='**Actionable comments posted: 1**')

        def pages(endpoint):
            endpoints.append(endpoint)
            if endpoint.endswith('/reviews'):
                return [findings] if endpoints.count(endpoint) > 1 else []
            return [comment(32, 'You hit the Rate Limit. Retry in 20 minutes.', SINCE)]

        with mock.patch.object(pr_wait, 'all_pages', pages):
            verdict = pr_wait.wait_for_coderabbit('33', SINCE, HEAD, sleep=lambda seconds: None)
        self.assertEqual(verdict, 'verdict: 14 COMMENTED')

    def test_a_decided_review_wins_over_a_later_commented_review_with_a_body(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(11, 'CHANGES_REQUESTED', '2026-11-30T10:05:00Z'),
                    review(14, 'COMMENTED', '2026-11-30T10:06:00Z', body='**Actionable comments posted: 1**'),
                ]
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: 11 CHANGES_REQUESTED')

    def test_a_decided_review_wins_over_finished_and_rate_limit_replies(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(11, 'CHANGES_REQUESTED', '2026-11-30T10:05:00Z'),
                    review(14, 'COMMENTED', '2026-11-30T10:06:00Z'),
                ],
                'comments': [
                    comment(31, 'Full review finished.', SINCE, '2026-11-30T10:08:00Z'),
                    comment(32, 'rate limit', '2026-11-30T10:09:00Z'),
                ],
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: 11 CHANGES_REQUESTED')

    def test_a_finished_reply_wins_over_a_rate_limit_reply(self):
        timeline = Timeline(
            {
                'comments': [
                    comment(31, 'Full review finished.', SINCE, '2026-11-30T10:08:00Z'),
                    comment(32, 'rate limit', '2026-11-30T10:09:00Z'),
                ]
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: finished without a review')

    def test_no_verdict_after_sixty_polls_a_minute_apart(self):
        timeline = Timeline({})
        self.assertEqual(self.wait(timeline), 'verdict: none')
        self.assertEqual(timeline.sleeps, [60] * 59)
        self.assertEqual(timeline.endpoints.count(f'{REPOSITORY}/pulls/33/reviews'), 60)

    def test_the_bounds_are_parameters(self):
        timeline = Timeline({})
        self.assertEqual(self.wait(timeline, polls=3, interval=5), 'verdict: none')
        self.assertEqual(timeline.sleeps, [5, 5])


class KiloTests(unittest.TestCase):
    def wait(self, timeline, **bounds):
        with mock.patch.object(pr_wait, 'all_pages', timeline.pages), mock.patch.object(pr_wait, 'gh', timeline.gh):
            return pr_wait.wait_for_kilo('33', HEAD, sleep=timeline.sleep, **bounds)

    def test_returns_the_summary_once_the_check_on_the_head_is_completed(self):
        summaries = [
            comment(20, '<!-- kilo-review -->\nolder', '2026-11-29T09:00:00Z', '2026-11-30T09:10:00Z', author=KILO),
            comment(21, '<!-- kilo-review -->\n**Status:** No Issues Found', PUSHED, '2026-11-30T09:20:00Z', KILO),
            comment(22, 'inline reply', '2026-11-30T09:30:00Z', author=KILO),
            comment(23, '<!-- kilo-review -->\nfake', '2026-11-30T09:30:00Z'),
        ]
        other = check_run('completed', slug='coderabbitai', name='CodeRabbit')
        timeline = Timeline({'comments': summaries, 'check_runs': [other, check_run('completed')]})
        self.assertEqual(self.wait(timeline), 'kilo: 21')
        self.assertEqual(timeline.calls, [('api', CHECK_RUNS, '--paginate', '--slurp')])
        self.assertEqual(timeline.sleeps, [])

    def test_a_summary_older_than_the_check_on_the_head_is_not_returned(self):
        older = comment(20, '<!-- kilo-review -->\nolder', '2026-11-29T09:00:00Z', '2026-11-30T09:14:59Z', author=KILO)
        timeline = Timeline({'comments': [older], 'check_runs': [check_run('completed')]})
        self.assertEqual(self.wait(timeline, polls=2, interval=5), 'kilo: none')

    def test_a_summary_updated_after_the_push_waits_for_the_check_on_the_head(self):
        stale = comment(21, '<!-- kilo-review -->\nReviewed at `c67d507`', PUSHED, '2026-11-30T09:20:00Z', KILO)
        pending = [
            check_run('in_progress'),
            check_run('completed', slug='coderabbitai', name='CodeRabbit'),
            check_run('completed', head=OTHER),
        ]
        timeline = Timeline(
            {'comments': [stale], 'check_runs': pending},
            {'comments': [stale], 'check_runs': [check_run('completed')]},
        )
        self.assertEqual(self.wait(timeline), 'kilo: 21')
        self.assertEqual(timeline.sleeps, [60])
        self.assertEqual(timeline.endpoints, [f'{REPOSITORY}/issues/33/comments'])

    def test_a_rerun_in_progress_waits_for_its_own_summary(self):
        failed = comment(21, '<!-- kilo-review -->\nThis review did not finish.', PUSHED, '2026-11-30T09:20:00Z', KILO)
        rerun = check_run('in_progress', started='2026-11-30T10:00:00Z')
        finished = comment(
            21, '<!-- kilo-review -->\n**Status:** No Issues Found', PUSHED, '2026-11-30T10:05:00Z', KILO
        )
        timeline = Timeline(
            {'comments': [failed], 'check_runs': [check_run('completed'), rerun]},
            {
                'comments': [finished],
                'check_runs': [check_run('completed'), check_run('completed', started=rerun['started_at'])],
            },
        )
        self.assertEqual(self.wait(timeline), 'kilo: 21')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_queued_rerun_without_a_start_time_keeps_the_wait_going(self):
        failed = comment(21, '<!-- kilo-review -->\nThis review did not finish.', PUSHED, '2026-11-30T09:20:00Z', KILO)
        queued = check_run('queued', started=None)
        timeline = Timeline({'comments': [failed], 'check_runs': [check_run('completed'), queued]})
        self.assertEqual(self.wait(timeline, polls=2, interval=5), 'kilo: none')

    def test_an_after_time_waits_for_the_rerun_to_start(self):
        failed = comment(21, '<!-- kilo-review -->\nThis review did not finish.', PUSHED, '2026-11-30T09:20:00Z', KILO)
        finished = comment(
            21, '<!-- kilo-review -->\n**Status:** No Issues Found', PUSHED, '2026-11-30T10:05:00Z', KILO
        )
        rerun = check_run('completed', started='2026-11-30T10:00:00Z')
        timeline = Timeline(
            {'comments': [failed], 'check_runs': [check_run('completed')]},
            {'comments': [finished], 'check_runs': [check_run('completed'), rerun]},
        )
        self.assertEqual(self.wait(timeline, after='2026-11-30T09:20:00Z'), 'kilo: 21')
        self.assertEqual(timeline.sleeps, [60])

    def test_a_completed_run_without_a_start_time_is_ignored(self):
        summary = comment(21, '<!-- kilo-review -->\n**Status:** No Issues Found', PUSHED, '2026-11-30T09:20:00Z', KILO)
        cancelled = check_run('completed', started=None)
        timeline = Timeline({'comments': [summary], 'check_runs': [check_run('completed'), cancelled]})
        self.assertEqual(self.wait(timeline), 'kilo: 21')

    def test_no_summary_after_thirty_polls_a_minute_apart(self):
        timeline = Timeline({'check_runs': [check_run('completed')]})
        self.assertEqual(self.wait(timeline), 'kilo: none')
        self.assertEqual(timeline.sleeps, [60] * 29)
        self.assertEqual(len(timeline.calls), 30)
        self.assertEqual(len(timeline.endpoints), 30)

    def test_the_bounds_are_parameters(self):
        timeline = Timeline({})
        self.assertEqual(self.wait(timeline, polls=2, interval=1), 'kilo: none')
        self.assertEqual(timeline.sleeps, [1])
        self.assertEqual(timeline.endpoints, [])


if __name__ == '__main__':
    unittest.main()
