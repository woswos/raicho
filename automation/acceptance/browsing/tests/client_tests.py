import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from automation.acceptance.browsing.client import DEFAULT_ORIGIN, Browser, session_cookie

TOKEN = 'a' * 64


class Recorder(BaseHTTPRequestHandler):
    requests = []

    def respond(self):
        length = int(self.headers.get('Content-Length') or 0)
        Recorder.requests.append((self.command, self.path, dict(self.headers), self.rfile.read(length)))
        if self.path == '/api/session' and self.command == 'POST':
            body = json.dumps({'authenticated': True}).encode()
            self.send_response(200)
            self.send_header('Set-Cookie', f'raicho_session={TOKEN}; Path=/; HttpOnly; SameSite=Strict; Max-Age=60')
        else:
            body = json.dumps({'error': 'unauthenticated'}).encode()
            self.send_response(401)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = respond

    def log_message(self, *_arguments):
        pass


class BrowserClientTests(unittest.TestCase):
    def setUp(self):
        Recorder.requests = []
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Recorder)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def test_login_sends_page_headers_and_later_requests_carry_the_cookie(self):
        with mock.patch.dict(os.environ, {'RAICHO_PUBLIC_ORIGIN': DEFAULT_ORIGIN}):
            browser = Browser(self.base)
        self.assertEqual(browser.sign_in('fictional password'), TOKEN)
        status, document, _ = browser.get('/api/mail/accounts')
        self.assertEqual((status, document), (401, {'error': 'unauthenticated'}))
        (_, _, login, body), (_, _, follow_up, _) = Recorder.requests
        self.assertEqual(login['Origin'], DEFAULT_ORIGIN)
        self.assertEqual(login['Sec-Fetch-Site'], 'same-origin')
        self.assertEqual(json.loads(body), {'password': 'fictional password'})
        self.assertNotIn('Origin', follow_up)
        self.assertEqual(follow_up['Cookie'], f'raicho_session={TOKEN}')

    def test_requests_name_the_configured_public_origin_and_its_cookie(self):
        with mock.patch.dict(os.environ, {'RAICHO_PUBLIC_ORIGIN': 'https://mail.raicho.test'}):
            browser = Browser(self.base)
        self.assertEqual(browser.request('POST', '/api/session', {'password': 'fictional'})[0], 200)
        ((_, _, login, _),) = Recorder.requests
        self.assertEqual(login['Origin'], 'https://mail.raicho.test')
        secure = f'__Host-raicho_session={TOKEN}; Path=/; HttpOnly; SameSite=Strict; Secure'
        self.assertEqual(session_cookie([secure], browser.cookie_name), TOKEN)

    def test_the_origin_is_normalized_as_the_server_stores_it(self):
        for configured, expected in (
            ('HTTPS://Mail.Raicho.Test:443', 'https://mail.raicho.test'),
            ('http://LOCALHOST:80', 'http://localhost'),
            ('http://localhost:9090', 'http://localhost:9090'),
            ('https://[::1]:8443', 'https://[::1]:8443'),
        ):
            with self.subTest(configured=configured), mock.patch.dict(os.environ, {'RAICHO_PUBLIC_ORIGIN': configured}):
                self.assertEqual(Browser(self.base).origin, expected)
        with mock.patch.dict(os.environ, {'RAICHO_PUBLIC_ORIGIN': 'HTTPS://mail.raicho.test'}):
            self.assertEqual(Browser(self.base).cookie_name, '__Host-raicho_session')

    def test_unprotected_or_missing_cookies_fail(self):
        for values in (
            [],
            ['other=1'],
            [f'raicho_session={TOKEN}; Path=/'],
            ['raicho_session=short; HttpOnly; SameSite=Strict'],
        ):
            with self.subTest(values=values), self.assertRaises(AssertionError):
                session_cookie(values, 'raicho_session')


if __name__ == '__main__':
    unittest.main()
