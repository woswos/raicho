import io
import unittest

from mailprobe.tests.proxy.imap import relay_commands
from mailprobe.tests.proxy.mock_state import MockState


class ImapProxyTests(unittest.TestCase):
    def relay(self, content, mode='normal'):
        upstream = io.BytesIO()
        replies = []
        state = MockState(mode)
        relay_commands(io.BytesIO(content), upstream, replies.append, state)
        return upstream.getvalue(), b''.join(replies), state.events

    def test_rejects_synchronizing_sent_append_before_literal(self):
        upstream, replies, events = self.relay(
            b'one APPEND "Sent" (\\Seen) {20}\r\ntwo NOOP\r\n',
            'reject_sent_append',
        )
        self.assertEqual(upstream, b'two NOOP\r\n')
        self.assertEqual(replies, b'one NO [OVERQUOTA] Fixture rejects Sent APPEND\r\n')
        self.assertEqual(events, ['sent_append_rejected'])

    def test_discards_nonsynchronizing_rejected_literal(self):
        upstream, replies, _events = self.relay(b'one APPEND Sent {4+}\r\nbody\r\ntwo NOOP\r\n', 'reject_sent_append')
        self.assertEqual(upstream, b'two NOOP\r\n')
        self.assertIn(b'one NO', replies)

    def test_keeps_draft_append_and_literal_intact(self):
        content = b'one APPEND "Drafts" {19}\r\na APPEND Sent {5}\r\n\r\ntwo NOOP\r\n'
        upstream, replies, events = self.relay(content, 'reject_sent_append')
        self.assertEqual(upstream, content)
        self.assertEqual(replies, b'')
        self.assertEqual(events, [])

    def test_counts_partial_body_fetches_only(self):
        content = (
            b'1 UID fetch 5 (UID RFC822.SIZE BODY.PEEK[]<0.65536>)\r\n'
            b'2 UID fetch 5 (UID RFC822.SIZE BODY.PEEK[])\r\n'
            b'3 uid FETCH 5 (BODY[]<65536.65536>)\r\n'
            b'4 UID fetch 5 (BODY.PEEK[HEADER])\r\n'
        )
        upstream, _replies, events = self.relay(content)
        self.assertEqual(upstream, content)
        self.assertEqual(events, ['partial_body_fetch', 'partial_body_fetch'])

    def test_attributes_partial_body_fetches_to_the_logged_in_user(self):
        content = (
            b'1 login "reader" "fixture"\r\n'
            b'2 select "INBOX"\r\n'
            b'3 UID fetch 2 (UID RFC822.SIZE BODY.PEEK[]<0.65536>)\r\n'
        )
        upstream, _replies, events = self.relay(content)
        self.assertEqual(upstream, content)
        self.assertEqual(events, ['partial_body_fetch:reader'])

    def test_counts_a_range_only_after_forwarding_it(self):
        upstream = io.BytesIO()
        forwarded_when_recorded = []

        class RecordingState(MockState):
            def record(self, event):
                forwarded_when_recorded.append(upstream.getvalue())
                super().record(event)

        line = b'1 UID fetch 2 (BODY.PEEK[]<0.65536>)\r\n'
        relay_commands(io.BytesIO(line), upstream, [].append, RecordingState('normal'))
        self.assertEqual(forwarded_when_recorded, [line])

    def test_forwards_normal_sent_append(self):
        content = b'one APPEND Sent {4}\r\nbody\r\ntwo NOOP\r\n'
        self.assertEqual(self.relay(content)[0], content)

    def test_logs_command_names_without_arguments_or_credentials(self):
        names = []
        content = (
            b'one LOGIN sender fixture\r\ntwo AUTHENTICATE PLAIN\r\nAHNlbmRlcgBmaXh0dXJl\r\nthree UID FETCH 1:*\r\n'
        )
        relay_commands(io.BytesIO(content), io.BytesIO(), [].append, MockState('normal'), names.append)
        self.assertEqual(names, ['LOGIN', 'AUTHENTICATE', 'continuation', 'UID'])

    def test_logs_literal_continuations_without_their_words(self):
        names = []
        content = b'four LOGIN {6}\r\nsender "alpha secret omega"\r\nfive NOOP\r\n'
        relay_commands(io.BytesIO(content), io.BytesIO(), [].append, MockState('normal'), names.append)
        self.assertEqual(names, ['LOGIN', 'continuation', 'NOOP'])

    def test_incomplete_literal_fails(self):
        with self.assertRaises(ValueError):
            self.relay(b'one APPEND Drafts {20}\r\nshort')

    def test_oversized_literal_fails(self):
        with self.assertRaises(ValueError):
            self.relay(b'one APPEND Drafts {1048577}\r\n')


if __name__ == '__main__':
    unittest.main()
