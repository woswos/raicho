import unittest

from automation.repository.check_description_length import (
    MAXIMUM_WORDS,
    check_description_length,
    counted_words,
)
from automation.testing.guard_fixtures import MAIN_CHANGELOG, GuardTestCase


def words(count):
    return ' '.join(['word'] * count)


class CountedWordsTests(unittest.TestCase):
    def test_counts_prose_and_ignores_markup_tokens(self):
        self.assertEqual(counted_words('## Description\n\n- Fixed the `guard` - quickly.\n'), 5)

    def test_ignores_html_comments(self):
        self.assertEqual(counted_words(f'one <!-- {words(500)} --> two\n<!-- open\n{words(500)}'), 2)

    def test_ignores_changelog_and_checklist_sections(self):
        description = (
            '## Description\n\nkept words\n\n'
            f'## Changelog\n\n### Fixed\n\n- {words(400)}\n\n'
            f'## Validation\n\nalso kept\n\n'
            f'## Checklist\n\n- [ ] {words(400)}\n\n'
            '## Related links\n\nlast\n'
        )
        self.assertEqual(counted_words(description), 9)

    def test_a_level_one_heading_ends_an_excluded_section(self):
        description = f'## Changelog\n\n### Fixed\n\n- {words(400)}\n\n# Validation\n\n{words(3)}\n'
        self.assertEqual(counted_words(description), 4)

    def test_headings_inside_code_fences_do_not_change_sections(self):
        description = (
            f'## Changelog\n\n```bash\n# diagnostic\n{words(400)}\n```\n\n'
            f'## Validation\n\n~~~\n# Checklist\n~~~\n\n{words(3)}\n'
        )
        self.assertEqual(counted_words(description), 5)

    def test_a_backtick_line_with_backticks_after_the_marker_is_not_a_fence(self):
        description = f'## Changelog\n\n```example```\n\n## Validation\n\n{words(3)}\n'
        self.assertEqual(counted_words(description), 4)

    def test_a_fence_closes_only_on_a_bare_marker_at_least_as_long(self):
        description = f'## Changelog\n\n````bash\n```\n# Validation\n````bash\n# diagnostic\n{words(400)}\n````\n'
        self.assertEqual(counted_words(description), 0)

    def test_setext_headings_end_and_start_excluded_sections(self):
        self.assertEqual(counted_words(f'## Changelog\n\n- fixed\n\nValidation\n----------\n\n{words(351)}\n'), 352)
        self.assertEqual(counted_words(f'Changelog\n=========\n\n{words(10)}\n\n## Validation\n\nkept\n'), 2)

    def test_a_rule_after_a_list_item_is_not_a_heading(self):
        self.assertEqual(counted_words(f'## Changelog\n\n- fixed\n---\n{words(5)}\n'), 0)

    def test_rules_after_deeper_headings_and_breaks_keep_the_section(self):
        self.assertEqual(counted_words(f'## Changelog\n\n### Fixed\n---\n- {words(5)}\n'), 0)
        self.assertEqual(counted_words(f'## Changelog\n\n***\n===\n{words(5)}\n'), 0)

    def test_a_setext_heading_takes_its_whole_paragraph(self):
        self.assertEqual(counted_words(f'Some text\nChangelog\n---\n{words(5)}\n'), 8)
        self.assertEqual(counted_words(f'- Updated the\nChangelog\n---\n{words(5)}\n'), 8)

    def test_headings_inside_quotes_and_lists_keep_the_section(self):
        self.assertEqual(counted_words(f'## Description\n\n> ## Checklist\n\n{words(500)}\n'), 502)
        self.assertEqual(counted_words(f'## Changelog\n\n- ## Fixed\n\n{words(500)}\n'), 0)

    def test_comments_are_removed_wherever_they_appear(self):
        self.assertEqual(counted_words(f'<!--\nhidden\n--> {words(5)}\n'), 5)
        self.assertEqual(counted_words(f'<details>\n<!-- {words(500)} -->\n</details>\n'), 0)

    def test_a_comment_opener_in_code_hides_nothing(self):
        self.assertEqual(counted_words(f'Use `<!--` here. {words(50)}\n'), 52)
        self.assertEqual(counted_words(f'```\n<!--\n```\n\n{words(50)}\n'), 50)

    def test_inline_html_before_a_section_name_keeps_the_section(self):
        self.assertEqual(counted_words(f'## <span></span>Changelog\n\n{words(50)}\n'), 0)

    def test_comments_inside_image_alt_text_do_not_count(self):
        self.assertEqual(counted_words('![alt <!-- hidden words --> here](y.png)\n'), 2)

    def test_image_alt_text_counts(self):
        self.assertEqual(counted_words('![alt words here](y.png)\n'), 3)

    def test_an_indented_heading_is_code(self):
        self.assertEqual(counted_words(f'## Validation\n\n    ## Changelog\n\n{words(5)}\n'), 7)


class DescriptionLengthTests(unittest.TestCase):
    def test_accepts_the_maximum(self):
        check_description_length({'description': words(MAXIMUM_WORDS)})

    def test_rejects_one_word_over_the_maximum(self):
        with self.assertRaisesRegex(ValueError, rf'{MAXIMUM_WORDS + 1} words'):
            check_description_length({'description': words(MAXIMUM_WORDS + 1)})


class PullRequestGuardLengthTests(GuardTestCase):
    def test_guard_fails_on_a_long_description(self):
        repo = self.repo()
        repo.write('README.md', 'base\n')
        repo.commit()
        base = repo.head()
        repo.write('docs/guide.md', 'more\n')
        for path, content in MAIN_CHANGELOG.items():
            repo.write(path, content)
        repo.commit()
        result = self.run_guard(
            repo,
            'check_pr.py',
            {
                'PR_BASE_SHA': base,
                'PR_HEAD_SHA': repo.head(),
                'PR_DESCRIPTION': words(MAXIMUM_WORDS + 1),
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f'description has {MAXIMUM_WORDS + 1} words', result.stderr)


if __name__ == '__main__':
    unittest.main()
