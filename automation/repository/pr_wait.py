"""Command line for the pull request waits, which run read-only gh queries.

It runs on the host, because the tooling image has no gh login. Every call is
a GET, so it needs no approval.
"""

import re
import sys
from datetime import datetime

from automation.repository.pr_wait_ci import wait_for_ci
from automation.repository.pr_wait_coderabbit import wait_for_coderabbit

TIME_FORMAT = '%Y-%m-%dT%H:%M:%SZ'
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
}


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
    if command == 'ci' and len(values) in (1, 2) and re.fullmatch(COMMIT, values[0]):
        if len(values) == 2 and not is_utc_time(values[1]):
            return None
        return lambda: wait_for_ci(number, *values)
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
