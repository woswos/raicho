import re
import socket
import socketserver
import threading

from mailprobe.tests.proxy.smtp import MESSAGE_LIMIT, read_line, write

LITERAL = re.compile(rb'\{([0-9]+)(\+)?\}\r\n$')
RESPONSE_PIECE = 65536
# Status replies end in free-form text, which may itself end in something that looks like a literal.
UNTAGGED_STATUS = re.compile(rb'^\* (?:OK|NO|BAD|BYE|PREAUTH)(?: |\r\n)', re.IGNORECASE)
APPEND = re.compile(rb'^([^ ]+) APPEND (?:"Sent"|Sent)(?: |\r\n)', re.IGNORECASE)
# Thunderbird fetches a large message it has no offline copy of in ranges such as BODY.PEEK[]<0.65536>.
PARTIAL_BODY_FETCH = re.compile(rb'^[^ ]+ (?:UID )?FETCH [^ ]+ .*BODY(?:\.PEEK)?\[\]<[0-9]+\.[0-9]+>', re.IGNORECASE)
# Only the fictional username is kept, to attribute fetches to an account. The password is never read.
LOGIN = re.compile(rb'^[^ ]+ LOGIN "?([A-Za-z0-9._-]+)"? ', re.IGNORECASE)


def read_literal(stream, size: int) -> bytes:
    if size > MESSAGE_LIMIT:
        raise ValueError('Fixture IMAP literal exceeds size limit')
    content = stream.read(size)
    if len(content) != size:
        raise ValueError('Incomplete fixture IMAP literal')
    return content


def command_name(line: bytes) -> str:
    # Authentication continuations carry credentials as one bare token.
    parts = line.split(maxsplit=2)
    if len(parts) >= 2 and parts[1].isalpha():
        return parts[1].decode('ascii').upper()
    return 'continuation'


class PendingRanges:
    """Ranged fetches by command tag, so the response relay counts each one at its completion."""

    def __init__(self):
        self.lock = threading.Lock()
        self.events = {}

    def add(self, tag: bytes, event: str) -> None:
        with self.lock:
            self.events[tag] = event

    def take(self, tag: bytes):
        with self.lock:
            return self.events.pop(tag, None)


def relay_commands(client, upstream, reply, state, pending, log=None) -> None:
    continued = False
    user = None
    while line := read_line(client):
        if log is not None:
            log('continuation' if continued else command_name(line))
        login = None if continued else LOGIN.match(line)
        if login is not None:
            user = login.group(1).decode('ascii')
        ranged = not continued and PARTIAL_BODY_FETCH.search(line) is not None
        literal = LITERAL.search(line)
        continued = literal is not None
        append = APPEND.match(line)
        if append is not None and state.setting('imap') == 'reject_sent_append':
            if literal is not None and literal.group(2):
                read_literal(client, int(literal.group(1)))
                if read_line(client) != b'\r\n':
                    raise ValueError('Invalid fixture IMAP APPEND terminator')
            reply(append.group(1) + b' NO [OVERQUOTA] Fixture rejects Sent APPEND\r\n')
            state.record('sent_append_rejected')
            continued = False
            continue
        # Registered before forwarding, so the completion can never arrive first.
        if ranged:
            pending.add(line.split(b' ', 1)[0], 'partial_body_fetch' if user is None else f'partial_body_fetch:{user}')
        write(upstream, line)
        if literal is not None:
            write(upstream, read_literal(client, int(literal.group(1))))


def relay_responses(server, reply, state, pending) -> None:
    """Relays server responses unchanged, counting a ranged fetch before its tagged completion reaches the client."""
    continued = False
    while line := server.readline():
        # Only an untagged data response, or the rest of one after a literal, can carry a literal.
        data = continued or (line.startswith(b'* ') and UNTAGGED_STATUS.match(line) is None)
        literal = LITERAL.search(line) if data else None
        continued = literal is not None
        if literal is not None:
            reply(line)
            # A literal is message data, so nothing inside it can complete a command.
            remaining = int(literal.group(1))
            while remaining > 0:
                piece = server.read(min(remaining, RESPONSE_PIECE))
                if not piece:
                    return
                reply(piece)
                remaining -= len(piece)
            continue
        parts = line.split(b' ', 2)
        event = pending.take(parts[0]) if not data and len(parts) >= 2 and parts[0] not in (b'*', b'+') else None
        if event is not None and parts[1].upper() == b'OK':
            state.record(event)
        reply(line)


class ImapHandler(socketserver.StreamRequestHandler):
    timeout = 120

    def handle(self):
        connection = self.client_address[1]

        def log(event):
            print(f'IMAP connection {connection} {event}', flush=True)

        log('open')
        try:
            self.relay(log)
        finally:
            log('closed')

    def relay(self, log):
        reply_lock = threading.Lock()

        def reply(content):
            with reply_lock:
                write(self.wfile, content)

        pending = PendingRanges()
        with socket.create_connection((self.server.upstream, 3143), timeout=120) as remote:

            def responses():
                try:
                    with remote.makefile('rb') as server:
                        relay_responses(server, reply, self.server.state, pending)
                except OSError:
                    pass
                finally:
                    self.request.shutdown(socket.SHUT_RD)

            response_thread = threading.Thread(target=responses, daemon=True)
            response_thread.start()
            try:
                with remote.makefile('wb') as upstream:
                    relay_commands(self.rfile, upstream, reply, self.server.state, pending, log)
            finally:
                remote.shutdown(socket.SHUT_RDWR)
                response_thread.join(timeout=5)
