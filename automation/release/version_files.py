"""Write a product version into VERSION, Cargo.toml, Cargo.lock, and the extension manifests."""

import re

from automation.release.version import MANIFEST_VERSION, WORKSPACE_VERSION, extension_manifests, parse_version
from automation.release.version_lock import replace_lock_version


def replace_workspace_version(text, version):
    parse_version(version)
    section = None
    replaced = False
    lines = []
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith('[') and stripped.endswith(']'):
            section = stripped
        if section == '[workspace.package]' and not replaced:
            match = WORKSPACE_VERSION.match(line.rstrip('\n'))
            if match:
                newline = '\n' if line.endswith('\n') else ''
                line = f'{match.group(1)}{version}{match.group(2)}{newline}'
                replaced = True
        lines.append(line)
    if not replaced:
        raise ValueError('Cargo.toml is missing the workspace package version.')
    return ''.join(lines)


def replace_manifest_version(text, version):
    parse_version(version)
    matches = list(MANIFEST_VERSION.finditer(text))
    if len(matches) != 1:
        raise ValueError('An extension manifest must contain one version.')

    def substitute(match):
        return re.sub(r'"[^"]*"$', f'"{version}"', match.group(0))

    return MANIFEST_VERSION.sub(substitute, text, count=1)


def write_product_version(root, version):
    for path, text in product_version_files(root, version).items():
        path.write_text(text)


def product_version_files(root, version):
    cargo = root / 'Cargo.toml'
    lockfile = root / 'Cargo.lock'
    cargo_text = cargo.read_text()
    replacements = {
        root / 'VERSION': f'{version}\n',
        cargo: replace_workspace_version(cargo_text, version),
        lockfile: replace_lock_version(root, cargo_text, lockfile.read_text(), version),
    }
    for relative in extension_manifests(root):
        path = root / relative
        replacements[path] = replace_manifest_version(path.read_text(), version)
    return replacements
