import json
import os
import urllib.error
import urllib.request

RAICHO_URL = 'http://raicho:8080'
DEFAULT_ORIGIN = 'http://localhost:8080'


class Browser:
    """A browser stand-in that keeps one session cookie and sends the page's headers."""

    def __init__(self, base=RAICHO_URL, cookie=None):
        self.base = base
        self.cookie = cookie
        # The browsing overlay passes the server's RAICHO_PUBLIC_ORIGIN, which every mutation must name.
        self.origin = public_origin(os.environ.get('RAICHO_PUBLIC_ORIGIN', DEFAULT_ORIGIN))
        self.cookie_name = '__Host-raicho_session' if self.origin.startswith('https://') else 'raicho_session'

    def request(self, method, path, body=None):
        headers = {'Accept': 'application/json'}
        if method not in ('GET', 'HEAD'):
            headers |= {'Origin': self.origin, 'Sec-Fetch-Site': 'same-origin', 'Content-Type': 'application/json'}
        if self.cookie:
            headers['Cookie'] = f'{self.cookie_name}={self.cookie}'
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(f'{self.base}{path}', data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.status, read(response), response.headers
        except urllib.error.HTTPError as error:
            return error.code, read(error), error.headers

    def get(self, path):
        return self.request('GET', path)

    def sign_in(self, password):
        status, document, headers = self.request('POST', '/api/session', {'password': password})
        assert status == 200, f'Login failed with {status}: {document}'
        self.cookie = session_cookie(headers.get_all('Set-Cookie') or [], self.cookie_name)
        return self.cookie


def public_origin(value):
    """Spells the origin as the server stores it: lowercase, without the scheme's default port."""
    origin = value.lower()
    for scheme, port in (('https://', ':443'), ('http://', ':80')):
        if origin.startswith(scheme) and origin.endswith(port):
            return origin.removesuffix(port)
    return origin


def read(response):
    body = response.read()
    return json.loads(body) if body else None


def session_cookie(values, cookie_name):
    for value in values:
        name, _, rest = value.partition('=')
        if name == cookie_name:
            token = rest.split(';', 1)[0]
            assert len(token) == 64, 'The session cookie has an unexpected format'
            assert 'HttpOnly' in value and 'SameSite=Strict' in value, 'The session cookie is not protected'
            return token
    raise AssertionError('Login set no session cookie')
