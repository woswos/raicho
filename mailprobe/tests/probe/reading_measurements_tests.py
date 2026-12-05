import unittest

from mailprobe.tests.probe.reading_measurements import attachment_part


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


if __name__ == '__main__':
    unittest.main()
