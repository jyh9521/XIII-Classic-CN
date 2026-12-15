"""Render the movie subtitles into the coverage bitmaps the plugin blends into each frame.

Input  locales/zh-CN/subtitles.json  {"cine01": [{"start": 4.0, "end": 7.0, "text": "...",
                                       "pos": "bottom"|"top"|<y>, "size": 22}, ...], ...}
Output <dist>/system/plugins/XIIIChinese/subtitles.dat (format in mongoose/source/chinese/subtitles.cpp)

Times are seconds from the start of the movie. Cues are drawn in movie pixels (640x480) and
scaled with the movie, so the text is sized for that.

Usage: python build_subtitles.py subtitles.json font.ttf dist
"""
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

MOVIE_W, MOVIE_H = 640, 480
MARGIN = 14
MAX_W = MOVIE_W - 2 * 40
OUTLINE = 2


CLOSE = '，。、；：？！）」』》”’…—'


def _greedy(para, font):
    lines, line = [], ''
    for ch in para:
        if font.getlength(line + ch) > MAX_W and line:
            # keep closing punctuation on the line it closes
            if ch in CLOSE:
                line += ch
                continue
            lines.append(line)
            line = ch
        else:
            line += ch
    lines.append(line)
    return lines


def wrap(text, font):
    """Lines no wider than MAX_W. A line that needs two rows is split at the
    punctuation mark that gives the most even rows, or else near the middle."""
    lines = []
    for para in text.split('\n'):
        if font.getlength(para) <= MAX_W:
            lines.append(para)
            continue
        best = None
        for i, ch in enumerate(para[:-1]):
            if ch in CLOSE and para[i + 1] not in CLOSE:
                a, b = para[:i + 1], para[i + 1:]
                wa, wb = font.getlength(a), font.getlength(b)
                if max(wa, wb) <= MAX_W and (best is None or max(wa, wb) < best[0]):
                    best = (max(wa, wb), a, b)
        if best and best[0] < MAX_W * 0.9 + 1:
            lines += [best[1], best[2]]
            continue
        total = font.getlength(para)
        if total <= 2 * MAX_W:
            # even split by width, never starting a row with closing punctuation
            half = total / 2
            acc = 0
            for i, ch in enumerate(para):
                acc += font.getlength(ch)
                if acc >= half:
                    j = i + 1
                    while j < len(para) and para[j] in CLOSE:
                        j += 1
                    a, b = para[:j], para[j:]
                    if font.getlength(a) <= MAX_W and font.getlength(b) <= MAX_W:
                        lines += [a, b] if b else [a]
                        break
            else:
                lines += _greedy(para, font)
            if acc >= half:
                continue
        lines += _greedy(para, font)
    return lines


def render(cue, font_path):
    size = cue.get('size', 22)
    font = ImageFont.truetype(str(font_path), size)
    lines = wrap(cue['text'], font)
    asc, desc = font.getmetrics()
    lh = asc + desc + 2
    w = int(max(font.getlength(l) for l in lines)) + 2 * OUTLINE + 2
    h = lh * len(lines) + 2 * OUTLINE
    img = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(img)
    for k, l in enumerate(lines):
        x = (w - font.getlength(l)) / 2
        d.text((x, OUTLINE + k * lh), l, font=font, fill=255)
    text = np.asarray(img)
    edge = np.asarray(img.filter(ImageFilter.MaxFilter(2 * OUTLINE + 1)))
    edge = np.maximum(edge, np.asarray(img.filter(ImageFilter.MaxFilter(2 * OUTLINE + 3))) // 2)
    x = (MOVIE_W - w) // 2
    pos = cue.get('pos', 'bottom')
    y = MOVIE_H - MARGIN - h if pos == 'bottom' else MARGIN if pos == 'top' else int(pos)
    return x, y, w, h, text.astype(np.uint8), edge.astype(np.uint8)


def main():
    spec = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    font = Path(sys.argv[2])
    out = Path(sys.argv[3]) / 'system' / 'plugins' / 'XIIIChinese' / 'subtitles.dat'
    movies = {k: v for k, v in spec.items() if not k.startswith('_')}
    data = bytearray(b'XSB1') + struct.pack('<I', len(movies))
    total = 0
    for name, cues in sorted(movies.items()):
        nb = name.lower().encode('ascii')
        data += struct.pack('<B', len(nb)) + nb + struct.pack('<I', len(cues))
        for cue in sorted(cues, key=lambda c: c['start']):
            if cue['end'] <= cue['start']:
                raise ValueError(f'{name}: cue ends before it starts: {cue}')
            x, y, w, h, text, edge = render(cue, font)
            data += struct.pack('<IIHHHH', round(cue['start'] * 1000), round(cue['end'] * 1000), x, y, w, h)
            data += text.tobytes() + edge.tobytes()
            total += 1
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(bytes(data))
    print(f'{total} subtitle cues for {len(movies)} movies')


if __name__ == '__main__':
    main()
