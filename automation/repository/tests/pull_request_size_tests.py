from automation.repository.check_pull_request_size import check_pull_request_size
from automation.testing.guard_fixtures import MAIN_CHANGELOG, GuardTestCase


def lines(count):
    return ''.join(f'line {number}\n' for number in range(count))


class PullRequestSizeTests(GuardTestCase):
    def context(self, changes, description='', labels=(), base_files=None):
        repo, environment = self.pull_request(changes, base_files)
        context = {
            'description': description,
            'labels': set(labels),
            'base': environment['PR_BASE_SHA'],
            'head': environment['PR_HEAD_SHA'],
        }
        return repo, context

    def test_the_limit_itself_passes(self):
        repo, context = self.context({'docs/notes.md': lines(1500)})
        self.assertEqual(check_pull_request_size(context, repo.root), 1500)

    def test_one_line_over_the_limit_fails(self):
        repo, context = self.context({'docs/notes.md': lines(1501)})
        with self.assertRaisesRegex(ValueError, '1501 changed lines, above the 1500 line limit'):
            check_pull_request_size(context, repo.root)

    def test_deletions_count(self):
        repo, context = self.context({'docs/notes.md': None}, base_files={'docs/notes.md': lines(1501)})
        with self.assertRaisesRegex(ValueError, '1501 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_lockfiles_and_generated_files_do_not_count(self):
        changes = {
            'Cargo.lock': lines(2000),
            'package-lock.json': lines(2000),
            'automation/tooling/requirements.txt': lines(2000),
            'protocol/typescript/src/validator_generated.d.ts': lines(2000),
            'docs/notes.md': lines(10),
        }
        repo, context = self.context(changes)
        self.assertEqual(check_pull_request_size(context, repo.root), 10)

    def test_a_nested_lockfile_name_still_counts(self):
        repo, context = self.context({'docs/package-lock.json': lines(1501)})
        with self.assertRaisesRegex(ValueError, '1501 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_a_change_to_the_generator_output_rule_needs_the_label(self):
        repo, context = self.context({'protocol/generator/outputs.py': 'GENERATED_NAME = None\n'})
        with self.assertRaisesRegex(ValueError, 'changes protocol/generator/outputs.py'):
            check_pull_request_size(context, repo.root)

    def test_generated_names_count_outside_the_generator_folders_only(self):
        changes = {'server/src/handlers_generated.rs': lines(1000), 'web/src/api_generated.ts': lines(2000)}
        repo, context = self.context({**changes, 'protocol/rust/src/notes_generated.md': lines(501)})
        with self.assertRaisesRegex(ValueError, '1501 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_a_similar_name_still_counts(self):
        repo, context = self.context({'docs/notes_generated_by_hand.md': lines(1501)})
        with self.assertRaisesRegex(ValueError, '1501 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_an_attributes_change_needs_the_label(self):
        changes = {'.gitattributes': '*.md -diff\n', 'docs/notes.md': lines(1501)}
        repo, context = self.context(changes)
        with self.assertRaisesRegex(ValueError, 'changes .gitattributes'):
            check_pull_request_size(context, repo.root)

    def test_an_attributes_change_passes_with_the_label(self):
        changes = {'docs/.gitattributes': '*.md -diff\n'}
        repo, context = self.context(changes, 'Size: attributes change.\n', ['large-pull-request'])
        check_pull_request_size(context, repo.root)

    def test_uncommitted_attributes_stop_the_count(self):
        repo, context = self.context({'docs/notes.md': lines(1501)})
        (repo.root / 'docs' / '.gitattributes').write_text('*.md -diff\n')
        with self.assertRaisesRegex(ValueError, 'uncommitted .gitattributes'):
            check_pull_request_size(context, repo.root)

    def test_a_pure_move_counts_nothing(self):
        base = {'docs/old.md': lines(1600)}
        repo, context = self.context({'docs/old.md': None, 'docs/new.md': lines(1600)}, base_files=base)
        self.assertEqual(check_pull_request_size(context, repo.root), 0)

    def test_a_move_with_an_edit_counts_as_deleted_and_added(self):
        base = {'docs/old.md': lines(800)}
        repo, context = self.context({'docs/old.md': None, 'docs/new.md': lines(800) + 'extra\n'}, base_files=base)
        with self.assertRaisesRegex(ValueError, '1601 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_a_copy_counts_as_added(self):
        base = {'docs/source.md': lines(1501)}
        repo, context = self.context({'docs/copy.md': lines(1501)}, base_files=base)
        with self.assertRaisesRegex(ValueError, '1501 changed lines'):
            check_pull_request_size(context, repo.root)

    def test_an_edited_move_into_a_generator_folder_still_counts_its_deletion(self):
        base = {'docs/notes.md': lines(800)}
        changes = {'docs/notes.md': None, 'web/src/notes_generated.ts': lines(800) + 'extra\n'}
        repo, context = self.context(changes, base_files=base)
        self.assertEqual(check_pull_request_size(context, repo.root), 800)

    def test_moving_a_counting_rule_file_needs_the_label(self):
        for old, new in (
            ('docs/.gitattributes', 'other/.gitattributes'),
            ('protocol/generator/outputs.py', 'protocol/generator/outputs_moved.py'),
            ('protocol/generator/outputs_draft.py', 'protocol/generator/outputs.py'),
        ):
            with self.subTest(old=old):
                repo, context = self.context({old: None, new: '# rule\n'}, base_files={old: '# rule\n'})
                with self.assertRaisesRegex(ValueError, 'changes (docs/.gitattributes|protocol/generator/outputs)'):
                    check_pull_request_size(context, repo.root)

    def test_exact_moves_count_nothing_with_a_rename_limit_of_one(self):
        base = {f'docs/old{number}.md': lines(600) + f'{number}\n' for number in range(3)}
        changes = {name: None for name in base}
        changes.update({name.replace('old', 'new'): content for name, content in base.items()})
        repo, context = self.context(changes, base_files=base)
        repo.git('config', 'diff.renameLimit', '1')
        self.assertEqual(check_pull_request_size(context, repo.root), 0)

    def test_binary_files_do_not_count(self):
        repo, context = self.context({'docs/notes.md': lines(10)})
        (repo.root / 'image.bin').write_bytes(b'\0' * 100_000)
        repo.commit()
        context['head'] = repo.head()
        self.assertEqual(check_pull_request_size(context, repo.root), 10)

    def test_the_label_with_a_reason_allows_a_large_change(self):
        description = 'Size: the generated contract cannot be split.\n'
        repo, context = self.context({'docs/notes.md': lines(1501)}, description, ['large-pull-request'])
        self.assertEqual(check_pull_request_size(context, repo.root), 1501)

    def test_the_label_needs_a_reason(self):
        repo, context = self.context({'docs/notes.md': lines(1501)}, 'Size:\n', ['large-pull-request'])
        with self.assertRaisesRegex(ValueError, 'needs a Size: line'):
            check_pull_request_size(context, repo.root)

    def test_a_reason_inside_a_comment_does_not_count(self):
        description = '<!--\nSize: hidden\n-->\n'
        repo, context = self.context({'docs/notes.md': lines(1501)}, description, ['large-pull-request'])
        with self.assertRaisesRegex(ValueError, 'needs a Size: line'):
            check_pull_request_size(context, repo.root)

    def test_a_reason_without_the_label_does_not_allow_it(self):
        description = 'Size: too big to split.\n'
        repo, context = self.context({'docs/notes.md': lines(1501)}, description)
        with self.assertRaisesRegex(ValueError, 'large-pull-request'):
            check_pull_request_size(context, repo.root)

    def test_no_comparison_base_skips_the_count(self):
        repo, context = self.context({'docs/notes.md': lines(1501)})
        context['base'] = None
        self.assertIsNone(check_pull_request_size(context, repo.root))

    def test_the_pull_request_guard_runs_the_size_check(self):
        # The changelog file adds three lines, so the total is 1501.
        repo, environment = self.pull_request({'docs/notes.md': lines(1498), **MAIN_CHANGELOG})
        result = self.run_guard(repo, 'check_pr.py', {**environment, 'PR_DESCRIPTION': '', 'PR_LABELS': ''})
        self.assertEqual(result.returncode, 1)
        self.assertIn('1501 changed lines', result.stderr)
