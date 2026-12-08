import io
import unittest

from mailprobe.tests.proxy.imap import PendingRanges, relay_commands, relay_responses
from mailprobe.tests.proxy.mock_state import MockState


class ImapProxyTests(unittest.TestCase):
    def relay(self, content, mode='normal'):
        upstream = io.BytesIO()
        replies = []
        state = MockState(mode)
        relay_commands(io.BytesIO(content), upstream, replies.append, state, PendingRanges())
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

    def completed(self, commands, responses):
        pending = PendingRanges()
        state = MockState('normal')
        upstream = io.BytesIO()
        relay_commands(io.BytesIO(commands), upstream, [].append, state, pending)
        self.assertEqual(state.events, [])
        replies = []
        relay_responses(io.BytesIO(responses), replies.append, state, pending)
        self.assertEqual(upstream.getvalue(), commands)
        self.assertEqual(b''.join(replies), responses)
        return state.events

    def test_counts_partial_body_fetches_only_when_they_complete(self):
        commands = (
            b'1 UID fetch 5 (UID RFC822.SIZE BODY.PEEK[]<0.65536>)\r\n'
            b'2 UID fetch 5 (UID RFC822.SIZE BODY.PEEK[])\r\n'
            b'3 uid FETCH 5 (BODY[]<65536.65536>)\r\n'
            b'4 UID fetch 5 (BODY.PEEK[HEADER])\r\n'
            b'5 UID fetch 6 (BODY.PEEK[]<0.65536>)\r\n'
            b'6 UID SEARCH TEXT " FETCH BODY[]<0.1>"\r\n'
            b'7 FETCH 5 BODY.PEEK[]<0.65536>\r\n'
        )
        responses = b'1 OK done\r\n2 OK done\r\n3 OK done\r\n4 OK done\r\n5 NO missing\r\n6 OK done\r\n7 OK done\r\n'
        self.assertEqual(self.completed(commands, responses), ['partial_body_fetch'] * 3)

    def test_attributes_partial_body_fetches_to_the_logged_in_user(self):
        commands = (
            b'1 login "reader" "fixture"\r\n'
            b'2 select "INBOX"\r\n'
            b'3 UID fetch 2 (UID RFC822.SIZE BODY.PEEK[]<0.65536>)\r\n'
        )
        responses = b'1 OK logged in\r\n2 OK selected\r\n3 OK fetched\r\n'
        self.assertEqual(self.completed(commands, responses), ['partial_body_fetch:reader'])

    def test_counts_a_range_before_forwarding_its_completion_and_skips_literals(self):
        literal = b'\r\n3 OK not a completion\r\n' + b'x' * 40
        responses = (
            b'* 2 FETCH (UID 2 BODY[]<0> {'
            + str(len(literal)).encode()
            + b'}\r\n'
            + literal
            + b')\r\n3 OK UID FETCH completed\r\n'
        )
        forwarded_when_recorded = []
        replies = []

        class RecordingState(MockState):
            def record(self, event):
                forwarded_when_recorded.append(b''.join(replies))
                super().record(event)

        pending = PendingRanges()
        state = RecordingState('normal')
        relay_commands(io.BytesIO(b'3 UID fetch 2 (BODY.PEEK[]<0.65536>)\r\n'), io.BytesIO(), [].append, state, pending)
        relay_responses(io.BytesIO(responses), replies.append, state, pending)
        self.assertEqual(state.events, ['partial_body_fetch'])
        self.assertEqual(forwarded_when_recorded, [responses[: responses.index(b'3 OK UID')]])
        self.assertEqual(b''.join(replies), responses)

    def test_status_text_ending_in_braces_is_not_a_literal(self):
        commands = b'2 UID fetch 2 (BODY.PEEK[]<0.65536>)\r\n'
        responses = b'1 OK done {3}\r\n* OK [ALERT] note {2}\r\n+ go {4}\r\n2 OK UID FETCH completed\r\n'
        self.assertEqual(self.completed(commands, responses), ['partial_body_fetch'])

    def test_a_data_response_can_carry_several_literals(self):
        commands = b'2 UID fetch 2 (BODY.PEEK[]<0.65536>)\r\n'
        responses = b'* 1 FETCH (BODY[1] {14}\r\n2 OK not done BODY[2] {4}\r\n2 OK)\r\n2 OK UID FETCH completed\r\n'
        self.assertEqual(self.completed(commands, responses), ['partial_body_fetch'])

    def test_registers_a_range_before_forwarding_its_request(self):
        pending = PendingRanges()
        registered_when_forwarded = []

        class Upstream(io.BytesIO):
            def write(self, content):
                registered_when_forwarded.append(pending.take(b'7') is not None)
                return super().write(content)

        relay_commands(
            io.BytesIO(b'7 UID fetch 2 (BODY.PEEK[]<0.65536>)\r\n'), Upstream(), [].append, MockState('normal'), pending
        )
        self.assertEqual(registered_when_forwarded, [True])

    def test_forwards_normal_sent_append(self):
        content = b'one APPEND Sent {4}\r\nbody\r\ntwo NOOP\r\n'
        self.assertEqual(self.relay(content)[0], content)

    def test_logs_command_names_without_arguments_or_credentials(self):
        names = []
        content = (
            b'one LOGIN sender fixture\r\ntwo AUTHENTICATE PLAIN\r\nAHNlbmRlcgBmaXh0dXJl\r\nthree UID FETCH 1:*\r\n'
        )
        relay_commands(io.BytesIO(content), io.BytesIO(), [].append, MockState('normal'), PendingRanges(), names.append)
        self.assertEqual(names, ['LOGIN', 'AUTHENTICATE', 'continuation', 'UID'])

    def test_logs_literal_continuations_without_their_words(self):
        names = []
        content = b'four LOGIN {6}\r\nsender "alpha secret omega"\r\nfive NOOP\r\n'
        relay_commands(io.BytesIO(content), io.BytesIO(), [].append, MockState('normal'), PendingRanges(), names.append)
        self.assertEqual(names, ['LOGIN', 'continuation', 'NOOP'])

    def test_incomplete_literal_fails(self):
        with self.assertRaises(ValueError):
            self.relay(b'one APPEND Drafts {20}\r\nshort')

    def test_oversized_literal_fails(self):
        with self.assertRaises(ValueError):
            self.relay(b'one APPEND Drafts {1048577}\r\n')


if __name__ == '__main__':
    unittest.main()
