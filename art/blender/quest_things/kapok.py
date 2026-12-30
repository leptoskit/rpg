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
    t = np.linspace(0, 1, (36, 20, 10)[lod])[:, None]
    n = (30, 20, 10)[lod]
    for side in (-1, 1) if split else (0,):
        a = (
            np.linspace(math.pi, 2 * math.pi, n // 2 + 1)[None, :]
            if split
            else np.linspace(0, math.tau, n + 1)[None, :]
        )
        a = a + 0.14 * np.sin(t * 3.9)
        if split:
            a += side * 0.16 + 0.034 * np.sin(57 * t)
        ribs = np.maximum(0, np.cos(a * 5 - 0.52 * np.sin(3.9 * t))) ** 5
        r = radius(t) * (1 + 0.103 * ribs + 0.023 * np.sin(12 * a + 7 * t))
        x = t * 0.176 - 0.090
        y = side * (0.035 + x * 0.11) + 0.002 * np.sin(4 * t)
        z = 0.003 * np.cos(5 * t)

        def points(rad, x=x, y=y, z=z, a=a):
            return np.stack(np.broadcast_arrays(x, y + rad * np.cos(a), z + rad * np.sin(a)), axis=2)

        p = points(r)
        uv = np.stack(np.broadcast_arrays(0.09 + 0.76 * (a) / math.tau, 0.214 + t * 0.45), axis=2)
        tint = (1 - 0.57 * ribs)[:, :, None] * [0.56, 0.238, 0.088]
        b.grid(p, tint, uv)
        if split:
            inner = points(r * 0.90)
            b.grid(inner[:, ::-1], [1, 0.83, 0.59], uv[:, ::-1])
            for k in (0, -1):
                b.grid(
                    np.stack([p[:, k], inner[:, k]], axis=1),
                    [0.97, 0.73, 0.43],
                    np.stack([uv[:, k], uv[:, k] + [0.01, 0]], axis=1),
                )
        else:
            for k in (0, -1):
                centre = len(b.v)
                b.v.append(p[k, :-1].mean(axis=0))
                b.uv.append(uv[k].mean(axis=0))
                b.c.append([0.44, 0.24, 0.098])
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
                [0.56, 0.31, 0.127],
                8,
                0.33,
                0.38,
            )
    if split:
        rng = np.random.default_rng(93)
        for i in range((13, 8, 4)[lod]):
            x = rng.uniform(-0.059, 0.062)
            y = (-1) ** i * (0.034 + 0.11 * x) + rng.normal(0, 0.007)
            p = np.array([x, y, rng.uniform(-0.002, 0.006)])
            a = rng.normal(size=3)
            a *= 0.0036 / np.linalg.norm(a)
            wood(
                b,
                [p - a, p - 0.6 * a, p, p + 0.54 * a, p + a],
                [0.0008, 0.0024, 0.0029, 0.0024, 0.001],
                [0.053, 0.034, 0.019],
                (8, 5, 4)[lod],
                0.26,
                0.35,
            )
    return b


def fluff(lod, trail=False):
    rng = np.random.default_rng(603 if trail else 297)
    b = Batch()
    for i in range((22, 14, 9)[lod] if trail else (16, 11, 7)[lod]):
        if trail:
            p = np.array([(i + 0.7) * 1.5 / (22, 14, 9)[lod], rng.normal(0, 0.037), 0.006])
            size = rng.uniform(0.011, 0.033)
        else:
            t = rng.uniform(0.17, 0.81)
            x = 0.176 * t - 0.09
            p = np.array([x, (-1) ** i * (0.035 + 0.11 * x) + rng.normal(0, 0.005), rng.uniform(-0.012, 0.004)])
            size = 0.035 * np.sin(math.pi * t) ** 0.55
        slope = rng.uniform(-0.45, 0.45) if trail else rng.uniform(-1.14, 1.14)
        yaw = rng.uniform(-0.74, 0.74)
        u, v = np.meshgrid(np.linspace(-1, 1, 5 if lod == 0 else 3), [-1, 0, 1])
        card = p + size * (
            u[:, :, None] * [math.cos(yaw), math.sin(yaw), 0]
            + v[:, :, None] * [-0.57 * math.sin(yaw), 0.57 * math.cos(yaw), 0.51 * slope]
        )
        card[:, :, 2] += size * (0.27 - 0.31 * u * u + 0.11 * v * u)
        card[:, :, 2] = np.maximum(card[:, :, 2], 0.001 if trail else -0.02)
        b.grid(card, [1, 0.984, 0.93])
    return b
