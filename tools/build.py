"""Build the Chinese patch from the game's .int files, the translations and the font.

  python tools/build.py --game "<XIII - Classic>" [--font LXGWMarkerGothic-Regular.ttf]

Steps: extract spans from the original .int files (the backup copy when the game is already
patched), merge translations, validate tokens, extend the glyph table, encode, then write
dist/XIII-Classic-CN/ laid out like the game folder.

Translation sources, later ones win:
  work/tm/*.json                 {english: chinese} working memory, by exact source text
  locales/zh-CN/strings/*.json   tracked per-id translations (no English inside)
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from cnencoding import THIN, GlyphTable, with_breaks  # noqa: E402
from intfile import CANVAS_FILES_EXCLUDED, parse, rebuild  # noqa: E402

LOCALE = ROOT / 'locales' / 'zh-CN'
DIST = ROOT / 'dist' / 'XIII-Classic-CN'
BACKUP_DIR = 'XIII-CN-Backup'

TOKEN = re.compile(r'%\w+%|%[-+#0-9.]*[a-zA-Z%]|[|@]|\\n')
SENTENCE_END = re.compile(r'[。！？!?]')


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def tokens(s):
    return sorted(TOKEN.findall(s))


def check(entry, quoted):
    """Problems with one translated entry, as strings."""
    src, tgt = entry['source'], entry['target']
    out = []
    if tokens(src) != tokens(tgt):
        out.append(f'tokens {tokens(src)} != {tokens(tgt)}')
    lead = len(src) - len(src.lstrip(' '))
    trail = len(src) - len(src.rstrip(' '))
    if src.strip() and (tgt[:lead] != ' ' * lead or (trail and tgt[-trail:] != ' ' * trail)):
        out.append('leading/trailing spaces differ')
    if quoted and '"' in tgt:
        out.append('ASCII double quote inside a quoted value')
    if entry['text_role'] == 'other':
        # Personal style: a sentence with neither ， nor 、 drops its final 。
        for sent in re.split(r'(?<=[。！？!?])', tgt):
            if sent.endswith('。') and '，' not in sent and '、' not in sent and ',' not in sent:
                out.append(f'final full stop without comma: {sent}')
    return out


# Text role by content (baseline STYLE.md): spoken lines are dialogue, briefings and the
# service record are story, everything else is interface or system text.
ROLE_PATTERNS = [
    ('dialogue', re.compile(r'/Sentences\.|:EndMsgMap:|:XIIIMenuStory:Doc\d+LabText')),
    ('story', re.compile(r':TexteDuBriefing|:XIIIMenuSkill:Doc\d+LabText')),
]


def text_role(sid):
    for role, pat in ROLE_PATTERNS:
        if pat.search(sid):
            return role
    return 'other'


def load_tm():
    tm = {}
    for p in sorted(glob.glob(str(ROOT / 'work' / 'tm' / '*.json'))):
        tm.update(json.loads(Path(p).read_text(encoding='utf-8')))
    return tm


def originals(game):
    """Original .int files: the backup when the game already carries a previous build."""
    system = Path(game) / 'system'
    backup = Path(game) / BACKUP_DIR / 'system'
    files = {}
    for p in glob.glob(str(system / '*.int')):
        name = os.path.basename(p)
        b = backup / name
        files[name] = b if b.exists() else Path(p)
    return files


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--game', required=True)
    ap.add_argument('--font', default=str(ROOT / 'deps' / 'fonts' / 'LXGWMarkerGothic-Regular.ttf'))
    ap.add_argument('--strict', action='store_true', help='fail on any untranslated entry')
    ap.add_argument('--hd', help='folder of a high-resolution texture pack (with Textures/ and System/); '
                    'its textures become the base of the redrawn ones and the rest of it is installed alongside')
    ap.add_argument('--keep-images', action='store_true',
                    help='reuse the redrawn textures already in dist/ instead of redrawing them '
                         '(after a change that touches only text, fonts or subtitles)')
    ap.add_argument('--allow-unknown-input', action='store_true',
                    help='build even when the originals do not match manifests/inputs-steam.json (unsupported)')
    args = ap.parse_args()

    import deps
    deps.fetch()
    import inputs
    bad = inputs.verify(args.game)
    for b in bad:
        print('INPUT', b)
    if bad and not args.allow_unknown_input:
        sys.exit('originals do not match the supported-input manifest; nothing was written')

    tm = load_tm()
    # Per-id targets that win over the memory, for a source text that needs a different
    # translation in one place (the key labels: "Left" is a direction elsewhere).
    opath = LOCALE / 'overrides.json'
    overrides = json.loads(opath.read_text(encoding='utf-8')) if opath.exists() else {}
    tracked = {}
    for p in glob.glob(str(LOCALE / 'strings' / '*.json')):
        tracked.update(json.loads(Path(p).read_text(encoding='utf-8')))

    parsed, catalogs = {}, {}
    problems, missing = [], 0
    for name, path in sorted(originals(args.game).items()):
        if name[:-4].lower() in CANVAS_FILES_EXCLUDED:
            continue
        f = parse(str(path), name)
        parsed[name] = f
        entries = []
        for sp in f.spans:
            e = {'id': sp.id, 'resource': f'system/{name}', 'context': sp.context,
                 'text_role': text_role(sp.id),
                 'source': sp.text, 'source_sha256': sha(sp.text), 'target': None,
                 'disposition': 'untranslated', 'review': 'draft', 'review_source_sha256': None, 'reason': ''}
            if not sp.text.strip():
                e.update(target=sp.text, disposition='keep_source', reason='empty in the source')
            elif sp.id in overrides and overrides[sp.id]['source_sha256'] == e['source_sha256']:
                e.update(target=overrides[sp.id]['target'], disposition='translated')
            elif sp.text in tm:
                # The local translation memory is the working copy and wins.
                tgt = tm[sp.text]
                if tgt == sp.text:
                    e.update(target=tgt, disposition='keep_source', reason='same in Chinese (name, number or code)')
                elif not tgt.strip():
                    e.update(target='', disposition='intentional_empty', reason='no Chinese equivalent (article)')
                else:
                    e.update(target=tgt, disposition='translated')
            elif sp.id in tracked and tracked[sp.id]['source_sha256'] == e['source_sha256']:
                t = tracked[sp.id]
                e.update({k: t[k] for k in ('target', 'disposition', 'review', 'review_source_sha256', 'reason')})
            if e['target'] is None:
                missing += 1
            elif e['disposition'] != 'intentional_empty':
                quoted = '/' in sp.id or f.lines[sp.line][sp.start - 1:sp.start] == '"'
                for pr in check(e, quoted):
                    problems.append(f'{sp.id}: {pr}')
            entries.append(e)
        catalogs[name] = entries

    for pr in problems:
        print('PROBLEM', pr)
    total = sum(len(v) for v in catalogs.values())
    print(f'{total} entries, {missing} untranslated, {len(problems)} problems')
    if problems or (args.strict and missing):
        sys.exit(1)

    # Full catalogs with English, for review and the baseline validator: local only.
    work_cat = ROOT / 'work' / 'catalog'
    work_cat.mkdir(parents=True, exist_ok=True)
    for name, entries in catalogs.items():
        (work_cat / (name[:-4] + '.json')).write_text(json.dumps(
            {'schema_version': 1, 'locale': 'zh-CN', 'source_revision': 'steam-1170760', 'strings': entries},
            ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    # Tracked translations: per id, with the source fingerprint, without the English.
    (LOCALE / 'strings').mkdir(parents=True, exist_ok=True)
    for name, entries in catalogs.items():
        data = {e['id']: {k: e[k] for k in ('source_sha256', 'target', 'disposition', 'review', 'review_source_sha256', 'reason', 'text_role')}
                for e in entries if e['target'] is not None}
        (LOCALE / 'strings' / (name[:-4] + '.json')).write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')

    # Glyphs: every non-ASCII character that will reach the game, plus the plugin menu.
    menu = []
    menu_path = LOCALE / 'menu.tsv'
    if menu_path.exists():
        for line in menu_path.read_text(encoding='utf-8').splitlines():
            if line and not line.startswith('#') and '\t' in line:
                menu.append(line.split('\t', 1))
    savenames = []
    sn_path = LOCALE / 'savenames.tsv'
    if sn_path.exists():
        for line in sn_path.read_text(encoding='utf-8').splitlines():
            if line and not line.startswith('#') and '\t' in line:
                savenames.append(line.split('\t', 1))
    pawnnames = []
    pn_path = LOCALE / 'pawnnames.tsv'
    if pn_path.exists():
        for line in pn_path.read_text(encoding='utf-8').splitlines():
            if line and not line.startswith('#') and '\t' in line:
                pawnnames.append(line.split('\t', 1))
    chars = set()
    for entries in catalogs.values():
        for e in entries:
            text = e['target'] if e['target'] is not None else e['source']
            chars.update(c for c in text if ord(c) >= 0x80 and c != THIN)
    for _, zh in menu + savenames + pawnnames:
        chars.update(c for c in zh if ord(c) >= 0x80 and c != THIN)
    gpath = LOCALE / 'glyphs.json'
    table = GlyphTable.load(gpath) if gpath.exists() else GlyphTable([])
    table = table.extended(chars)
    table.save(gpath)
    print(f'{len(table.chars)} glyphs')

    kept = DIST.parent / (DIST.name + '.textures')
    if args.keep_images:
        if not (DIST / 'TexturesPC').is_dir():
            sys.exit('--keep-images: no redrawn textures in ' + str(DIST / 'TexturesPC'))
        if kept.exists():
            shutil.rmtree(kept)
        (DIST / 'TexturesPC').rename(kept)
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / 'system' / 'plugins' / 'XIIIChinese').mkdir(parents=True)

    for name, f in parsed.items():
        repl = {}
        for e in catalogs[name]:
            text = e['target'] if e['target'] is not None else e['source']
            if text != e['source'] or any(ord(c) >= 0x80 for c in text):
                repl[e['id']] = table.encode(with_breaks(text))
        (DIST / 'system' / name).write_bytes(rebuild(f, repl))

    with open(DIST / 'system' / 'plugins' / 'XIIIChinese' / 'menu.txt', 'w', encoding='utf-8', newline='\n') as m:
        for en, zh in menu:
            m.write(f'{en}\t{with_breaks(zh)}\n')
    with open(DIST / 'system' / 'plugins' / 'XIIIChinese' / 'savenames.txt', 'w', encoding='utf-8', newline='\n') as m:
        for en, zh in savenames:
            m.write(f'{en}\t{with_breaks(zh)}\n')
    with open(DIST / 'system' / 'plugins' / 'XIIIChinese' / 'pawnnames.txt', 'w', encoding='utf-8', newline='\n') as m:
        for en, zh in pawnnames:
            m.write(f'{en}\t{with_breaks(zh)}\n')

    subprocess.check_call([sys.executable, str(ROOT / 'tools' / 'build_font.py'), str(gpath), args.font, str(DIST)])

    if (LOCALE / 'subtitles.json').exists():
        subprocess.check_call([sys.executable, str(ROOT / 'tools' / 'build_subtitles.py'),
                               str(LOCALE / 'subtitles.json'), args.font, str(DIST)])

    plugin = ROOT / 'mongoose' / 'data' / 'system' / 'plugins'
    shutil.copy2(plugin / 'XIIIMongooseFix.asi', DIST / 'system' / 'plugins')
    shutil.copy2(plugin / 'XIIIMongooseFix.ini', DIST / 'system' / 'plugins')
    loader = ROOT / 'deps' / 'mongoose' / 'dinput8.dll'
    shutil.copy2(loader, DIST / 'system')
    # image text: redrawn from the original textures; the backup wins over a patched game folder
    if args.keep_images:
        kept.rename(DIST / 'TexturesPC')
    elif (LOCALE / 'images.json').exists():
        subprocess.check_call([sys.executable, str(ROOT / 'tools' / 'imgpatch.py'),
                               str(Path(args.game) / BACKUP_DIR / 'TexturesPC'),
                               str(Path(args.game) / 'TexturesPC')]
                              + (['--hd', str(Path(args.hd) / 'Textures')] if args.hd else []) + [str(DIST)])
    if args.hd:
        # the rest of the high-resolution pack goes in as it is, under the names and
        # folders this edition of the game reads (TexturesPC, system/PC), so the
        # pack and the redrawn textures never overwrite each other
        hd = Path(args.hd)
        tex = {p.name.lower(): p.name for p in (Path(args.game) / 'TexturesPC').glob('*.utx')}
        for p in sorted((hd / 'Textures').glob('*.utx')):
            name = tex.get(p.name.lower(), p.name)
            out = DIST / 'TexturesPC' / name
            if not out.exists():
                out.parent.mkdir(exist_ok=True)
                shutil.copy2(p, out)
        pcdir = Path(args.game) / 'system' / 'PC'
        pc = {p.name.lower(): p.name for p in pcdir.glob('*.u')}
        for p in sorted((hd / 'System').glob('*.u')):
            out = DIST / 'system' / 'PC' / pc.get(p.name.lower(), p.name)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
    for extra in sorted((ROOT / 'assets' / 'textures').glob('*.utx')) if (ROOT / 'assets' / 'textures').exists() else []:
        (DIST / 'TexturesPC').mkdir(exist_ok=True)
        shutil.copy2(extra, DIST / 'TexturesPC')
    # license notices for what the payload contains or was generated from
    lic = DIST / 'system' / 'plugins' / 'XIIIChinese' / 'licenses'
    lic.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / 'mongoose' / 'LICENSE', lic / 'MIT-XIIIMongooseFix.txt')
    for p in sorted((ROOT / 'deps' / 'fonts').glob('OFL-*.txt')):
        shutil.copy2(p, lic / p.name)

    # payload manifest: what install.py may write, with hashes for verification
    payload = []
    for p in sorted(q for q in DIST.rglob('*') if q.is_file()):
        rel = p.relative_to(DIST).as_posix()
        payload.append({'path': rel, 'size': p.stat().st_size, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()})
    (DIST.parent / 'payload-manifest.json').write_text(json.dumps(
        {'package': 'XIII-Classic-CN', 'inputs': hashlib.sha256(inputs.MANIFEST.read_bytes()).hexdigest(),
         'files': payload}, indent=1) + '\n', encoding='utf-8')
    print('written', DIST)


if __name__ == '__main__':
    main()
