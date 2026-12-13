"""Wait for a CodeRabbit verdict on a pull request head from read-only gh queries."""

import re
import time

from automation.repository.pr_status import REPOSITORY, all_pages
from automation.repository.pr_status_summary import CODERABBIT, is_commented_review, login

VERDICTS = ('APPROVED', 'CHANGES_REQUESTED')


def authored(author, items):
    return [item for item in items if login(item) == author]


def poll(check, polls, interval, sleep):
    for attempt in range(polls):
        if attempt:
            sleep(interval)
        result = check()
        if result:
            return result
    return None


def coderabbit_reviews(number, since, head):
    reviews = authored(CODERABBIT, all_pages(f'{REPOSITORY}/pulls/{number}/reviews'))
    return [
        review
        for review in reviews
        if review.get('commit_id') == head
        and (review.get('submitted_at') or '') > since
        and review['state'] != 'DISMISSED'
    ]


def decided(reviews):
    return [review for review in reviews if review['state'] in VERDICTS]


def verdicts(reviews):
    return decided(reviews) or [review for review in reviews if is_commented_review(review)]


def review_verdict(number, since, head):
    latest = max(
        verdicts(coderabbit_reviews(number, since, head)), key=lambda review: review['submitted_at'], default=None
    )
    return f'{latest["id"]} {latest["state"]}' if latest else None


def coderabbit_verdict(number, since, head):
    verdict = review_verdict(number, since, head)
    if verdict:
        return verdict
    comments = authored(CODERABBIT, all_pages(f'{REPOSITORY}/issues/{number}/comments'))
    # A reply names no commit, so only one created at or after SINCE counts.
    replies = [comment['body'] or '' for comment in comments if comment['created_at'] >= since]
    finished = any('Full review finished' in reply for reply in replies)
    limited = any(re.search('rate limit', reply, re.IGNORECASE) for reply in replies)
    if not finished and not limited:
        return None
    # CodeRabbit can submit its review between the two listings, so read the reviews again.
    return review_verdict(number, since, head) or ('finished without a review' if finished else 'rate limited')


def wait_for_coderabbit(number, since, head, polls=60, interval=60, sleep=time.sleep):
    verdict = poll(lambda: coderabbit_verdict(number, since, head), polls, interval, sleep)
    return f'verdict: {verdict or "none"}'
