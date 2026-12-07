import unittest
from email import policy
from email.parser import BytesParser

from mailprobe.tests.probe import reading_fixtures as fixtures


def parsed(message):
    return BytesParser(policy=policy.default).parsebytes(message.as_bytes())


class ReadingFixtureTests(unittest.TestCase):
    def test_shapes_carry_the_mime_structures_the_probe_measures(self):
        shapes = {name: parsed(message) for name, message in fixtures.shapes().items()}
        self.assertEqual(shapes['alternative'].get_content_type(), 'multipart/alternative')
        related = [part.get_content_type() for part in shapes['related'].walk()]
        self.assertIn('multipart/related', related)
        image = next(part for part in shapes['related'].walk() if part.get_content_type() == 'image/png')
        self.assertEqual(image['Content-ID'], '<fixture-image@raicho.test>')
        nested = [part.get_content_type() for part in shapes['nested'].walk()]
        self.assertIn('message/rfc822', nested)
        latin = shapes['latin']
        self.assertEqual(latin.get_content_charset(), 'iso-8859-1')
        self.assertEqual(latin['Content-Transfer-Encoding'], 'quoted-printable')
        self.assertIn(fixtures.LATIN_MARKER, latin.get_content())
        self.assertIn('Case.Author@Raicho.Test', str(shapes['case']['From']))

    def test_attachment_messages_straddle_the_raw_limit_with_stable_content(self):
        # IMAP APPEND stores CRLF line endings, so measure the size the server holds.
        sizes = {name: len(message.as_bytes(policy=policy.SMTP)) for name, message in fixtures.attachments().items()}
        self.assertLess(sizes['below_raw_limit'], fixtures.RAW_LIMIT_BYTES)
        self.assertGreater(sizes['above_raw_limit'], fixtures.RAW_LIMIT_BYTES)
        message = parsed(fixtures.with_attachment('small', fixtures.ATTACHMENT_SIZES['small']))
        attachment = next(message.iter_attachments())
        self.assertEqual(fixtures.digest(attachment.get_content()), fixtures.expected_attachment_digests()['small'])

    def test_the_chunked_message_spans_many_fetch_chunks_in_the_reader_account(self):
        message = fixtures.chunked()
        self.assertGreater(len(message.as_bytes(policy=policy.SMTP)), 16 * fixtures.IMAP_CHUNK_BYTES)
        self.assertIn('reader@raicho.test', str(message['To']))
        attachment = next(parsed(message).iter_attachments())
        self.assertEqual(fixtures.digest(attachment.get_content()), fixtures.expected_attachment_digests()['chunked'])

    def test_only_the_last_bulk_message_contains_the_search_needle(self):
        bodies = [fixtures.bulk(index).get_content() for index in range(fixtures.BULK_COUNT)]
        self.assertEqual([index for index, body in enumerate(bodies) if fixtures.BULK_NEEDLE in body], [119])
        subjects = {str(fixtures.bulk(index)['Subject']) for index in range(fixtures.BULK_COUNT)}
        self.assertEqual(len(subjects), fixtures.BULK_COUNT)


if __name__ == '__main__':
    unittest.main()
