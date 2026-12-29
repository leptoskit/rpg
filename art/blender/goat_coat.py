"""Bake a groom directly in each loft's UV chart, in Blender.

The strands are swept, tapered half-rounds. A height buffer keeps the nearest
strand at crossings and its root supplies the pigment, including across the
edge of a marking. Nothing from the high detail groom goes into the mesh.
"""

from math import tau

import kit
import numpy as np
from kit import smoothstep as ramp


def blend(a, b, f):
    return a + (np.asarray(b) - a) * np.asarray(f)[..., None]


def strands(rgb, part, length, rng):
    h, w = rgb.shape[:2]
    count = int(w * h * 3 / length)
    y, x = rng.integers(0, h, count), rng.integers(0, w, count)
    dx = 0.12 * np.sin(x * 12 / w + y * 8 / h)
    dy = -1 if part in ("body", "face") else 1
    reach = rng.uniform(0.5, 1.45, count) * length
    if part == "body":
        # A long downward fan under the jaw, parting where the chest
        # meets the shorter, backward sweep of the rib cage.
        side = np.sin(x * 2 * np.pi / w)
        throat = ramp(0.63, 0.83, y / h) * (1 - ramp(0.24, 0.49, np.minimum(x, w - x) / w))
        dx -= (0.78 + 1.2 * throat) * side
        dy = -1 + 0.58 * throat
        reach *= 1 + 0.76 * throat
    elif part == "ear":
        dx -= 1.6 * np.sin(x * 4 * np.pi / w + np.pi)
    elif part == "face":
        dx -= 0.42 * np.sin(x * 2 * np.pi / w)
    angle = np.arctan2(dy, dx) + rng.normal(0, 0.1, count)
    bend = rng.normal(0, 0.09, count) * reach
    thick = rng.uniform(0.76, 1.68, count)
    arch = rng.uniform(0.24, 0.7, count)
    pigment = rgb[y, x] * rng.uniform(0.84, 1.15, (count, 1))
    height = np.zeros((h, w))
    for t in np.linspace(0, 1, int(length * (2.4 if part == "body" else 1.55))):
        radius = thick * (1 - t**2)
        for side in (-0.65, 0, 0.65):
            across = bend * (t - t * t) + side * radius
            u = np.rint(x + reach * t * np.cos(angle) - across * np.sin(angle)).astype(int) % w
            v = np.clip(np.rint(y + reach * t * np.sin(angle) + across * np.cos(angle)).astype(int), 0, h - 1)
            z = (arch * np.sin(t * np.pi) ** 0.6 + 0.4 * radius) * (1 - side * side * 0.38)
            above = z > height[v, u]
            a, b = v[above], u[above]
            height[a, b] = z[above]
            rgb[a, b] = pigment[above]
    return height


def sample(point, n, u, v):
    # Sample the cross sections densely, then interpolate along the spine.
    ribs = np.array([[point(i, t) for t in u] for i in range(n)])
    p = v * (n - 1)
    lo = np.minimum(p.astype(int), n - 2)
    return blend(ribs[lo], ribs[lo + 1], (p - lo)[:, None])


