import posixpath
import re
import subprocess
import unittest

import yaml
from markdown_it import MarkdownIt

from automation.paths import REPOSITORY_ROOT
from automation.repository.dependency_updates import DECISION_RECORD, is_dependency_file

CONFIGURATION = REPOSITORY_ROOT / '.github/dependabot.yml'
RUNBOOK = REPOSITORY_ROOT / 'docs/operations/dependency-updates.md'
ROOT_DEPENDENCY_FILES = {
    'cargo': 'Cargo.lock',
    'npm': 'package-lock.json',
    'github-actions': '.github/workflows',
}
DIGEST_FROM = re.compile(r'^FROM (?:--\S+ +)*\S+@sha256:[0-9a-f]{64}', re.MULTILINE)


def tracked_files():
    output = subprocess.run(['git', 'ls-files'], cwd=REPOSITORY_ROOT, capture_output=True, text=True, check=True).stdout
    return output.split()


def directory_of(path):
    return '/' + posixpath.dirname(path) if posixpath.dirname(path) else '/'


def code_spans(path):
    spans = set()
    for token in MarkdownIt('commonmark').parse(path.read_text()):
        for child in token.children or []:
            if child.type == 'code_inline':
                spans.add(child.content)
    return spans


class DependabotCoverageTests(unittest.TestCase):
    def setUp(self):
        self.configuration = yaml.safe_load(CONFIGURATION.read_text())
        self.updates = {entry['package-ecosystem']: entry for entry in self.configuration['updates']}

    def directories(self, ecosystem):
        entry = self.updates[ecosystem]
        return set(entry.get('directories', [entry.get('directory')]))

    def test_every_lockfile_and_workflow_directory_has_its_ecosystem(self):
        for ecosystem, path in ROOT_DEPENDENCY_FILES.items():
            with self.subTest(ecosystem=ecosystem):
                self.assertTrue((REPOSITORY_ROOT / path).exists())
                self.assertEqual(self.directories(ecosystem), {'/'})
        self.assertEqual(self.directories('pip'), {'/automation/tooling'})

    def test_every_digest_pinned_dockerfile_is_updated(self):
        dockerfiles = [
            path
            for path in tracked_files()
            if path.rsplit('/', 1)[-1] == 'Dockerfile' and DIGEST_FROM.search((REPOSITORY_ROOT / path).read_text())
        ]
        self.assertTrue(dockerfiles)
        expected = {directory_of(path) for path in dockerfiles}
        self.assertEqual(self.directories('docker'), expected)

    def test_every_file_dependabot_edits_keeps_the_guard_exemption(self):
        directories = {ecosystem: self.directories(ecosystem) for ecosystem in self.updates}
        edited = [
            path
            for path in tracked_files()
            if path.rsplit('/', 1)[-1] in {'Cargo.toml', 'Cargo.lock', 'package.json', 'package-lock.json'}
            or path == 'automation/tooling/requirements.txt'
            or (posixpath.basename(path) == 'Dockerfile' and directory_of(path) in directories['docker'])
            or (path.startswith('.github/workflows/') and path.endswith(('.yml', '.yaml')))
        ]
        self.assertTrue(edited)
        for path in edited:
            with self.subTest(path=path):
                self.assertTrue(is_dependency_file(path))

    def test_updates_are_monthly_grouped_and_cooled_down(self):
        for ecosystem, entry in self.updates.items():
            with self.subTest(ecosystem=ecosystem):
                self.assertEqual(entry['schedule']['interval'], 'monthly')
                self.assertGreaterEqual(entry['cooldown']['default-days'], 7)
                groups = entry['groups'].values()
                version_types = sorted(
                    tuple(group['update-types']) for group in groups if group.get('applies-to') != 'security-updates'
                )
                self.assertEqual(version_types, [('major',), ('minor', 'patch')])
                self.assertIn('security-updates', [group.get('applies-to') for group in groups])

    def test_every_ignored_dependency_is_on_the_manual_list(self):
        listed = code_spans(RUNBOOK)
        ignored = [rule['dependency-name'] for entry in self.updates.values() for rule in entry.get('ignore', [])]
        self.assertTrue(ignored)
        for name in ignored:
            with self.subTest(dependency=name):
                self.assertIn(name, listed)

    def test_the_guard_names_an_existing_decision_record(self):
        self.assertTrue((REPOSITORY_ROOT / DECISION_RECORD).is_file())


if __name__ == '__main__':
    unittest.main()
