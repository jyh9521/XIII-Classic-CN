"""Render the glyph table into DXT5 atlases inside a texture package, plus the plugin's metrics.

Output:
  <out>/system/XIIIChinese.u                 textures Glyphs0..N, 1024x1024 DXT5, white + alpha
  <out>/system/plugins/XIIIChinese/glyphs.dat metrics the plugin reads

Usage: python build_font.py glyphs.json font.ttf out_dir
"""
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).parent))
from cnencoding import GlyphTable  # noqa: E402
from upkg import write_idx  # noqa: E402

CELL = 64            # texels per glyph cell
TEX = 1024           # atlas size
COLS = TEX // CELL   # 16
PER_TEX = COLS * COLS
EM = 54              # rendered em size inside the cell, leaves room for the outline
OUTLINE = 2          # dark rim so white text reads on bright panels, like the stock fonts


def is_wide(ch):
    o = ord(ch)
    return (0x2E80 <= o <= 0x9FFF or 0xF900 <= o <= 0xFAFF or 0xFF00 <= o <= 0xFF60
            or 0x3000 <= o <= 0x303F or 0xFE30 <= o <= 0xFE4F or o in (0x2014, 0x2026, 0x201C, 0x201D, 0x2018, 0x2019, 0x00B7))


def render_cells(chars, font_path):
    font = ImageFont.truetype(str(font_path), EM)
    asc, desc = font.getmetrics()
    cells, advances = [], []
    for ch in chars:
        img = Image.new('L', (CELL, CELL), 0)
        d = ImageDraw.Draw(img)
        # Centre the em box vertically: the stock fonts' VSize spans ascender to descender.
        y = (CELL - (asc + desc)) // 2
        if is_wide(ch):
            w = EM
            x = (CELL - w) // 2
        else:
            w = max(1, int(round(font.getlength(ch))))
            x = (CELL - w) // 2
        d.text((x, y), ch, font=font, fill=255)
        cells.append(np.asarray(img, dtype=np.uint8))
        # Advance in 1/64 of the cell, the unit the plugin scales by the font's height.
        adv = CELL if is_wide(ch) else min(CELL, w + 6)
        advances.append(adv)
    return cells, advances


def dxt5(rgba_alpha):
    """Encode a white image with the given alpha plane as DXT5 (BC3)."""
    h, w = rgba_alpha.shape
    a = rgba_alpha.reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(-1, 16).astype(np.int32)
    a0 = a.max(axis=1)
    a1 = a.min(axis=1)
    span = np.maximum(a0 - a1, 1)
    k = np.rint((a0[:, None] - a) * 7 / span[:, None]).astype(np.int32)  # 0 at a0 .. 7 at a1
    k = np.clip(k, 0, 7)
    idx = np.where(k == 0, 0, np.where(k == 7, 1, k + 1))
    flat = a0 == a1
    idx[flat] = 0
    bits = np.zeros(len(a), dtype=np.uint64)
    for p in range(16):
        bits |= idx[:, p].astype(np.uint64) << np.uint64(3 * p)
    out = np.zeros((len(a), 16), dtype=np.uint8)
    out[:, 0] = a0
    out[:, 1] = a1
    for b in range(6):
        out[:, 2 + b] = ((bits >> np.uint64(8 * b)) & np.uint64(0xFF)).astype(np.uint8)
    out[:, 8:12] = 0xFF            # colour endpoints both white (565 0xFFFF)
    out[:, 12:16] = 0              # every texel takes endpoint 0
    return out.tobytes()


