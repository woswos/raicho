import json
import os

from automation.testing.guard_fixtures import GuardTestCase

DECISION = 'docs/decisions/20261018-test-decision.md'
ENTRY = '### Fixed\n\n- The status page names the build.\n'
BRANCH = 'feature/status'
EXPECTED = 'changelog/feature-status.patch.md'
PLAN = 'docs/planning/active/20261206-test-plan.md'


class ChangelogGuardTests(GuardTestCase):
    def change(self, changes, base_files=None, labels='', branch=BRANCH):
        repo = self.repo()
        repo.write('README.md', 'base\n')
        repo.write(DECISION, '# Decision\n')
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
        environment = {
            'PR_BASE_SHA': base,
            'PR_HEAD_SHA': repo.head(),
            'PR_DESCRIPTION': f'Decision: {DECISION}\n',
            'PR_LABELS': labels,
        }
        if branch is not None:
            environment['PR_HEAD_REF'] = branch
        return repo, environment

    def guard(self, changes, **options):
        repo, environment = self.change(changes, **options)
        return self.run_guard(repo, 'check_pr.py', environment)

    def assert_fails(self, result, *messages):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        for message in messages:
            self.assertIn(message, result.stderr)

    def test_the_branch_file_satisfies_the_guard(self):
        result = self.guard({'server/src/main.rs': 'fn main() {}\n', EXPECTED: ENTRY})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'changelog: {EXPECTED}', result.stdout)

    def test_every_change_needs_a_file(self):
        for path in ('server/src/main.rs', 'docs/guide.md', 'automation/tool.py'):
            with self.subTest(path=path):
                self.assert_fails(self.guard({path: 'changed\n'}), 'changelog/feature-status.<patch|minor|major>.md')

    def test_the_label_skips_the_file(self):
        result = self.guard({'server/src/main.rs': 'fn main() {}\n'}, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('skip-changelog', result.stdout)

    def test_the_label_with_a_new_file_fails(self):
        self.assert_fails(self.guard({EXPECTED: ENTRY}, labels='skip-changelog'), 'skip-changelog')

    def test_the_label_allows_a_repair(self):
        base = {'changelog/older.minor.md': ENTRY, 'VERSION': '0.1.0\n'}
        repaired = {'changelog/older.minor.md': '### Fixed\n\n- Corrected entry.\n', 'VERSION': '0.2.0\n'}
        result = self.guard(repaired, base_files=base, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)
        removed = self.guard({'changelog/older.minor.md': None}, base_files=base, labels='skip-changelog')
        self.assertEqual(removed.returncode, 0, removed.stderr)
        broken = self.guard({'changelog/older.minor.md': 'Loose text.\n'}, base_files=base, labels='skip-changelog')
        self.assert_fails(broken, 'changelog/older.minor.md')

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

    def test_an_unfolded_file_with_the_same_name_asks_for_a_rename(self):
        base = {EXPECTED: ENTRY}
        result = self.guard({EXPECTED: '### Fixed\n\n- Again.\n'}, base_files=base)
        self.assert_fails(result, 'rename the branch')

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

    def test_a_design_pull_request_carries_its_file(self):
        result = self.guard({PLAN: '# Plan\n', EXPECTED: ENTRY}, labels='design')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'changelog: {EXPECTED}', result.stdout)
        self.assert_fails(self.guard({PLAN: '# Plan\n'}, labels='design'), 'feature-status')
        stray = self.guard({PLAN: '# Plan\n', EXPECTED: ENTRY, 'docs/guide.md': 'x\n'}, labels='design')
        self.assert_fails(stray, 'non-planning paths: docs/guide.md')

    def test_the_label_outside_dependabot_names_its_approval(self):
        result = self.guard({'server/src/main.rs': 'fn main() {}\n'}, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('needs the maintainer', result.stdout)

    def test_an_oversized_file_fails(self):
        self.assert_fails(self.guard({EXPECTED: '### Fixed\n\n- ' + 'x' * 40000 + '\n'}), '32768 bytes')

    def test_a_waiting_file_of_another_kind_asks_for_a_rename(self):
        base = {'changelog/feature-status.minor.md': ENTRY}
        self.assert_fails(self.guard({EXPECTED: ENTRY}, base_files=base), 'rename the branch')

    def test_a_labeled_repair_may_change_the_kind(self):
        base = {'changelog/older.patch.md': ENTRY}
        changes = {'changelog/older.patch.md': None, 'changelog/older.minor.md': ENTRY}
        result = self.guard(changes, base_files=base, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_changelog_md_takes_no_new_sections(self):
        base = {'CHANGELOG.md': '# Changelog\n\n## [0.1.0] - 2026-12-06\n\n### Added\n\n- Old.\n'}
        for heading in ('## [Unreleased]', '## [0.2.0] - 2026-12-07'):
            with self.subTest(heading=heading):
                changed = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'] + f'\n{heading}\n\n- New.\n'}
                self.assert_fails(self.guard(changed, base_files=base), 'CHANGELOG.md')
        reworded = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'].replace('Old.', 'Older.')}
        self.assertEqual(self.guard(reworded, base_files=base).returncode, 0)

    def test_a_design_pull_request_needs_a_plan_and_an_added_file(self):
        self.assert_fails(self.guard({EXPECTED: ENTRY}, labels='design'), 'at least one plan')
        base = {'changelog/older.patch.md': ENTRY}
        deleted = self.guard(
            {PLAN: '# Plan\n', 'changelog/older.patch.md': None}, base_files=base, labels='design,skip-changelog'
        )
        self.assert_fails(deleted, 'changelog/older.patch.md')

    def test_dependabot_carries_the_label_without_a_note(self):
        repo, environment = self.change({'Cargo.lock': 'updated\n'})
        repo.write(
            'event.json',
            json.dumps(
                {
                    'pull_request': {
                        'body': f'Decision: {DECISION}',
                        'labels': [{'name': 'skip-changelog'}],
                        'user': {'login': 'dependabot[bot]'},
                        'base': {'sha': environment['PR_BASE_SHA']},
                        'head': {'sha': environment['PR_HEAD_SHA'], 'ref': 'dependabot/cargo/serde-1.0.1'},
                    }
                }
            ),
        )
        result = self.run_guard(repo, 'check_pr.py', {'GITHUB_EVENT_PATH': str(repo.root / 'event.json')})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('skipped via skip-changelog label', result.stdout)
        self.assertNotIn('needs the maintainer', result.stdout)

    def stale_branch(self, main_changes, branch_changes, labels='', base_files=None):
        repo, environment = self.change({'README.md': 'fork\n'}, base_files=base_files, labels=labels)
        fork = repo.head()
        for name, content in main_changes.items():
            if content is None:
                (repo.root / name).unlink()
            else:
                repo.write(name, content)
        repo.commit('main moves on')
        main = repo.head()
        repo.git('checkout', '-q', '-b', 'feature/status', fork)
        for name, content in branch_changes.items():
            if content is None:
                (repo.root / name).unlink()
            else:
                repo.write(name, content)
        repo.commit('branch work')
        environment['PR_BASE_SHA'] = main
        environment['PR_HEAD_SHA'] = repo.head()
        return self.run_guard(repo, 'check_pr.py', environment)

    def test_sections_compare_against_the_merge_base(self):
        changelog = '# Changelog\n\n## [Unreleased]\n\n- Old.\n'
        result = self.stale_branch(
            {'CHANGELOG.md': '# Changelog\n'},
            {'CHANGELOG.md': changelog.replace('Old.', 'Older.'), EXPECTED: ENTRY},
            base_files={'CHANGELOG.md': changelog},
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_repair_cannot_bring_back_a_folded_entry(self):
        result = self.stale_branch(
            {'changelog/older.patch.md': None},
            {'changelog/older.patch.md': None, 'changelog/older.minor.md': ENTRY, 'automation/tool.py': 'x\n'},
            labels='skip-changelog',
            base_files={'changelog/older.patch.md': ENTRY},
        )
        self.assert_fails(result, 'already released')

    def test_correcting_a_release_date_is_no_new_section(self):
        base = {'CHANGELOG.md': '# Changelog\n\n## [0.1.0] - 2026-12-06\n\n### Added\n\n- Old.\n'}
        corrected = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'].replace('2026-12-06', '2026-12-07')}
        self.assertEqual(self.guard(corrected, base_files=base).returncode, 0)
