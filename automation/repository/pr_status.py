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

REPOSITORY = 'repos/{owner}/{repo}'
CODERABBIT = 'coderabbitai[bot]'
KILO = 'kilo-code-bot[bot]'
FIELDS = 'number,state,isDraft,headRefName,headRefOid,baseRefName,mergeStateStatus,reviewDecision,statusCheckRollup'
THREADS_QUERY = """query($owner: String!, $name: String!, $number: Int!, $endCursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: 100, after: $endCursor) {
        nodes { isResolved path line comments(first: 1) { nodes { author { login } url } } }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}"""
PASSED = {'SUCCESS', 'NEUTRAL'}
SKIPPED = {'SKIPPED'}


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
    branch = quote(pull['headRefName'], safe='')
    activity = gh('api', f'{REPOSITORY}/activity?ref=refs/heads/{branch}&per_page=100')
    return {
        'pull': pull,
        'comparison': gh('api', f'{REPOSITORY}/compare/{pull["baseRefName"]}...{head}'),
        'threads': [
            thread
            for page in thread_pages
            for thread in page['data']['repository']['pullRequest']['reviewThreads']['nodes']
        ],
        'reviews': all_pages(f'{REPOSITORY}/pulls/{number}/reviews'),
        'comments': all_pages(f'{REPOSITORY}/issues/{number}/comments'),
        'pushed_at': next((event['timestamp'] for event in activity if event.get('after') == head), None),
    }


def started(check):
    # A queued rerun has no start time yet and replaces every run before it.
    return check.get('startedAt') or '~'


def latest_checks(rollup):
    latest = {}
    for check in rollup:
        key = (check.get('__typename'), check.get('workflowName'), check.get('name') or check.get('context'))
        if key not in latest or started(check) > started(latest[key]):
            latest[key] = check
    return list(latest.values())


def check_result(check):
    if check.get('__typename') == 'StatusContext':
        state = check.get('state', '')
        name = check.get('context', '')
        if state in {'PENDING', 'EXPECTED'}:
            return 'pending', name
        return ('passed' if state == 'SUCCESS' else 'failed'), name
    name = check.get('name', '')
    if check.get('workflowName'):
        name += f' ({check["workflowName"]})'
    if check.get('status') != 'COMPLETED':
        return 'pending', name
    conclusion = check.get('conclusion', '')
    if conclusion in PASSED:
        return 'passed', name
    return ('skipped' if conclusion in SKIPPED else 'failed'), name


def coderabbit_line(reviews, head):
    verdicts = [
        review for review in reviews if review['user']['login'] == CODERABBIT and review['state'] != 'COMMENTED'
    ]
    if not verdicts:
        return 'CodeRabbit: no verdict'
    latest = max(verdicts, key=lambda review: review['submitted_at'])
    place = 'the head' if latest['commit_id'] == head else 'not the head'
    return f'CodeRabbit: {latest["state"]} on {latest["commit_id"][:7]}, {place}, {latest["submitted_at"]}'


def kilo_line(comments, pushed_at):
    summaries = [
        comment
        for comment in comments
        if comment['user']['login'] == KILO and comment['body'].startswith('<!-- kilo-review -->')
    ]
    if not summaries:
        return 'Kilo: no summary'
    latest = max(summaries, key=lambda comment: comment['updated_at'])
    match = re.search(r'\*\*Status:\*\*\s*([^\n]+)', latest['body'])
    status = match[1].replace('**', '').strip() if match else 'no status line'
    if pushed_at is None:
        coverage = 'head push time unknown'
    else:
        coverage = 'covers the head' if latest['updated_at'] > pushed_at else 'older than the head push'
    return f'Kilo: {status}, {coverage}'


def summarize(data):
    pull = data['pull']
    head = pull['headRefOid']
    draft = ', draft' if pull['isDraft'] else ''
    results = [check_result(check) for check in latest_checks(pull.get('statusCheckRollup') or [])]
    counts = {
        kind: sum(1 for result, _ in results if result == kind) for kind in ('passed', 'failed', 'pending', 'skipped')
    }
    unresolved = [thread for thread in data['threads'] if not thread['isResolved']]
    lines = [
        f'pull request #{pull["number"]}: {pull["state"].lower()}{draft}, head {head[:7]} on {pull["headRefName"]}',
        f'base {pull["baseRefName"]}: {data["comparison"]["ahead_by"]} ahead, {data["comparison"]["behind_by"]} behind',
        f'merge state {pull["mergeStateStatus"]}, review decision {pull["reviewDecision"] or "none"}',
        'checks: ' + ', '.join(f'{count} {kind}' for kind, count in counts.items()),
        *(f'  {result:<8} {name}' for result, name in results),
        f'threads: {len(unresolved)} unresolved of {len(data["threads"])}',
    ]
    for thread in unresolved:
        location = f'{thread["path"]}:{thread["line"]}' if thread.get('line') else thread['path']
        first = thread['comments']['nodes'][0] if thread['comments']['nodes'] else {}
        author = (first.get('author') or {}).get('login', 'unknown')
        lines.append(f'  {location} {author} {first.get("url", "")}'.rstrip())
    lines.append(coderabbit_line(data['reviews'], head))
    lines.append(kilo_line(data['comments'], data['pushed_at']))
    return lines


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
