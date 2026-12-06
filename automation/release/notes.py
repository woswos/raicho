"""Print one changelog section for use as release notes.

python3 -B -m automation.release.notes VERSION [CHANGELOG_PATH]
"""

import sys
from pathlib import Path

from automation.paths import REPOSITORY_ROOT
from automation.release.changelog import release_notes
from automation.release.version import parse_version


def main():
    if len(sys.argv) not in (2, 3):
        print('usage: python3 -B -m automation.release.notes VERSION [CHANGELOG_PATH]', file=sys.stderr)
        return 1
    changelog = Path(sys.argv[2]) if len(sys.argv) == 3 else REPOSITORY_ROOT / 'CHANGELOG.md'
    try:
        version = sys.argv[1].removeprefix('v')
        parse_version(version)
        sys.stdout.write(release_notes(changelog.read_text(), version))
    except (OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
