"""Turn the collected pull request data into readiness report lines."""

import re

CODERABBIT = 'coderabbitai[bot]'
KILO = 'kilo-code-bot[bot]'
KILO_MARKER = '<!-- kilo-review -->'
KILO_HISTORY_MARKER = '<!-- kilo-review-history -->'
PASSED = {'SUCCESS', 'NEUTRAL'}
SKIPPED = {'SKIPPED'}


def valid_time(value):
    return value if value and not value.startswith('0001-') else ''


def ranking_time(check):
    # gh reports a queued run's start time as null or the zero time. One still queued is the newest,
    # and one cancelled while queued ranks by when it completed.
    value = valid_time(check.get('startedAt'))
    if value:
        return value
    return valid_time(check.get('completedAt')) if check.get('status') == 'COMPLETED' else '~'


def job_number(check):
    match = re.search(r'/job/(\d+)', check.get('detailsUrl') or '')
    return int(match[1]) if match else 0


def ranking(check):
    # Job ids grow with each run, so they order runs that both have one. Start and completion times
    # describe different events, so they only order checks without a job id.
    return job_number(check), ranking_time(check)


def login(record):
    return (record.get('user') or {}).get('login')


def latest_checks(rollup):
    latest = {}
    for check in rollup:
        key = (check.get('__typename'), check.get('workflowName'), check.get('name') or check.get('context'))
        if key not in latest or ranking(check) >= ranking(latest[key]):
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


def is_commented_review(review):
    # CodeRabbit's thread replies are COMMENTED reviews without a body, and its reviews with findings carry one.
    return review['state'] == 'COMMENTED' and bool(review.get('body'))


def coderabbit_line(reviews, head):
    own = [review for review in reviews if login(review) == CODERABBIT]
    decided = [review for review in own if review['state'] not in ('COMMENTED', 'DISMISSED')]
    latest = max(decided, key=lambda review: review['submitted_at'], default=None)
    if latest is None or latest['commit_id'] != head:
        commented = [review for review in own if is_commented_review(review) and review['commit_id'] == head]
        latest = max(commented, key=lambda review: review['submitted_at'], default=latest)
    if latest is None:
        return 'CodeRabbit: no verdict'
    place = 'the head' if latest['commit_id'] == head else 'not the head'
    return f'CodeRabbit: {latest["state"]} on {latest["commit_id"][:7]}, {place}, {latest["submitted_at"]}'


def kilo_summaries(comments):
    return [
        comment
        for comment in comments
        if login(comment) == KILO and (comment.get('body') or '').startswith(KILO_MARKER)
    ]


def kilo_line(comments, pushed_at):
    summaries = kilo_summaries(comments)
    if not summaries:
        return 'Kilo: no summary'
    latest = max(summaries, key=lambda comment: comment['updated_at'])
    # Kilo keeps older summaries below the current one, so their status lines describe earlier commits.
    current = re.split(f'^{re.escape(KILO_HISTORY_MARKER)}', latest['body'], maxsplit=1, flags=re.MULTILINE)[0]
    match = re.search(r'^\*\*Status:\*\*\s*([^\n]+)', current, re.MULTILINE)
    if re.search(r'^\*\*This review did not finish\.\*\*', current, re.MULTILINE):
        status = 'review did not finish'
    elif match:
        status = match[1].replace('**', '').strip()
    else:
        status = 'no status line'
    if pushed_at is None:
        coverage = 'head push time unknown'
    else:
        coverage = 'covers the head' if latest['updated_at'] >= pushed_at else 'older than the head push'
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
        lines.append(f'  {location} {author} {first.get("url", "")} {thread["id"]}'.rstrip())
    lines.append(coderabbit_line(data['reviews'], head))
    lines.append(kilo_line(data['comments'], data['pushed_at']))
    return lines
