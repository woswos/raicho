import time

from mailprobe.tests.probe import reading_fixtures as fixtures
from mailprobe.tests.probe.client import wait_until
from mailprobe.tests.proxy.mail_inspect import append_message, expunge_message

DISCOVERY_SECONDS = 180


def search(client, query, abort_after=None, timeout=170):
    arguments = {'query': query}
    if abort_after is not None:
        arguments['abort_after_milliseconds'] = abort_after
    response = client.command('search', arguments, timeout=timeout, request_timeout=timeout + 20)
    assert response['ok'], response
    return response['result']


def find(client, folder, name):
    def found():
        result = search(client, {'subject': fixtures.subject(name), 'folderId': [folder]})
        return result['identifiers'][0] if result['identifiers'] else None

    return wait_until(found, DISCOVERY_SECONDS, f'Thunderbird did not list the reading fixture: {name}')


def read(client, identifier, markers=()):
    response = client.command(
        'read_sequence', {'message_id': identifier, 'markers': list(markers)}, timeout=170, request_timeout=190
    )
    assert response['ok'], response
    return response['result']


def attachment_part(sequence, name):
    parts = sequence['attachments'].get('parts') or []
    return next((part['partName'] for part in parts if part['name'] == f'{name}.bin'), None)


def read_attachments(client, identifiers, sequences):
    expected = fixtures.expected_attachment_digests()
    results = {}
    for name, identifier in identifiers.items():
        if name not in expected or name == 'above_raw_limit':
            continue
        part_name = attachment_part(sequences[name], name)
        if part_name is None:
            results[name] = {'error': 'Thunderbird listed no attachment part.', 'matches_seed': False}
            continue
        response = client.command(
            'read_attachment',
            {'message_id': identifier, 'part_name': part_name},
            timeout=170,
            request_timeout=190,
        )
        assert response['ok'], response
        result = response['result']
        result['matches_seed'] = result.get('sha256') == expected[name]
        results[name] = result
    return results


def case_searches(client, inbox):
    variants = {
        'subject': (fixtures.subject('case'), fixtures.subject('case').lower()),
        'author': ('Case.Author@Raicho.Test', 'case.author@raicho.test'),
        'recipients': ('Case.Recipient@Raicho.Test', 'case.recipient@raicho.test'),
    }
    return {
        field: {
            'exact_case': search(client, {field: exact, 'folderId': [inbox]})['total'],
            'lower_case': search(client, {field: lower, 'folderId': [inbox]})['total'],
        }
        for field, (exact, lower) in variants.items()
    }


def expunge(client, inbox):
    message = fixtures.base_message('expunge')
    message.set_content('Expunged by another client.\n')
    append_message('sender', 'INBOX', message)
    identifier = find(client, inbox, 'expunge')
    client.call('events')
    removed = expunge_message('sender', 'INBOX', fixtures.subject('expunge'))
    started = time.monotonic()

    def observed():
        events = [event for event in client.call('events')['events'] if identifier in event['messages']]
        return events or None

    try:
        events = wait_until(observed, 90, 'No event named the expunged message.')
    except AssertionError:
        events = []
    return {
        'removed_on_server': removed,
        'events': [event['event'] for event in events],
        'seconds_to_event': round(time.monotonic() - started) if events else None,
        'state_after': client.call('message_state', {'message_id': identifier}),
    }
