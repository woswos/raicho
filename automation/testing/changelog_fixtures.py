from automation.testing.guard_fixtures import GuardTestCase

DECISION = 'docs/decisions/20261018-test-decision.md'
ENTRY = '### Fixed\n\n- The status page names the build.\n'
BRANCH = 'feature/status'
EXPECTED = 'changelog/feature-status.patch.md'
PLAN = 'docs/planning/active/20261206-test-plan.md'


class ChangelogGuardTestCase(GuardTestCase):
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
