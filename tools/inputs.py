"""Supported-input manifest (baseline G0): every original game file the build reads.

  python tools/inputs.py record "<XIII - Classic>"   rewrite manifests/inputs-steam.json
  python tools/inputs.py verify "<XIII - Classic>"   check the originals against it

The originals are read from XIII-CN-Backup/ when the game already carries the patch, so a
patched folder verifies against the same clean hashes. Only hashes and sizes are recorded.
"""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / 'manifests' / 'inputs-steam.json'
BACKUP_DIR = 'XIII-CN-Backup'

# Files the build reads, plus the executables the runtime module hooks (checked, not read).
RUNTIME = ['system/XIII.exe', 'system/Engine.dll', 'system/Core.dll']
TEXTURES = ['TexturesPC/XIIIMenu.utx', 'TexturesPC/XIIIMenuStart.utx', 'TexturesPC/XIIIVignettes.utx']


def original(game, rel):
    b = Path(game) / BACKUP_DIR / rel
    return b if b.exists() else Path(game) / rel


def consumed(game):
    sys.path.insert(0, str(ROOT / 'tools'))
    from intfile import CANVAS_FILES_EXCLUDED
    ints = sorted(p.name for p in (Path(game) / 'system').glob('*.int')
                  if p.stem.lower() not in CANVAS_FILES_EXCLUDED)
    files = [('system/' + n, 'text') for n in ints]
    files += [(t, 'texture') for t in TEXTURES]
    files += [(r, 'runtime') for r in RUNTIME]
    return files


def entry(game, rel, role):
    p = original(game, rel)
    data = p.read_bytes()
    return {'path': rel, 'role': role, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def record(game):
    m = {'game': 'XIII - Classic', 'platform': 'Windows (Steam)', 'build': 'Steam app 1170760, depot as installed 2026-12',
         'files': [entry(game, rel, role) for rel, role in consumed(game)]}
    MANIFEST.parent.mkdir(exist_ok=True)
    MANIFEST.write_text(json.dumps(m, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(m["files"])} files recorded in {MANIFEST.relative_to(ROOT)}')


def verify(game):
    """Return a list of problems; empty means the inputs are the supported ones."""
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    problems = []
    listed = {f['path'] for f in m['files']}
    for f in m['files']:
        p = original(game, f['path'])
        if not p.exists():
            problems.append(f'missing: {f["path"]}')
            continue
        got = hashlib.sha256(p.read_bytes()).hexdigest()
        if got != f['sha256']:
            problems.append(f'unexpected content: {f["path"]} (sha256 {got[:16]}…, expected {f["sha256"][:16]}…)')
    for rel, _ in consumed(game):
        if rel not in listed:
            problems.append(f'unlisted input: {rel}')
    return problems


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in ('record', 'verify'):
        sys.exit(__doc__)
    if sys.argv[1] == 'record':
        record(sys.argv[2])
    else:
        bad = verify(sys.argv[2])
        for b in bad:
            print(b)
        print('inputs match the manifest' if not bad else f'{len(bad)} input problem(s)')
        sys.exit(1 if bad else 0)
