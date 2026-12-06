from pathlib import Path

from automation.output import quiet
from automation.quality.files import require_tools, run

WORKFLOW_DIRECTORY = Path('.github/workflows')


def workflows(root, files):
    require_tools('actionlint', 'shellcheck', 'zizmor')
    sources = [path for path in files if path.parent == WORKFLOW_DIRECTORY and path.suffix in {'.yml', '.yaml'}]
    if not sources:
        print('SKIP: no GitHub workflow files.')
        return
    run(['actionlint', '-no-color', *sources], root)
    # Offline keeps the check deterministic. The online audits need a GitHub token.
    run(['zizmor', '--offline', '--no-progress', *quiet('--quiet'), *sources], root)
