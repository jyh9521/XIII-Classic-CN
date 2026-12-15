"""Install or remove the built patch in a game folder, keeping the original files.

  python tools/install.py install   "<XIII - Classic>" [dist dir]
  python tools/install.py uninstall "<XIII - Classic>" [--force]
  python tools/install.py status    "<XIII - Classic>"

Install:
  1. Preflight: the folder must be XIII - Classic, the build's payload manifest must match the
     files in the dist folder, and every file to be replaced must be either the clean original
     (its hash in manifests/inputs-steam.json, or the backup copy) or the copy a previous install
     of this patch wrote. Anything else is a conflict and nothing is written.
  2. Backup: before a file is replaced for the first time its original goes to XIII-CN-Backup/
     with the same relative path and is verified. Reinstalling keeps that first backup.
  3. Commit: files are copied one at a time; XIII-CN-Backup/install-manifest.json is rewritten
     before and after each file (path, operation, hash before, hash after), so an interrupted
     install can be finished by running install again or undone by uninstall.
  4. Verify: every installed file is read back and compared with the payload hash.

Uninstall restores each replaced original and removes each added file, but only where the
file still has the hash this patch wrote; a file changed since then is reported and left alone
unless --force is given. Restored files are verified against the backup before it is removed.
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP = 'XIII-CN-Backup'
INPUTS = ROOT / 'manifests' / 'inputs-steam.json'


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_state(backup):
    p = backup / 'install-manifest.json'
    if p.exists():
        return json.loads(p.read_text(encoding='utf-8'))
    # installs made before the manifest existed only kept added.txt
    added_list = backup / 'added.txt'
    added = added_list.read_text(encoding='utf-8').splitlines() if added_list.exists() else []
    files = {rel: {'op': 'add', 'before': None, 'after': None} for rel in added if rel}
    for saved in backup.rglob('*'):
        if saved.is_file() and saved.name not in ('added.txt', 'install-manifest.json'):
            files[saved.relative_to(backup).as_posix()] = {'op': 'replace', 'before': digest(saved), 'after': None}
    return {'files': files}


def save_state(backup, state):
    tmp = backup / 'install-manifest.json.tmp'
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    tmp.replace(backup / 'install-manifest.json')


def install(game, dist):
    if not (game / 'system' / 'XIII.exe').exists():
        sys.exit(f'{game} does not look like the XIII - Classic folder')
    manifest_path = dist.parent / 'payload-manifest.json'
    if not manifest_path.exists():
        sys.exit(f'{manifest_path} not found: run tools/build.py first')
    payload = json.loads(manifest_path.read_text(encoding='utf-8'))['files']
    clean = {f['path']: f['sha256'] for f in json.loads(INPUTS.read_text(encoding='utf-8'))['files']}
    backup = game / BACKUP
    state = load_state(backup) if backup.exists() else {'files': {}}

    # preflight: nothing is written until every file checks out
    problems = []
    for f in payload:
        rel = f['path']
        src = dist / rel
        if '..' in Path(rel).parts or Path(rel).is_absolute():
            problems.append(f'bad path in payload: {rel}')
            continue
        if not src.exists() or digest(src) != f['sha256']:
            problems.append(f'payload file missing or changed since the build: {rel}')
            continue
        dst, saved, known = game / rel, backup / rel, state['files'].get(rel)
        if not dst.exists():
            continue
        now = digest(dst)
        if known and (known['op'] == 'add' or known['after'] is None or now in (known['after'], f['sha256'])):
            continue  # this patch's own earlier copy (or one from an install without hashes): repair or upgrade
        if saved.exists() and now == digest(saved):
            continue  # the original, already backed up
        if rel in clean and now != clean[rel]:
            problems.append(f'{rel} differs from the supported original (another mod or a game update?)')
    if problems:
        for p in problems:
            print('CONFLICT', p)
        sys.exit('nothing was written')

    backup.mkdir(exist_ok=True)
    changed = 0
    for f in payload:
        rel = f['path']
        src, dst, saved = dist / rel, game / rel, backup / rel
        entry = state['files'].get(rel)
        if entry is None:
            if dst.exists():
                if not saved.exists():
                    saved.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, saved)
                    if digest(saved) != digest(dst):
                        sys.exit(f'backup of {rel} did not verify; stopped before replacing it')
                entry = {'op': 'replace', 'before': digest(saved), 'after': None}
            else:
                entry = {'op': 'add', 'before': None, 'after': None}
        state['files'][rel] = entry
        if dst.exists() and digest(dst) == f['sha256']:
            entry['after'] = f['sha256']
            continue
        save_state(backup, state)  # journal before the write
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        if digest(dst) != f['sha256']:
            sys.exit(f'copy of {rel} did not verify; run install again or uninstall')
        entry['after'] = f['sha256']
        save_state(backup, state)
        changed += 1
    save_state(backup, state)
    (backup / 'added.txt').unlink(missing_ok=True)
    print(f'{len(payload)} files verified, {changed} written; originals in {backup}')


def uninstall(game, force=False):
    backup = game / BACKUP
    if not backup.exists():
        sys.exit('no backup found, nothing to undo')
    state = load_state(backup)
    conflicts = [rel for rel, e in sorted(state['files'].items())
                 if e['after'] and (game / rel).exists() and digest(game / rel) != e['after']]
    if conflicts and not force:
        for rel in conflicts:
            print('CONFLICT changed after install:', rel)
        sys.exit('nothing was changed; use --force to restore the originals over these files')
    for rel, e in sorted(state['files'].items()):
        dst = game / rel
        if e['op'] == 'add':
            dst.unlink(missing_ok=True)
            parent = dst.parent
            while parent != game and parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
                parent = parent.parent
        else:
            saved = backup / rel
            shutil.copy2(saved, dst)
            if digest(dst) != digest(saved) or (e['before'] and digest(dst) != e['before']):
                sys.exit(f'restore of {rel} did not verify; the backup folder is kept')
    shutil.rmtree(backup)
    print(f'{len(state["files"])} files restored or removed; original state verified')


def status(game):
    backup = game / BACKUP
    if not backup.exists():
        print('not installed')
        return
    for rel, e in sorted(load_state(backup)['files'].items()):
        dst = game / rel
        mark = 'ok' if dst.exists() and e['after'] and digest(dst) == e['after'] else 'CHANGED/MISSING'
        print(f'{mark:16} {e["op"]:8} {rel}')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    action, game = sys.argv[1], Path(sys.argv[2])
    if action == 'install':
        install(game, Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / 'dist' / 'XIII-Classic-CN')
    elif action == 'uninstall':
        uninstall(game, '--force' in sys.argv)
    elif action == 'status':
        status(game)
    else:
        sys.exit(__doc__)
