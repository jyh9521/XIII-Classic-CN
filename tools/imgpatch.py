"""Redraw texture text in Chinese and write patched copies of texture packages.

The pixels are never stored in this repository. Each build starts from the
original package, applies the operations listed in locales/zh-CN/images.json
to the decoded texture, encodes it again in the same format and size, and
writes the result over the original bytes of a copy of the package.

Usage: python imgpatch.py <TexturesPC folder> [<TexturesPC folder> ...] <dist folder>
       python imgpatch.py --preview <TexturesPC folder> <out folder> [name filter]
Each package is read from the first folder that has it (give the backup first).

Spec format (images.json):
{
  "fonts": {"marker": "<path relative to repo or absolute>", ...},
  "groups": [
    {"package": "XIIIMenu", "tiles": [["Menu.pause3"]],
     "ops": [ {"op": "fill", "box": [x0, y0, x1, y1], "color": "sample" | "pixel:x,y" | "#rrggbb"},
              {"op": "erase", "box": [...], "delta": 35, "sat": 60, "neutral": 0, "dilate": 1,
               "radius": 6},  # removes ink darker than the paper and fills it from the paper around it
              {"op": "text", "box": [...], "text": "...", "font": "marker", "size": 30,
               "color": "#ffffff", "stroke": 0, "stroke_color": "#000000",
               "align": "center" | "left" | "right", "valign": "middle" | "top",
               "spacing": 4, "angle": 0, "wrap": true, "weight": "Bold"} ]}
  ]
}
"tiles" is a grid of texture names that form one picture; boxes are in the
coordinates of the assembled picture. Operations run in order.
"""
import json
import os
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from upkg import Package  # noqa: E402
import textures  # noqa: E402
import imgstyle  # noqa: E402

SPEC = ROOT / 'locales' / 'zh-CN' / 'images.json'


# ---------------------------------------------------------------- encoders

def _blocks(img):
    h, w = img.shape[:2]
    return img.reshape(h // 4, 4, w // 4, 4, -1).transpose(0, 2, 1, 3, 4).reshape(-1, 16, img.shape[2])


def _to565(c):
    c = np.clip(np.rint(c), 0, 255).astype(np.int32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)


def _from565(v):
    r = (v >> 11) & 31
    g = (v >> 5) & 63
    b = v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float32)


