"""Wait for a CodeRabbit verdict, a Kilo summary, or CI on a pull request from read-only gh queries.

It runs on the host, because the tooling image has no gh login. Every call is
a GET, so it needs no approval.
"""

import re
import sys
import time
from datetime import datetime

from automation.repository.pr_status import REPOSITORY, all_pages, gh
from automation.repository.pr_status_summary import CODERABBIT, kilo_summaries, login
from automation.repository.pr_wait_ci import wait_for_ci

VERDICTS = ('APPROVED', 'CHANGES_REQUESTED')
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
KILO_APP = 'kilo-code-bot'
COMMIT = r'[0-9a-f]{40}'
USAGES = {
    'coderabbit': (
        'a pull request number, a UTC time, and a full 40-character commit,'
        ' as in make pr-wait-coderabbit PR=33 SINCE=2026-11-30T10:00:00Z HEAD_SHA=<commit>'
    ),
    'ci': (
        'a pull request number, a full 40-character commit, and optionally a UTC time,'
        ' as in make pr-wait-ci PR=33 HEAD_SHA=<commit> AFTER=2026-11-30T10:00:00Z'
    ),
    'kilo': (
        'a pull request number, a full 40-character commit, and optionally a UTC time,'
        ' as in make pr-wait-kilo PR=33 HEAD_SHA=<commit> AFTER=2026-11-30T10:00:00Z'
    ),
}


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


def commented(reviews):
    # CodeRabbit's thread replies are COMMENTED reviews without a body, and its own COMMENTED reviews carry one.
    return [review for review in reviews if review['state'] == 'COMMENTED' and review.get('body')]


# shortcut: a clean automatic review that submits no review is not seen, so the wait runs to its bound,
# read CodeRabbit's check run or summary comment once that bound costs a round.
def coderabbit_verdict(number, since, head):
    reviews = coderabbit_reviews(number, since, head)
    verdicts = decided(reviews) or commented(reviews)
    if verdicts:
        return f'{verdicts[-1]["id"]} {verdicts[-1]["state"]}'
    comments = authored(CODERABBIT, all_pages(f'{REPOSITORY}/issues/{number}/comments'))
    # A reply names no commit. One created at or after the request answers that request, and an earlier one does not.
    replies = [comment['body'] or '' for comment in comments if comment['created_at'] >= since]
    finished = any('Full review finished' in reply for reply in replies)
    limited = any(re.search('rate limit', reply, re.IGNORECASE) for reply in replies)
    if not finished and not limited:
        return None
    # CodeRabbit can submit its review between the two listings, so read the reviews again.
    reviews = coderabbit_reviews(number, since, head)
    latest = (decided(reviews) or commented(reviews) or (reviews if finished else []))[-1:]
    if latest:
        return f'{latest[0]["id"]} {latest[0]["state"]}'
    return 'finished without a review' if finished else 'rate limited'


def wait_for_coderabbit(number, since, head, polls=60, interval=60, sleep=time.sleep):
    verdict = poll(lambda: coderabbit_verdict(number, since, head), polls, interval, sleep)
    return f'verdict: {verdict or "none"}'


def kilo_check_start(head):
    pages = gh('api', f'{REPOSITORY}/commits/{head}/check-runs?per_page=100', '--paginate', '--slurp')
    runs = [
        check_run
        for page in pages
        for check_run in page['check_runs']
        if (check_run.get('app') or {}).get('slug') == KILO_APP and check_run.get('head_sha') == head
    ]
    # A rerun starts a new check run, which may be queued without a start time,
    # so any open run means a review is running.
    if any(check_run.get('status') != 'completed' for check_run in runs):
        return None
    return max((check_run['started_at'] for check_run in runs if check_run.get('started_at')), default=None)


def kilo_summary(number, head, after=None):
    started = kilo_check_start(head)
    if started is None:
        return None
    # The summary is one comment that Kilo edits, so only an edit since the check on the head began covers the head.
    comments = kilo_summaries(all_pages(f'{REPOSITORY}/issues/{number}/comments'))
    summaries = [
        comment
        for comment in comments
        if comment['updated_at'] >= started and (after is None or comment['updated_at'] > after)
    ]
    return str(max(summaries, key=lambda comment: comment['updated_at'])['id']) if summaries else None


def wait_for_kilo(number, head, after=None, polls=30, interval=60, sleep=time.sleep):
    summary = poll(lambda: kilo_summary(number, head, after), polls, interval, sleep)
    return f'kilo: {summary or "none"}'


def is_utc_time(text):
    try:
        datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        return False
    return bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', text))


def waiter(arguments):
    if len(arguments) < 3 or not re.fullmatch(r'[1-9][0-9]*', arguments[1]):
        return None
    command, number, *values = arguments
    if command == 'coderabbit' and len(values) == 2 and is_utc_time(values[0]) and re.fullmatch(COMMIT, values[1]):
        return lambda: wait_for_coderabbit(number, *values)
    if command in ('kilo', 'ci') and len(values) in (1, 2) and re.fullmatch(COMMIT, values[0]):
        if len(values) == 2 and not is_utc_time(values[1]):
            return None
        wait = wait_for_kilo if command == 'kilo' else wait_for_ci
        return lambda: wait(number, *values)
    return None


def main():
    arguments = sys.argv[1:]
    wait = waiter(arguments)
    if wait is None:
        usages = [USAGES[arguments[0]]] if arguments and arguments[0] in USAGES else USAGES.values()
        print(f'FAIL: expected {" or ".join(usages)}', file=sys.stderr)
        return 1
    try:
        print(wait())
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
