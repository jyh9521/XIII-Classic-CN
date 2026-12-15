"""Export every texture of the game as PNG with a local review page, to pick the ones whose text
needs translating.

Output stays in work/ (game content, not tracked):
  work/image-review/png/<package>/<texture>.png    full size, from the original files
  work/image-review/index.html                      thumbnails with checkboxes; the button copies
                                                    the chosen names as a list

Usage: python tools/export_images.py <game dir>
"""
import html
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
from textures import decode, texture_info, textures  # noqa: E402
from upkg import Package  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'work' / 'image-review'
SKIP = {'uwindowfonts', 'xiiifonts', 'xiiivertexshaders'}


def redrawn():
    spec = json.loads((ROOT / 'locales' / 'zh-CN' / 'images.json').read_text(encoding='utf-8'))
    done = set()
    for g in spec['groups']:
        for row in g['tiles']:
            for t in row:
                done.add(f"{g['package']}.{t}".lower())
    return done


def main():
    game = Path(sys.argv[1])
    backup = game / 'XIII-CN-Backup' / 'TexturesPC'
    files = []
    for f in sorted((game / 'TexturesPC').glob('*.utx')):
        files.append(backup / f.name if (backup / f.name).exists() else f)
    files += sorted((game / 'Maps').glob('*.unr'))
    done = redrawn()
    items = []
    for f in files:
        if f.stem.lower() in SKIP:
            continue
        pkg = Package(f)
        for i in textures(pkg):
            try:
                t = texture_info(pkg, i)
                if not t['mips'] or t['mips'][0]['w'] < 64 or t['mips'][0]['h'] < 32:
                    continue
                img = decode(pkg, i)
            except Exception:
                continue
            if img is None:
                continue
            name = pkg.full_name(i + 1)
            folder = OUT / 'png' / f.stem
            folder.mkdir(parents=True, exist_ok=True)
            Image.fromarray(img, 'RGBA').save(folder / f'{name}.png')
            # thumbnail on grey so alpha-only art stays visible
            a = img[:, :, 3:4].astype(np.float32) / 255
            flat = (img[:, :, :3] * a + 96 * (1 - a)).astype(np.uint8)
            th = Image.fromarray(flat, 'RGB')
            th.thumbnail((256, 256))
            tdir = OUT / 'thumb' / f.stem
            tdir.mkdir(parents=True, exist_ok=True)
            th.save(tdir / f'{name}.jpg', quality=85)
            full = f'{f.stem}.{name.split(".", 1)[1] if "." in name else name}'
            items.append(dict(pkg=f.stem, name=name, w=t['mips'][0]['w'], h=t['mips'][0]['h'],
                              done=f'{f.stem}.{name.split(".")[-1]}'.lower() in done or name.lower() in done
                              or f'{f.stem}.{name}'.lower() in done))
        print(f.name, sum(1 for x in items if x['pkg'] == f.stem))
    write_page(items)
    print(len(items), 'textures ->', OUT / 'index.html')


def write_page(items):
    parts = ['''<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><title>图片筛选</title>
<style>body{font:14px sans-serif;background:#222;color:#ddd;margin:16px}
h2{margin:24px 0 8px;position:sticky;top:0;background:#222;padding:6px 0}
.g{display:flex;flex-wrap:wrap;gap:8px}.c{width:200px;background:#333;padding:6px;border-radius:4px}
.c img{max-width:188px;max-height:188px;display:block;margin:auto;cursor:zoom-in}.c label{display:block;font-size:12px;word-break:break-all;margin-top:4px}
.done{outline:2px solid #4a4}.c.sel{outline:3px solid #e93}#bar{position:fixed;right:16px;bottom:16px;background:#444;padding:10px;border-radius:6px}
textarea{width:360px;height:120px}</style>
<p>勾选需要汉化的图片，点右下角按钮复制清单发给我。绿色边框是已经重绘过的。点缩略图看原图</p>
<div id="bar"><span id="n">已选 0</span> <button onclick="copyList()">复制清单</button><br><textarea id="out" readonly></textarea></div>''']
    pkgs = []
    for it in items:
        if it['pkg'] not in pkgs:
            pkgs.append(it['pkg'])
    for p in pkgs:
        group = [it for it in items if it['pkg'] == p]
        parts.append(f'<h2>{html.escape(p)}（{len(group)}）</h2><div class="g">')
        for it in group:
            key = f"{p}/{it['name']}"
            cls = 'c done' if it['done'] else 'c'
            parts.append(f'<div class="{cls}"><a href="png/{html.escape(p)}/{html.escape(it["name"])}.png" target="_blank">'
                         f'<img loading="lazy" src="thumb/{html.escape(p)}/{html.escape(it["name"])}.jpg"></a>'
                         f'<label><input type="checkbox" value="{html.escape(key)}"> {html.escape(it["name"])} '
                         f'{it["w"]}×{it["h"]}{" 已重绘" if it["done"] else ""}</label></div>')
        parts.append('</div>')
    parts.append('''<script>
document.addEventListener('change',e=>{if(e.target.type==='checkbox'){e.target.closest('.c').classList.toggle('sel',e.target.checked);upd()}});
function upd(){const v=[...document.querySelectorAll('input:checked')].map(x=>x.value);document.getElementById('n').textContent='已选 '+v.length;document.getElementById('out').value=v.join('\\n');return v}
function copyList(){const v=upd();navigator.clipboard.writeText(v.join('\\n')).catch(()=>{document.getElementById('out').select()})}
</script></html>''')
    (OUT / 'index.html').write_text('\n'.join(parts), encoding='utf-8')


if __name__ == '__main__':
    main()
