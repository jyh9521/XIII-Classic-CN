"""Draw Chinese lettering stroke by stroke, to match the lettering of a texture.

A font cannot match every sign, poster and comic caption in the game, so the
Chinese text is drawn here from stroke skeletons (the "medians" of Make Me a
Hanzi, deps/hanzi/graphics.txt) with a pen that copies the original lettering:
its stroke weight, contrast between horizontal and vertical strokes, stroke
ends, slant, width, corner shape and the wobble of hand lettering.

Style keys (all optional):
  weight     stroke width as a fraction of the character height (0.04 - 0.2)
  contrast   width of horizontal strokes relative to vertical ones (1 = even)
  cap        "round" | "square" | "wedge" (brush/serif ends: thick start, tapered end)
  serif      size of Song-style serifs on horizontal stroke ends, fraction of weight
  geometric  0 - 1: how far strokes are straightened and snapped to the axes
             (1 for sign lettering, 0 keeps the calligraphic skeleton)
  condense   horizontal scale of each character (0.6 condensed .. 1.2 wide)
  slant      shear, positive leans right (0.2 is about 11 degrees)
  wobble     amplitude of hand-drawn wobble, fraction of the character height
  jitter     random offset and rotation per character, for comic lettering
             [dx, dy, degrees] as fractions of the character height
  bounce     vertical offset alternating per character (comic), fraction
  ramp       [first, last] scale of the characters along the line (comic)
  thin_dense keep dense characters legible by thinning them (default true)
"""
import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
GRAPHICS = [ROOT / 'deps' / 'hanzi' / 'graphics.txt']

# Make Me a Hanzi coordinates: 1024 em, y up, baseline at 0 with the top at 900
EM_TOP, EM_BOTTOM = 900, -124


@lru_cache(maxsize=1)
def _index():
    path = next((p for p in GRAPHICS if p.exists()), None)
    if path is None:
        raise FileNotFoundError('stroke data not found: run tools/deps.py to fetch deps/hanzi/graphics.txt')
    table = {}
    with open(path, encoding='utf-8') as f:
        for line in f:
            d = json.loads(line)
            table[d['character']] = d['medians']
    return table


def medians(ch):
    m = _index().get(ch)
    if m is None:
        raise KeyError(f'no stroke data for {ch!r}')
    # to a unit box: x 0..1, y 0..1 downwards
    return [np.array([[x / 1024, (EM_TOP - y) / 1024] for x, y in s], np.float64) for s in m]


def _simplify(pts, tol):
    """Douglas-Peucker."""
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    ab = b - a
    n = np.hypot(*ab) + 1e-9
    d = np.abs((pts[:, 0] - a[0]) * ab[1] - (pts[:, 1] - a[1]) * ab[0]) / n
    i = int(d.argmax())
    if d[i] > tol:
        return np.vstack([_simplify(pts[:i + 1], tol)[:-1], _simplify(pts[i:], tol)])
    return np.vstack([a, b])


def _straighten(stroke, g):
    """Move a calligraphic skeleton toward sign lettering: fewer bends, and
    segments close to horizontal or vertical snapped onto the axis."""
    if g <= 0:
        return stroke
    s = _simplify(stroke, 0.012 + 0.035 * g)
    s = s.copy()
    lim = 6 + 16 * g
    for i in range(len(s) - 1):
        d = s[i + 1] - s[i]
        ang = math.degrees(math.atan2(d[1], d[0])) % 180
        if min(ang, 180 - ang) < lim:      # nearly horizontal
            y = (s[i, 1] + s[i + 1, 1]) / 2
            s[i, 1] = s[i, 1] * (1 - g) + y * g
            s[i + 1, 1] = s[i + 1, 1] * (1 - g) + y * g
        elif abs(ang - 90) < lim:          # nearly vertical
            x = (s[i, 0] + s[i + 1, 0]) / 2
            s[i, 0] = s[i, 0] * (1 - g) + x * g
            s[i + 1, 0] = s[i + 1, 0] * (1 - g) + x * g
    return s


