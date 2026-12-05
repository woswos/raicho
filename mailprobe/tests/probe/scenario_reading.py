from mailprobe.tests.probe import reading_fixtures as fixtures
from mailprobe.tests.probe.client import wait_until
from mailprobe.tests.probe.reading_measurements import (
    DISCOVERY_SECONDS,
    attachment_part,
    case_searches,
    expunge,
    find,
    read,
    read_attachments,
    search,
)
from mailprobe.tests.probe.scenario_synchronization import imap_account, known_folders
from mailprobe.tests.proxy.mail_inspect import append_message

READER_ACCOUNT = 'Disposable reader fixture'
MARKERS = [fixtures.PLAIN_MARKER, fixtures.HTML_MARKER, fixtures.LATIN_MARKER, fixtures.NESTED_MARKER]


def accounts(client):
    inventory = client.call('inventory')
    sender = imap_account(inventory)
    reader = next(account for account in inventory['accounts'] if account['name'] == READER_ACCOUNT)
    return sender, reader


def folders(client):
    sender, reader = accounts(client)
    known = known_folders(sender)
    if 'Bulk' not in known:
        return None
    return {'inbox': known['INBOX'], 'bulk': known['Bulk'], 'reader': known_folders(reader)['INBOX']}


def prepare(client):
    sender, _reader = accounts(client)
    client.call('create_folder', {'parent_id': sender['rootFolder']['id'], 'name': 'Bulk'})
    for message in [*fixtures.shapes().values(), *fixtures.attachments().values()]:
        append_message('sender', 'INBOX', message)
    for index in range(fixtures.BULK_COUNT):
        append_message('sender', 'Bulk', fixtures.bulk(index))
    append_message('reader', 'INBOX', fixtures.offline())
    client.record('reading_seed', {'bulk': fixtures.BULK_COUNT, 'raw_limit_bytes': fixtures.RAW_LIMIT_BYTES})


def measure(client):
    located = wait_until(lambda: folders(client), DISCOVERY_SECONDS, 'Thunderbird did not list the Bulk folder.')
    evidence = {'folders': located}
    names = [*fixtures.shapes(), *fixtures.attachments()]
    identifiers = {name: find(client, located['inbox'], name) for name in names}
    identifiers['offline'] = find(client, located['reader'], 'offline')
    evidence['identifiers'] = identifiers
    client.record('reading', evidence)
    bulk_query = {'subject': 'Raicho reading fixture bulk', 'folderId': [located['bulk']]}
    bulk = wait_until(
        lambda: result if (result := search(client, bulk_query))['total'] == fixtures.BULK_COUNT else None,
        DISCOVERY_SECONDS,
        'Thunderbird did not list every bulk message.',
    )
    evidence['sequences'] = {name: read(client, identifier, MARKERS) for name, identifier in identifiers.items()}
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
    assert evidence['search']['bulk_body']['total'] == 1, evidence['search']['bulk_body']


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
        'scan': {'body': 'absent text', 'folderId': [recorded['folders']['bulk']]},
    }
    response = client.command('read_load', arguments, timeout=175, request_timeout=190)
    assert response['ok'], response
    client.record('reading_load', response['result'])


def memory(client, baseline, peak, limit):
    client.record('reading_memory', {'baseline_bytes': baseline, 'peak_bytes': peak, 'limit': limit})
