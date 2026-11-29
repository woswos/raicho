from automation.output import quiet
from automation.paths import REPOSITORY_ROOT
from automation.quality.files import regular_file, require_tools, run


def markdown(root, files, action):
    require_tools('markdownlint-cli2', 'prettier')
    sources = [path for path in files if path.suffix == '.md']
    if not sources:
        return
    if action == 'lint':
        configuration = regular_file(REPOSITORY_ROOT / '.markdownlint-cli2.jsonc', 'markdownlint configuration')
        # A leading colon makes markdownlint-cli2 read each argument as a literal path, not a glob.
        run(['markdownlint-cli2', '--config', configuration, *(f':{path}' for path in sources)], root)
        return
    run(
        [
            'prettier',
            '--write' if action == 'format' else '--check',
            *quiet('--log-level', 'warn'),
            '--config',
            REPOSITORY_ROOT / '.prettierrc.json',
            '--ignore-path',
            REPOSITORY_ROOT / '.prettierignore',
            *sources,
        ],
        root,
    )
