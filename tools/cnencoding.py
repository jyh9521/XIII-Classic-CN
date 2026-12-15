"""Two-byte encoding the engine carries for every non-ASCII character.

XIII is an ANSI build: strings are bytes and the font is indexed by byte. Each character outside
ASCII becomes a pair, lead 0x80-0xBF then trail 0xC0-0xFF, so the plugin can size either byte on
its own (lead = whole glyph, trail = zero). Neither range contains a-z, quotes or separators, so
Caps, the ini parser and the wrap code leave them alone. Glyph i is lead 0x80 + i // 64 and
trail 0xC0 + i % 64, so 4096 glyphs at most.
"""
import json

LEAD0, TRAIL0, SPAN = 0x80, 0xC0, 64
MAX_GLYPHS = SPAN * SPAN


class GlyphTable:
    def __init__(self, chars):
        chars = list(dict.fromkeys(chars))
        if len(chars) > MAX_GLYPHS:
            raise ValueError(f'{len(chars)} glyphs exceed the {MAX_GLYPHS} the encoding can address')
        self.chars = chars
        self.index = {c: i for i, c in enumerate(chars)}

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as f:
            return cls(json.load(f)['chars'])

    def extended(self, chars):
        """Append-only, so a glyph keeps its bytes across builds and saved strings stay readable."""
        new = sorted(set(chars) - set(self.chars))
        return GlyphTable(self.chars + new)

    def save(self, path):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'chars': ''.join(self.chars)}, f, ensure_ascii=False)

    def encode(self, text):
        out = bytearray()
        for ch in text:
            o = ord(ch)
            if o < 0x80:
                out.append(o)
                continue
            i = self.index.get(ch)
            if i is None:
                raise KeyError(f'character {ch!r} (U+{o:04X}) has no glyph')
            out += bytes((LEAD0 + i // SPAN, TRAIL0 + i % SPAN))
        return bytes(out)

    def decode(self, data):
        out, i = [], 0
        while i < len(data):
            b = data[i]
            if b < 0x80:
                out.append(chr(b)); i += 1
            elif LEAD0 <= b < TRAIL0 and i + 1 < len(data) and data[i + 1] >= TRAIL0:
                out.append(self.chars[(b - LEAD0) * SPAN + data[i + 1] - TRAIL0]); i += 2
            else:
                out.append('�'); i += 1
        return ''.join(out)
