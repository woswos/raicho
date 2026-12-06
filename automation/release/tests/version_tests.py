import os
import subprocess
import tempfile
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.release.changelog import (
    date_changelog,
    next_version,
    parse_description_entries,
    release_notes,
    requests_minor,
    unreleased_body,
)
from automation.release.cut_release import latest_release
from automation.release.merge_numbers import numbers_in_subject
from automation.release.sections import release_section
from automation.release.version import check_product_version, parse_version
from automation.release.version_files import replace_manifest_version, replace_workspace_version
from automation.testing.guard_fixtures import GuardTestCase

CHANGELOG = """# Changelog

Notable changes.

## [Unreleased]

### Fixed

- The status page names the build.

## [0.1.0] - 2026-01-01

### Added

- Initial diagnostics.
"""

CARGO = """[workspace.package]
version = "0.1.0"
edition = "2024"
"""

MANIFEST = """{
  "manifest_version": 2,
  "name": "Raicho Connector",
  "version": "0.1.0",
  "browser_specific_settings": {
    "gecko": { "strict_min_version": "153.0" }
  }
}
"""


class VersionTests(GuardTestCase):
    def test_product_version_is_three_numeric_components(self):
        self.assertEqual(parse_version('0.1.0'), (0, 1, 0))
        self.assertEqual(parse_version('65535.0.1'), (65535, 0, 1))
        for text in ('1.2', '01.2.3', '1.2.3-dev', 'v1.2.3', '1.2.65536'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_version(text)

    def test_version_files_stay_together(self):
        repo = self.repo()
        repo.write('VERSION', '0.1.0\n')
        repo.write('Cargo.toml', CARGO)
        repo.write('extension/manifest.json', MANIFEST)
        repo.write('extension/probe/manifest.json', MANIFEST)
        repo.write('extension/tests/manifest.json', MANIFEST.replace('0.1.0', '9.9.9'))
        repo.commit()
        self.assertEqual(check_product_version(repo.root), [])
        drifted = MANIFEST.replace('"version": "0.1.0"', '"version": "0.2.0"')
        repo.write('extension/manifest.json', drifted)
        failures = check_product_version(repo.root)
        self.assertEqual(len(failures), 1)
        self.assertIn('extension/manifest.json version 0.2.0', failures[0])
        repo.write('extension/manifest.json', MANIFEST)
        repo.write('extension/probe/manifest.json', drifted)
        failures = check_product_version(repo.root)
        self.assertEqual(len(failures), 1)
        self.assertIn('extension/probe/manifest.json version 0.2.0', failures[0])

    def test_version_file_leads_the_cargo_version(self):
        repo = self.repo()
        repo.write('Cargo.toml', CARGO)
        repo.commit()
        self.assertEqual(len(check_product_version(repo.root)), 1)
        repo.write('VERSION', '0.2.0\n')
        failures = check_product_version(repo.root)
        self.assertEqual(len(failures), 1)
        self.assertIn('Cargo.toml version 0.1.0 does not match the product version 0.2.0', failures[0])
        repo.write('VERSION', '0.1.0\n')
        self.assertEqual(check_product_version(repo.root), [])

    def test_manifest_replacement_ignores_other_version_fields(self):
        updated = replace_manifest_version(MANIFEST, '0.2.0')
        self.assertIn('"version": "0.2.0"', updated)
        self.assertIn('"manifest_version": 2', updated)
        self.assertIn('"strict_min_version": "153.0"', updated)
        cargo = replace_workspace_version(CARGO, '0.2.0')
        self.assertIn('version = "0.2.0"', cargo)
        self.assertIn('edition = "2024"', cargo)

    def test_repository_declares_the_current_product_version(self):
        root = REPOSITORY_ROOT
        self.assertEqual(check_product_version(root), [])


class ChangelogTests(GuardTestCase):
    def test_description_entries_ignore_comments_placeholders_and_todos(self):
        description = """## Summary

## Changelog

<!-- ### Added
- hidden
-->

### Added | Changed | Fixed

- TODO: replace this placeholder.

### Fixed

- The diagnostics page shows the build commit
  after the version.

## Validation
"""
        parsed = parse_description_entries(description, '15')
        self.assertEqual(
            parsed,
            {'Fixed': ['- The diagnostics page shows the build commit\n  after the version. (#15)']},
        )

    def test_description_comment_is_dropped_outside_a_bullet_and_kept_inside(self):
        description = '## Changelog\n\n### Fixed\n\n<!-- for reviewers -->\n\n- The crash is gone. <!-- kept -->\n'
        self.assertEqual(
            parse_description_entries(description, 7), {'Fixed': ['- The crash is gone. <!-- kept --> (#7)']}
        )

    def test_description_suffix_follows_the_lead_text(self):
        description = (
            '## Changelog\n\n### Fixed\n\n'
            '- The crash is gone,\n  for good:\n\n  ```make\n  \t@echo ok\n  ```\n'
            '- ```text\n  no lead text\n  ```\n'
        )
        self.assertEqual(
            parse_description_entries(description, 7),
            {'Fixed': ['- The crash is gone,\n  for good: (#7)\n\n  ```make\n  \t@echo ok\n  ```']},
        )

    def test_description_bullet_must_start_at_the_margin(self):
        description = '## Changelog\n\n### Fixed\n\n  - Indented.\n- At the margin.\n'
        self.assertEqual(parse_description_entries(description, 7), {'Fixed': ['- At the margin. (#7)']})

    def test_description_collection_ends_at_a_title_heading(self):
        description = '## Changelog\n\n### Fixed\n\n- The crash is gone.\n\n# Validation\n\n- Ran the tests.\n'
        self.assertEqual(parse_description_entries(description, 7), {'Fixed': ['- The crash is gone. (#7)']})

    def test_description_entry_holds_its_whole_list_item(self):
        description = """## Changelog

### Fixed

- The page loads.

  It no longer blanks.

  - Nested detail.
* Other marker.

Free text is not an entry.

```markdown
### Added

- Example only.
```

1. Ordered items are not entries.

### Added

<!-- note -->
- Real.
  - TODO: a nested placeholder stays.
- TODO: skipped.
"""
        self.assertEqual(
            parse_description_entries(description, '7'),
            {
                'Added': ['- Real. (#7)\n  - TODO: a nested placeholder stays.'],
                'Fixed': [
                    '- The page loads. (#7)\n\n  It no longer blanks.\n\n  - Nested detail.',
                    '* Other marker. (#7)',
                ],
            },
        )

    def test_dated_changelog_keeps_a_section_that_follows_unreleased(self):
        original = '# Changelog\n\n## [Unreleased]\n\n- Old bullet.\n\nNotes\n-----\n\nKept.\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n'
        self.assertEqual(
            date_changelog(original, '0.1.1', '2026-12-01', '### Fixed\n\n- New.'),
            '# Changelog\n\n## [Unreleased]\n\n## [0.1.1] - 2026-12-01\n\n### Fixed\n\n- New.\n\n'
            'Notes\n-----\n\nKept.\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n',
        )

    def test_section_body_starts_after_a_two_line_heading(self):
        text = '[Unreleased]\n------------\n\n[0.1.0] - 2026-01-01\n--------------------\n\n- Old.\n'
        self.assertEqual(unreleased_body(text), '')
        self.assertEqual(release_notes(text, '0.1.0'), '- Old.\n')

    def test_headings_inside_code_do_not_split_sections(self):
        text = '## [Unreleased]\n\n### Notes\n\n```\n## [9.9.9]\n```\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n'
        self.assertEqual(unreleased_body(text), '### Notes\n\n```\n## [9.9.9]\n```')
        self.assertFalse(requests_minor('```\n### Added\n```', {}))
        self.assertTrue(requests_minor('### Removed\n\n- A page.', {}))
        original = '# Changelog\n\n```\n## [Unreleased]\n```\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n'
        self.assertEqual(
            date_changelog(original, '0.2.0', '2026-10-18', '### Fixed\n\n- New.'),
            '# Changelog\n\n```\n## [Unreleased]\n```\n\n## [Unreleased]\n\n## [0.2.0] - 2026-10-18\n\n'
            '### Fixed\n\n- New.\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n',
        )

    def test_unreleased_text_stops_at_the_previous_release(self):
        self.assertEqual(
            unreleased_body(CHANGELOG),
            '### Fixed\n\n- The status page names the build.',
        )
        self.assertIn('Initial diagnostics.', release_notes(CHANGELOG, '0.1.0'))
        with self.assertRaises(ValueError):
            release_notes(CHANGELOG, '0.2.0')

    def test_version_bump_follows_the_entry_kind(self):
        self.assertEqual(next_version(None, False, True), ('0.1.0', 'the first release'))
        self.assertEqual(
            next_version('0.1.0', False, False),
            ('0.1.1', 'fixes and changes only'),
        )
        self.assertEqual(
            next_version('0.1.4', True, False),
            ('0.2.0', 'something was added or removed'),
        )
        self.assertEqual(next_version('0.9.1', False, True), ('1.0.0', 'asked for by hand'))
        self.assertTrue(requests_minor('### Added\n\n- A page.', {}))
        self.assertFalse(requests_minor('### Security\n\n- A fix.', {}))
        with self.assertRaises(ValueError):
            next_version('0.0.65535', False, False)

    def test_dated_changelog_keeps_hand_written_text_and_appends_entries(self):
        original = '# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- Hand written.\n'
        parsed = parse_description_entries('## Changelog\n\n### Added\n\n- A new page.\n', '4')
        section = release_section(unreleased_body(original), parsed)
        dated = date_changelog(original, '0.2.0', '2026-10-18', section)
        self.assertIn('## [Unreleased]\n\n## [0.2.0] - 2026-10-18\n', dated)
        self.assertIn('- Hand written.', dated)
        self.assertIn('- A new page. (#4)', dated)
        self.assertTrue(dated.endswith('\n'))

    def test_release_section_merges_each_kind_under_one_heading(self):
        written = '### Added\n\n- Hand added.\n\n### Fixed\n\n- Hand fixed.'
        parsed = {'Fixed': ['- Collected fix. (#5)'], 'Added': ['- Collected page. (#4)']}
        self.assertEqual(
            release_section(written, parsed),
            '### Added\n\n- Hand added.\n- Collected page. (#4)\n\n### Fixed\n\n- Hand fixed.\n- Collected fix. (#5)',
        )

    def test_release_section_orders_kinds_and_keeps_other_text(self):
        written = 'Read the upgrade notes first.\n\n### Security\n\n- Hand security.\n\n### Notes\n\nFree text.'
        parsed = {'Added': ['- Collected page. (#4)']}
        self.assertEqual(
            release_section(written, parsed),
            'Read the upgrade notes first.\n\n### Added\n\n- Collected page. (#4)\n\n'
            '### Security\n\n- Hand security.\n\n### Notes\n\nFree text.',
        )

    def test_release_section_keeps_what_a_bullet_holds(self):
        written = '### Fixed\n\n- Parse this:\n\n  ```markdown\n  ### Changed\n  ```\n\n  - Nested.\n* Other marker.'
        self.assertEqual(
            release_section(written, {'Fixed': ['- Collected fix. (#5)']}), f'{written}\n- Collected fix. (#5)'
        )

    def test_release_section_refuses_anything_but_bullets_under_a_kind(self):
        refused = {
            'paragraph': '### Fixed\n\nExplanation.',
            'paragraph before the list': '### Fixed\n\nExplanation.\n\n- Bullet.',
            'one-line code span': '### Fixed\n\n```example```',
            'fence': '### Fixed\n\n- Bullet.\n\n~~~\n### Added\n~~~',
            'indented code after the list': '### Fixed\n\n- First.\n\n### Fixed\n\n    sample()',
            'indented code alone': '### Fixed\n\n    sample()',
            'subsection': '### Fixed\n\n- A.\n\n#### Known limitations\n\n- Still slow.',
            'ordered list': '### Fixed\n\n1. First.',
            'comment': '### Fixed\n\n<!-- note -->\n\n- Bullet.',
            'reference definition': '### Fixed\n\n- See [the report][r].\n\n[r]: https://example.com',
        }
        for name, written in refused.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'CHANGELOG.md: "### Fixed" .* only bullets'):
                release_section(written, {'Fixed': ['- Collected fix. (#5)']})

    def test_release_section_leaves_text_outside_kind_sections_alone(self):
        written = 'Intro.\n\n    ### Fixed\n\n### Notes\n\nText.\n\n    sample()\n\n### Fixed\n\n- Bullet.'
        self.assertEqual(
            release_section(written, {'Fixed': ['- Collected fix. (#5)']}),
            'Intro.\n\n    ### Fixed\n\n### Fixed\n\n- Bullet.\n- Collected fix. (#5)\n\n### Notes\n\nText.\n\n    sample()',
        )

    def test_release_section_refuses_a_bullet_away_from_the_margin(self):
        refused = {
            'indented list': '### Fixed\n\n  - Second.\n    - Child.',
            'one indented item': '### Fixed\n\n   - First.\n- Second.',
            'tab after an indented marker': '### Fixed\n\n   -\tFirst.',
        }
        for name, written in refused.items():
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'CHANGELOG.md: "### Fixed" .* left margin'):
                release_section(written, {})

    def test_release_section_keeps_written_bullets_as_they_are(self):
        written = '### Fixed\n\n- First.\n\n- Example:\n\n  ```make\n  \t@echo ok\n  ```\n* Other.\n\t- Child.'
        self.assertEqual(release_section(written, {'Fixed': ['- New. (#5)']}), f'{written}\n- New. (#5)')

    def test_release_section_joins_repeated_written_headings(self):
        written = '### Fixed\n\n- First.\n\n### Fixed\n\n- Second.'
        self.assertEqual(release_section(written, {}), '### Fixed\n\n- First.\n- Second.')
        self.assertEqual(release_section('', {}), '')

    def test_highest_tag_wins_over_tag_order(self):
        repo = self.repo()
        repo.write('README.md', 'base\n')
        repo.commit()
        repo.git('tag', 'v0.2.0')
        repo.git('tag', 'v0.10.0')
        repo.git('tag', 'v1')
        self.assertEqual(latest_release(repo.root), '0.10.0')
        self.assertEqual(numbers_in_subject('feat: add status (#12)'), ['12'])
        self.assertEqual(
            numbers_in_subject('Merge pull request #8 from example/branch'),
            ['8'],
        )

    def test_cut_release_dates_the_changelog_without_committing(self):
        repo = self.prepare_release()
        preview = self.cut(repo)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn('Next version: 0.1.1', preview.stdout)
        self.assertIn('Nothing was written', preview.stdout)
        self.assertIn('version = "0.1.0"', (repo.root / 'Cargo.toml').read_text())

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'output.txt'
            written = self.cut(repo, '--write', extra={'GITHUB_OUTPUT': str(output)})
            self.assertEqual(written.returncode, 0, written.stderr)
            self.assertIn('released=true\nversion=0.1.1\ntag=v0.1.1\n', output.read_text())
        changelog = (repo.root / 'CHANGELOG.md').read_text()
        self.assertIn('## [0.1.1] - ', changelog)
        self.assertIn('## [Unreleased]\n', changelog)
        self.assertIn('version = "0.1.1"', (repo.root / 'Cargo.toml').read_text())
        manifest = (repo.root / 'extension/manifest.json').read_text()
        self.assertIn('"version": "0.1.1"', manifest)
        status = subprocess.run(
            ['git', 'status', '--short'],
            cwd=repo.root,
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            status.stdout,
            ' M CHANGELOG.md\n M Cargo.lock\n M Cargo.toml\n M VERSION\n M extension/manifest.json\n',
        )

    def test_empty_unreleased_is_not_a_failure(self):
        repo = self.prepare_release(unreleased='')
        result = self.cut(repo, '--write')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('nothing to release', result.stdout)
        self.assertNotIn('## [0.1.1]', (repo.root / 'CHANGELOG.md').read_text())

    def test_added_entry_bumps_the_minor_version(self):
        repo = self.prepare_release(unreleased='### Added\n\n- A page.\n')
        result = self.cut(repo, '--write')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('## [0.2.0] - ', (repo.root / 'CHANGELOG.md').read_text())

    def test_major_bump_stays_manual(self):
        repo = self.prepare_release(unreleased='### Changed\n\n- A new contract.\n')
        result = self.cut(repo, '--write', '--major')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('## [1.0.0] - ', (repo.root / 'CHANGELOG.md').read_text())
        self.assertIn('version = "1.0.0"', (repo.root / 'Cargo.toml').read_text())

    def prepare_release(self, unreleased='### Fixed\n\n- A correction.\n'):
        repo = self.repo()
        body = '' if not unreleased else f'\n{unreleased}'
        repo.write(
            'CHANGELOG.md',
            f'# Changelog\n\n## [Unreleased]\n{body}\n## [0.1.0] - 2026-01-01\n\n### Added\n\n- Initial diagnostics.\n',
        )
        repo.write('Cargo.toml', '[workspace]\nmembers = ["server"]\n\n' + CARGO)
        repo.write(
            'server/Cargo.toml',
            '[package]\nname = "raicho-server"\nversion.workspace = true\n',
        )
        repo.write(
            'Cargo.lock',
            'version = 4\n\n[[package]]\nname = "raicho-server"\nversion = "0.1.0"\n',
        )
        repo.write('extension/manifest.json', MANIFEST)
        repo.write('VERSION', '0.1.0\n')
        repo.commit()
        repo.git('tag', 'v0.1.0')
        return repo

    def cut(self, repo, *arguments, extra=None):
        environment = os.environ.copy()
        for name in ('GITHUB_REPOSITORY', 'GITHUB_TOKEN', 'GH_TOKEN', 'GITHUB_OUTPUT'):
            environment.pop(name, None)
        environment['PYTHONPATH'] = str(REPOSITORY_ROOT)
        if extra:
            environment.update(extra)
        return subprocess.run(
            [
                'python3',
                '-B',
                '-m',
                'automation.release.cut_release',
                *arguments,
                str(repo.root),
            ],
            cwd=repo.root,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
