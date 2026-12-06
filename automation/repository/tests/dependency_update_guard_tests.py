import json

from automation.repository.dependency_updates import DECISION_RECORD
from automation.testing.guard_fixtures import GuardTestCase

LONG_DESCRIPTION = 'Bumps the cargo group with release notes. ' * 100
CHANGELOG_ENTRY = '## Changelog\n\n### Security\n\n- The Raicho image moves to a patched Debian base.\n'


class DependencyUpdateGuardTests(GuardTestCase):
    def check(self, changes, author='dependabot[bot]', description=LONG_DESCRIPTION):
        repo, environment = self.pull_request(changes)
        pull_request = {
            'body': description,
            'labels': [],
            'base': {'sha': environment['PR_BASE_SHA']},
            'head': {'sha': environment['PR_HEAD_SHA']},
        }
        if author is not None:
            pull_request['user'] = {'login': author}
        repo.write('event.json', json.dumps({'pull_request': pull_request}))
        return self.run_guard(repo, 'check_pr.py', {'GITHUB_EVENT_PATH': str(repo.root / 'event.json')})

    def test_dependabot_lockfile_updates_need_no_reference_or_word_limit(self):
        result = self.check({'Cargo.lock': 'version = 4\n'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(DECISION_RECORD, result.stdout)
        self.assertIn('description-length: skipped', result.stdout)

    def test_every_dependency_file_kind_keeps_the_exemption(self):
        changes = {
            path: 'changed\n'
            for path in (
                'Cargo.toml',
                'server/Cargo.toml',
                'package.json',
                'package-lock.json',
                'automation/tooling/requirements.txt',
                'automation/tooling/Dockerfile',
                '.github/workflows/repository-checks.yml',
                '.github/workflows/nightly.yaml',
            )
        }
        result = self.check(changes)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_dependabot_changes_outside_dependency_files_need_a_reference(self):
        result = self.check({'Cargo.lock': 'version = 4\n', 'server/src/main.rs': 'fn main() {}\n'})
        self.assertEqual(result.returncode, 1)
        self.assertIn('Design', result.stderr)

    def test_other_authors_need_a_reference(self):
        for author in ('woswos', 'dependabot', None):
            with self.subTest(author=author):
                result = self.check({'Cargo.lock': 'version = 4\n'}, author=author)
                self.assertEqual(result.returncode, 1)
                self.assertIn('Design', result.stderr)

    def test_dependabot_image_updates_that_ship_still_need_a_changelog_entry(self):
        changes = {'deploy/raicho/Dockerfile': 'FROM debian\n'}
        result = self.check(changes)
        self.assertEqual(result.returncode, 1)
        self.assertIn('no changelog entry', result.stderr)
        result = self.check(changes, description=CHANGELOG_ENTRY + LONG_DESCRIPTION)
        self.assertEqual(result.returncode, 0, result.stderr)
