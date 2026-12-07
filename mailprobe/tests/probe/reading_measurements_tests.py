import unittest

from mailprobe.tests.probe.reading_measurements import attachment_part, chunked_evidence
from mailprobe.tests.probe.scenario_reading import assert_forced_chunked, failed_reads


class AttachmentPartTests(unittest.TestCase):
    def test_finds_the_seeded_attachment_by_name(self):
        sequence = {
            'attachments': {
                'parts': [{'name': 'other.bin', 'partName': '1.3'}, {'name': 'limit.bin', 'partName': '1.2'}]
            }
        }
        self.assertEqual(attachment_part(sequence, 'limit'), '1.2')

    def test_failed_or_empty_listings_have_no_part(self):
        self.assertIsNone(attachment_part({'attachments': {'error': 'Error reading message 7'}}, 'limit'))
        self.assertIsNone(attachment_part({'attachments': {'parts': []}}, 'limit'))


class ChunkedEvidenceTests(unittest.TestCase):
    def test_counts_the_partial_fetches_of_one_read_and_its_errors(self):
        inline = {'parts': [{'markers': []}, {'markers': ['Plain fixture marker']}]}
        clean = {'size': 2_800_000, 'get': {}, 'inline': inline, 'attachments': {}}
        before = {'partial_body_fetch:reader': 3, 'partial_body_fetch:sender': 7}
        after = {'partial_body_fetch:reader': 45, 'partial_body_fetch:sender': 90}
        evidence = chunked_evidence(before, after, clean, 'Plain fixture marker')
        self.assertEqual(evidence, {'partial_body_fetches': 42, 'errors': {}, 'marker_found': True})
        empty = clean | {'inline': {'parts': [{'markers': []}]}}
        self.assertFalse(chunked_evidence(before, after, empty, 'Plain fixture marker')['marker_found'])
        failed = clean | {'inline': {'error': 'Error reading message 9'}}
        evidence = chunked_evidence({}, {}, failed, 'Plain fixture marker')
        self.assertEqual(
            evidence,
            {'partial_body_fetches': 0, 'errors': {'inline': 'Error reading message 9'}, 'marker_found': False},
        )


class ForcedChunkedTests(unittest.TestCase):
    def test_passes_only_a_read_that_fetched_ranges_without_errors(self):
        assert_forced_chunked({'partial_body_fetches': 42, 'errors': {}, 'marker_found': True})
        for forced in (
            {'partial_body_fetches': 0, 'errors': {}, 'marker_found': True},
            {'partial_body_fetches': 42, 'errors': {'inline': 'Error reading message 9'}, 'marker_found': True},
            {'partial_body_fetches': 42, 'errors': {}, 'marker_found': False},
        ):
            with self.subTest(forced=forced), self.assertRaises(AssertionError):
                assert_forced_chunked(forced)


class FailedReadsTests(unittest.TestCase):
    def test_a_read_settles_only_when_no_step_reports_an_error(self):
        clean = {'get': {}, 'inline': {}, 'attachments': {}}
        busy = clean | {'inline': {'error': 'Error reading message 14'}}
        self.assertEqual(failed_reads({'small': clean, 'limit': busy}), ['limit'])
        self.assertEqual(failed_reads({'small': clean}), [])


if __name__ == '__main__':
    unittest.main()
