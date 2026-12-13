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
WORKFLOW_DIRECTORY = '.github/workflows'
# The files each ecosystem edits, so a configured ecosystem without an entry here fails.
ECOSYSTEM_FILES = {
    'cargo': {'Cargo.toml', 'Cargo.lock'},
    'npm': {'package.json', 'package-lock.json'},
    'pip': {'requirements.txt'},
    'docker': {'Dockerfile'},
    'github-actions': set(),
}
LOCKFILES = {'Cargo.lock': 'cargo', 'package-lock.json': 'npm'}
DIGEST_FROM = re.compile(r'^FROM (?:--\S+ +)*\S+@sha256:[0-9a-f]{64}', re.MULTILINE)
# The group owns these keys, and GitHub rejects all but schedule on a member of the group.
GROUP_OWNED_KEYS = ('schedule', 'commit-message', 'milestone', 'target-branch', 'pull-request-branch-name')


def tracked_files():
    output = subprocess.run(['git', 'ls-files'], cwd=REPOSITORY_ROOT, capture_output=True, text=True, check=True).stdout
    return output.split()


def directory_of(path):
    return '/' + posixpath.dirname(path)


def ecosystem_of_lockfile(path):
    name = posixpath.basename(path)
    if re.fullmatch(r'requirements.*\.txt', name):
        return 'pip'
    return LOCKFILES.get(name)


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

    def test_every_update_keeps_the_default_labels_and_skips_the_changelog(self):
        defaults = {'cargo': 'rust', 'npm': 'javascript', 'pip': 'python', 'docker': 'docker'}
        for ecosystem, entry in self.updates.items():
            with self.subTest(ecosystem=ecosystem):
                expected = ['dependencies', defaults.get(ecosystem, ecosystem.replace('-', '_')), 'skip-changelog']
                self.assertEqual(entry.get('labels'), expected)

    def directories(self, ecosystem):
        entry = self.updates[ecosystem]
        return set(entry.get('directories', [entry.get('directory')]))

    def test_every_configured_ecosystem_names_the_files_it_edits(self):
        self.assertEqual(set(self.updates), set(ECOSYSTEM_FILES))

    def test_every_ecosystem_has_one_entry(self):
        ecosystems = [entry['package-ecosystem'] for entry in self.configuration['updates']]
        self.assertEqual(sorted(ecosystems), sorted(self.updates))

    def test_every_lockfile_and_workflow_directory_has_its_ecosystem(self):
        lockfiles = [path for path in tracked_files() if ecosystem_of_lockfile(path)]
        self.assertTrue(lockfiles)
        for path in lockfiles:
            with self.subTest(path=path):
                self.assertIn(directory_of(path), self.directories(ecosystem_of_lockfile(path)))
        self.assertTrue((REPOSITORY_ROOT / WORKFLOW_DIRECTORY).is_dir())
        self.assertEqual(self.directories('github-actions'), {'/'})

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
        edited = []
        for path in tracked_files():
            if posixpath.dirname(path) == WORKFLOW_DIRECTORY and path.endswith(('.yml', '.yaml')):
                edited.append(path)
            for ecosystem in self.updates:
                # Docker reads only the configured directories. The others edit workspace members too.
                configured = ecosystem != 'docker' or directory_of(path) in self.directories('docker')
                if posixpath.basename(path) in ECOSYSTEM_FILES[ecosystem] and configured:
                    edited.append(path)
            # Every requirements file counts as a pip lockfile, so each must keep the exemption.
            if ecosystem_of_lockfile(path) == 'pip':
                edited.append(path)
        self.assertTrue(edited)
        for path in edited:
            with self.subTest(path=path):
                self.assertTrue(is_dependency_file(path))

    def test_version_updates_share_one_monthly_group_and_cool_down(self):
        groups = self.configuration.get('multi-ecosystem-groups', {})
        self.assertEqual(list(groups), ['dependencies'])
        group = groups['dependencies']
        self.assertEqual(group['schedule'], {'interval': 'monthly'})
        self.assertEqual(group['labels'], ['dependencies', 'skip-changelog'])
        self.assertEqual(group['commit-message'], {'prefix': 'build', 'include': 'scope'})
        security_only = {'security': {'applies-to': 'security-updates', 'patterns': ['*']}}
        for ecosystem, entry in self.updates.items():
            with self.subTest(ecosystem=ecosystem):
                self.assertEqual(entry.get('multi-ecosystem-group'), 'dependencies')
                self.assertEqual(entry.get('patterns'), ['*'])
                self.assertEqual(entry['cooldown'], {'default-days': 7})
                self.assertEqual(entry['groups'], security_only)
                self.assertEqual([key for key in GROUP_OWNED_KEYS if key in entry], [])

    def test_every_ignored_dependency_is_on_the_manual_list(self):
        listed = code_spans(RUNBOOK)
        ignored = [rule['dependency-name'] for entry in self.updates.values() for rule in entry.get('ignore', [])]
        self.assertTrue(ignored)
        for name in ignored:
            with self.subTest(dependency=name):
                self.assertIn(name, listed)

    def test_typescript_takes_only_patch_updates(self):
        rules = [rule for rule in self.updates['npm'].get('ignore', []) if rule['dependency-name'] == 'typescript']
        ignored_types = ['version-update:semver-major', 'version-update:semver-minor']
        self.assertEqual([sorted(rule.get('update-types', [])) for rule in rules], [ignored_types])
        self.assertEqual([sorted(rule) for rule in rules], [['dependency-name', 'update-types']])

    def test_the_guard_names_an_existing_decision_record(self):
        self.assertTrue((REPOSITORY_ROOT / DECISION_RECORD).is_file())


if __name__ == '__main__':
    unittest.main()
