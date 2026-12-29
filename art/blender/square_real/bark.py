"""Dry silk-cotton bark. Retain the scan's pores beneath patches of crustose lichen."""

import numpy as np
import OpenImageIO as oiio
from place import materials
from place.earth import png


def bake(out):
    def source(kind):
        buf = oiio.ImageBuf(str(materials.path(out, materials.BARK, kind)))
        return buf.get_pixels(oiio.FLOAT)[:, :, :3]

    src = source("diff")
    light = src.mean(axis=2)
    # The bole is much smoother than the deeply ridged donor.
    grey = 0.645 + 0.49 * (light - 0.61) - 0.24 * np.maximum(0, 0.4 - light)
    colour = grey[:, :, None] * [1.07, 0.965, 0.808]
    rng = np.random.default_rng(72)
    size = len(grey)
    y, x = np.mgrid[-48:49, -48:49]
    for _ in range(101):
        u, v = rng.integers(0, size, 2)
        extent = rng.uniform(9, 63)
        radius = rng.uniform(7, 35)
        for _ in range(rng.integers(5, 27)):
            px, py = np.rint(rng.normal([u, v], extent)).astype(int)
            ids = (y + py) % size, (x + px) % size
            r = 2 + radius * rng.random() ** 1.6
            d = (
                np.hypot(x, y * rng.uniform(0.72, 1.25))
                * (1 + 0.94 * (light[ids] - 0.6) + 0.056 * np.sin(x * 0.59 + y * 0.26))
                / r
            )
            mask = np.clip(5 * (1 - d), 0, 1) * rng.uniform(0.34, 0.86)
            patch = (
                rng.choice([[0.92, 0.92, 0.84], [0.84, 0.85, 0.73], [0.43, 0.47, 0.28]])
                + (0.36 * (light[ids] - 0.63) + 0.08 * (d > 0.71))[..., None]
            )
            colour[ids] += mask[..., None] * (patch - colour[ids])
    png(out / "ceiba_diff.png", colour)
    # The donor crevices already have darker pigment. Keep micro-occlusion
    # in proportion to the relief left on this smoother species.
    depth = 0.25
    arm = source("arm").copy()
    arm[:, :, 0] = 1 - (1 - arm[:, :, 0]) * depth
    png(out / "ceiba_arm.png", arm)
    n = source("nor_gl") * 2 - 1
    n[:, :, :2] *= depth
    n /= np.linalg.norm(n, axis=-1, keepdims=True).clip(1e-6)
    png(out / "ceiba_nor_gl.png", n * 0.5 + 0.5)
