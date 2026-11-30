"""Wait for a CodeRabbit verdict or a Kilo summary on a pull request from read-only gh queries.

It runs on the host, because the tooling image has no gh login. Every call is
a GET, so it needs no approval.
"""

import re
import sys
import time
from datetime import datetime
from urllib.parse import quote

from automation.repository.pr_status import REPOSITORY, all_pages, gh

CODERABBIT = 'coderabbitai[bot]'
KILO = 'kilo-code-bot[bot]'
KILO_MARKER = '<!-- kilo-review -->'
TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
USAGES = {
    'coderabbit': 'a pull request number and a UTC time, as in make pr-wait-coderabbit PR=33 SINCE=2026-11-30T10:00:00Z',
    'kilo': 'a pull request number and a full 40-character commit, as in make pr-wait-kilo PR=33 HEAD_SHA=<commit>',
}


def authored(author, items):
    return [item for item in items if item['user']['login'] == author]


def poll(check, polls, interval, sleep):
    for attempt in range(polls):
        if attempt:
            sleep(interval)
        result = check()
        if result:
            return result
    return None


def coderabbit_reviews(number, since):
    reviews = authored(CODERABBIT, all_pages(f'{REPOSITORY}/pulls/{number}/reviews'))
    return [review for review in reviews if (review.get('submitted_at') or '') > since]


def coderabbit_verdict(number, since):
    decided = [review for review in coderabbit_reviews(number, since) if review['state'] != 'COMMENTED']
    if decided:
        return f'{decided[-1]["id"]} {decided[-1]["state"]}'
    comments = authored(CODERABBIT, all_pages(f'{REPOSITORY}/issues/{number}/comments'))
    if any(comment['updated_at'] > since and 'Full review finished' in (comment['body'] or '') for comment in comments):
        reviews = coderabbit_reviews(number, since)
        return f'{reviews[-1]["id"]} {reviews[-1]["state"]}' if reviews else 'finished without a review'
    if any(
        comment['created_at'] >= since and re.search('rate limit', comment['body'] or '', re.IGNORECASE)
        for comment in comments
    ):
        return 'rate limited'
    return None


def wait_for_coderabbit(number, since, polls=60, interval=60, sleep=time.sleep):
    verdict = poll(lambda: coderabbit_verdict(number, since), polls, interval, sleep)
    return f'verdict: {verdict or "none"}'


def kilo_summary(number, pushed):
    summaries = [
        comment
        for comment in authored(KILO, all_pages(f'{REPOSITORY}/issues/{number}/comments'))
        if (comment['body'] or '').startswith(KILO_MARKER) and comment['updated_at'] >= pushed
    ]
    return str(summaries[-1]['id']) if summaries else None


def wait_for_kilo(number, head, polls=30, interval=60, sleep=time.sleep):
    branch = quote(gh('pr', 'view', number, '--json', 'headRefName')['headRefName'], safe='')
    activity = gh('api', f'{REPOSITORY}/activity?ref=refs/heads/{branch}&per_page=100')
    pushed = next((event['timestamp'] for event in activity if event.get('after') == head), None)
    if pushed is None:
        return f'kilo: no push of {head} found'
    summary = poll(lambda: kilo_summary(number, pushed), polls, interval, sleep)
    return f'kilo: {summary or "none"}'


def is_utc_time(text):
    try:
        datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        return False
    return bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', text))


def waiter(arguments):
    if len(arguments) != 3 or not re.fullmatch(r'[1-9][0-9]*', arguments[1]):
        return None
    command, number, value = arguments
    if command == 'coderabbit' and is_utc_time(value):
        return lambda: wait_for_coderabbit(number, value)
    if command == 'kilo' and re.fullmatch(r'[0-9a-f]{40}', value):
        return lambda: wait_for_kilo(number, value)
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
