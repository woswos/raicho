"""Wait for the latest CI run of each workflow on a pull request head from read-only gh queries."""

import time

from automation.repository.pr_status import REPOSITORY, gh

# Runs are keyed by workflow file, because a workflow that fails to parse reports its path as its name.
WORKFLOWS = (
    '.github/workflows/repository-checks.yml',
    '.github/workflows/pull-request-guards.yml',
)


def pull_request_head(number):
    pull = gh('pr', 'view', number, '--json', 'headRefOid,headRefName')
    if not pull.get('headRefOid'):
        raise RuntimeError(f'head lookup of pull request {number} came back empty')
    return pull['headRefOid'], pull.get('headRefName')


def latest_runs(head, branch, after):
    endpoint = f'{REPOSITORY}/actions/runs?head_sha={head}&event=pull_request&per_page=100'
    runs = [
        run
        for page in gh('api', endpoint, '--paginate', '--slurp')
        for run in page['workflow_runs']
        if run.get('head_branch') == branch and (after is None or run['created_at'] >= after)
    ]
    # A newer run of the same workflow replaces an earlier one, such as one it cancelled.
    latest = {}
    for run in sorted(runs, key=lambda run: (run['created_at'], run['id'])):
        latest[run.get('path')] = run
    return latest


def ci_result(number, head, after):
    live, branch = pull_request_head(number)
    if live != head:
        return f'moved {live}'
    latest = latest_runs(head, branch, after)
    if any(workflow not in latest or latest[workflow]['status'] != 'completed' for workflow in WORKFLOWS):
        return None
    failed = [latest[workflow] for workflow in WORKFLOWS if latest[workflow]['conclusion'] != 'success']
    if not failed:
        return 'passed'
    # A push in the meantime cancels the runs on the old head, so report the move instead of the cancellation.
    live, branch = pull_request_head(number)
    if live != head:
        return f'moved {live}'
    run = failed[0]
    return f'failed {run["name"]} {run["id"]} {run["conclusion"]}'


def wait_for_ci(number, head, after=None, polls=90, interval=60, sleep=time.sleep):
    for attempt in range(polls):
        if attempt:
            sleep(interval)
        result = ci_result(number, head, after)
        if result:
            return f'ci: {result}'
    return 'ci: none'