def paint(name, p, u, v, rng):
    x, y, z = p.transpose(2, 0, 1)
    part = name.split(".")[0]
    rgb = np.empty_like(p)
    rough = np.full_like(x, 0.78)
    height = np.zeros_like(x)
    cocoa = (57, 39, 35)
    soot = (39, 32, 32)
    cream = (231, 213, 178)
    rust = (168, 92, 46)
    length = 0
    # A pale fleck breaks away on the left. There is one dark island on
    # the right flank, like the thumbprint at the foot of the family wall.
    if part in ("body", "fore", "hind"):
        mantle = ramp(240, 435, z - 0.26 * np.maximum(x - 140, 0))
        rgb = blend((118, 65, 40), soot, mantle)
        rgb = blend(rgb, rust, 0.54 * ramp(40, 144, abs(y)) * ramp(-130, 165, x))
        rgb = blend(rgb, cocoa, ramp(230, 145, z))
        line = x + 0.32 * (z - 295) + 18 * np.sin(z / 43) + 0.12 * y
        width = 76 + 22 * np.sin(0.032 * z + 0.006 * y) + 15 * np.cos(y / 26)
        belt = ramp(4, -3, abs(line + 37) - width)
        belt *= ramp(0.91, 1, ((x + 56) / 30) ** 2 + ((z - 317) / 34) ** 2 + ((y + 133) / 35) ** 2)
        belt = np.maximum(belt, ramp(1, 0.85, ((x - 51) / 24) ** 2 + ((z - 274) / 21) ** 2 + ((y - 131) / 46) ** 2))
        rgb = blend(rgb, cream, belt)
        if part != "body":
            sock = ramp(0, 6, (104 if name in ("fore.R", "hind.L") else 58) - z + 6 * np.cos(9 * u) + 4 * np.sin(x))
            rgb = blend(rgb, cream, sock)
            rgb = blend(rgb, (143, 86, 49), 0.35 * ramp(105, 20, z))
        length = 28 if part == "body" else 16
    elif part in ("face", "jaw"):
        rgb = blend(rust, cocoa, ramp(510, 572, z))
        cheek = z + 0.58 * (x - 390)
        rgb = blend(rgb, (218, 156, 88), ramp(25, 6, abs(cheek - 538)) * ramp(16, 52, abs(y)))
        mask = np.hypot((x - 399) / 38, (z - 563 + 0.38 * (x - 399)) / 23)
        rgb = blend(rgb, soot, ramp(1.58, 0.61, mask))
        blaze = abs(y - 6 * np.sin(x / 19)) - 10 - 15 * ramp(567, 614, z) - 8 * ramp(558, 525, z)
        rgb = blend(rgb, cream, ramp(3, -2, blaze) * ramp(506, 564, z) * ramp(333, 367, x))
        rgb = blend(rgb, (226, 198, 157), ramp(438, 476, x))
        rgb = blend(rgb, (76, 55, 48), ramp(485, 502, x) * ramp(499, 510, z))
        if part == "jaw":
            rgb = blend(rgb, cream, ramp(382, 445, x))
            rgb = blend(rgb, soot, ramp(489, 496, z) * ramp(422, 449, x))
        else:
            rgb = blend(rgb, soot, ramp(502, 495, z) * ramp(414, 462, x))
        length = 10
    elif part == "ear":
        inside = -np.sin(u * np.pi * 2) * (1 if name.endswith(".L") else -1)
        rgb = blend(cocoa, (133, 99, 86), ramp(0.0, 0.88, inside) * ramp(0, 0.34, v) + 0 * x)
        rgb = blend(rgb, cream, ramp(0.72, 0.34, abs(inside + 0.02)) * ramp(0.09, 0.54, v))
        rgb = blend(rgb, soot, ramp(0.73, 0.98, v))
        length = 22
    elif part == "eye":
        # Pigment follows the cornea rather than the polar coordinates at
        # its pole. Flatten the pupil independently of the sloping lids.
        a = (x - 398) * 0.91 - (abs(y) - 65) * 0.42
        b = z - 563
        r = np.hypot(a, b)
        angle = np.arctan2(b, a)
        radii = np.sin(angle * 77 + np.sin(angle * 51) + r * 0.42) * 0.11 + np.sin(angle * 28) * 0.10
        rgb = blend((100, 57, 29), (188, 138, 67), 0.46 + radii + 0.3 * np.cos(r * 1.1))
        rgb = blend(rgb, (34, 28, 25), ramp(11.4, 14.6, r))
        pupil = (abs(a) / 10.1) ** 4 + (abs(b) / 3.3) ** 3
        rgb = blend(rgb, (16, 14, 15), ramp(1.18, 0.95, pupil))
        rough[:] = 0.14
    elif part == "rim":
        rgb = blend(cocoa, (36, 27, 25), ramp(0.26, 0.5, v) + 0 * x)
        rough[:] = 0.46
    elif part == "nose":
        a = abs(y) - 20
        b = z - 520 + 0.46 * a - 0.045 * a * a
        slit = np.hypot(a / 8, b / (3.8 + 0.22 * a))
        rgb = blend((72, 52, 47), (43, 33, 32), ramp(523, 511, z))
        rgb = blend(rgb, (25, 21, 22), np.maximum(ramp(1.18, 0.73, slit), ramp(2, 0.32, abs(y)) * ramp(520, 512, z)))
        rough = 0.4 + 0.32 * ramp(1, 0.8, slit)
        height = 1.72 * ramp(0.8, 1.34, slit) + 0.055 * np.cos(y * 4) * np.cos(z * 4)
    elif part == "mouth":
        rgb[:] = (44, 27, 26)
    elif "Hoof" in part or "Dew" in part or part == "horn":
        if part == "horn":
            ring = v * 73 + 1.45 * np.sin(u * 6.28) + 0.5 * np.sin(v * 117 + u * 19)
            height = (np.sin(ring) + 0.35 * np.sin(ring * 2)) * 0.68
            rgb = blend((175, 136, 94), (61, 45, 38), ramp(0.3, 0.94, v) + 0 * x)
            rgb *= 1 + 0.095 * height[..., None]
        else:
            rgb = blend((54, 42, 38), (94, 69, 52), ramp(9, 1, z))
        rough[:] = 0.5
    else:
        rgb[:] = soot
        if part in ("tail", "brush"):
            rgb = blend(rgb, cream, ramp(455, 484, z + 2 * np.sin(u * 17)))
        if part in ("tuft", "brush"):
            rgb = blend(rgb, (142, 105, 70) if part == "tuft" else (194, 161, 120), 0.38 * ramp(0.56, 1, v))
        length = 20
    if length:
        height = strands(rgb, part, length, rng)
        rough -= height * 0.09
    if part == "ear":
        # Sparse pale hairs over the hollow. The side of the lining
        # reverses on the opposite ear's UV island.
        centre = 0.75 if name.endswith(".L") else 0.25
        h, w = height.shape
        t = np.linspace(0, 1, 88)
        for _ in range(65):
            side = rng.choice((-1, 1))
            across = centre + side * (0.153 - rng.uniform(0.05, 0.20) * t)
            down = rng.uniform(0.22, 0.84) + rng.uniform(0.045, 0.14) * t + rng.uniform(-0.14, 0.14) * t * (1 - t)
            row, col = (down * h).astype(int), (across * w).astype(int)
            rgb[row, col] = blend(rgb[row, col], cream, 0.43 * (1 - t**3))
            height[row, col] += 0.24 * (1 - t)
    relief = height
    if part in ("body", "fore", "hind"):
        # Broad surface relief underneath the groom. Ridge of the scapula,
        # skin at the throat and tendons along the hard cannon bones.
        blade = np.exp(-(((x - 158 + 0.54 * (z - 361)) / 17) ** 2) - ((z - 371) / 63) ** 2)
        flank = np.exp(-(((x + 125 + 0.19 * (z - 334)) / 21) ** 2) - ((z - 334) / 56) ** 2)
        fold = np.exp(-(((x - 309 - 0.46 * (z - 389)) / 12) ** 2) - ((z - 389) / 67) ** 2)
        relief = height + (4.4 * blade - 3.7 * flank + 2.5 * fold) * ramp(12, 60, abs(y))
        if part != "body":
            relief += 1.95 * np.cos(u * 4 * np.pi) * ramp(54, 77, z) * ramp(204, 126, z)
    dv, du = np.gradient(relief)
    normal = np.stack([-du, -dv, np.ones_like(x)], axis=2)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    orm = np.stack([0.92 + height * 0.06, rough, np.zeros_like(x)], axis=2)
    color = np.clip(rgb / 255, 0.045, 0.94)
    return ((color + 0.055) / 1.055) ** 2.4, 0.5 + 0.5 * normal, orm


