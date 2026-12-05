"""Wait for the latest CI run of each workflow on a pull request head from read-only gh queries."""

import time

from automation.repository.pr_status import REPOSITORY, gh

# Runs are keyed by workflow file, because a workflow that fails to parse reports its path as its name.
WORKFLOWS = (
    '.github/workflows/repository-checks.yml',
    '.github/workflows/pull-request-guards.yml',
)


def pull_request_head(number):
    pull = gh('pr', 'view', number, '--json', 'headRefOid,headRefName,headRepository,headRepositoryOwner')
    if not pull.get('headRefOid'):
        raise RuntimeError(f'head lookup of pull request {number} came back empty')
    owner = (pull.get('headRepositoryOwner') or {}).get('login')
    name = (pull.get('headRepository') or {}).get('name')
    return pull['headRefOid'], pull.get('headRefName'), f'{owner}/{name}'


def latest_runs(head, branch, repository, after):
    endpoint = f'{REPOSITORY}/actions/runs?head_sha={head}&event=pull_request&per_page=100'
    runs = [
        run
        for page in gh('api', endpoint, '--paginate', '--slurp')
        for run in page['workflow_runs']
        if run.get('head_branch') == branch
        and (run.get('head_repository') or {}).get('full_name') == repository
        and (after is None or run['created_at'] >= after)
    ]
    # A newer run of the same workflow replaces an earlier one, such as one it cancelled.
    latest = {}
    for run in sorted(runs, key=lambda run: (run['created_at'], run['id'])):
        latest[run.get('path')] = run
    return latest


def ci_result(number, head, after):
    current_head, branch, repository = pull_request_head(number)
    if current_head != head:
        return f'moved {current_head}'
    latest = latest_runs(head, branch, repository, after)
    if any(workflow not in latest or latest[workflow]['status'] != 'completed' for workflow in WORKFLOWS):
        return None
    failed = next((workflow for workflow in WORKFLOWS if latest[workflow]['conclusion'] != 'success'), None)
    if failed is None:
        return 'passed'
    # A push in the meantime cancels the runs on the old head, so report the move instead of the cancellation.
    current_head = pull_request_head(number)[0]
    if current_head != head:
        return f'moved {current_head}'
    # The run name comes from the head's workflow file, so print the trusted workflow path instead.
    run = latest[failed]
    return f'failed {failed} {run["id"]} {run["conclusion"]}'


def wait_for_ci(number, head, after=None, polls=90, interval=60, sleep=time.sleep):
    for attempt in range(polls):
        if attempt:
            sleep(interval)
        result = ci_result(number, head, after)
        if result:
            return f'ci: {result}'
    return 'ci: none'
