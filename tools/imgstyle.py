"""Style-matched text redraw for textures.

The plain "text" op in imgpatch.py draws a font as it is. The ops here copy the
look of the lettering that is being replaced: the colours, gradient and wear
of the original strokes, outline, shadow, glow, bevel, stencil bridges,
typewriter jitter and the slant or perspective of the sign.

Ops (all boxes in picture coordinates, x0 y0 x1 y1):

  {"op": "capture", "name": "ink", "box": [...], "bg": "#rrggbb" | "sample", "tol": 40}
      Remembers the pixels of the original lettering in the box (pixels whose
      colour is farther than tol from the background colour).
  {"op": "inpaint", "box": [...], "bg": ..., "tol": 40, "dilate": 1, "grain": 1.0}
      Removes the lettering and rebuilds the plate or paper under it from the
      pixels around, then puts back the grain of the plate.
  {"op": "ctext", "box": [...], "text": "...", "font": "key", "size": 20, ...}
      Draws text. Options:
        scale_x       horizontal scale of every glyph (condensed lettering)
        tracking      extra space between glyphs, px
        line_gap      extra space between lines, px
        align, valign left|center|right, top|middle|bottom
        fit           shrink until the text fits the box (default true)
        bold          thicken strokes by this many px
        fill          "#rrggbb", {"grad": ["#top", "#bottom"]} or "ink:<name>"
        noise         extra brightness noise in the fill, 0-1
        outline       {"width": px, "color": c}
        shadow        {"dx": px, "dy": px, "color": c, "blur": px, "opacity": 0-1}
        glow          {"radius": px, "color": c, "strength": 0-3}
        bevel         strength of a raised edge light, 0-1
        stencil       bridge width in px; cuts the strokes the way a stencil does
        distress      0-1; eats into the strokes with noise like worn paint
        jitter        [dx, dy, ink]; typewriter: per glyph offset and ink density
        blur          soften by this radius (match a blurry source)
        angle         rotation in degrees
        quad          [[x,y] * 4] maps the box onto this quadrilateral
        blend         normal | multiply (ink printed on paper)
        opacity       0-1
        seed          random seed for noise, jitter and distress
"""
import math
from pathlib import Path
import numpy as np
from PIL import ImageDraw, Image, ImageDraw, ImageFilter, ImageFont

SS = 4  # supersampling factor for the glyph masks
DEBUG_HOLES = None  # set to a list to collect the erase masks


def _col(c):
    if isinstance(c, (list, tuple)):
        return tuple(c) + ((255,) if len(c) == 3 else ())
    c = c.lstrip('#')
    v = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    return v + ((int(c[6:8], 16),) if len(c) == 8 else (255,))


def _bg_colour(a, box, spec):
    if spec and spec.startswith('pixel:'):
        px, py = (int(v) for v in spec[6:].split(','))
        return a[py, px, :3].astype(np.float32)
    if spec and spec.startswith('median:'):
        bx = [int(v) for v in spec[7:].split(',')]
        return np.median(a[bx[1]:bx[3], bx[0]:bx[2], :3].reshape(-1, 3), 0).astype(np.float32)
    if spec and spec != 'sample':
        return np.array(_col(spec)[:3], np.float32)
    x0, y0, x1, y1 = box
    edge = np.concatenate([a[y0, x0:x1], a[y1 - 1, x0:x1], a[y0:y1, x0], a[y0:y1, x1 - 1]])[:, :3]
    q = (edge // 12).astype(np.int32)
    k = q[:, 0] * 10000 + q[:, 1] * 100 + q[:, 2]
    vals, counts = np.unique(k, return_counts=True)
    return edge[k == vals[counts.argmax()]].mean(0).astype(np.float32)


def ink_mask(img, box, bg=None, tol=40, dilate=0, by=None, ink=None):
    a = np.asarray(img).astype(np.float32)
    x0, y0, x1, y1 = box
    ref = _bg_colour(a, box, bg)
    reg = a[y0:y1, x0:x1, :3]
    if by == 'near':
        # the lettering's own colour: pixels close to it (ink as #hex or [r,g,b])
        c = np.array(_col(ink)[:3] if not isinstance(ink, np.ndarray) else ink, np.float32)
        m = np.sqrt(((reg - c) ** 2).sum(2)) < tol
    elif by == 'sat':
        m = (reg.max(2) - reg.min(2)) > tol
    elif by == 'dark':
        m = reg.mean(2) < ref.mean() - tol
    elif by == 'light':
        m = reg.min(2) > tol
    elif by == 'bright':
        # brighter than an absolute level
        m = reg.mean(2) > tol
    elif by == 'red':
        # red ink: red channel well above green and blue
        m = (reg[..., 0] - reg[..., 1:].max(2)) > tol
    elif by == 'redratio':
        # red ink on paper with a warm tint: green well under red, tol in percent
        m = reg[..., 1] < reg[..., 0] * tol / 100
    elif by == 'lum':
        # darker than an absolute level (lettering on a patterned plate)
        m = reg.mean(2) < tol
    else:
        m = np.sqrt(((reg - ref) ** 2).sum(2)) > tol
    if dilate:
        mi = Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * dilate + 1))
        m = np.asarray(mi) > 127
    return m, ref


def capture(img, op, store):
    m, ref = ink_mask(img, op['box'], op.get('bg'), op.get('tol', 40), 0, op.get('by'), op.get('ink'))
    x0, y0, x1, y1 = op['box']
    if op.get('alpha'):
        m = np.asarray(img)[y0:y1, x0:x1, 3] > 128
        ref = np.zeros(3, np.float32) + 1000
    a = np.asarray(img).astype(np.float32)[y0:y1, x0:x1, :3]
    ys, xs = np.nonzero(m)
    if len(ys) < 4:
        raise ValueError(f'capture {op["name"]}: no lettering found in {op["box"]}')
    px = a[ys, xs]
    # keep the core of the strokes (drop anti-aliased edges toward the background)
    d = np.sqrt(((px - ref) ** 2).sum(1))
    core = d >= np.percentile(d, 35)
    ys, xs, px = ys[core], xs[core], px[core]
    t = (ys - ys.min()) / max(1, ys.max() - ys.min())
    A = np.stack([np.ones_like(t), t], 1)
    coef, *_ = np.linalg.lstsq(A, px, rcond=None)
    resid = px - A @ coef
    store[op['name']] = {'top': coef[0], 'bottom': coef[0] + coef[1], 'std': resid.std(0),
                         'pixels': px, 'bg': ref}


# mask_ref names another texture of the same package; the caller sets how to load it
REF_LOADER = None


def _grow(m, n=1):
    for _ in range(n):
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 127
    return m


def _halo(a, m, box, tol, steps):
    """Take in the soft edges of the lettering: anti-aliased rims, outlines and
    drop shadows, pixel rings next to the mask that still differ from the plate."""
    x0, y0, x1, y1 = box
    reg = a[y0:y1, x0:x1, :3]
    for _ in range(steps):
        ring = _grow(m) & ~m
        far = _grow(m, 4) & ~_grow(m, 2)
        if not far.any() or not ring.any():
            break
        plate = np.median(reg[far], 0)
        spread = np.percentile(np.sqrt(((reg[far] - plate) ** 2).sum(1)), 80)
        d = np.sqrt(((reg - plate) ** 2).sum(2))
        add = ring & (d > max(tol, spread * 1.1))
        if not add.any():
            break
        m = m | add
    return m


