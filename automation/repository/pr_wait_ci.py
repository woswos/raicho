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
    if not owner or not name:
        raise RuntimeError(f'head repository lookup of pull request {number} came back empty')
    return pull['headRefOid'], pull.get('headRefName'), f'{owner}/{name}'


def for_this_pull_request(run, number):
    # GitHub leaves pull_requests empty for a fork's runs, and the branch and repository checks cover those. It lists
    # every open pull request of the head branch, so two open from one branch at one commit stay indistinguishable.
    numbers = [str(pull.get('number')) for pull in run.get('pull_requests') or []]
    return not numbers or number in numbers


def latest_runs(number, head, branch, repository, after):
    endpoint = f'{REPOSITORY}/actions/runs?head_sha={head}&event=pull_request&per_page=100'
    runs = [
        run
        for page in gh('api', endpoint, '--paginate', '--slurp')
        for run in page['workflow_runs']
        if run.get('head_branch') == branch
        and (run.get('head_repository') or {}).get('full_name') == repository
        and for_this_pull_request(run, number)
        and (after is None or run['created_at'] >= after)
    ]
    # A newer run of the same workflow replaces an earlier one, such as one it cancelled.
    latest = {}
    for run in sorted(runs, key=lambda run: (run['created_at'], run['id'])):
        latest[run.get('path')] = run
    return latest


def failed_push_run(head, branch, repository, workflows):
    # GitHub cannot read the pull_request trigger of a workflow file that fails to parse, so it may record only a
    # failed push run. Only a workflow without a pull request run is checked, because a pull request from main
    # shares its commit and branch with main's own push runs.
    endpoint = f'{REPOSITORY}/actions/runs?head_sha={head}&event=push&per_page=100'
    runs = (run for page in gh('api', endpoint, '--paginate', '--slurp') for run in page['workflow_runs'])
    return next(
        (
            run
            for run in runs
            if run.get('path') in workflows
            and run.get('head_branch') == branch
            and (run.get('head_repository') or {}).get('full_name') == repository
            and run.get('status') == 'completed'
            and run.get('conclusion') != 'success'
        ),
        None,
    )


def ci_result(number, head, after):
    current_head, branch, repository = pull_request_head(number)
    if current_head != head:
        return f'moved {current_head}'
    latest = latest_runs(number, head, branch, repository, after)
    missing = [workflow for workflow in WORKFLOWS if workflow not in latest]
    broken = failed_push_run(head, branch, repository, missing) if missing else None
    pending = missing or any(latest[workflow]['status'] != 'completed' for workflow in WORKFLOWS)
    if broken is None and pending:
        return None
    # A push in the meantime cancels the runs on the old head, and their results no longer describe the pull
    # request, so report the move instead.
    current_head = pull_request_head(number)[0]
    if current_head != head:
        return f'moved {current_head}'
    if broken is not None:
        return f'failed {broken["path"]} {broken["id"]} {broken["conclusion"]}'
    failed = next((workflow for workflow in WORKFLOWS if latest[workflow]['conclusion'] != 'success'), None)
    if failed is None:
        return 'passed'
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