def _draw_geometric(d, P, w0, contrast, style, rng, S):
    """Sign lettering: every segment of the straightened stroke is a bar with
    square ends; bars overlap at the joins like cut or painted letters."""
    wob = style.get('wobble', 0.0) * S
    if len(P) == 1:
        P = np.vstack([P, P + [1, 1]])
    L = np.hypot(*(P[-1] - P[0]))
    if L < w0 * 0.9 and len(P) <= 3:
        # a dot: one short slanted bar
        c = P.mean(0)
        v = (P[-1] - P[0]) / (L + 1e-9)
        P = np.vstack([c - v * w0 * 0.45, c + v * w0 * 0.45])
    for a, b in zip(P[:-1], P[1:]):
        v = b - a
        n = np.hypot(*v)
        if n < 1e-6:
            continue
        t = v / n
        horiz = abs(t[0])
        w = w0 * (contrast * horiz + (1 - horiz)) if contrast != 1 else w0
        nv = np.array([-t[1], t[0]])
        a2, b2 = a - t * w / 2, b + t * w / 2
        q = [a2 + nv * w / 2, b2 + nv * w / 2, b2 - nv * w / 2, a2 - nv * w / 2]
        if wob:
            q = [pt + rng.normal(0, wob, 2) for pt in q]
        d.polygon([tuple(pt) for pt in q], fill=255)


def _resample(s, step):
    seg = np.hypot(*np.diff(s, axis=0).T)
    L = seg.sum()
    if L < 1e-9:
        return s[:1].repeat(2, 0)
    t = np.concatenate([[0], np.cumsum(seg)])
    n = max(2, int(L / step) + 1)
    u = np.linspace(0, L, n)
    return np.stack([np.interp(u, t, s[:, 0]), np.interp(u, t, s[:, 1])], 1)


def _smooth(s, k):
    if k <= 0 or len(s) < 5:
        return s
    out = s.copy()
    for _ in range(k):
        out[1:-1] = (out[:-2] + 2 * out[1:-1] + out[2:]) / 4
    return out


def _noise1d(n, scale, rng):
    """Smooth random curve of length n."""
    knots = max(2, int(n / scale) + 2)
    v = rng.normal(0, 1, knots)
    return np.interp(np.linspace(0, knots - 1, n), np.arange(knots), v)


def draw_char(ch, size, style, rng, ss=4):
    """Return an L-mode mask of one character, size x size pixels (before condense)."""
    S = size * ss
    W = int(S * 1.25)
    img = Image.new('L', (W, W), 0)
    d = ImageDraw.Draw(img)
    strokes = medians(ch)
    g = style.get('geometric', 0.0)
    weight = style.get('weight', 0.1)
    if style.get('thin_dense', True):
        n = len(strokes)
        weight *= float(np.clip(1.0 - 0.03 * (n - 7), 0.55, 1.0))
    contrast = style.get('contrast', 1.0)
    cap = style.get('cap', 'round')
    wob = style.get('wobble', 0.0)
    off = (W - S) / 2
    for s in strokes:
        s = _straighten(s, g)
        if g >= 0.7:
            _draw_geometric(d, s * S + off, weight * S, contrast, style, rng, S)
            continue
        p = _resample(s, 0.01)
        if g < 0.5:
            p = _smooth(p, 2)
        if wob:
            nrm = np.gradient(p, axis=0)
            nrm = np.stack([-nrm[:, 1], nrm[:, 0]], 1)
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
            p = p + nrm * (_noise1d(len(p), 12, rng) * wob)[:, None]
        P = p * S + off
        tang = np.gradient(P, axis=0)
        tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
        # stroke direction decides the width: horizontals get contrast * width
        horiz = np.abs(tang[:, 0])
        w = weight * S * (contrast * horiz + 1.0 * (1 - horiz)) if contrast != 1 else np.full(len(P), weight * S)
        if style.get('pressure'):
            w = w * (1 + style['pressure'] * _noise1d(len(P), 20, rng))
        if cap == 'wedge':
            t = np.linspace(0, 1, len(P))
            w = w * (1.15 - 0.55 * t ** 2)
        # polygon outline of the stroke
        nrm = np.stack([-tang[:, 1], tang[:, 0]], 1)
        L = P + nrm * (w / 2)[:, None]
        R = P - nrm * (w / 2)[:, None]
        if cap == 'square':
            L[0] -= tang[0] * w[0] / 2; R[0] -= tang[0] * w[0] / 2
            L[-1] += tang[-1] * w[-1] / 2; R[-1] += tang[-1] * w[-1] / 2
        poly = [tuple(v) for v in np.vstack([L, R[::-1]])]
        d.polygon(poly, fill=255)
        # fill the joins: a stamp at every sample keeps bends solid
        for (x, y), ww in zip(P[::3], w[::3]):
            r = ww / 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        if cap == 'round':
            for (x, y), ww in ((P[0], w[0]), (P[-1], w[-1])):
                r = ww / 2
                d.ellipse([x - r, y - r, x + r, y + r], fill=255)
        if style.get('serif') and horiz[-1] > 0.85:
            # Song style: a triangle on the right end of a horizontal stroke
            x, y = P[-1]
            h = style['serif'] * weight * S
            d.polygon([(x - h * 1.6, y - w[-1] / 2), (x + w[-1] * 0.2, y - w[-1] / 2 - h * 1.3), (x + w[-1] * 0.5, y + w[-1] / 2), (x - h * 1.6, y + w[-1] / 2)], fill=255)
    return img, ss


