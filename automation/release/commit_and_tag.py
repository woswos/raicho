"""Commit a folded release and tag it, without pushing.

The push happens in a separate workflow job that holds RELEASE_TOKEN and runs
no repository code, so this module never sees the token.
"""

import subprocess
import sys
from pathlib import Path

from automation.release.version import extension_manifests, parse_version

RELEASE_FILES = ('VERSION', 'CHANGELOG.md', 'Cargo.toml', 'Cargo.lock')


def git(*arguments):
    subprocess.run(['git', *arguments], check=True)


def check_tag(tag):
    # A tag reaches git tag and git push as an argument, so anything but a version could act as an option or refspec.
    refusal = ValueError(f'the release tag must be v followed by a product version, not {tag!r}')
    if not tag.startswith('v'):
        raise refusal
    try:
        parse_version(tag.removeprefix('v'))
    except ValueError:
        raise refusal from None


def commit_and_tag(tag):
    check_tag(tag)
    git('config', 'user.name', 'raicho-release')
    git('config', 'user.email', 'raicho-release@users.noreply.github.com')
    # Only the files the fold writes, so a stray change to another file never reaches main.
    git('add', '--', *RELEASE_FILES, *extension_manifests(Path.cwd()))
    git('add', '--update', '--', 'changelog')
    git('commit', '-m', f'chore(release): {tag}')
    git('tag', '-a', tag, '-m', tag)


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
