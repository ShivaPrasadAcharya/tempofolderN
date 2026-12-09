#!/usr/bin/env python3
"""Build the folder catalogue and optionally stage the Pages site."""
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESERVED = {'assets', 'scripts', '_site'}
SYSTEM_NAMES = {'thumbs.db', 'desktop.ini', '.ds_store', 'readme.txt.placeholder'}
AUTO_KEYS = ('path', 'folder', 'name', 'extension', 'size', 'updatedAt', 'uploadedAt')


def read_previous():
    index_path = ROOT / 'files-index.js'
    if not index_path.exists():
        return {}, {}
    source = index_path.read_text(encoding='utf-8')
    prefix = 'window.RAYA_INDEX = '
    if not source.startswith(prefix):
        raise ValueError('files-index.js must start with the catalogue assignment.')
    try:
        previous = json.loads(source[len(prefix):].strip().removesuffix(';'))
    except json.JSONDecodeError as error:
        raise ValueError('files-index.js must contain valid catalogue data to preserve remarks.') from error
    if not isinstance(previous, dict) or not isinstance(previous.get('files'), list):
        raise ValueError('files-index.js must contain a files list to preserve remarks.')
    existing = {entry['path']: entry for entry in previous['files']
                if isinstance(entry, dict) and isinstance(entry.get('path'), str)}
    return existing, previous


def git_dates(*options):
    """Map 'Files/...' path -> ISO time of the newest matching commit."""
    dates = {}
    try:
        out = subprocess.run(
            ['git', '-c', 'core.quotepath=off', 'log', '--format=@@%cI', '--name-only', *options, '--'],
            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return dates
    current = None
    for line in out.splitlines():
        if line.startswith('@@'):
            current = line[2:].strip()
        elif line.strip() and current:
            dates.setdefault(line.strip(), current)  # newest commit is listed first
    return dates


def hidden(parts):
    return any(p.startswith('.') for p in parts)


def content_folders():
    for folder in sorted(ROOT.iterdir()):
        if not folder.is_dir() or folder.is_symlink() or folder.name.startswith('.') or folder.name in RESERVED:
            continue
        if folder.name == 'Folder':
            for child in sorted(folder.iterdir()):
                if child.is_dir() and not child.is_symlink() and not child.name.startswith('.'):
                    yield child
            if not any(p.is_file() and not p.is_symlink() and not p.name.startswith('.') for p in folder.iterdir()):
                continue
        yield folder


def collect():
    for folder in content_folders():
        paths = folder.iterdir() if folder == ROOT / 'Folder' else folder.rglob('*')
        for path in sorted(paths):
            if path.is_file() and not path.is_symlink() and not hidden(path.relative_to(folder).parts):
                yield folder.relative_to(ROOT).as_posix(), path


def build():
    existing, previous = read_previous()
    dates = git_dates()
    uploads = git_dates('--diff-filter=A', '--no-renames')
    files = []
    for folder, path in collect():
        if path.name.lower() in SYSTEM_NAMES:
            continue
        relative = path.relative_to(ROOT).as_posix()
        stat = path.stat()
        updated = dates.get(relative) or datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
        extra = existing.get(relative, {})
        entry = {'path': relative, 'folder': folder, 'name': path.name,
                 'extension': path.suffix.lstrip('.').lower(), 'size': stat.st_size,
                 'updatedAt': updated, 'uploadedAt': uploads.get(relative) or extra.get('uploadedAt') or updated,
                 'remarks': str(extra.get('remarks', ''))}
        for key, value in extra.items():  # keep openText, downloadText and any other manual field
            if key not in AUTO_KEYS and key != 'remarks' and value not in (None, ''):
                entry[key] = value
        files.append(entry)
    # Keep the old timestamp when nothing changed, so CI does not commit on every run.
    generated = datetime.now(timezone.utc).isoformat()
    aliases = json.loads((ROOT / 'Rename.json').read_text(encoding='utf-8-sig'))
    if not isinstance(aliases, dict) or not all(isinstance(name, str) for name in aliases.values()):
        raise ValueError('Rename.json must map folder paths to display names in double quotes.')
    if previous.get('files') == files and previous.get('folderAliases') == aliases and previous.get('generatedAt'):
        generated = previous['generatedAt']
    index = {'generatedAt': generated, 'folderAliases': aliases, 'folders': [p.relative_to(ROOT).as_posix() for p in content_folders()], 'files': files}
    # External JavaScript works when index.html is opened locally, as well as on Pages.
    serialized = json.dumps(index, ensure_ascii=False, indent=2).replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    (ROOT / 'files-index.js').write_text('window.RAYA_INDEX = ' + serialized + ';\n', encoding='utf-8')
    print(f'Indexed {len(files)} files in {len({f["folder"] for f in files})} folders.')
    return index


def make_photo_preview(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open('rb') as photo:
        result = subprocess.run(['convert', 'heic:-[0]', '-auto-orient', '-resize',
                                 '2560x2560>', '-background', 'white', '-alpha', 'remove',
                                 '-strip', '-quality', '88', str(target)], stdin=photo)
    if result.returncode:
        target.unlink(missing_ok=True)
        print(f'Preview unavailable for {source.name}', file=sys.stderr)
        return False
    return True


def package_site(index):
    destination = ROOT / '_site'
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir()
    for filename in ('index.html', 'files-index.js'):
        shutil.copy2(ROOT / filename, destination / filename)
    shutil.copytree(ROOT / 'assets', destination / 'assets')
    for entry in index['files']:
        target = destination / entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / entry['path'], target)
        if entry['extension'] in ('heic', 'heif'):
            preview_path = 'assets/photo-previews/' + entry['path'] + '.jpg'
            if make_photo_preview(target, destination / preview_path):
                entry['previewPath'] = preview_path
    index['repository'] = os.environ.get('GITHUB_REPOSITORY', '')
    serialized = json.dumps(index, ensure_ascii=True)
    (destination / 'files-index.js').write_text('window.RAYA_INDEX = ' + serialized + ';\n', encoding='utf-8')
    (destination / '.nojekyll').touch()


if __name__ == '__main__':
    index = build()
    if '--site' in sys.argv:
        package_site(index)

