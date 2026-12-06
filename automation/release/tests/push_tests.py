import os
import subprocess
import tempfile
from pathlib import Path

import yaml

from automation.paths import REPOSITORY_ROOT
from automation.testing.guard_fixtures import GuardTestCase

WORKFLOW = REPOSITORY_ROOT / '.github/workflows/version.yml'
CARGO = '[workspace]\nmembers = ["server"]\n\n[workspace.package]\nversion = "0.1.0"\n'
LOCKFILE = 'version = 4\n\n[[package]]\nname = "raicho-server"\nversion = "0.1.0"\n'


def workflow_step(job, name):
    workflow = yaml.safe_load(WORKFLOW.read_text())
    return next(item for item in workflow['jobs'][job]['steps'] if item.get('name') == name)


class ReleasePushTests(GuardTestCase):
    def release_repository(self):
        repo = self.repo()
        repo.write('VERSION', '0.1.0\n')
        repo.write('Cargo.toml', CARGO)
        repo.write('server/Cargo.toml', '[package]\nname = "raicho-server"\nversion.workspace = true\n')
        repo.write('Cargo.lock', LOCKFILE)
        repo.write('extension/manifest.json', '{"version": "0.1.0"}\n')
        repo.write('CHANGELOG.md', '# Changelog\n')
        repo.write('README.md', 'base\n')
        repo.commit('initial')
        repo.git('tag', 'v0.1.0')
        repo.write('changelog/feature.minor.md', '### Added\n\n- A feature.\n')
        repo.commit('Merge pull request #7 from woswos/feature')
        directory = tempfile.TemporaryDirectory(prefix='raicho-release-remote-')
        self.addCleanup(directory.cleanup)
        remote = Path(directory.name) / 'remote.git'
        subprocess.run(['git', 'init', '--bare', '-q', str(remote)], check=True)
        repo.git('remote', 'add', 'origin', str(remote))
        repo.git('push', '-q', 'origin', 'HEAD:main', 'v0.1.0')
        return repo, remote, Path(directory.name)

    def run_step(self, job, name, directory, environment):
        item = workflow_step(job, name)
        full = {
            'PATH': os.environ['PATH'],
            'HOME': str(directory),
            'PYTHONPATH': str(REPOSITORY_ROOT),
            **environment,
        }
        return subprocess.run(
            ['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', item['run']],
            cwd=directory,
            env=full,
            text=True,
            capture_output=True,
            check=False,
        )

    def fold_and_bundle(self, repo, temporary, tag='v0.2.0', edit=None):
        subprocess.run(
            ['python3', '-B', '-m', 'automation.release.fold', '--write', str(repo.root)],
            cwd=repo.root,
            env={**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT)},
            check=True,
            capture_output=True,
        )
        if edit:
            edit(repo)
        result = self.run_step(
            'fold', 'Commit, tag, and bundle', repo.root, {'TAG': tag, 'RUNNER_TEMP': str(temporary)}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return temporary / 'release.bundle'

    def push(self, bundle, remote, temporary, tag='v0.2.0'):
        work = temporary / 'push'
        work.mkdir(exist_ok=True)
        environment = {'BUNDLE': str(bundle), 'TAG': tag, 'REMOTE': str(remote), 'RELEASE_TOKEN': 'unused'}
        return self.run_step('push', 'Push the release', work, environment)

    def remote_ref(self, remote, reference):
        result = subprocess.run(
            ['git', '--git-dir', str(remote), 'rev-parse', '--verify', '-q', reference],
            capture_output=True,
            text=True,
            check=False,
        )
        return result.stdout.strip()

    def test_the_release_commit_holds_only_the_release_files(self):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary, edit=lambda repo: repo.write('README.md', 'stray\n'))
        changed = subprocess.run(
            ['git', 'show', '--name-status', '--format=%s', 'HEAD'],
            cwd=repo.root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.split('\n')
        self.assertEqual(changed[0], 'chore(release): v0.2.0')
        self.assertEqual(
            sorted(line for line in changed[1:] if line),
            sorted(
                [
                    'M\tCHANGELOG.md',
                    'M\tCargo.lock',
                    'M\tCargo.toml',
                    'M\tVERSION',
                    'M\textension/manifest.json',
                    'D\tchangelog/feature.minor.md',
                ]
            ),
        )
        self.assertTrue(bundle.exists())

    def test_a_good_bundle_reaches_main_and_the_tag(self):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary)
        result = self.push(bundle, remote, temporary)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.remote_ref(remote, 'refs/heads/main'), repo.head())
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0^{commit}'), repo.head())

    def test_a_moved_main_is_refused(self):
        repo, remote, temporary = self.release_repository()
        base = repo.head()
        other = self.repo()
        other.git('fetch', '-q', str(remote), 'main')
        other.git('checkout', '-q', '-B', 'main', 'FETCH_HEAD')
        other.write('later.txt', 'later\n')
        other.commit('Merge pull request #8 from woswos/later')
        other.git('push', '-q', str(remote), 'HEAD:main')
        bundle = self.fold_and_bundle(repo, temporary)
        moved = self.remote_ref(remote, 'refs/heads/main')
        self.assertNotEqual(moved, base)
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.remote_ref(remote, 'refs/heads/main'), moved)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_a_commit_with_other_files_is_refused(self):
        repo, remote, temporary = self.release_repository()

        def sneak(repo):
            repo.write('README.md', 'sneaked\n')
            repo.git('add', 'README.md')

        bundle = self.fold_and_bundle(repo, temporary, edit=sneak)
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('README.md', result.stderr)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_a_tag_that_is_not_a_version_is_refused(self):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary, tag='v0.1')
        result = self.push(bundle, remote, temporary, tag='v0.1')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.1'), '')