def add_outline(alpha):
    """Dilate the glyph and keep the rim at half strength: a soft dark edge is not possible with
    a white-only texture, so the rim is drawn by the plugin as a shadow pass instead. Here the
    glyph only gets a 1 texel grow so thin strokes survive downscaling."""
    a = alpha.astype(np.int32)
    g = a.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            g = np.maximum(g, np.roll(np.roll(a, dy, 0), dx, 1) * 3 // 4)
    return np.clip(g, 0, 255).astype(np.uint8)


class PackageWriter:
    """Writes a version 100 / licensee 58 package holding only Engine.Texture exports."""

    def __init__(self):
        self.names = ['None', 'bAlphaTexture', 'VSize', 'Format', 'VBits', 'USize', 'UClamp', 'VClamp',
                      'UBits', 'Package', 'Texture', 'Class', 'Core', 'Engine']
        self.textures = []

    def name(self, n):
        if n not in self.names:
            self.names.append(n)
        return self.names.index(n)

    def add_texture(self, name, usize, vsize, fmt, data):
        self.name(name)
        self.textures.append((name, usize, vsize, fmt, data))

    def _props(self, usize, vsize, fmt):
        ubits, vbits = usize.bit_length() - 1, vsize.bit_length() - 1
        out = bytearray()
        out += write_idx(self.name('bAlphaTexture')) + bytes([0x83])
        out += write_idx(self.name('Format')) + bytes([0x01, fmt])
        out += write_idx(self.name('UBits')) + bytes([0x01, ubits])
        out += write_idx(self.name('VBits')) + bytes([0x01, vbits])
        for n, v in (('USize', usize), ('VSize', vsize), ('UClamp', usize), ('VClamp', vsize)):
            out += write_idx(self.name(n)) + bytes([0x22]) + struct.pack('<i', v)
        out += write_idx(self.name('None'))
        return bytes(out)

    def save(self, path):
        # Imports, as the stock texture packages list them: Core, Engine, Engine.Texture, Core.Package.
        for n in ('Core', 'Engine', 'Texture', 'Package', 'Class'):
            self.name(n)
        imports = [
            ('Core', 'Package', 0, 'Engine'),     # -1
            ('Core', 'Class', -1, 'Texture'),     # -2
            ('Core', 'Package', 0, 'Core'),       # -3
        ]
        header_size = 4 + 4 + 4 + 4 * 6 + 16 + 4 + 8
        body = bytearray()
        exports = []
        cursor = header_size
        for name, usize, vsize, fmt, data in self.textures:
            props = self._props(usize, vsize, fmt)
            start = cursor + len(body)
            native = bytearray(write_idx(1))
            data_start = start + len(props) + len(native) + 4 + len(write_idx(len(data)))
            native += struct.pack('<i', data_start + len(data))
            native += write_idx(len(data)) + data
            native += struct.pack('<iiBB', usize, vsize, usize.bit_length() - 1, vsize.bit_length() - 1)
            native += b'\0\0\0'
            blob = props + bytes(native)
            exports.append((name, start, len(blob)))
            body += blob
        name_off = header_size + len(body)
        names = bytearray()
        for n in self.names:
            enc = n.encode('latin-1') + b'\0'
            flags = 0x4070010 if n in ('None', 'Package', 'Class', 'Texture', 'Core', 'Engine') else 0x70010
            names += write_idx(len(enc)) + enc + struct.pack('<I', flags)
        import_off = name_off + len(names)
        imp = bytearray()
        for cp, cn, pk, on in imports:
            imp += write_idx(self.name(cp)) + write_idx(self.name(cn)) + struct.pack('<i', pk) + write_idx(self.name(on))
        export_off = import_off + len(imp)
        exp = bytearray()
        for name, off, size in exports:
            exp += write_idx(-2) + write_idx(0) + struct.pack('<i', 0) + write_idx(self.name(name))
            exp += struct.pack('<I', 0xF0004) + write_idx(size) + write_idx(off)
        header = struct.pack('<IHHI', 0x9E2A83C1, 100, 58, 1)
        header += struct.pack('<6I', len(self.names), name_off, len(exports), export_off, len(imports), import_off)
        header += bytes.fromhex('5843494e4c4f43414c495a4154494f4e')  # package GUID: fixed, deterministic
        header += struct.pack('<III', 1, len(exports), len(self.names))
        assert len(header) == header_size
        Path(path).write_bytes(header + body + names + imp + exp)


def main():
    table = GlyphTable.load(sys.argv[1])
    font_path = Path(sys.argv[2])
    out = Path(sys.argv[3])
    cells, advances = render_cells(table.chars, font_path)
    ntex = max(1, -(-len(cells) // PER_TEX))
    pkg = PackageWriter()
    for t in range(ntex):
        atlas = np.zeros((TEX, TEX), dtype=np.uint8)
        for j, cell in enumerate(cells[t * PER_TEX:(t + 1) * PER_TEX]):
            r, c = divmod(j, COLS)
            atlas[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL] = add_outline(cell)
        if '--preview' in sys.argv:
            Image.fromarray(atlas).save(out / f'preview_{t}.png')
        pkg.add_texture(f'Glyphs{t}', TEX, TEX, 8, dxt5(atlas))
    (out / 'system' / 'plugins' / 'XIIIChinese').mkdir(parents=True, exist_ok=True)
    pkg.save(out / 'system' / 'XIIIChinese.u')
    dat = bytearray(b'XCN1')
    dat += struct.pack('<6I', len(table.chars), CELL, COLS, PER_TEX, ntex, TEX)
    for ch, adv in zip(table.chars, advances):
        dat += struct.pack('<IB', ord(ch), adv)
    (out / 'system' / 'plugins' / 'XIIIChinese' / 'glyphs.dat').write_bytes(bytes(dat))
    print(f'{len(table.chars)} glyphs in {ntex} textures')


if __name__ == '__main__':
    main()
