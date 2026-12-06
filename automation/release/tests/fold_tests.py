import os
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

from automation.paths import REPOSITORY_ROOT
from automation.release.fold import fold, report
from automation.release.version import check_product_version
from automation.testing.guard_fixtures import GuardTestCase

CARGO = '[workspace]\nmembers = ["server"]\n\n[workspace.package]\nversion = "0.1.0"\n'
SERVER = '[package]\nname = "raicho-server"\nversion.workspace = true\n'
LOCKFILE = 'version = 4\n\n[[package]]\nname = "raicho-server"\nversion = "0.1.0"\n'
MANIFEST = '{"manifest_version": 2, "version": "0.1.0"}\n'
PREAMBLE = '# Changelog\n\nNotable changes to Raicho.\n'
OLDER = '## [0.0.9] - 2026-01-01\n\n### Added\n\n- Something old.\n'
TODAY = '2026-12-06'


class FoldTests(GuardTestCase):
    def workspace(self, changelog=PREAMBLE + '\n' + OLDER):
        repo = self.repo()
        repo.write('VERSION', '0.1.0\n')
        repo.write('Cargo.toml', CARGO)
        repo.write('server/Cargo.toml', SERVER)
        repo.write('Cargo.lock', LOCKFILE)
        repo.write('extension/manifest.json', MANIFEST)
        repo.write('CHANGELOG.md', changelog)
        repo.commit('initial')
        return repo

    def merge(self, repo, name, text, number):
        repo.write(f'changelog/{name}', text)
        repo.commit(f'Merge pull request #{number} from woswos/{name.split(".")[0]}')

    def read(self, repo, path):
        return (repo.root / path).read_text()

    def test_no_files_folds_nothing(self):
        repo = self.workspace()
        self.assertIsNone(fold(repo.root, TODAY, write=True))
        self.assertEqual(self.read(repo, 'VERSION'), '0.1.0\n')

    def test_first_release_keeps_the_declared_version(self):
        repo = self.workspace()
        self.merge(repo, 'one.minor.md', '### Added\n\n- First feature.\n', 11)
        self.merge(repo, 'two.patch.md', '### Fixed\n\n- First fix.\n\n### Added\n\n- Second feature.\n', 12)
        self.assertEqual(fold(repo.root, TODAY, write=True), '0.1.0')
        self.assertEqual(
            self.read(repo, 'CHANGELOG.md'),
            PREAMBLE
            + '\n## [0.1.0] - 2026-12-06\n\n### Added\n\n- First feature. (#11)\n- Second feature. (#12)\n\n'
            + '### Fixed\n\n- First fix. (#12)\n\n'
            + OLDER,
        )
        self.assertEqual(list((repo.root / 'changelog').iterdir()), [])
        self.assertEqual(check_product_version(repo.root), [])

    def test_highest_kind_bumps_from_the_highest_tag(self):
        expectations = {'patch': '0.1.1', 'minor': '0.2.0', 'major': '1.0.0'}
        for kind, version in expectations.items():
            with self.subTest(kind=kind):
                repo = self.workspace()
                repo.git('tag', 'v0.1.0')
                self.merge(repo, 'small.patch.md', '### Fixed\n\n- A fix.\n', 20)
                if kind != 'patch':
                    self.merge(repo, f'big.{kind}.md', '### Changed\n\n- A change.\n', 21)
                self.assertEqual(fold(repo.root, TODAY, write=True), version)
                self.assertEqual(self.read(repo, 'VERSION'), f'{version}\n')
                self.assertIn(f'version = "{version}"', self.read(repo, 'Cargo.toml'))
                self.assertIn(f'version = "{version}"', self.read(repo, 'Cargo.lock'))
                self.assertIn(f'"version": "{version}"', self.read(repo, 'extension/manifest.json'))
                self.assertTrue(self.read(repo, 'CHANGELOG.md').startswith(f'{PREAMBLE}\n## [{version}] - {TODAY}'))

    def test_tags_that_are_not_versions_or_not_on_the_branch_do_not_count(self):
        repo = self.workspace()
        repo.git('tag', 'v0.1.0')
        repo.git('tag', 'vfoo')
        repo.git('checkout', '-q', '-b', 'elsewhere')
        repo.write('other.txt', 'x\n')
        repo.commit('elsewhere')
        repo.git('tag', 'v9.9.9')
        repo.git('checkout', '-q', 'main')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 30)
        self.assertEqual(fold(repo.root, TODAY, write=False), '0.1.1')

    def test_version_must_match_the_highest_tag(self):
        repo = self.workspace()
        repo.git('tag', 'v0.2.0')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 31)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=True)

    def test_dry_run_writes_nothing(self):
        repo = self.workspace()
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 32)
        self.assertEqual(fold(repo.root, TODAY, write=False), '0.1.0')
        self.assertTrue((repo.root / 'changelog/fix.patch.md').exists())
        self.assertEqual(self.read(repo, 'CHANGELOG.md'), PREAMBLE + '\n' + OLDER)

    def test_a_bullet_with_paragraphs_keeps_the_list_apart(self):
        repo = self.workspace()
        self.merge(repo, 'long.minor.md', '### Added\n\n- First.\n\n  More about it.\n- Second.\n', 71)
        fold(repo.root, TODAY, write=True)
        self.assertIn('- First. (#71)\n\n  More about it.\n\n- Second. (#71)\n', self.read(repo, 'CHANGELOG.md'))

    def test_an_existing_section_for_the_version_is_refused(self):
        repo = self.workspace(PREAMBLE + '\n## [0.1.0] - 2026-12-01\n\n### Added\n\n- Earlier.\n')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 72)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=True)

    def test_an_invalid_version_without_tags_is_refused(self):
        repo = self.workspace()
        repo.write('VERSION', '0.1\n')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 73)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=False)

    def test_a_linked_changelog_folder_is_refused(self):
        repo = self.workspace()
        outside = self.repo()
        outside.write('elsewhere/fix.patch.md', '### Fixed\n\n- A fix.\n')
        os.symlink(outside.root / 'elsewhere', repo.root / 'changelog')
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=True)
        self.assertTrue((outside.root / 'elsewhere/fix.patch.md').exists())

    def test_a_dangling_changelog_link_is_refused(self):
        repo = self.workspace()
        os.symlink('missing', repo.root / 'changelog')
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=False)

    def test_an_oversized_file_is_refused(self):
        repo = self.workspace()
        self.merge(repo, 'big.patch.md', '### Fixed\n\n- ' + 'x' * 70000 + '\n', 77)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=False)

    def test_tags_beyond_the_manifest_limit_do_not_count(self):
        repo = self.workspace()
        repo.git('tag', 'v0.1.0')
        repo.git('tag', 'v70000.0.0')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 78)
        self.assertEqual(fold(repo.root, TODAY, write=False), '0.1.1')

    def test_a_merge_subject_wins_over_a_branch_name_number(self):
        repo = self.workspace()
        repo.write('changelog/fix.patch.md', '### Fixed\n\n- A fix.\n')
        repo.commit('Merge pull request #5 from someone/fix(#99)')
        fold(repo.root, TODAY, write=True)
        self.assertIn('- A fix. (#5)', self.read(repo, 'CHANGELOG.md'))

    def test_a_renamed_file_keeps_the_number_of_its_first_merge(self):
        repo = self.workspace()
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 79)
        repo.git('mv', 'changelog/fix.patch.md', 'changelog/fix.minor.md')
        repo.commit('Merge pull request #80 from woswos/repair')
        fold(repo.root, TODAY, write=True)
        self.assertIn('- A fix. (#79)', self.read(repo, 'CHANGELOG.md'))

    def test_a_dry_run_finds_a_broken_lockfile(self):
        repo = self.workspace()
        repo.write('Cargo.lock', 'version = 4\n')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 81)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=False)

    def test_linked_release_files_are_refused(self):
        for name in ('CHANGELOG.md', 'VERSION', 'Cargo.lock', 'extension/manifest.json'):
            with self.subTest(name=name):
                repo = self.workspace()
                outside = self.repo()
                original = self.read(repo, name)
                outside.write('target', original)
                (repo.root / name).unlink()
                os.symlink(outside.root / 'target', repo.root / name)
                self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 82)
                with self.assertRaises(ValueError):
                    fold(repo.root, TODAY, write=True)
                self.assertEqual((outside.root / 'target').read_text(), original)
                self.assertTrue((repo.root / 'changelog/fix.patch.md').exists())

    def test_a_shallow_clone_is_refused(self):
        repo = self.workspace()
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 83)
        shallow = self.repo()
        shallow.git('fetch', '-q', '--depth', '1', f'file://{repo.root}', 'main')
        shallow.git('checkout', '-q', 'FETCH_HEAD')
        with self.assertRaises(ValueError):
            fold(shallow.root, TODAY, write=False)

    def test_a_blank_line_inside_a_fence_keeps_the_list_tight(self):
        repo = self.workspace()
        bullet = '- First.\n\n  ```text\n  one\n\n  two\n  ```\n'
        self.merge(
            repo, 'fence.patch.md', '### Fixed\n\n' + bullet.replace('- First.\n\n', '- First.\n') + '- Second.\n', 84
        )
        fold(repo.root, TODAY, write=True)
        self.assertIn('  ```\n- Second. (#84)\n', self.read(repo, 'CHANGELOG.md'))

    def test_a_written_number_wins_over_the_merge_number(self):
        repo = self.workspace()
        self.merge(repo, 'written.patch.md', '### Fixed\n\n- Moved from an earlier release (#27)\n- Plain fix.\n', 90)
        fold(repo.root, TODAY, write=True)
        changelog = self.read(repo, 'CHANGELOG.md')
        self.assertIn('- Moved from an earlier release (#27)\n', changelog)
        self.assertNotIn('(#27) (#90)', changelog)
        self.assertIn('- Plain fix. (#90)\n', changelog)

    def test_a_loose_nested_list_keeps_the_outer_list_tight(self):
        repo = self.workspace()
        source = '### Fixed\n\n- First.\n  - Nested one.\n\n  - Nested two.\n- Second.\n'
        self.merge(repo, 'nested.patch.md', source, 91)
        fold(repo.root, TODAY, write=True)
        self.assertIn('  - Nested two.\n- Second. (#91)\n', self.read(repo, 'CHANGELOG.md'))

    def test_a_file_that_is_not_utf8_is_named(self):
        repo = self.workspace()
        (repo.root / 'changelog').mkdir()
        (repo.root / 'changelog/latin.patch.md').write_bytes(b'### Fixed\n\n- Bad \xe9 byte.\n')
        with self.assertRaisesRegex(ValueError, 'changelog/latin.patch.md'):
            fold(repo.root, TODAY, write=False)

    def test_a_section_over_the_release_body_limit_is_refused(self):
        repo = self.workspace()
        for index in range(5):
            self.merge(repo, f'big{index}.patch.md', '### Fixed\n\n- ' + 'x' * 30000 + '\n', 100 + index)
        with self.assertRaisesRegex(ValueError, 'release'):
            fold(repo.root, TODAY, write=False)

    def test_kept_numbers_and_files_without_a_pull_request(self):
        repo = self.workspace()
        repo.write('changelog/migration.minor.md', '### Added\n\n- Moved entry. (#5)\n- Unnumbered entry.\n')
        repo.commit('docs: move entries')
        fold(repo.root, TODAY, write=True)
        self.assertIn('- Moved entry. (#5)\n- Unnumbered entry.\n', self.read(repo, 'CHANGELOG.md'))

    def test_a_reused_branch_name_takes_the_latest_number(self):
        repo = self.workspace()
        repo.git('tag', 'v0.1.0')
        self.merge(repo, 'reused.patch.md', '### Fixed\n\n- First.\n', 40)
        fold(repo.root, TODAY, write=True)
        repo.commit('chore(release): v0.1.1')
        repo.git('tag', 'v0.1.1')
        self.merge(repo, 'reused.patch.md', '### Fixed\n\n- Second.\n', 41)
        fold(repo.root, TODAY, write=True)
        self.assertIn('- Second. (#41)', self.read(repo, 'CHANGELOG.md'))

    def test_stale_versions_are_rewritten(self):
        repo = self.workspace()
        repo.git('tag', 'v0.1.0')
        repo.write('extension/other/manifest.json', MANIFEST.replace('0.1.0', '0.0.9'))
        repo.write('Cargo.lock', LOCKFILE.replace('0.1.0', '0.0.9'))
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 50)
        self.assertEqual(fold(repo.root, TODAY, write=True), '0.1.1')
        self.assertEqual(check_product_version(repo.root), [])
        self.assertIn('version = "0.1.1"', self.read(repo, 'Cargo.lock'))

    def test_invalid_input_stops_before_any_change(self):
        changelog = PREAMBLE + '\n## [Unreleased]\n\n' + OLDER
        repo = self.workspace(changelog)
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 60)
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=True)
        self.assertEqual(self.read(repo, 'CHANGELOG.md'), changelog)
        for name in ('notes.md', 'bad.minor.md'):
            with self.subTest(name=name):
                repo = self.workspace()
                self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 61)
                repo.write(f'changelog/{name}', 'Loose text.\n')
                with self.assertRaises(ValueError):
                    fold(repo.root, TODAY, write=True)
                self.assertEqual(self.read(repo, 'VERSION'), '0.1.0\n')
                self.assertEqual(self.read(repo, 'CHANGELOG.md'), PREAMBLE + '\n' + OLDER)
                self.assertTrue((repo.root / 'changelog/fix.patch.md').exists())

    def test_symbolic_links_are_refused(self):
        repo = self.workspace()
        (repo.root / 'changelog').mkdir()
        os.symlink('../CHANGELOG.md', repo.root / 'changelog/link.patch.md')
        with self.assertRaises(ValueError):
            fold(repo.root, TODAY, write=True)

    def test_report_writes_the_tag_to_the_github_output(self):
        output = self.repo().root / 'output'
        with mock.patch.dict(os.environ, {'GITHUB_OUTPUT': str(output)}):
            report('v0.2.0')
        self.assertEqual(output.read_text(), 'tag=v0.2.0\n')

    def test_the_workflow_learns_the_tag_and_reads_the_notes(self):
        repo = self.workspace()
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 70)
        environment = {**os.environ, 'PYTHONPATH': str(REPOSITORY_ROOT)}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'output'
            command = ['python3', '-B', '-m', 'automation.release.fold', '--write', str(repo.root)]
            folded = subprocess.run(
                command, env={**environment, 'GITHUB_OUTPUT': str(output)}, capture_output=True, text=True
            )
            self.assertEqual(folded.returncode, 0, folded.stderr)
            self.assertEqual(output.read_text(), 'tag=v0.1.0\n')
            again = subprocess.run(
                command, env={**environment, 'GITHUB_OUTPUT': str(output)}, capture_output=True, text=True
            )
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(output.read_text(), 'tag=v0.1.0\ntag=\n')
        notes = subprocess.run(
            ['python3', '-B', '-m', 'automation.release.notes', '0.1.0', str(repo.root / 'CHANGELOG.md')],
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertEqual(notes.returncode, 0, notes.stderr)
        self.assertEqual(notes.stdout, '### Fixed\n\n- A fix. (#70)\n')

    def test_tags_order_by_number_not_by_text(self):
        repo = self.workspace()
        repo.write('VERSION', '0.10.0\n')
        repo.commit('version')
        for tag in ('v0.2.0', 'v0.10.0', 'v1'):
            repo.git('tag', tag)
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 74)
        self.assertEqual(fold(repo.root, TODAY, write=False), '0.10.1')

    def test_a_bump_past_the_manifest_limit_is_refused(self):
        repo = self.workspace()
        repo.write('VERSION', '0.0.65535\n')
        repo.commit('version')
        repo.git('tag', 'v0.0.65535')
        self.merge(repo, 'fix.patch.md', '### Fixed\n\n- A fix.\n', 75)
        with self.assertRaisesRegex(ValueError, '65535'):
            fold(repo.root, TODAY, write=False)

    def test_a_squash_merge_subject_gives_the_number(self):
        repo = self.workspace()
        repo.write('changelog/squash.patch.md', '### Fixed\n\n- A fix.\n')
        repo.commit('fix: keep the session (#76)')
        fold(repo.root, TODAY, write=True)
        self.assertIn('- A fix. (#76)', self.read(repo, 'CHANGELOG.md'))
