"""DXT1/3/5 decoding for inspecting game textures."""
import numpy as np


def _565(c):
    r = ((c >> 11) & 31) * 255 // 31
    g = ((c >> 5) & 63) * 255 // 63
    b = (c & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.int32)


def _colour_blocks(blk, dxt1):
    c0 = blk[:, 0].astype(np.int32) | (blk[:, 1].astype(np.int32) << 8)
    c1 = blk[:, 2].astype(np.int32) | (blk[:, 3].astype(np.int32) << 8)
    p0, p1 = _565(c0), _565(c1)
    four = (c0 > c1) | (not dxt1)
    p2 = np.where(four[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    p3 = np.where(four[:, None], (p0 + 2 * p1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], 1)
    bits = blk[:, 4:8].astype(np.uint32)
    bits = bits[:, 0] | (bits[:, 1] << 8) | (bits[:, 2] << 16) | (bits[:, 3] << 24)
    idx = np.stack([(bits >> (2 * i)) & 3 for i in range(16)], 1)
    rgb = np.take_along_axis(pal, idx[:, :, None].astype(np.int64), 1)
    alpha = np.where(dxt1 & ~four[:, None] & (idx == 3), 0, 255)
    return rgb, alpha


def decode(data, w, h, fmt):
    """fmt: 3 DXT1, 7 DXT3, 8 DXT5. Returns HxWx4 uint8."""
    bw, bh = max(1, w // 4), max(1, h // 4)
    n = bw * bh
    if fmt == 3:
        blk = np.frombuffer(data, np.uint8)[:n * 8].reshape(n, 8)
        rgb, a = _colour_blocks(blk, True)
    else:
        blk = np.frombuffer(data, np.uint8)[:n * 16].reshape(n, 16)
        rgb, _ = _colour_blocks(blk[:, 8:], False)
        if fmt == 7:
            ab = blk[:, :8]
            a = np.stack([((ab[:, i // 2] >> (4 * (i % 2))) & 15) * 17 for i in range(16)], 1)
        else:
            a0 = blk[:, 0].astype(np.int32); a1 = blk[:, 1].astype(np.int32)
            lut = [a0, a1]
            if True:
                hi = a0 > a1
                for k in range(1, 7):
                    lut.append(np.where(hi, ((7 - k) * a0 + k * a1) // 7,
                                        np.where(k < 5, ((5 - k) * a0 + k * a1) // 5, 0 if k == 5 else 255)))
            lut = np.stack(lut[:8], 1)
            bits = np.zeros(n, dtype=np.uint64)
            for i in range(6):
                bits |= blk[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
            idx = np.stack([(bits >> np.uint64(3 * i)) & np.uint64(7) for i in range(16)], 1).astype(np.int64)
            a = np.take_along_axis(lut, idx, 1)
    img = np.concatenate([rgb, np.asarray(a)[:, :, None]], -1).astype(np.uint8)
    img = img.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return img[:h, :w]
