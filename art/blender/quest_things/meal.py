"""A folded broad leaf with four live creases. Keep the last bite in the same mesh."""

import itertools
from math import cos, pi, sin, tau

import numpy as np
from place.geometry import Batch


def dish(x, y):
    return -0.021 + 0.006 * (x / 0.09) ** 4 + 0.004 * (y / 0.053) ** 4


def wrapper(lod, opened, *, loose=False):
    """Position of the material edge stays continuous as each flap opens."""
    batch = Batch()
    n = (37, 23, 13)[lod]
    m = (21, 13, 9)[lod]
    x, y = np.meshgrid(np.linspace(-0.081, 0.081, n), np.linspace(-0.042, 0.042, m))
    z = dish(x, y)
    batch.grid(np.stack((x, y, z), axis=2), [0.86, 0.90, 0.78], np.stack((0.34 + x * 1.48, 0.5 + 2.9 * y), axis=2))
    # Ends tuck under the two long faces. Free corners wrinkle more than the fold.
    for which in (0, 1):
        for side in (-1, 1):
            u, t = np.meshgrid(np.linspace(-1, 1, m if which else n), np.linspace(0, 1, (17, 11, 7)[lod]))
            v = u * side * (-1 if which else 1)
            span = 0.042 if which else 0.081
            edge = 0.081 if which else 0.042
            h = 0.034 if which else 0.038 + 0.002 * side
            over = (0.056 - 0.018 * abs(v)) if which else (0.061 + side * 0.004 - 0.035 * np.abs(v) - 0.019 * v * side)
            foot = side * edge
            zz = dish(foot, v * span) if which else dish(v * span, foot)
            w = np.clip(t / 0.375, 0, 1)
            q = np.maximum(0, (t - 0.375) / 0.625)
            arc = np.sin(w * pi)
            # The fold lifts first, and the leaf relaxes from the middle out.
            angle = opened * (1.22 + 0.12 * np.cos(4 * v))
            top = opened * (2.87 - 0.15 * np.sin(6 * v + side))
            away = edge + h * w * np.sin(angle) + 0.003 * arc - np.cos(top) * over * q
            level = zz + h * w * np.cos(angle) + np.sin(top) * over * q
            crest = (0.005 + 0.002 * side) * (1 - v**2)
            level += (1 - opened) * crest * np.sin(q * pi)
            rough = 0.00053 * np.sin(31 * v + 8 * t + side) + 0.00023 * np.sin(56 * v + 17 * t)
            level += t * rough - 0.0025 * t * np.cos(4 * v)
            away += w * rough
            along = span * v * (1 + arc * 0.075 - q * (0.56 if which else 0.056) * (1 - opened))
            # Pinch the short ends along a diagonal. The long seam turns under at that crease.
            if which:
                crease = np.maximum(0, 1 - abs(v) - abs(w * 2 - 1))
                away -= (1 - opened) * (0.004 * crease + 0.003 * w)
            else:
                turn = np.clip((abs(v) - 0.66) / 0.34, 0, 1)
                level -= (1 - opened) * q * turn * 0.010
                along *= 1 - (1 - opened) * q * turn * 0.19
                away += (1 - opened) * turn * 0.002 * np.sin(pi * q)
            a, b = (side * away, along) if which else (along, side * away)
            raw = side * (edge + h * w + over * q)
            ux, uy = (raw, v * span) if which else (v * span, raw)
            tint = (0.83 + 0.1 * np.cos(5 * u + side) + 0.05 * t)[..., None] * np.array([1, 0.95, 0.84])
            batch.grid(np.stack((a, b, level), axis=2), tint, np.stack((0.34 + 1.48 * ux, 0.5 + 2.9 * uy), axis=2))
    # Press soft corners and waist into the shape of the meal.
    p = np.array(batch.v)
    x, y, z = p.T
    contraction = 1 - opened
    p[:, 0] *= 1 - contraction * 0.053 * (np.abs(y) / 0.049) ** 4
    p[:, 1] *= 1 - contraction * (0.102 * (np.abs(x) / 0.087) ** 4 + 0.034 * np.sin(54 * x))
    p[:, 2] -= contraction * (0.0025 * np.sin(x * 51) + 0.005 * (x / 0.088) ** 4) * np.clip((z + 0.02) / 0.038, 0, 1)
    batch.v = list(p)
    # Crumbs stay in the leaf when the last bite transfers to the boy.
    for j, (x, y) in enumerate([(-0.014, -0.023), (-0.009, -0.026), (0.008, -0.031)]):
        flake(
            batch,
            lod,
            (x, y, 0),
            (0.0032 + 0.001 * sin(5 * j), 0.0013 + 0.00058 * cos(7 * j), 0.0012),
            j * 1.45,
            j,
            crumb=True,
        )
    tie(batch, lod, opened, loose)
    return batch


