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
        uv *= [2 * round(length), 1]
        straw.grid(p, [0.112, 0.076, 0.047], uv)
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
            if j:
                seed = 1421 + 500 * main + 11 * i + j
                close = main and i == 0 and level == 0
                spacing = 0.007 if close else (0.012, 0.026, 0.054, 0.118)[level]
                leaflets(straw, slope, run, rows, j, spacing, close, np.random.default_rng(seed))
                continue
            points = np.stack([slope(np.linspace(0, 1, n), 0) + [0, 0, d] for d in [0, 0.095, 0.237]])
            straw.grid(points, [0.32, 0.185, 0.082], straw_uv(points, 0, 16) * [round(length) * 2, 1])
            count = 2 * max(2, int(run / [0.036, 0.066, 0.122, 0.237][level]))
            # Each strip is folded down its centre and offset over the course below.
            uv = straw_uv(np.zeros((3, 3)), 0)
            for k in range(count):
                u = (k + rng.random() * 0.61) / count
                width = rng.uniform(0.69, 1.12) / count
                extra = rng.uniform(0.007, 0.058)
                us = u + width * np.array([[-1, 0.05, 1], [-0.98, 0.03, 0.95], [-0.8, 0, 0.85]])
                us[0] += rng.normal(0, 0.044) / max(run, 1)
                us[0] = us[0, 1] + (us[0] - us[0, 1]) * rng.uniform(0.16, 0.85)
                ts = np.array([[t - extra], [t + 0.014], [min(1, t + 1.55 / rows)]])
                points = slope(us, ts)
                points[0, :, 2] -= rng.uniform(0.04, 0.192)
                points[..., 2] += np.array([0.206, 0.174, 0.015])[:, None] + rng.uniform(-0.026, 0.026)
                points[:, 1, 2] += 0.013
                points[0, 2, 2] -= rng.uniform(0.012, 0.055)
                tint = np.array([0.45, 0.323, 0.213]) * rng.uniform(0.35, 1.24)
                straw.grid(points, tint, uv + [rng.integers(16) / 32, 0])
                if level < 2:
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
    # Keep the upper bearing poles in place under the hooves.
    for k in (1, 2, 3, 6, 7):
        angle = k * np.pi * 2 / 9
        frame.tube(
            line + 0.108 * (np.cos(angle) * side + np.array([0, 0, np.sin(angle)])),
            0.041,
            [0.41, 0.38, 0.32],
            7 - level,
            rough=0.06,
        )
    along = (b - a) / np.linalg.norm(b - a)
    up = np.array([0, 0, 1])
    rng = np.random.default_rng(1639)
    # Narrow, alternating poles on the two visible faces of the roll.
    for sign in (-1, 1):
        for k in range(6):
            h = 0.085 - 0.035 * k
            r = rng.uniform(0.016, 0.021)
            q = line + up * h + sign * side * (np.sqrt(0.135**2 - h * h) + rng.uniform(-0.007, 0.004))
            q += np.sin(13 * t[:, None] + k) * 0.006 * (up + sign * side)
            q[0] -= along * rng.uniform(0.01, 0.128)
            q[-1] += along * rng.uniform(0.01, 0.126)
            frame.tube(q, r, np.array([0.45, 0.47, 0.44]) * rng.uniform(0.59, 1.20), 6 - level, rough=0.085)
    for point in line[1::3]:
        angle = np.linspace(0, 2 * np.pi, 18 - level * 2)
        radial = np.cos(angle[:, None]) * side + np.sin(angle[:, None]) * up
        turns = 3 if level == 0 else 2 if level == 1 else 1
        for k in range(turns):
            shift = (k - (turns - 1) / 2) * 0.011 + 0.008 * np.sin(angle + 0.4 * k)
            frame.tube(
                point + radial * 0.161 + shift[:, None] * along,
                0.0065 if turns > 1 else 0.013,
                [0.54, 0.445, 0.32],
                5 if level < 2 else 4,
            )
        if level < 2:
            tie = point - side * 0.166
            frame.tube(
                [tie - up * 0.036 - along * 0.024, tie - side * 0.01, tie + up * 0.032 + along * 0.021],
                0.008,
                [0.38, 0.3, 0.22],
                5,
            )


def leaflets(straw, slope, run, rows, j, spacing, close, rng):
    """Palm strips tucked under the next course. Root to split tip."""
    count = max(3, round(run / spacing))
    u = (np.arange(count) + rng.uniform(0.15, 0.85, count)) / count
    t = j / rows
    reach = (rng.uniform(0.27, 0.95, count) + 0.19 * np.sin(u * 26 + j)) / rows
    # Folds open slightly on the way down. Each tip bends independently.
    root = np.full(count, min(1, t + 1.13 / rows))
    mid = t + (0.22 + 0.18 * np.sin(u * 31 + j) + rng.uniform(-0.14, 0.13, count)) / rows
    end = t - reach
    ts = np.stack((root, mid, end), axis=1)
    drift = rng.normal(0, 0.026, (count, 1)) / max(1, run)
    centres = u[:, None] + drift * [0, 0.42, 1]
    width = rng.uniform(1.02, 1.65, (count, 1)) / count * [1.07, 1, 0.27]
    us = centres[:, :, None] + width[:, :, None] * [-1, 1]
    leaves = slope(us, ts[:, :, None])
    arc = rng.uniform(-0.027, 0.024, (count, 1))
    leaves[:, :, :, 2] += np.array([0.046, 0.151, 0.135])[None, :, None] + arc[:, :, None]
    leaves[:, :, 1, 2] += rng.uniform(-0.007, 0.008, (count, 1))
    leaves[:, -1, 1, 2] -= rng.uniform(0.004, 0.024, count)
    tint = np.array([0.128, 0.119, 0.109]) * rng.uniform(0.45, 1.28, (count, 1))
    # The sheltered root is darker than the frayed end.
    tint = tint[:, None, None, :] * np.array([0.54, 0.84, 1.25])[None, :, None, None]
    uv = [straw_uv(leaves[0], i) for i in range(16)]
    for k, p in enumerate(leaves):
        straw.grid(p[::-1], tint[k, ::-1], uv[k % 16][::-1])

    if close:
        # Wind catches the split side of a leaf. The other half stays in the row.
        for k in range(0, count, 3):
            tip, fold = leaves[k, 2], leaves[k, 1]
            split = fold + rng.uniform(0.28, 0.54) * (tip - fold)
            loose = tip.mean(axis=0) + rng.uniform(-0.06, 0.06, 3)
            loose[2] += rng.uniform(0.01, 0.065)
            edge = (tip[1] - tip[0]) * 0.12
            points = np.array([[loose - edge, loose + edge], [split[0], split.mean(axis=0)]])
            straw.grid(points, tint[k, 1:][::-1] * [1.32, 1.17, 0.87], uv[k % 16][1:][::-1])
