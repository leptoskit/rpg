"""Firewood, the tide line and the silk-cotton capsule."""

import math

import numpy as np
import pigment
import texture_mips
from place.geometry import Batch

TAU = math.tau


def maps(out, landing):
    n = 1024

    def bark(channel):
        name = f"tree_bark_03_{channel}_2k"
        a = texture_mips.pixels(landing / "scans" / name / (name + ".jpg"))[::-1]
        return a[::2, ::2, 0]

    y, x = np.indices((n, n), dtype=np.float32) / n
    noise = pigment.variation(x.shape, 36)
    fine = noise(1.1, 4.3)
    grain = noise(2.1, 28)
    patch = noise(15, 38)
    g = bark("diff") * 0.72 + 0.37 + 0.043 * fine + 0.059 * grain + 0.041 * patch
    h = bark("disp") * 14 + 0.54 * fine + 0.7 * grain
    dry = np.clip(0.78 + 0.054 * patch, 0.54, 0.93)
    colour = g[:, :, None] * [1, 0.921, 0.758]
    # Char shrinks across the grain, leaving deep fissures between platelets.
    warped = x + 0.004 * patch + 0.0007 * grain
    cracks = np.minimum(abs(np.sin(warped * 97)), abs(np.sin(68 * y + np.sin(49 * x) + 0.31 * patch)))
    depth = np.exp(-((cracks / 0.16) ** 2))
    char = np.clip(87 * (y - 0.702 + 0.009 * patch + 0.005 * grain), 0, 1)
    soot = 0.154 + 0.023 * patch + 0.021 * fine - 0.129 * depth
    colour += char[:, :, None] * (soot[:, :, None] * [1, 0.957, 0.919] - colour)
    h = h * (1 - char) + (0.22 * grain + 0.38 * fine + 0.73 * patch - 3.4 * depth) * char
    # A drying meniscus on a different part of the same strip.
    wet = np.clip((0.162 - y + 0.004 * patch) * 141, 0, 1)
    colour *= 1 - 0.38 * wet[:, :, None]
    pigment.maps(out, "fibre", colour, h, dry * (1 - wet * 0.69 - char * 0.18))

    # Tangled kapok. A tapered cloud of individual bent hairs with space
    # between them instead of an opaque white core.
    a = np.zeros((n, n), dtype=np.float32)
    rng = np.random.default_rng(2009)
    t = np.linspace(0, 1, n)
    for _ in range(149):
        start, end = rng.uniform(-0.07, 0.32), rng.uniform(0.61, 1.08)
        u = start + (end - start) * t
        v = 0.5 + rng.normal(0, 0.063) + rng.normal(0, 0.085) * np.sin(t * 4 + rng.uniform(0, TAU))
        v += 0.134 * np.sin(t * 6.4 + 0.48) + 0.081 * np.cos(11 * t)
        v += 0.027 * np.sin(t * rng.uniform(9, 19) + rng.uniform(0, TAU))
        i, j = (n * u).astype(int), (n * v).astype(int)
        valid = (i >= 0) & (i < n) & (j >= 0) & (j < n)
        a[j[valid], i[valid]] += rng.uniform(0.52, 1)
    envelope = np.clip(1.34 - ((x - 0.5) * 2) ** 2 - ((y - 0.5) * 2.15) ** 2, 0, 1)
    alpha = (a + np.roll(a, 1, axis=0) * 0.83) * envelope
    floss = 0.846 + 0.097 * noise(9) + 0.053 * fine
    pigment.save(out / "kapok_colour.png", np.dstack((floss[:, :, None] * [1, 0.96, 0.864], alpha)))


def wood(b, path, radii, tint, sides, lo, hi, rough=0.05):
    start = len(b.uv)
    b.tube(path, radii, tint, sides, rough=rough)
    uv = np.array(b.uv[start:])
    uv /= uv.max(axis=0)
    b.uv[start:] = uv * [0.49, hi - lo] + [0.12, lo]


