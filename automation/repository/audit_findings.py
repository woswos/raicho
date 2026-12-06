"""Read OSV-Scanner's JSON report and render its findings as an issue body.

Text from the advisory database is untrusted, so every value goes inside a
code span and only plain advisory IDs become links.
"""

import json
import re
import sys
from pathlib import Path

ADVISORY_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]*')
# GitHub rejects issue bodies above 65,536 characters, and Linux caps one argument at 128 KiB.
MAXIMUM_ROWS = 100
CELL_LIMIT = 80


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
        findings = findings_from(json.loads(Path(report_path).read_text()))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as err:
        print(f'unreadable report {report_path}: {err!r}', file=sys.stderr)
        return 'error', []
    if findings:
        return 'advisories', findings
    return ('passed', []) if scan_succeeded else ('error', [])


def summary_line(finding):
    keys = ('source', 'ecosystem', 'package', 'version', 'advisory', 'severity', 'fixed')
    return ' '.join(str(finding[key]) for key in keys)


def code(value):
    text = ' '.join(str(value).replace('`', '').replace('|', '').split())[:CELL_LIMIT]
    return f'`{text}`' if text else ''


def advisory_link(identifier):
    if len(identifier) <= CELL_LIMIT and ADVISORY_IDENTIFIER.fullmatch(identifier):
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
        lines += ['', f'{total - len(shown)} more advisories are listed in the run log.']
    lines += ['', 'The workflow updates this issue each week and closes it when the audit passes.']
    return '\n'.join(lines)


def error_body(run_url):
    return (
        f'The scheduled dependency audit could not produce a report in [this run]({run_url}). '
        'This is not an advisory: an image build, the OSV API, or the timeout failed. '
        'The workflow closes this issue after the next scan that produces a report.'
    )
