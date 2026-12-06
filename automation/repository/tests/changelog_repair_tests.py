import json
import os

from automation.testing.changelog_fixtures import DECISION, ENTRY, EXPECTED, PLAN, ChangelogGuardTestCase


class ChangelogRepairTests(ChangelogGuardTestCase):
    def test_the_label_skips_the_file_and_names_its_approval(self):
        result = self.guard({'server/src/main.rs': 'fn main() {}\n'}, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('skipped via skip-changelog label', result.stdout)
        self.assertIn('needs the maintainer', result.stdout)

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

    def test_a_labeled_repair_may_change_the_kind(self):
        base = {'changelog/older.patch.md': ENTRY}
        changes = {'changelog/older.patch.md': None, 'changelog/older.minor.md': ENTRY}
        result = self.guard(changes, base_files=base, labels='skip-changelog')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_one_deleted_file_covers_one_renamed_file(self):
        base = {'changelog/older.patch.md': ENTRY}
        changes = {
            'changelog/older.patch.md': None,
            'changelog/older.minor.md': ENTRY,
            'changelog/older.major.md': ENTRY,
        }
        result = self.guard(changes, base_files=base, labels='skip-changelog')
        self.assert_fails(result, 'changelog/older.m')

    def test_a_labeled_repair_cannot_replace_the_folder(self):
        base = {'changelog/older.minor.md': ENTRY}
        repo, environment = self.change({'changelog/older.minor.md': None}, base_files=base, labels='skip-changelog')
        (repo.root / 'changelog').rmdir()
        repo.write('changelog', 'not a folder\n')
        repo.commit()
        environment['PR_HEAD_SHA'] = repo.head()
        self.assert_fails(self.run_guard(repo, 'check_pr.py', environment), "'changelog'")

    def test_a_design_pull_request_carries_its_file(self):
        result = self.guard({PLAN: '# Plan\n', EXPECTED: ENTRY}, labels='design')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f'changelog: {EXPECTED}', result.stdout)
        self.assert_fails(self.guard({PLAN: '# Plan\n'}, labels='design'), 'feature-status')
        stray = self.guard({PLAN: '# Plan\n', EXPECTED: ENTRY, 'docs/guide.md': 'x\n'}, labels='design')
        self.assert_fails(stray, "non-planning paths: 'docs/guide.md'")

    def test_a_design_pull_request_needs_a_plan_and_an_added_file(self):
        self.assert_fails(self.guard({EXPECTED: ENTRY}, labels='design'), 'at least one plan')
        base = {'changelog/older.patch.md': ENTRY}
        deleted = self.guard(
            {PLAN: '# Plan\n', 'changelog/older.patch.md': None}, base_files=base, labels='design,skip-changelog'
        )
        self.assert_fails(deleted, 'changelog/older.patch.md')

    def test_changelog_md_takes_no_new_sections(self):
        base = {'CHANGELOG.md': '# Changelog\n\n## [0.1.0] - 2026-12-06\n\n### Added\n\n- Old.\n'}
        for heading in ('## [Unreleased]', '## [0.2.0] - 2026-12-07', '## [0.1.0] - 2026-12-08'):
            with self.subTest(heading=heading):
                changed = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'] + f'\n{heading}\n\n- New.\n'}
                self.assert_fails(self.guard(changed, base_files=base), 'CHANGELOG.md')
        reworded = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'].replace('Old.', 'Older.')}
        self.assertEqual(self.guard(reworded, base_files=base).returncode, 0)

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

    def test_a_repair_cannot_edit_a_file_the_base_released(self):
        result = self.stale_branch(
            {'changelog/older.patch.md': None},
            {'changelog/older.patch.md': '### Fixed\n\n- Reworded.\n', 'automation/tool.py': 'x\n'},
            labels='skip-changelog',
            base_files={'changelog/older.patch.md': ENTRY},
        )
        self.assert_fails(result, 'already released')

    def test_changelog_md_keeps_its_version_sections(self):
        base = {
            'CHANGELOG.md': '# Changelog\n\n## [0.2.0] - 2026-12-07\n\n- New.\n\n## [0.1.0] - 2026-12-06\n\n- Old.\n'
        }
        removed = base['CHANGELOG.md'].split('## [0.1.0]')[0]
        demoted = base['CHANGELOG.md'].replace('## [0.1.0]', '### [0.1.0]')
        for reason, text in (('removed', removed), ('demoted', demoted)):
            with self.subTest(reason=reason):
                self.assert_fails(self.guard({EXPECTED: ENTRY, 'CHANGELOG.md': text}, base_files=base), '0.1.0')

    def test_correcting_a_release_date_is_no_new_section(self):
        base = {'CHANGELOG.md': '# Changelog\n\n## [0.1.0] - 2026-12-06\n\n### Added\n\n- Old.\n'}
        corrected = {EXPECTED: ENTRY, 'CHANGELOG.md': base['CHANGELOG.md'].replace('2026-12-06', '2026-12-07')}
        self.assertEqual(self.guard(corrected, base_files=base).returncode, 0)

    def test_a_repair_cannot_revive_a_folded_file_under_a_reused_name(self):
        result = self.stale_branch(
            {'changelog/older.patch.md': None, 'changelog/older.minor.md': ENTRY},
            {'changelog/older.patch.md': None, 'changelog/older.major.md': ENTRY, 'automation/tool.py': 'x\n'},
            labels='skip-changelog',
            base_files={'changelog/older.patch.md': ENTRY},
        )
        self.assert_fails(result, 'already released')

    def test_changelog_md_cannot_be_deleted_or_linked(self):
        base = {'CHANGELOG.md': '# Changelog\n'}
        self.assert_fails(self.guard({EXPECTED: ENTRY, 'CHANGELOG.md': None}, base_files=base), 'CHANGELOG.md')
        repo, environment = self.change({EXPECTED: ENTRY}, base_files=base)
        (repo.root / 'CHANGELOG.md').unlink()
        os.symlink('README.md', repo.root / 'CHANGELOG.md')
        repo.commit()
        environment['PR_HEAD_SHA'] = repo.head()
        self.assert_fails(self.run_guard(repo, 'check_pr.py', environment), 'CHANGELOG.md')