def stick(lod, worn=False):
    b = Batch()
    x = np.array([-76, -73, -67, -55, -40, -25, -17, -8, 6, 18, 24, 32, 38, 45, 51, 57, 66, 71, 74, 76], float)
    radius = np.array([3, 6, 9, 9.6, 8.2, 7.9, 8.1, 7.9, 7.6, 8.5, 8.2, 7.8, 7.6, 7.4, 7.1, 6.7, 5.9, 4.1, 2.7, 1.15])
    if worn:
        x[-5:] = [56, 60, 63, 64, 64.5]
        radius[-4:] = [6.1, 5.6, 4.4, 3.1]
    path = np.column_stack([x, 1.5 * np.sin(x * 0.064), 0.00032 * x * x + 0.57 * np.sin(x * 0.14)])
    colour = np.tile([0.85, 0.641, 0.414], (len(path), 1))
    colour[x > 27] = [0.89, 0.87, 0.86]
    wood(b, path * 0.001, radius * 0.001, colour[:, None, :], (22, 12, 7)[lod], 0.201, 0.988, 0.079)
    # Split fibres left by snapping the unburnt end.
    for i in range((13, 6, 2)[lod]):
        a = i * 2.4
        r = np.array([0, math.sin(a), math.cos(a)]) * 0.006
        p = 0.001 * path[2] + r
        wood(
            b,
            [p, p + [-0.005, 0, 0], p + [-0.011 - 0.003 * math.sin(i), 0, 0]],
            [0.0023, 0.0018, 0.00026],
            [1, 0.84, 0.48],
            5,
            0.25,
            0.48,
        )
    return b


def twig(lod):
    b = Batch()
    t = np.linspace(0, 1, (43, 23, 13)[lod])
    path = np.column_stack((0.0027 * np.sin(6 * t), 0.002 * np.cos(10 * t), t * 0.295 - 0.045))
    r = 0.0054 - 0.0025 * t + 0.00023 * np.sin(41 * t)
    r += 0.00089 * (np.maximum(0, np.cos(24 * t)) ** 8)
    tint = np.tile([0.432, 0.27, 0.143], (len(t), 1))
    tint[-1] = [1, 0.9, 0.65]
    path[-1, 0] += 0.0017
    r[-1] = 0.00082
    wood(b, path, r, tint[:, None, :], (14, 9, 6)[lod], 0.002, 0.653, 0.063)
    for i in range(3):
        p = path[np.argmin(abs(t - [0.26, 0.46, 0.84][i]))]
        wood(b, [p, p + [(-1) ** i * 0.006, 0.001, 0.007]], [0.0026, 0.0013], [0.49, 0.307, 0.17], 5, 0.21, 0.26)
    return b


def planted(lod):
    b = Batch()
    t = np.linspace(0, 1, (23, 14, 7)[lod])[:, None]
    across = np.linspace(-1, 1, (9, 5, 3)[lod])[None, :]
    w = 0.021 * np.sin(t * np.pi) ** 0.89 * (1 - 0.31 * (t - 0.4))
    mid = np.concatenate((0.005 + t**1.5 * 0.053, 0.012 * np.sin(4 * t), 0.037 + t * 0.092), axis=1)
    wood(
        b, [[0, 0, -0.016], [0.002, 0.002, 0.019], mid[0]], [0.0014, 0.001, 0.0007], [0.38, 0.32, 0.063], 6, 0.27, 0.52
    )
    blade = mid[:, None, :] + (w * across)[:, :, None] * [0.86, 0.39, -0.5]
    blade[:, :, 1] -= 0.004 * (1 - abs(across)) * np.sin(t * np.pi)
    tint = np.where((across == 0)[:, :, None], [0.66, 0.68, 0.081], [0.198, 0.396, 0.037])
    b.grid(blade, tint, np.stack(np.broadcast_arrays(0.3 + across * 0.035, 0.29 + t * 0.26), axis=2))
    if lod < 2:
        for i in range(2, len(t) - 3, 3):
            for j in (0, -1):
                p = blade[i, blade.shape[1] // 2]
                q = blade[i + 2, j]
                wood(b, [p, (p + q) / 2, q], [0.00032, 0.00017, 0.00005], [0.62, 0.68, 0.11], 3, 0.35, 0.48)
    return b