def render_line(text, height, style, rng, ss=4):
    """Render one line of text as a mask. height is the character height in px.
    Returns an L image (supersampled by ss) cropped to the ink, and ss."""
    cond = style.get('condense', 1.0)
    track = style.get('tracking', 0.06)
    slant = style.get('slant', 0.0)
    jit = style.get('jitter')
    bounce = style.get('bounce', 0)
    H = height * ss
    if style.get('skeleton') and '_w' not in style:
        style = dict(style, _w=fit_weights(text, height, style))
    glyphs = []
    for i, ch in enumerate(text):
        if ch in ' 　':
            glyphs.append(None)
            continue
        if ch in '…':
            img = Image.new('L', (int(H), int(H)), 0)
            dd = ImageDraw.Draw(img)
            r = style.get('weight', 0.1) * H * 0.6
            for k in range(3):
                cx = H * (0.18 + 0.32 * k)
                dd.ellipse([cx - r, H * 0.86 - r, cx + r, H * 0.86 + r], fill=255)
            glyphs.append((img, 0))
            continue
        if ch in '，。、！？：；':
            glyphs.append((_punct(ch, H, style), 0))
            continue
        if style.get('skeleton'):
            img, _ = draw_char_skel(ch, height, style, rng, ss)
        elif ch in _index():
            img, _ = draw_char(ch, height, style, rng, ss)
        else:
            # Latin letters, digits and signs: the sans skeleton with a round pen
            # of the same weight, so they match the hand-drawn Chinese
            fb = dict(style, skeleton='sans', pen='round')
            img, _ = draw_char_skel(ch, height, fb, rng, ss)
        bb = img.getbbox()
        W = img.width
        # keep the em box vertically, crop horizontally to ink with a margin
        x0 = bb[0] if bb else 0
        x1 = bb[2] if bb else W
        off = (W - H) / 2
        # keep the em box, but never cut ink that reaches past it (heavy pens,
        # wobble): the strokes outside stay and the em box still sets the place
        e0, e1 = int(off), int(off + H)
        t0 = min(e0, bb[1]) if bb else e0
        t1 = max(e1, bb[3]) if bb else e1
        img = img.crop((x0, t0, x1, t1))
        eo, eh = e0 - t0, e1 - e0
        if cond != 1.0 and not style.get('skeleton'):
            img = img.resize((max(1, int(img.width * cond)), img.height), Image.LANCZOS)
        ramp = style.get('ramp')
        if ramp and len(text) > 1:
            # comic lettering that grows or shrinks along the word
            k = ramp[0] + (ramp[1] - ramp[0]) * i / (len(text) - 1)
            img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
            eo, eh = eo * k, eh * k
        rot = 0
        dy = 0
        if jit:
            rot = rng.normal(0, jit[2]) if len(jit) > 2 else 0
            dy = rng.normal(0, jit[1]) * H
        if bounce:
            dy += (bounce if i % 2 else -bounce) * H
        if rot:
            h0 = img.height
            img = img.rotate(rot, resample=Image.BICUBIC, expand=True)
            eo += (img.height - h0) / 2
        glyphs.append((img, dy + (img.height - eh) / 2 - eo))
    gap = track * H
    space = 0.4 * H
    total = sum((g[0].width if g else space) for g in glyphs) + gap * (len(glyphs) - 1)
    pad = int(H * 1.0)
    canvas = Image.new('L', (int(total + 2 * pad + abs(slant) * (H + 2 * pad)), int(H + 2 * pad)), 0)
    x = pad + abs(slant) * (H + 2 * pad) / 2
    for g in glyphs:
        if g is None:
            x += space + gap
            continue
        img, dy = g
        y = pad + (H - img.height) / 2 + dy
        canvas.paste(255, (int(x), int(y)), img)
        x += img.width + gap
    if slant:
        k = slant
        canvas = canvas.transform(canvas.size, Image.AFFINE, (1, k, -k * canvas.height / 2, 0, 1, 0), Image.BICUBIC)
    bb = canvas.getbbox()
    return canvas.crop(bb) if bb else canvas, ss


