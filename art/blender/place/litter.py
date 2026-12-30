"""Ground litter shared by the swept square and the landing."""

import math

import numpy as np
from kit import srgb
from mathutils.bvhtree import BVHTree

from .geometry import unit

UP = np.array([0.0, 0.0, 1.0])


def ground_height(points, faces):
    """Rest litter on the triangles the player sees at the current level."""
    tree = BVHTree.FromPolygons(points, faces, all_triangles=True)

    def land(x, y):
        point, *_ = tree.ray_cast((x, y, 2), (0, 0, -1))
        if point is None:
            raise ValueError(f"Litter outside the ground at {(x, y)}")
        return point.z

    return land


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


def blade(b, rng, level, xy, land, *, close=False, scale=1, masked=False):
    a = rng.uniform(0, math.tau)
    d, side = unit(a), unit(a + math.pi / 2)
    length = rng.uniform(0.054, 0.179) * scale
    width = length * rng.choice([0.103, 0.163, 0.20])
    curl = rng.uniform(0.048, 0.41)
    roll = rng.uniform(-0.74, 0.74)
    turn = rng.uniform(-0.36, 0.36)
    broken = rng.random() < 0.29
    end = rng.uniform(0.51, 0.85) if broken else 1
    brown = srgb(rng.choice(["70482a", "927053", "bf8f56", "997044", "7a5534", "c9a467", "443529", "ad8245"]))
    if masked:
        from . import plants

        # Keep the scatter stream intact. The same four or six triangles carry
        # the midrib and cut edge, with a free tip curling away from the clay.
        length = min(length, 0.144)
        width = min(width, 0.028)
        steps = 3 if level == 0 and length > 0.137 else 2
        t = np.linspace(0, end, steps + 1)
        spine = (t - 0.45)[:, None] * length * d + (width * turn * np.sin(4 * t))[:, None] * side
        spine += (length * curl * (t - 0.38) ** 2)[:, None] * UP
        edge = width * (side + (0.46 * roll + 0.24 * np.cos(a + 5 * t))[:, None] * UP)
        points = np.stack((spine + edge, spine - edge), axis=1)
        points[:, :, :2] += xy
        points[:, :, 2] += max(land(x, y) - z for x, y, z in points.reshape(-1, 3)) + 0.0008
        uv = plants.uv(plants.BLADE, 2, len(t))
        uv[..., 1] = uv[0, 0, 1] + (uv[..., 1] - uv[0, 0, 1]) * end
        tint = brown * [1.28, 0.87, 1.03] + [0.134, 0.049, 0.014]
        b.grid(points, tint * (1.04 - 0.26 * t)[:, None, None], uv)
        return

    # Two folded halves share a spine. The first and last rows taper to points.
    steps = [12, 6, 4, 2][level] if close else [5, 3 + int(length > 0.14), 3, 2][level]
    if close:
        # Use one blade on the right of the atlas. Crossing the whole sheet
        # puts a strip of pale thatch across every fallen leaf.
        lane = int(4 * a / math.tau)
        brown *= [0.74, 0.67, 0.56]
    points, colors = [], []
    start = len(b.v)
    for i in range(steps + 1):
        t = end * i / steps
        axis = (t - 0.45) * length * d + width * turn * math.sin(4 * t) * side
        axis += (curl * length * (t - 0.31) ** 2 + width * 0.16 * math.cos(6 * t + a)) * UP
        w = width * math.sin(math.pi * t) ** 0.73
        for k in (0,) if i in (0, steps) else (-1, 0, 1):
            edge = k * w * (1 + 0.1 * math.cos(19 * t + a + k))
            lift = abs(edge) * (0.29 + 0.27 * math.sin(7 * t)) + edge * (roll + 0.29 * math.cos(a + t * 6))
            if close:
                lift += abs(edge) * 0.42 * t + 0.007 * math.sin(a) * t**3
                if k == 0:
                    lift += 0.0013 * math.sin(math.pi * t)
                else:
                    # The two crisp margins curl independently as the blade dries.
                    lift += abs(edge) * (0.23 + 0.18 * math.sin(10 * t + 2 * a + k))
                    edge *= 0.87 + 0.10 * math.cos(9 * t + 2 * a + k)
            points.append(axis + side * edge + UP * lift)
            colors.append(brown * (1.28 if k == 0 else 0.88 + k * 0.125) * (1.01 - 0.29 * t))
            if close:
                b.uv.append((0.5 + (lane + 0.5 + 0.4375 * k) / 8, 0.01 + 0.98 * t))
            else:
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


def crumb(b, rng, x, y, z):
    r = rng.uniform(0.003, 0.022)
    p = np.array([x, y, z - 0.004])
    a = rng.random() * 6.28
    base = [p + r * unit(a + j * 2.094) for j in range(3)]
    tint = np.array([0.072, 0.050, 0.032]) * rng.uniform(0.85, 1.25)
    i = len(b.v)
    b.v.extend([*base, p + r * 0.36 * UP])
    b.c.extend([tint * 0.72, tint * 0.72, tint * 0.72, tint])
    b.uv.extend([(0, 0), (1, 0), (1, 1), (0, 1)])
    b.f.extend([(i + j, i + (j + 1) % 3, i + 3) for j in range(3)])
