import re
import socket
import socketserver
import threading

from mailprobe.tests.proxy.smtp import MESSAGE_LIMIT, read_line, write

LITERAL = re.compile(rb'\{([0-9]+)(\+)?\}\r\n$')
APPEND = re.compile(rb'^([^ ]+) APPEND (?:"Sent"|Sent)(?: |\r\n)', re.IGNORECASE)
# Thunderbird fetches a large message it has no offline copy of in ranges such as BODY.PEEK[]<0.65536>.
PARTIAL_BODY_FETCH = re.compile(rb' FETCH .*BODY(?:\.PEEK)?\[\]<[0-9]+\.[0-9]+>', re.IGNORECASE)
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


def relay_commands(client, upstream, reply, state, log=None) -> None:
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
        write(upstream, line)
        # Counting after forwarding keeps the evidence file write off the request's path.
        if ranged:
            state.record('partial_body_fetch' if user is None else f'partial_body_fetch:{user}')
        if literal is not None:
            write(upstream, read_literal(client, int(literal.group(1))))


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

        with socket.create_connection((self.server.upstream, 3143), timeout=120) as remote:

            def relay_responses():
                try:
                    while content := remote.recv(65536):
                        reply(content)
                except OSError:
                    pass
                finally:
                    self.request.shutdown(socket.SHUT_RD)

            response_thread = threading.Thread(target=relay_responses, daemon=True)
            response_thread.start()
            try:
                with remote.makefile('wb') as upstream:
                    relay_commands(self.rfile, upstream, reply, self.server.state, log)
            finally:
                remote.shutdown(socket.SHUT_RDWR)
                response_thread.join(timeout=5)