def _punct(ch, H, style):
    img = Image.new('L', (int(H * 0.5), int(H)), 0)
    d = ImageDraw.Draw(img)
    r = style.get('weight', 0.1) * H * 0.65
    if ch == '。':
        w = max(1, int(r * 0.7))
        d.ellipse([H * 0.08, H * 0.66, H * 0.08 + H * 0.26, H * 0.92], outline=255, width=w)
    elif ch in '，、':
        d.ellipse([H * 0.1, H * 0.74 - r, H * 0.1 + 2 * r, H * 0.74 + r], fill=255)
        # the tail of a comma
        d.line([(H * 0.1 + 1.6 * r, H * 0.74 + 0.4 * r), (H * 0.1 + 0.4 * r, H * 0.74 + 2.6 * r)], fill=255, width=max(1, int(r * 0.9)))
    elif ch == '！':
        d.rectangle([H * 0.25 - r * 0.7, H * 0.05, H * 0.25 + r * 0.7, H * 0.6], fill=255)
        d.ellipse([H * 0.25 - r, H * 0.82 - r, H * 0.25 + r, H * 0.82 + r], fill=255)
    elif ch in '：；':
        for yy in (0.35, 0.74):
            d.ellipse([H * 0.25 - r, H * yy - r, H * 0.25 + r, H * yy + r], fill=255)
        if ch == '；':
            d.line([(H * 0.25 + 0.6 * r, H * 0.74 + 0.4 * r), (H * 0.25 - 0.6 * r, H * 0.74 + 2.6 * r)], fill=255, width=max(1, int(r * 0.9)))
    elif ch == '？':
        d.arc([H * 0.02, H * 0.05, H * 0.48, H * 0.45], 180, 90, fill=255, width=int(r * 1.4))
        d.rectangle([H * 0.25 - r * 0.6, H * 0.42, H * 0.25 + r * 0.6, H * 0.6], fill=255)
        d.ellipse([H * 0.25 - r, H * 0.82 - r, H * 0.25 + r, H * 0.82 + r], fill=255)
    return img


# ------------------------------------------------------------------ measuring

def measure(mask):
    """Read the lettering of a texture from its ink mask (bool array):
    stroke width relative to the letter height, and the letter height."""
    m = mask.astype(np.uint8) * 255
    im = Image.fromarray(m)
    rows = np.nonzero(mask.any(1))[0]
    if not len(rows):
        return {}
    # letter height: tallest run of rows with ink, split by blank rows
    runs, start = [], rows[0]
    for a, b in zip(rows[:-1], rows[1:]):
        if b != a + 1:
            runs.append((start, a))
            start = b
    runs.append((start, rows[-1]))
    h = max(b - a + 1 for a, b in runs)
    # stroke width: number of 3x3 erosions until the ink disappears, x2
    area = mask.sum()
    k = 0
    e = im
    while k < 40:
        e = e.filter(__import__('PIL.ImageFilter', fromlist=['MinFilter']).MinFilter(3))
        k += 1
        if np.asarray(e).sum() / 255 < area * 0.04:
            break
    return {'height': int(h), 'stroke': 2 * k, 'weight': round(2 * k / max(h, 1), 3), 'lines': len(runs)}


# ------------------------------------------------------------------ skeleton pen

SKELETON_FONTS = {
    'sans': [ROOT / 'deps' / 'fonts' / 'NotoSansSC.ttf'],
    'serif': [ROOT / 'deps' / 'fonts' / 'NotoSerifSC.ttf'],
}


def _zhang_suen(b):
    """Thin a bool image to a one pixel skeleton."""
    b = np.pad(b.astype(np.uint8), 1)
    while True:
        changed = False
        for step in (0, 1):
            P = [b[1:-1, 1:-1], b[:-2, 1:-1], b[:-2, 2:], b[1:-1, 2:], b[2:, 2:], b[2:, 1:-1], b[2:, :-2], b[1:-1, :-2], b[:-2, :-2]]
            p1, p2, p3, p4, p5, p6, p7, p8, p9 = P
            nb = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
            seq = [p2, p3, p4, p5, p6, p7, p8, p9, p2]
            A = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.uint8) for i in range(8))
            if step == 0:
                c = (p2 * p4 * p6 == 0) & (p4 * p6 * p8 == 0)
            else:
                c = (p2 * p4 * p8 == 0) & (p2 * p6 * p8 == 0)
            rm = (p1 == 1) & (nb >= 2) & (nb <= 6) & (A == 1) & c
            if rm.any():
                b[1:-1, 1:-1][rm] = 0
                changed = True
        if not changed:
            return b[1:-1, 1:-1].astype(bool)


