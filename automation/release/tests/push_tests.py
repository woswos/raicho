import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from automation.paths import REPOSITORY_ROOT
from automation.testing.guard_fixtures import GuardTestCase

WORKFLOWS = REPOSITORY_ROOT / '.github/workflows'
MODULE = 'automation.release.commit_and_tag'


class ReleasePushTests(GuardTestCase):
    def prepare_remote(self, reject_tags):
        repo = self.repo()
        for name in ('VERSION', 'Cargo.toml', 'Cargo.lock', 'CHANGELOG.md'):
            repo.write(name, '0.1.0\n')
        repo.commit()
        base = repo.head()
        directory = tempfile.TemporaryDirectory(prefix='raicho-release-remote-')
        self.addCleanup(directory.cleanup)
        remote = Path(directory.name)
        subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
        repo.git('remote', 'add', 'origin', str(remote))
        repo.git('push', '-q', 'origin', 'HEAD:main')
        if reject_tags:
            hook = remote / 'hooks/update'
            hook.write_text('#!/bin/sh\ncase "$1" in refs/tags/*) exit 1;; esac\n')
            hook.chmod(0o700)
        for name in ('VERSION', 'Cargo.toml', 'Cargo.lock', 'CHANGELOG.md'):
            repo.write(name, '0.1.1\n')
        return repo, remote, base

    def check_step_and_run_module(self, workflow_name, repo):
        workflow = yaml.safe_load((WORKFLOWS / workflow_name).read_text())
        step = next(step for step in workflow['jobs']['cut']['steps'] if step.get('name') == 'Commit and tag')
        # The tag reaches the script as data, never as expanded script text.
        self.assertEqual(
            step['env'], {'TAG': '${{ steps.cut.outputs.tag }}', 'RELEASE_TOKEN': '${{ secrets.RELEASE_TOKEN }}'}
        )
        self.assertEqual(step['run'], f'python3 -B -m {MODULE} "${{TAG}}"')
        return self.run_script(repo.root)

    def run_script(self, directory, environment=None, tag='v0.1.1'):
        return subprocess.run(
            [sys.executable, '-B', '-m', MODULE, tag],
            cwd=directory,
            env={**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT), **(environment or {})},
            capture_output=True,
            text=True,
            check=False,
        )

    def credential_fill(self, helper, host):
        home = tempfile.TemporaryDirectory(prefix='raicho-release-home-')
        self.addCleanup(home.cleanup)
        return subprocess.run(
            ['git', '-c', helper, 'credential', 'fill'],
            input=f'protocol=https\nhost={host}\n\n',
            env={
                'PATH': os.environ['PATH'],
                'HOME': home.name,
                'GIT_CONFIG_NOSYSTEM': '1',
                'GIT_TERMINAL_PROMPT': '0',
                'RELEASE_TOKEN': 'sample-release-token',
            },
            capture_output=True,
            text=True,
            check=False,
        )

    def test_push_offers_the_token_only_to_github(self):
        directory = tempfile.TemporaryDirectory(prefix='raicho-release-mock-')
        self.addCleanup(directory.cleanup)
        mocks = Path(directory.name)
        record = mocks / 'git.log'
        mock_git = mocks / 'git'
        mock_git.write_text(f'#!/bin/bash\nprintf "%s\\0" "$@" >> "{record}"\nprintf "\\n" >> "{record}"\n')
        mock_git.chmod(0o700)
        result = self.run_script(
            mocks, {'PATH': f'{mocks}:{os.environ["PATH"]}', 'RELEASE_TOKEN': 'sample-release-token'}
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        push = next(line.split('\0') for line in record.read_text().splitlines() if '\0push\0' in line)
        self.assertEqual(push[0], '-c')
        self.assertNotIn('sample-release-token', push[1])
        github = self.credential_fill(push[1], 'github.com')
        self.assertEqual(github.returncode, 0, github.stderr)
        self.assertIn('username=x-access-token\npassword=sample-release-token\n', github.stdout)
        other = self.credential_fill(push[1], 'example.com')
        self.assertNotIn('sample-release-token', other.stdout + other.stderr)

    def remote_commit(self, remote, ref):
        return subprocess.check_output(
            ['git', '--git-dir', str(remote), 'rev-parse', ref + '^{commit}'],
            text=True,
        ).strip()

    def test_tag_rejection_leaves_main_unchanged(self):
        for workflow in ('auto-release.yml', 'major-release.yml'):
            with self.subTest(workflow=workflow):
                repo, remote, base = self.prepare_remote(reject_tags=True)
                result = self.check_step_and_run_module(workflow, repo)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('hook declined to update refs/tags/v0.1.1', result.stderr)
                self.assertEqual(self.remote_commit(remote, 'main'), base)
                tags = subprocess.check_output(['git', '--git-dir', str(remote), 'tag', '--list'], text=True)
                self.assertEqual(tags, '')

    def test_a_tag_that_is_not_a_version_is_refused_before_any_change(self):
        for tag in ('+v1', '-v0.1.1', 'v0.1', '0.1.1', 'v0.1.1:refs/heads/main'):
            with self.subTest(tag=tag):
                repo, remote, base = self.prepare_remote(reject_tags=False)
                head = repo.head()
                result = self.run_script(repo.root, tag=tag)
                self.assertEqual(result.returncode, 1)
                self.assertIn('FAIL: the release tag must be v followed by a product version', result.stderr)
                self.assertIn(repr(tag), result.stderr)
                self.assertEqual(repo.head(), head)
                self.assertEqual(self.remote_commit(remote, 'main'), base)
                staged = subprocess.check_output(['git', 'diff', '--cached', '--name-only'], cwd=repo.root, text=True)
                self.assertEqual(staged, '')
                name = subprocess.run(
                    ['git', 'config', '--local', 'user.name'],
                    cwd=repo.root,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertNotEqual(name.stdout.strip(), 'raicho-release')

    def test_success_publishes_main_and_tag_at_same_commit(self):
        for workflow in ('auto-release.yml', 'major-release.yml'):
            with self.subTest(workflow=workflow):
                repo, remote, base = self.prepare_remote(reject_tags=False)
                result = self.check_step_and_run_module(workflow, repo)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                released = self.remote_commit(remote, 'main')
                self.assertNotEqual(released, base)
                self.assertEqual(self.remote_commit(remote, 'v0.1.1'), released)
