from automation.quality.files import (
    CONFIGURATION_SUFFIXES,
    JAVASCRIPT_SUFFIXES,
    TYPESCRIPT_SUFFIXES,
    prettier,
    require_tools,
    run,
)
from automation.quality.projects import typescript_projects


def javascript(root, files, action, typed=False):
    require_tools('eslint', 'prettier', 'tsc')
    suffixes = TYPESCRIPT_SUFFIXES if typed else JAVASCRIPT_SUFFIXES
    sources = [path for path in files if path.suffix in suffixes]
    if action == 'lint':
        if typed:
            typescript_projects(root, files)
        if sources:
            run(
                [
                    'eslint',
                    '--config',
                    '/opt/quality/eslint.config.mjs',
                    '--max-warnings',
                    '0',
                    '--no-warn-ignored',
                    *sources,
                ],
                root,
            )
    else:
        sources = [
            path
            for path in files
            if path.suffix in JAVASCRIPT_SUFFIXES | TYPESCRIPT_SUFFIXES or path.suffix in CONFIGURATION_SUFFIXES
        ]
        if sources:
            prettier(root, sources, action)
