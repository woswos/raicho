import unittest

from mailprobe.tests.probe.reading_measurements import attachment_part
from mailprobe.tests.probe.scenario_reading import failed_reads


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


class FailedReadsTests(unittest.TestCase):
    def test_a_read_settles_only_when_no_step_reports_an_error(self):
        clean = {'get': {}, 'inline': {}, 'attachments': {}}
        busy = clean | {'inline': {'error': 'Error reading message 14'}}
        self.assertEqual(failed_reads({'small': clean, 'limit': busy}), ['limit'])
        self.assertEqual(failed_reads({'small': clean}), [])


if __name__ == '__main__':
    unittest.main()
