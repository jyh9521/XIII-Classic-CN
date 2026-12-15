"""Apply the zh-CN sentence-ending rule to translation-memory targets.

For every source string used in a non-dialogue entry, a sentence that ends
in 。 and contains no comma or enumeration comma loses its 。 when it ends the
line (end of text or before a | line break); inside a line, it is joined to
the next sentence with ，.
"""
import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def fix(t):
    parts = re.split(r'(?<=[。！？!?])', t)
    out = []
    for i, s in enumerate(parts):
        if s.endswith('。') and not re.search('[，、,]', s):
            rest = ''.join(parts[i + 1:])
            if not rest.strip() or rest.lstrip(' ').startswith('|'):
                s = s[:-1]
            else:
                s = s[:-1] + '，'
                # the joined sentence now has a comma; carry it into the next one
                parts[i + 1] = s + parts[i + 1].lstrip(' ')
                continue
        out.append(s)
    return ''.join(out)


def main():
    work = ROOT / 'work'
    other = set()
    for f in glob.glob(str(work / 'catalog' / '*.json')):
        for e in json.load(open(f, encoding='utf-8'))['strings']:
            if e['text_role'] == 'other':
                other.add(e['source'])
    n = 0
    for f in sorted(glob.glob(str(work / 'tm' / '*.json'))):
        tm = json.load(open(f, encoding='utf-8'))
        changed = False
        for s, t in tm.items():
            if s in other and t:
                nt = fix(t)
                if nt != t:
                    tm[s] = nt
                    changed = True
                    n += 1
        if changed:
            json.dump(tm, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print(n, 'targets changed')


if __name__ == '__main__':
    sys.exit(main())
