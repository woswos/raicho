import unittest
from unittest import mock

from automation.repository import pr_wait_coderabbit
from automation.repository.pr_status import REPOSITORY

SINCE = '2026-11-30T10:00:00Z'
HEAD = 'f449bb407ea88c1c203855e6fe6bbf4597e092d0'
OTHER = 'c67d50700000000000000000000000000000000a'
CODERABBIT = 'coderabbitai[bot]'


def review(identifier, state, submitted_at, author=CODERABBIT, commit=HEAD, body=''):
    return {
        'id': identifier,
        'state': state,
        'submitted_at': submitted_at,
        'commit_id': commit,
        'user': {'login': author},
        'body': body,
    }


def comment(identifier, body, created_at, updated_at=None):
    return {
        'id': identifier,
        'body': body,
        'created_at': created_at,
        'updated_at': updated_at or created_at,
        'user': {'login': CODERABBIT},
    }


def reviews_on_the_second_listing(reviews, reply):
    # CodeRabbit submits its review between the wait's first and second listing of reviews.
    endpoints = []

    def pages(endpoint):
        endpoints.append(endpoint)
        if endpoint.endswith('/reviews'):
            return reviews if endpoints.count(endpoint) > 1 else []
        return [reply]

    return pages


class Timeline:
    def __init__(self, *snapshots):
        self.snapshots = snapshots
        self.sleeps = []
        self.endpoints = []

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


class CodeRabbitTests(unittest.TestCase):
    def wait(self, timeline, **bounds):
        with mock.patch.object(pr_wait_coderabbit, 'all_pages', timeline.pages):
            return pr_wait_coderabbit.wait_for_coderabbit('33', SINCE, HEAD, sleep=timeline.sleep, **bounds)

    def wait_on(self, pages):
        with mock.patch.object(pr_wait_coderabbit, 'all_pages', pages):
            return pr_wait_coderabbit.wait_for_coderabbit('33', SINCE, HEAD, sleep=lambda seconds: None)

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
                'reviews': [
                    review(
                        13, 'COMMENTED', '2026-11-30T10:07:00Z', commit=OTHER, body='**Actionable comments posted: 1**'
                    )
                ],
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

    def test_the_latest_review_by_submission_time_is_the_verdict(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(12, 'APPROVED', '2026-11-30T10:06:00Z'),
                    review(11, 'CHANGES_REQUESTED', '2026-11-30T10:05:00Z'),
                ]
            }
        )
        self.assertEqual(self.wait(timeline), 'verdict: 12 APPROVED')

    def test_a_decided_review_before_the_request_does_not_win(self):
        timeline = Timeline(
            {
                'reviews': [
                    review(9, 'APPROVED', '2026-11-30T09:00:00Z'),
                    review(13, 'COMMENTED', '2026-11-30T10:07:00Z', body='<!-- coderabbit-ai-generated:v1 -->'),
                ]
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
        approval = review(12, 'APPROVED', '2026-11-30T10:05:00Z')
        pages = reviews_on_the_second_listing(
            [approval], comment(21, 'Full review finished', SINCE, '2026-11-30T10:06:00Z')
        )
        self.assertEqual(self.wait_on(pages), 'verdict: 12 APPROVED')

    def test_a_decided_review_wins_over_a_later_reply_after_the_finished_reply(self):
        later = [review(12, 'APPROVED', '2026-11-30T10:05:00Z'), review(14, 'COMMENTED', '2026-11-30T10:07:00Z')]
        pages = reviews_on_the_second_listing(later, comment(21, 'Full review finished', SINCE, '2026-11-30T10:06:00Z'))
        self.assertEqual(self.wait_on(pages), 'verdict: 12 APPROVED')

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
        approval = review(12, 'APPROVED', '2026-11-30T10:05:00Z')
        pages = reviews_on_the_second_listing(
            [approval], comment(32, 'You hit the Rate Limit. Retry in 20 minutes.', SINCE)
        )
        self.assertEqual(self.wait_on(pages), 'verdict: 12 APPROVED')

    def test_a_commented_review_submitted_during_a_poll_wins_over_a_rate_limit_reply(self):
        findings = review(14, 'COMMENTED', '2026-11-30T10:05:00Z', body='**Actionable comments posted: 1**')
        pages = reviews_on_the_second_listing(
            [findings], comment(32, 'You hit the Rate Limit. Retry in 20 minutes.', SINCE)
        )
        self.assertEqual(self.wait_on(pages), 'verdict: 14 COMMENTED')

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


if __name__ == '__main__':
    unittest.main()
