"""Rows of lapped palm from eaves to roll, on the two hipped roofs."""

import numpy as np
from place.blades import straw_uv
from survey import AT, RIDGE


def rise(p, main):
    x, y = p[..., 0], p[..., 1]
    u = (y - 118) / 4 if main else (x - 68) / 4
    return 0.048 * u * u + 0.025 * np.sin(u * 6.2) + 0.016 * np.sin(x * 3 + y * 2)


def build(straw, frame, level, main, bounds):
    x0, x1, y0, y1 = bounds
    rng = np.random.default_rng(541 + main)
    z = 2.35 if main else 2.18
    corners = np.array(
        [[x0 - 1.47, y0 - 1.13, z], [x1 + 1, y0 - 1.13, z], [x1 + 1, y1 + 1.28, z], [x0 - 1.47, y1 + 1.28, z]]
    )
    a, b = (
        np.array([[RIDGE[0], 113.6, RIDGE[2] - 0.15], [RIDGE[0], 120.4, RIDGE[2] - 0.15]])
        if main
        else np.array([[65.25, 105.4, 4.1], [71.6, 105.4, 4.1]])
    )
    if main:
        b = np.array(AT["roof_corner"]) - [0, 0, 0.15]
        c = np.array(AT["roof_back"]) - [0, 0, 0.15]
        # The return over the north range carries the goat round the corner.
        corners = np.array([corners[0], corners[1], [x1 + 1, 117.9, z], [83, 117.9, z], [83, y1 + 1.28, z], corners[3]])
        ridge = np.array([a, a, b, c, c, b])
    else:
        ridge = np.array([a, b, b, a])
    base = rise(np.array(RIDGE), main)
    for i in range(len(corners)):
        left, right = corners[i - 1], corners[i]
        top, end = ridge[i - 1], ridge[i]

        def slope(u, t, left=left, right=right, top=top, end=end, i=i):
            u, t = np.broadcast_arrays(u, t)
            foot = left + (right - left) * u[..., None]
            head = top + (end - top) * u[..., None]
            p = foot + (head - foot) * t[..., None]
            p[..., 2] += (
                (rise(p, main) - base) * (1 - t)
                - 0.11 * np.sin(t * np.pi)
                + (0.03 * np.sin(13 * u + i * 4) + 0.023 * np.cos(29 * u)) * (1 - t)
            )
            return p

        length = np.linalg.norm(right - left)
        n = int(length * [6, 4, 3, 2][level])
        u, t = np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, 14 - 2 * level))
        p = slope(u, t)
        uv = straw_uv(p, 0, 16)
        uv *= [2 * round(length), 3]
        straw.grid(p, [0.31, 0.173, 0.077], uv)
        # Thin rafters reach right out under the ragged tips.
        for u in np.linspace(0.03, 0.97, int(length / 0.46)):
            path = slope(u, np.linspace(0.028, 1, 8)) - [0, 0, 0.042]
            frame.tube(path, 0.051, 0.68, 8 - level, rough=0.028)
        path = slope(0, np.linspace(0.02, 1, 15))
        frame.tube(path, 0.085, 0.5, 8, rough=0.039)
        lip = slope(np.linspace(0, 1, 42), 0.037)
        frame.tube(lip, 0.056, 0.74, 9 - level, rough=0.035)
        rows = 7 if main else 5
        for j in range(rows):
            t = j / rows
            run = length * (1 - t) + np.linalg.norm(top - end) * t
            count = max(2, int(run / [0.036, 0.066, 0.122, 0.237][level]))
            if j == 0:
                points = np.stack([slope(np.linspace(0, 1, n), 0) + [0, 0, d] for d in [0, 0.095, 0.237]])
                straw.grid(points, [0.32, 0.185, 0.082], straw_uv(points, 0, 16) * [round(length) * 2, 1])
                count *= 2
            # Each strip is folded down its centre and offset over the course below.
            uv = straw_uv(np.zeros((3, 3)), 0)
            for k in range(count):
                u = (k + rng.random() * 0.61) / count
                width = rng.uniform(0.69, 1.12) / count
                extra = rng.uniform(0.007, 0.058 if j == 0 else 0.123)
                if j:
                    extra += 0.024 * np.sin(21 * u + 2 * j) + 0.014 * np.cos(46 * u + 3 * j)
                us = u + width * np.array([[-1, 0.05, 1], [-0.98, 0.03, 0.95], [-0.8, 0, 0.85]])
                us[0] += rng.normal(0, 0.044) / max(run, 1)
                us[0] = us[0, 1] + (us[0] - us[0, 1]) * rng.uniform(0.16, 0.85)
                ts = np.array([[t - extra], [t + 0.014], [min(1, t + 1.55 / rows)]])
                points = slope(us, ts)
                points[0, :, 2] -= rng.uniform(0.04, 0.192) if j == 0 else rng.uniform(0.012, 0.061)
                points[..., 2] += np.array([0.206 if j == 0 else 0.192, 0.174, 0.015])[:, None] + rng.uniform(
                    -0.026, 0.026
                )
                points[:, 1, 2] += 0.013
                points[0, 2, 2] -= rng.uniform(0.012, 0.055)
                tint = np.array([0.45, 0.323, 0.213]) * rng.uniform(0.35, 1.24)
                straw.grid(points, tint, uv + [rng.integers(16) / 32, 0])
                if level < 2 and (j == 0 or not k % 2):
                    for sign in [-1, 1]:
                        edge = points[:, 1, :].copy()
                        edge[0] += rng.uniform(-0.042, 0.042, 3)
                        edge[0, 2] -= rng.uniform(0.04, 0.18)
                        edge[1, 2] += 0.025
                        tip = edge + sign * 0.24 * (points[:, 2] - points[:, 0])
                        straw.grid(np.stack((edge, tip), axis=1), tint * 0.91, uv[:, :2])
    bind(frame, level, a, b)
    if main:
        bind(frame, level, b, c)


def bind(frame, level, a, b):
    t = np.linspace(0, 1, round(np.linalg.norm(b - a) * 6) + 1)
    line = a + (b - a) * t[:, None]
    line[:, 2] -= 0.04 * np.sin(np.pi * t) ** 2
    side = np.array([1, 0, 0]) if b[1] != a[1] else np.array([0, 1, 0])
    for k in range(9):
        angle = k * np.pi * 2 / 9
        frame.tube(
            line + 0.108 * (np.cos(angle) * side + np.array([0, 0, np.sin(angle)])),
            0.041,
            [1, 0.81, 0.54],
            7 - level,
            rough=0.06,
        )
    for point in line[1::3]:
        angle = np.linspace(0, 2 * np.pi, 16)
        frame.tube(
            point + 0.155 * np.cos(angle[:, None]) * side + 0.16 * np.sin(angle[:, None]) * [0, 0, 1],
            0.019,
            [1, 0.8, 0.49],
            6,
        )
