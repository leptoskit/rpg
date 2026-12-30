"""An umbrella of paired leaflets. Match forest.shy's hinges and soil-line pivot."""

import itertools
from math import cos, pi, sin, tau
from random import Random

import numpy as np
from mathutils import Vector as V
from place.geometry import Batch

Z = V((0, 0, 1))


def ray(a):
    return V((cos(a), sin(a), 0))


def stem(batch, path, radius, tint, sides, strip=0.54):
    start = len(batch.uv)
    batch.tube(path, radius, tint, sides, caps=False)
    uv = np.array(batch.uv[start:])
    batch.uv[start:] = uv / np.maximum(uv.max(0), 1e-6) * [0.07, 0.88] + [strip, 0.06]


def soil(batch, lod):
    rng = Random(52)
    n = (42, 24, 15)[lod]
    profile = [
        (-0.055, 0.001),
        (-0.052, 0.018),
        (-0.045, 0.033),
        (-0.036, 0.041),
        (-0.025, 0.048),
        (-0.014, 0.052),
        (-0.004, 0.049),
        (0.004, 0.037),
        (0.008, 0.018),
        (0.008, 0.0001),
    ]
    rows = []
    colours = []
    for z, r in profile:
        row, pigments = [], []
        for j in range(n):
            a = j * tau / n
            u = r * (0.97 + 0.106 * sin(4 * a + z * 47) + 0.069 * cos(7 * a) + rng.uniform(-0.088, 0.088))
            row.append(ray(a) * u + Z * (z + rng.uniform(-0.0035, 0.0035) * min(1, r / 0.016)))
            pigments.append(np.array([0.86, 0.709, 0.52]) * rng.uniform(0.55, 1))
        rows.append(row + [row[0]])
        colours.append(pigments + [pigments[0]])
    # Three mirrored panels keep mud grains round across the long equator.
    u = 0.648 + 0.332 * (1 - abs((np.linspace(0, 3, n + 1) % 2) - 1))
    uv = np.stack(np.meshgrid(u, np.linspace(0.1, 0.43, len(rows))), axis=2)
    batch.grid(rows, colours, uv)
    batch.clod_faces = len(batch.f)
    # Earth left between the fine roots. A damp green fringe on the shaded flank.
    for k in range((21, 11, 4)[lod]):
        j = rng.randrange(n)
        i = rng.randrange(3, 9)
        p = rows[i][j].lerp(rows[i][j + 1], rng.random())
        axis = (p + Z * 0.029).normalized()
        size = rng.uniform(0.0009, 0.0049)
        moss = i >= 6 and p.x > 0.007
        tint = np.array([0.46, 0.72, 0.065] if moss else [0.95, 0.84, 0.64]) * rng.uniform(0.35, 1)
        start = len(batch.uv)
        batch.tube(
            [p + axis * size * t for t in (-0.74, 0.24, 0.83, 1.03)],
            [size * 0.81, size, size * 0.68, size * 0.21],
            tint,
            5,
            caps=False,
            rough=0.17,
        )
        batch.uv[start:] = np.array(batch.uv[start:]) * 2.1 + [0.7, rng.uniform(0.1, 0.37)]
    cream = np.array([0.88, 0.72, 0.49])
    for i in range((5, 4, 2)[lod]):
        j = round((i * 2.4 - 2.13) * n / tau) % n
        side = ray(j * tau / n + pi / 2)
        outward = ray(j * tau / n)
        anchors = [
            rows[k][j] + outward * (0.00116 + 0.0017 * sin(1.88 * k + i)) + side * 0.004 * sin(1.3 * k + i)
            for k in range(8, 1, -1)
        ]
        path = [anchors[0] - outward * 0.006]
        for a, b in itertools.pairwise(anchors):
            path.extend([a.lerp(b, 0.20), a.lerp(b, 0.8) + outward * 0.00032])
        path.append(anchors[-1] - outward * 0.004 - Z * 0.003)
        t = np.linspace(0, 1, len(path))
        glazing = np.clip(0.67 + 0.44 * np.sin(17 * t + i * 4.8), 0.12, 1)
        taper = (0.00069 + 0.00034 * cos(i * 1.94)) * (1 - t) ** 1.22 + 0.000021
        stem(batch, path, taper, glazing[:, None, None] * cream, 3)
        forks = (3, 6, 8, 10) if i in (0, 3) else (3, 6, 8)
        for k in forks if not lod else (5,):
            p = path[k]
            fork = side * (1 if k % 2 else -1)
            stem(
                batch,
                [
                    p,
                    p + fork * 0.003 + outward * 0.0013 - Z * 0.002,
                    p + fork * 0.006 - Z * 0.007 + outward * 0.002,
                    p + fork * 0.011 - Z * 0.016 - outward * 0.0001,
                ],
                [0.00033, 0.00025, 0.00017, 0.000018],
                cream,
                3,
            )


