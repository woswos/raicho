import re
import tempfile
import unittest
from pathlib import Path

from automation.testing.docker_mock import DockerMock
from automation.tooling.tests.deployment_tests import make, run_make


def make_list(name):
    return make('--eval', f'print-list: ; @echo $({name})', 'print-list').split()


class HelpTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='raicho-help-test-')
        self.addCleanup(temporary.cleanup)
        self.state = Path(temporary.name)

    def test_bare_make_prints_the_guide_on_the_host_and_in_the_container(self):
        for environment in ({}, {'RAICHO_TOOLING_CONTAINER': '1'}):
            with self.subTest(environment=environment):
                self.assertTrue(make(**environment).startswith('Raicho development\n'))

    def test_the_guide_names_every_target_without_docker(self):
        docker = DockerMock(self.state / 'docker')
        guide = make('help', PATH=docker.environment()['PATH'])
        commands = set(re.findall(r'^  make ([a-z-]*[a-z])', guide, re.MULTILINE))
        for target in make_list('CONTAINER_TARGETS') + make_list('HOST_TARGETS'):
            with self.subTest(target=target):
                if target.startswith(('deploy-connector-', 'deploy-login-')):
                    heading = 'Connector credentials' if target.startswith('deploy-connector-') else 'Browser login'
                    section = guide.split(f'\n{heading}\n', 1)[1].split('\n\n', 1)[0]
                    self.assertRegex(section, rf'(?<![\w-]){re.escape(target.split("-", 2)[2])}(?![\w-])')
                elif target not in commands:
                    # A family member such as lint-bash may appear in its parent's list.
                    self.assertTrue(any(target.startswith(f'{command}-') for command in commands))
                    self.assertRegex(guide, rf'(?<![\w-]){re.escape(target)}(?![\w-])')
        self.assertIn('make deploy-connector-<command>', guide)
        self.assertIn('make deploy-login-<command>', guide)
        self.assertNotIn('make deploy ', guide)
        self.assertNotIn('\n# ', guide)
        self.assertEqual(docker.commands(), [])

    def test_the_host_guide_describes_the_selected_deployment(self):
        guide = make('help', COMPOSE_PROJECT_NAME='second', RAICHO_STATE_DIRECTORY=str(self.state), RAICHO_PORT='8081')
        for line in (
            'Current deployment',
            'project            second',
            f'state directory    {self.state}',
            'connector          not enrolled',
        ):
            self.assertIn(line, guide)
        self.assertIn('http://localhost:8081', guide)
        self.assertIn("project            it's", make('help', RAICHO_PROJECT="it's"))
        (self.state / 'credentials').mkdir()
        self.assertIn('connector          enrolled', make('help', RAICHO_STATE_DIRECTORY=str(self.state)))

    def test_the_address_follows_the_shell_then_the_env_file(self):
        environment = self.state / '.env'
        environment.write_text('RAICHO_PORT=9000\n')
        self.assertIn('http://localhost:9000', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        environment.write_text('RAICHO_PORT=9000\nRAICHO_PUBLIC_ORIGIN="https://mail.example.test"\n')
        self.assertIn('https://mail.example.test', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment), RAICHO_PUBLIC_ORIGIN='https://shell.example.test')
        self.assertIn('https://shell.example.test', guide)
        self.assertIn('http://localhost:8080', make('help'))
        environment.write_text('export RAICHO_PORT=9100\nRAICHO_PUBLIC_ORIGIN=\n')
        self.assertIn('address            http://localhost:9100\n', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        environment.write_text('RAICHO_PUBLIC_ORIGIN=https://mail.example.test # primary\n')
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment))
        self.assertIn('address            https://mail.example.test\n', guide)
        environment.write_text("RAICHO_PUBLIC_ORIGIN='https://quoted.example.test' # primary\n")
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment))
        self.assertIn('address            https://quoted.example.test\n', guide)
        environment.write_text('RAICHO_PORT=9000\nRAICHO_PUBLIC_ORIGIN="http://localhost:${RAICHO_PORT}"\n')
        self.assertIn('address            http://localhost:9000\n', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment), RAICHO_PORT='9200')
        self.assertIn('address            http://localhost:9200\n', guide)
        environment.write_text("RAICHO_PUBLIC_ORIGIN='http://localhost:${RAICHO_PORT}'\n")
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment))
        self.assertIn('address            http://localhost:${RAICHO_PORT}\n', guide)
        environment.write_text('RAICHO_PORT=9400\nRAICHO_PUBLIC_ORIGIN=http://localhost:$RAICHO_PORT\n')
        self.assertIn('address            http://localhost:9400\n', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        environment.write_text(
            'RAICHO_TEST_FALLBACK=fallback.example.test\nRAICHO_PUBLIC_ORIGIN=https://${RAICHO_HOST:-${RAICHO_TEST_FALLBACK}}\n'
        )
        self.assertIn(
            'address            https://fallback.example.test\n', make('help', DEPLOYMENT_ENV_FILE=str(environment))
        )
        guide = make('help', DEPLOYMENT_ENV_FILE=str(environment), RAICHO_HOST='mail.example.test')
        self.assertIn('address            https://mail.example.test\n', guide)
        environment.write_text('  RAICHO_PUBLIC_ORIGIN = https://spaced.example.test\n')
        self.assertIn(
            'address            https://spaced.example.test\n', make('help', DEPLOYMENT_ENV_FILE=str(environment))
        )
        environment.write_text('RAICHO_PUBLIC_ORIGIN=https://cost$$.example.test\n')
        self.assertIn(
            'address            https://cost$.example.test\n', make('help', DEPLOYMENT_ENV_FILE=str(environment))
        )
        environment.write_text('RAICHO_PUBLIC_ORIGIN=https://${RAICHO_HOST-localhost}${RAICHO_HOST:+x}\n')
        result = run_make('help', DEPLOYMENT_ENV_FILE=str(environment))
        self.assertIn('address            https://${RAICHO_HOST-localhost}${RAICHO_HOST:+x}\n', result.stdout)
        self.assertEqual(result.stderr, '')
        environment.write_text('RAICHO_PUBLIC_ORIGIN=http://${RAICHO_HOST:-localhost}:8300\n')
        self.assertIn('address            http://localhost:8300\n', make('help', DEPLOYMENT_ENV_FILE=str(environment)))
        environment.write_text('RAICHO_PUBLIC_ORIGIN=${RAICHO_PUBLIC_ORIGIN}\n')
        self.assertIn('address            http://localhost:8080\n', make('help', DEPLOYMENT_ENV_FILE=str(environment)))

    def test_the_container_guide_omits_the_deployment_settings(self):
        guide = make('help', RAICHO_TOOLING_CONTAINER='1')
        self.assertIn('make deploy-up', guide)
        self.assertNotIn('Current deployment', guide)

    def test_the_guide_uses_the_exported_colors(self):
        (self.state / 'credentials').mkdir()
        colored = make('help', TERM='xterm', RAICHO_STATE_DIRECTORY=str(self.state))
        for text in (
            '\x1b[36mCheck',
            '\x1b[32mmake lint',
            '\x1b[32mmake deploy-up',
            '\x1b[33mVERBOSE=1',
            '\x1b[33mTEST=',
            '\x1b[33mRAICHO_PROJECT',
            '\x1b[32menrolled',
        ):
            self.assertIn(text, colored)


if __name__ == '__main__':
    unittest.main()
