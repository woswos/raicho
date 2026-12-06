"""Keep shared skills loadable by every agent.

Agents discover a skill by its directory and read only the name and description
frontmatter, so each skill is a flat directory with one SKILL.md whose name
matches the directory.
"""

import re
import sys
import unicodedata
from pathlib import Path

import yaml

from automation.paths import REPOSITORY_ROOT

SKILL_NAME = r'[a-z0-9]+(?:-[a-z0-9]+)*'


RESOLVER = yaml.resolver.Resolver()
# A YAML 1.2 loader reads these plain values as numbers, booleans, or null, while PyYAML's 1.1 resolver may not.
CORE_SCHEMA_VALUE = re.compile(
    r'[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?|0o[0-7]+|0x[0-9a-fA-F]+'
    r'|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)|null|Null|NULL|~|true|True|TRUE|false|False|FALSE'
)


def frontmatter_value(key, value, lines):
    # Agent loaders read these fields with simpler parsers, so only single-line plain or quoted strings pass.
    if not isinstance(value, yaml.ScalarEvent) or value.anchor or value.tag or value.style not in (None, "'", '"'):
        raise ValueError('use a plain or quoted single-line scalar without anchors or tags')
    if not key.start_mark.line == value.start_mark.line == value.end_mark.line:
        raise ValueError('put the value on one line with its key')
    if lines[value.end_mark.line][value.end_mark.column :].strip():
        raise ValueError('remove the comment after the value')
    if value.style is None:
        resolved = RESOLVER.resolve(yaml.ScalarNode, value.value, (True, False))
        if resolved != yaml.resolver.BaseResolver.DEFAULT_SCALAR_TAG or CORE_SCHEMA_VALUE.fullmatch(value.value):
            raise ValueError('expected a string scalar')
    # Control characters and Unicode line or paragraph separators split a value that loaders read as one line.
    if any(unicodedata.category(character) in ('Cc', 'Zl', 'Zp') for character in value.value):
        raise ValueError('remove the escaped control character from the value')
    return value.value


def read_frontmatter(text):
    try:
        events = list(yaml.parse(text, Loader=yaml.SafeLoader))
    except yaml.YAMLError as error:
        raise ValueError(f'invalid YAML frontmatter: {error}') from None
    body = events[3:-3]
    if len(events) < 6 or not isinstance(events[2], yaml.MappingStartEvent):
        raise ValueError('frontmatter must be a block mapping')
    if events[2].flow_style or events[2].tag or events[2].anchor or events[1].explicit or events[-2].explicit:
        raise ValueError('frontmatter must be a plain block mapping')
    lines = text.split('\n')
    metadata = {}
    if len(body) % 2 or not isinstance(events[-3], yaml.MappingEndEvent):
        raise ValueError('use plain or quoted single-line scalars as values')
    for key, value in zip(body[::2], body[1::2], strict=True):
        name = key.value if isinstance(key, yaml.ScalarEvent) and key.style is None and not key.anchor else None
        if name not in ('name', 'description') or name in metadata or key.tag or key.start_mark.column:
            raise ValueError('unsupported or duplicate frontmatter field')
        if lines[key.end_mark.line][key.end_mark.column : key.end_mark.column + 1] != ':':
            raise ValueError('put the colon right after the field name')
        metadata[name] = frontmatter_value(key, value, lines)
    return metadata


def inspect_skill(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('skills root must contain only regular skill directories')
    if not re.fullmatch(SKILL_NAME, directory.name):
        raise ValueError('invalid skill directory name')
    entries = list(directory.iterdir())
    path = directory / 'SKILL.md'
    if entries != [path] or path.is_symlink() or not path.is_file():
        raise ValueError('each flat skill directory must contain only SKILL.md')
    text = path.read_text()
    # splitlines also breaks at control characters, which would hide them from the YAML reader.
    lines = text.split('\n')
    if not lines or lines[0] != '---':
        raise ValueError('missing YAML frontmatter opening delimiter')
    try:
        closing = lines.index('---', 1)
    except ValueError:
        raise ValueError('missing YAML frontmatter closing delimiter') from None
    frontmatter = '\n'.join(lines[1:closing])
    # read_text turns carriage returns into newlines, and PyYAML also breaks lines at these characters, so its line
    # numbers would no longer match the frontmatter lines.
    if any(character in frontmatter for character in '\x85\u2028\u2029'):
        raise ValueError('use only newline line breaks in the frontmatter')
    metadata = read_frontmatter(frontmatter)
    if metadata.get('name') != directory.name:
        raise ValueError('frontmatter name must match directory')
    if not metadata.get('description', '').strip():
        raise ValueError('description must be a nonempty string')


def check_skills(root):
    root = Path(root)
    failures = []
    try:
        directories = sorted((root / '.agents' / 'skills').iterdir())
        if not directories:
            failures.append('shared skills directory is empty')
        for directory in directories:
            try:
                inspect_skill(directory)
            except (OSError, ValueError) as error:
                failures.append(f'{directory.name}: {error}')
    except OSError as error:
        failures.append(str(error))
    return failures


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    failures = check_skills(root)
    for failure in failures:
        print(f'FAIL: {failure}', file=sys.stderr)
    if failures:
        return 1
    print('skills check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
