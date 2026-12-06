import re
import unittest

import yaml

from automation.paths import REPOSITORY_ROOT

WORKFLOWS = REPOSITORY_ROOT / '.github/workflows'
PINNED = re.compile(r'[\w./-]+@[0-9a-f]{40}')


def load(name):
    return yaml.safe_load((WORKFLOWS / name).read_text())


def steps(job):
    return job['steps']


def step(job, name):
    return next(item for item in job['steps'] if item.get('name') == name)


class VersionWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.workflow = load('version.yml')
        self.jobs = self.workflow['jobs']

    def test_it_runs_only_on_main_and_by_hand(self):
        # PyYAML reads the bare key "on" as True.
        self.assertEqual(self.workflow[True], {'push': {'branches': ['main']}, 'workflow_dispatch': None})
        self.assertEqual(self.workflow['permissions'], {'contents': 'read'})
        self.assertEqual(self.workflow['concurrency'], {'group': 'version', 'cancel-in-progress': False})
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertIn("github.repository == 'woswos/raicho'", job['if'])
                self.assertNotIn('concurrency', job)
        for name in ('fold', 'push'):
            self.assertIn("github.ref == 'refs/heads/main'", self.jobs[name]['if'])

    def test_actions_are_pinned_and_checkouts_keep_no_credentials(self):
        for name, job in self.jobs.items():
            for item in steps(job):
                if 'uses' not in item:
                    continue
                with self.subTest(job=name, uses=item['uses']):
                    self.assertRegex(item['uses'], PINNED)
                    if item['uses'].startswith('actions/checkout@'):
                        self.assertIs(item['with']['persist-credentials'], False)
                        self.assertEqual(item['with']['fetch-depth'], 0)
                        self.assertEqual(item['with']['ref'], 'main')

    def test_only_the_push_step_sees_the_token(self):
        for name, job in self.jobs.items():
            for item in steps(job):
                text = yaml.safe_dump(item)
                with self.subTest(job=name, step=item.get('name') or item.get('uses')):
                    if name == 'push' and item.get('name') == 'Push the release':
                        self.assertEqual(item['env']['RELEASE_TOKEN'], '${{ secrets.RELEASE_TOKEN }}')
                    else:
                        self.assertNotIn('secrets.', text)
        self.assertEqual(self.jobs['push']['environment'], 'release')
        self.assertEqual(self.jobs['push']['permissions'], {})
        for name in ('fold', 'notes', 'publish'):
            self.assertNotIn('environment', self.jobs[name])

    def test_the_push_job_runs_no_repository_code(self):
        job = self.jobs['push']
        self.assertEqual(job['needs'], 'fold')
        self.assertIn("needs.fold.outputs.tag != ''", job['if'])
        uses = [item['uses'] for item in steps(job) if 'uses' in item]
        self.assertEqual(len(uses), 1)
        self.assertTrue(uses[0].startswith('actions/download-artifact@'))
        self.assertTrue(all('uses' not in item for item in steps(job)[1:]))
        script = step(job, 'Push the release')['run']
        for forbidden in ('python', 'make ', 'automation', './'):
            self.assertNotIn(forbidden, script)
        for setting in ('GIT_CONFIG_GLOBAL=/dev/null', 'GIT_CONFIG_NOSYSTEM=1', 'core.hooksPath=/dev/null'):
            self.assertIn(setting, script)

    def test_releases_are_repaired_without_repository_code_near_the_write_token(self):
        notes = self.jobs['notes']
        self.assertEqual(notes['needs'], ['fold', 'push'])
        self.assertIn('!cancelled()', notes['if'])
        self.assertEqual(notes['permissions'], {'contents': 'read'})
        self.assertEqual(
            notes['outputs'],
            {'count': '${{ steps.notes.outputs.count }}', 'uploaded': '${{ steps.uploaded.outputs.uploaded }}'},
        )
        publish = self.jobs['publish']
        self.assertEqual(publish['needs'], 'notes')
        self.assertIn("needs.notes.outputs.uploaded == 'true'", publish['if'])
        self.assertEqual(publish['permissions'], {'contents': 'write'})
        uses = [item['uses'] for item in steps(publish) if 'uses' in item]
        self.assertEqual(len(uses), 1)
        self.assertTrue(uses[0].startswith('actions/download-artifact@'))
        script = step(publish, 'Publish the releases')['run']
        for forbidden in ('python', 'make ', 'automation', './'):
            self.assertNotIn(forbidden, script)
        self.assertIn('--verify-tag', script)
        self.assertIn('merge-base --is-ancestor', script)
        self.assertIn('sort -V', script)

    def test_steps_that_pipe_set_pipefail(self):
        for job in ('push', 'notes', 'publish'):
            for item in steps(self.jobs[job]):
                if 'run' in item and '|' in item['run']:
                    with self.subTest(job=job, step=item.get('name')):
                        self.assertTrue(item['run'].startswith('set -euo pipefail\n'))

    def test_the_fold_job_hands_over_a_bundle(self):
        job = self.jobs['fold']
        self.assertEqual(job['outputs'], {'tag': '${{ steps.fold.outputs.tag }}'})
        self.assertEqual(step(job, 'Fold the changelog files')['run'], 'python3 -B -m automation.release.fold --write')
        self.assertNotIn('permissions', job)

    def test_no_other_workflow_uses_the_release_credential(self):
        names = sorted(path.name for path in WORKFLOWS.glob('*.yml'))
        for name in ('auto-release.yml', 'major-release.yml', 'release.yml'):
            self.assertNotIn(name, names)
        for name in names:
            if name == 'version.yml':
                continue
            text = (WORKFLOWS / name).read_text()
            with self.subTest(workflow=name):
                self.assertNotIn('RELEASE_TOKEN', text)
                self.assertIsNone(re.search(r'environment:\s*release\b', text))
