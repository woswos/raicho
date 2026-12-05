import unittest

from automation.quality.tests.project_fixture import ProjectFixture

HEADER = """name: Sample
on: push
permissions: {}
jobs:
  sample:
    runs-on: ubuntu-24.04
    steps:
      - id: cut
        run: echo "tag=v1" >> "$GITHUB_OUTPUT"
"""


class WorkflowToolingChecks(ProjectFixture):
    def write_workflow(self, steps):
        self.write('.github/workflows/sample.yml', HEADER + steps)

    def test_no_workflows_are_reported_as_skipped(self):
        self.check('lint-workflows', diagnostic='SKIP')

    def test_step_output_in_a_script_fails(self):
        self.write_workflow('      - run: git tag "${{ steps.cut.outputs.tag }}"\n')
        self.check('lint-workflows', successful=False, diagnostic='template-injection')

    def test_unknown_step_fails(self):
        self.write_workflow(
            '      - env:\n          TAG: ${{ steps.missing.outputs.tag }}\n        run: git tag "${TAG}"\n'
        )
        self.check('lint-workflows', successful=False, diagnostic='property "missing" is not defined')

    def test_step_output_through_the_environment_passes(self):
        self.write_workflow(
            '      - env:\n          TAG: ${{ steps.cut.outputs.tag }}\n        run: git tag "${TAG}"\n'
        )
        self.check('lint-workflows')


if __name__ == '__main__':
    unittest.main()
