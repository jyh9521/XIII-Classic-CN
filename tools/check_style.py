"""Project adapter for the baseline Chinese sentence-ending check.

The baseline checker (validate_catalog.py, locale_policies/zh_sentence_endings.py) works on
plain display text and asks for review when it sees format syntax such as %s. This adapter
supplies the visible text: every engine token matched by build.TOKEN (printf-style %s/%i/%3.1f,
%name% variables, the | line separator and \\n) is replaced by one neutral CJK placeholder
before the baseline policy runs. Strings that are not sentences at all (single key labels)
are decided by string ID in locales/zh-CN/style_decisions.json, bound to the source hash.

Usage: python tools/check_style.py <baseline root> [catalog dir]
The catalog dir defaults to work/catalog (written by build.py, local only).
Exit status 1 when a violation or an undecided review finding remains.
"""
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from build import TOKEN  # noqa: E402

PLACEHOLDER = '甲'


def visible(text):
    # '|' starts a new line inside the same message box; keep it as a line break, not a sentence end
    return TOKEN.sub(lambda m: '\n' if m.group(0) in ('|', '\\n') else PLACEHOLDER, text)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.path.insert(0, str(Path(sys.argv[1]) / 'tools'))
    from locale_policies.zh_sentence_endings import analyze  # baseline policy, not a copy

    cat_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / 'work' / 'catalog'
    decisions = json.loads((ROOT / 'locales' / 'zh-CN' / 'style_decisions.json').read_text(encoding='utf-8'))
    used, open_items, checked = set(), [], 0
    for path in sorted(glob.glob(str(cat_dir / '*.json'))):
        for e in json.loads(Path(path).read_text(encoding='utf-8'))['strings']:
            if e['text_role'] != 'other' or not e['target']:
                continue
            checked += 1
            findings = analyze(visible(e['target']))
            if not findings:
                continue
            d = decisions.get(e['id'])
            if d and d['source_sha256'] == e['source_sha256'] and d['target'] == e['target']:
                used.add(e['id'])
                continue
            for kind, index, reason in findings:
                open_items.append(f"{e['id']}: {'zh_sentence_ending' if kind == 'violation' else 'zh_style_review'} "
                                  f'at {index + 1}: {reason} | {e["target"]!r}')
    for line in open_items:
        print(line)
    stale = sorted(set(decisions) - used)
    for sid in stale:
        print(f'stale decision (no longer needed or source/target changed): {sid}')
    print(f'{checked} other-role entries checked, {len(open_items)} open findings, '
          f'{len(used)} recorded decisions applied, {len(stale)} stale decisions')
    sys.exit(1 if open_items or stale else 0)


if __name__ == '__main__':
    main()
