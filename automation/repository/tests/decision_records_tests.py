from automation.repository.check_decision_records import check_decision_records
from automation.testing.guard_fixtures import GuardTestCase

RECORD = 'docs/decisions/20261018-record.md'


def header(status='accepted', date='2026-10-18', deciders='Test Maintainer'):
    lines = ['# Record', '']
    for field, value in (('Status', status), ('Date', date), ('Deciders', deciders)):
        if value is not None:
            lines.append(f'- {field}: {value}')
    return '\n'.join([*lines, '', '## Context', '', '- Status: ignored below the header', ''])


class DecisionRecordTests(GuardTestCase):
    def records(self, text, others=()):
        repo = self.repo()
        repo.write('docs/decisions/template.md', '# Title\n')
        repo.write('docs/decisions/README.md', '# Decisions\n')
        for slug in others:
            repo.write(f'docs/decisions/{slug}.md', header(date=f'{slug[:4]}-{slug[4:6]}-{slug[6:8]}'))
        repo.write(RECORD, text)
        return check_decision_records(repo.root)

    def test_template_statuses_pass(self):
        others = ('20261019-first', '20261020-second', '20261021-third')
        for status in (
            'proposed',
            'accepted',
            'accepted, amended by `20261019-first`',
            'accepted, amended by `20261019-first` and `20261020-second`',
            'accepted, amended by `20261019-first`, `20261020-second`, and `20261021-third`',
            'superseded by `20261019-first`',
        ):
            with self.subTest(status=status):
                self.assertEqual(self.records(header(status=status), others), [])

    def test_missing_fields_fail(self):
        for field, text in (
            ('Status', header(status=None)),
            ('Date', header(date=None)),
            ('Deciders', header(deciders=None)),
        ):
            with self.subTest(field=field):
                self.assertEqual(self.records(text), [f'{RECORD}: header needs one nonempty "- {field}:" line'])

    def test_repeated_field_fails(self):
        text = header().replace('- Deciders:', '- Status: accepted\n- Deciders:')
        self.assertEqual(self.records(text), [f'{RECORD}: header needs one nonempty "- Status:" line'])

    def test_date_must_match_the_filename(self):
        self.assertEqual(
            self.records(header(date='2026-10-19')),
            [f'{RECORD}: Date 2026-10-19 must equal the filename date 2026-10-18'],
        )

    def test_status_outside_the_vocabulary_fails(self):
        for status in ('rejected', 'accepted, amended by 20261019-first', 'accepted, amended by `20261019-first`, `x`'):
            with self.subTest(status=status):
                self.assertEqual(
                    self.records(header(status=status), ('20261019-first',)),
                    [f'{RECORD}: Status is not in the template vocabulary: {status}'],
                )

    def test_named_records_must_exist(self):
        status = 'accepted, amended by `20261019-first` and `20261020-missing`'
        self.assertEqual(
            self.records(header(status=status), ('20261019-first',)),
            [f'{RECORD}: Status names a missing record: 20261020-missing'],
        )
        self.assertEqual(
            self.records(header(status='superseded by `20261020-missing`')),
            [f'{RECORD}: Status names a missing record: 20261020-missing'],
        )


if __name__ == '__main__':
    import unittest

    unittest.main()
