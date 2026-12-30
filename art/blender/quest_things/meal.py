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
    for j, (x, y) in enumerate([(-0.016, -0.028), (0.006, -0.031), (-0.004, -0.035)]):
        crumb(batch, lod, x, y, 1.19 + 1.2 * j, j)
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


def crumb(batch, lod, x, y, angle, seed):
    a, t = np.meshgrid(np.linspace(0, tau, (9, 7, 5)[lod]), np.linspace(-1, 1, (8, 6, 4)[lod]))
    w = (1 - abs(t)) ** 0.7
    u = (0.0038 + 0.001 * sin(5 * seed)) * t + 0.00078 * np.sin(3 * a + seed) * w
    v = 0.0018 * w * (np.cos(a) + 0.41 * np.sin(4 * a + seed + 2 * t))
    xx = x + u * cos(angle) - v * sin(angle)
    yy = y + v * cos(angle) + u * sin(angle)
    zz = dish(xx, yy) + (0.00118 * w * (1 + np.sin(a)) + 0.00025 * (1 + t) + v * 0.25)
    uv = np.stack((0.842 + 0.046 * t, 0.11 + 0.279 * a / tau), axis=2)
    batch.grid(np.stack((xx, yy, zz), axis=2), [0.92, 0.68, 0.38] if seed else [0.46, 0.22, 0.087], uv)


def muscle(batch, lod, index, offset):
    """A torn lamella, drawn from its loose tip back up under the skin. Dimensions in mm."""
    a, t = np.meshgrid(np.linspace(0, tau, (13, 9, 6)[lod]), np.linspace(0, 1, (15, 10, 6)[lod]))
    # Adjacent flakes share a lie but tear at different depths.
    x0 = (-9, -5, -1, 2, 5, 8, 11, 13)[index]
    reach = (2, 5, 8, 5, 8, 11, 6, 5)[index]
    peak = (8, 10, 13, 8, 11, 13, 8, 10)[index]
    phi = index * 2.38
    w = np.sin(pi * t).clip(0, 1) ** 0.39 * (0.55 + t * 1.05)
    across = (5.31 + 0.82 * cos(phi)) * np.cos(a) * w
    across += 0.42 * w * np.sin(3 * a + phi + 7 * t)
    thickness = (1.41 + 0.54 * sin(phi)) * w * np.sin(a) + across * (0.34 + 0.25 * sin(phi))
    thickness += 0.28 * w * np.sin(6 * a + phi + t * 4)
    x = x0 + across - (1 - t) * (13.7 + 1.85 * sin(phi) if index > 1 else 5.2) + 0.89 * np.sin(5 * t + phi)
    y = -8.6 - (1 - t) * reach + 4.65 * t**2 + thickness + 0.9 * np.cos(4 * t + phi)
    z = (1.7 + 1.1 * sin(phi)) * (1 - t) + peak * t + 0.75 * np.sin(4.8 * t + phi) - 0.76 * thickness
    torn = (1 - t) ** 2 * (1.33 + 0.73 * cos(phi)) * np.sin(a * 4 + phi) * w
    x += 2.4 * torn
    y += 1.48 * torn
    z = np.clip(z + 0.67 * torn, 0.1, 8.6 + 0.14 * x + 0.4 * np.sin(phi + t * 5))
    p = np.stack((x, y, z - 15.45), axis=2) * 0.001 + offset
    light = (0.49 + 0.43 * np.sin(pi * t) - 0.21 * np.sin(a) * w)[..., None]
    juice = np.clip(1 - 4 * t, 0, 1) + np.clip(4.7 * t - 3.7, 0, 1)
    tint = np.minimum(1, light * (np.array([1.14, 1.065, 0.99]) - juice[..., None] * [0.29, 0.53, 0.71]))
    batch.grid(p, tint, np.stack((0.057 + 0.11 * index + 0.095 * a / tau, 0.64 + 0.33 * t), axis=2))


def fish(lod, broken=False, last=False):
    """Four parts of a grilled fillet. The cut at the thin end exposes eight flakes."""
    batch = Batch()
    ends = (-28, 26, 50, 76, 103)
    for i, (start, stop) in enumerate(itertools.pairwise(ends)):
        m, n = ((11, 7, 5)[lod], (21, 15, 9)[lod]) if i else ((21, 13, 8)[lod], (33, 21, 13)[lod])
        a, t = np.meshgrid(np.linspace(0, tau, n), np.linspace(0, 1, m))
        u = 0.5 - 0.5 * np.cos(pi * t)
        r = np.sin(pi * t).clip(0, 1) ** 0.31
        s = start + (stop - start) * u
        side = np.sign(np.cos(a)) * abs(np.cos(a)) ** 0.55
        up = np.sign(np.sin(a)) * abs(np.sin(a)) ** 0.56
        lift = (up * r + 1) / 2
        taper = np.interp(s, [-28, -9, 23, 60, 103], [0.42, 0.76, 0.99, 1.05, 0.71])
        bite = np.clip(1.5 - ((s - 3) / 16) ** 2, 0, 1) * np.maximum(-side, 0)
        x = s + r * (3.2 * side + 1.6 * np.sin(3 * a + 0.21 * s) - 0.94 * up)
        y = 16.5 * side * r * taper + 2.19 * bite * (1 - lift**4)
        y += r * (0.77 * np.sin(4 * a + s * 0.68) + 0.96 * np.cos(0.32 * s))
        z = lift * (16.4 * taper + 0.97 * np.cos(0.24 * s) + 1.23 * np.sin(3 * a + s * 0.22))
        z += r * lift * (0.33 * np.sin(9 * a + 1.4 * s) + 0.56 * np.cos(5 * a + 0.77 * s))
        offset = np.zeros(3)
        if broken:
            offset = np.array([(-4, -1, 2, 5)[i], (6, -7, 7, -7)[i], sin(i)]) * 0.001
        p = np.stack((x, y, z - 15.45), axis=2) * 0.001 + offset
        if last and i:
            p[:] = 0
        uv = np.stack((0.028 + (s + 28) * 0.0072, 0.028 + 0.55 * a / tau), axis=2)
        tint = np.array([1, 0.94, 0.84]) * (0.47 + 0.53 * lift)[..., None]
        batch.grid(p, tint, uv)
        if not i:
            for index in range(8):
                muscle(batch, lod, index, offset)
    return batch
