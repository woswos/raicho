"""Print a pull request's merge readiness from read-only gh queries.

It runs on the host, because the tooling image has no gh login. Every call is
a GET or a GraphQL query, so it needs no approval.
"""

import json
import re
import subprocess
import sys
from urllib.parse import quote

from automation.paths import REPOSITORY_ROOT
from automation.repository.pr_status_summary import summarize

REPOSITORY = 'repos/{owner}/{repo}'
FIELDS = 'number,state,isDraft,headRefName,headRefOid,baseRefName,mergeStateStatus,reviewDecision,statusCheckRollup'
THREADS_QUERY = """query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $endCursor) {
        nodes { id isResolved path line comments(first: 1) { nodes { author { login } url } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}"""


def gh(*arguments):
    try:
        result = subprocess.run(
            ['gh', *arguments], cwd=REPOSITORY_ROOT, capture_output=True, text=True, timeout=60, check=False
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'gh {arguments[0]} {arguments[1]} timed out after 60 seconds') from None
    if result.returncode != 0:
        raise RuntimeError(f'gh {arguments[0]} {arguments[1]} failed: {result.stderr.strip()}')
    return json.loads(result.stdout)


def all_pages(endpoint):
    return [item for page in gh('api', endpoint, '--paginate', '--slurp') for item in page]


def pushed_at(branch, head):
    activity = gh('api', f'{REPOSITORY}/activity?ref=refs/heads/{quote(branch, safe="")}&per_page=100')
    return next((event['timestamp'] for event in activity if event.get('after') == head), None)


def collect(number):
    pull = gh('pr', 'view', number, '--json', FIELDS)
    head = pull['headRefOid']
    thread_pages = gh(
        'api',
        'graphql',
        '--paginate',
        '--slurp',
        '-f',
        f'query={THREADS_QUERY}',
        '-F',
        'owner={owner}',
        '-F',
        'name={repo}',
        '-F',
        f'number={number}',
    )
    pushed = pushed_at(pull['headRefName'], head)
    return {
        'pull': pull,
        'comparison': gh('api', f'{REPOSITORY}/compare/{quote(pull["baseRefName"], safe="")}...{head}'),
        'threads': [
            thread
            for page in thread_pages
            for thread in page['data']['repository']['pullRequest']['reviewThreads']['nodes']
        ],
        'reviews': all_pages(f'{REPOSITORY}/pulls/{number}/reviews'),
        'comments': all_pages(f'{REPOSITORY}/issues/{number}/comments'),
        'pushed_at': pushed,
    }


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r'[1-9][0-9]*', sys.argv[1]):
        print('FAIL: expected one pull request number, as in make pr-status PR=33', file=sys.stderr)
        return 1
    try:
        print('\n'.join(summarize(collect(sys.argv[1]))))
    except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
