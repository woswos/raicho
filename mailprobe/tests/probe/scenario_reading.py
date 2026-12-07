import time

from mailprobe.tests.probe import reading_fixtures as fixtures
from mailprobe.tests.probe.client import wait_until
from mailprobe.tests.probe.reading_measurements import (
    DISCOVERY_SECONDS,
    READ_STEPS,
    attachment_part,
    case_searches,
    chunked_evidence,
    expunge,
    find,
    probe,
    read,
    read_attachments,
    search,
)
from mailprobe.tests.probe.scenario_synchronization import imap_account, known_folders
from mailprobe.tests.proxy.mail_inspect import append_message

READER_ACCOUNT = 'Disposable reader fixture'
SETTLE_SECONDS = 240
MARKERS = [fixtures.PLAIN_MARKER, fixtures.HTML_MARKER, fixtures.LATIN_MARKER, fixtures.NESTED_MARKER]


def accounts(client):
    inventory = client.call('inventory')
    sender = imap_account(inventory)
    reader = next(account for account in inventory['accounts'] if account['name'] == READER_ACCOUNT)
    return sender, reader


def folders(client):
    sender, reader = accounts(client)
    known = known_folders(sender)
    reader_known = known_folders(reader)
    if 'Bulk' not in known or 'INBOX' not in reader_known:
        return None
    return {'inbox': known['INBOX'], 'bulk': known['Bulk'], 'reader': reader_known['INBOX']}


def prepare(client):
    sender = accounts(client)[0]
    client.call('create_folder', {'parent_id': sender['rootFolder']['id'], 'name': 'Bulk'})
    for message in [*fixtures.shapes().values(), *fixtures.attachments().values()]:
        append_message('sender', 'INBOX', message)
    for index in range(fixtures.BULK_COUNT):
        append_message('sender', 'Bulk', fixtures.bulk(index))
    append_message('reader', 'INBOX', fixtures.offline())
    append_message('reader', 'INBOX', fixtures.chunked())
    client.record('reading_seed', {'bulk': fixtures.BULK_COUNT, 'raw_limit_bytes': fixtures.RAW_LIMIT_BYTES})


def measure(client):
    located = wait_until(lambda: folders(client), DISCOVERY_SECONDS, 'Thunderbird did not list the Bulk folder.')
    evidence = {'folders': located}
    names = [*fixtures.SHAPE_NAMES, *fixtures.SEEDED_SIZES]
    identifiers = {name: find(client, located['inbox'], name) for name in names}
    identifiers['offline'] = find(client, located['reader'], 'offline')
    evidence['identifiers'] = identifiers
    # One read while Thunderbird may still sync the fresh messages keeps a busy failure in the evidence.
    evidence['during_sync'] = {
        name: read(client, identifiers[name])['inline'].get('error') for name in fixtures.SEEDED_SIZES
    }
    identifiers['chunked'] = find(client, located['reader'], 'chunked')
    # Offline sync never stores the reader's mail, so this read has to fetch the message in ranges.
    before = client.events()
    forced = read(client, identifiers['chunked'], [fixtures.PLAIN_MARKER])
    evidence['forced_chunked'] = chunked_evidence(before, client.events(), forced, fixtures.PLAIN_MARKER)
    client.record('reading', evidence)

    def bulk_listed():
        result = search(client, {'subject': 'Raicho reading fixture bulk', 'folderId': [located['bulk']]})
        return result if result['total'] == fixtures.BULK_COUNT else None

    bulk = wait_until(bulk_listed, DISCOVERY_SECONDS, 'Thunderbird did not list every bulk message.')
    started = time.monotonic()

    def settled():
        sequences = {name: read(client, identifier, MARKERS) for name, identifier in identifiers.items()}
        return None if failed_reads(sequences) else sequences

    # Settled means Thunderbird answers every read without an error, and the bound fails the run.
    evidence['sequences'] = wait_until(settled, SETTLE_SECONDS, 'Thunderbird still failed reads after the sync wait.')
    evidence['settle_seconds'] = round(time.monotonic() - started)
    client.record('reading', evidence)
    evidence['attachments'] = read_attachments(client, identifiers, evidence['sequences'])
    client.record('reading', evidence)
    evidence['search'] = {
        'case': case_searches(client, located['inbox']),
        'two_accounts': search(
            client, {'author': 'author@raicho.test', 'folderId': [located['inbox'], located['reader']]}
        ),
        'bulk_subject_pages': bulk['pages'],
        'bulk_body': search(client, {'body': fixtures.BULK_NEEDLE, 'folderId': [located['bulk']]}),
        'inbox_body': search(client, {'body': 'absent text', 'folderId': [located['inbox']]}),
        'inbox_body_abort': search(client, {'body': 'absent text', 'folderId': [located['inbox']]}, abort_after=200),
    }
    client.record('reading', evidence)
    evidence['expunge'] = expunge(client, located['inbox'])
    client.record('reading', evidence)
    assert evidence['search']['two_accounts']['duplicates'] == 0, evidence['search']['two_accounts']
    assert identifiers['offline'] in evidence['search']['two_accounts']['identifiers'], evidence['search']
    assert evidence['search']['bulk_body']['total'] == 1, evidence['search']['bulk_body']
    assert_reads(evidence)


def failed_reads(sequences):
    return [name for name, sequence in sequences.items() if any(sequence[step].get('error') for step in READ_STEPS)]


EXPECTED_MARKERS = {
    'alternative': {fixtures.PLAIN_MARKER, fixtures.HTML_MARKER},
    'related': {fixtures.PLAIN_MARKER, fixtures.HTML_MARKER},
    'nested': {fixtures.PLAIN_MARKER},
    'latin': {fixtures.LATIN_MARKER},
    'case': set(),
}


def assert_forced_chunked(forced):
    assert forced['partial_body_fetches'] > 0 and not forced['errors'] and forced['marker_found'], forced


def assert_reads(evidence):
    assert_forced_chunked(evidence['forced_chunked'])
    for name, sequence in evidence['sequences'].items():
        errors = {step: sequence[step].get('error') for step in READ_STEPS}
        assert not any(errors.values()), (name, errors)
    for name in fixtures.SHAPE_NAMES:
        found = {marker for part in evidence['sequences'][name]['inline']['parts'] for marker in part['markers']}
        assert EXPECTED_MARKERS[name] <= found, (name, found)
    assert all(result['matches_seed'] for result in evidence['attachments'].values()), evidence['attachments']


def load(client):
    recorded = client.read_record('reading')
    identifiers = recorded['identifiers']
    attachments = []
    for name in ('limit', 'below_raw_limit'):
        part_name = attachment_part(recorded['sequences'][name], name)
        if part_name is not None:
            attachments.append({'message_id': identifiers[name], 'part_name': part_name})
    arguments = {
        'reads': [identifiers[name] for name in ('below_raw_limit', 'limit', 'medium', 'alternative')],
        'attachments': attachments,
        # The INBOX holds the large messages, so its scan lasts as long as the reads it runs beside.
        'scan': {'body': 'absent text', 'folderId': [recorded['folders']['inbox']]},
    }
    result = probe(client, 'read_load', arguments, seconds=175)
    client.record('reading_load', result)
    failed = [outcome for outcome in result['results'] if outcome.get('error')]
    assert not failed, failed


def memory(client, baseline, peak, limit, busy_lines):
    evidence = {'baseline_bytes': baseline, 'peak_bytes': peak, 'limit': limit, 'busy_connection_lines': busy_lines}
    client.record('reading_memory', evidence)
