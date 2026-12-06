from automation.paths import REPOSITORY_ROOT
from automation.release.changelog import release_notes
from automation.release.version import check_product_version, parse_version
from automation.release.version_files import replace_manifest_version, replace_workspace_version
from automation.testing.guard_fixtures import GuardTestCase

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


class ReleaseNotesTests(GuardTestCase):
    def test_notes_end_at_the_next_version(self):
        text = '# Changelog\n\n## [0.2.0] - 2026-02-01\n\n- New.\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n'
        self.assertEqual(release_notes(text, '0.2.0'), '- New.\n')
        self.assertEqual(release_notes(text, 'v0.1.0'), '- Old.\n')
        with self.assertRaises(ValueError):
            release_notes(text, '0.3.0')

    def test_two_line_headings_and_code_do_not_confuse_the_notes(self):
        setext = '[0.2.0] - 2026-02-01\n--------------------\n\n- New.\n\n[0.1.0] - 2026-01-01\n--------------------\n\n- Old.\n'
        self.assertEqual(release_notes(setext, '0.2.0'), '- New.\n')
        fenced = '## [0.2.0] - 2026-02-01\n\n```\n## [9.9.9]\n```\n\n## [0.1.0] - 2026-01-01\n\n- Old.\n'
        self.assertEqual(release_notes(fenced, '0.2.0'), '```\n## [9.9.9]\n```\n')
        with self.assertRaises(ValueError):
            release_notes(fenced, '9.9.9')
