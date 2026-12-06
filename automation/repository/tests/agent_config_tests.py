from automation.paths import REPOSITORY_ROOT
from automation.repository.check_agent_config import (
    REQUIRED_IMPORTS,
    check_agent_config,
)
from automation.repository.check_skills import check_skills
from automation.testing.guard_fixtures import GuardTestCase


class AgentConfigTests(GuardTestCase):
    def test_live_repository_matches_the_loader_contract(self):
        imported = [
            line[1:] for line in (REPOSITORY_ROOT / 'AGENTS.md').read_text().splitlines() if line.startswith('@')
        ]
        self.assertEqual(imported, list(REQUIRED_IMPORTS))
        self.assertEqual(check_agent_config(REPOSITORY_ROOT), [])
        self.assertEqual(check_skills(REPOSITORY_ROOT), [])

    def test_instruction_fixture_passes(self):
        self.assertEqual(check_agent_config(self.instructions().root), [])

    def test_always_loaded_import_is_required(self):
        repo = self.instructions()
        text = (repo.root / 'AGENTS.md').read_text()
        text = text.replace('@docs/contributing/workflow.md\n', '')
        (repo.root / 'AGENTS.md').write_text(text)
        failures = check_agent_config(repo.root)
        self.assertIn('AGENTS.md must reference docs/contributing/workflow.md', failures)

    def test_mistyped_citation_fails(self):
        repo = self.instructions()
        text = (
            (repo.root / 'AGENTS.md')
            .read_text()
            .replace(
                'docs/contributing/git-and-pull-requests.md',
                'docs/contributing/git-and-pull-request.md',
            )
        )
        (repo.root / 'AGENTS.md').write_text(text)
        failures = check_agent_config(repo.root)
        self.assertIn(
            'missing instruction file: docs/contributing/git-and-pull-request.md',
            failures,
        )

    def test_cited_path_cannot_escape(self):
        repo = self.instructions()
        with (repo.root / 'AGENTS.md').open('a') as handle:
            handle.write('- Outside: `../outside.md`\n')
        failures = check_agent_config(repo.root)
        self.assertIn('instruction reference escapes repository: ../outside.md', failures)

    def test_code_blocks_hold_no_imports_or_citations(self):
        repo = self.instructions()
        with (repo.root / 'AGENTS.md').open('a') as handle:
            handle.write('\n```markdown\n@docs/missing-import.md\n- `docs/missing-citation.md`\n```\n')
            handle.write('\n    @docs/indented-import.md\n\n- @docs/listed-import.md\n')
        self.assertEqual(check_agent_config(repo.root), [])

    def test_import_on_a_list_item_continuation_line_is_followed(self):
        repo = self.instructions()
        with (repo.root / 'AGENTS.md').open('a') as handle:
            handle.write('\n- Also load\n@docs/missing-from-a-list.md\n')
        self.assertIn('missing instruction file: docs/missing-from-a-list.md', check_agent_config(repo.root))

    def test_citation_with_a_fragment_is_checked(self):
        repo = self.instructions()
        with (repo.root / 'AGENTS.md').open('a') as handle:
            handle.write('\nSee `docs/missing.md#section` and `docs/contributing/workflow.md#plan`.\n')
        self.assertEqual(check_agent_config(repo.root), ['missing instruction file: docs/missing.md'])

    def test_imports_under_a_rule_line_are_still_followed(self):
        repo = self.instructions()
        path = repo.root / 'AGENTS.md'
        text = path.read_text()
        self.assertIn('@docs/reference/architecture.md\n', text)
        path.write_text(text.replace('@docs/reference/architecture.md\n', '@docs/reference/architecture.md\n---\n'))
        self.assertEqual(check_agent_config(repo.root), [])

    def test_import_inside_an_imported_paragraph_is_followed(self):
        repo = self.instructions()
        repo.write('docs/reference/architecture.md', 'Also read:\n@extra.md\n')
        self.assertIn('missing instruction file: docs/reference/extra.md', check_agent_config(repo.root))

    def test_malformed_skill_fails(self):
        repo = self.repo()
        repo.write('.agents/skills/example/SKILL.md', 'hello\n')
        self.assertIn(
            'example: missing YAML frontmatter opening delimiter',
            check_skills(repo.root),
        )

    def skill_failures(self, frontmatter):
        repo = self.repo()
        repo.write('.agents/skills/example/SKILL.md', f'---\n{frontmatter}---\n\n# Example\n')
        return check_skills(repo.root)

    def test_frontmatter_accepts_single_line_strings(self):
        accepted = (
            'name: example\ndescription: Review things.\n',
            'name: \'example\'\ndescription: "Review: things."\n',
            '# reviewers read this\nname: example\n\ndescription: Review things.\n',
        )
        for frontmatter in accepted:
            with self.subTest(frontmatter=frontmatter):
                self.assertEqual(self.skill_failures(frontmatter), [])

    def test_line_separators_fail_only_in_the_frontmatter(self):
        for separator in '\x85\u2028\u2029':
            with self.subTest(separator=separator):
                self.assertEqual(
                    self.skill_failures(f'name: example\ndescription: Review{separator} things.\n'),
                    ['example: use only newline line breaks in the frontmatter'],
                )
                repo = self.repo()
                repo.write(
                    '.agents/skills/example/SKILL.md',
                    f'---\nname: example\ndescription: Review things.\n---\n\n# Example{separator}\n',
                )
                self.assertEqual(check_skills(repo.root), [])

    def test_frontmatter_rejects_what_agent_loaders_may_read_differently(self):
        rejected = (
            'name: example\ndescription: yes\n',
            'name: example\ndescription: 2026-11-30\n',
            'name: example\ndescription: >\n  Review things.\n',
            'name: example\ndescription: Review\n  things.\n',
            'name: example\nname: example\ndescription: Review things.\n',
            'name: example\ndescription: Review things.\nlicense: MIT\n',
            '{name: example, description: Review things.}\n',
            'name: other\ndescription: Review things.\n',
            'name: example\ndescription: ""\n',
            'name: example\ndescription: Review things. # note\n',
            'name: &skill example\ndescription: Review things.\n',
            'name: &skill example\ndescription: *skill\n',
            'name: example\ndescription: !!str yes\n',
            'name: example\ndescription:\n  Review things.\n',
            '"name": example\ndescription: Review things.\n',
            'name: example\ndescription: 1e3\n',
            'name: example\ndescription: 0o17\n',
            'name: example\ndescription: -.5\n',
            'name: example\ndescription: ' + '[' * 1100 + ']' * 1100 + '\n',
            '  name: example\n  description: Review things.\n',
            '!skill\nname: example\ndescription: Review things.\n',
            '&root\nname: example\ndescription: Review things.\n',
            'name: example\ndescription: Review things.\n...\n',
            'name : example\ndescription: Review things.\n',
            'name: example\ndescription: Review\x1c# hidden\n',
            'name: example\u2028\ndescription: Review things.\n',
            'name: example\ndescription: "Review\\nthings."\n',
            'name: example\ndescription: "Review\\ethings."\n',
            'name: example\ndescription: "Review\\Lthings."\n',
            'name: example\ndescription: "Review\\Nthings."\n',
        )
        for frontmatter in rejected:
            with self.subTest(frontmatter=frontmatter):
                self.assertNotEqual(self.skill_failures(frontmatter), [])


if __name__ == '__main__':
    import unittest

    unittest.main()
