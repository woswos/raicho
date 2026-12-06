import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.repository.check_agent_config import REQUIRED_IMPORTS

# Fixture repositories sit on main, so a pull request from them adds this changelog file.
MAIN_CHANGELOG = {'changelog/main.patch.md': '### Fixed\n\n- A fix.\n'}

CLEARED_ENVIRONMENT = (
    'GITHUB_EVENT_PATH',
    'PR_DESCRIPTION',
    'PR_LABELS',
    'PR_BASE_SHA',
    'PR_HEAD_SHA',
    'PR_HEAD_REF',
)


def module_name(script):
    return f'automation.repository.{Path(script).stem}'


class TemporaryRepo:
    def __init__(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.email', 'guards@example.com')
        self.git('config', 'user.name', 'Guard Tests')
        hooks = self.root / '.githooks'
        hooks.mkdir()
        self.git('config', 'core.hooksPath', str(hooks))
        self.git('config', 'commit.gpgsign', 'false')

    def git(self, *arguments):
        subprocess.run(
            ['git', *arguments],
            cwd=self.root,
            check=True,
            capture_output=True,
        )

    def write(self, relative, text):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self, message='test'):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def head(self):
        completed = subprocess.run(
            ['git', 'rev-parse', 'HEAD'],
            cwd=self.root,
            check=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        return completed.stdout.strip()

    def cleanup(self):
        self.directory.cleanup()


class GuardTestCase(unittest.TestCase):
    def repo(self):
        temporary = TemporaryRepo()
        self.addCleanup(temporary.cleanup)
        return temporary

    def instructions(self):
        repo = self.repo()
        citation = 'docs/contributing/git-and-pull-requests.md'
        lines = ['# Test', '']
        lines.extend(f'@{item}' for item in REQUIRED_IMPORTS)
        lines.extend(['', f'- Git: `{citation}`', ''])
        repo.write('AGENTS.md', '\n'.join(lines))
        for item in (*REQUIRED_IMPORTS, citation):
            repo.write(item, 'ok\n')
        (repo.root / '.agents' / 'skills').mkdir(parents=True)
        return repo

    def run_guard(self, repo, script, extra):
        command = ['python3', '-B', '-m', module_name(script), str(repo.root)]
        return self.run_command(command, repo.root, extra)

    def install_guards(self, repo):
        source = REPOSITORY_ROOT / 'automation'
        directory = repo.root / 'automation'
        directory.mkdir(exist_ok=True)
        for name in ('__init__.py', 'paths.py'):
            shutil.copy2(source / name, directory / name)
        for name in ('repository', 'release'):
            shutil.copytree(
                source / name,
                directory / name,
                ignore=shutil.ignore_patterns('tests', '__pycache__'),
            )
        # The size guard reads the generator's output names, so the guards need that module too.
        (repo.root / 'protocol' / 'generator').mkdir(parents=True, exist_ok=True)
        for name in ('protocol/__init__.py', 'protocol/generator/__init__.py', 'protocol/generator/outputs.py'):
            shutil.copy2(REPOSITORY_ROOT / name, repo.root / name)

    def run_guard_cli(self, repo, script, extra, directory, arguments=()):
        command = ['python3', '-B', '-m', module_name(script), *arguments]
        return self.run_command(command, directory, {**extra, 'PYTHONPATH': str(repo.root)})

    def pull_request(self, changes, base_files=None):
        repo = self.repo()
        repo.write('README.md', 'base\n')
        for path, content in (base_files or {}).items():
            repo.write(path, content)
        repo.commit()
        base = repo.head()
        for path, content in changes.items():
            if content is None:
                (repo.root / path).unlink()
            else:
                repo.write(path, content)
        repo.commit()
        return repo, {'PR_BASE_SHA': base, 'PR_HEAD_SHA': repo.head()}

    def run_command(self, command, directory, extra):
        environment = os.environ.copy()
        for name in CLEARED_ENVIRONMENT:
            environment.pop(name, None)
        environment['PYTHONPATH'] = str(REPOSITORY_ROOT)
        environment.update(extra)
        return subprocess.run(
            command,
            cwd=directory,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
