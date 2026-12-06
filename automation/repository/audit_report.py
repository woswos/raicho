"""Keep one open GitHub issue per dependency audit outcome: advisories, or a scan that could not run."""

import json
import os
import secrets
import subprocess
import sys

from automation.repository.audit_findings import (
    CELL_LIMIT,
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
# gh's --author filter takes the account name, while its JSON reports the app login above.
BOT_ACCOUNT = 'github-actions[bot]'


def own_issue_numbers(open_issues, title):
    # The issue search behind gh issue list returns no particular order, so the highest number is the newest.
    numbers = [
        issue['number']
        for issue in open_issues
        if issue['title'] == title
        and issue.get('author', {}).get('login') == BOT_LOGIN
        and issue['author'].get('is_bot')
    ]
    return [str(number) for number in sorted(numbers, reverse=True)]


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
        # Cut values keep the findings far below the 128 KiB that one environment variable may hold.
        cut = [{key: str(value)[:CELL_LIMIT] for key, value in finding.items()} for finding in findings[:MAXIMUM_ROWS]]
        outputs.write(f'findings={json.dumps(cut, separators=(",", ":"))}\n')


def report():
    try:
        findings = json.loads(os.environ.get('AUDIT_FINDINGS') or '[]')
        total = int(os.environ.get('AUDIT_TOTAL') or 0)
    except ValueError as err:
        print(f'audit outputs are unreadable and count as a scan error: {err}', file=sys.stderr)
        findings, total = None, 0
    outcome = os.environ.get('AUDIT_OUTCOME', '') if isinstance(findings, list) else 'error'
    # Only the bot's own issues come back, so the limit holds the two it keeps open with room to spare.
    filters = ['--label', LABEL, '--author', BOT_ACCOUNT, '--state', 'open', '--limit', '100']
    listing = gh('issue', 'list', *filters, '--json', 'number,title,author')
    owner = os.environ.get('REPOSITORY_OWNER', '')
    actions = plan_actions(outcome, findings or [], json.loads(listing), os.environ['RUN_URL'], owner, total or None)
    for action in actions:
        print('gh ' + ' '.join(action[:3]))
        gh(*action)


def main():
    if sys.argv[1:2] == ['classify'] and len(sys.argv) == 4:
        outcome, findings = classify(sys.argv[2], scan_succeeded=sys.argv[3] == 'success')
        print(f'audit outcome: {outcome}, {len(findings)} advisories')
        # The runner reads workflow commands from the log, and both of its syntaxes could hide in database text.
        token = secrets.token_hex(16)
        print(f'::stop-commands::{token}')
        for finding in findings:
            print(summary_line(finding))
        print(f'::{token}::')
        write_outputs(outcome, findings)
        return 0
    if sys.argv[1:] == ['report']:
        report()
        return 0
    print('usage: audit_report classify <report> <scan outcome> | report', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
