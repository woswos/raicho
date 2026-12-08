import time

from mailprobe.tests.probe import reading_fixtures as fixtures
from mailprobe.tests.probe.client import wait_until
from mailprobe.tests.proxy.mail_inspect import append_message, expunge_message

DISCOVERY_SECONDS = 180
# The probe answers within its own deadline, and the HTTP request waits a little longer for that answer.
PROBE_SECONDS = 170


def probe(client, action, arguments, seconds=PROBE_SECONDS):
    response = client.command(action, arguments, timeout=seconds, request_timeout=seconds + 20)
    assert response['ok'], response
    return response['result']


def search(client, query, abort_after=None):
    arguments = {'query': query}
    if abort_after is not None:
        arguments['abort_after_milliseconds'] = abort_after
    return probe(client, 'search', arguments)


def find(client, folder, name):
    def found():
        result = search(client, {'subject': fixtures.subject(name), 'folderId': [folder]})
        return result['identifiers'][0] if result['identifiers'] else None

    return wait_until(found, DISCOVERY_SECONDS, f'Thunderbird did not list the reading fixture: {name}')


def read(client, identifier, markers=()):
    return probe(client, 'read_sequence', {'message_id': identifier, 'markers': list(markers)})


READ_STEPS = ('get', 'inline', 'attachments')
# The reader account holds only the small offline message and the chunked one, so its ranges belong to that read.
READER_FETCHES = 'partial_body_fetch:reader'


def chunked_evidence(before, after, sequence, marker):
    fetches = after.get(READER_FETCHES, 0) - before.get(READER_FETCHES, 0)
    errors = {step: sequence[step]['error'] for step in READ_STEPS if sequence[step].get('error')}
    # Empty chunks once read as an empty body without an error, so the body must carry its marker.
    found = any(marker in part['markers'] for part in sequence['inline'].get('parts') or [])
    return {'partial_body_fetches': fetches, 'errors': errors, 'marker_found': found}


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
        result = probe(client, 'read_attachment', {'message_id': identifier, 'part_name': part_name})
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
        response = client.command('events')
        if not response['ok']:
            # Kept apart from the AssertionError that marks the wait's timeout below.
            raise RuntimeError(f'The events probe command failed: {response}')
        events = [event for event in response['result']['events'] if identifier in event['messages']]
        return events or None

    try:
        events = wait_until(observed, 90, 'No event named the expunged message.')
    except AssertionError:
        # A missing event is a compatibility result, recorded as such rather than failing the run.
        events = []
    seconds_to_event = round(time.monotonic() - started) if events else None
    after = read(client, identifier)
    return {
        'removed_on_server': removed,
        'event_observed': bool(events),
        'events': [event['event'] for event in events],
        'seconds_to_event': seconds_to_event,
        'state_after': {step: after[step] for step in ('get', 'inline')},
    }
