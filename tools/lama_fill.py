"""Fill a hole in a picture with the LaMa inpainting network (ONNX).

Run with a Python that has onnxruntime: lama_fill.py in.npz out.npy
in.npz holds img (H, W, 3 float 0-255) and mask (H, W bool)."""
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

MODEL = Path(__file__).resolve().parent.parent / 'work' / 'models' / 'lama_fp32.onnx'


def run(img, mask):
    h, w = mask.shape
    a = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((512, 512), Image.BICUBIC)
    m = Image.fromarray((mask * 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR)
    x = np.asarray(a).astype(np.float32).transpose(2, 0, 1)[None] / 255
    mm = (np.asarray(m) > 0).astype(np.float32)[None, None]
    providers = [p for p in ('CUDAExecutionProvider', 'CPUExecutionProvider') if p in ort.get_available_providers()]
    out = ort.InferenceSession(str(MODEL), providers=providers).run(None, {'image': x, 'mask': mm})[0][0]
    out = out.transpose(1, 2, 0)
    if out.max() <= 1.5:
        out = out * 255
    return np.asarray(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)).astype(np.float32)


if __name__ == '__main__':
    d = np.load(sys.argv[1])
    np.save(sys.argv[2], run(d['img'], d['mask']))
