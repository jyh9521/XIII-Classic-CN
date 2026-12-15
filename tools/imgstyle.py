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


def ink_mask(img, box, bg=None, tol=40, dilate=0, by=None):
    a = np.asarray(img).astype(np.float32)
    x0, y0, x1, y1 = box
    ref = _bg_colour(a, box, bg)
    reg = a[y0:y1, x0:x1, :3]
    if by == 'sat':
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
    m, ref = ink_mask(img, op['box'], op.get('bg'), op.get('tol', 40), 0, op.get('by'))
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


def _pullpush(reg, keep):
    """Fill the holes (keep == 0) by multi-scale averaging of the kept pixels."""
    h, w = keep.shape
    levels = [(reg * keep[..., None], keep.copy())]
    while min(levels[-1][1].shape) > 2:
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
        m, _ = ink_mask(img, op['box'], op.get('bg'), op.get('tol', 40), op.get('dilate', 1), op.get('by'))
    if op.get('ring'):
        # only inside an annulus (lettering along a circle)
        rg = op['ring']
        yy, xx = np.mgrid[y0:y1, x0:x1]
        rr = np.sqrt((xx - rg['cx']) ** 2 + (yy - rg['cy']) ** 2)
        m &= (rr >= rg['r0']) & (rr <= rg['r1'])
    if op.get('poly'):
        # only inside a polygon (lettering on a slanted band)
        pm = Image.new('L', (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(pm).polygon([(px - x0, py - y0) for px, py in op['poly']], fill=255)
        m &= np.asarray(pm) > 127
    for b in op.get('keep', []):
        # parts of the picture that overlap the lettering and must stay
        m[max(0, b[1] - y0):b[3] - y0, max(0, b[0] - x0):b[2] - x0] = False
    a = np.asarray(img).astype(np.float32).copy()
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
    full = _pullpush(a[Y0:Y1, X0:X1, :3], big_keep.astype(np.float32))
    reg = a[y0:y1, x0:x1, :3]
    keep = (~m).astype(np.float32)
    smooth = full[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0]
    grain = op.get('grain', 1.0)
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
        line_imgs.append(im.crop((bb[0], top, bb[2], bottom)))
        line_dens.append(dn.crop((bb[0], top, bb[2], bottom)))
    lw = max(i.width for i in line_imgs)
    lh = max(i.height for i in line_imgs)
    if not op.get('ink_height', True):
        lh = line_imgs[0].height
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
        for a, cx, cy in zip(rows, cols, ys_):
            if not len(cx):
                crops.append(np.zeros((size, 1), bool))
                continue
            # one vertical frame for every line: the ink rows of a full square character
            crops.append(a[size // 2 + t0:size // 2 + t1, cx.min():cx.max() + 1])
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
        if ch_h < 18:
            # strokes of about a pixel at 11 px, growing slowly with the size:
            # thicker strokes fill a small character in
            c = style.get('contrast', 1.0) if style.get('pen') == 'hbar' else 1.0
            px_w = 0.95 + max(0.0, ch_h - 11) * 0.15
            style['weight'] = min(style.get('weight', 0.1), px_w / (ch_h * c))
            style['min_frac'] = max(style.get('min_frac', 0.7), 0.85)
            style['wobble'] = style.get('wobble', 0) * (1 - 0.6 * f)
        style['_w'] = handletter.fit_weights(''.join(ls), max(6, int(round(ch_h))), style)
        imgs = [handletter.render_line(l, max(6, int(round(ch_h))), style, rng, SS)[0] if l.strip() else None for l in ls]
        lh = int(ch_h * SS)
        gap = int(gap_f * ch_h * SS)
        lw = max([i.width for i in imgs if i is not None] or [1])
        H = lh * len(ls) + gap * (len(ls) - 1)
        M = Image.new('L', (max(lw, 1), max(H, 1)), 0)
        al = op.get('align', 'center')
        for k, im in enumerate(imgs):
            if im is None:
                continue
            xo = 0 if al == 'left' else (lw - im.width if al == 'right' else (lw - im.width) // 2)
            M.paste(im, (xo, k * (lh + gap) + (lh - im.height) // 2))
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
        crisp = op.get('crisp', 16)
        if crisp and ch_h * s < crisp and m.shape[0] % SS == 0 and m.shape[1] % SS == 0:
            # small lettering is drawn pixel by pixel, the way the originals were:
            # whole pixels on or off, so thin strokes do not turn into grey mush
            h_, w_ = m.shape[0] // SS, m.shape[1] // SS
            cov = m.reshape(h_, SS, w_, SS).mean((1, 3))
            m = np.kron((cov > op.get('crisp_cut', 0.38)).astype(np.float32), np.ones((SS, SS), np.float32))
    if op.get('stencil'):
        m = _stencil(m, op['stencil'] * SS, op.get('stencil_every', 0.5), rng)
    if op.get('distress'):
        small = min(1.0, max(0.0, (18 - ch_h) / 8))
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
    full = Image.new('RGBA', img.size, (0, 0, 0, 0))
    full.paste(layer, (int(x0), int(y0)))
    if op.get('angle'):
        full = full.rotate(op['angle'], resample=Image.BICUBIC, center=((x0 + x1) / 2, (y0 + y1) / 2))
    if op.get('quad'):
        full = _warp(full, op['box'], op['quad'])
    if op.get('arc'):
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