def tie(batch, lod, opened, loose):
    # A single flattened plant fibre, knotted above the overlapping seam.
    count = (57, 35, 23)[lod]
    theta = np.linspace(0, tau, count)

    def band(path, width):
        across = np.linspace(-1, 1, 5 if lod == 0 else 3)
        delta = np.gradient(path, axis=0)
        x_axis = np.tile([1.0, 0.0, 0.0], (len(delta), 1))
        up = np.cross(delta, x_axis)
        up /= np.maximum(1e-8, np.linalg.norm(up, axis=1, keepdims=True))
        sweep = path[:, None, :] + across[None, :, None] * width * x_axis[:, None, :]
        sweep += up[:, None, :] * ((1 - across**2) * 0.00042)[None, :, None]
        uv = np.stack(np.meshgrid(0.711 + 0.018 * across, np.linspace(0.032, 0.97, len(path))), axis=2)
        batch.grid(sweep, [1, 0.96, 0.88], uv)

    def round_corner(x):
        return np.sign(x) * abs(x) ** 0.33

    y = 0.0485 * round_corner(np.sin(theta))
    z = 0.0242 * round_corner(np.cos(theta)) + 0.0005
    path = np.stack((0.006 + 0.093 * y + 0.002 * np.cos(3 * theta), y, z), axis=1)
    if loose or opened:
        # The band unrolls on either side of the parcel before the leaf opens.
        path[:, 1] = np.linspace(0.126, -0.126, len(path))
        path[:, 2] = -0.021 + z * 0.068
        path[:, 0] -= 0.163 * min(1, 2 * opened)
    band(path, 0.0036)
    knot = path[0]
    loop = np.linspace(0, 3.8 * pi, 33 if not lod else 17)
    twist = np.stack([0.0042 * np.sin(loop), 0.00083 * loop - 0.005, 0.003 * np.cos(loop)], axis=1) + knot
    n = len(batch.v)
    batch.tube(twist, 0.00175, [1, 0.89, 0.71], 6, caps=False)
    batch.uv[n:] = np.array(batch.uv[n:]) * [2.2, 5] + [0.695, 0.15]
    for side in (-1, 1):
        a = np.linspace(0, 1, (19, 11, 8)[lod])
        delta = np.stack(
            (
                0.004 * np.sin(3 * pi * a) + side * 0.024 * a * a,
                side * (0.004 * np.sin(4 * pi * a) + 0.018 * a),
                0.001 + 0.003 * np.sin(3 * pi * a) + a * 0.003,
            ),
            axis=1,
        )
        band(delta + knot, 0.0021)


