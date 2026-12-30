"""Bake a groom directly in each loft's UV chart, in Blender.

The strands are swept, tapered half-rounds. A height buffer keeps the nearest
strand at crossings and its root supplies the pigment, including across the
edge of a marking. Nothing from the high detail groom goes into the mesh.
"""

from math import tau

import kit
import numpy as np
from goat_strands import groom, leather
from kit import smoothstep as ramp


def blend(a, b, f):
    return a + (np.asarray(b) - a) * np.asarray(f)[..., None]


def sample(point, n, u, v):
    # Sample the cross sections densely, then interpolate along the spine.
    ribs = np.array([[point(i, t) for t in u] for i in range(n)])
    p = v * (n - 1)
    lo = np.minimum(p.astype(int), n - 2)
    return blend(ribs[lo], ribs[lo + 1], (p - lo)[:, None])


def paint(name, p, u, v, rng, high=None):
    x, y, z = p.transpose(2, 0, 1)
    part = name.split(".")[0]
    rgb = np.empty_like(p)
    rough = np.full_like(x, 0.78)
    height = np.zeros_like(x)
    # Keep the dark fibres warm. The cool sheen comes from the sky.
    soot = (22, 17, 14)
    cocoa = (37, 30, 26)
    cream = (208, 184, 149)
    rust = (74, 39, 28)
    fleck = 1.1 * np.sin(x * 0.43 + y * 0.76 + z * 0.8) + 0.8 * np.sin(x * 0.61 + z * 1.4)
    length = 0
    ao = np.ones_like(x)
    if part in ("body", "fore", "hind", "tail"):
        # Coal-dark guard hairs at the withers and throat, with a warmer
        # saddle and a trace of rust on the breeches.
        rgb = blend((26, 21, 19), soot, ramp(185, 254, x))
        if part == "tail":
            rgb[:] = (24, 18, 15)
        else:
            thigh = ramp(-78, -201, x) * ramp(100, 231, z)
            rgb = blend(rgb, cocoa, thigh)
            rgb = blend(rgb, rust, 0.49 * ramp(122, 39, z) + 0.15 * thigh * ramp(290, 180, z))
        if part == "body":
            line = x - 13 + 0.22 * (z - 292) + 6 * np.sin(z / 32 + y / 23) + 3 * np.sin(z / 9) + fleck
            width = 70 + 8 * np.sin(z / 37) + 3 * np.sin(y / 17) + 0.022 * y
            belt = ramp(9, -8, abs(line) - width)
            # An oblique, soft-edged finger mark, clear at a distance.
            spot = np.hypot((x - 17 - 0.27 * (z - 312) + fleck) / 16, (z - 312) / 24)
            belt *= np.where(y < 0, ramp(0.68, 1.26, spot), 1)
            rgb = blend(rgb, cream, belt)
        length = 27 if part in ("tail", "body") else 15
    elif part in ("face", "jaw"):
        a = abs(y)
        muzzle = (x - 466) / 30
        cheek = np.exp(-(((z - 524) / 39) ** 2) - ((x - 397) / 46) ** 2)
        rgb = blend(soot, cocoa, 0.55 + 0.45 * cheek)
        rgb = blend(rgb, rust, 0.42 * cheek + 0.16 * ramp(440, 482, x))
        distance = np.hypot((x - 403) / 27, (z - 563 + 0.26 * (x - 399)) / 16)
        rgb = blend(rgb, (33, 23, 18), ramp(1.5, 0.42, distance) * ramp(32, 56, a))
        mark = (a - 46 - 0.15 * (z - 574) + fleck) / 10
        eyebrow = np.hypot(mark, (z - 585) / 19)
        rgb = blend(rgb, (186, 152, 110), ramp(1.69, 0.21, eyebrow) * ramp(369, 410, x))
        lip = ramp(-0.2, 0.83, muzzle + fleck * 0.09) * ramp(546, 522, z + fleck * 1.7)
        rgb = blend(rgb, (229, 208, 185), lip)
        if part == "jaw":
            rgb = blend(rgb, (59, 38, 33), 0.66 * ramp(477, 483, z))
        length = 17 if part == "face" else 14
    elif part == "ear":
        inside = -np.sin(u * tau) * (1 if name.endswith(".L") else -1)
        rgb = blend(cocoa, (61, 43, 41), ramp(0.16, 0.81, inside) * ramp(0.11, 0.81, v) + 0 * x)
        rgb = blend(rgb, (67, 45, 42), ramp(0.63, 0.28, abs(inside)) * ramp(0.12, 0.6, v))
        rgb = blend(rgb, soot, 0.3 * ramp(0.77, 0.99, v))
        length = 14
    elif part == "eye":
        a = (x - 391.9) * 0.58643 - (abs(y) - 56.14) * 0.81
        b = z - 563
        r = np.hypot(a, b)
        angle = np.arctan2(b, a)
        grain = (
            0.14 * np.sin(angle * 42 + np.sin(angle * 28) + r * 0.88)
            + 0.11 * np.sin(angle * 110 + r * 1.1)
            + rng.normal(0, 0.14, r.shape)
        )
        rgb = blend((108, 76, 39), (173, 134, 66), 0.6 + grain + 0.08 * np.cos(r * 2))
        rgb = blend(rgb, (44, 29, 19), ramp(8.35, 13.4, r))
        rgb = blend(
            rgb, (8, 7, 6), ramp(1.21, 0.93, (abs(a - 1.1) / 6.75) ** 5 + (abs(b + 1.48 + 0.09 * a) / 2.01) ** 3)
        )
        ao = 1 - 0.69 * ramp(-3.1, 1.55, b)
        rough[:] = 0.163
    elif part == "rim":
        edge = ramp(0.31, 0.53, v)
        rgb = blend((91, 66, 48), (26, 20, 19), edge + 0 * x)
        rgb = blend(rgb, (95, 45, 33), ramp(409, 413, x) * edge)
        length = 10
        rough = 0.71 - 0.38 * ramp(0.43, 0.66, v) + 0 * x
    elif part == "mouth":
        rgb[:] = (36, 18, 17)
    elif part == "horn":
        phase = 69 * v + 0.4 * np.sin(u * tau) + 0.07 * fleck
        striae = np.sin(u * 157 + 0.07 * fleck + 4 * np.sin(v * 11))
        height = 0.32 * np.sin(phase) + 0.13 * np.sin(phase * 2) + 0.09 * striae + 0.08 * fleck
        rgb = blend((95, 78, 64), (158, 138, 119), ramp(0.18, 0.84, v) + 0 * x)
        rgb *= 1 + 0.33 * height[..., None]
        if name.endswith(".R"):
            rgb = blend(rgb, (188, 149, 101), ramp(0.82, 0.93, v + 0.022 * fleck))
        rough[:] = 0.49
    elif "Hoof" in part or "Dew" in part:
        rgb = blend((53, 41, 36), (123, 93, 66), ramp(18, 1, z) + 0.05 * fleck)
        rough[:] = 0.49
        height = 0.11 * np.sin(u * 53 + v * 2) + 0.06 * fleck
    else:
        raise ValueError(name)
    if length:
        height, ao = groom(name, p, rgb, length, rng, high)
        rough -= height * 0.14
    if part == "face":
        a = abs(y)
        moist = leather(x, a, z)
        dz = z - 507 - 0.71 * (a - 11) - 0.027 * (a - 11) ** 2
        dist = np.hypot((a - 13) / 7.95, (dz / (4.35 - 0.12 * (a - 15))))
        slit = ramp(1.02, 0.8, dist) * ramp(507, 513, x)
        groove = ramp(3.1, 0.8, a) * ramp(507, 500, z) * ramp(506, 512, x)
        pores = rng.normal(0, 0.34, z.shape)
        rgb = blend(rgb, (80, 71, 65), moist)
        rgb += ((np.exp(-(((dist - 1.18) / 0.19) ** 2)) * ramp(506, 514, x) * 31 + pores * 14) * moist)[..., None]
        rgb = blend(rgb, (16, 12, 11), np.maximum(slit, groove))
        height = height * (1 - moist) + pores * 0.62 * moist
        rough = rough * (1 - moist) + (0.44 + pores * 0.13 - 0.151 * ramp(510, 522, z)) * moist
    if part == "ear":
        # Sparse pale hairs over the hollow. The side of the lining
        # reverses on the opposite ear's UV island.
        centre = 0.75 if name.endswith(".L") else 0.25
        h, w = height.shape
        t = np.linspace(0, 1, 88)
        for _ in range(235):
            side = 1 if name.endswith(".L") else -1
            across = centre + side * (rng.uniform(0.078, 0.144) - rng.uniform(0.034, 0.124) * t)
            down = rng.uniform(0.22, 0.84) + rng.uniform(0.005, 0.081) * t + rng.uniform(-0.14, 0.14) * t * (1 - t)
            row, col = (down * h).astype(int), (across * w).astype(int)
            rgb[row, col] = blend(rgb[row, col], cream, 0.83 * (1 - t**3))
            height[row, col] += 0.19 * (1 - t)
    relief = height
    if part in ("body", "fore", "hind"):
        # Broad surface relief underneath the groom. Ridge of the scapula,
        # skin at the throat and tendons along the hard cannon bones.
        blade = np.exp(-(((x - 158 + 0.54 * (z - 361)) / 17) ** 2) - ((z - 371) / 63) ** 2)
        flank = np.exp(-(((x + 125 + 0.19 * (z - 334)) / 21) ** 2) - ((z - 334) / 56) ** 2)
        fold = np.exp(-(((x - 309 - 0.46 * (z - 389)) / 12) ** 2) - ((z - 389) / 67) ** 2)
        relief = 1.45 * height + (4.4 * blade - 3.7 * flank + 2.5 * fold) * ramp(12, 60, abs(y))
        if part != "body":
            relief += 1.95 * np.cos(u * 4 * np.pi) * ramp(54, 77, z) * ramp(204, 126, z)
    dv, du = np.gradient(relief)
    normal = np.stack([-du, -dv, np.ones_like(x)], axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    orm = np.stack([ao * 0.98, rough, np.zeros_like(x)], axis=2)
    color = np.clip(rgb / 255, 0, 0.94)
    linear = np.where(color < 0.04045, color / 12.92, ((color + 0.055) / 1.055) ** 2.4)
    return linear, 0.5 + 0.5 * normal, orm


def bake(doe, out, high=None):
    maps = [np.full((2048, 2048, 3), c, dtype=np.float32) for c in ((0.1, 0.05, 0.02), (0.5, 0.5, 1), (1, 0.8, 0))]
    rng = np.random.default_rng(547)
    for name, (x, y, w, h), point, n in doe.charts:
        u, v = [np.clip((np.arange(size) - 4.5) / (size - 10), 0, 1) for size in (w, h)]
        p = sample(point, n, u, v)
        for sheet, patch in zip(maps, paint(name, p, u[None, :], v[:, None], rng, high)):
            sheet[y : y + h, x : x + w] = patch
    for image, kind in zip(maps, ("color", "normal", "orm")):
        kit._save("goat_" + kind, image, str(out), kind == "color")
