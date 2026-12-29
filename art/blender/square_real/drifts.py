"""Curled leaves caught by the buttresses, path edges and step."""

import math

import numpy as np
import plan
from kit import srgb
from place import materials
from place.geometry import Batch, unit

# Each run follows a shallow hollow. Distance along the run, then crossfall.
RUNS = {
    "litter_root": (
        (-3.14, -24.19),
        [
            (441, 0.29, [(-5.74, -28.85), (-5.3, -27.08), (-4.39, -26.8), (-4.15, -25.6), (-3.1, -25.44)]),
            (347, 0.26, [(-4.68, -25.1), (-3.04, -24.35), (-3.17, -23.56)]),
            (426, 0.22, [(-4.11, -24.31), (-4.4, -23.17), (-3.75, -22.27), (-3.82, -20.85)]),
        ],
    ),
    "litter_west": (
        (-10.42, -24.1),
        [
            (510, 0.33, [(-10.84, -27.18), (-10.23, -24.56), (-10.16, -23.25), (-9.48, -21.34)]),
            (190, 0.22, [(-10.22, -21.4), (-9.56, -19.55), (-9.68, -18.73)]),
        ],
    ),
    "litter_open": (
        (-5, -18),
        [
            (95, 0.72, [(-4.78, -21.9), (-3.35, -19.1), (-2.77, -16.95), (-1.15, -14.41)]),
            (35, 0.88, [(-9.24, -23.8), (-8.15, -20.14), (-7.71, -18.3)]),
        ],
    ),
    "litter_step": (
        (0.13, -3.51),
        [
            (251, 0.12, [(-4.61, -3.08), (-4.05, -3.39), (3.82, -3.4), (4.73, -3.11)]),
        ],
    ),
}


def drift(seed, count, spread, path):
    """Keep the same piles and stray leaves when the mesh changes level."""
    rng = np.random.default_rng(seed)
    path = np.array(path)
    arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    # Fallen leaves gather around old ones. Leave small breaks between piles.
    centres = rng.uniform(0, arc[-1], round(arc[-1] * 2.9))
    d = rng.normal(rng.choice(centres, count), 0.18)
    d[::3] = rng.uniform(0, arc[-1], len(d[::3]))
    xy = np.stack([np.interp(d, arc, axis) for axis in path.T], axis=-1)
    width = rng.uniform(0.21, 1.56, (count, 1)) * spread
    return xy + rng.normal(size=xy.shape) * width


def blade(b, rng, level, xy, land):
    a = rng.uniform(0, math.tau)
    d, side = unit(a), unit(a + math.pi / 2)
    length = rng.uniform(0.054, 0.179)
    width = length * rng.choice([0.103, 0.163, 0.20])
    curl = rng.uniform(0.048, 0.41)
    roll = rng.uniform(-0.74, 0.74)
    turn = rng.uniform(-0.36, 0.36)
    broken = rng.random() < 0.29
    end = rng.uniform(0.51, 0.85) if broken else 1
    brown = srgb(rng.choice(["70482a", "927053", "bf8f56", "997044", "7a5534", "c9a467", "443529", "ad8245"]))
    # Two folded halves share a spine. The first and last rows taper to points.
    steps = [5, 3 + int(length > 0.14), 3, 2][level]
    points, colors = [], []
    start = len(b.v)
    for i in range(steps + 1):
        t = end * i / steps
        axis = (t - 0.45) * length * d + width * turn * math.sin(4 * t) * side
        axis += (curl * length * (t - 0.31) ** 2 + width * 0.16 * math.cos(6 * t + a)) * plan.UP
        w = width * math.sin(math.pi * t) ** 0.73
        for k in (0,) if i in (0, steps) else (-1, 0, 1):
            edge = k * w * (1 + 0.1 * math.cos(19 * t + a + k))
            lift = abs(edge) * (0.29 + 0.27 * math.sin(7 * t)) + edge * (roll + 0.29 * math.cos(a + t * 6))
            points.append(axis + side * edge + plan.UP * lift)
            colors.append(brown * (1.28 if k == 0 else 0.88 + k * 0.125) * (1.01 - 0.29 * t))
            b.uv.append(((1 + k) / 2, t))
        if 0 < i < steps:
            mid = start + 3 * i - 1
            if i == 1:
                b.f.extend([(start, mid - 1, mid), (start, mid, mid + 1)])
            else:
                for j in [mid - 1, mid]:
                    b.f.extend([(j - 3, j, j + 1), (j - 3, j + 1, j - 2)])
            if i == steps - 1:
                b.f.extend([(mid - 1, mid + 2, mid), (mid, mid + 2, mid + 1)])
    p = np.array(points)
    p[:, :2] += xy
    # Rest the lowest point on this level’s triangles, with 0.8 mm to avoid flicker.
    p[:, 2] += max(land(x, y) - z for x, y, z in p) + 0.0008
    b.v.extend(p)
    b.c.extend(colors)


def build(level, land):
    material = materials.material("dry litter", rough=0.79)
    for group, (name, (origin, runs)) in enumerate(RUNS.items()):
        b = Batch()
        for run, (count, spread, path) in enumerate(runs):
            seed = [77, group, run]
            points = drift(seed, count, spread, path)
            rng = np.random.default_rng([*seed, 1])
            for xy in points[: round(count * [1, 0.66, 0.48, 0.21][level])]:
                blade(b, rng, level, xy, land)
        b.make(name, material, [*origin, float(plan.ground(*origin))])
