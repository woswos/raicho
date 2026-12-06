import os

from automation.testing.changelog_fixtures import ENTRY, EXPECTED, ChangelogGuardTestCase


class ChangelogGuardTests(ChangelogGuardTestCase):
    def test_the_branch_file_satisfies_the_guard(self):
        result = self.guard({'server/src/main.rs': 'fn main() {}\n', EXPECTED: ENTRY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'changelog: {EXPECTED}', result.stdout)

    def test_every_change_needs_a_file(self):
        for path in ('server/src/main.rs', 'docs/guide.md', 'automation/tool.py'):
            with self.subTest(path=path):
                self.assert_fails(self.guard({path: 'changed\n'}), 'changelog/feature-status.<patch|minor|major>.md')

    def test_a_wrong_name_names_the_expected_path(self):
        self.assert_fails(self.guard({'changelog/other.patch.md': ENTRY}), 'changelog/feature-status.')

    def test_two_files_fail(self):
        changes = {EXPECTED: ENTRY, 'changelog/feature-status.minor.md': ENTRY}
        self.assert_fails(self.guard(changes), 'exactly one')

    def test_changing_another_file_fails(self):
        base = {'changelog/older.minor.md': ENTRY}
        modified = {EXPECTED: ENTRY, 'changelog/older.minor.md': '### Fixed\n\n- Other.\n'}
        self.assert_fails(self.guard(modified, base_files=base), 'changelog/older.minor.md')
        deleted = {EXPECTED: ENTRY, 'changelog/older.minor.md': None}
        self.assert_fails(self.guard(deleted, base_files=base), 'changelog/older.minor.md')

    def test_version_changes_belong_to_the_release_commit(self):
        result = self.guard({EXPECTED: ENTRY, 'VERSION': '0.2.0\n'}, base_files={'VERSION': '0.1.0\n'})
        self.assert_fails(result, 'VERSION')

    def test_invalid_content_fails(self):
        self.assert_fails(self.guard({EXPECTED: 'Loose text.\n'}), EXPECTED)
        self.assert_fails(self.guard({EXPECTED: '### Fixed\n\n- See [guide](../docs/guide.md).\n'}), 'absolute URL')

    def test_a_symbolic_link_fails(self):
        repo, environment = self.change({'README.md': 'changed\n'})
        (repo.root / 'changelog').mkdir()
        os.symlink('../README.md', repo.root / EXPECTED)
        repo.commit()
        environment['PR_HEAD_SHA'] = repo.head()
        self.assert_fails(self.run_guard(repo, 'check_pr.py', environment), 'regular file')

    def test_slashes_in_branch_names_become_dashes(self):
        result = self.guard({'changelog/a-b-c.minor.md': ENTRY}, branch='a/b/c')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unsafe_or_missing_branch_names_fail(self):
        self.assert_fails(self.guard({EXPECTED: ENTRY}, branch='feature<x>'), 'rename the branch')
        self.assert_fails(self.guard({EXPECTED: ENTRY}, branch='x' * 101), 'rename the branch')

    def test_a_detached_head_without_a_branch_fails(self):
        repo, environment = self.change({EXPECTED: ENTRY}, branch=None)
        repo.git('checkout', '-q', '--detach')
        self.assert_fails(self.run_guard(repo, 'check_pr.py', environment), 'PR_HEAD_REF')

    def test_the_current_branch_names_the_file_locally(self):
        result = self.guard({'changelog/main.patch.md': ENTRY}, branch=None)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_stacked_base_needs_only_its_own_file(self):
        repo, environment = self.change({'changelog/lower.minor.md': ENTRY}, branch='lower')
        environment['PR_BASE_SHA'] = repo.head()
        repo.write('changelog/upper.patch.md', ENTRY)
        repo.commit()
        environment['PR_HEAD_SHA'] = repo.head()
        environment['PR_HEAD_REF'] = 'upper'
        result = self.run_guard(repo, 'check_pr.py', environment)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_an_oversized_file_fails(self):
        self.assert_fails(self.guard({EXPECTED: '### Fixed\n\n- ' + 'x' * 40000 + '\n'}), '32768 bytes')

    def test_a_waiting_file_with_the_same_stem_asks_for_a_rename(self):
        for waiting in (EXPECTED, 'changelog/feature-status.minor.md'):
            with self.subTest(waiting=waiting):
                result = self.guard({EXPECTED: '### Fixed\n\n- Again.\n'}, base_files={waiting: ENTRY})
                self.assert_fails(result, 'rename the branch')
