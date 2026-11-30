"""Fail when a relative link or image in a Markdown file points at nothing.

GitHub renders a broken link without complaint, and documents move and headings
change wording, so every relative destination must resolve to a file inside the
repository and every anchor to a heading of its target.
"""

import subprocess
import sys
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

from automation.paths import REPOSITORY_ROOT
from automation.repository.check_doc_naming import markdown_names
from automation.repository.check_source_naming import EXCLUDED

# Source discovery skips historical references, and the formatters skip the font provenance, which quotes its license.
EXCLUDED_PATHS = ('assets/brand/references', 'assets/brand/fonts')
PARSER = MarkdownIt('commonmark')


def parse(cache, path):
    if path not in cache:
        cache[path] = PARSER.parse(path.read_text())
    return cache[path]


def heading_text(token):
    return ''.join(child.content for child in token.children or [] if child.type in {'text', 'code_inline'})


def slug(heading):
    # GitHub drops punctuation and symbols and keeps letters, digits, and the marks that combine with them.
    kept = (
        character
        for character in heading.strip().lower()
        if character in '-_ ' or unicodedata.category(character)[0] in 'LMN'
    )
    return ''.join(kept).replace(' ', '-')


def anchors(tokens):
    counts = {}
    found = set()
    for index, token in enumerate(tokens):
        if token.type == 'heading_open':
            base = candidate = slug(heading_text(tokens[index + 1]))
            # GitHub numbers a repeated slug until it finds one that no earlier heading uses.
            while candidate in found:
                counts[base] = counts.get(base, 0) + 1
                candidate = f'{base}-{counts[base]}'
            found.add(candidate)
    return found


def srcset_urls(value):
    # A URL may hold commas. A candidate ends at a comma that closes the URL token or sits in its descriptor.
    urls = []
    in_descriptor = False
    for token in value.split():
        if in_descriptor:
            comma, token = token.partition(',')[1:]
            in_descriptor = not comma
            if not token:
                continue
        url = token.rstrip(',')
        if url:
            urls.append(url)
        in_descriptor = bool(url) and not token.endswith(',')
    return urls


class HtmlDestinations(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            # HTML ignores whitespace around a URL in an attribute.
            url = (value or '').strip(' \t\n\f\r')
            if name == 'href':
                self.found.append(('link', url))
            elif name == 'src':
                self.found.append(('image', url))
            elif name == 'srcset':
                self.found.extend(('image', url) for url in srcset_urls(value or ''))


def html_destinations(markup):
    parser = HtmlDestinations()
    parser.feed(markup)
    parser.close()
    return parser.found


def destinations(tokens):
    for token in tokens:
        if token.type == 'html_block':
            yield from html_destinations(token.content)
        for child in token.children or []:
            if child.type == 'link_open':
                yield 'link', child.attrGet('href') or ''
            elif child.type == 'image':
                yield 'image', child.attrGet('src') or ''
            elif child.type == 'html_inline':
                yield from html_destinations(child.content)


def link_failure(root, source, kind, destination, cache):
    parts = urlsplit(destination)
    if parts.scheme or parts.netloc:
        return None
    target, anchor = unquote(parts.path), unquote(parts.fragment)
    if kind == 'image' and not target:
        return 'image has no destination'
    base = root if target.startswith('/') else source.parent
    path = (base / target.lstrip('/')).resolve() if target else source
    if not path.is_relative_to(root):
        return f'outside the repository {target}'
    if not path.exists():
        return f'missing {target}'
    if kind == 'image' and not path.is_file():
        return f'image is not a file {target}'
    if anchor:
        # GitHub shows a directory's README, so an anchor on a directory link points into it.
        document = path / 'README.md' if path.is_dir() else path
        # GitHub lowercases the fragment before it looks for the heading.
        known = anchors(parse(cache, document)) if document.is_file() else set()
        if document.suffix == '.md' and anchor.lower() not in known:
            return f'missing anchor {target}#{anchor}'
    return None


def excluded(path):
    return EXCLUDED.intersection(path.parts[:-1]) or any(path.is_relative_to(prefix) for prefix in EXCLUDED_PATHS)


def check_links(root):
    root = Path(root).resolve()
    try:
        names = markdown_names(root)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        return [f'cannot list Markdown files: {error}']
    cache = {}
    failures = []
    for name in names:
        source = root / name
        if excluded(Path(name)) or source.is_symlink() or not source.is_file():
            continue
        try:
            for kind, destination in destinations(parse(cache, source)):
                failure = link_failure(root, source, kind, destination, cache)
                if failure:
                    failures.append(f'{name}: {failure}')
        except (OSError, ValueError) as error:
            failures.append(f'cannot check links in {name}: {error}')
    return failures


def main():
    if len(sys.argv) > 2:
        print('FAIL: expected at most one repository root argument', file=sys.stderr)
        return 1
    root = Path(sys.argv[1]).resolve() if len(sys.argv) == 2 else REPOSITORY_ROOT
    failures = check_links(root)
    for failure in failures:
        print(f'FAIL: {failure}', file=sys.stderr)
    if failures:
        return 1
    print('links check passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