def flake(batch, lod, point, scale, angle, seed, hidden=False, crumb=False):
    """Closed lenticular pieces split across the grain. Fibre ends round off into the oil."""
    n = (9, 7, 5)[lod]
    a, t = np.meshgrid(np.linspace(0, tau, n), np.linspace(-pi / 2, pi / 2, (8, 6, 4)[lod]))
    edge = np.cos(t).clip(0, 1) ** 0.78
    x = scale[0] * np.sin(t)
    y = scale[1] * np.cos(a) * edge
    z = scale[2] * np.sin(a) * edge
    if not crumb:
        # An oblique split fans a flake out at one end but stays buried at the other.
        y *= 1 - 0.43 * np.sin(t)
        z += 0.51 * y * sin(seed * 2.7) + 0.21 * x * cos(seed * 3.4)
        x += 0.32 * y + 0.0012 * np.sin(4 * a + seed) * edge
        z += 0.0007 * np.sin(6 * a + seed + 4 * t) * edge
    z += scale[2] * (0.17 * np.sin(3 * a + seed) * edge + 0.28 * np.cos(t))
    x += scale[0] * 0.086 * np.cos(a * 4 + seed) * edge
    xx = point[0] + x * cos(angle) - y * sin(angle)
    yy = point[1] + y * cos(angle) + x * sin(angle)
    zz = point[2] + z + 0.24 * x
    if crumb:
        zz = dish(xx, yy) + scale[2] * 0.82 + z + 0.00018
    p = np.stack((xx, yy, zz), axis=2)
    if hidden:
        p[:] = 0
    if crumb:
        uv = np.stack((0.842 + 0.046 * np.sin(t), 0.11 + 0.279 * a / tau), axis=2)
    else:
        uv = np.stack((0.19 + 0.035 * np.sin(t) + 0.063 * (seed % 9), 0.692 + 0.107 * a / tau), axis=2)
    batch.grid(p, [0.99, 0.96, 0.88], uv)


def fish(lod, broken=False, last=False):
    """A continuous blistered crown wraps over the sides of each torn section."""
    batch = Batch()
    ends = (-0.014, 0.019, 0.044, 0.073, 0.098)
    for i, (start, stop) in enumerate(itertools.pairwise(ends)):
        a, t = np.meshgrid(np.linspace(0, tau, (29, 19, 13)[lod]), np.linspace(-pi / 2, pi / 2, (13, 9, 6)[lod]))
        u = 0.5 + 0.5 * np.sign(t) * abs(np.sin(t)) ** 0.79
        radius = np.cos(t).clip(0, 1) ** 0.33
        along = start + (stop - start) * u
        taper = 0.96 - 0.35 * ((along - 0.024) / 0.084) ** 2
        lean = radius * np.sin(a)
        offset = (
            np.array([(-0.004, -0.003, 0, 0.003)[i], (0.006, -0.007, 0.007, -0.007)[i], 0.001 * sin(i)])
            if broken
            else np.zeros(3)
        )
        x = (
            along
            + radius
            * (0.0037 * np.cos(2 * a + along * 44) + 0.0024 * np.sin(a * 4 + along * 61) + 0.0008 * np.sin(9 * a))
            + -0.006 * lean
        )
        y = 0.0235 * taper * radius * np.sign(np.cos(a)) * abs(np.cos(a)) ** 0.65
        y += radius * (0.002 * np.sin(37 * along) + 0.0011 * np.sin(5 * a + along * 286))
        z = 0.0132 * taper * radius * np.sign(np.sin(a)) * abs(np.sin(a)) ** 0.59
        z += radius * (0.0011 * np.cos(7 * a + along * 112) + 0.0012 * np.sin(a + along * 275)) - 0.002 * (1 - taper)
        pos = np.stack((x, y, z), axis=2) + offset
        uv = np.stack((0.05 + (along + 0.014) * 7.9, 0.05 + 0.88 * a / tau), axis=2)
        if last and i:
            pos[:] = 0
        batch.grid(pos, [1, 0.965, 0.94], uv)
        # Rounded muscle layers, broadest at the broken end. Keep the last piece local to its pivot.
        rng = np.random.default_rng(31 + i)
        count = (13, 9, 6)[lod] if not i else (4, 2, 1)[lod]
        for k in range(count):
            across = k / (count - 1) if count > 1 else 0.5
            point = np.array(
                [start + rng.uniform(-0.003, 0.003), 0.029 * (across - 0.5), -0.003 + rng.uniform(-0.004, 0.005)]
            )
            point[0] += 0.004
            if i:
                point[0] += 0.006
                point[1] = (-0.020 if k % 2 else 0.019) * taper.mean()
            scale = [rng.uniform(0.005, 0.009), rng.uniform(0.0043, 0.0079), rng.uniform(0.0013, 0.0029)]
            flake(batch, lod, point + offset, scale, rng.uniform(-0.57, 0.18), k, last and i)
    return batch
