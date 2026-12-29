"""The Shed origin is the village's (100, 124). Distances are in metres."""

import math

import numpy as np
import shed
from kit import noise, smoothstep
from place import blades
from place.geometry import Batch, unit

TREE = np.array([0.0, -24.0, 0.0])
UP = np.array([0.0, 0.0, 1.0])
FLOOR = 0.30
SOUTH = -3.52
# Bearing in the XY plane, run, height where the root leaves the bole, sideways drift.
ROOTS = [
    (9, 4.5, 4.2, 0.28),
    (55, 4.1, 5.1, -0.25),
    (106, 5.7, 3.65, 0.22),
    (145, 5.72, 5.77, -0.33),
    (171, 4.65, 5.0, 0.31),
    (202, 5.1, 4.65, -0.29),
    (248, 6.2, 4.54, 0.37),
    (306, 4.9, 5.8, 0.26),
]


def grade(x, y):
    # A slight rise on the south approach. The camera is 1.55 m above the path.
    return 0.57 * smoothstep(-4, -32, y) + 0.12 * np.exp(-((x / 4) ** 2 + ((y + 24) / 4) ** 2))


def ground(x, y):
    x, y = np.broadcast_arrays(x, y)
    p = np.column_stack((x.ravel(), y.ravel(), np.zeros(x.size)))
    # Feet have worn a shallow trough along the outer lip of the dais.
    hollow = 0.047 * np.exp(-(((y - SOUTH + 0.05) / 0.56) ** 2)) * smoothstep(4.0, 1.4, abs(x + 2.4))
    return (
        grade(x, y)
        - hollow
        + (0.023 * noise(p, 0.56, 2) + 0.008 * noise(p, 2.04, 7) + 0.003 * noise(p, 7, 13)).reshape(x.shape)
    )


def ridge(u):
    return 5.96 + 1.93 * max(0, 1 - u) ** 1.46 - 0.058 * np.sin(3 * np.pi * u)


def roof(u, t, side):
    """From west to east, then ridge to eave. The far hip rolls around the apse."""
    start = -6.99 + (0.78 if side > 0 else 2.41) * t
    end = 3.65 + 1.83 * np.sin(1.72 * t)
    x = start + (end - start) * u
    width = 3.77 * (1 - 0.56 * smoothstep(0.77, 1, u))
    y = side * t * width
    eave = 2.97 + 0.53 * (1 - u) ** 2
    z = ridge(u) * (1 - t) + eave * t - 0.12 * np.sin(np.pi * t) - 0.044 * np.sin(u * 8 + t * 3)
    return np.array([x, y, z])


def roof_base(b, level):
    for side in [-1, 1]:
        for hip in (False, True):
            rows = []
            for t in np.linspace(0, 1, [23, 19, 11, 7][level]):
                if not hip:
                    row = [roof(u, t, side) for u in np.linspace(0, 1, [69, 57, 32, 17][level])]
                else:
                    edge = roof(1, t, side)
                    row = [edge + [0.046 * t * (1 - q * q), edge[1] * (q - 1), 0] for q in np.linspace(1, 0, 9)]
                rows.append(row)
            points = np.array(rows)
            if side < 0:
                points = points[:, ::-1]
            # Bleached inner faces run from the ridge to the wall plate.
            uv = blades.straw_uv(points, 0, 16)
            uv *= [2 if hip else 15, 3]
            b.grid(points, [0.55, 0.295, 0.12], uv)


