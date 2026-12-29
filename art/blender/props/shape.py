"""Closed rings. One grip origin, in metres. The UV seam only splits loops."""

from itertools import pairwise
from math import copysign, cos, exp, pi, sin, tau

import bpy
from place.geometry import link


def fruit(a, t):
    r, z = sin(pi * t), -cos(pi * t)
    r *= 1 - 0.17 * z + (0.026 * sin(3 * a + z) + 0.012 * cos(5 * a - 2 * z)) * r
    x = 0.030 * r * cos(a) + 0.003 * (z * z - 0.2) - 0.002 * z
    y = 0.027 * r * sin(a)
    # Dimple below the woody calyx. Let one shoulder rise above the other.
    return x, y, 0.035 * z - 0.0024 * exp(-70 * (1 - z)) + 0.0018 * r * sin(a + 0.8)


def stone(a, t):
    def worn(x, power):
        return copysign(abs(x) ** power, x)

    r, z = worn(sin(pi * t), 0.81), -cos(pi * t)
    r *= 1 + r * (0.066 * cos(3 * a + z) - 0.039 * sin(5 * a) + 0.023 * cos(7 * a + 2 * z))
    x = r * worn(cos(a), 0.91)
    y = r * worn(sin(a), 0.91) * (1 + 0.12 * x)
    return 0.040 * x, 0.030 * y, 0.015 * worn(z, 0.78) * (1 + 0.17 * y) + 0.0018 * x * y


def surface(mango, coarse):
    points, triangles, uv = [], [], []

    def rings(n, sections, low, high, sample):
        rows = []
        for j in range(sections + 1):
            row = []
            for i in range(1 if j in (0, sections) else n):
                row.append(len(points))
                points.append(sample(tau * i / n, j / sections))
            rows.append(row)
        for j, (lower, upper) in enumerate(pairwise(rows)):
            for i in range(n):
                corners = [(lower, i, j), (lower, i + 1, j), (upper, i + 1, j + 1), (upper, i, j + 1)]
                for order in [(0, 1, 2), (0, 2, 3)]:
                    tri = [corners[k] for k in order]
                    ids = [row[col % len(row)] for row, col, _ in tri]
                    if len(set(ids)) < 3:
                        continue
                    triangles.append(ids)
                    for row, col, line in tri:
                        u = (i + 0.5) / n if len(row) == 1 else col / n
                        uv.append((u, low + (high - low) * line / sections))

    if mango:
        rings(12 if coarse else 32, 8 if coarse else 23, 0.025, 0.865, fruit)
        stalk = [(0, 30), (3.7, 32), (2.3, 33.5), (1.45, 38.5), (1.6, 41), (1.2, 41.3), (0, 41.6)]
        if coarse:
            stalk = [stalk[i] for i in (0, 1, 4, 6)]

        def stem(a, t):
            r, h = stalk[round(t * (len(stalk) - 1))]
            r *= 1 + 0.10 * sin(5 * a + t)
            x = 0.4 + 2.6 * t**2 + r * cos(a)
            return x * 0.001, (t + r * sin(a)) * 0.001, (h + 0.39 * r * t * sin(a)) * 0.001

        rings(6 if coarse else 9, len(stalk) - 1, 0.92, 0.985, stem)
    else:
        rings(14 if coarse else 34, 8 if coarse else 23, 0.025, 0.865, stone)
    mesh = bpy.data.meshes.new("peel" if mango else "pebble")
    mesh.from_pydata(points, [], triangles)
    mesh.shade_smooth()
    mesh.uv_layers.new().data.foreach_set("uv", [v for pair in uv for v in pair])
    mesh.update()
    return mesh


def objects(materials, mango, coarse):
    mesh = surface(mango, coarse)
    mesh.materials.append(next(iter(materials.values())))
    for name, material in materials.items():
        obj = link(name, mesh)
        obj.material_slots[0].link = "OBJECT"
        obj.material_slots[0].material = material
