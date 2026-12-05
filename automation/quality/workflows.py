from pathlib import Path

from automation.output import quiet
from automation.quality.files import require_tools, run

WORKFLOW_DIRECTORY = Path('.github/workflows')
DEPENDABOT_CONFIGURATION = Path('.github/dependabot.yml')


def workflows(root, files):
    require_tools('actionlint', 'shellcheck', 'zizmor')
    sources = [path for path in files if path.parent == WORKFLOW_DIRECTORY and path.suffix in {'.yml', '.yaml'}]
    audited = [*sources, *([DEPENDABOT_CONFIGURATION] if DEPENDABOT_CONFIGURATION in files else [])]
    if not audited:
        print('SKIP: no GitHub workflow files.')
        return
    if sources:
        run(['actionlint', '-no-color', *sources], root)
    # Offline keeps the check deterministic. The online audits need a GitHub token.
    run(['zizmor', '--offline', '--no-progress', *quiet('--quiet'), *audited], root)
