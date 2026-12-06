"""Fold the changelog files into CHANGELOG.md and bump VERSION.

This reads the repository and, with --write, rewrites CHANGELOG.md, the
versioned files, and deletes the folded files. It never commits, tags, or
pushes, so a dry run is safe:

    python3 -B -m automation.release.fold
    python3 -B -m automation.release.fold --write
"""

import os
import stat
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.release.changelog import KINDS, PARSER, source_lines, top_headings
from automation.release.changelog_files import parse_name, read_entries
from automation.release.merge_numbers import pull_request_number
from automation.release.version import extension_manifests, format_version, parse_version, product_version
from automation.release.version_files import product_version_files

# Far below the GitHub release body limit, and far above any real entry.
MAXIMUM_FILE_BYTES = 32768
# A GitHub release body holds at most this many characters.
MAXIMUM_SECTION_CHARACTERS = 125000


def release_tags(root):
    # Only version tags that main already contains count, so a stray tag cannot move the version.
    output = subprocess.check_output(['git', 'tag', '--list', 'v*', '--merged', 'HEAD'], cwd=root, text=True)
    tags = []
    for tag in output.split():
        try:
            tags.append(parse_version(tag[1:]))
        except ValueError:
            continue
    return tags


def changelog_files(root):
    directory = root / 'changelog'
    if not os.path.lexists(directory):
        return []
    if not stat.S_ISDIR(os.lstat(directory).st_mode):
        raise ValueError('changelog must be a directory, not a link.')
    found = []
    for path in sorted(directory.iterdir()):
        kind = parse_name(path.name)[1]
        status = os.lstat(path)
        if not stat.S_ISREG(status.st_mode):
            raise ValueError(f'changelog/{path.name} must be a regular file.')
        if status.st_size > MAXIMUM_FILE_BYTES:
            raise ValueError(f'changelog/{path.name} is larger than {MAXIMUM_FILE_BYTES} bytes.')
        found.append((path, kind))
    return found


def next_version(declared, tags, kinds):
    if not tags:
        return format_version(parse_version(declared))
    highest = max(tags)
    if parse_version(declared) != highest:
        raise ValueError(f'VERSION {declared} does not match the highest release tag v{format_version(highest)}.')
    major, minor, patch = highest
    if 'major' in kinds:
        return format_version((major + 1, 0, 0))
    if 'minor' in kinds:
        return format_version((major, minor + 1, 0))
    return format_version((major, minor, patch + 1))


def is_loose(item):
    # Only the bullet's own paragraphs count, so a blank line in a fence or a nested list keeps the list tight.
    return any(token.type == 'paragraph_open' and token.level == 2 and not token.hidden for token in PARSER.parse(item))


def render_section(version, today, entries):
    parts = [f'## [{version}] - {today}']
    for kind in KINDS:
        if entries.get(kind):
            # One loose bullet makes the whole list loose, so every bullet then gets a blank line.
            separator = '\n\n' if any(is_loose(item) for item in entries[kind]) else '\n'
            parts.append(f'### {kind}\n\n' + separator.join(entries[kind]))
    return '\n\n'.join(parts)


def require_regular(root, path):
    if not stat.S_ISREG(os.lstat(path).st_mode):
        raise ValueError(f'{path.relative_to(root)} must be a regular file, not a link.')


def require_full_history(root):
    # A shallow clone hides the merges that name pull requests and the tags that set the version.
    shallow = subprocess.check_output(['git', 'rev-parse', '--is-shallow-repository'], cwd=root, text=True)
    if shallow.strip() == 'true':
        raise ValueError('The fold needs the full history and tags, but this clone is shallow.')


def insert_section(original, version, section):
    headings = top_headings(PARSER.parse(original), 'h2')
    if any(title.startswith('[Unreleased]') for line, body, title in headings):
        raise ValueError('CHANGELOG.md still has an Unreleased section. Move its entries into a changelog file.')
    if any(title.startswith(f'[{version}]') for line, body, title in headings):
        raise ValueError(f'CHANGELOG.md already has a section for {version}. Check the release tags.')
    lines = source_lines(original)
    start = headings[0][0] if headings else len(lines)
    preamble = '\n'.join(lines[:start]).rstrip('\n')
    rest = '\n'.join(lines[start:]).strip('\n')
    return '\n\n'.join(chunk for chunk in (preamble, section, rest) if chunk) + '\n'


def fold(root, today, write):
    """Return the folded version, or None when no changelog file waits."""
    files = changelog_files(root)
    if not files:
        return None
    require_full_history(root)
    for name in ('CHANGELOG.md', 'VERSION', 'Cargo.toml', 'Cargo.lock'):
        require_regular(root, root / name)
    paths = [path for path, kind in files]
    entries = {}
    for path in paths:
        relative = f'changelog/{path.name}'
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            raise ValueError(f'{relative} is not UTF-8 text.') from None
        for kind, items in read_entries(text, relative, pull_request_number(root, relative)).items():
            entries.setdefault(kind, []).extend(items)
    version = next_version(product_version(root), release_tags(root), [kind for path, kind in files])
    section = render_section(version, today, entries)
    if len(section) > MAXIMUM_SECTION_CHARACTERS:
        raise ValueError(f'The {version} section is longer than a GitHub release can hold. Fold fewer files at once.')
    changelog_path = root / 'CHANGELOG.md'
    updated = insert_section(changelog_path.read_text(encoding='utf-8'), version, section)
    # Links are refused before any versioned file is read.
    for manifest in extension_manifests(root):
        require_regular(root, root / manifest)
    versioned = product_version_files(root, version)
    if write:
        for versioned_path, versioned_text in versioned.items():
            versioned_path.write_text(versioned_text)
        changelog_path.write_text(updated, encoding='utf-8')
        for path in paths:
            path.unlink()
    return version


def report(tag):
    # The workflow commits, tags, and pushes only when the fold wrote a version.
    path = os.environ.get('GITHUB_OUTPUT')
    if path:
        with open(path, 'a', encoding='utf-8') as handle:
            handle.write(f'tag={tag}\n')


def main():
    arguments = sys.argv[1:]
    write = '--write' in arguments
    others = [argument for argument in arguments if argument != '--write']
    if len(others) > 1 or any(argument.startswith('-') for argument in others):
        print('usage: python3 -B -m automation.release.fold [--write] [ROOT]', file=sys.stderr)
        return 1
    root = Path(others[0]).resolve() if others else REPOSITORY_ROOT
    try:
        version = fold(root, datetime.now(UTC).date().isoformat(), write)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    report(f'v{version}' if write and version else '')
    if version is None:
        print('No changelog files wait, so there is nothing to fold.')
    elif write:
        print(f'Folded the changelog files into {version}.')
    else:
        print(f'Next version: {version}. Nothing was written. Pass --write to fold.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