def _patchfill(a, hole, avoid, win, rng, half=3, near=0.004, stride=1, near_y=None, near_x=None):
    """Exemplar inpainting: fill the hole patch by patch, onion-peel order,
    copying the best matching clean patch of the same picture (texture, grain
    and lines continue instead of being smeared). a: HxWx4 float, hole/avoid:
    HxW bool over the whole image, win: search window box."""
    X0, Y0, X1, Y1 = win
    A = a[Y0:Y1, X0:X1].copy()
    H, W = A.shape[:2]
    hole_full = hole
    hole = hole[Y0:Y1, X0:X1].copy()
    # see-through pixels of a decal are not paint: never copy them
    bad = hole | avoid[Y0:Y1, X0:X1] | (A[..., 3] < 128)
    p = 2 * half + 1
    if H < p + 1 or W < p + 1:
        return False
    # candidate source patches: whole patch inside, nothing to fill or avoid in it
    from numpy.lib.stride_tricks import sliding_window_view as swv
    badw = swv(bad, (p, p)).any((2, 3))
    cy, cx = np.nonzero(~badw)
    if stride > 1 and len(cy) > 4000:
        # many candidates (a large picture): a sparser grid is enough to find good
        # patches and keeps the search affordable
        st = stride + (1 if len(cy) > 60000 else 0)
        keep = (cy % st == 0) & (cx % st == 0)
        cy, cx = cy[keep], cx[keep]
    if len(cy) < 40:
        if half > 1:
            return _patchfill(a, hole_full, avoid, win, rng, half - 1, near, stride, near_y, near_x)
        return False
    cand = swv(A, (p, p), axis=(0, 1))[cy, cx]          # N, 4, p, p
    C = cand[:, :3].transpose(0, 2, 3, 1).reshape(len(cy), -1).astype(np.float32)
    C2 = C * C
    cyc, cxc = cy + half, cx + half
    Ap = np.pad(A, ((half, half), (half, half), (0, 0)), mode='edge')
    known = np.pad(~hole, half, constant_values=False)
    # pixels to avoid (other print) may border the hole: never match against them,
    # so their strokes are not carried into it
    cue = np.pad(~hole & ~avoid[Y0:Y1, X0:X1], half, constant_values=False)
    holep = np.pad(hole, half, constant_values=False)
    left = int(hole.sum())
    guard = left * 2 + 10
    while left > 0 and guard:
        guard -= 1
        hy, hx = np.nonzero(holep)
        # pixels on the front: count of known pixels in their patch
        kf = swv(known, (p, p)).sum((2, 3))
        sc = kf[hy - half, hx - half]
        best = sc.max()
        if best == 0:
            break
        pick = np.nonzero(sc >= best * 0.85)[0]
        k = pick[rng.integers(0, len(pick))]
        y, x = hy[k], hx[k]
        tp = Ap[y - half:y + half + 1, x - half:x + half + 1, :3].reshape(-1).astype(np.float32)
        km = np.repeat(cue[y - half:y + half + 1, x - half:x + half + 1].reshape(-1), 3).astype(np.float32)
        d = C2 @ km - 2 * (C @ (km * tp))
        oy, ox = y - half, x - half
        # near_y: a plate with lines along it (a band, a border) is continued from
        # its own row, not from above or below
        d = d / max(1.0, km.sum()) + (near if near_x is None else near_x) * (cxc - ox) ** 2 + (near if near_y is None else near_y) * (cyc - oy) ** 2
        j = int(np.argmin(d))
        src = cand[j].transpose(1, 2, 0)                  # p, p, 4
        sl = (slice(y - half, y + half + 1), slice(x - half, x + half + 1))
        fill = holep[sl].copy()
        Ap[sl][fill] = src[fill]
        known[sl][fill] = True
        cue[sl][fill] = True
        holep[sl][fill] = False
        left -= int(fill.sum())
    A = Ap[half:-half, half:-half]
    # colour only: the decal's outline (alpha) stays as it was
    a[Y0:Y1, X0:X1, :3] = np.where(hole[..., None], A[..., :3], a[Y0:Y1, X0:X1, :3])
    return True


