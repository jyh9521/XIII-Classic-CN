"""Glossary check: no translation may contain a variant the glossary forbids.

Usage: python tools/check_terms.py [catalog dir]   (default work/catalog)
"""
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    cat_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'work' / 'catalog'
    glossary = json.loads((ROOT / 'locales' / 'zh-CN' / 'glossary.json').read_text(encoding='utf-8'))
    found = 0
    for path in sorted(glob.glob(str(cat_dir / '*.json'))):
        for e in json.loads(Path(path).read_text(encoding='utf-8'))['strings']:
            for g in glossary:
                for bad in g['forbidden']:
                    if e['target'] and bad in e['target']:
                        found += 1
                        print(f"{e['id']}: '{bad}' (use {g['zh']}) | {e['target']}")
    print(f'{len(glossary)} glossary terms, {found} forbidden variants found')
    sys.exit(1 if found else 0)


if __name__ == '__main__':
    main()
