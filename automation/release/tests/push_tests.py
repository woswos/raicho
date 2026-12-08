import os
import subprocess
import tempfile
from pathlib import Path

import yaml

from automation.paths import REPOSITORY_ROOT
from automation.release.changelog_files import check_release_lines
from automation.testing.guard_fixtures import GuardTestCase

WORKFLOW = REPOSITORY_ROOT / '.github/workflows/version.yml'
CARGO = (
    '[workspace]\nmembers = ["server"]\n\n[workspace.package]\nversion = "0.1.0"\n\n'
    '[workspace.dependencies.helper]\nversion = "0.0.9"\n'
)
LOCKFILE = (
    'version = 4\n\n[[package]]\nname = "example"\nversion = "1.0.0"\n'
    'source = "registry+https://github.com/rust-lang/crates.io-index"\n\n'
    '[[package]]\nname = "helper"\nversion = "0.0.9"\n'
    'source = "registry+https://github.com/rust-lang/crates.io-index"\n\n'
    '[[package]]\nname = "raicho-server"\nversion = "0.1.0"\n'
)
SECTION_REFUSAL = 'must hold exactly the entries of the deleted changelog files'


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
        repo.write('extension/manifest.json', '{\n  "manifest_version": 2,\n  "version": "0.1.0"\n}\n')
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
            # GitHub runs a step without a shell setting as bash -e, so the step sets pipefail itself.
            ['bash', '--noprofile', '--norc', '-e', '-c', item['run']],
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
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('main moved', result.stdout)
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
        for tag in ('v0.1', 'v65536.0.0'):
            with self.subTest(tag=tag):
                repo, remote, temporary = self.release_repository()
                bundle = self.fold_and_bundle(repo, temporary)
                result = self.push(bundle, remote, temporary, tag=tag)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('is not a version tag', result.stdout + result.stderr)
                self.assertEqual(self.remote_ref(remote, f'refs/tags/{tag}'), '')

    def assert_refused(self, edit, message):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary, edit=edit)
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn(message, result.stdout + result.stderr)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_other_changes_inside_the_release_files_are_refused(self):
        cases = {
            'Cargo.toml': lambda text: text + '\n[patch.crates-io]\nserde = { path = "../serde" }\n',
            'extension/manifest.json': lambda text: text.replace(
                '"version"', '"update_url": "https://example.com",\n  "version"'
            ),
            'Cargo.lock': lambda text: text.replace('name = "raicho-server"', 'name = "raicho-other"'),
        }
        for name, change in cases.items():
            with self.subTest(name=name):

                def edit(repo, name=name, change=change):
                    repo.write(name, change((repo.root / name).read_text()))

                self.assert_refused(edit, name)

    def test_a_version_that_does_not_match_the_tag_is_refused(self):
        self.assert_refused(lambda repo: repo.write('VERSION', '9.9.9\n'), 'VERSION')

    def test_removed_changelog_lines_are_refused(self):
        self.assert_refused(lambda repo: repo.write('CHANGELOG.md', ''), 'CHANGELOG.md')

    def test_a_merge_commit_is_refused(self):
        repo, remote, temporary = self.release_repository()
        self.fold_and_bundle(repo, temporary)

        def output(*arguments):
            return subprocess.check_output(['git', *arguments], cwd=repo.root, text=True).strip()

        parent = output('rev-parse', 'HEAD~1')
        side = output('commit-tree', output('rev-parse', 'HEAD~1^{tree}'), '-m', 'side')
        merged = output('commit-tree', output('rev-parse', 'HEAD^{tree}'), '-p', parent, '-p', side, '-m', 'merged')
        repo.git('update-ref', 'refs/heads/main', merged)
        repo.git('tag', '-f', '-a', 'v0.2.0', merged, '-m', 'v0.2.0')
        bundle = temporary / 'merged.bundle'
        repo.git('bundle', 'create', str(bundle), 'refs/heads/main', 'refs/tags/v0.2.0', f'^{parent}')
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('one parent', result.stdout + result.stderr)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_notes_are_collected_only_for_missing_releases(self):
        repo, remote, temporary = self.release_repository()
        self.fold_and_bundle(repo, temporary)
        # The mock GitHub CLI lists one release, for v0.1.0.
        environment = {
            'RUNNER_TEMP': str(temporary),
            'PATH': self.mock_gh(temporary, '[ "$1 $2" = "release list" ] && echo v0.1.0\n'),
            'GITHUB_OUTPUT': str(temporary / 'output'),
            'GITHUB_REPOSITORY': 'woswos/raicho',
        }
        result = self.run_step('notes', 'Collect the notes', repo.root, environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(path.name for path in (temporary / 'notes').iterdir()), ['v0.2.0.md'])
        self.assertIn('A feature. (#7)', (temporary / 'notes/v0.2.0.md').read_text())
        self.assertEqual((temporary / 'output').read_text(), 'count=1\nfailed=0\n')

    def test_the_version_must_be_the_next_step_from_main(self):
        def far_future(repo):
            for name in ('VERSION', 'Cargo.toml', 'Cargo.lock', 'extension/manifest.json'):
                repo.write(name, (repo.root / name).read_text().replace('0.2.0', '7.0.0'))

        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary, tag='v7.0.0', edit=far_future)
        result = self.push(bundle, remote, temporary, tag='v7.0.0')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('next version', result.stdout + result.stderr)

    def test_only_the_version_the_fold_picks_is_accepted(self):
        # Before the first release the fold keeps main's version, and a patch file after it bumps only the patch.
        for first, folded in ((True, '0.1.0'), (False, '0.1.1')):
            with self.subTest(folded=folded):
                repo, remote, temporary = self.release_repository()
                if first:
                    repo.git('tag', '-d', 'v0.1.0')
                    repo.git('push', '-q', 'origin', ':refs/tags/v0.1.0')
                else:
                    repo.git('mv', 'changelog/feature.minor.md', 'changelog/feature.patch.md')
                    repo.commit('patch')
                    repo.git('push', '-q', 'origin', 'HEAD:main')

                def bump(repo, folded=folded):
                    for name in ('VERSION', 'Cargo.toml', 'Cargo.lock', 'extension/manifest.json'):
                        repo.write(name, (repo.root / name).read_text().replace(folded, '0.2.0'))

                result = self.push(self.fold_and_bundle(repo, temporary, edit=bump), remote, temporary)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(f'which is {folded}', result.stdout + result.stderr)

    def test_a_version_file_with_crlf_on_main_passes(self):
        repo, remote, temporary = self.release_repository()
        repo.write('VERSION', '0.1.0\r\n')
        repo.commit('crlf')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_deletions_must_bring_changelog_lines(self):
        def drop_entries(repo):
            repo.git('checkout', 'HEAD', '--', 'CHANGELOG.md')

        self.assert_refused(drop_entries, 'CHANGELOG.md')

    def test_only_changelog_files_at_the_top_may_be_deleted(self):
        repo, remote, temporary = self.release_repository()
        repo.write('changelog/nested/old.patch.md', '### Fixed\n\n- Old.\n')
        repo.commit('Merge pull request #9 from woswos/nested')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        # Only a tampered fold deletes a nested file, because the real fold refuses a nested folder.
        repo.git('rm', '-q', 'changelog/nested/old.patch.md')
        bundle = self.fold_and_bundle(repo, temporary)
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('changelog/nested/old.patch.md', result.stdout + result.stderr)

    def test_a_line_that_looks_like_a_diff_header_is_checked(self):
        self.assert_refused(
            lambda repo: repo.write('Cargo.toml', (repo.root / 'Cargo.toml').read_text() + '++ b/evil\n'), 'Cargo.toml'
        )

    def test_an_added_version_line_without_a_removed_one_is_refused(self):
        def append(repo):
            repo.write('Cargo.lock', (repo.root / 'Cargo.lock').read_text() + 'version = "0.2.0"\n')

        self.assert_refused(append, 'Cargo.lock')

    def test_a_merge_after_the_main_fetch_takes_the_notice_path(self):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary)
        work = temporary / 'push'
        work.mkdir(exist_ok=True)
        hook = remote / 'hooks/pre-receive'
        # The remote takes a newer main just before it would accept the release push.
        other = self.repo()
        other.git('fetch', '-q', str(remote), 'main')
        other.git('checkout', '-q', '-B', 'main', 'FETCH_HEAD')
        other.write('later.txt', 'later\n')
        other.commit('Merge pull request #8 from woswos/later')
        newer = other.head()
        other.git('push', '-q', str(remote), 'HEAD:refs/heads/later')
        quarantine = 'env -u GIT_QUARANTINE_PATH -u GIT_OBJECT_DIRECTORY -u GIT_ALTERNATE_OBJECT_DIRECTORIES'
        hook.write_text(f'#!/bin/sh\n{quarantine} git update-ref refs/heads/main {newer}\nexit 1\n')
        hook.chmod(0o755)
        environment = {'BUNDLE': str(bundle), 'TAG': 'v0.2.0', 'REMOTE': str(remote), 'RELEASE_TOKEN': 'unused'}
        result = self.run_step('push', 'Push the release', work, environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('main moved', result.stdout)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_a_failing_github_query_stops_the_notes(self):
        repo, remote, temporary = self.release_repository()
        self.fold_and_bundle(repo, temporary)
        environment = {
            'RUNNER_TEMP': str(temporary),
            'PATH': self.mock_gh(temporary, 'echo "HTTP 502: Bad Gateway" >&2\nexit 1\n'),
            'GITHUB_OUTPUT': str(temporary / 'output'),
            'GITHUB_REPOSITORY': 'woswos/raicho',
        }
        result = self.run_step('notes', 'Collect the notes', repo.root, environment)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('502', result.stdout + result.stderr)

    def test_a_binary_looking_versioned_file_is_refused(self):
        self.assert_refused(
            lambda repo: repo.write('Cargo.toml', (repo.root / 'Cargo.toml').read_text() + 'x\x00y\n'), 'Cargo.toml'
        )

    def test_a_version_on_main_that_is_not_a_version_is_refused(self):
        # The fold refuses such a VERSION itself, so the release commit is made by hand.
        repo, remote, temporary = self.release_repository()
        repo.write('VERSION', '0.1.0 + 1\n')
        repo.commit('Merge pull request #9 from woswos/broken')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        repo.write('VERSION', '0.2.0\n')
        step = self.run_step(
            'fold', 'Commit, tag, and bundle', repo.root, {'TAG': 'v0.2.0', 'RUNNER_TEMP': str(temporary)}
        )
        self.assertEqual(step.returncode, 0, step.stderr)
        result = self.push(temporary / 'release.bundle', remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('VERSION on main', result.stdout + result.stderr)
        self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def rebundle(self, repo, temporary, author='raicho-release <raicho-release@users.noreply.github.com>'):
        repo.git('commit', '-q', '--amend', '--no-edit', f'--author={author}')
        repo.git('tag', '-f', '-a', 'v0.2.0', '-m', 'v0.2.0')
        bundle = temporary / 'amended.bundle'
        repo.git('bundle', 'create', str(bundle), 'refs/heads/main', 'refs/tags/v0.2.0', '^HEAD~1')
        return bundle

    def test_a_release_commit_by_someone_else_is_refused(self):
        repo, remote, temporary = self.release_repository()
        self.fold_and_bundle(repo, temporary)
        bundle = self.rebundle(repo, temporary, author='Someone <someone@example.com>')
        result = self.push(bundle, remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('raicho-release', result.stdout + result.stderr)

    def test_a_missing_bundle_is_refused(self):
        repo, remote, temporary = self.release_repository()
        result = self.push(temporary / 'missing.bundle', remote, temporary)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('bundle', result.stdout + result.stderr)

    def test_a_dependency_version_cannot_move(self):
        # 1.0.0 is newer than main's version, and 0.0.9 is older, so neither may become the release version.
        for name, old in (('Cargo.lock', '1.0.0'), ('Cargo.lock', '0.0.9'), ('Cargo.toml', '0.0.9')):
            with self.subTest(name=name, old=old):

                def bump_dependency(repo, name=name, old=old):
                    text = (repo.root / name).read_text()
                    repo.write(name, text.replace(f'version = "{old}"', 'version = "0.2.0"'))

                self.assert_refused(bump_dependency, name)

    def test_every_versioned_file_holds_the_new_version(self):
        for name in ('Cargo.toml', 'Cargo.lock', 'extension/manifest.json'):
            with self.subTest(name=name):
                self.assert_refused(lambda repo, name=name: repo.git('checkout', 'HEAD', '--', name), name)

    def test_a_mode_change_is_refused(self):
        self.assert_refused(lambda repo: (repo.root / 'CHANGELOG.md').chmod(0o755), 'mode')

    def test_a_non_version_tag_does_not_count_as_a_release(self):
        repo, remote, temporary = self.release_repository()
        repo.git('push', '-q', 'origin', 'HEAD:refs/tags/vfoo')
        bundle = self.fold_and_bundle(repo, temporary)
        result = self.push(bundle, remote, temporary)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_tag_off_main_or_out_of_range_does_not_block_the_first_release(self):
        # The fold reads neither as a release, so the push must not either.
        for tag, on_main in (('v0.5.0', False), ('v70000.0.0', True)):
            with self.subTest(tag=tag):
                repo, remote, temporary = self.release_repository()
                repo.git('tag', '-d', 'v0.1.0')
                repo.git('push', '-q', 'origin', ':refs/tags/v0.1.0')
                side = subprocess.check_output(
                    ['git', 'commit-tree', 'HEAD^{tree}', '-p', 'HEAD', '-m', 'side'], cwd=repo.root, text=True
                ).strip()
                repo.git('push', '-q', 'origin', f'{"HEAD" if on_main else side}:refs/tags/{tag}')
                bundle = self.fold_and_bundle(repo, temporary, tag='v0.1.0')
                result = self.push(bundle, remote, temporary, tag='v0.1.0')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotEqual(self.remote_ref(remote, 'refs/tags/v0.1.0'), '')

    def mock_gh(self, temporary, script):
        bin_directory = temporary / 'bin'
        bin_directory.mkdir(exist_ok=True)
        mock = bin_directory / 'gh'
        mock.write_text('#!/bin/sh\n' + script)
        mock.chmod(0o755)
        return f'{bin_directory}:{os.environ["PATH"]}'

    def test_one_tag_without_notes_does_not_stall_the_others(self):
        repo, remote, temporary = self.release_repository()
        self.fold_and_bundle(repo, temporary)
        path = self.mock_gh(temporary, 'exit 0\n')
        environment = {
            'RUNNER_TEMP': str(temporary),
            'PATH': path,
            'GITHUB_OUTPUT': str(temporary / 'output'),
            'GITHUB_REPOSITORY': 'woswos/raicho',
        }
        result = self.run_step('notes', 'Collect the notes', repo.root, environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('v0.1.0', result.stdout + result.stderr)
        self.assertEqual(sorted(path.name for path in (temporary / 'notes').iterdir()), ['v0.2.0.md'])
        self.assertEqual((temporary / 'output').read_text(), 'count=1\nfailed=1\n')

    def test_publish_skips_existing_releases_and_continues_after_a_failure(self):
        repo, remote, temporary = self.release_repository()
        bundle = self.fold_and_bundle(repo, temporary)
        self.assertEqual(self.push(bundle, remote, temporary).returncode, 0)
        repo.git('push', '-q', 'origin', 'HEAD~1:refs/tags/v0.1.1')
        notes = temporary / 'publish-notes'
        notes.mkdir()
        for tag in ('v0.1.0', 'v0.1.1', 'v0.2.0'):
            (notes / f'{tag}.md').write_text('- Notes.\n')
        log = temporary / 'gh.log'
        script = f'echo "$*" >> {log}\n[ "$1 $2" = "release list" ] && echo v0.1.0\n[ "$3" != v0.1.1 ]\n'
        path = self.mock_gh(temporary, script)
        work = temporary / 'publish'
        work.mkdir()
        environment = {
            'NOTES': str(notes),
            'REMOTE': str(remote),
            'PATH': path,
            'GITHUB_REPOSITORY': 'woswos/raicho',
            'GITHUB_STEP_SUMMARY': str(temporary / 'summary'),
        }
        result = self.run_step('publish', 'Publish the releases', work, environment)
        self.assertEqual(result.returncode, 1, result.stderr)
        calls = log.read_text()
        self.assertNotIn('release create v0.1.0', calls)
        self.assertIn('release create v0.2.0', calls)
        self.assertIn('--latest=true', calls.split('release create v0.2.0')[1].splitlines()[0])

    def test_an_older_release_does_not_take_latest(self):
        repo, remote, temporary = self.release_repository()
        self.assertEqual(self.push(self.fold_and_bundle(repo, temporary), remote, temporary).returncode, 0)
        repo.git('push', '-q', 'origin', 'HEAD~1:refs/tags/v0.1.1')
        notes = temporary / 'publish-notes'
        notes.mkdir()
        (notes / 'v0.1.1.md').write_text('- Notes.\n')
        log = temporary / 'gh.log'
        path = self.mock_gh(temporary, f'echo "$*" >> {log}\n[ "$1 $2" = "release list" ] && echo v0.2.0\nexit 0\n')
        work = temporary / 'publish'
        work.mkdir()
        environment = {
            'NOTES': str(notes),
            'REMOTE': str(remote),
            'PATH': path,
            'GITHUB_REPOSITORY': 'woswos/raicho',
            'GITHUB_STEP_SUMMARY': str(temporary / 'summary'),
        }
        result = self.run_step('publish', 'Publish the releases', work, environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('release create v0.1.1', log.read_text())
        self.assertIn('--latest=false', log.read_text())

    def test_notes_that_cannot_be_read_back_stop_the_tag(self):
        repo, remote, temporary = self.release_repository()
        subprocess.run(
            ['python3', '-B', '-m', 'automation.release.fold', '--write', str(repo.root)],
            env={**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT)},
            check=True,
            capture_output=True,
        )
        head = repo.head()
        # An unclosed comment above the new section hides it from the notes reader.
        repo.write(
            'CHANGELOG.md',
            (repo.root / 'CHANGELOG.md').read_text().replace('# Changelog\n', '# Changelog\n\n<!--\n', 1),
        )
        result = self.run_step('fold', 'Read the notes back', repo.root, {'TAG': 'v0.2.0'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('0.2.0', result.stderr)
        self.assertEqual(repo.head(), head)

    def test_changelog_additions_must_be_one_new_section(self):
        cases = {
            'a second hunk': lambda text: text + '\nExtra text.\n',
            'another version': lambda text: text.replace('## [0.2.0]', '## [0.3.0]'),
            'raw HTML': lambda text: text.replace('- A feature.', '- A feature. <img src=x>'),
            'a relative link': lambda text: text.replace('- A feature.', '- A [feature](../x.md).'),
            'a link after a code span': lambda text: text.replace('- A feature.', '- A `x` [feature](x.md).'),
        }
        for reason, change in cases.items():
            with self.subTest(reason=reason):

                def edit(repo, change=change):
                    repo.write('CHANGELOG.md', change((repo.root / 'CHANGELOG.md').read_text()))

                self.assert_refused(edit, 'CHANGELOG.md')

    def release_with_files(self, files):
        repo, remote, temporary = self.release_repository()
        for name, text in files.items():
            repo.write(f'changelog/{name}', text)
        repo.commit('Merge pull request #8 from woswos/more')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        return repo, remote, temporary

    def test_code_spans_and_absolute_links_pass_the_changelog_check(self):
        entry = '### Added\n\n- A `a < b` [feature](https://example.com).\n'
        repo, remote, temporary = self.release_with_files({'feature.minor.md': entry})
        result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('- A `a < b` [feature](https://example.com). (#7)', (repo.root / 'CHANGELOG.md').read_text())

    def test_the_section_must_hold_exactly_the_folded_entries(self):
        cases = {
            'a dropped bullet': ('- A feature. (#7)\n', ''),
            'a changed bullet': ('- A feature. (#7)', '- A better feature. (#7)'),
            'a changed continuation line': ('  over two lines. (#8)', '  over three lines. (#8)'),
            'an extra bullet': ('- A feature. (#7)', '- A feature. (#7)\n- An extra feature.'),
            'a changed line that starts with a hash': ('  #123 fixed. (#8)', '  #124 fixed. (#8)'),
            'a changed fenced line that starts with a hash': ('  # a comment', '  # another comment'),
        }
        for reason, (old, new) in cases.items():
            with self.subTest(reason=reason):

                def edit(repo, old=old, new=new):
                    text = (repo.root / 'CHANGELOG.md').read_text()
                    self.assertIn(old, text)
                    repo.write('CHANGELOG.md', text.replace(old, new, 1))

                repo, remote, temporary = self.release_with_files(
                    {
                        'fix.patch.md': '### Fixed\n\n- A fix\n  over two lines.\n- Another fix\n  #123 fixed.\n'
                        '- An example:\n\n  ```text\n  # a comment\n  ```\n'
                    }
                )
                result = self.push(self.fold_and_bundle(repo, temporary, edit=edit), remote, temporary)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn(SECTION_REFUSAL, result.stdout + result.stderr)
                self.assertEqual(self.remote_ref(remote, 'refs/tags/v0.2.0'), '')

    def test_entries_the_fold_rewrites_still_match(self):
        # The fold drops carriage returns, heading variants, and trailing no-break spaces, and keeps a number the
        # bullet already carries.
        repo, remote, temporary = self.release_with_files(
            {
                'crlf.patch.md': '### Fixed\r\n\r\n- A fix\r\n  with CRLF.\r\n',
                'closed.patch.md': '### Security ###\n\n- Already numbered. (#3)\n',
                'indented.patch.md': '   ### Changed\n\n- Under an indented heading.\n ### Removed\n\n- After it.\n',
                'nbsp.patch.md': '### Fixed\n\n- Ends in no-break spaces\u00a0\u00a0\n',
            }
        )
        result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('- Already numbered. (#3)\n', (repo.root / 'CHANGELOG.md').read_text())

    def test_code_the_fold_keeps_passes_the_changelog_check(self):
        entry = '### Added\n\n- Accept ``Vec<u8>`` values.\n- An example:\n\n  ```text\n  a < b\n  ```\n'
        repo, remote, temporary = self.release_repository()
        repo.write('changelog/feature.minor.md', entry)
        repo.commit('entry')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_versioned_files_keep_their_own_layout(self):
        registry = 'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
        for name, old, new in (
            ('Cargo.toml', 'version = "0.1.0"', 'version="0.1.0"'),
            ('Cargo.toml', '[workspace.package]\n', '[workspace.package]  \n'),
            ('Cargo.lock', registry, registry + 'dependencies = [\n "raicho-server 0.1.0",\n]\n'),
            ('Cargo.lock', registry, registry + 'dependencies = [\n "raicho-server 0.1.0", # the server\n]\n'),
            (
                'Cargo.lock',
                'name = "raicho-server"\nversion = "0.1.0"\n',
                'name = "raicho-server"\nversion = "0.1.0" # own\n\n[[package]]\nname = "user"\nversion = "2.0.0"\n'
                + registry
                + 'dependencies = [\n "raicho-server 0.1.0",\n]\n',
            ),
            ('extension/manifest.json', '"version": "0.1.0"', '"version":"0.1.0"'),
        ):
            with self.subTest(name=name):
                repo, remote, temporary = self.release_repository()
                repo.write(name, (repo.root / name).read_text().replace(old, new))
                repo.commit('spacing')
                repo.git('push', '-q', 'origin', 'HEAD:main')
                result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_the_reader_and_the_push_agree_on_changelog_lines(self):
        # The reader runs at pull request time and the push at release time, so a line only one of them refuses
        # would stop every release until a repair.
        cases = (
            (['  More text.'], True),
            (['  Uses `a < b` and ``a`<b`` here.'], True),
            (['  See [docs](https://example.com/a) and <https://example.com/b>.'], True),
            (['  ```text', '  a < b', '  ```'], True),
            (['  Keep a < b.'], False),
            (['  See [a](https://example.com "<b>").'], False),
            (['  See [docs](https://example.com/a](b)).'], False),
            ([' '], False),
            (['lazy line.'], False),
            (['  ```text', ' ', '  ```'], False),
            (['  ```text', '  open', '- Second:', '  ```', '  a < b', '  ```'], False),
            (['  ````text', '  ```', '  a < b', '  ````'], True),
            (['  ````text', '  ```', '  ````'], True),
            (['  ```text', '- Second: <b>bold</b>', '  ```'], False),
            (['  ```text', '  open'], False),
            (['  ```text', '  a', '  ```\t'], True),
        )
        for lines, accepted in cases:
            with self.subTest(lines=lines):
                items = [['- A feature.']]
                for line in lines:
                    if line.startswith('- '):
                        items.append([line])
                    else:
                        items[-1].append(line)
                try:
                    for item in items:
                        check_release_lines(item, 'changelog/feature.minor.md')
                    reader = True
                except ValueError:
                    reader = False

                def insert(repo, lines=lines):
                    changelog = (repo.root / 'CHANGELOG.md').read_text()
                    bullet = next(line for line in changelog.splitlines() if line.startswith('- A feature.'))
                    repo.write('CHANGELOG.md', changelog.replace(bullet, '\n'.join([bullet, *lines]), 1))

                if reader:
                    # Lines the reader accepts reach the section through the fold, as they would in a release.
                    entry = '\n'.join(['### Added', '', '- A feature.', *lines]) + '\n'
                    repo, remote, temporary = self.release_with_files({'feature.minor.md': entry})
                    result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
                else:
                    repo, remote, temporary = self.release_repository()
                    result = self.push(self.fold_and_bundle(repo, temporary, edit=insert), remote, temporary)
                    # The line check must refuse them, not the later comparison with the folded files.
                    self.assertNotIn(SECTION_REFUSAL, result.stdout + result.stderr)
                self.assertEqual((reader, result.returncode == 0), (accepted, accepted), result.stdout + result.stderr)

    def test_a_fence_marker_in_text_stops_the_fold_before_the_push(self):
        # The fold appends the pull request number to the paragraph's last line, so the push would not see it close.
        repo, remote, temporary = self.release_repository()
        repo.write('changelog/feature.minor.md', '### Added\n\n- Text\n      ```\n      x < y\n      ```\n')
        repo.commit('Merge pull request #8 from woswos/span')
        result = subprocess.run(
            ['python3', '-B', '-m', 'automation.release.fold', '--write', str(repo.root)],
            cwd=repo.root,
            env={**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT)},
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('fence marker', result.stderr)

    def test_a_longer_fence_holding_a_shorter_line_folds_and_pushes(self):
        repo, remote, temporary = self.release_repository()
        repo.write('changelog/feature.minor.md', '### Added\n\n- Example:\n\n  ````text\n  ```\n  a < b\n  ````\n')
        repo.commit('Merge pull request #8 from woswos/fence')
        repo.git('push', '-q', 'origin', 'HEAD:main')
        result = self.push(self.fold_and_bundle(repo, temporary), remote, temporary)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('- Example: (#7)', (repo.root / 'CHANGELOG.md').read_text())

    def test_notes_for_a_past_tag_come_from_main(self):
        # The past tags sit on merges older than the sections that CHANGELOG.md on main holds for them.
        repo, remote, temporary = self.release_repository()
        repo.write('CHANGELOG.md', '# Changelog\n\n## [0.1.0] - 2026-01-01\n\n### Added\n\n- The start.\n')
        repo.commit('history')
        self.fold_and_bundle(repo, temporary)
        environment = {
            'RUNNER_TEMP': str(temporary),
            'PATH': self.mock_gh(temporary, 'true\n'),
            'GITHUB_OUTPUT': str(temporary / 'output'),
            'GITHUB_REPOSITORY': 'woswos/raicho',
        }
        result = self.run_step('notes', 'Collect the notes', repo.root, environment)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('The start.', (temporary / 'notes/v0.1.0.md').read_text())

    def test_commit_and_tag_refuses_a_tag_that_is_not_a_version(self):
        repo, remote, temporary = self.release_repository()
        # A dirty release file shows whether a refused tag still stages anything.
        repo.write('VERSION', '0.2.0\n')
        head = repo.head()

        def identity_and_index():
            def output(*arguments):
                return subprocess.run(
                    ['git', *arguments], cwd=repo.root, capture_output=True, text=True, check=True
                ).stdout

            return output('config', '--local', '--get-regexp', '^user[.]'), output('diff', '--cached', '--name-only')

        before = identity_and_index()
        environment = {**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT)}
        for tag in ('+v1', '-v0.1.1', 'v0.1', '0.1.1', 'v0.1.1:refs/heads/main'):
            with self.subTest(tag=tag):
                result = subprocess.run(
                    ['python3', '-B', '-m', 'automation.release.commit_and_tag', tag],
                    cwd=repo.root,
                    env=environment,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 1)
                self.assertIn('the release tag must be v followed by a product version', result.stderr)
                self.assertEqual(repo.head(), head)
                self.assertEqual(identity_and_index(), before)