def _pullpush(reg, keep):
    """Fill the holes (keep == 0) by multi-scale averaging of the kept pixels."""
    h, w = keep.shape
    levels = [(reg * keep[..., None], keep.copy())]
    # go coarse until every cell has some kept pixel (a wide, flat hole needs more
    # levels than its short side gives, or its middle is left black)
    while min(levels[-1][1].shape) > 2 or ((levels[-1][1] == 0).any() and max(levels[-1][1].shape) > 1):
        c, k = levels[-1]
        hh, ww = (c.shape[0] + 1) // 2 * 2, (c.shape[1] + 1) // 2 * 2
        c = np.pad(c, ((0, hh - c.shape[0]), (0, ww - c.shape[1]), (0, 0)))
        k = np.pad(k, ((0, hh - k.shape[0]), (0, ww - k.shape[1])))
        c = c.reshape(hh // 2, 2, ww // 2, 2, 3).sum((1, 3))
        k = k.reshape(hh // 2, 2, ww // 2, 2).sum((1, 3))
        levels.append((c, k))
    c, k = levels[-1]
    est = c / np.maximum(k, 1e-6)[..., None]
    for c, k in reversed(levels[:-1]):
        up = np.repeat(np.repeat(est, 2, 0), 2, 1)[:c.shape[0], :c.shape[1]]
        up = np.asarray(Image.fromarray(np.clip(up, 0, 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(1))).astype(np.float32)
        here = c / np.maximum(k, 1e-6)[..., None]
        wgt = np.clip(k, 0, 1)[..., None]
        est = here * wgt + up * (1 - wgt)
    return est[:h, :w]


def inpaint(img, op, store, rng):
    x0, y0, x1, y1 = op['box']
    if op.get('alpha'):
        a0 = np.asarray(img).copy()
        sub = a0[y0:y1, x0:x1]
        hit = sub[..., 3] > op.get('alpha_min', 8)
        if 'mask_box' in op:
            mm = np.zeros_like(hit)
            for b in op['mask_box']:
                mm[b[1] - y0:b[3] - y0, b[0] - x0:b[2] - x0] = True
            hit &= mm
        sub[hit, 3] = 0
        a0[y0:y1, x0:x1] = sub
        img.paste(Image.fromarray(a0, 'RGBA'))
        return
    if op.get('clean'):
        before = np.asarray(img).copy()
        _plate(img, op, rng)
        if op.get('keep'):
            a = np.asarray(img).copy()
            for b in op['keep']:
                a[b[1]:b[3], b[0]:b[2]] = before[b[1]:b[3], b[0]:b[2]]
            img.paste(Image.fromarray(a, img.mode))
        return
    if 'mask_box' in op:
        m = np.zeros((y1 - y0, x1 - x0), bool)
        for b in op['mask_box']:
            m[b[1] - y0:b[3] - y0, b[0] - x0:b[2] - x0] = True
    else:
        ink = op.get('ink')
        if isinstance(ink, str) and ink in store:
            ink = np.median(store[ink]['pixels'], 0)
        # mask_ref: find the lettering on another copy of the same picture (a grey
        # variant whose ink no longer stands out by colour), then erase it here
        mimg = REF_LOADER(op['mask_ref']).convert(img.mode) if op.get('mask_ref') else img
        m, _ = ink_mask(mimg, op['box'], op.get('bg'), op.get('tol', 40), op.get('dilate', 1), op.get('by'), ink)
    if op.get('ring'):
        # only inside an annulus (lettering along a circle)
        rg = op['ring']
        yy, xx = np.mgrid[y0:y1, x0:x1]
        rr = np.sqrt(((xx - rg['cx']) / rg.get('sx', 1.0)) ** 2 + (yy - rg['cy']) ** 2)
        m &= (rr >= rg['r0']) & (rr <= rg['r1'])
    if op.get('poly'):
        # only inside a polygon (lettering on a slanted band)
        pm = Image.new('L', (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(pm).polygon([(px - x0, py - y0) for px, py in op['poly']], fill=255)
        m &= np.asarray(pm) > 127
    if op.get('max_sat') is not None:
        # grey lettering over coloured picture (hair, lips): never take the
        # coloured pixels, only the grey ones of the print
        sa = np.asarray(img.convert('RGB'))[y0:y1, x0:x1].astype(np.int16)
        m &= (sa.max(2) - sa.min(2)) <= op['max_sat']
    for b in op.get('keep', []):
        # parts of the picture that overlap the lettering and must stay
        m[max(0, b[1] - y0):b[3] - y0, max(0, b[0] - x0):b[2] - x0] = False
    outside = None
    if op.get('outside'):
        # only outside these shapes (another op rebuilds what is inside them)
        om = Image.new('L', img.size, 0)
        for q in op['outside']:
            ImageDraw.Draw(om).polygon([tuple(v) for v in q], fill=255)
        outside = np.asarray(om) > 127
        m &= ~outside[y0:y1, x0:x1]
    a = np.asarray(img).astype(np.float32).copy()
    if op.get('method') == 'lattice':
        # Wallpaper print on a regular grid (px, py): every hole pixel takes the median
        # of all clean pixels at the same place in the grid cell, inside 'area'.
        H, Wd = a.shape[:2]
        px, py = op['lattice']
        ox, oy = op.get('origin', [0, 0])
        hole = np.zeros((H, Wd), bool)
        hole[y0:y1, x0:x1] = m
        ar = op.get('area', [0, 0, Wd, H])
        ok = np.zeros((H, Wd), bool)
        ok[ar[1]:ar[3], ar[0]:ar[2]] = True
        ok &= ~hole
        for b in op.get('avoid', []):
            ok[b[1]:b[3], b[0]:b[2]] = False
        yy, xx = np.mgrid[0:H, 0:Wd]
        ph = ((xx - ox) % px) + px * ((yy - oy) % py)
        C = a.shape[2]
        tmpl = np.zeros((px * py, C), np.float32)
        have = np.zeros(px * py, bool)
        for k in range(px * py):
            s = a[ok & (ph == k)]
            if len(s):
                tmpl[k] = np.median(s, 0)
                have[k] = True
        fill = hole & have[ph]
        a[fill] = tmpl[ph[fill]]
        rest = hole & ~fill
        if rest.any():
            rs = rest[y0:y1, x0:x1]
            sub = a[y0:y1, x0:x1, :3]
            sub[rs] = _pullpush(sub.copy(), ~rs)[rs]
        if op.get('grain', 0):
            rng = np.random.default_rng(op.get('seed', 1))
            n = rng.normal(0, op['grain'] * 4, (H, Wd, 1))
            a[..., :3] = np.where(hole[..., None], a[..., :3] + n, a[..., :3])
        img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), img.mode))
        return
    if op.get('method') == 'period':
        # Repeating background (a security print, tiles): fill each hole pixel with the
        # pixel one pattern period away, trying the given shifts in order and never
        # copying from a hole or from other print (too dark / too light).
        H, Wd = a.shape[:2]
        hole = np.zeros((H, Wd), bool)
        hole[y0:y1, x0:x1] = m
        L = a[..., :3].mean(2)
        bad = hole | (L < op.get('src_dark', 115)) | (L > op.get('src_light', 214))
        for b in op.get('avoid', []):
            bad[b[1]:b[3], b[0]:b[2]] = True
        # Strip by strip, pick the shift (with a little jitter, the print is hand-made
        # and not exactly regular) whose copy best continues what borders the strip.
        sw, jit, rpad = op.get('strip', 12), op.get('jitter', 2), 3
        cands = [(dx + jx, dy + jy) for dx, dy in op['shifts']
                 for jx in range(-jit, jit + 1) for jy in range(-jit, jit + 1)]
        for sx0 in (range(x0, x1, sw) if sw else ()):
            sx1 = min(x1, sx0 + sw)
            hy, hx = np.nonzero(hole[y0:y1, sx0:sx1])
            if not len(hy):
                continue
            hy += y0
            hx += sx0
            ry0, ry1 = max(0, y0 - rpad), min(H, y1 + rpad)
            rx0, rx1 = max(0, sx0 - rpad), min(Wd, sx1 + rpad)
            ry, rx = np.nonzero(~bad[ry0:ry1, rx0:rx1])
            ry += ry0
            rx += rx0
            best = None
            for dx, dy in cands:
                qx, qy = hx + dx, hy + dy
                if qx.min() < 0 or qy.min() < 0 or qx.max() >= Wd or qy.max() >= H:
                    continue
                if bad[qy, qx].any():
                    continue
                px, py = rx + dx, ry + dy
                inb = (px >= 0) & (py >= 0) & (px < Wd) & (py < H)
                if inb.sum() < 8:
                    continue
                cost = np.abs(a[ry[inb], rx[inb], :3] - a[py[inb], px[inb], :3]).mean()
                if best is None or cost < best[0]:
                    best = (cost, dx, dy)
            if best is not None:
                _, dx, dy = best
                a[hy, hx, :3] = a[hy + dy, hx + dx, :3]
                hole[hy, hx] = False
        ys, xs = np.nonzero(hole)
        left = np.ones(len(ys), bool)
        for dx, dy in op['shifts']:
            sx, sy = xs + dx, ys + dy
            ok = left & (sx >= 0) & (sx < Wd) & (sy >= 0) & (sy < H)
            ok[ok] &= ~bad[sy[ok], sx[ok]]
            a[ys[ok], xs[ok], :3] = a[sy[ok], sx[ok], :3]
            left &= ~ok
        if left.any():
            print('period fill left', int(left.sum()), 'pixels to smooth:', op['box'])
            rest = np.zeros((H, Wd), bool)
            rest[ys[left], xs[left]] = True
            rs = rest[y0:y1, x0:x1]
            sub = a[y0:y1, x0:x1, :3]
            sub[rs] = _pullpush(sub.copy(), ~rs)[rs]
        img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), img.mode))
        return
    if op.get('method') == 'deink':
        # Lift a coloured stamp off a toned picture: the ink lets one channel through
        # (red ink keeps red), so that channel still shows what lies under it. Rebuild
        # the other channels from how the unstamped part of the box maps that channel.
        k = op.get('key', 0)
        sub = a[y0:y1, x0:x1]
        src = sub[~m]
        keyv = np.clip(src[:, k], 0, 255).astype(int)
        lut = np.zeros((256, 3), np.float32)
        have = np.zeros(256, bool)
        for v in np.unique(keyv):
            sel = src[keyv == v, :3]
            lut[v] = np.median(sel, 0)
            have[v] = True
        idx = np.nonzero(have)[0]
        for c in range(3):
            lut[:, c] = np.interp(np.arange(256), idx, lut[idx, c])
        kv = np.clip(sub[..., k] * op.get('gain', 1.0) + op.get('lift', 0), 0, 255).astype(int)
        new = lut[kv]
        sub[..., :3] = np.where(m[..., None], new, sub[..., :3])
        a[y0:y1, x0:x1] = sub
        img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), img.mode))
        return
    if op.get('method', 'patch') == 'patch':
        if op.get('halo', 2) and 'mask_box' not in op:
            m = _halo(a, m, op['box'], op.get('halo_tol', 22), op.get('halo', 2))
            if op.get('poly'):
                m &= np.asarray(pm) > 127
            if op.get('ring'):
                m &= (rr >= rg['r0']) & (rr <= rg['r1'])
            if outside is not None:
                m &= ~outside[y0:y1, x0:x1]
            for b in op.get('keep', []):
                m[max(0, b[1] - y0):b[3] - y0, max(0, b[0] - x0):b[2] - x0] = False
        H, Wd = a.shape[:2]
        hole = np.zeros((H, Wd), bool)
        hole[y0:y1, x0:x1] = m
        R0 = op.get('search', 24)
        for R in (R0, R0 * 2, R0 * 4):
            win = (max(0, x0 - R), max(0, y0 - R), min(Wd, x1 + R), min(H, y1 + R))
            avoid = np.zeros_like(hole)
            if 'mask_box' not in op and op.get('by') != 'alpha':
                wm, _ = ink_mask(img, list(win), op.get('bg'), op.get('tol', 40), 2, op.get('by'), ink)
                avoid[win[1]:win[3], win[0]:win[2]] = wm
            for b in op.get('avoid', []):
                avoid[b[1]:b[3], b[0]:b[2]] = True
            if op.get('odd', True):
                # never copy from things that stand out of the plate: frames, screws,
                # pictures, other print. The plate is what the hole's surroundings look like.
                wx0, wy0, wx1, wy1 = win
                W_ = a[wy0:wy1, wx0:wx1, :3]
                ringm = _grow(hole[wy0:wy1, wx0:wx1], 3) & ~hole[wy0:wy1, wx0:wx1]
                if ringm.sum() > 8:
                    plate = np.median(W_[ringm], 0)
                    dev = np.sqrt(((W_ - plate) ** 2).sum(2))
                    cut = max(op.get('odd_min', 22), np.percentile(dev[ringm], 75) * 1.6)
                    avoid[wy0:wy1, wx0:wx1] |= _grow(dev > cut, 1)
            if op.get('poly') and op.get('poly_source', True):
                # lettering on a shaped plate: take texture only from that plate
                sp = Image.new('L', (Wd, H), 0)
                ImageDraw.Draw(sp).polygon([tuple(q) for q in op['poly']], fill=255)
                avoid |= np.asarray(sp) < 128
            if outside is not None:
                avoid |= outside
            if op.get('source'):
                inside = np.zeros_like(avoid)
                for b in op['source']:
                    inside[b[1]:b[3], b[0]:b[2]] = True
                avoid |= ~inside
            if op.get('keep_source'):
                for b in op.get('keep', []):
                    avoid[b[1]:b[3], b[0]:b[2]] = False
            else:
                for b in op.get('keep', []):
                    avoid[b[1]:b[3], b[0]:b[2]] = True
            if DEBUG_HOLES is not None:
                DEBUG_HOLES.append(hole.copy())
            ok = _patchfill(a, hole, avoid, win, rng, op.get('patch', 2), op.get('near', 0.004))
            if ok:
                img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA'))
                return
        print('patch fill failed, smooth fallback:', op['box'])
        m = hole[y0:y1, x0:x1]
    if DEBUG_HOLES is not None and op.get('method', 'patch') != 'patch':
        _h = np.zeros(a.shape[:2], bool); _h[y0:y1, x0:x1] = m; DEBUG_HOLES.append(_h)
    # fill from a margin around the box too, so a box that is almost all
    # lettering still has clean plate to pull from
    pad = op.get('margin', 0)
    H, Wd = a.shape[:2]
    X0, Y0, X1, Y1 = max(0, x0 - pad), max(0, y0 - pad), min(Wd, x1 + pad), min(H, y1 + pad)
    big = np.zeros((Y1 - Y0, X1 - X0), bool)
    big[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = m
    if pad:
        dark_out = np.ones_like(big)
        dark_out[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = False
        ref = a[Y0:Y1, X0:X1, :3].mean(2)
        inside = a[y0:y1, x0:x1, :3].mean(2)
        if (~m).any():
            lo, hi = np.percentile(inside[~m], [5, 95])
            # margin pixels that look like the plate, not lines or other print
            big_keep = ~big & (~dark_out | ((ref >= lo - 10) & (ref <= hi + 10)))
        else:
            big_keep = ~big
    else:
        big_keep = ~big
    if op.get('poly'):
        sp = Image.new('L', (X1 - X0, Y1 - Y0), 0)
        ImageDraw.Draw(sp).polygon([(q[0] - X0, q[1] - Y0) for q in op['poly']], fill=255)
        big_keep &= np.asarray(sp) > 127
    full = _pullpush(a[Y0:Y1, X0:X1, :3], big_keep.astype(np.float32))
    reg = a[y0:y1, x0:x1, :3]
    keep = (~m).astype(np.float32)
    smooth = full[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
    if op.get('plate') == 'rows':
        # paint that shades from top to bottom: each row takes the colour of the
        # untouched plate pixels in that row (inside the shape), rows without any
        # take their neighbours'
        kp = big_keep[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] & ~m
        reg0 = a[y0:y1, x0:x1, :3]
        rows = [np.median(reg0[r][kp[r]], 0) if kp[r].sum() >= 2 else None for r in range(reg0.shape[0])]
        idx = [r for r, v in enumerate(rows) if v is not None]
        if idx:
            vals = np.array([rows[r] for r in idx])
            col = np.stack([np.interp(np.arange(len(rows)), idx, vals[:, c]) for c in range(3)], 1)
            smooth = np.broadcast_to(col[:, None, :], smooth.shape).copy()
    elif op.get('plate') == 'cols':
        # vertical boards or stripes: each column takes the colour of the untouched
        # pixels in that column, columns without any take their neighbours'
        kp = ~m
        reg0 = a[y0:y1, x0:x1, :3]
        if op.get('cols_from'):
            # take the columns from clean rows elsewhere (boards running past the text)
            reg0 = np.concatenate([a[r0:r1, x0:x1, :3] for r0, r1 in op['cols_from']], 0)
            kp = np.ones(reg0.shape[:2], bool)
        cols = [np.median(reg0[:, c][kp[:, c]], 0) if kp[:, c].sum() >= 2 else None for c in range(reg0.shape[1])]
        idx = [c for c, v in enumerate(cols) if v is not None]
        if idx:
            vals = np.array([cols[c] for c in idx])
            row = np.stack([np.interp(np.arange(len(cols)), idx, vals[:, k]) for k in range(3)], 1)
            smooth = np.broadcast_to(row[None, :, :], smooth.shape).copy()
    elif op.get('plate') == 'median':
        # a flat plate: the typical colour of its untouched pixels, grain added below
        kp = ~m
        if kp.sum() > 8:
            smooth = np.broadcast_to(np.median(a[y0:y1, x0:x1, :3][kp], 0), smooth.shape).copy()
    elif op.get('plate'):
        # a plate colour given outright, with a little paint grain
        c = np.array(_col(op['plate'])[:3], np.float32)
        smooth = c + (rng.random(smooth.shape[:2] + (1,)) - 0.5) * op.get('plate_grain', 14)
    elif op.get('poly'):
        # a small shaped plate: its own typical colour, grain added below
        kp = big_keep[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
        if kp.sum() > 8:
            smooth = np.broadcast_to(np.median(a[y0:y1, x0:x1, :3][kp], 0), smooth.shape).copy()
    grain = op.get('grain', 1.0 if op.get('method') else 0.3)
    if grain and keep.sum() > 16:
        # high-pass of the plate, copied from random kept pixels into the holes
        low = np.asarray(Image.fromarray(np.clip(reg, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2))).astype(np.float32)
        hp = reg - low
        far = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) < 128
        ky, kx = np.nonzero(far)
        if len(ky) < 16:
            ky, kx = np.nonzero(keep > 0)
        hy, hx = np.nonzero(m)
        pick = rng.integers(0, len(ky), len(hy))
        noise = np.zeros_like(reg)
        noise[hy, hx] = hp[ky[pick], kx[pick]]
        smooth = smooth + noise * grain
    reg = np.where(m[..., None], smooth, reg)
    a[y0:y1, x0:x1, :3] = reg
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA'))


def _plate(img, op, rng):
    """Rebuild a plain plate: each row takes the colour of the clean margins in that
    row (boxes in op['clean']), columns are blended between left and right margins,
    and grain copied from the clean pixels is laid on top."""
    x0, y0, x1, y1 = op['box']
    a = np.asarray(img).astype(np.float32).copy()
    h, w = y1 - y0, x1 - x0
    cl = np.zeros(a.shape[:2], bool)
    for b in op['clean']:
        cl[b[1]:b[3], b[0]:b[2]] = True
    src = a[..., :3]
    low = np.asarray(img.convert('RGB').filter(ImageFilter.GaussianBlur(op.get('smooth', 1.5)))).astype(np.float32)
    # per-row colour from the left and right clean pixels of that row
    out = np.zeros((h, w, 3), np.float32)
    cx = (x0 + x1) / 2
    for j, y in enumerate(range(y0, y1)):
        xs = np.nonzero(cl[y])[0]
        if len(xs) == 0:
            out[j] = np.nan
            continue
        L, R = xs[xs < cx], xs[xs >= cx]
        cL = np.median(low[y, L], 0) if len(L) else np.median(low[y, R], 0)
        cR = np.median(low[y, R], 0) if len(R) else cL
        t = np.linspace(0, 1, w)[:, None]
        out[j] = cL * (1 - t) + cR * t
    # rows without clean pixels: interpolate
    bad = np.isnan(out[:, 0, 0])
    if bad.all():
        out[:] = np.median(low[cl], 0)
    elif bad.any():
        good = np.nonzero(~bad)[0]
        for j in np.nonzero(bad)[0]:
            up, dn = good[good < j], good[good > j]
            if len(up) and len(dn):
                t = (j - up[-1]) / (dn[0] - up[-1])
                out[j] = out[up[-1]] * (1 - t) + out[dn[0]] * t
            else:
                out[j] = out[(up if len(up) else dn)[-1 if len(up) else 0]]
    grain = op.get('grain', 1.0)
    if grain:
        hp = src - low
        ys, xs = np.nonzero(cl)
        pick = rng.integers(0, len(ys), h * w)
        out += hp[ys[pick], xs[pick]].reshape(h, w, 3) * grain
    a[y0:y1, x0:x1, :3] = out
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA'))


# ---------------------------------------------------------------- glyph masks

def _glyph_mask(op, fonts, box, rng):
    """Render the text big, crop it to its ink, then fit the ink into the box.

    size      largest ink height in px (default: the box height minus pad)
    pad       space kept free inside the box, px (number or [x, y])
    scale_x   horizontal scale; squeeze (default true) narrows the glyphs down
              to min_scale_x before shrinking the whole text to fit the width
    tracking  space between glyphs, as a fraction of the glyph height
    line_gap  space between lines, as a fraction of the glyph height
    """
    x0, y0, x1, y1 = box
    bw, bh = (x1 - x0) * SS, (y1 - y0) * SS
    N = 96 * SS
    lines = op['text'].split('\n')
    if op.get('hand'):
        return _hand_mask(op, box, rng, lines)
    font = ImageFont.truetype(fonts[op.get('font', 'marker')], N)
    if op.get('weight'):
        font.set_variation_by_name(op['weight'])
    tr = op.get('tracking', 0.06) * N
    gap = op.get('line_gap', 0.18) * N
    jit = op.get('jitter')
    # each line rendered on its own canvas and cropped to ink, so that lines stack evenly
    line_imgs, line_dens = [], []
    for line in lines:
        W = int(sum(font.getlength(c) + tr for c in line) + N)
        im = Image.new('L', (max(W, N), int(N * 1.6)), 0)
        dn = Image.new('L', im.size, 255)
        d = ImageDraw.Draw(im)
        x = N * 0.2
        for ch in line:
            if ch != ' ':
                dx = dy = 0
                ink = 255
                if jit:
                    dx = rng.normal(0, jit[0]) * N / 16
                    dy = rng.normal(0, jit[1]) * N / 16
                    if len(jit) > 2:
                        ink = int(np.clip(255 * (1 - abs(rng.normal(0, jit[2]))), 90, 255))
                d.text((x + dx, N * 0.2 + dy), ch, font=font, fill=255)
                if ink < 255:
                    g = Image.new('L', im.size, 0)
                    ImageDraw.Draw(g).text((x + dx, N * 0.2 + dy), ch, font=font, fill=255)
                    dn.paste(ink, (0, 0), g)
            x += font.getlength(ch) + tr
        bb = im.getbbox()
        if not bb:
            bb = (0, 0, 1, N)
        # keep a common vertical frame: crop x to ink, y to the line's em box
        top, bottom = int(N * 0.2 - N * 0.02), int(N * 0.2 + N * 1.04)
        if op.get('ink_height', True):
            top, bottom = bb[1], bb[3]
        else:
            # the em box, widened where ink reaches past it so nothing is cut
            top, bottom = min(top, bb[1]), max(bottom, bb[3])
        line_imgs.append(im.crop((bb[0], top, bb[2], bottom)))
        line_dens.append(dn.crop((bb[0], top, bb[2], bottom)))
    lw = max(i.width for i in line_imgs)
    lh = max(i.height for i in line_imgs)
    H = int(lh * len(lines) + gap * (len(lines) - 1))
    M = Image.new('L', (lw, H), 0)
    D = Image.new('L', (lw, H), 255)
    al = op.get('align', 'center')
    for i, (im, dn) in enumerate(zip(line_imgs, line_dens)):
        xo = 0 if al == 'left' else (lw - im.width if al == 'right' else (lw - im.width) // 2)
        yo = int(i * (lh + gap) + (lh - im.height) / 2)
        M.paste(im, (xo, yo))
        D.paste(dn, (xo, yo))
    if op.get('shear'):
        k = op['shear']
        extra = int(abs(k) * H)
        M2 = Image.new('L', (lw + extra, H), 0)
        D2 = Image.new('L', (lw + extra, H), 255)
        M2.paste(M, (0, 0)); D2.paste(D, (0, 0))
        off = extra if k > 0 else 0
        M = M2.transform(M2.size, Image.AFFINE, (1, k, -off, 0, 1, 0), Image.BICUBIC)
        D = D2.transform(D2.size, Image.AFFINE, (1, k, -off, 0, 1, 0), Image.BICUBIC, fillcolor=255)
        lw += extra
    pad = op.get('pad', 1)
    px, py = (pad, pad) if not isinstance(pad, list) else pad
    aw, ah = bw - 2 * px * SS, bh - 2 * py * SS
    maxh = op.get('size', None)
    s = ah / H
    if maxh:
        s = min(s, maxh * SS / (H / len(lines)) if len(lines) == 1 else maxh * SS / lh)
    sx = op.get('scale_x', 1.0)
    if lw * s * sx > aw:
        if op.get('squeeze', True):
            sx = max(op.get('min_scale_x', 0.62), aw / (lw * s))
        if lw * s * sx > aw:
            s = aw / (lw * sx)
    tw, th = max(1, int(lw * s * sx)), max(1, int(H * s))
    M = M.resize((tw, th), Image.LANCZOS)
    D = D.resize((tw, th), Image.LANCZOS)
    va = op.get('valign', 'middle')
    ox = px * SS + (0 if al == 'left' else (aw - tw if al == 'right' else (aw - tw) // 2))
    oy = py * SS + (0 if va == 'top' else (ah - th if va == 'bottom' else (ah - th) // 2))
    mask = Image.new('L', (bw, bh), 0)
    dens = Image.new('L', (bw, bh), 255)
    mask.paste(M, (int(ox), int(oy)))
    dens.paste(D, (int(ox), int(oy)))
    m = np.asarray(mask).astype(np.float32) / 255
    if op.get('bold'):
        k = int(op['bold'] * SS) * 2 + 1
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))).astype(np.float32) / 255
    if op.get('stencil'):
        m = _stencil(m, op['stencil'] * SS, op.get('stencil_every', 0.5), rng)
    if op.get('distress'):
        m = _distress(m, op['distress'], op.get('distress_scale', 2.0), rng)
    return m, np.asarray(dens).astype(np.float32) / 255


def _advance(ch, h, style):
    """Rough advance width of a character drawn at height h."""
    cond = style.get('condense', 1.0)
    tr = style.get('tracking', 0.06) * h
    if ord(ch) < 0x2E80:
        if ch == ' ':
            return 0.4 * h + tr
        return (0.62 if ch.isalnum() else 0.4) * h * cond + tr
    return h * cond + tr


def _wrap_hand(text, width, h, style):
    out = []
    for para in text.split('\n'):
        line, w = '', 0.0
        for ch in para:
            a = _advance(ch, h, style)
            if line and w + a > width and ch not in '，。、；：？！）」』》”’…':
                out.append(line)
                line, w = '', 0.0
                if ch in ' 　':
                    continue
            line += ch
            w += a
        out.append(line)
    return out


_LAST_CH_H = None
PIXEL_FONTS = {s: Path(__file__).resolve().parent.parent / 'deps' / 'fonts' / f'fusion-pixel-{s}px-monospaced-zh_hans.ttf'
               for s in (12, 10, 8)}


def _pixel_mask(op, style, lines, ch_h, aw, ah, al, va, bw, bh, px, py):
    """Lettering under about 13 px: hand-pixelled glyphs (a pixel font drawn
    for these sizes), whole pixels only, so every stroke of a small character
    survives. Heavy lettering gets a one-pixel bold, slanted lettering is
    sheared row by row. Returns (mask at SS, size) or None when it cannot fit."""
    heavy = style.get('weight', 0.1) >= 0.2
    slant = style.get('slant', 0.0)
    for size in (12, 10, 8):
        if size > op.get('pixel_max', 12):
            continue
        if size > ch_h + 0.8 + (min(op.get('_slack', 0), 1) * 2 if len(lines) == 1 else 0) or not PIXEL_FONTS[size].exists():
            continue
        font = ImageFont.truetype(str(PIXEL_FONTS[size]), size)
        gap = 1 if size <= 8 else 2
        bb = font.getbbox('国')
        t0, t1 = bb[1], bb[3]
        track = max(0, int(round(op.get('tracking', 0.06) * size * 0.5)))
        rows = []
        for line in lines:
            W = int(sum(font.getlength(c) for c in line) + track * len(line) + size * 2)
            im = Image.new('L', (max(W, 4), size * 2), 0)
            d = ImageDraw.Draw(im)
            d.fontmode = '1'
            x = size // 2
            for c in line:
                d.text((x, size // 2), c, font=font, fill=255)
                x += font.getlength(c) + track
            a = np.asarray(im) > 127
            if heavy and size >= 10:
                a = a | np.roll(a, 1, 1)
                if style.get('weight', 0.1) >= 0.24 and size >= 12:
                    a = a | np.roll(a, 1, 0)
            rows.append(a)
        cols = [np.nonzero(a.any(0))[0] for a in rows]
        ys_ = [np.nonzero(a.any(1))[0] for a in rows]
        crops = []
        # one vertical frame for every line: the ink rows of a full square character,
        # widened where a character reaches past it, so no stroke is cut off
        f0 = min([size // 2 + t0] + [cy.min() for cy in ys_ if len(cy)])
        f1 = max([size // 2 + t1] + [cy.max() + 1 for cy in ys_ if len(cy)])
        for a, cx, cy in zip(rows, cols, ys_):
            if not len(cx):
                crops.append(np.zeros((f1 - f0, 1), bool))
                continue
            crops.append(a[f0:f1, cx.min():cx.max() + 1])
        lw = max(c.shape[1] for c in crops)
        lh = max(c.shape[0] for c in crops)
        H = lh * len(crops) + gap * (len(crops) - 1)
        sh = int(round(abs(slant) * H))
        slack = op.get('_slack', 0) if len(lines) == 1 else 0
        if lw + sh > aw or H > ah + 1 + min(2 * slack, 2):
            continue
        M = np.zeros((H, lw + sh), bool)
        for k, c in enumerate(crops):
            xo = 0 if al == 'left' else (lw - c.shape[1] if al == 'right' else (lw - c.shape[1]) // 2)
            M[k * (lh + gap):k * (lh + gap) + c.shape[0], xo:xo + c.shape[1]] = c
        if sh:
            S_ = np.zeros_like(M)
            for y in range(H):
                d_ = int(round((H - 1 - y) * abs(slant)))
                d_ = d_ if slant > 0 else sh - d_
                S_[y, d_:] = M[y, :M.shape[1] - d_]
            M = S_
        th, tw = M.shape
        ox = px + (0 if al == 'left' else (aw - tw if al == 'right' else (aw - tw) // 2))
        oy = py + (0 if va == 'top' else (ah - th if va == 'bottom' else (ah - th) // 2))
        ox, oy = max(0, ox), max(0, oy)
        out = np.zeros((bh, bw), np.float32)
        h_, w_ = min(th, bh - oy), min(tw, bw - ox)
        out[oy:oy + h_, ox:ox + w_] = M[:h_, :w_]
        return np.kron(out, np.ones((SS, SS), np.float32)), float(size)
    return None


# the pen settings the last hand-lettered text was drawn with, after the
# adjustments for small lettering; a larger copy of the same picture reuses them
LAST_HAND = {}


def _hand_mask(op, box, rng, lines):
    """Text drawn stroke by stroke (handletter.py), fitted into the box."""
    global _LAST_CH_H
    import handletter
    x0, y0, x1, y1 = box
    bw, bh = int(round((x1 - x0) * SS)), int(round((y1 - y0) * SS))
    style = dict(op['hand'])
    style.setdefault('tracking', op.get('tracking', 0.06))
    gap_f = op.get('line_gap', 0.25)
    pad = op.get('pad', 1)
    px, py = (pad, pad) if not isinstance(pad, list) else pad
    aw, ah = int(bw - 2 * px * SS), int(bh - 2 * py * SS)
    n = len(lines)
    if op.get('size'):
        ch_h = float(op['size'])
    else:
        ch_h = max(6.0, ah / SS / (n + gap_f * (n - 1)))
    while True:
        ls = _wrap_hand(op['text'], aw / SS, ch_h, style) if op.get('wrap') else lines
        need = ch_h * (len(ls) + gap_f * (len(ls) - 1))
        if not op.get('fit', True) or need <= ah / SS + 0.5 or ch_h <= 6:
            break
        ch_h *= 0.93
    al = op.get('align', 'center')
    va = op.get('valign', 'middle')
    pm = None
    if op.get('pixel', True) and ch_h < 14.5 and any('\u3400' <= c <= '\u9fff' for c in op['text']):
        pm = _pixel_mask(op, style, ls, ch_h, aw // SS, ah // SS, al, va, bw // SS, bh // SS, px, py)
    if pm is not None:
        m, ch_h = pm
        _LAST_CH_H = ch_h
    else:
        _LAST_CH_H = ch_h
        # small lettering: thin horizontals and worn ink break the characters up, so
        # even the pen out and keep every stroke at least about a pixel wide
        f = min(1.0, max(0.0, (18 - ch_h) / 8))
        if f:
            if style.get('pen') == 'hbar' or 'contrast' in style:
                c = style.get('contrast', 0.6)
                style['contrast'] = c + (1 - c) * f
            c = style.get('contrast', 1.0) if style.get('pen') == 'hbar' else 1.0
        if ch_h < 18 and not op.get('bold'):
            # strokes of about a pixel at 11 px, growing slowly with the size:
            # thicker strokes fill a small character in
            c = style.get('contrast', 1.0) if style.get('pen') == 'hbar' else 1.0
            px_w = 0.95 + max(0.0, ch_h - 11) * 0.15
            style['weight'] = min(style.get('weight', 0.1), px_w / (ch_h * c))
            style['min_frac'] = max(style.get('min_frac', 0.7), 0.85)
            style['wobble'] = style.get('wobble', 0) * (1 - 0.6 * f)
        LAST_HAND.clear()
        LAST_HAND.update({k: style[k] for k in ('weight', 'min_frac', 'wobble', 'contrast') if k in style})
        style['_w'] = handletter.fit_weights(''.join(ls), max(6, int(round(ch_h))), style)
        imgs = [handletter.render_line(l, max(6, int(round(ch_h))), style, rng, SS)[0] if l.strip() else None for l in ls]
        lh = int(ch_h * SS)
        gap = int(gap_f * ch_h * SS)
        lw = max([i.width for i in imgs if i is not None] or [1])
        # a line drawn taller than the nominal line (bigger first character, slant,
        # tilt) keeps all of its ink: its slot grows instead of cutting it off
        rows = [max(lh, im.height) if im is not None else lh for im in imgs]
        H = sum(rows) + gap * (len(ls) - 1)
        M = Image.new('L', (max(lw, 1), max(H, 1)), 0)
        al = op.get('align', 'center')
        yk = 0
        for k, im in enumerate(imgs):
            if im is not None:
                xo = 0 if al == 'left' else (lw - im.width if al == 'right' else (lw - im.width) // 2)
                M.paste(im, (xo, yk + (rows[k] - im.height) // 2))
            yk += rows[k] + gap
        if op.get('scale_x'):
            # expanded or condensed lettering, as the original's
            M = M.resize((max(1, int(M.width * op['scale_x'])), M.height), Image.LANCZOS)
        if M.width > aw and op.get('squeeze', True):
            # too wide: narrow it, as a letterer would condense, before shrinking
            sx = max(op.get('min_scale_x', 0.7), aw / M.width)
            M = M.resize((max(1, int(M.width * sx)), M.height), Image.LANCZOS)
        s = min(1.0, ah / M.height, aw / M.width) if op.get('fit', True) else 1.0
        if s < 1:
            M = M.resize((max(1, int(M.width * s)), max(1, int(M.height * s))), Image.LANCZOS)
        tw, th = M.size
        va = op.get('valign', 'middle')
        ox = px * SS + (0 if al == 'left' else (aw - tw if al == 'right' else (aw - tw) // 2))
        oy = py * SS + (0 if va == 'top' else (ah - th if va == 'bottom' else (ah - th) // 2))
        mask = Image.new('L', (bw, bh), 0)
        mask.paste(M, (int(ox), int(oy)))
        m = np.asarray(mask).astype(np.float32) / 255
        _check_loss(op, float(np.asarray(M).astype(np.float32).sum() / 255), float(m.sum()), 'outside the box')
        crisp = op.get('crisp', 16)
        if crisp and ch_h * s < crisp and m.shape[0] % SS == 0 and m.shape[1] % SS == 0:
            # small lettering is drawn pixel by pixel, the way the originals were:
            # whole pixels on or off, so thin strokes do not turn into grey mush
            h_, w_ = m.shape[0] // SS, m.shape[1] // SS
            cov = m.reshape(h_, SS, w_, SS).mean((1, 3))
            on = cov > op.get('crisp_cut', 0.38)
            # a thin stroke that falls between pixels: keep its strongest pixel in
            # each row and column it crosses, so it never drops out of the character
            weak = (cov > 0.12) & ~on
            if weak.any():
                lab, n = _label8(cov > 0.12)
                for k in range(1, n + 1):
                    comp = lab == k
                    if not (on & comp).any():
                        c = np.where(comp, cov, 0)
                        on |= (c >= c.max(1, keepdims=True)) & comp & (c > 0.2)
            m = np.kron(on.astype(np.float32), np.ones((SS, SS), np.float32))
    if op.get('stencil'):
        m = _stencil(m, op['stencil'] * SS, op.get('stencil_every', 0.5), rng)
    if op.get('distress'):
        small = min(1.0, max(0.0, (18 - ch_h) / 8))
        LAST_HAND['_distress'] = op['distress'] * (1 - 0.7 * small)
        m = _distress(m, op['distress'] * (1 - 0.7 * small), op.get('distress_scale', 2.0), rng)
    dens = np.ones_like(m)
    if op.get('ink_var'):
        # typewriter or stamp: uneven ink
        dens = np.clip(1 - op['ink_var'] * _noise(m.shape, 3 * SS, rng), 0.35, 1)
    return m, dens


def _stencil(m, gap, every, rng):
    """Cut bridges across strokes: at the middle of each long horizontal and
    vertical run a gap is left, like the ties of a stencil plate."""
    b = m > 0.5
    out = m.copy()
    h, w = b.shape
    g = max(1, int(gap))
    # vertical strokes: tall runs in a column get a horizontal cut
    for axis in (0, 1):
        bb = b if axis == 0 else b.T
        o = out if axis == 0 else out.T
        hh, ww = bb.shape
        step = max(g * 3, int(ww * 0.03))
        for x in range(0, ww, 1):
            col = bb[:, x]
            if not col.any():
                continue
            d = np.diff(np.concatenate([[0], col.astype(np.int8), [0]]))
            starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
            for s, e in zip(starts, ends):
                if e - s > hh * every:
                    c = (s + e) // 2
                    o[c - g // 2:c + g - g // 2, x] = 0
    return out


def _noise(shape, scale, rng):
    h, w = shape
    sh, sw = max(2, int(h / scale)), max(2, int(w / scale))
    n = rng.random((sh, sw)).astype(np.float32)
    return np.asarray(Image.fromarray((n * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32) / 255


def _distress(m, amount, scale, rng):
    n = 0.6 * _noise(m.shape, scale * SS * 2, rng) + 0.4 * _noise(m.shape, scale * SS * 0.6, rng)
    return m * (n > amount * 0.7).astype(np.float32)


def _down(a):
    h, w = a.shape[:2]
    return a.reshape(h // SS, SS, w // SS, SS, *a.shape[2:]).mean((1, 3))


def _blurf(a, r):
    if r <= 0:
        return a
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


def ctext(img, op, fonts, store, rng):
    global _LAST_CH_H
    _LAST_CH_H = None
    P = 0
    if not op.get('arc') and not op.get('quad'):
        # room around the box for the outline, glow and shadow
        if op.get('outline'):
            P = max(P, op['outline']['width'] + 1)
        if op.get('glow'):
            P = max(P, op['glow'].get('radius', 3) * 2)
        if op.get('shadow'):
            s = op['shadow']
            P = max(P, abs(s.get('dx', 1)) + abs(s.get('dy', 1)) + s.get('blur', 0) * 2)
        P = int(math.ceil(P))
        if op.get('hand'):
            # small pixel lettering may stand a pixel or two past a tight box
            P = max(P, 2)
    if P:
        b = op['box']
        pad = op.get('pad', 1)
        pad = [pad + P, pad + P] if not isinstance(pad, list) else [pad[0] + P, pad[1] + P]
        op = dict(op, box=[b[0] - P, b[1] - P, b[2] + P, b[3] + P], pad=pad, _slack=P)
    x0, y0, x1, y1 = op['box']
    m_ss, dens_ss = _glyph_mask(op, fonts, op['box'], rng)
    m = _down(m_ss)
    dens = _down(dens_ss)
    h, w = m.shape
    # fill colour per pixel
    fill = op.get('fill', '#000000')
    yy = np.linspace(0, 1, h)[:, None, None]
    ys = np.nonzero(m.sum(1) > 0.01)[0]
    if len(ys):
        t = np.clip((np.arange(h) - ys.min()) / max(1, ys.max() - ys.min()), 0, 1)[:, None, None]
    else:
        t = yy
    noise_amt = op.get('noise', 0)
    if isinstance(fill, str) and fill.startswith('ink:'):
        c = store[fill[4:]]
        rgb = c['top'] * (1 - t) + c['bottom'] * t
        rgb = np.broadcast_to(rgb, (h, w, 3)).copy()
        lum = _noise((h, w), op.get('ink_grain', 1.5), rng) - 0.5
        amt = op.get('ink_noise', 0.8)
        if op.get('hand') and _LAST_CH_H:
            amt *= min(1.0, max(0.35, _LAST_CH_H / 20))
        rgb += lum[..., None] * 2 * c['std'].mean() * amt
    elif isinstance(fill, dict) and 'grad' in fill:
        a_, b_ = np.array(_col(fill['grad'][0])[:3], np.float32), np.array(_col(fill['grad'][1])[:3], np.float32)
        rgb = np.broadcast_to(a_ * (1 - t) + b_ * t, (h, w, 3)).copy()
    else:
        rgb = np.broadcast_to(np.array(_col(fill)[:3], np.float32), (h, w, 3)).copy()
    if noise_amt:
        rgb *= (1 + (rng.random((h, w, 1)) - 0.5) * noise_amt)
    if op.get('bevel'):
        hm = _blurf(m, 1.0)
        gy, gx = np.gradient(hm)
        light = (-gx - gy) * op['bevel'] * 400
        rgb = rgb + light[..., None]
    if op.get('cracks'):
        # shattered lettering (glass): thin dark cracks across the fill, broken
        # lines that run from edge to edge of the strokes
        ck = op['cracks']
        cm = Image.new('L', (w * SS, h * SS), 0)
        dr = ImageDraw.Draw(cm)
        inside = np.argwhere(m > 0.5)
        if len(inside):
            for _ in range(int(ck.get('count', 14))):
                y, x = inside[rng.integers(len(inside))] * SS + SS // 2
                ang = rng.uniform(0, math.pi)
                for sgn in (1, -1):
                    px_, py_, a_ = float(x), float(y), ang
                    pts = [(px_, py_)]
                    for _k in range(int(ck.get('segments', 3))):
                        a_ += rng.normal(0, 0.5)
                        L = rng.uniform(0.06, 0.16) * max(w, h) * SS
                        px_ += sgn * L * math.cos(a_); py_ += sgn * L * math.sin(a_)
                        pts.append((px_, py_))
                    dr.line(pts, fill=255, width=max(1, int(ck.get('width', 0.9) * SS)))
        crack = _down(np.asarray(cm).astype(np.float32) / 255)
        cc = np.array(_col(ck.get('color', '#101010'))[:3], np.float32)
        rgb = rgb * (1 - crack[..., None]) + cc * crack[..., None]
        if ck.get('shade'):
            # the facets are not all equally lit
            sh = _blurf(_noise((h, w), 6, rng), 1.0)
            rgb = rgb * (1 - ck['shade'] * sh[..., None])
    alpha = m * dens
    layers = []  # (rgb, alpha) bottom to top
    if op.get('glow'):
        g = op['glow']
        ga = _blurf(m, g.get('radius', 3)) * g.get('strength', 1.5)
        layers.append((np.broadcast_to(np.array(_col(g['color'])[:3], np.float32), (h, w, 3)), np.clip(ga, 0, 1)))
    if op.get('shadow'):
        s = op['shadow']
        sm = np.roll(np.roll(m, s.get('dy', 1), 0), s.get('dx', 1), 1)
        sm = _blurf(sm, s.get('blur', 0)) * s.get('opacity', 1.0)
        layers.append((np.broadcast_to(np.array(_col(s.get('color', '#000000'))[:3], np.float32), (h, w, 3)), sm))
    if op.get('outline'):
        o = op['outline']
        k = int(round(o['width'] * SS)) * 2 + 1
        om = np.asarray(Image.fromarray((m_ss * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(k))).astype(np.float32) / 255
        layers.append((np.broadcast_to(np.array(_col(o['color'])[:3], np.float32), (h, w, 3)), _down(om)))
    layers.append((rgb, alpha))
    # composite onto a transparent layer of the box size
    out_rgb = np.zeros((h, w, 3), np.float32)
    out_a = np.zeros((h, w), np.float32)
    for c, a in layers:
        a = np.clip(a, 0, 1)
        na = a + out_a * (1 - a)
        out_rgb = (c * a[..., None] + out_rgb * (out_a * (1 - a))[..., None]) / np.maximum(na, 1e-6)[..., None]
        out_a = na
    if op.get('blur'):
        r = op['blur']
        pre = Image.fromarray(np.clip(out_rgb, 0, 255).astype(np.uint8))
        out_rgb = np.asarray(pre.filter(ImageFilter.GaussianBlur(r))).astype(np.float32)
        out_a = _blurf(out_a, r)
    out_a *= op.get('opacity', 1.0)
    layer = Image.fromarray(np.dstack([np.clip(out_rgb, 0, 255), np.clip(out_a * 255, 0, 255)]).astype(np.uint8), 'RGBA')
    ink0 = float(np.asarray(layer)[..., 3].astype(np.float64).sum() / 255)
    if op.get('angle') and not op.get('quad') and not op.get('arc'):
        # turned text (a sign read sideways) may be laid out in a box that only fits
        # the picture once turned: turn it on a canvas with room all round first
        M = int(max(layer.size)) + 4
        big = Image.new('RGBA', (img.width + 2 * M, img.height + 2 * M), (0, 0, 0, 0))
        big.paste(layer, (int(x0) + M, int(y0) + M))
        big = big.rotate(op['angle'], resample=Image.BICUBIC, center=((x0 + x1) / 2 + M, (y0 + y1) / 2 + M))
        full = big.crop((M, M, M + img.width, M + img.height))
        _check_loss(op, ink0, float(np.asarray(full)[..., 3].astype(np.float64).sum() / 255), 'turned past the picture edge')
    else:
        full = Image.new('RGBA', img.size, (0, 0, 0, 0))
        full.paste(layer, (int(x0), int(y0)))
        _check_loss(op, ink0, float(np.asarray(full)[..., 3].astype(np.float64).sum() / 255), 'past the picture edge')
        if op.get('angle'):
            full = full.rotate(op['angle'], resample=Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
            _check_loss(op, ink0, float(np.asarray(full)[..., 3].astype(np.float64).sum() / 255), 'turned past the picture edge')
    if op.get('quad'):
        full = _warp(full, op['box'], op['quad'])
    if op.get('arc'):
        _arc_check(op, np.asarray(layer)[..., 3] > 127, int(x0), int(y0), img.size)
        full = _arcwarp(full, op['box'], op['arc'])
    if op.get('blend') == 'multiply':
        base = np.asarray(img).astype(np.float32)
        la = np.asarray(full).astype(np.float32)
        a = la[..., 3:4] / 255
        mul = base[..., :3] * la[..., :3] / 255
        base[..., :3] = base[..., :3] * (1 - a) + mul * a
        img.paste(Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), 'RGBA'))
    else:
        img.alpha_composite(full)
    fa = np.asarray(full)[..., 3] > 127
    if fa.any() and not op.get('under_text'):
        # (a faint watermark meant to lie under the writing is left out)
        TEXT_DRAWN.append((op.get('text', ''), fa, np.asarray(img)[fa].astype(np.int16)))


# text laid in the current picture: (text, mask, pixels), so a later step that paints
# over it can be caught
TEXT_DRAWN = []


# strokes the lettering lost on the way into the picture: (text, share lost, where)
GLYPH_LOSS = []


def _label8(b):
    """Connected parts of a bool array (8-neighbour): (labels, count)."""
    lab = np.zeros(b.shape, np.int32)
    n = 0
    h, w = b.shape
    for y0, x0 in zip(*np.nonzero(b)):
        if lab[y0, x0]:
            continue
        n += 1
        st = [(y0, x0)]
        lab[y0, x0] = n
        while st:
            y, x = st.pop()
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < h and 0 <= xx < w and b[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = n
                        st.append((yy, xx))
    return lab, n


def _check_loss(op, before, after, why, tol=0.01):
    if before > 0 and after < before * (1 - tol) - 2:
        GLYPH_LOSS.append((op.get('text', ''), round(1 - after / before, 3), why))


def _arc_check(op, ink, lx, ly, size):
    """Ink of the straight text that the arc would place outside its band or
    outside the picture: the arc warp drops it."""
    x0, y0, x1, y1 = op['box']
    arc = op['arc']
    ys, xs = np.nonzero(ink)
    if not len(ys):
        return
    sx, sy = xs + lx, ys + ly
    inband = (sx >= x0) & (sx < x1 - 1) & (sy >= y0) & (sy < y1 - 1)
    ang = np.radians(arc['a0'] + (sx - x0) / (x1 - x0) * (arc['a1'] - arc['a0']))
    rad = arc['r'] + ((y0 + y1) / 2 - sy) * (-1 if arc.get('inner') else 1)
    dx, dy = arc['cx'] + rad * np.sin(ang), arc['cy'] - rad * np.cos(ang)
    inpic = (dx >= 0) & (dx < size[0]) & (dy >= 0) & (dy < size[1])
    _check_loss(op, float(len(ys)), float((inband & inpic).sum()), 'outside the arc band or picture')


def _arcwarp(full, box, arc):
    """Bend the straight text in box along a circle: arc = {cx, cy, r, a0, a1}
    (degrees, 0 = up, clockwise); the box's vertical middle lands on radius r,
    its top toward the outside."""
    x0, y0, x1, y1 = box
    src = np.asarray(full).astype(np.float32)
    H, W = src.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx, dy = xx - arc['cx'], yy - arc['cy']
    rad = np.sqrt(dx * dx + dy * dy)
    ang = np.degrees(np.arctan2(dx, -dy))
    a0, a1 = arc['a0'], arc['a1']
    amid = (a0 + a1) / 2
    ang = (ang - amid + 180) % 360 - 180 + amid
    sx = x0 + (ang - a0) / (a1 - a0) * (x1 - x0)
    sy = (y0 + y1) / 2 + (rad - arc['r']) * (1 if arc.get('inner') else -1)
    ok = (sx >= x0) & (sx < x1 - 1) & (sy >= y0) & (sy < y1 - 1)
    sx = np.clip(sx, 0, W - 2); sy = np.clip(sy, 0, H - 2)
    ix, iy = sx.astype(int), sy.astype(int)
    fx, fy = (sx - ix)[..., None], (sy - iy)[..., None]
    out = (src[iy, ix] * (1 - fx) * (1 - fy) + src[iy, ix + 1] * fx * (1 - fy)
           + src[iy + 1, ix] * (1 - fx) * fy + src[iy + 1, ix + 1] * fx * fy)
    out[~ok] = 0
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), 'RGBA')


def _warp(layer, box, quad):
    """Map the box rectangle onto quad (four corners: tl, tr, br, bl)."""
    x0, y0, x1, y1 = box
    src = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    # PIL's PERSPECTIVE maps output -> input, so solve for quad -> box
    A, B = [], []
    for (X, Y), (u, v) in zip(quad, src):
        A.append([X, Y, 1, 0, 0, 0, -u * X, -u * Y]); B.append(u)
        A.append([0, 0, 0, X, Y, 1, -v * X, -v * Y]); B.append(v)
    coef = np.linalg.solve(np.array(A, np.float64), np.array(B, np.float64))
    return layer.transform(layer.size, Image.PERSPECTIVE, tuple(coef), Image.BICUBIC)


def run(img, op, fonts, store, rng):
    kind = op['op']
    if kind in ('capture', 'inpaint') and 'box' in op:
        b = op['box']
        op = dict(op, box=[max(0, b[0]), max(0, b[1]), min(img.width, b[2]), min(img.height, b[3])])
    if kind == 'capture':
        capture(img, op, store)
    elif kind == 'inpaint':
        inpaint(img, op, store, rng)
    elif kind == 'ctext':
        ctext(img, op, fonts, store, np.random.default_rng(op.get('seed', 13)))
    elif kind == 'frame':
        frame(img, op, store, np.random.default_rng(op.get('seed', 17)))
    else:
        return False
    return True


def frame(img, op, store, rng):
    """Rubber-stamp border: a rounded rectangle outline of size op['size'] centred
    on op['center'], turned by op['angle'] degrees, with worn ink (distress)."""
    ss = 4
    cx, cy = op['center']
    w, h = op['size']
    lw = op.get('width', 2)
    D = int(math.hypot(w, h) + 4 * lw) + 4
    lay = Image.new('L', (D * ss, D * ss), 0)
    d = ImageDraw.Draw(lay)
    x0, y0 = (D - w) / 2 * ss, (D - h) / 2 * ss
    d.rounded_rectangle([x0, y0, x0 + w * ss, y0 + h * ss], radius=op.get('radius', 3) * ss,
                        outline=255, width=max(1, int(lw * ss)))
    lay = lay.rotate(op.get('angle', 0), resample=Image.BICUBIC)
    lay = lay.resize((D, D), Image.LANCZOS)
    m = np.asarray(lay).astype(np.float32) / 255
    if op.get('distress'):
        m = m * (rng.random(m.shape) > op['distress'])
    spec = op.get('color', '#c02020')
    col = store[spec[4:]]['top'] if spec.startswith('ink:') else _col(spec)
    a = np.asarray(img).astype(np.float32).copy()
    X0, Y0 = int(round(cx - D / 2)), int(round(cy - D / 2))
    for yy in range(D):
        Y = Y0 + yy
        if not 0 <= Y < a.shape[0]:
            continue
        xs = slice(max(0, X0), min(a.shape[1], X0 + D))
        mm = m[yy, xs.start - X0:xs.stop - X0][:, None] * op.get('opacity', 0.9)
        if op.get('blend') == 'multiply':
            tgt = a[Y, xs, :3] * (np.array(col[:3]) / 255)
        else:
            tgt = np.array(col[:3], np.float32)
        a[Y, xs, :3] = a[Y, xs, :3] * (1 - mm) + tgt * mm
    img.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), img.mode))
