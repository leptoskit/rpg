"""Cut a scanned bark into upright strips whose edges all match.

A limb goes round on a whole number of strips. Any strip can stand beside any other, so the
skin in limbs.py can close at any girth with no visible join.
"""

import numpy as np
import OpenImageIO as oiio

from .limbs import STRIPS

SIZE = 2048
EDGE = 88  # Texels either side of a join that belong to the shared edge.


def half(a):
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


def calmest(height, rgb):
    """The column where the bark changes least across the join."""
    light = rgb.mean(-1)
    busy = sum(np.abs(np.roll(f, -1, 1) - f).mean(0) / np.abs(np.roll(f, -1, 1) - f).mean() for f in (height, light))
    # A shared edge repeats round the trunk. Avoid a dark or a pale one as well.
    drift = np.abs(light.mean(0) - light.mean()) / light.std()
    window = np.ones(2 * EDGE + 1) / (2 * EDGE + 1)
    wrap = lambda f: np.convolve(np.r_[f[-EDGE:], f, f[:EDGE]], window, "valid")
    return int(np.argmin(wrap(busy) + 2 * wrap(drift)))


def strips(out, source, name="mango_bark"):
    """Write `name`_{diff,nor_gl,arm}.png from the scan whose maps `source(kind)` finds."""
    read = lambda kind: oiio.ImageBuf(str(source(kind))).get_pixels(oiio.FLOAT)[:, :, :3]
    maps = {k: half(read(k)) for k in ("diff", "nor_gl", "arm")}
    height = half(read("disp"))[:, :, 0]
    height = (height - np.percentile(height, 1)) / np.ptp(np.percentile(height, [1, 99]))
    maps["nor_gl"] = maps["nor_gl"] * 2 - 1
    middle = calmest(height, maps["diff"])
    height = np.roll(height, -middle, 1)
    wide = SIZE // STRIPS
    x = (np.arange(SIZE) + wide / 2) % wide - wide / 2 + 0.5
    column = np.rint(x - 0.5).astype(int) % SIZE  # Where the shared edge comes from.
    # Whole plates win or lose, so the change follows cracks in the bark.
    near = np.clip(1.35 - np.abs(x) / EDGE, -1, 1.35)
    pick = np.clip((near[None] * 2.2 + (height[:, column] - height) * 0.9 - 0.75) / 0.35, 0, 1)
    pick[:, np.abs(x) < 4] = 1
    pick[:, np.abs(x) > EDGE * 1.35] = 0
    pick = (pick * pick * (3 - 2 * pick))[:, :, None]
    for kind, data in maps.items():
        data = np.roll(data, -middle, 1)
        data = data * (1 - pick) + data[:, column] * pick
        if kind == "nor_gl":
            data = data / np.linalg.norm(data, axis=-1, keepdims=True).clip(1e-6) * 0.5 + 0.5
        image = oiio.ImageBuf(np.ascontiguousarray(data.clip(0, 1), np.float32))
        if not image.write(str(out / f"{name}_{kind}.png"), oiio.UINT8):
            raise RuntimeError(image.geterror())
