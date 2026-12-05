import json
import uuid

from mailprobe.tests.profile.nss_credentials import encrypt, encryption_library

USERNAMES = ('sender', 'reader')


def write_credentials(profile):
    with encryption_library(profile) as library:
        logins = [
            {
                'id': index,
                'hostname': 'imap://mail-proxy',
                'httpRealm': 'imap://mail-proxy',
                'formSubmitURL': None,
                'usernameField': '',
                'passwordField': '',
                'encryptedUsername': encrypt(library, username),
                'encryptedPassword': encrypt(library, 'fixture'),
                'guid': '{' + str(uuid.uuid4()) + '}',
                'encType': 1,
                'timeCreated': 0,
                'timeLastUsed': 0,
                'timePasswordChanged': 0,
                'timesUsed': 0,
            }
            for index, username in enumerate(USERNAMES, start=1)
        ]
    destination = profile / 'logins.json'
    destination.write_text(json.dumps({'nextId': len(logins) + 1, 'logins': logins, 'version': 3}) + '\n')
    destination.chmod(0o600)