@lru_cache(maxsize=4096)
def _skeleton(ch, face, px):
    from PIL import ImageFont
    path = next((p for p in SKELETON_FONTS[face] if p.exists()), None)
    if path is None:
        raise FileNotFoundError(f'skeleton font for {face} not found')
    out_px = px
    px = max(px, 200)
    font = ImageFont.truetype(str(path), px)
    try:
        font.set_variation_by_name('Thin' if face == 'sans' else 'ExtraLight')
    except Exception:
        pass
    W = int(px * 1.25)
    img = Image.new('L', (W, W), 0)
    asc, desc = font.getmetrics()
    # CJK ink sits at about 0.17..1.06 of the em box from the font metrics alone, which
    # cut the bottom strokes off; raise it so the ink is centred in the em box
    ImageDraw.Draw(img).text(((W - font.getlength(ch)) / 2, (W - (asc + desc)) / 2 - px * 0.05), ch, font=font, fill=255)
    a = np.asarray(img) > 100
    sk = _zhang_suen(a)
    if out_px == px:
        return sk
    Wo = int(out_px * 1.25)
    ys, xs = np.nonzero(sk)
    k = Wo / W
    o = np.zeros((Wo, Wo), bool)
    o[np.clip((ys * k).astype(int), 0, Wo - 1), np.clip((xs * k).astype(int), 0, Wo - 1)] = True
    return o


def _pen(style, r):
    """Pen kernel as a bool array."""
    shape = style.get('pen', 'square' if style.get('geometric', 0) >= 0.7 else 'round')
    n = int(np.ceil(r)) + 1
    yy, xx = np.mgrid[-n:n + 1, -n:n + 1].astype(np.float64)
    if shape == 'square':
        rr = style.get('pen_round', 0.0)   # 0 sharp corners .. 1 round
        q = 2 + (1 - rr) * 14
        return (np.abs(xx) ** q + np.abs(yy) ** q) <= r ** q + 1e-6
    if shape == 'flat':
        ang = math.radians(style.get('pen_angle', 30))
        ratio = style.get('pen_ratio', 0.35)
        u = xx * math.cos(ang) + yy * math.sin(ang)
        v = -xx * math.sin(ang) + yy * math.cos(ang)
        return (u / r) ** 2 + (v / (r * ratio)) ** 2 <= 1
    if shape == 'hbar':
        # horizontal strokes thinner than vertical ones (contrast)
        c = style.get('contrast', 0.6)
        return (xx / r) ** 2 + (yy / (r * c)) ** 2 <= 1
    return xx ** 2 + yy ** 2 <= r * r


def draw_char_skel(ch, size, style, rng, ss=4):
    face = style.get('skeleton', 'sans')
    S = size * ss
    sk = _skeleton(ch, face, int(S))
    ys, xs = np.nonzero(sk)
    W = sk.shape[0]
    pts = np.stack([xs, ys], 1).astype(np.float64)
    c = W / 2
    # condense the structure, not the pen
    pts[:, 0] = c + (pts[:, 0] - c) * style.get('condense', 1.0)
    wob = style.get('wobble', 0.0)
    if wob:
        # smooth displacement field, a few bumps per character
        g = 5
        fx = rng.normal(0, 1, (g, g)); fy = rng.normal(0, 1, (g, g))
        def field(f):
            im = Image.fromarray(((f - f.min()) / (np.ptp(f) + 1e-9) * 255).astype(np.uint8)).resize((W, W), Image.BICUBIC)
            return (np.asarray(im).astype(np.float64) / 255 - 0.5) * 2
        dx, dy = field(fx), field(fy)
        pts[:, 0] += dx[ys, xs] * wob * S
        pts[:, 1] += dy[ys, xs] * wob * S
    weight = style.get('_w', {}).get(ch, style.get('weight', 0.1))
    out = _dilate(pts, W, _pen(style, weight * S / 2))
    return Image.fromarray(out.astype(np.uint8) * 255), ss