def rosette(lod, fold, carried):
    batch = Batch()
    if carried:
        soil(batch, lod)
    base = Z * 0.048
    stem(batch, [Z * 0, V((0.003, 0, 0.026)), base], [0.0038, 0.0029, 0.0025], (0.32, 0.22, 0.068), 7)
    if not lod:
        for k in range(29):
            u = k / 29
            d = ray(2.4 * k)
            a = V((0.003 * sin(pi * u), 0, 0.048 * u)) + d * (0.0032 - 0.001 * u)
            stem(batch, [a, a + d * 0.0019 + Z * 0.00076], [0.00016, 0.000018], (0.66, 0.19, 0.04), 3)
    for i in range((9, 8, 6)[lod]):
        a = i * 2.4 + 0.78
        outward, side = ray(a), ray(a + pi / 2)
        young = i >= 6
        length = (0.091 + 0.008 * sin(i * 4)) * (0.73 if young else 1)
        tilt = (0.86 if young else 0.14) + 0.196 * sin(2 * i)
        tilt += (1.51 - 0.046 * cos(i) - tilt) * fold
        along = outward * cos(tilt) + Z * sin(tilt)
        normal = along.cross(side)
        steps = (6, 4, 3)[lod]
        path = [
            base + outward * 0.0019 + length * (along * t + normal * (0.12 - 0.23 * fold) * sin(pi * t))
            for t in np.linspace(0, 1, steps + 1)
        ]
        if i == 7:
            for k in range(steps + 1):
                a = 4.43 * k / steps
                path[k] = base + outward * (0.014 * sin(a) + 0.044 * k / steps) + Z * 0.015 * (1 - cos(a))
        stem(batch, path, np.linspace(0.00142, 0.00044, steps + 1), (0.65, 0.79, 0.18), (4, 3, 3)[lod])
        count = (7, 6, 5)[lod]
        for j in range(count + 1):
            tip = j == count
            t = min(1, (j + 1) / (count + 0.6))
            for sign in (1,) if tip else (-1, 1):
                phase = (t - 0.0001) * steps
                k = int(phase)
                p = path[k].lerp(path[k + 1], phase - k)
                angle = 0.37 + 0.49 * t * t + fold * 0.24
                curl = 0.20 + 1.10 * fold + 0.055 * sin(i * 7 + j * 3)
                cross = side * sign * cos(curl) + normal * sin(curl)
                axis = cross * cos(angle) + along * sin(angle)
                width = sign * (along * cos(angle) - cross * sin(angle))
                if tip:
                    axis = (path[-1] - path[-2]).normalized()
                    width = -side
                size = (0.015 if tip else 0.014 + 0.008 * t) * (0.44 if i == 7 else 0.84 if young else 1)
                tint = np.array([0.99, 0.99, 0.21] if young else [0.68, 0.86, 0.15]) * (0.72 + 0.16 * t + 0.1 * sin(i))
                # Rounded asymmetric tip and a V-shaped midrib. No alpha cards.
                grid = []
                uv = []
                colour = []
                for v in (
                    np.array([0.0, 0.092, 0.30, 0.57, 0.80, 0.95, 1.0])
                    if lod == 0
                    else np.linspace(0, 1, (7, 5, 4)[lod])
                ):
                    row = []
                    coords = []
                    shade = []
                    radius = (0.395 if tip else 0.268) * (0.083 + sin(pi * v**1.18) ** 0.40)
                    for u in np.linspace(-1, 1, 3 if lod == 0 else 2):
                        bulge = (
                            0.052 * sin(pi * v)
                            - 0.045 * v * v
                            + (0.031 * abs(u) + 0.032 * u * sin(5 * i + j)) * sin(pi * v)
                        )
                        row.append(p + size * (axis * v + width * (u * radius) + normal * bulge))
                        coords.append([0.26 + 0.206 * u * radius / (0.395 if tip else 0.268), 0.04 + v * 0.92])
                        shade.append(tint * (0.66 + 0.34 * min(1, v * 4)))
                    grid.append(row)
                    uv.append(coords)
                    colour.append(shade)
                # Along cross width points to the front on both sides of the rachis.
                batch.grid(grid, colour, np.array(uv))
    return batch
