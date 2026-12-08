import unicodedata
import unittest

from automation.release.changelog_files import UNICODE_VERSION, parse_name, read_entries, stem_for_branch

VALID = """### Added

- Show the mailbox list.
- Page through summaries.

  - Ten per page.

### Fixed

- Keep the session after a reload. (#12)
"""


class ChangelogFileNameTests(unittest.TestCase):
    def test_branch_becomes_a_stem(self):
        self.assertEqual(stem_for_branch('claude/changelogFiles20261205'), 'claude-changelogFiles20261205')
        self.assertEqual(stem_for_branch('dependabot/cargo/serde-1.0.1'), 'dependabot-cargo-serde-1.0.1')

    def test_unsafe_branch_names_are_refused(self):
        for branch in ('', 'fix<it>', 'a|b', 'quote"d', 'bang!', 'ünicode', 'x' * 101):
            with self.subTest(branch=branch):
                with self.assertRaises(ValueError):
                    stem_for_branch(branch)

    def test_name_gives_stem_and_kind_from_the_right(self):
        self.assertEqual(parse_name('fix.minor.patch.md'), ('fix.minor', 'patch'))
        self.assertEqual(parse_name('changelogFiles20261205.major.md'), ('changelogFiles20261205', 'major'))

    def test_other_names_are_refused(self):
        for name in ('notes.md', 'fix.huge.md', '.minor.md', 'fix.minor.txt', 'README.md'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    parse_name(name)


class ChangelogFileContentTests(unittest.TestCase):
    def test_entries_keep_what_a_bullet_holds(self):
        entries = read_entries(VALID, 'changelog/x.minor.md', 7)
        self.assertEqual(
            entries,
            {
                'Added': [
                    '- Show the mailbox list. (#7)',
                    '- Page through summaries. (#7)\n\n  - Ten per page.',
                ],
                'Fixed': ['- Keep the session after a reload. (#12)'],
            },
        )

    def test_number_follows_the_first_paragraph(self):
        text = '### Changed\n\n- Lead line\n  continues here.\n\n  ```text\n  example\n  ```\n'
        entries = read_entries(text, 'changelog/x.patch.md', 3)
        self.assertEqual(entries['Changed'], ['- Lead line\n  continues here. (#3)\n\n  ```text\n  example\n  ```'])

    def test_no_number_leaves_bullets_alone(self):
        self.assertEqual(read_entries('### Fixed\n\n- A fix.\n', 'changelog/x.patch.md', None), {'Fixed': ['- A fix.']})

    def test_the_invisible_list_matches_the_unicode_version(self):
        # The list of invisible letters and marks comes from DerivedCoreProperties of this Unicode version.
        self.assertEqual(unicodedata.unidata_version, UNICODE_VERSION)

    def test_a_scheme_is_named_when_refused(self):
        with self.assertRaisesRegex(ValueError, 'javascript'):
            read_entries('### Added\n\n- See [x](javascript:alert(1)).\n', 'changelog/x.minor.md', None)

    def test_an_unsafe_file_name_is_quoted(self):
        with self.assertRaises(ValueError) as raised:
            parse_name('x\n::add-mask::y.md')
        self.assertNotIn('\n', str(raised.exception))

    def test_ordinary_text_outside_ascii_is_fine(self):
        text = '### Added\n\n- Café, naïve, 日本語, emoji 🎉, and a\u00a0non-breaking space are fine.\n'
        self.assertEqual(len(read_entries(text, 'changelog/x.minor.md', None)['Added']), 1)

    def test_a_longer_fence_may_hold_a_shorter_fence_line(self):
        text = '### Added\n\n- Example:\n\n  ````text\n  ```\n  a < b\n  ````\n'
        self.assertEqual(len(read_entries(text, 'changelog/x.minor.md', None)['Added']), 1)

    def test_absolute_links_code_and_email_addresses_are_fine(self):
        text = '### Added\n\n- See [docs](https://example.com/a) and `@scope/pkg`, mail a@example.com.\n'
        self.assertEqual(len(read_entries(text, 'changelog/x.minor.md', None)['Added']), 1)

    def test_invalid_content_is_refused(self):
        cases = {
            'no bullet': '### Added\n',
            'empty file': '',
            'text before the first heading': 'Intro.\n\n### Added\n\n- Item.\n',
            'unknown heading': '### Improved\n\n- Item.\n',
            'second level heading': '## Added\n\n- Item.\n',
            'paragraph under a kind': '### Added\n\n- Item.\n\nLoose text.\n',
            'ordered list': '### Added\n\n1. Item.\n',
            'indented bullet': '### Added\n\n - Item.\n',
            'placeholder': '### Added\n\n- TODO: describe it.\n',
            'relative link': '### Added\n\n- See [guide](../docs/guide.md).\n',
            'relative image': '### Added\n\n- ![logo](logo.svg)\n',
            'anchor link': '### Added\n\n- See [below](#later).\n',
            'bare mention': '### Added\n\n- Thanks @someone.\n',
            'mention after a dash': '### Added\n\n- Thanks -@someone.\n',
            'mention after a dot': '### Added\n\n- The end.@someone\n',
            'mention after a slash': '### Added\n\n- See foo/@someone.\n',
            'control character': '### Added\n\n- Bad\x00byte.\n',
            'C1 control': '### Added\n\n- Bad\x9bbyte.\n',
            'line separator': '### Added\n\n- Bad\u2028line.\n',
            'right-to-left mark': '### Added\n\n- Bad\u200fmark.\n',
            'mention after a letter outside ASCII': '### Added\n\n- Café@someone.\n',
            'script link': '### Added\n\n- See [this](javascript:alert(1)).\n',
            'data link': '### Added\n\n- See [this](data:text/html,hi).\n',
            'tag character': '### Added\n\n- Hidden\U000e0041text.\n',
            'Hangul filler': '### Added\n\n- Fix \u3164 thing.\n',
            'Hangul choseong filler': '### Added\n\n- Fix \u115f thing.\n',
            'Braille blank': '### Added\n\n- Fix \u2800 thing.\n',
            'variation selector': '### Added\n\n- Heart \u2764\ufe0f.\n',
            'supplementary variation selector': '### Added\n\n- Odd\U000e0100char.\n',
            'combining grapheme joiner': '### Added\n\n- Odd\u034fchar.\n',
            'star bullet': '### Added\n\n* Item.\n',
            'zero-width space': '### Added\n\n- Hidden\u200btext.\n',
            'byte order mark': '\ufeff### Added\n\n- Item.\n',
            'soft hyphen': '### Added\n\n- Soft\u00adhyphen.\n',
            'private use character': '### Added\n\n- Odd\ue000char.\n',
            'entity-encoded override': '### Added\n\n- Hidden &#x202E;txt.exe\n',
            'script reference definition': '### Added\n\n- See [0.1.0].\n\n  [0.1.0]: javascript:alert(1)\n',
            'nested heading': '### Added\n\n- Item.\n\n  ## [0.1.0] - 2026-01-01\n',
            'nested top heading': '### Added\n\n- # Title\n',
            'ftp link': '### Added\n\n- See [this](ftp://example.com/x).\n',
            'bidirectional control': '### Added\n\n- Hidden \u202etxt.exe\n',
            'reference definition': '### Added\n\n- See [0.2.0].\n\n  [0.2.0]: https://example.com/\n',
            'inline HTML': '### Added\n\n- See <a href="../x.md">this</a>.\n',
            'HTML block in a bullet': '### Added\n\n- Item.\n\n  <img src=x onerror=1>\n',
            'bullet that opens with a heading': '### Added\n\n- Title\n  ===\n',
            'lazy continuation line': '### Added\n\n- Keep values\nwhere they were.\n',
            'literal comparison': '### Added\n\n- Keep values where 2 < 3.\n',
            'literal bracket and parenthesis': '### Added\n\n- Read a](b here.\n',
            'comparison in a link title': '### Added\n\n- See [a](https://example.com "<b>").\n',
            'bracket and parenthesis in a link URL': '### Added\n\n- See [docs](https://example.com/a](b)).\n',
            'one-space line in a fenced example': '### Added\n\n- An example:\n\n  ```text\n  a\n \n  b\n  ```\n',
            'fence left open before the next bullet': (
                '### Added\n\n- First:\n\n  ```text\n  open\n\n- Second:\n\n  ```text\n  a < b\n  ```\n'
            ),
            'fence marker inside a code span': '### Added\n\n- Text\n      ```\n      x < y\n      ```\n',
            'comparison in an indented code block': '### Added\n\n- Item:\n\n      if a < b\n',
            'indented kind heading': '   ### Added\n\n- Item.\n',
            'indented kind heading after an empty one': '### Added\n\n- Item.\n### Changed\n  ### Fixed\n- Fix.\n',
        }
        for reason, text in cases.items():
            with self.subTest(reason=reason):
                with self.assertRaises(ValueError) as raised:
                    read_entries(text, 'changelog/x.minor.md', None)
                self.assertIn('changelog/x.minor.md', str(raised.exception))