def buttresses(b, level):
    for k, (angle, length, height, bend) in enumerate(ROOTS):
        a = math.radians(angle)
        axis, across = unit(a), unit(a + math.pi / 2)
        t, v = np.meshgrid(
            np.linspace(0, 1, [90, 55, 29, 13][level]), np.linspace(-1, 1, [39, 22, 12, 7][level]), indexing="ij"
        )
        d = 0.68 + (length - 0.68) * t
        crest = height * (1 - t) ** 2.21 + 0.44 * (1 - t) + 0.09 * np.sin(14 * t + k) + 0.041 * np.cos(24 * t - k)
        # The high flutes spread into low, twisting spurs before they disappear.
        toe = smoothstep(0.43, 0.86, t)
        crown = np.maximum(0, 1 - v * v) ** (0.42 + 0.56 * toe)
        width = (0.46 - 0.34 * t + 0.062 * np.sin(11 * t + k)) * (1 + 0.74 * v**4)
        width += toe * (0.072 + 0.058 * np.cos(22 * t + 3 * v + k))
        drift = bend * np.sin(t * 5) + 0.06 * np.sin(11 * t + v * 0.86 + k) + 0.24 * v * v * np.sin(t * 7)
        p = TREE + d[..., None] * axis + (drift + width * v)[..., None] * across
        p[..., 2] = grade(p[..., 0], p[..., 1]) - 0.15 + crest * crown * (1 - 0.39 * toe)
        p[..., 2] -= 0.23 * t**9 + 0.22 * abs(v) ** 13
        flat = p.reshape(-1, 3)
        relief = (0.103 * noise(flat, 2.1, 47) + 0.041 * noise(flat, 6.5, 12) + 0.011 * noise(flat, 15, 71)).reshape(
            t.shape
        )
        p += relief[..., None] * (UP * crown[..., None] + v[..., None] * across)
        # The narrow crest dries first. Soil collects in the damp folds
        # and in the foot of each flute. Stain the bark, leaving the
        # rib geometry and the scan's normal and occlusion intact.
        side = abs(v.ravel())
        fleck = noise(flat, 1.43, 71) + 0.39 * noise(flat, 7.1, 49)
        fold = smoothstep(0.38, 0.97, side + 0.18 * fleck - 1.08 * relief.ravel())
        base = smoothstep(1.71, 0.71, flat[:, 2] + 0.42 * fleck)
        crust = smoothstep(0.04, 0.81, fleck + 0.34 * fold) * smoothstep(3.5, 0.9, flat[:, 2])
        moss = crust * smoothstep(0.08, 0.71, side + 0.23 * base)
        tint = np.array([0.57, 0.59, 0.58]) + np.outer(smoothstep(0.51, 0.06, side), [0.21, 0.27, 0.38])
        tint *= 1 - (0.36 * fold + 0.19 * base)[:, None]
        tint += moss[:, None] * ([0.087, 0.168, 0.032] - tint)
        above = flat[:, 2] - grade(flat[:, 0], flat[:, 1])
        damp = smoothstep(0.51, 0.05, above + 0.11 * fleck)
        tint *= 1 - np.outer(damp, [0.41, 0.51, 0.61])

        # UV distance follows the folds down both sides and along the back.
        def arc(ax, p=p):
            return np.cumsum(np.linalg.norm(np.diff(p, axis=ax, prepend=p.take([0], axis=ax)), axis=-1), axis=ax)

        uv = np.stack(((arc(1) - arc(1)[:, [v.shape[1] // 2]]) * 0.63, d * 0.74 - p[..., 2] * 0.24 + 1.5 * k), axis=-1)
        b.grid(p[:, ::-1], tint.reshape(p.shape)[:, ::-1], uv[:, ::-1])
    z = np.linspace(0.21, 10, [88, 52, 29, 14][level])
    t, a = np.meshgrid(z, np.linspace(0, 2 * np.pi, [129, 81, 44, 21][level]), indexing="ij")
    r = 1.06 + 1.05 * np.exp(-t * 0.44) + 0.117 * np.cos(8 * a + t * 0.65) + 0.074 * np.sin(5 * a + t * 1.51)
    p = np.stack((r * np.cos(a) - 0.026 * t, r * np.sin(a) - 24 + 0.12 * np.cos(t * 1.2), t), axis=-1)
    fold = smoothstep(-0.04, 0.12, 1.06 + 1.05 * np.exp(-t * 0.44) - r)
    stain = smoothstep(4.2, 0.43, t) * fold
    tint = [0.63, 0.57, 0.51] + stain[..., None] * np.array([-0.43, -0.38, -0.42])
    b.grid(p, tint, np.stack((a * 0.92, t * 0.58), -1))


def figures():
    import noon
    import scene

    b = Batch()
    for d, col, size, sitting in [
        (16.6, 109, 1.75, False),
        (59, 1151, 1.75, False),
        (71, 1245, 1.75, False),
        (34, 555, 1.27, True),
        (34, 722, 1.75, True),
        (34, 837, 1.75, True),
    ]:
        x, y = noon.along(d, col)
        base = np.array([x, y, float(ground(x, y))])
        if sitting:
            base[1] = SOUTH + 0.12
            base[2] = max(ground(*base[:2]) + 0.02, FLOOR - 0.31 * size)

        def joint(u, h, w=0, base=base, size=size):
            return base + (noon.RIGHT * u + UP * h + noon.FORWARD * w) * size

        hip = (FLOOR - base[2]) / size + 0.06 if sitting else 0.53
        for side in [-1, 1]:
            knee = joint(side * 0.052, hip - 0.045 if sitting else 0.275, -0.19 if sitting else 0)
            foot = joint(side * 0.062, 0.02, -0.24 if sitting else 0.05 * side)
            b.tube([foot, knee, joint(side * 0.05, hip)], np.array([0.022, 0.037, 0.064]) * size, 1, 12)
            b.tube([foot, foot - 0.084 * size * noon.FORWARD], size * 0.023, 1, 9)
            b.tube(
                [
                    joint(side * 0.098, hip + 0.265),
                    joint(side * 0.14, hip + 0.13, -0.056),
                    joint(side * 0.11, hip + 0.015, -0.16),
                ],
                np.array([0.038, 0.031, 0.023]) * size,
                1,
                10,
            )
        b.tube(
            [joint(0, hip - 0.06), joint(0, hip + 0.08), joint(0, hip + 0.25), joint(0, hip + 0.31)],
            np.array([0.084, 0.076, 0.118, 0.066]) * size,
            1,
            18,
        )
        b.tube(
            [joint(0, hip + h, -0.026) for h in [0.29, 0.34, 0.385, 0.421, 0.457, 0.47]],
            np.array([0.036, 0.043, 0.058, 0.058, 0.032, 0.006]) * size,
            1,
            16,
        )
    b.make("cycles_figures", scene.flat("Scale", (0.16,) * 3))


def grey():
    import scene

    mat = scene.flat("Block", (0.29,) * 3)
    b = Batch()
    p = np.array([[[x, y, grade(x, y)] for x in [-1200, *range(-30, 61, 2), 1200]] for y in [*range(-42, 70), 1000]])
    b.grid(p, 1)
    b.make("yard", mat)
    b = Batch()
    roof_base(b, 2)
    b.tube([[-6.97, 0, 7.86], [-7.05, 0, 8.35]], 0.065, 1)
    for _, x, y in shed.POSTS:
        b.tube([[x, y, 0], [x, y, 3.31]], 0.162, 1)
    b.tube([[*shed.TALL, 0], [*shed.TALL, 6.92]], 0.19, 1)
    for x0, x1, y0, y1, h in [
        (-6.42, 4.76, SOUTH, 3.36, FLOOR),
        (-6.17, -4.47, SOUTH - 0.5, SOUTH, FLOOR / 2),
        (-3, 3.7, 1.94, 2.55, 0.98),
    ]:
        rim = np.array([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0], [x0, y0, 0]])
        b.grid([rim - 0.05 * UP, rim + h * UP], 1)
        b.grid([rim[[0, 1]] + h * UP, rim[[3, 2]] + h * UP], 1)
    b.tube([[-3.6, 0.32, 0.88], [0.1, 1.1, 0.88]], 0.58, 1, 24)
    b.make("hall", mat)
    b = Batch()
    buttresses(b, 1)
    b.make("great_tree", mat)
    figures()
