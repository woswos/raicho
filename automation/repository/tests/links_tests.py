from automation.repository.check_links import check_links
from automation.testing.guard_fixtures import GuardTestCase


class LinkTests(GuardTestCase):
    def links(self, text, files=None):
        repo = self.repo()
        for path, content in (files or {}).items():
            repo.write(path, content)
        repo.write('docs/source.md', text)
        return check_links(repo.root)

    def test_resolving_links_and_anchors_pass(self):
        files = {
            'docs/target.md': '# Target\n\n## Run `make lint`\n',
            'docs/guide/README.md': '# Guide\n\n## Setup\n',
            'assets/logo.svg': '<svg/>\n',
        }
        text = (
            '# Source\n\n[Target](target.md#run-make-lint) [Self](#source) [Guide](guide#setup)\n'
            '[Root](/docs/target.md) ![Logo](../assets/logo.svg)\n'
        )
        self.assertEqual(self.links(text, files), [])

    def test_missing_file_fails(self):
        self.assertEqual(self.links('[Missing](missing.md)\n'), ['docs/source.md: missing missing.md'])

    def test_missing_anchor_fails(self):
        files = {'docs/target.md': '# Target\n'}
        self.assertEqual(
            self.links('[Target](target.md#absent)\n', files),
            ['docs/source.md: missing anchor target.md#absent'],
        )

    def test_heading_slug_keeps_combining_marks(self):
        files = {'docs/target.md': '# Target\n\n## Cafe\u0301 & bar_1\n'}
        self.assertEqual(self.links('[Accent](target.md#cafe%CC%81--bar_1)\n', files), [])
        self.assertEqual(
            self.links('[Plain](target.md#cafe--bar_1)\n', files),
            ['docs/source.md: missing anchor target.md#cafe--bar_1'],
        )

    def test_repeated_heading_slugs_are_numbered(self):
        files = {'docs/target.md': '# Target\n\n## Setup\n\n## Setup\n'}
        self.assertEqual(self.links('[Second](target.md#setup-1)\n', files), [])
        self.assertEqual(
            self.links('[Third](target.md#setup-2)\n', files),
            ['docs/source.md: missing anchor target.md#setup-2'],
        )

    def test_link_outside_the_repository_fails(self):
        self.assertEqual(
            self.links('[Outside](../../outside.md)\n'),
            ['docs/source.md: outside the repository ../../outside.md'],
        )

    def test_raw_html_destination_ignores_surrounding_whitespace(self):
        files = {'docs/target.md': '# Target\n'}
        self.assertEqual(self.links('<a href=" target.md#target ">Target</a> text\n', files), [])

    def test_image_without_a_destination_fails(self):
        self.assertEqual(
            self.links('# Source\n\n<img src> <img src="#source">\n'),
            ['docs/source.md: image has no destination', 'docs/source.md: image has no destination'],
        )

    def test_fragment_matches_a_heading_in_any_letter_case(self):
        self.assertEqual(self.links('# Source\n\n[Jump](#SOURCE)\n'), [])

    def test_fragment_on_a_file_that_is_not_markdown_is_not_read(self):
        repo = self.repo()
        repo.write('docs/source.md', '[Manual](manual.pdf#page=2) [Missing](missing.md)\n')
        (repo.root / 'docs/manual.pdf').write_bytes(b'\xff\xfe\x00binary')
        self.assertEqual(check_links(repo.root), ['docs/source.md: missing missing.md'])

    def test_image_that_is_a_directory_fails(self):
        files = {'docs/images/README.md': '# Images\n'}
        self.assertEqual(
            self.links('![Images](images)\n', files),
            ['docs/source.md: image is not a file images'],
        )

    def test_raw_html_links_and_images_resolve(self):
        files = {'assets/logo.svg': '<svg/>\n', 'assets/dark.svg': '<svg/>\n'}
        text = (
            '<p align="center">\n  <picture>\n'
            '    <source media="(prefers-color-scheme: dark)" srcset="../assets/dark.svg 2x, ../assets/logo.svg">\n'
            '    <img src="../assets/logo.svg" alt="Logo">\n  </picture>\n</p>\n\n'
            '# Source\n\nInline <a href="#source">self</a> and <a href="https://example.com/x">site</a>.\n'
        )
        self.assertEqual(self.links(text, files), [])

    def test_srcset_urls_keep_their_commas(self):
        files = {'docs/images/a,b.png': 'image\n', 'docs/images/c.png': 'image\n'}
        text = '<source srcset="images/a,b.png 1x">\n<source srcset="images/c.png 1x,images/a,b.png">\n\n# Source\n'
        self.assertEqual(self.links(text, files), [])
        self.assertEqual(
            self.links('<source srcset="images/a,b.png 1x, images/c.png 2x">\n\n# Source\n'),
            ['docs/source.md: missing images/a,b.png', 'docs/source.md: missing images/c.png'],
        )

    def test_broken_raw_html_destinations_fail(self):
        text = (
            '<p>\n  <source srcset="missing-dark.svg 2x, missing-light.svg">\n  <img src="missing.svg">\n</p>\n\n'
            '# Source\n\nInline <a href="#absent">self</a>.\n'
        )
        self.assertEqual(
            self.links(text),
            [
                'docs/source.md: missing missing-dark.svg',
                'docs/source.md: missing missing-light.svg',
                'docs/source.md: missing missing.svg',
                'docs/source.md: missing anchor #absent',
            ],
        )

    def test_external_destinations_are_ignored(self):
        text = '[Site](https://example.com/missing.md#absent) [Mail](mailto:someone@example.com)\n'
        self.assertEqual(self.links(text), [])

    def test_links_in_code_are_ignored(self):
        text = '```markdown\n[Missing](missing.md)\n```\n\n`[Missing](missing.md)`\n'
        self.assertEqual(self.links(text), [])

    def test_ignored_and_excluded_files_are_not_checked(self):
        files = {
            '.gitignore': 'ignored/\n',
            'ignored/notes.md': '[Missing](missing.md)\n',
            'assets/brand/fonts/SOURCES.md': '[Missing](missing.md)\n',
            'assets/brand/references/notes.md': '[Missing](missing.md)\n',
        }
        self.assertEqual(self.links('# Source\n', files), [])


if __name__ == '__main__':
    import unittest

    unittest.main()
