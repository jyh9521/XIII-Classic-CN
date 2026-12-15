"""Install or remove the built patch in a game folder, keeping the original files.

  python tools/install.py install   "<XIII - Classic>" [dist dir]
  python tools/install.py uninstall "<XIII - Classic>"

Before a file is overwritten for the first time, the original goes to XIII-CN-Backup/ with the
same relative path; files the patch adds are listed in XIII-CN-Backup/added.txt. Reinstalling
keeps the first backup, so the originals survive any number of updates. Uninstall puts every
original back and deletes the added files.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP = 'XIII-CN-Backup'


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def install(game, dist):
    if not (game / 'system' / 'XIII.exe').exists():
        sys.exit(f'{game} does not look like the XIII - Classic folder')
    backup = game / BACKUP
    backup.mkdir(exist_ok=True)
    added_list = backup / 'added.txt'
    added = set(added_list.read_text(encoding='utf-8').splitlines()) if added_list.exists() else set()
    count = 0
    for src in sorted(p for p in dist.rglob('*') if p.is_file()):
        rel = src.relative_to(dist)
        dst = game / rel
        saved = backup / rel
        if dst.exists() and not saved.exists() and rel.as_posix() not in added:
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, saved)
        elif not dst.exists() and not saved.exists():
            added.add(rel.as_posix())
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if digest(src) != digest(dst):
            sys.exit(f'copy of {rel} did not verify')
        count += 1
    added_list.write_text('\n'.join(sorted(added)) + '\n', encoding='utf-8')
    print(f'installed {count} files; originals in {backup}')


def uninstall(game):
    backup = game / BACKUP
    if not backup.exists():
        sys.exit('no backup found, nothing to undo')
    added_list = backup / 'added.txt'
    for rel in (added_list.read_text(encoding='utf-8').splitlines() if added_list.exists() else []):
        if rel and (game / rel).exists():
            (game / rel).unlink()
    for saved in sorted(p for p in backup.rglob('*') if p.is_file() and p != added_list):
        rel = saved.relative_to(backup)
        shutil.copy2(saved, game / rel)
    shutil.rmtree(backup)
    print('original files restored')


if __name__ == '__main__':
    action, game = sys.argv[1], Path(sys.argv[2])
    if action == 'install':
        install(game, Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / 'dist' / 'XIII-Classic-CN')
    elif action == 'uninstall':
        uninstall(game)
    else:
        sys.exit(__doc__)
