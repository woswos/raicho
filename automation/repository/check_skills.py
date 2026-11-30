"""Keep shared skills loadable by every agent.

Agents discover a skill by its directory and read only the name and description
frontmatter, so each skill is a flat directory with one SKILL.md whose name
matches the directory.
"""

import re
import sys
from pathlib import Path

import yaml

from automation.paths import REPOSITORY_ROOT

SKILL_NAME = r'[a-z0-9]+(?:-[a-z0-9]+)*'


def frontmatter_value(node):
    # Agent loaders read these fields with simpler parsers, so only single-line plain or quoted strings pass.
    if not isinstance(node, yaml.ScalarNode) or node.style not in (None, "'", '"'):
        raise ValueError('use a plain or quoted single-line scalar')
    if node.start_mark.line != node.end_mark.line:
        raise ValueError('use a single-line scalar')
    if node.tag != 'tag:yaml.org,2002:str':
        raise ValueError('expected a string scalar')
    return node.value


def read_frontmatter(text):
    try:
        root = yaml.compose(text)
    except yaml.YAMLError as error:
        raise ValueError(f'invalid YAML frontmatter: {error}') from None
    if not isinstance(root, yaml.MappingNode) or root.flow_style:
        raise ValueError('frontmatter must be a block mapping')
    metadata = {}
    for key, value in root.value:
        name = key.value if isinstance(key, yaml.ScalarNode) else None
        if name not in ('name', 'description') or name in metadata:
            raise ValueError('unsupported or duplicate frontmatter field')
        metadata[name] = frontmatter_value(value)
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
    lines = path.read_text().splitlines()
    if not lines or lines[0] != '---':
        raise ValueError('missing YAML frontmatter opening delimiter')
    try:
        closing = lines.index('---', 1)
    except ValueError:
        raise ValueError('missing YAML frontmatter closing delimiter') from None
    metadata = read_frontmatter('\n'.join(lines[1:closing]))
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
