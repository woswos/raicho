import functools
import hashlib
import random
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

MEBIBYTE = 1024 * 1024
ATTACHMENT_SIZES = {'small': 1 * MEBIBYTE, 'medium': 10 * MEBIBYTE, 'limit': 25 * MEBIBYTE}
# Base64 grows content by four thirds, so these attachments put the raw message below and above 40 MiB.
RAW_LIMIT_SIZES = {'below_raw_limit': 29 * MEBIBYTE, 'above_raw_limit': 32 * MEBIBYTE}
RAW_LIMIT_BYTES = 40 * MEBIBYTE
# Thunderbird's default mail.imap.chunk_size, the range it fetches at a time.
IMAP_CHUNK_BYTES = 65536
CHUNKED_SIZE = 2 * MEBIBYTE
SEEDED_SIZES = {**ATTACHMENT_SIZES, **RAW_LIMIT_SIZES}
BULK_COUNT = 120
BULK_NEEDLE = 'raicho-bulk-needle'
PLAIN_MARKER = 'Plain fixture marker'
HTML_MARKER = 'HTML fixture marker'
LATIN_MARKER = 'Grüße aus Köln'
NESTED_MARKER = 'Nested fixture marker'


def fixture_bytes(name, size):
    return random.Random(name).randbytes(size)


def digest(content):
    return hashlib.sha256(content).hexdigest()


def subject(name):
    return f'Raicho reading fixture {name}'


def base_message(
    name, author='Reading Author <author@raicho.test>', recipient='Reading Recipient <sender@raicho.test>'
):
    message = EmailMessage()
    message['From'] = author
    message['To'] = recipient
    message['Subject'] = subject(name)
    message['Date'] = format_datetime(datetime.now(UTC))
    message['Message-ID'] = make_msgid(domain='raicho.test')
    return message


def alternative():
    message = base_message('alternative')
    message.set_content(f'{PLAIN_MARKER}\nSecond line.\n')
    message.add_alternative(f'<p>{HTML_MARKER}</p><p>Second paragraph.</p>', subtype='html')
    return message


def related():
    message = base_message('related')
    message.set_content(f'{PLAIN_MARKER}\n')
    message.add_alternative(
        f'<p>{HTML_MARKER}</p><img src="cid:fixture-image@raicho.test" alt="Fixture">', subtype='html'
    )
    html = message.get_payload()[1]
    html.add_related(fixture_bytes('image', 256), 'image', 'png', cid='<fixture-image@raicho.test>')
    return message


def nested():
    inner = base_message('inner', author='Inner Author <inner@raicho.test>')
    inner.set_content(f'{NESTED_MARKER}\n')
    message = base_message('nested')
    message.set_content(f'{PLAIN_MARKER}\n')
    message.add_attachment(inner)
    return message


def latin():
    message = base_message('latin')
    message.set_content(f'{LATIN_MARKER}\n', charset='iso-8859-1', cte='quoted-printable')
    return message


def with_attachment(name, size):
    message = base_message(name)
    message.set_content(f'{PLAIN_MARKER}\n')
    message.add_attachment(
        fixture_bytes(name, size), maintype='application', subtype='octet-stream', filename=f'{name}.bin'
    )
    return message


def bulk(index):
    message = base_message(f'bulk {index:03d}')
    message.replace_header('Date', format_datetime(datetime(2026, 1, 1, tzinfo=UTC) + timedelta(minutes=index)))
    needle = BULK_NEEDLE if index == BULK_COUNT - 1 else 'no match here'
    message.set_content(f'Bulk message {index} {needle}\n')
    return message


def case_message():
    return base_message(
        'case', author='Case Author <Case.Author@Raicho.Test>', recipient='Case Recipient <Case.Recipient@Raicho.Test>'
    )


def offline():
    message = base_message('offline', recipient='Reading Reader <reader@raicho.test>')
    message.set_content(f'{PLAIN_MARKER}\nStored only on the server.\n')
    return message


def chunked():
    # The reader account keeps no offline copy, so every read fetches this message from the server in chunks.
    message = with_attachment('chunked', CHUNKED_SIZE)
    message.replace_header('To', 'Reading Reader <reader@raicho.test>')
    return message


def shapes():
    case = case_message()
    case.set_content('Case fixture.\n')
    return {'alternative': alternative(), 'related': related(), 'nested': nested(), 'latin': latin(), 'case': case}


def attachments():
    return {name: with_attachment(name, size) for name, size in SEEDED_SIZES.items()}


@functools.cache
def expected_attachment_digests():
    sizes = SEEDED_SIZES | {'chunked': CHUNKED_SIZE}
    return {name: digest(fixture_bytes(name, size)) for name, size in sizes.items()}


SHAPE_NAMES = tuple(shapes())
