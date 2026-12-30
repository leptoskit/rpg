"""Mangroves on the dry shoulder. The water datum is below the clay here."""

import math

import numpy as np
from place.geometry import Batch, unit

UP = np.array([0.0, 0.0, 1.0])


def curve(a, b, c, d, n):
    t = np.linspace(0, 1, n)[:, None]
    return a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t**3


def roots(wood, seed, detail):
    """The old tree at the log has three tiers of descending roots."""
    rng = np.random.default_rng(seed)
    for i in range((16, 11, 8, 6)[detail]):
        a = i * 2.39996 + rng.uniform(-0.19, 0.19)
        out, side = unit(a), unit(a + math.pi / 2)
        tier = (i % 3 + rng.uniform(0, 0.88)) / 3
        rise = 0.73 + 1.78 * tier
        base = UP * rise
        foot = out * (0.73 + 1.51 * tier) + UP * rng.uniform(-0.45, -0.23)
        path = curve(
            base,
            base + out * 0.57 - UP * rng.uniform(0.19, 0.57) + side * rng.uniform(-0.33, 0.32),
            foot + UP * (rise * 0.84) + side * 0.24,
            foot,
            (12, 8, 5, 4)[detail],
        )
        t = np.linspace(0, 1, len(path))
        path += side * rng.uniform(-0.13, 0.11) * np.sin(t * 6.28)[:, None]
        width = (0.18 - 0.092 * tier) * rng.uniform(0.86, 1.08)
        tint = np.array([0.36, 0.29, 0.19]) * (0.48 + 0.52 * np.clip(path[:, 2:3, None], 0, 1))
        wood.tube(
            path, width * (1.32 * np.exp(-t * 7) + 1 - 0.83 * t), tint, (9, 6, 5, 4)[detail], caps=False, rough=0.12
        )
        if detail > 1 or i % 3 == 0:
            continue
        start = path[len(path) // 3]
        toe = foot + side * rng.uniform(-0.71, 0.67) + out * rng.uniform(-0.27, 0.31)
        branch = curve(start, start + out * 0.41 - UP * 0.21, toe + UP * rise * 0.62, toe, 8 if not detail else 5)
        wood.tube(
            branch,
            np.linspace(width * 0.63, 0.016, len(branch)),
            [0.32, 0.25, 0.17],
            6 if not detail else 4,
            caps=False,
            rough=0.09,
        )


def crown(buds, seed, detail):
    """Opaque pairs sharing the grain atlas of the close-ups."""
    leaves = Batch()
    count = (13, 10, 8, 6)[detail]
    rng = np.random.default_rng(seed + 158)
    joints = np.repeat(buds, count, axis=0)
    n = len(joints)
    idx = np.arange(n) % count
    a = idx * 2.4 + rng.uniform(-0.27, 0.27, n) + np.repeat(rng.uniform(0, math.tau, len(buds)), count)
    rise = rng.uniform(-0.42, 0.31, n) + 0.63 * (idx / count) ** 2
    axis = np.column_stack([np.cos(a), np.sin(a), rise])
    # Local scale varies from .74 to .96. Measure blade length in world metres.
    length = rng.uniform(0.106, 0.139, n)
    axis *= (length / np.linalg.norm(axis, axis=1))[:, None]
    side = np.column_stack([-np.sin(a), np.cos(a), rng.uniform(-0.63, 0.63, n)]) * (0.271 * length)[:, None]
    mid = joints + axis * rng.uniform(0.51, 0.68, (n, 1)) + UP * rng.uniform(0.005, 0.022, (n, 1))
    leaves.v = np.stack([joints, mid - side, mid + side, joints + axis], axis=1).reshape(-1, 3)
    index = np.arange(n)[:, None, None] * 4
    leaves.f = (index + np.array([[0, 1, 2], [2, 1, 3]])).reshape(-1, 3)
    green = np.array([[0.041, 0.075, 0.011], [0.096, 0.137, 0.024], [0.148, 0.192, 0.044], [0.067, 0.109, 0.018]])
    tint = green[rng.integers(len(green), size=n)] * rng.uniform(0.63, 1.38, (n, 1))
    leaves.c = (tint[:, None, :] * np.array([0.67, 0.89, 1.18, 1.34])[None, :, None]).reshape(-1, 3)
    u = 0.5 + ((idx % 4) + 0.5) / 8
    leaves.uv = (
        np.stack([u, np.zeros(n)], axis=-1)[:, None, :]
        + np.array([[0, 0.01], [-0.053, 0.59], [0.053, 0.59], [0, 0.99]])
    ).reshape(-1, 2)
    return leaves
