"""Read Texture exports from UE2 packages: list them, dump mip 0 as PNG,
and replace the pixel data of a texture in place (same size and format)."""
import argparse
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from upkg import Package, Reader, read_props  # noqa: E402
import dxt  # noqa: E402

FORMATS = {0: 'P8', 3: 'DXT1', 5: 'RGBA8', 7: 'DXT3', 8: 'DXT5'}


def mip_size(fmt, w, h):
    if fmt == 3:
        return max(1, w // 4) * max(1, h // 4) * 8
    if fmt in (7, 8):
        return max(1, w // 4) * max(1, h // 4) * 16
    if fmt == 5:
        return w * h * 4
    return w * h


def texture_info(pkg, i):
    """Props and the mip table of export i (0-based)."""
    e = pkg.exports[i]
    r = Reader(pkg.data, e['offset'])
    props = read_props(pkg, r)
    pv = {p['name']: p['value'] for p in props}
    mips = []
    n = r.u8()
    for _ in range(n):
        if pkg.version >= 63:
            r.i32()  # absolute offset of the end of this mip's data
        size = r.idx()
        mips.append(dict(pos=r.p, size=size))
        r.p += size
        w, h = r.i32(), r.i32()
        r.u8(); r.u8()
        mips[-1].update(w=w, h=h)
    return dict(props=pv, mips=mips, fmt=pv.get('Format', 0))


def palette(pkg, ref):
    e = pkg.exports[ref - 1]
    r = Reader(pkg.data, e['offset'])
    read_props(pkg, r)
    n = r.idx()
    return np.frombuffer(pkg.data[r.p:r.p + n * 4], np.uint8).reshape(n, 4)


def decode(pkg, i, mip=0):
    t = texture_info(pkg, i)
    m = t['mips'][mip]
    raw = pkg.data[m['pos']:m['pos'] + m['size']]
    fmt, w, h = t['fmt'], m['w'], m['h']
    if fmt in (3, 7, 8):
        return dxt.decode(raw, w, h, fmt)
    if fmt == 5:
        a = np.frombuffer(raw, np.uint8).reshape(h, w, 4)
        return a[:, :, [2, 1, 0, 3]]
    if fmt == 0 and t['props'].get('Palette'):
        pal = palette(pkg, t['props']['Palette'])
        return pal[np.frombuffer(raw, np.uint8).reshape(h, w)]
    return None


def textures(pkg):
    for i, e in enumerate(pkg.exports):
        if pkg.class_name(e) == 'Texture':
            yield i


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('package')
    ap.add_argument('--dump', help='folder for PNG files')
    a = ap.parse_args()
    pkg = Package(a.package)
    for i in textures(pkg):
        t = texture_info(pkg, i)
        m = t['mips'][0] if t['mips'] else {}
        name = pkg.full_name(i + 1)
        print(name, FORMATS.get(t['fmt'], t['fmt']), m.get('w'), m.get('h'), len(t['mips']))
        if a.dump:
            img = decode(pkg, i)
            if img is not None:
                Path(a.dump).mkdir(parents=True, exist_ok=True)
                Image.fromarray(img, 'RGBA').save(Path(a.dump) / f'{name}.png')


if __name__ == '__main__':
    main()
