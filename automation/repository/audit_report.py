"""Record the scheduled dependency audit's result in GitHub issues.

The read-only audit job classifies OSV-Scanner's JSON report, and the report
job, which alone may write issues, keeps one issue open per kind: advisories,
or a scan that could not run. Advisory IDs that match a plain pattern become
osv.dev links, every other value from the database stays inside a code span,
and gh receives all of it as arguments, never through a shell.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

LABEL = 'dependency-audit'
ADVISORY_TITLE = 'Dependency audit found advisories'
ERROR_TITLE = 'Dependency audit could not run'
BOT_LOGIN = 'app/github-actions'
ADVISORY_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]*')
# GitHub rejects issue bodies above 65,536 characters, and Linux caps one argument at 128 KiB.
MAXIMUM_ROWS = 100


def normalized(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def fixed_versions(package, advisory):
    name = normalized(package['package']['name'])
    versions = []
    for vulnerability in package.get('vulnerabilities', []):
        if vulnerability.get('id') != advisory:
            continue
        for affected in vulnerability.get('affected', []):
            if normalized(affected.get('package', {}).get('name', '')) != name:
                continue
            for version_range in affected.get('ranges', []):
                # A GIT range names commits, not releases.
                if version_range.get('type') == 'GIT':
                    continue
                for event in version_range.get('events', []):
                    if 'fixed' in event and event['fixed'] not in versions:
                        versions.append(event['fixed'])
    return ', '.join(versions)


def findings_from(report):
    findings = []
    for result in report['results']:
        source = Path(result['source']['path']).name
        for package in result['packages']:
            details = package['package']
            for group in package.get('groups', []):
                advisory = group['ids'][0]
                findings.append(
                    {
                        'source': source,
                        'ecosystem': details['ecosystem'],
                        'package': details['name'],
                        'version': details['version'],
                        'advisory': advisory,
                        'severity': group.get('max_severity', ''),
                        'fixed': fixed_versions(package, advisory),
                    }
                )
    return findings


def classify(report_path, scan_succeeded):
    try:
        report = json.loads(Path(report_path).read_text())
        findings = findings_from(report)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return 'error', []
    if findings:
        return 'advisories', findings
    return ('passed', []) if scan_succeeded else ('error', [])


def code(value):
    text = ' '.join(str(value).replace('`', '').replace('|', '').split())
    return f'`{text}`' if text else ''


def advisory_link(identifier):
    if ADVISORY_IDENTIFIER.fullmatch(identifier):
        return f'[{identifier}](https://osv.dev/{identifier})'
    return code(identifier)


def advisory_body(findings, run_url, total=None):
    total = len(findings) if total is None else total
    lines = [
        f'The scheduled dependency audit found advisories in [this run]({run_url}).',
        '',
        '| Lockfile | Ecosystem | Package | Version | Advisory | Severity | Fixed in |',
        '| --- | --- | --- | --- | --- | --- | --- |',
    ]
    shown = findings[:MAXIMUM_ROWS]
    for finding in shown:
        cells = [code(finding[key]) for key in ('source', 'ecosystem', 'package', 'version')]
        cells += [advisory_link(str(finding['advisory'])), code(finding['severity']), code(finding['fixed'])]
        lines.append('| ' + ' | '.join(cells) + ' |')
    if total > len(shown):
        lines += ['', f'{total - len(shown)} more advisories are in the run log.']
    lines += ['', 'The workflow updates this issue each week and closes it when the audit passes.']
    return '\n'.join(lines)


def error_body(run_url):
    return (
        f'The scheduled dependency audit could not produce a report in [this run]({run_url}). '
        'This is not an advisory: an image build, the OSV API, or the timeout failed. '
        'The workflow closes this issue after the next scan that produces a report.'
    )


def own_issue_numbers(open_issues, title):
    return [
        str(issue['number'])
        for issue in open_issues
        if issue['title'] == title
        and issue.get('author', {}).get('login') == BOT_LOGIN
        and issue['author'].get('is_bot')
    ]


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
        actions += [
            ['issue', 'close', number, '--comment', 'A newer issue tracks these advisories.']
            for number in advisory_issue_numbers
        ]
    elif outcome == 'passed':
        actions += [
            ['issue', 'close', number, '--comment', f'No advisories apply since {run_url}.']
            for number in advisory_issue_numbers
        ]
    elif error_issue_numbers:
        newest = error_issue_numbers.pop(0)
        actions.append(['issue', 'comment', newest, '--body', f'Still failing in {run_url}.'])
        actions += [
            ['issue', 'close', number, '--comment', 'A newer issue tracks this failure.']
            for number in error_issue_numbers
        ]
        error_issue_numbers = []
    else:
        actions.append(
            ['issue', 'create', '--title', ERROR_TITLE, '--label', LABEL, *assignee, '--body', error_body(run_url)]
        )
    if outcome in ('advisories', 'passed'):
        actions += [
            ['issue', 'close', number, '--comment', f'The audit produced a report again in {run_url}.']
            for number in error_issue_numbers
        ]
    return actions


def gh(*arguments):
    # gh's own error message goes straight to the job log.
    return subprocess.run(['gh', *arguments], check=True, stdout=subprocess.PIPE, text=True).stdout


def write_outputs(outcome, findings):
    with open(os.environ['GITHUB_OUTPUT'], 'a') as outputs:
        outputs.write(f'outcome={outcome}\n')
        outputs.write(f'total={len(findings)}\n')
        outputs.write(f'findings={json.dumps(findings[:MAXIMUM_ROWS], separators=(",", ":"))}\n')


def report():
    try:
        findings = json.loads(os.environ.get('AUDIT_FINDINGS') or '[]')
        total = int(os.environ.get('AUDIT_TOTAL') or 0)
    except ValueError:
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
        write_outputs(outcome, findings)
        return 0
    if sys.argv[1:] == ['report']:
        report()
        return 0
    print('usage: audit_report classify <report> <scan outcome> | report', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
