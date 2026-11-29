import unittest

from automation.quality.tests.project_fixture import ProjectFixture

UNFORMATTED_TABLE = '# Notes\n\n| Name | Use |\n| --- | --- |\n| lint | Checks |\n'
FORMATTED_TABLE = '# Notes\n\n| Name | Use    |\n| ---- | ------ |\n| lint | Checks |\n'


class MarkdownToolingChecks(ProjectFixture):
    def test_markdown_format_check_reports_and_format_rewrites(self):
        path = self.write('docs/notes.md', UNFORMATTED_TABLE)
        self.check('format-check-markdown', successful=False, diagnostic='docs/notes.md')
        self.assertEqual(path.read_text(), UNFORMATTED_TABLE)
        self.check('format-markdown')
        self.assertEqual(path.read_text(), FORMATTED_TABLE)
        self.check('format-check-markdown')
        self.check('lint-markdown')

    def test_markdown_format_keeps_prose_wrapping_and_fenced_code(self):
        source = '# Notes\n\nA short line\nthat continues here.\n\n```css\n@import url("a.css");\n```\n'
        path = self.write('notes.md', source)
        self.check('format-markdown')
        self.assertEqual(path.read_text(), source)

    def test_markdown_lint_rejects_commonmark_style_findings(self):
        self.write('notes.md', '# Notes\n\nSee https://example.test/page\n')
        self.check('lint-markdown', successful=False, diagnostic='MD034/no-bare-urls')

    def test_markdown_lint_reads_file_names_literally(self):
        self.write('!draft.md', '# Draft\n\n\n\nText.\n')
        self.check('lint-markdown', successful=False, diagnostic='MD012/no-multiple-blanks')


if __name__ == '__main__':
    unittest.main()