def _dilate(pts, W, pen):
    ky, kx = np.nonzero(pen)
    kx = kx - pen.shape[1] // 2
    ky = ky - pen.shape[0] // 2
    # the canvas grows by the pen on every side, so a stroke that runs along
    # the edge of the em box keeps its full width (the caller centres on the
    # em box, which stays in the middle)
    pad = pen.shape[0]
    px = np.clip(np.rint(pts[:, 0]).astype(int), -pad // 2, W - 1 + pad // 2)
    py = np.clip(np.rint(pts[:, 1]).astype(int), -pad // 2, W - 1 + pad // 2)
    big = np.zeros((W + 2 * pad, W + 2 * pad), bool)
    big[py + pad, px + pad] = True
    acc = np.zeros_like(big)
    for oy, ox in zip(ky, kx):
        acc |= np.roll(np.roll(big, oy, 0), ox, 1)
    return acc


def fit_weights(text, size, style, ss=3):
    """Per character pen weight: the requested weight, lowered where it would
    fill the counters of a dense character (ink cover above cover_max of the
    character's box), and kept within 25% across the line so it reads evenly."""
    want = style.get('weight', 0.1)
    if not style.get('skeleton') or not style.get('thin_dense', True):
        return {}
    cmax = style.get('cover_max', 0.62)
    S = size * ss
    face = style.get('skeleton', 'sans')
    res = {}
    for ch in set(text):
        if ch in ' 　…，。、！？：；':
            continue
        sk = _skeleton(ch, face, int(S))
        ys, xs = np.nonzero(sk)
        if not len(ys):
            continue
        W = sk.shape[0]
        pts = np.stack([xs, ys], 1).astype(np.float64)
        c = W / 2
        pts[:, 0] = c + (pts[:, 0] - c) * style.get('condense', 1.0)
        # the narrowest gaps between strokes limit the pen: half a gap minus a margin
        gap = _gap_radius(sk)
        w = want
        if gap is not None:
            w = min(want, max(style.get('min_frac', 0.7) * want, 2 * gap * style.get('gap_fill', 0.95) / S))
        res[ch] = w
    if res:
        lo = min(res.values())
        res = {k: min(v, lo * 1.4) for k, v in res.items()}
    return res


def _holes(m, min_area=2):
    """Number of enclosed background regions (counters) of a mask."""
    img = Image.fromarray((~m).astype(np.uint8) * 255)
    img = Image.fromarray(np.pad(np.asarray(img), 1, constant_values=255)).copy()
    ImageDraw.floodfill(img, (0, 0), 0)
    a = np.asarray(img).copy()
    n = 0
    while True:
        ys, xs = np.nonzero(a)
        if not len(ys):
            return n
        im = Image.fromarray(a).copy()
        ImageDraw.floodfill(im, (int(xs[0]), int(ys[0])), 128)
        b = np.asarray(im)
        area = (b == 128).sum()
        if area >= min_area:
            n += 1
        a = np.where(b == 128, 0, b).astype(np.uint8)


def _gap_radius(sk, pct=35):
    """Typical half-width of the narrow gaps between strokes of a skeleton."""
    from PIL import ImageFilter
    W = sk.shape[0]
    d = np.full(sk.shape, 0, np.int32)
    cur = Image.fromarray(sk.astype(np.uint8) * 255)
    covered = sk.copy()
    k = 0
    while not covered.all() and k < W // 2:
        k += 1
        cur = cur.filter(ImageFilter.MaxFilter(3))
        c = np.asarray(cur) > 0
        d[c & ~covered] = k
        covered |= c
    # ridge pixels bounded by strokes on both sides, along x or y
    left = np.maximum.accumulate(sk, axis=1)
    right = np.maximum.accumulate(sk[:, ::-1], axis=1)[:, ::-1]
    up = np.maximum.accumulate(sk, axis=0)
    down = np.maximum.accumulate(sk[::-1], axis=0)[::-1]
    pd = np.pad(d, 1)
    rx = (d >= pd[1:-1, :-2]) & (d >= pd[1:-1, 2:]) & left & right
    ry = (d >= pd[:-2, 1:-1]) & (d >= pd[2:, 1:-1]) & up & down
    ridge = (rx | ry) & (d > 1) & ~sk
    if ridge.sum() < 3:
        return None
    return float(np.percentile(d[ridge], pct))
