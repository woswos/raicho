from automation.output import verbose
from automation.paths import REPOSITORY_ROOT
from automation.quality.files import regular_file, require_tools, run
from automation.quality.javascript import prettier


def markdown(root, files, action):
    require_tools('markdownlint-cli2', 'prettier')
    sources = [path for path in files if path.suffix == '.md']
    if not sources:
        return
    if action != 'lint':
        prettier(root, sources, action)
        return
    configuration = regular_file(REPOSITORY_ROOT / '.markdownlint-cli2.jsonc', 'markdownlint configuration')
    # A leading colon makes markdownlint-cli2 read each argument as a literal path, not a glob.
    arguments = ['markdownlint-cli2', '--config', configuration, *(f':{path}' for path in sources)]
    # markdownlint-cli2 has no quiet flag. Its banner and progress go to stdout, and findings go to stderr.
    run(arguments, root, capture=not verbose())
