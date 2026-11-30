"""Fail when AGENTS.md stops loading the always-loaded rules.

Agents see only what AGENTS.md imports or cites, so a missing import, an import
cycle, or a citation of a moved file silently drops a rule from every session.
"""

import re
import sys
from pathlib import Path

from markdown_it import MarkdownIt

from automation.paths import REPOSITORY_ROOT

PARSER = MarkdownIt('commonmark')

REQUIRED_IMPORTS = (
    'docs/contributing/working-agreement.md',
    'docs/contributing/workflow.md',
    'docs/contributing/key-conventions.md',
    'docs/coding/coding-principles.md',
    'docs/reference/architecture.md',
)


def cited_paths(text):
    return [
        child.content
        for token in PARSER.parse(text)
        if token.type == 'inline'
        for child in token.children
        if child.type == 'code_inline'
    ]


def import_lines(text):
    lines = re.split(r'\r\n?|\n', text)
    return [
        line
        for token in PARSER.parse(text)
        if token.type in ('paragraph_open', 'heading_open')
        for line in lines[token.map[0] : token.map[1]]
        if line.startswith('@')
    ]


def citation_failures(root):
    failures = []
    for citation in cited_paths((root / 'AGENTS.md').read_text()):
        cited = citation.partition('#')[0]
        if '/' not in cited or not cited.endswith('.md'):
            continue
        candidate = Path(cited)
        if candidate.is_absolute() or '..' in candidate.parts:
            failures.append(f'instruction reference escapes repository: {cited}')
            continue
        disk = root / candidate
        if not disk.resolve().is_relative_to(root):
            failures.append(f'instruction reference escapes repository: {cited}')
        elif disk.is_symlink():
            failures.append(f'instruction file must be a regular file: {cited}')
        elif not disk.is_file():
            failures.append(f'missing instruction file: {cited}')
    return failures


def check_agent_config(root):
    root = Path(root).resolve()
    failures = []
    visited = set()

    def inspect_imports(path, ancestors=()):
        path = path.resolve()
        if path in ancestors:
            failures.append(f'instruction import cycle: {path.relative_to(root)}')
            return
        if path in visited:
            return
        visited.add(path)
        if not path.is_file():
            failures.append(f'missing instruction file: {path.relative_to(root)}')
            return
        for line in import_lines(path.read_text()):
            target = (path.parent / line[1:]).resolve()
            if not target.is_relative_to(root):
                failures.append(f'instruction reference escapes repository: {line}')
            else:
                inspect_imports(target, (*ancestors, path))

    try:
        inspect_imports(root / 'AGENTS.md')
        for relative in REQUIRED_IMPORTS:
            if (root / relative).resolve() not in visited:
                failures.append(f'AGENTS.md must reference {relative}')
        if (root / 'AGENTS.md').is_file():
            failures.extend(citation_failures(root))
        skills = root / '.agents' / 'skills'
        if skills.is_symlink() or not skills.is_dir():
            failures.append('.agents/skills must be the canonical regular directory')
    except (OSError, ValueError, RuntimeError) as error:
        failures.append(str(error))
    return failures


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    failures = check_agent_config(root)
    for failure in failures:
        print(f'FAIL: {failure}', file=sys.stderr)
    if failures:
        return 1
    print('agent-config check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
