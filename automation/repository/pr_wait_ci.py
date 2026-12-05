"""Wait for the latest CI run of each workflow on a pull request head from read-only gh queries."""

import time

from automation.repository.pr_status import REPOSITORY, gh

WORKFLOWS = ('Repository checks', 'Pull request guards')


def latest_runs(head, after):
    pages = gh('api', f'{REPOSITORY}/actions/runs?head_sha={head}&per_page=100', '--paginate', '--slurp')
    runs = [
        run
        for page in pages
        for run in page['workflow_runs']
        if run.get('head_sha') == head and (after is None or run['created_at'] >= after)
    ]
    # A newer run of the same workflow replaces an earlier one, such as one it cancelled.
    latest = {}
    for run in sorted(runs, key=lambda run: (run['created_at'], run['id'])):
        latest[run['name']] = run
    return latest


def ci_result(number, head, after):
    live = gh('pr', 'view', number, '--json', 'headRefOid').get('headRefOid')
    if not live:
        raise RuntimeError(f'head lookup of pull request {number} came back empty')
    if live != head:
        return f'moved {live}'
    latest = latest_runs(head, after)
    if any(workflow not in latest or latest[workflow]['status'] != 'completed' for workflow in WORKFLOWS):
        return None
    for workflow in WORKFLOWS:
        run = latest[workflow]
        if run['conclusion'] != 'success':
            return f'failed {workflow} {run["id"]} {run["conclusion"]}'
    return 'passed'


def wait_for_ci(number, head, after=None, polls=90, interval=60, sleep=time.sleep):
    for attempt in range(polls):
        if attempt:
            sleep(interval)
        result = ci_result(number, head, after)
        if result:
            return f'ci: {result}'
    return 'ci: none'
