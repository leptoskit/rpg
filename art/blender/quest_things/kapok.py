"""A dry silk-cotton fruit, split along its length by a kick."""

import math

import numpy as np
from place.geometry import Batch
from shore_wood import wood


def radius(t):
    return 0.002 + 0.024 * np.sin(np.pi * t) ** 0.78 * (1.13 - 0.24 * t)


def hull():
    # Sparse points in the same glTF axes as the visual. The stem never
    # props up the rolling pod.
    return [
        [0.176 * t - 0.09, radius(t) * math.sin(a), radius(t) * math.cos(a)]
        for t in (0, 0.195, 0.47, 0.75, 1)
        for a in np.arange(8) * math.tau / 8
    ]


def shell(lod, split=False):
    b = Batch(weld=True)
    t = np.linspace(0, 1, (36, 20, 8)[lod])[:, None]
    n = (30, 20, 8)[lod]
    for side in (-1, 1) if split else (0,):
        a = (
            np.linspace(math.pi, 2 * math.pi, n // 2 + 1)[None, :]
            if split
            else np.linspace(0, math.tau, n + 1)[None, :]
        )
        a = a + 0.14 * np.sin(t * 3.9)
        if split:
            a += side * 0.16 + 0.034 * np.sin(57 * t)
        ribs = np.maximum(0, np.cos(a * 5 - 0.52 * np.sin(3.9 * t))) ** 4
        r = radius(t) * (1 + 0.145 * ribs + 0.028 * np.sin(12 * a + 7 * t))
        if split:
            # Rough, torn split rim along the two broken edges of each half-pod.
            edge = (np.exp(-(((a - a[:, :1]) / 0.16) ** 2)) + np.exp(-(((a - a[:, -1:]) / 0.16) ** 2)))
            r = r * (1 + edge * (0.024 * np.sin(37 * t) + 0.016 * np.cos(67 * t + side * 2)))
        x = t * 0.176 - 0.090
        y = side * (0.035 + x * 0.11) + 0.002 * np.sin(4 * t)
        z = 0.003 * np.cos(5 * t)

        def points(rad, x=x, y=y, z=z, a=a):
            return np.stack(np.broadcast_arrays(x, y + rad * np.cos(a), z + rad * np.sin(a)), axis=2)

        p = points(r)
        uv = np.stack(np.broadcast_arrays(0.09 + 0.76 * (a) / math.tau, 0.214 + t * 0.36), axis=2)
        tint = (1 - 0.62 * ribs)[:, :, None] * [0.46, 0.29, 0.16]
        b.grid(p, tint, uv)
        if split:
            inner = points(r * 0.89)
            b.grid(inner[:, ::-1], [0.82, 0.67, 0.48], uv[:, ::-1])
            for k in (0, -1):
                torn = p[:, k].copy()
                torn[:, 2] += 0.0013 * np.sin(37 * t[:, 0] + k) + 0.0008 * np.cos(71 * t[:, 0])
                b.grid(
                    np.stack([torn, inner[:, k]], axis=1),
                    [0.74, 0.56, 0.36],
                    np.stack([uv[:, k], uv[:, k] + [0.012, 0]], axis=1),
                )
        else:
            for k in (0, -1):
                centre = len(b.v)
                b.v.append(p[k, :-1].mean(axis=0))
                b.uv.append(uv[k].mean(axis=0))
                b.c.append([0.38, 0.23, 0.12])
                start = 0 if k == 0 else (len(t) - 1) * (n + 1)
                for j in range(n):
                    tri = (centre, start + j, start + j + 1)
                    b.f.append(tri if k else tri[::-1])
        if side >= 0:
            end = p[-1].mean(axis=0)
            wood(
                b,
                [end - [0.002, 0, 0], end + [0.005, 0, 0], end + [0.010, 0, 0.002]],
                [0.0037, 0.0029, 0.0034],
                [0.44, 0.27, 0.14],
                8,
                0.24,
                0.34,
            )
    if split:
        rng = np.random.default_rng(93)
        for i in range((13, 8, 4)[lod]):
            x = rng.uniform(-0.056, 0.058)
            y = (-1) ** i * (0.034 + 0.11 * x) + rng.normal(0, 0.005)
            p = np.array([x, y, rng.uniform(0.006, 0.014)])
            a = rng.normal(size=3)
            a *= 0.0037 / np.linalg.norm(a)
            wood(
                b,
                [p - a, p - 0.6 * a, p, p + 0.54 * a, p + a],
                [0.0009, 0.0027, 0.0033, 0.0027, 0.0011],
                [0.048, 0.031, 0.018],
                (8, 5, 4)[lod],
                0.26,
                0.35,
            )
    return b


# Linear RGB equivalents of sRGB #E6D8BC (peak) and #9C8766 (hollow).
CREAM_PEAK = np.array([0.799, 0.687, 0.503], dtype=np.float32)
CREAM_HOLLOW = np.array([0.332, 0.242, 0.133], dtype=np.float32)

# Irregularly placed loose fluff tufts (x, y, z, rx, ry, rz, yaw).
# Last tuple sits caught on the split pod's outer rim.
TRAIL_TUFTS = (
    (0.015, 0.068, 0.002, 0.014, 0.010, 0.006, 0.4),
    (0.048, 0.035, 0.002, 0.011, 0.008, 0.005, 1.3),
    (0.076, 0.092, 0.002, 0.015, 0.011, 0.006, -0.7),
    (0.118, 0.058, 0.002, 0.012, 0.009, 0.005, 2.1),
    (0.149, 0.012, 0.002, 0.010, 0.008, 0.005, 0.9),
    (-0.025, 0.004, 0.026, 0.011, 0.008, 0.006, -0.3),
)


def _mound(b, centre, rx, ry, rz, yaw, seed, u_steps=16, v_steps=7, tilt_y=0.0):
    a = np.linspace(0, math.tau, u_steps + 1)[None, :]
    v = np.linspace(0, 1, v_steps)[:, None]
    lump = (
        1.0
        + 0.16 * np.sin(3 * a + seed)
        + 0.11 * np.cos(5 * a - seed * 1.3)
        + 0.10 * np.sin(4 * v * math.pi + 2 * a + seed)
    )
    rr = np.sin(v * math.pi * 0.5)
    h = np.maximum(0.0, np.cos(v * math.pi * 0.5)) ** 0.72
    lx = rx * rr * np.cos(a) * lump
    ly = ry * rr * np.sin(a) * lump
    lz = rz * h * (0.82 + 0.24 * np.sin(6 * a + 3 * v + seed))
    cy, sy = math.cos(yaw), math.sin(yaw)
    px = centre[0] + cy * lx - sy * ly
    py = centre[1] + sy * lx + cy * ly
    pz = centre[2] + lz + tilt_y * lx
    grid = np.stack((px, py, pz), axis=2)
    # Peaks read warm cream (#E6D8BC); hollows/edges drop to darker taupe (#9C8766).
    hollow = np.clip((lz / max(rz, 1e-4)) * 0.85 + 0.15 * np.sin(6 * a + 3 * v + seed), 0, 1)[:, :, None]
    tint = CREAM_HOLLOW * (1 - hollow) + CREAM_PEAK * hollow
    uv = np.stack(np.broadcast_arrays(0.5 + 0.48 * rr * np.cos(a), 0.5 + 0.48 * rr * np.sin(a)), axis=2)
    b.grid(grid, tint, uv)


def fluff_mound(lod, trail=False):
    b = Batch()
    if trail:
        u_steps = (12, 8, 6)[lod]
        v_steps = (5, 4, 3)[lod]
        for i, (x, y, z, rx, ry, rz, yaw) in enumerate(TRAIL_TUFTS):
            _mound(b, (x, y, z), rx, ry, rz, yaw, 3.1 + i * 1.7, u_steps=u_steps, v_steps=v_steps)
        return b

    # One low, lumpy opaque cream mound in each half-pod, rising 10-15 mm above the bed.
    u_steps = (18, 12, 8)[lod]
    v_steps = (7, 5, 4)[lod]
    for side in (-1, 1):
        cx = -0.002 + side * 0.004
        cy = side * 0.035
        yaw = side * 0.11
        _mound(b, (cx, cy, -0.004), 0.056, 0.0155, 0.016, yaw, 1.4 + side * 2.3, u_steps=u_steps, v_steps=v_steps)
    return b


def _card(b, centre, size, yaw, pitch, roll, shade, u_steps=3):
    u, v = np.meshgrid(np.linspace(-1, 1, u_steps), [-1, 0, 1])
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    cr, sr = math.cos(roll), math.sin(roll)
    right = np.array([cy * cp, sy * cp, -sp])
    up = np.array([cy * sp * sr - sy * cr, sy * sp * sr + cy * cr, cp * sr])
    bow = np.array([cy * sp * cr + sy * sr, sy * sp * cr - cy * sr, cp * cr])
    card = centre + size * (
        u[:, :, None] * right + v[:, :, None] * up * 0.68 + (0.24 - 0.22 * u * u - 0.12 * v * v)[:, :, None] * bow
    )
    # Soft warm-cream top, slightly darker taupe lower edge for self-depth.
    tint = shade[None, None, :] * (0.78 + 0.22 * (0.5 + 0.5 * v[:, :, None]))
    b.grid(card, tint)


def fluff(lod, trail=False):
    rng = np.random.default_rng(603 if trail else 297)
    b = Batch()
    if trail:
        # Fringe cards around each small ground mound so edges soften into the dirt.
        cards_per = (4, 2, 1)[lod]
        for x, y, z, rx, ry, rz, yaw in TRAIL_TUFTS:
            for k in range(cards_per):
                ang = yaw + k * (math.tau / cards_per) + rng.uniform(-0.35, 0.35)
                px = x + math.cos(ang) * rx * 0.72
                py = y + math.sin(ang) * ry * 0.72
                pz = z + rz * rng.uniform(0.25, 0.75)
                shade = CREAM_HOLLOW * 0.2 + CREAM_PEAK * 0.8
                _card(
                    b,
                    np.array([px, py, pz]),
                    rng.uniform(0.008, 0.013),
                    ang + rng.uniform(-0.4, 0.4),
                    rng.uniform(-0.25, 0.25),
                    rng.uniform(0.20, 0.75),
                    shade,
                    u_steps=3,
                )
        return b

    # Only a fringe of cutout cards around each mound's edge and a few arching over it.
    per_side = (8, 5, 3)[lod]
    for side in (-1, 1):
        cx, cy = -0.002 + side * 0.004, side * 0.035
        for k in range(per_side):
            ang = k * (math.tau / per_side) + rng.uniform(-0.2, 0.2)
            px = cx + math.cos(ang) * 0.048
            py = cy + math.sin(ang) * 0.016
            pz = rng.uniform(0.002, 0.009)
            _card(
                b,
                np.array([px, py, pz]),
                rng.uniform(0.011, 0.017),
                ang + rng.uniform(-0.45, 0.45),
                rng.uniform(-0.32, 0.32),
                rng.uniform(0.32, 0.92),
                CREAM_PEAK * rng.uniform(0.90, 1.0),
                u_steps=3,
            )
        for k in range((3, 2, 1)[lod]):
            px = cx + rng.uniform(-0.034, 0.034)
            py = cy + rng.uniform(-0.006, 0.006)
            pz = rng.uniform(0.010, 0.014)
            _card(
                b,
                np.array([px, py, pz]),
                rng.uniform(0.013, 0.019),
                rng.uniform(-0.5, 0.5) + side * 0.11,
                rng.uniform(-0.22, 0.22),
                rng.uniform(0.18, 0.55),
                CREAM_PEAK * rng.uniform(0.92, 1.0),
                u_steps=4 if lod == 0 else 3,
            )
    return b
