import unittest

from automation.testing.docker_mock import Response
from automation.tooling.tests.cleanup_fixture import PROJECT_FILTER, CleanupFixture

MARKER_FILTER = 'label=raicho.acceptance'
MARKER_FORMAT = '{{.Label "raicho.acceptance"}}'


class CleanTests(CleanupFixture):
    def clean(self, *responses):
        return self.run_script('clean.bash', *responses)

    def test_removes_only_output_that_the_repository_ignores(self):
        removed = (
            'target/debug/raicho-server',
            'web/dist/main.js',
            'node_modules/package/index.js',
            'tool/__pycache__/module.cpython-313.pyc',
            'tool/stale.pyc',
        )
        for path in removed:
            self.write(path)
        kept = [
            self.write('.raicho/raicho/credentials/connector.token', 'secret\n'),
            self.write('.env', 'RAICHO_PORT=8081\n'),
            self.write('notes.txt'),
            self.write('editor.local'),
        ]
        (self.root / '.git/info/exclude').write_text('editor.local\n')
        self.clean()
        for path in ('target', 'web/dist', 'node_modules', 'tool/__pycache__'):
            with self.subTest(path=path):
                self.assertFalse((self.root / path).exists())
        self.assertFalse((self.root / 'tool/stale.pyc').exists())
        for path in kept:
            with self.subTest(path=path):
                self.assertTrue(path.exists())

    def test_removes_only_projects_that_acceptance_runners_marked(self):
        runtime = 'raicho-runtime-20261026120000-123'
        browsing = 'raicho-connector-browsing-20261026120000-5'
        commands, result = self.clean(
            Response(
                ('volume', 'ls', '--filter', MARKER_FILTER, '--format', MARKER_FORMAT),
                output=f'{runtime}\n{browsing}\n\n',
            ),
            Response(('container', '--quiet', f'{PROJECT_FILTER}{runtime}'), output='runtime-container\n'),
            Response(('volume', '--quiet', f'{PROJECT_FILTER}{browsing}'), output='browsing-volume\n'),
            Response(('network', '--quiet', f'{PROJECT_FILTER}{browsing}'), output='browsing-network\n'),
            Response(('volume', '--quiet', f'label=raicho.acceptance={runtime}'), output='runtime-marker\n'),
            Response(('volume', '--quiet', f'label=raicho.acceptance={browsing}'), output='browsing-marker\n'),
            Response(('container', 'inspect', 'runtime-container'), output='false runtime-container\n'),
        )
        listings = [command for command in commands if command[1:2] == ['ls'] and '--format' in command]
        listings = [command for command in listings if command[0] != 'image']
        self.assertEqual(listings, [['volume', 'ls', '--filter', MARKER_FILTER, '--format', MARKER_FORMAT]])
        self.assertIn(['container', 'stop', 'runtime-container'], commands)
        self.assertIn(['container', 'rm', 'runtime-container'], commands)
        self.assertIn(['volume', 'rm', 'browsing-volume'], commands)
        last_resources = (
            (['network', 'rm', 'browsing-network'], 'browsing-marker'),
            (['container', 'rm', 'runtime-container'], 'runtime-marker'),
        )
        for resource, marker in last_resources:
            with self.subTest(marker=marker):
                self.assertLess(commands.index(resource), commands.index(['volume', 'rm', marker]))
        self.assertEqual(
            sorted(line for line in result.stdout.splitlines() if line.startswith('Removed the ')),
            [
                f'Removed the containers of {runtime}',
                f'Removed the networks of {browsing}',
                f'Removed the volumes of {browsing}',
            ],
        )

    def test_keeps_the_marker_when_a_project_resource_remains(self):
        browsing = 'raicho-connector-browsing-20261026120000-5'
        commands, _ = self.run_script(
            'clean.bash',
            Response(('volume', 'ls', '--filter', MARKER_FILTER, '--format', MARKER_FORMAT), output=f'{browsing}\n'),
            Response(('network', '--quiet', f'{PROJECT_FILTER}{browsing}'), output='browsing-network\n'),
            Response(('volume', '--quiet', f'label=raicho.acceptance={browsing}'), output='browsing-marker\n'),
            Response(('network', 'rm'), status=1),
            status=1,
        )
        self.assertNotIn(['volume', 'rm', 'browsing-marker'], commands)

    def test_a_failed_docker_listing_fails_the_clean(self):
        for words in (('volume', 'ls', '--filter', MARKER_FILTER), ('image', 'ls')):
            with self.subTest(words=words):
                _, result = self.run_script('clean.bash', Response(words, status=1), status=1)
                self.assertNotIn('Clean finished', result.stdout)

    def test_removes_only_disposable_images(self):
        commands, result = self.clean(
            Response(
                ('image', 'ls', '--format'),
                output=(
                    'raicho-mail-20261026120000-5:tools\n'
                    'raicho-connector-browsing-20261026120000-7-raicho:latest\n'
                    'raicho-server:local\nraicho-connector-browsing:local\nother:latest\n'
                ),
            ),
        )
        removed = [command[2] for command in commands if command[:2] == ['image', 'rm']]
        self.assertEqual(
            removed,
            ['raicho-mail-20261026120000-5:tools', 'raicho-connector-browsing-20261026120000-7-raicho:latest'],
        )
        self.assertIn('Project images', result.stdout)

    def test_removes_the_tooling_cache_unless_a_container_uses_it(self):
        commands, _ = self.clean()
        self.assertIn(['volume', 'rm', 'raicho-tools_cache'], commands)
        _, result = self.clean(Response(('volume', 'rm', 'raicho-tools_cache'), status=1))
        self.assertIn('Kept cache volume raicho-tools_cache', result.stderr)

    def test_removes_acceptance_state_directories_only(self):
        state = self.temporary / 'raicho-credentials.Ab3dE5gH'
        (state / 'credentials').mkdir(parents=True)
        (state / 'credentials/connector.token').write_text('secret\n')
        others = [
            self.temporary / 'raicho-tooling-abc',
            self.temporary / 'raicho-x.short',
        ]
        for directory in others:
            directory.mkdir()
        self.clean()
        self.assertFalse(state.exists())
        for directory in others:
            with self.subTest(directory=directory):
                self.assertTrue(directory.exists())


if __name__ == '__main__':
    unittest.main()
