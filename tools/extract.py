"""Extract display strings from the game's .int files into per-file catalogs (data contract v1).

Usage: python extract.py <game>/system work/catalog
(The catalogs hold the game text, so they stay out of the repository.)
Existing catalogs are merged by id: a changed source keeps its target as a draft needing review.
"""
import glob
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from intfile import CANVAS_FILES_EXCLUDED, parse  # noqa: E402

SOURCE_REVISION = 'steam-1170760'


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def role(span):
    if '/Sentences.' in span.id:
        return 'dialogue'
    return 'other'


def main():
    system, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    total = 0
    for path in sorted(glob.glob(str(system / '*.int'))):
        name = os.path.basename(path)
        if name[:-4].lower() in CANVAS_FILES_EXCLUDED:
            continue
        f = parse(path, name)
        cat_path = out / (name[:-4] + '.json')
        old = {}
        if cat_path.exists():
            old = {e['id']: e for e in json.loads(cat_path.read_text(encoding='utf-8'))['strings']}
        entries = []
        for sp in f.spans:
            e = {
                'id': sp.id, 'resource': f'system/{name}', 'context': sp.context, 'text_role': role(sp),
                'source': sp.text, 'source_sha256': sha(sp.text), 'target': None,
                'disposition': 'untranslated', 'review': 'draft', 'review_source_sha256': None, 'reason': '',
            }
            if sp.text.strip() == '':
                e.update(target=sp.text, disposition='keep_source', reason='empty in the source')
            prev = old.get(sp.id)
            if prev:
                for k in ('target', 'disposition', 'review', 'review_source_sha256', 'reason', 'text_role', 'context'):
                    e[k] = prev[k]
                if prev['source_sha256'] != e['source_sha256']:
                    e['review'] = 'needs_review'
            entries.append(e)
        cat = {'schema_version': 1, 'locale': 'zh-CN', 'source_revision': SOURCE_REVISION, 'strings': entries}
        cat_path.write_text(json.dumps(cat, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        total += len(entries)
        print(f'{name}: {len(entries)}')
    print('total', total)


if __name__ == '__main__':
    main()
