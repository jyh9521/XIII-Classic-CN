"""Fetch the pinned third-party build inputs into deps/ (ignored by git) and verify them.

  python tools/deps.py                 download what is missing, check every hash
  python tools/deps.py --seed <dir>    take matching files (same name and hash) from <dir> first

Every file is checked against the SHA-256 in deps.json; a mismatch stops the build.
"""
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEPS = ROOT / 'deps'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def seeded(seed, name, digest):
    if not seed:
        return None
    for p in Path(seed).rglob(name):
        data = p.read_bytes()
        if sha(data) == digest:
            return data
    return None


def fetch(seed=None):
    spec = json.loads((ROOT / 'deps.json').read_text(encoding='utf-8'))
    for d in spec:
        outs = [DEPS / f['to'] for f in d.get('extract', [])] or [DEPS / d['to']]
        wanted = [f['sha256'] for f in d.get('extract', [])] or [d['sha256']]
        if all(o.exists() and sha(o.read_bytes()) == w for o, w in zip(outs, wanted)):
            continue
        name = d['url'].rsplit('/', 1)[1].replace('%5B', '[').replace('%5D', ']')
        data = seeded(seed, name, d['sha256'])
        if data is None:
            print('downloading', d['url'])
            with urllib.request.urlopen(d['url']) as r:
                data = r.read()
        if sha(data) != d['sha256']:
            sys.exit(f'{d["url"]}: sha256 {sha(data)} does not match deps.json')
        if 'extract' in d:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for f in d['extract']:
                    member = z.read(f['member'])
                    if sha(member) != f['sha256']:
                        sys.exit(f'{f["member"]}: unexpected content')
                    (DEPS / f['to']).parent.mkdir(parents=True, exist_ok=True)
                    (DEPS / f['to']).write_bytes(member)
        else:
            (DEPS / d['to']).parent.mkdir(parents=True, exist_ok=True)
            (DEPS / d['to']).write_bytes(data)
    print('dependencies verified in', DEPS)


if __name__ == '__main__':
    fetch(sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == '--seed' else None)
