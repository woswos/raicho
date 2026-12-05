"""Commit a cut release, tag it, and push main and the tag together with RELEASE_TOKEN."""

import subprocess
import sys
from pathlib import Path

from automation.release.version import parse_version

# The helper reads the token from the environment, so it never reaches the arguments or .git/config.
CREDENTIAL_HELPER = (
    'credential.https://github.com.helper=!f() { echo username=x-access-token; echo "password=${RELEASE_TOKEN}"; }; f'
)
RELEASE_FILES = ('CHANGELOG.md', 'Cargo.toml', 'Cargo.lock')


def git(*arguments):
    subprocess.run(['git', *arguments], check=True)


def check_tag(tag):
    # A tag reaches git tag and git push as an argument, so anything but a version could act as an option or refspec.
    if not tag.startswith('v'):
        raise ValueError('the release tag must be v followed by a product version')
    try:
        parse_version(tag.removeprefix('v'))
    except ValueError:
        raise ValueError('the release tag must be v followed by a product version') from None


def commit_and_tag(tag):
    check_tag(tag)
    git('config', 'user.name', 'raicho-release')
    git('config', 'user.email', 'raicho-release@users.noreply.github.com')
    git('add', *RELEASE_FILES)
    if Path('extension').is_dir():
        git('add', '--update', '--', 'extension')
    git('commit', '-m', f'chore(release): {tag}')
    git('tag', '-a', tag, '-m', tag)
    git('-c', CREDENTIAL_HELPER, 'push', '--atomic', 'origin', 'HEAD:main', tag)


def main():
    if len(sys.argv) != 2:
        print('usage: python3 -B -m automation.release.commit_and_tag TAG', file=sys.stderr)
        return 1
    try:
        commit_and_tag(sys.argv[1])
    except subprocess.CalledProcessError as error:
        print(f'FAIL: git exited with status {error.returncode}', file=sys.stderr)
        return 1
    except ValueError as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
