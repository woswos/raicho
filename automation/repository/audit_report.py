"""Keep one open GitHub issue per dependency audit outcome: advisories, or a scan that could not run."""

import json
import os
import subprocess
import sys

from automation.repository.audit_findings import (
    MAXIMUM_ROWS,
    advisory_body,
    classify,
    error_body,
    summary_line,
)

LABEL = 'dependency-audit'
ADVISORY_TITLE = 'Dependency audit found advisories'
ERROR_TITLE = 'Dependency audit could not run'
BOT_LOGIN = 'app/github-actions'


def own_issue_numbers(open_issues, title):
    return [
        str(issue['number'])
        for issue in open_issues
        if issue['title'] == title
        and issue.get('author', {}).get('login') == BOT_LOGIN
        and issue['author'].get('is_bot')
    ]


def close_actions(numbers, comment):
    return [['issue', 'close', number, '--comment', comment] for number in numbers]


def plan_actions(outcome, findings, open_issues, run_url, owner, total=None):
    advisory_issue_numbers = own_issue_numbers(open_issues, ADVISORY_TITLE)
    error_issue_numbers = own_issue_numbers(open_issues, ERROR_TITLE)
    assignee = ['--assignee', owner] if owner else []
    actions = []
    if outcome == 'advisories':
        body = advisory_body(findings, run_url, total)
        if advisory_issue_numbers:
            newest = advisory_issue_numbers.pop(0)
            actions += [
                ['issue', 'edit', newest, '--body', body],
                ['issue', 'comment', newest, '--body', f'Still found in {run_url}.'],
            ]
        else:
            actions.append(['issue', 'create', '--title', ADVISORY_TITLE, '--label', LABEL, *assignee, '--body', body])
        actions += close_actions(advisory_issue_numbers, 'A newer issue tracks these advisories.')
    elif outcome == 'passed':
        actions += close_actions(advisory_issue_numbers, f'No advisories apply since {run_url}.')
    elif error_issue_numbers:
        newest = error_issue_numbers.pop(0)
        actions.append(['issue', 'comment', newest, '--body', f'Still failing in {run_url}.'])
        return actions + close_actions(error_issue_numbers, 'A newer issue tracks this failure.')
    else:
        actions.append(
            ['issue', 'create', '--title', ERROR_TITLE, '--label', LABEL, *assignee, '--body', error_body(run_url)]
        )
        return actions
    return actions + close_actions(error_issue_numbers, f'The audit produced a report again in {run_url}.')


def gh(*arguments):
    # Unlike pr_status.gh, the writes print plain text, and gh's own errors go straight to the job log.
    return subprocess.run(['gh', *arguments], check=True, stdout=subprocess.PIPE, text=True, timeout=60).stdout


def write_outputs(outcome, findings):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as outputs:
        outputs.write(f'outcome={outcome}\n')
        outputs.write(f'total={len(findings)}\n')
        outputs.write(f'findings={json.dumps(findings[:MAXIMUM_ROWS], separators=(",", ":"))}\n')


def report():
    try:
        findings = json.loads(os.environ.get('AUDIT_FINDINGS') or '[]')
        total = int(os.environ.get('AUDIT_TOTAL') or 0)
    except ValueError as err:
        print(f'audit outputs are unreadable and count as a scan error: {err}', file=sys.stderr)
        findings, total = None, 0
    outcome = os.environ.get('AUDIT_OUTCOME', '') if isinstance(findings, list) else 'error'
    fields = 'number,title,author'
    listing = gh('issue', 'list', '--label', LABEL, '--state', 'open', '--limit', '100', '--json', fields)
    owner = os.environ.get('REPOSITORY_OWNER', '')
    actions = plan_actions(outcome, findings or [], json.loads(listing), os.environ['RUN_URL'], owner, total or None)
    for action in actions:
        print('gh ' + ' '.join(action[:3]))
        gh(*action)


def main():
    if sys.argv[1:2] == ['classify'] and len(sys.argv) == 4:
        outcome, findings = classify(sys.argv[2], scan_succeeded=sys.argv[3] == 'success')
        print(f'audit outcome: {outcome}, {len(findings)} advisories')
        for finding in findings:
            print(summary_line(finding))
        write_outputs(outcome, findings)
        return 0
    if sys.argv[1:] == ['report']:
        report()
        return 0
    print('usage: audit_report classify <report> <scan outcome> | report', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
