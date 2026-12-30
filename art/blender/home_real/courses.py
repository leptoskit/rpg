"""Rows of lapped palm from eaves to roll, on the two hipped roofs."""

import numpy as np
from place.blades import straw_uv
from survey import RIDGE


def rise(p, main):
    x, y = p[..., 0], p[..., 1]
    u = (y - 118) / 4 if main else (x - 68) / 4
    return 0.115 * u * u + 0.023 * np.sin(u * 6.2) + 0.015 * np.sin(x * 3 + y * 2)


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
    ridge = np.array([a, a, b, b] if main else [a, b, b, a])
    base = rise(np.array(RIDGE), main)
    for i in range(4):
        left, right = corners[i - 1], corners[i]
        top, end = ridge[i - 1], ridge[i]

        def slope(u, t, left=left, right=right, top=top, end=end, i=i):
            u, t = np.broadcast_arrays(u, t)
            foot = left + (right - left) * u[..., None]
            head = top + (end - top) * u[..., None]
            p = foot + (head - foot) * t[..., None]
            p[..., 2] += (
                rise(p, main)
                - base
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
        rows = 10 if main else 6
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
                extra = rng.uniform(0.012, 0.039 if j == 0 else 0.025)
                us = u + width * np.array([[-1, 0.05, 1], [-0.98, 0.03, 0.95], [-0.8, 0, 0.85]])
                ts = np.array([[t - extra], [t + 0.032], [min(1, t + 1.38 / rows)]])
                points = slope(us, ts)
                points[0, :, 2] -= rng.uniform(0, 0.085) if j == 0 else rng.uniform(0.013, 0.052)
                points[..., 2] += np.array([0.217 if j == 0 else 0.169, 0.195, 0.028])[:, None] + rng.uniform(
                    -0.026, 0.026
                )
                points[:, 1, 2] += 0.013
                points[0, 2, 2] -= rng.uniform(0.012, 0.055)
                tint = np.array([0.55, 0.389, 0.228]) * rng.uniform(0.49, 1.16)
                straw.grid(points, tint, uv + [rng.integers(16) / 32, 0])
                if level < 2 and (j == 0 or not k % 3):
                    for sign in [-1, 1]:
                        edge = points[:, 1, :].copy()
                        edge[0] += rng.uniform(-0.042, 0.042, 3)
                        edge[0, 2] -= rng.uniform(0.04, 0.18)
                        edge[1, 2] += 0.025
                        tip = edge + sign * 0.24 * (points[:, 2] - points[:, 0])
                        straw.grid(np.stack((edge, tip), axis=1), tint * 0.91, uv[:, :2])
    line = np.linspace(a, b, 41)
    line[:, 2] += rise(line, main) - base
    side = np.array([1, 0, 0]) if main else np.array([0, 1, 0])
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
