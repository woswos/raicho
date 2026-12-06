import json
import os
import re
import subprocess

from markdown_it import MarkdownIt

PARSER = MarkdownIt('commonmark')


def git_output(*arguments, root):
    return subprocess.check_output(['git', *arguments], stderr=subprocess.PIPE, cwd=root)


def commit_sha(value, name, root):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-fA-F]{40}|[0-9a-fA-F]{64}', value):
        raise ValueError(f'{name} must be a full commit SHA')
    try:
        git_output('cat-file', '-e', f'{value}^{{commit}}', root=root)
    except subprocess.CalledProcessError:
        raise ValueError(f'{name} commit is unavailable locally: {value}') from None
    return value


def load_context(root):
    event_path = os.environ.get('GITHUB_EVENT_PATH')
    if event_path:
        event = json.loads((root / event_path).read_text())
        pull_request = event.get('pull_request') if isinstance(event, dict) else None
        if not isinstance(pull_request, dict):
            raise ValueError('GitHub event has no pull_request object')
        description = pull_request.get('body')
        description = '' if description is None else description
        label_items = pull_request.get('labels')
        if not isinstance(label_items, list) or any(
            not isinstance(label, dict) or not isinstance(label.get('name'), str) for label in label_items
        ):
            raise ValueError('GitHub event labels must be objects with string names')
        labels = [label['name'] for label in label_items]
        base = pull_request.get('base')
        head = pull_request.get('head')
        if not isinstance(base, dict) or not isinstance(head, dict):
            raise ValueError('GitHub event is missing base/head metadata')
        base_sha = commit_sha(base.get('sha'), 'PR base', root)
        head_sha = commit_sha(head.get('sha'), 'PR head', root)
        branch = head.get('ref')
        if not isinstance(branch, str) or not branch:
            raise ValueError('GitHub event is missing the head branch name')
        user = pull_request.get('user')
        login = user.get('login') if isinstance(user, dict) else None
        author = login if isinstance(login, str) else None
    else:
        # Only GitHub's event names the author, so a local run never counts as a bot pull request.
        author = None
        description = os.environ.get('PR_DESCRIPTION', '')
        labels = [label.strip() for label in os.environ.get('PR_LABELS', '').split(',') if label.strip()]
        base_value = os.environ.get('PR_BASE_SHA', '')
        base_sha = commit_sha(base_value, 'PR base', root) if base_value else None
        head_value = os.environ.get('PR_HEAD_SHA') or git_output('rev-parse', 'HEAD', root=root).decode().strip()
        head_sha = commit_sha(head_value, 'PR head', root)
        branch = os.environ.get('PR_HEAD_REF') or current_branch(root)
        author = None
    if not isinstance(description, str):
        raise ValueError('PR description must be a string or null')
    return {
        'description': description,
        'labels': set(labels),
        'author': author,
        'base': base_sha,
        'head': head_sha,
        'branch': branch,
        'author': author,
    }


def current_branch(root):
    try:
        return git_output('symbolic-ref', '--short', '-q', 'HEAD', root=root).decode().strip() or None
    except subprocess.CalledProcessError:
        return None


def changed_paths(context, root):
    if context['base'] is None:
        return None
    comparison = f'{context["base"]}...{context["head"]}'
    output = git_output('diff', '--name-only', '-z', '--no-renames', comparison, '--', root=root)
    return [os.fsdecode(path) for path in output.split(b'\0') if path]


def changed_entries(context, root):
    # Git status letters, so a guard can tell an added file from a modified, deleted, or retyped one.
    if context['base'] is None:
        return None
    comparison = f'{context["base"]}...{context["head"]}'
    output = git_output('diff', '--name-status', '-z', '--no-renames', comparison, '--', root=root)
    fields = [os.fsdecode(field) for field in output.split(b'\0') if field]
    return list(zip(fields[0::2], fields[1::2], strict=True))


def visible_text(inline):
    # Rebuild the paragraph from its parsed pieces, so a comment is dropped by its token and not by its text.
    parts = []
    destination = ''
    for child in inline.children:
        if child.type in ('softbreak', 'hardbreak'):
            parts.append('\n')
        elif child.type == 'link_open':
            # A link or an image keeps its syntax, so the path check rejects it instead of reading its label.
            destination = child.attrGet('href') or ''
            parts.append('[')
        elif child.type == 'link_close':
            parts.append(f']({destination})')
        elif child.type == 'image':
            parts.append(f'![{child.content}]({child.attrGet("src") or ""})')
        elif child.type == 'html_inline':
            parts.append('' if child.content.startswith('<!--') else child.content)
        elif child.type == 'code_inline':
            parts.append(f'{child.markup}{child.content}{child.markup}')
        else:
            parts.append(child.content or child.markup)
    return ''.join(parts)


def description_references(description, names=('Design', 'Decision')):
    references = []
    tokens = PARSER.parse(description)
    pattern = '(' + '|'.join(re.escape(name) for name in names) + r'):[ \t]*(.*)'
    for index, token in enumerate(tokens):
        if token.level != 0 or token.type != 'paragraph_open':
            continue
        for line in visible_text(tokens[index + 1]).split('\n'):
            match = re.fullmatch(pattern, line.strip())
            if match:
                references.append((match[1], match[2].strip()))
    return references


def regular_file_at(commit, path, root):
    output = git_output('ls-tree', '-z', commit, '--', path, root=root)
    entries = [entry for entry in output.split(b'\0') if entry]
    if len(entries) != 1:
        return False
    metadata, name = entries[0].split(b'\t', 1)
    mode, kind, object_id = metadata.split()
    return os.fsdecode(name) == path and mode in {b'100644', b'100755'} and kind == b'blob'


def regular_file_in_change(context, path, root):
    commit = context['head'] if git_output('ls-tree', context['head'], '--', path, root=root) else context['base']
    if commit is None:
        return False
    return regular_file_at(commit, path, root)