def bake(doe, out):
    maps = [np.full((2048, 2048, 3), c, dtype=np.float32) for c in ((0.1, 0.05, 0.02), (0.5, 0.5, 1), (1, 0.8, 0))]
    alpha = np.ones((2048, 2048), dtype=np.float32)
    rng = np.random.default_rng(547)
    for name, (x, y, w, h), point, n in doe.charts:
        u, v = [np.clip((np.arange(size) - 4.5) / (size - 10), 0, 1) for size in (w, h)]
        if name in ("tuft", "brush"):
            # Stagger the fibre endings on the taper itself. Thin slits
            # soften the silhouette without a second draw for hair cards.
            grain = u[None, :] + 0.017 * v[:, None] ** 2
            tip = 0.73 + 0.18 * np.sin(tau * 10 * grain + x) + 0.11 * np.sin(tau * 17 * grain)
            alpha[y : y + h, x : x + w] = ramp(-0.02, 0.02, tip - v[:, None])
        p = sample(point, n, u, v)
        for sheet, patch in zip(maps, paint(name, p, u[None, :], v[:, None], rng)):
            sheet[y : y + h, x : x + w] = patch
    for image, kind in zip(maps, ("color", "normal", "orm")):
        kit._save("goat_" + kind, image, str(out), kind == "color", alpha if kind == "color" else None)