def _colour_part(rgb, opaque_only=True):
    """rgb: N x 16 x 3 float. Returns N x 8 bytes (two 565 colours + indices), 4-colour mode."""
    mean = rgb.mean(1, keepdims=True)
    d = rgb - mean
    cov = np.einsum('nki,nkj->nij', d, d)
    # principal axis by a few power iterations
    axis = np.ones((len(rgb), 3), np.float32)
    for _ in range(8):
        axis = np.einsum('nij,nj->ni', cov, axis)
        axis /= np.linalg.norm(axis, axis=1, keepdims=True) + 1e-9
    proj = np.einsum('nki,ni->nk', d, axis)
    lo = mean[:, 0] + axis * proj.min(1)[:, None]
    hi = mean[:, 0] + axis * proj.max(1)[:, None]
    c0 = _to565(hi)
    c1 = _to565(lo)
    # four-colour mode needs c0 > c1
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    same = c0 == c1
    c0 = np.where(same & (c0 < 0xFFFF), c0 + 1, c0)
    c1 = np.where(same & (c0 == 0xFFFF) & (c1 > 0), c1 - 1, c1)
    p0, p1 = _from565(c0), _from565(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 1)
    dist = ((rgb[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)
    idx = dist.argmin(2).astype(np.uint32)
    bits = np.zeros(len(rgb), np.uint32)
    for i in range(16):
        bits |= idx[:, i] << np.uint32(2 * i)
    out = np.zeros((len(rgb), 8), np.uint8)
    out[:, 0] = c0 & 0xFF
    out[:, 1] = c0 >> 8
    out[:, 2] = c1 & 0xFF
    out[:, 3] = c1 >> 8
    for i in range(4):
        out[:, 4 + i] = (bits >> np.uint32(8 * i)) & 0xFF
    return out


def encode_dxt1(rgba):
    """DXT1 with its one-bit alpha: a block with any see-through pixel is written
    in three-colour mode, where index 3 is transparent black. The game draws
    these (menu and cut-scene lettering) masked, so the alpha must survive."""
    b = _blocks(rgba.astype(np.float32))
    out = _colour_part(b[:, :, :3])
    clear = b[:, :, 3] < 128
    cut = clear.any(1)
    if cut.any():
        out[cut] = _colour_part3(b[cut][:, :, :3], clear[cut])
    return out.tobytes()


def _colour_part3(rgb, clear):
    """Three-colour DXT1 blocks (c0 <= c1): two end colours, their midpoint and
    index 3 for the see-through pixels."""
    n = len(rgb)
    out = np.zeros((n, 8), np.uint8)
    for k in range(n):
        px = rgb[k][~clear[k]]
        if len(px):
            mean = px.mean(0)
            d = px - mean
            if len(px) > 1 and np.abs(d).max() > 0:
                u, s, vt = np.linalg.svd(d, full_matrices=False)
                axis = vt[0]
            else:
                axis = np.array([1.0, 1.0, 1.0]) / np.sqrt(3)
            pr = d @ axis
            lo, hi = mean + axis * pr.min(), mean + axis * pr.max()
        else:
            lo = hi = np.zeros(3)
        c0, c1 = int(_to565(lo)), int(_to565(hi))
        if c0 > c1:
            c0, c1 = c1, c0
        p0, p1 = _from565(np.array(c0)), _from565(np.array(c1))
        pal = np.stack([p0, p1, (p0 + p1) / 2])
        idx = ((rgb[k][:, None, :] - pal[None]) ** 2).sum(-1).argmin(1)
        idx = np.where(clear[k], 3, idx)
        bits = 0
        for i in range(16):
            bits |= int(idx[i]) << (2 * i)
        out[k] = [c0 & 0xFF, c0 >> 8, c1 & 0xFF, c1 >> 8,
                  bits & 0xFF, (bits >> 8) & 0xFF, (bits >> 16) & 0xFF, (bits >> 24) & 0xFF]
    return out


def encode_dxt3(rgba):
    b = _blocks(rgba.astype(np.float32))
    a = np.clip(np.rint(b[:, :, 3] / 17), 0, 15).astype(np.uint8)
    alpha = np.zeros((len(b), 8), np.uint8)
    for i in range(8):
        alpha[:, i] = a[:, 2 * i] | (a[:, 2 * i + 1] << 4)
    return np.concatenate([alpha, _colour_part(b[:, :, :3])], 1).tobytes()


def encode_dxt5(rgba):
    b = _blocks(rgba.astype(np.float32))
    a = b[:, :, 3]
    a0 = a.max(1).astype(np.int32)
    a1 = a.min(1).astype(np.int32)
    a1 = np.where(a0 == a1, np.maximum(a0 - 1, 0), a1)
    a0 = np.where(a0 == a1, a1 + 1, a0)
    lut = np.stack([a0, a1] + [((7 - k) * a0 + k * a1) / 7 for k in range(1, 7)], 1)
    idx = np.abs(a[:, :, None] - lut[:, None, :]).argmin(2).astype(np.uint64)
    bits = np.zeros(len(b), np.uint64)
    for i in range(16):
        bits |= idx[:, i] << np.uint64(3 * i)
    alpha = np.zeros((len(b), 8), np.uint8)
    alpha[:, 0] = a0
    alpha[:, 1] = a1
    for i in range(6):
        alpha[:, 2 + i] = ((bits >> np.uint64(8 * i)) & np.uint64(0xFF)).astype(np.uint8)
    return np.concatenate([alpha, _colour_part(b[:, :, :3])], 1).tobytes()


def _shrink(tile, w, h, masked):
    """A smaller mip level. For masked lettering, colour is averaged over the
    visible pixels only (no dark fringe from the cleared ones) and the mask is
    thresholded again."""
    if not masked:
        return tile.resize((w, h), Image.LANCZOS)
    a = np.asarray(tile).astype(np.float32)
    al = (a[..., 3:] >= 128).astype(np.float32)
    pre = np.concatenate([a[..., :3] * al, al], -1)
    s = np.asarray(Image.fromarray(np.clip(pre[..., :3], 0, 255).astype(np.uint8)).resize((w, h), Image.BOX)).astype(np.float32)
    m = np.asarray(Image.fromarray((al[..., 0] * 255).astype(np.uint8)).resize((w, h), Image.BOX)).astype(np.float32) / 255
    rgb = np.where(m[..., None] > 0, s / np.maximum(m[..., None], 1e-3), 0)
    out = np.concatenate([np.clip(rgb, 0, 255), (m[..., None] >= 0.5) * 255.0], -1)
    out[m < 0.5, :3] = 0
    return Image.fromarray(out.astype(np.uint8), 'RGBA')


def encode(rgba, fmt):
    if fmt == 3:
        return encode_dxt1(rgba)
    if fmt == 7:
        return encode_dxt3(rgba)
    if fmt == 8:
        return encode_dxt5(rgba)
    if fmt == 5:
        return np.ascontiguousarray(rgba[:, :, [2, 1, 0, 3]]).tobytes()
    raise ValueError(f'format {fmt} not supported')


# ---------------------------------------------------------------- drawing

def colour(c):
    c = c.lstrip('#')
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) + ((int(c[6:8], 16),) if len(c) == 8 else (255,))


def sample_colour(img, box):
    """Most common colour on the border of the box (the paper or background)."""
    x0, y0, x1, y1 = box
    a = np.asarray(img)
    edge = np.concatenate([a[y0, x0:x1], a[y1 - 1, x0:x1], a[y0:y1, x0], a[y0:y1, x1 - 1]])
    q = (edge[:, :3] // 8).astype(np.int32)
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    k = np.bincount(keys).argmax()
    sel = edge[keys == k]
    return tuple(int(v) for v in sel[:, :3].mean(0)) + (255,)


def wrap(draw, text, font, width):
    lines = []
    for para in text.split('\n'):
        line = ''
        for ch in para:
            if line and draw.textlength(line + ch, font=font) > width:
                # keep closing punctuation on the same line
                if ch in '，。、；：！？）》」』”’…':
                    line += ch
                    continue
                lines.append(line)
                line = ch
            else:
                line += ch
        lines.append(line)
    return lines


def draw_text(img, op, fonts):
    x0, y0, x1, y1 = op['box']
    size = op.get('size', 16)
    font = ImageFont.truetype(fonts[op.get('font', 'marker')], size)
    if op.get('weight'):
        font.set_variation_by_name(op['weight'])
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    lines = wrap(d, op['text'], font, x1 - x0) if op.get('wrap', True) else op['text'].split('\n')
    spacing = op.get('spacing', max(1, size // 5))
    asc, desc = font.getmetrics()
    lh = asc + desc + spacing
    total = lh * len(lines) - spacing
    va = op.get('valign', 'middle')
    y = y0 if va == 'top' else (y1 - total if va == 'bottom' else y0 + (y1 - y0 - total) // 2)
    stroke = op.get('stroke', 0)
    for line in lines:
        w = d.textlength(line, font=font)
        al = op.get('align', 'center')
        x = x0 if al == 'left' else (x1 - w if al == 'right' else x0 + (x1 - x0 - w) / 2)
        d.text((x, y), line, font=font, fill=colour(op.get('color', '#000000')),
               stroke_width=stroke, stroke_fill=colour(op.get('stroke_color', '#000000')))
        y += lh
    angle = op.get('angle', 0)
    if angle:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        layer = layer.rotate(angle, resample=Image.BICUBIC, center=(cx, cy))
    img.alpha_composite(layer)


def _blur(a, r):
    """Box blur of a 2-D float array with radius r (separable, edge-clamped)."""
    k = 2 * r + 1
    for axis in (0, 1):
        pad = [(r, r) if i == axis else (0, 0) for i in range(a.ndim)]
        p = np.pad(a, pad, mode='edge')
        c = np.cumsum(p, axis=axis, dtype=np.float64)
        c = np.concatenate([np.zeros_like(np.take(c, [0], axis=axis)), c], axis=axis)
        a = (np.take(c, range(k, c.shape[axis]), axis=axis) - np.take(c, range(0, c.shape[axis] - k), axis=axis)) / k
    return a


def erase(img, op):
    """Remove ink (pixels darker or more saturated than the paper) inside a box and fill
    from the surrounding paper, keeping its tone and stains."""
    x0, y0, x1, y1 = op['box']
    a = np.asarray(img).astype(np.float32)
    reg = a[y0:y1, x0:x1, :3]
    lum = reg @ np.array([0.299, 0.587, 0.114], np.float32)
    sat = reg.max(2) - reg.min(2)
    paper = np.median(lum)
    mask = lum < paper - op.get('delta', 35)
    if op.get('neutral'):
        mask &= sat < op.get('neutral')  # leave coloured marks such as stamps or blood
    else:
        mask |= sat > np.median(sat) + op.get('sat', 60)
    d = op.get('dilate', 1)
    if d:
        m = _blur(mask.astype(np.float32), d) > 0.01
        mask = m
    keep = (~mask).astype(np.float32)
    r = op.get('radius', 6)
    num = np.stack([_blur(reg[:, :, i] * keep, r) for i in range(3)], -1)
    den = _blur(keep, r)[:, :, None]
    fill = np.where(den > 0.05, num / np.maximum(den, 1e-6), paper)
    # second pass for holes wider than the radius
    hole = den[:, :, 0] <= 0.05
    if hole.any():
        num2 = np.stack([_blur(reg[:, :, i] * keep, r * 4) for i in range(3)], -1)
        den2 = _blur(keep, r * 4)[:, :, None]
        fill = np.where(hole[:, :, None], num2 / np.maximum(den2, 1e-6), fill)
    out = np.where(mask[:, :, None], fill, reg)
    a[y0:y1, x0:x1, :3] = out
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA'))


def apply_ops(img, ops, fonts):
    store = {}
    rng = np.random.default_rng(7)
    imgstyle.TEXT_DRAWN.clear()
    try:
        _apply_ops(img, ops, fonts, store, rng)
    finally:
        # the new lettering must come out whole: nothing drawn later may cover it
        fin = np.asarray(img).astype(np.int16)
        for text, m, px in imgstyle.TEXT_DRAWN:
            changed = (np.abs(fin[m] - px).max(1) > 40).mean()
            if changed > 0.03:
                imgstyle.GLYPH_LOSS.append((text, round(float(changed), 3), 'painted over by a later step'))


DRAW_OPS = ('ctext', 'text', 'fill', 'frame')
# drawn again at the larger size; everything else (fill included) is a removal
HD_DRAW = ('ctext', 'text', 'frame', 'fill')


def _sc(v, s):
    if isinstance(v, list):
        return [_sc(x, s) for x in v]
    return v * s if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def scale_op(op, s):
    """The same drawing step for a picture s times larger: every length in
    pixels grows by s; ratios, colours and seeds stay."""
    o = json.loads(json.dumps(op))
    # "hd_<key>" replaces <key> for the larger picture (still in original-size
    # coordinates), where its artist laid a sign out differently
    for k in [k for k in o if k.startswith('hd_')]:
        o[k[3:]] = o.pop(k)
    for k in ('color', 'bg'):
        v = o.get(k)
        if isinstance(v, str) and v.startswith('pixel:'):
            px, py = (float(q) for q in v[6:].split(','))
            o[k] = f'pixel:{min(int(px * s + s / 2), 10**6)},{int(py * s + s / 2)}'
    if s == 1:
        return o
    for k in ('box', 'quad', 'center', 'size', 'bold', 'stencil', 'blur', 'spacing', 'stroke', 'radius', 'width'):
        if k in o:
            o[k] = _sc(o[k], s)
    if 'pad' in o:
        o['pad'] = _sc(o['pad'], s)
    if o['op'] == 'text' and 'size' in o:
        o['size'] = int(round(o['size']))
    if not o.get('hand'):
        for k in ('tracking', 'line_gap'):
            if k in o:
                o[k] = _sc(o[k], s)
        if 'jitter' in o:
            j = o['jitter']
            o['jitter'] = [j[0] * s, j[1] * s] + j[2:]
    if isinstance(o.get('outline'), dict):
        o['outline']['width'] *= s
    if isinstance(o.get('glow'), dict):
        o['glow']['radius'] = o['glow'].get('radius', 3) * s
    if isinstance(o.get('shadow'), dict):
        sh = o['shadow']
        sh['dx'] = int(round(sh.get('dx', 1) * s))
        sh['dy'] = int(round(sh.get('dy', 1) * s))
        sh['blur'] = sh.get('blur', 0) * s
    if isinstance(o.get('cracks'), dict):
        o['cracks']['width'] = o['cracks'].get('width', 0.9) * s
    if isinstance(o.get('arc'), dict):
        for k in ('cx', 'cy', 'r'):
            o['arc'][k] *= s
    if o['op'] == 'frame':
        o.setdefault('width', 2 * s)
        o.setdefault('radius', 3 * s)
    return o


def _removal_masks(lo, ops, fonts, s, size):
    lo = lo.copy()
    store = {}
    rng = np.random.default_rng(7)
    out = []
    saved = list(imgstyle.TEXT_DRAWN), list(imgstyle.GLYPH_LOSS)
    for op in ops:
        before = np.asarray(lo).astype(np.int16)
        _apply_one(lo, op, fonts, store, rng)
        if op['op'] in HD_DRAW:
            continue
        d = np.abs(np.asarray(lo).astype(np.int16) - before).max(2) > 0
        d = np.asarray(Image.fromarray((d * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * op.get('hd_grow', 1) + 1)))
        out.append(np.asarray(Image.fromarray(d).resize(size, Image.NEAREST)) > 0)
    imgstyle.TEXT_DRAWN[:], imgstyle.GLYPH_LOSS[:] = saved
    return out


def _foreign(h, hole, avoid, win, s, tol, rows=False, scratch=True):
    """Pixels near a hole that are not the plate it sits on: a frame, bolt, stripe or
    picture part, whose colour none of the plate's own colours around the hole is
    close to. The fill never copies those onto the plate."""
    x0, y0, x1, y1 = win
    hb = hole[y0:y1, x0:x1]
    r = max(2, int(round(s)))
    # a band a little off the hole: right at its edge sit the old letters' soft halo
    hm = Image.fromarray((hb * 255).astype(np.uint8))
    ring = (np.asarray(hm.filter(ImageFilter.MaxFilter(6 * r + 1))) > 0) & ~(np.asarray(hm.filter(ImageFilter.MaxFilter(2 * r + 1))) > 0) & ~avoid[y0:y1, x0:x1] & (h[y0:y1, x0:x1, 3] >= 128)
    if rows:
        # a band: its colours are those beside the hole along it, not above or below
        ring &= hb.any(1)[:, None]
    out = np.zeros(hole.shape, bool)
    if ring.sum() < 20:
        return out
    # smoothed, so the plate's own grain is not taken for something else
    rgb = np.asarray(Image.fromarray(np.clip(h[y0:y1, x0:x1, :3], 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(max(1, r // 2)))).astype(np.float32)
    rc = rgb[ring]
    q = (rc // 24).astype(np.int32)
    key = q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]
    u, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    cent = [rc[inv == k].mean(0) for k in range(len(u)) if cnt[k] >= 0.25 * len(rc)]
    if not cent:
        cent = [np.median(rc, 0)]
    dist = np.min([np.abs(rgb - c).mean(2) for c in cent], 0)
    # nor a scratch, speck or edge much stronger than the plate's own grain: copied
    # into the hole it is drawn out into a streak
    raw = h[y0:y1, x0:x1, :3]
    soft = np.asarray(Image.fromarray(np.clip(raw, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5 * s))).astype(np.float32)
    res = np.abs(raw - soft).mean(2)
    lim = max(9.0, 6 * float(np.percentile(res[ring], 50)))
    res = np.asarray(Image.fromarray(((res > lim) * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    out[y0:y1, x0:x1] = (dist > tol) | (res if scratch else False)
    return out


HD_KEPT = []


LAMA_PY = Path(os.environ.get('LAMA_PYTHON', ROOT.parent / 'lamaenv' / 'Scripts' / 'python.exe'))


def _lama_ok():
    return LAMA_PY.exists() and (ROOT / 'work' / 'models' / 'lama_fp32.onnx').exists()


def _lama_window(hole, size, op, s):
    """A square around the hole with room for the network to see the surface."""
    ys, xs = np.nonzero(hole)
    cx, cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
    side = max(np.ptp(xs), np.ptp(ys)) * op.get('hd_lama_ctx', 1.8) + 32 * s
    # square where the picture allows, else as much of it as there is
    sw, sh = int(min(side, size[0])), int(min(side, size[1]))
    x0 = int(min(max(0, cx - sw / 2), size[0] - sw))
    y0 = int(min(max(0, cy - sh / 2), size[1] - sh))
    return x0, y0, x0 + sw, y0 + sh


def _lama(img, mask):
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        np.savez(Path(td) / 'in.npz', img=img, mask=mask)
        subprocess.run([str(LAMA_PY), str(ROOT / 'tools' / 'lama_fill.py'), str(Path(td) / 'in.npz'), str(Path(td) / 'out.npy')], check=True)
        return np.load(Path(td) / 'out.npy')


def apply_ops_hd(lo, hi, ops, fonts):
    """Run the steps on the original-size picture lo (as always, with all its
    checks) and carry them to the larger picture hi: lettering is drawn again
    at the larger size, and what a removal step changed in lo is scaled up and
    laid into hi, so the old lettering goes from both."""
    s = hi.width / lo.width
    # what each removal step will clear, known ahead: a later hole is still old
    # lettering, so the larger picture's fill never copies from it
    holes = _removal_masks(lo, ops, fonts, s, hi.size)
    store = {}
    rng = np.random.default_rng(7)
    imgstyle.TEXT_DRAWN.clear()
    drawn_hi = []
    k_rm = 0
    try:
        for op in ops:
            if op['op'] in HD_DRAW:
                imgstyle.LAST_HAND.clear()
                _apply_one(lo, op, fonts, store, rng)
                n = len(imgstyle.TEXT_DRAWN)
                hop = scale_op(op, s)
                if op.get('hand') and imgstyle.LAST_HAND and 'hd_hand' not in op:
                    # the same pen as the checked small drawing (thinned for small
                    # lettering), so the larger one reads and looks the same
                    pen = dict(imgstyle.LAST_HAND)
                    if '_distress' in pen:
                        hop['distress'] = pen.pop('_distress')
                    hop['hand'] = dict(hop['hand'], **pen)
                if op.get('hand') and s > 1 and 'hd_hand' not in op:
                    # at the larger size a dense character shows its fused strokes
                    # that the small one hid in its pixels: let the pen thin
                    # further where the gaps between strokes are narrow
                    hh = hop['hand']
                    hh['min_frac'] = min(hh.get('min_frac', 0.7), 0.5)
                    hh['gap_fill'] = min(hh.get('gap_fill', 0.95), 0.9)
                _apply_one(hi, hop, fonts, store, rng)
                drawn_hi += imgstyle.TEXT_DRAWN[n:]
                del imgstyle.TEXT_DRAWN[n:]
            else:
                before = np.asarray(lo).astype(np.int16)
                _apply_one(lo, op, fonts, store, rng)
                after = np.asarray(lo)
                d = (np.abs(after.astype(np.int16) - before).max(2) > 0)
                if op.get('alpha') and op.get('box') and op['op'] in ('inpaint', 'erase'):
                    # a cut-out decal: what the erase leaves see-through must be
                    # see-through in the larger picture too, also where its own
                    # lettering reached past the small one's
                    x0, y0, x1, y1 = op['box']
                    inb = np.zeros(d.shape, bool)
                    inb[y0:y1, x0:x1] = True
                    d |= inb & (after[..., 3] < 128)
                    alpha_box = (x0, y0, x1, y1)
                else:
                    alpha_box = None
                k_rm += 1
                if d.any():
                    # one original pixel more all round: the larger picture's
                    # lettering has softer, wider edges than the small one's mask
                    d = np.asarray(Image.fromarray((d * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * op.get('hd_grow', 1) + 1))) > 0
                    if s > 1 and op['op'] in ('inpaint', 'fill', 'erase') and not op.get('alpha') and not op.get('hd_upscale'):
                        # rebuild the plate at the larger size from its own clean
                        # surroundings, patch by patch, so its grain and lines stay
                        # sharp instead of a blurred copy of the small picture
                        hole = np.asarray(Image.fromarray((d * 255).astype(np.uint8)).resize(hi.size, Image.NEAREST)) > 0
                        h = np.asarray(hi).astype(np.float32).copy()
                        hole &= h[..., 3] >= 128
                        if op.get('hd_whiteink') and hole.any():
                            # white print over painted art (blond hair, a face):
                            # only the bright colourless strokes, the art stays
                            mg, ms = op['hd_whiteink']
                            # all of the box: the small picture's mask may have
                            # missed letters the larger one shows plainly
                            x0, y0, x1, y1 = (int(round(v * s)) for v in op['box'])
                            hole[y0:y1, x0:x1] = h[y0:y1, x0:x1, 3] >= 128
                            gg = h[..., :3].mean(2)
                            ss = h[..., :3].max(2) - h[..., :3].min(2)
                            wt = hole & (gg > mg) & (ss < ms)
                            grow = lambda m, r: np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * int(round(r * s)) + 1))) > 0
                            zones = []
                            for zz in op.get('hd_whiteink_zones', []):
                                # over pale art (hair) only the plainly white strokes,
                                # and (optional last value) a narrower margin round
                                # them so thin strands next to the letters stay
                                zx0, zy0, zx1, zy1 = (int(round(v * s)) for v in zz[:4])
                                z = np.zeros(wt.shape, bool)
                                z[zy0:zy1, zx0:zx1] = True
                                wt = np.where(z, hole & (gg > zz[4]) & (ss < zz[5]), wt)
                                zones.append((z, zz[6] if len(zz) > 6 else None))
                            wraw = wt
                            wt = grow(wraw, op.get('hd_wgrow', 1))
                            for z, r in zones:
                                if r is not None:
                                    wt = np.where(z, grow(wraw, r) & z, wt)
                            HD_KEPT.append(hole & ~wt)
                            hole &= wt
                        if op.get('hd_redink') and hole.any():
                            # red lettering on a yellow or cream cloth: only the red
                            # strokes as the larger picture has them, so the folds
                            # around them stay the picture's own
                            red = hole & ((h[..., 0] - h[..., 1]) > op['hd_redink'])
                            red = np.asarray(Image.fromarray((red * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * int(round(s)) + 1))) > 0
                            HD_KEPT.append(hole & ~red)
                            hole &= red
                        if op.get('hd_ink') and hole.any():
                            # only the old letters as the larger picture has them
                            # (darker than the surface they sit on by this much),
                            # not the whole area the small fill repainted
                            g = h[..., :3].mean(2)
                            if op.get('poly'):
                                # inside the band only, clear of its own edge line
                                pm = Image.new('L', hi.size, 0)
                                ImageDraw.Draw(pm).polygon([(x * s, y * s) for x, y in op['poly']], fill=255)
                                pm = np.asarray(pm.filter(ImageFilter.MinFilter(2 * int(round(op.get('hd_inset', 1.5) * s)) + 1))) > 0
                                hole &= pm
                            # negative: the old letters are the lighter ones
                            # against the surface right around each stroke: a light
                            # opening (or dark closing) wider than the strokes takes
                            # them away and leaves what lies under them
                            k = 2 * int(round(op.get('hd_stroke', 2.5) * s)) + 1
                            gi = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8))
                            if op['hd_ink'] > 0:
                                bgg = np.asarray(gi.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))).astype(np.float32)
                                ink = hole & (g < bgg - op['hd_ink'])
                            else:
                                bgg = np.asarray(gi.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))).astype(np.float32)
                                ink = hole & (g > bgg - op['hd_ink'])
                            if op.get('hd_max_sat') is not None:
                                # white print over coloured art (blond hair under
                                # white letters): only the colourless pixels
                                sat = h[..., :3].max(2) - h[..., :3].min(2)
                                ink &= sat < op['hd_max_sat']
                            # letters are compact; a long thin part is the band's own
                            # edge line or a fold, which stays
                            lab, n = imgstyle._label8(ink)
                            for k in range(1, n + 1):
                                yy, xx = np.nonzero(lab == k)
                                if max(np.ptp(yy), np.ptp(xx)) > op.get('hd_letter', 16) * s and len(yy) < 2.5 * s * max(np.ptp(yy), np.ptp(xx)):
                                    ink[yy, xx] = False
                            ink = np.asarray(Image.fromarray((ink * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * int(round(s)) + 1))) > 0
                            # what the larger picture keeps on purpose (art between
                            # the strokes) is not left-over lettering
                            HD_KEPT.append(hole & ~ink)
                            hole &= ink
                        later = np.zeros(hole.shape, bool)
                        for m in holes[k_rm:]:
                            later |= m
                        drawn = np.zeros(hole.shape, bool)
                        for _, m, _ in drawn_hi:
                            drawn |= m
                        avoid = later | np.asarray(Image.fromarray((drawn * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))) > 0
                        ys, xs = np.nonzero(hole)
                        if len(ys):
                            mg = int(max(24, 8 * s))
                            win = (max(0, xs.min() - mg), max(0, ys.min() - mg), min(hi.width, xs.max() + 1 + mg), min(hi.height, ys.max() + 1 + mg))
                            if op.get('hd_src'):
                                # the plate's own extent: nothing outside it is copied
                                sx0, sy0, sx1, sy1 = [int(round(v * s)) for v in op['hd_src']]
                                win = (max(win[0], sx0), max(win[1], sy0), min(win[2], sx1), min(win[3], sy1))
                            avoid |= _foreign(h, hole, avoid, win, s, op.get('hd_tol', 24), bool(op.get('hd_rows')), op.get('hd_scratch', True))
                            if op.get('hd_method') == 'lama' and _lama_ok():
                                # a painted surface with folds or hair under the
                                # letters: a trained inpainting network draws what
                                # lay under them from the whole picture around
                                X0, Y0, X1, Y1 = _lama_window(hole, hi.size, op, s)
                                if op.get('hd_src'):
                                    # the plate's own extent: the network sees nothing past it
                                    sx0, sy0, sx1, sy1 = [int(round(v * s)) for v in op['hd_src']]
                                    X0, Y0, X1, Y1 = max(X0, sx0), max(Y0, sy0), min(X1, sx1), min(Y1, sy1)
                                sub = h[Y0:Y1, X0:X1, :3]
                                hb_ = hole[Y0:Y1, X0:X1]
                                if op.get('hd_lama_grow'):
                                    hb_ = np.asarray(Image.fromarray((hb_ * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * int(op['hd_lama_grow']) + 1))) > 0
                                    hb_ &= h[Y0:Y1, X0:X1, 3] >= 128
                                    hole[Y0:Y1, X0:X1] |= hb_
                                sub[hb_] = _lama(sub, hb_)[hb_]
                                ok = True
                            elif op.get('hd_method') == 'smooth':
                                # a shaded surface with no grain to copy (a curved
                                # ribbon): spread its own larger-size shading over
                                # the letters only, its edges stay as they are
                                X0, Y0, X1, Y1 = win
                                keep = ~hole & ~later & (h[..., 3] >= 128)
                                if op.get('hd_keep_clean'):
                                    keep &= ~avoid
                                keep = keep[Y0:Y1, X0:X1].astype(np.float32)
                                pp = imgstyle._pullpush(h[Y0:Y1, X0:X1, :3], keep)
                                sub = h[Y0:Y1, X0:X1, :3]
                                hb_ = hole[Y0:Y1, X0:X1]
                                sub[hb_] = pp[hb_]
                                ok = True
                            else:
                              ok = imgstyle._patchfill(h, hole, avoid & ~hole, win, np.random.default_rng(11),
                                                     half=int(op.get('hd_half', max(3, round(s)))), near=0.004 / s / s, stride=2,
                                                     near_y=(op['hd_rows'] / s / s) if op.get('hd_rows') else None,
                                                     near_x=(op['hd_cols'] / s / s) if op.get('hd_cols') else None)
                            if ok:
                                # the rebuilt plate must agree with the checked small
                                # one; where the patches brought in something else
                                # (a picture part next to the plate) keep the scaled copy
                                hs = np.asarray(Image.fromarray(np.clip(h, 0, 255).astype(np.uint8), 'RGBA').resize(lo.size, Image.BOX)).astype(np.float32)
                                dd = d & (after[..., 3] >= 128)
                                e1 = np.abs(hs[..., :3] - after[..., :3].astype(np.float32)).mean(2)
                                # the small picture's own fill may be off too (a flat
                                # median lighter than the plate): what matches the
                                # clean surroundings, spread smoothly into the hole,
                                # is just as right; far off the checked fill is wrong
                                # whatever the surroundings say (a bolt or frame piece
                                # copied onto the plate)
                                bg = imgstyle._pullpush(before[..., :3].astype(np.float32), (~d & (before[..., 3] >= 128)).astype(np.float32))
                                e2 = np.abs(hs[..., :3] - bg).mean(2)
                                bl = lambda e: np.asarray(Image.fromarray(np.clip(e, 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1))).astype(np.float32)
                                b1, b2 = bl(e1), bl(e2)
                                bad = dd & (((b1 > 28) & (b2 > 28)) | (b1 > 55))
                                if dd.any() and (bad.sum() <= op.get('hd_accept', 0.25) * dd.sum() or op.get('hd_ink') or op.get('hd_trust') or os.environ.get('HD_FORCE_PF')):
                                    hi.paste(Image.fromarray(np.clip(h, 0, 255).astype(np.uint8), 'RGBA'))
                                    # the few wrong patches: the checked small fill there
                                    if op.get('hd_ink') or op.get('hd_trust'):
                                        # the small fill repainted more than the
                                        # letters; the larger picture keeps the rest
                                        bad = np.zeros_like(bad)
                                    d = (d & (after[..., 3] < 128)) | (np.asarray(Image.fromarray((bad * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0)
                                    # and of the checked fill and the smooth surroundings,
                                    # the one nearer what the patches gave
                                    fix = after.copy()
                                    use_bg = np.abs(bg - hs[..., :3]).mean(2) < e1
                                    fix[..., :3][use_bg] = np.clip(bg[use_bg], 0, 255).astype(np.uint8)
                                    after = fix
                                    if bad.any():
                                        PF_FALLBACK.append((op.get('box'), -int(bad.sum()), int(dd.sum())))
                                else:
                                    PF_FALLBACK.append((op.get('box'), int(bad.sum()), int(dd.sum())))
                if d.any():
                    w = Image.fromarray((d * 255).astype(np.uint8)).resize(hi.size, Image.NEAREST)
                    w = w.filter(ImageFilter.GaussianBlur(max(0.5, s / 2)))
                    w = np.clip(np.asarray(w).astype(np.float32) / 255 * 2, 0, 1)[..., None]
                    if alpha_box:
                        # no soft spill onto a decal's border outside the erase
                        x0, y0, x1, y1 = (int(round(v * s)) for v in alpha_box)
                        cut = np.zeros(w.shape, np.float32)
                        cut[y0:y1, x0:x1] = 1
                        w = w * cut
                    up = np.asarray(Image.fromarray(after, 'RGBA').resize(hi.size, Image.LANCZOS)).astype(np.float32)
                    h = np.asarray(hi).astype(np.float32)
                    res = np.clip(h * (1 - w) + up * w, 0, 255).astype(np.uint8)
                    if alpha_box:
                        # what the erase left see-through is wholly see-through: a soft
                        # edge would leave a faint ghost of the box on the wall
                        x0, y0, x1, y1 = (int(round(v * s)) for v in alpha_box)
                        clear = np.asarray(Image.fromarray(((after[..., 3] < 128) * 255).astype(np.uint8)).resize(hi.size, Image.NEAREST)) > 0
                        inb = np.zeros(clear.shape, bool)
                        inb[y0:y1, x0:x1] = True
                        res[clear & inb, 3] = 0
                    hi.paste(Image.fromarray(res, 'RGBA'))
            if op.get('covers_text'):
                now = np.asarray(lo).astype(np.int16)
                imgstyle.TEXT_DRAWN[:] = [(t_, m, now[m]) for t_, m, _ in imgstyle.TEXT_DRAWN]
                now = np.asarray(hi).astype(np.int16)
                drawn_hi[:] = [(t_, m, now[m]) for t_, m, _ in drawn_hi]
        ink = np.zeros((lo.height, lo.width), bool)
        for _, m, _ in imgstyle.TEXT_DRAWN:
            ink |= m
        hink = np.zeros((hi.height, hi.width), np.uint8)
        for _, m, _ in drawn_hi:
            hink[m] = 255
        ink |= np.asarray(Image.fromarray(hink).resize(lo.size, Image.BOX)) > 0
        return ink
    finally:
        for img, drawn in ((lo, imgstyle.TEXT_DRAWN), (hi, drawn_hi)):
            fin = np.asarray(img).astype(np.int16)
            for text, m, px in drawn:
                changed = (np.abs(fin[m] - px).max(1) > 40).mean()
                if changed > 0.03:
                    imgstyle.GLYPH_LOSS.append((text, round(float(changed), 3), 'painted over by a later step'))


def _apply_ops(img, ops, fonts, store, rng):
    for op in ops:
        if op.get('covers_text'):
            # a stamp meant to lie over the lettering, as in the original
            _apply_one(img, op, fonts, store, rng)
            now = np.asarray(img).astype(np.int16)
            imgstyle.TEXT_DRAWN[:] = [(t, m, now[m]) for t, m, _ in imgstyle.TEXT_DRAWN]
            continue
        _apply_one(img, op, fonts, store, rng)


def _lama_inpaint(img, op):
    """Original-size inpaint by the network: the lettering mask as the other inpaint steps make
    it, limited to the polygon when one is given, filled from the whole picture around."""
    # mask_ref: the lettering as it shows on another copy of the picture (a grey one)
    mimg = imgstyle.REF_LOADER(op['mask_ref']).convert(img.mode) if op.get('mask_ref') else img
    m, _ = imgstyle.ink_mask(mimg, op['box'], op.get('bg'), op.get('tol', 40), op.get('dilate', 1), op.get('by'), op.get('ink'))
    x0, y0, x1, y1 = op['box']
    hole = np.zeros((img.height, img.width), bool)
    hole[y0:y1, x0:x1] = m
    if op.get('poly'):
        pm = Image.new('L', img.size, 0)
        ImageDraw.Draw(pm).polygon([tuple(v) for v in op['poly']], fill=255)
        hole &= np.asarray(pm) > 0
    if not hole.any():
        return
    a = np.asarray(img).astype(np.float32).copy()
    X0, Y0, X1, Y1 = _lama_window(hole, img.size, op, 1)
    sub = a[Y0:Y1, X0:X1, :3]
    hb = hole[Y0:Y1, X0:X1]
    sub[hb] = _lama(sub, hb)[hb]
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA'))


def _apply_one(img, op, fonts, store, rng):
    for op in [op]:
        if op['op'] == 'inpaint' and op.get('method') == 'lama' and _lama_ok():
            _lama_inpaint(img, op)
            continue
        if imgstyle.run(img, op, fonts, store, rng):
            continue
        if op['op'] == 'fill':
            box = op['box']
            spec = op.get('color', 'sample')
            if spec == 'sample':
                c = sample_colour(img, box)
            elif spec.startswith('pixel:'):
                px, py = (int(v) for v in spec[6:].split(','))
                c = img.getpixel((px, py))
            else:
                c = colour(spec)
            ImageDraw.Draw(img).rectangle([box[0], box[1], box[2] - 1, box[3] - 1], fill=c)
        elif op['op'] == 'text':
            draw_text(img, op, fonts)
        elif op['op'] == 'erase':
            erase(img, op)
        else:
            raise ValueError(op['op'])


# ---------------------------------------------------------------- packages

def find_package(dirs, name):
    for d in dirs:
        p = Path(d) / f'{name}.utx'
        if p.exists():
            return p
    raise FileNotFoundError(name)


HD_REPORT = []
PF_FALLBACK = []
HD_FAIL = []


def hd_package(hd_dir, name):
    if not hd_dir:
        return None
    for p in Path(hd_dir).glob('*.utx'):
        if p.name.lower() == f'{name}.utx'.lower():
            return p
    return None


def patch(orig_dirs, dist, hd_dir=None):
    spec = json.loads(SPEC.read_text(encoding='utf-8'))
    fonts = {k: str((ROOT / v) if not Path(v).is_absolute() else v) for k, v in spec['fonts'].items()}
    by_pkg = {}
    for g in spec['groups']:
        by_pkg.setdefault(g['package'], []).append(g)
    out_dir = Path(dist) / 'TexturesPC'
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    losses = []
    only = [q for q in os.environ.get('IMGPATCH_ONLY', '').split(',') if q]
    # IMGPATCH_TEX=Package/Texture,...: redraw only these groups and keep every
    # other texture as it already is in the written package
    only_tex = [q for q in os.environ.get('IMGPATCH_TEX', '').split(',') if q]
    for pname, groups in sorted(by_pkg.items()):
        if only and pname not in only:
            continue
        if only_tex:
            groups = [g for g in groups if f"{pname}/{g['tiles'][0][0]}" in only_tex]
            if not groups:
                continue
        src = find_package(orig_dirs, pname)
        lo_pkg = Package(str(src))
        lo_index = {lo_pkg.full_name(i + 1): i for i in textures.textures(lo_pkg)}
        hd = hd_package(hd_dir, pname)
        # the high-resolution package, when there is one, is the base that is written
        pkg = Package(str(hd)) if hd else lo_pkg
        data = bytearray(pkg.data)
        if only_tex:
            prev = out_dir / f'{pname}.utx'
            if not prev.exists() or prev.stat().st_size != len(pkg.data):
                raise SystemExit(f'{pname}.utx: no earlier written package to update; redraw the whole package')
            data = bytearray(prev.read_bytes())
        index = {pkg.full_name(i + 1): i for i in textures.textures(pkg)}
        expected = {}
        for g in groups:
            tiles = g['tiles']
            infos = [[textures.texture_info(pkg, index[n]) for n in row] for row in tiles]
            lo_infos = [[textures.texture_info(lo_pkg, lo_index[n]) for n in row] for row in tiles]
            ltw = [lo_infos[0][c]['mips'][0]['w'] for c in range(len(tiles[0]))]
            lth = [lo_infos[r][0]['mips'][0]['h'] for r in range(len(tiles))]
            tw = [infos[0][c]['mips'][0]['w'] for c in range(len(tiles[0]))]
            th = [infos[r][0]['mips'][0]['h'] for r in range(len(tiles))]
            canvas = Image.new('RGBA', (sum(tw), sum(th)))
            y = 0
            for r, row in enumerate(tiles):
                x = 0
                for c, n in enumerate(row):
                    a = textures.decode(pkg, index[n])
                    canvas.paste(Image.fromarray(a, 'RGBA'), (x, y))
                    x += tw[c]
                y += th[r]
            imgstyle.REF_LOADER = lambda n: Image.fromarray(textures.decode(lo_pkg, lo_index[n]), 'RGBA')
            imgstyle.GLYPH_LOSS.clear()
            if pkg is lo_pkg:
                apply_ops(canvas, g['ops'], fonts)
            else:
                s = canvas.width / sum(ltw)
                if any(abs(tw[c] / ltw[c] - s) > 1e-6 for c in range(len(tw))) or any(abs(th[r] / lth[r] - s) > 1e-6 for r in range(len(th))):
                    raise SystemExit(f'{pname}/{tiles[0][0]}: high-resolution tiles are not one uniform scale of the originals')
                lo = Image.new('RGBA', (sum(ltw), sum(lth)))
                y = 0
                for r, row in enumerate(tiles):
                    x = 0
                    for c, n in enumerate(row):
                        lo.paste(Image.fromarray(textures.decode(lo_pkg, lo_index[n]), 'RGBA'), (x, y))
                        x += ltw[c]
                    y += lth[r]
                lo0 = np.asarray(lo).astype(np.int16)
                hi0 = np.asarray(canvas.resize(lo.size, Image.BOX)).astype(np.int16)
                HD_KEPT.clear()
                ink = apply_ops_hd(lo, canvas, g['ops'], fonts)
                kept = np.zeros((lo.height, lo.width), bool)
                for m in HD_KEPT:
                    kept |= np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize(lo.size, Image.BOX)) > 127
                # the new lettering itself is drawn at each size on its own and may differ
                # by a pixel; only what lies away from it counts
                near_ink = np.asarray(Image.fromarray((ink * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
                # left-over check: where the original-size redraw changed the picture,
                # the larger one must have changed too. A spot the redraw cleared but
                # the larger picture still shows as it was is old lettering that its
                # artist placed differently
                small = np.asarray(canvas.resize(lo.size, Image.BOX)).astype(np.int16)
                ref = np.asarray(lo).astype(np.int16)
                vis = (ref[..., 3] >= 128) | (small[..., 3] >= 128)
                diff = np.abs(small[..., :3] - ref[..., :3]).max(2) * vis
                changed_lo = np.abs(ref[..., :3] - lo0[..., :3]).max(2) > 40
                same_hi = np.abs(small[..., :3] - hi0[..., :3]).max(2) < 24
                left = changed_lo & same_hi & (diff > 50) & ~near_ink & ~kept
                big = np.asarray(Image.fromarray((left * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3))) > 0
                big = big | (left & (np.asarray(Image.fromarray((left * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1))) > 110))
                HD_REPORT.append((f'{pname}/{tiles[0][0]}', s, float(diff[vis].mean()) if vis.any() else 0.0, int(big.sum())))
                if big.sum() > 3:
                    mark = small.copy(); mark[..., 3] = 255
                    mark[big] = [255, 0, 255, 255]
                    Image.fromarray(np.concatenate([ref.astype(np.uint8), small.astype(np.uint8), mark.astype(np.uint8)], 1), 'RGBA').save(Path(dist).parent / f'hdcheck_{pname}_{tiles[0][0]}.png')
                    HD_FAIL.append(f'{pname}/{tiles[0][0]}: high-resolution result differs from the checked redraw in {int(big.sum())} pixels: old lettering left in the high-resolution picture')
            for text, share, why in imgstyle.GLYPH_LOSS:
                losses.append(f'{pname}/{g["tiles"][0][0]}: "{text}" lost {share:.1%} of its strokes ({why})')
            y = 0
            for r, row in enumerate(tiles):
                x = 0
                for c, n in enumerate(row):
                    info = infos[r][c]
                    tile = canvas.crop((x, y, x + tw[c], y + th[r]))
                    masked = info['fmt'] == 3 and bool((textures.decode(pkg, index[n])[..., 3] < 128).any())
                    if info['fmt'] == 3 and not masked:
                        # opaque DXT1: keep alpha out of the colour fit
                        tile.putalpha(255)
                    if masked:
                        # see-through DXT1 (masked lettering): one-bit alpha, and
                        # nothing of the old picture left under the clear pixels
                        t = np.asarray(tile.convert('RGBA')).copy()
                        # keep the soft outer edge of the dark outlines too, so
                        # the one-bit mask does not thin them to a hairline
                        cl = t[..., 3] < 80
                        t[cl] = 0
                        t[~cl, 3] = 255
                        tile = Image.fromarray(t, 'RGBA')
                    want_mips = []
                    for m in info['mips']:
                        im = tile if (m['w'], m['h']) == tile.size else _shrink(tile, m['w'], m['h'], masked)
                        a = np.asarray(im.convert('RGBA'))
                        if m['w'] < 4 or m['h'] < 4:
                            # the smallest levels are a single padded block
                            pad = np.zeros((max(4, m['h']), max(4, m['w']), 4), np.uint8)
                            pad[:m['h'], :m['w']] = a
                            raw = encode(pad, info['fmt'])[:m['size']]
                        else:
                            raw = encode(a, info['fmt'])
                        assert len(raw) == m['size'], (n, len(raw), m['size'])
                        data[m['pos']:m['pos'] + m['size']] = raw
                        want_mips.append(a.astype(np.int16))
                    expected[n] = (want_mips, masked)
                    count += 1
                    x += tw[c]
                y += th[r]
        out = out_dir / f'{pname}.utx'
        out.write_bytes(bytes(data))
        # read back: the written package must parse and decode to the intended pixels
        check = Package(str(out))
        cindex = {check.full_name(i + 1): i for i in textures.textures(check)}
        for n, (mips, masked) in expected.items():
            # every mip level, not just the top one: the game picks a smaller
            # level at a distance and on low settings, and a level left as it
            # was would still show the original lettering
            for k, want in enumerate(mips):
                if want.shape[0] < 4 or want.shape[1] < 4:
                    continue
                got = textures.decode(check, cindex[n], k).astype(np.int16)
                vis = want[..., 3] >= 128
                if masked:
                    gv = got[..., 3] >= 128
                    if (gv != vis).mean() > 0.002:
                        raise SystemExit(f'{pname}.{n} mip {k}: see-through mask differs from the redrawn image')
                if vis.any():
                    err = np.abs(got[..., :3] - want[..., :3])[vis].mean()
                    # small levels of fine lettering compress worse, so below
                    # the top a level fails when it is nearer the original
                    # picture than the redrawn one (the old one left in place)
                    old = textures.decode(pkg, index[n], k).astype(np.int16)
                    err_old = np.abs(got[..., :3] - old[..., :3])[vis].mean()
                    bad = err > (14 if masked else 8) if k == 0 else (err > 40 or (err_old < 4 and err > 12))
                    if bad:
                        raise SystemExit(f'{pname}.{n} mip {k}: read-back differs from the redrawn image (mean error {err:.1f})')
        if len(data) != len(pkg.data):
            raise SystemExit(f'{pname}.utx changed size')
        print(f'{pname}.utx: {sum(len(sum(g["tiles"], [])) for g in groups)} textures redrawn')
    if HD_REPORT:
        (Path(dist).parent / 'hd-report.json').write_text(json.dumps(HD_REPORT, indent=0) + '\n', encoding='utf-8')
    if HD_FAIL:
        raise SystemExit('high-resolution redraw:\n  ' + '\n  '.join(HD_FAIL))
    if losses:
        # a character with strokes missing is a broken translation: stop the build
        raise SystemExit('lettering with missing strokes:\n  ' + '\n  '.join(losses))
    return count


def preview(orig_dir, out, only=None):
    """Write PNG previews of every redrawn group to out/ (local check only)."""
    spec = json.loads(SPEC.read_text(encoding='utf-8'))
    fonts = {k: str((ROOT / v) if not Path(v).is_absolute() else v) for k, v in spec['fonts'].items()}
    Path(out).mkdir(parents=True, exist_ok=True)
    pk = {}
    for g in spec['groups']:
        name = g['tiles'][0][0]
        if only and only not in name:
            continue
        pkg = pk.setdefault(g['package'], Package(str(Path(orig_dir) / f"{g['package']}.utx")))
        index = {pkg.full_name(i + 1): i for i in textures.textures(pkg)}
        rows = []
        for row in g['tiles']:
            rows.append(np.concatenate([textures.decode(pkg, index[n]) for n in row], 1))
        canvas = Image.fromarray(np.concatenate(rows, 0), 'RGBA')
        before = canvas.copy()
        apply_ops(canvas, g['ops'], fonts)
        both = Image.new('RGBA', (canvas.width * 2 + 8, canvas.height), (255, 0, 255, 255))
        both.paste(before, (0, 0))
        both.paste(canvas, (canvas.width + 8, 0))
        both.convert('RGB').save(Path(out) / f'{name}.png')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--preview':
        preview(sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None)
    else:
        args = sys.argv[1:]
        hd = None
        if '--hd' in args:
            k = args.index('--hd')
            hd = args[k + 1]
            del args[k:k + 2]
        patch(args[:-1], args[-1], hd)
