"""Spun cotton fibres shared by the dyed shoulder cloths and wrappers."""

import numpy as np


def normal(size, warp_pairs, pick_pairs):
    """One tile in Blender row order. Whole pairs keep both seams periodic.

    size is the side of a square tile, or its rows and columns.
    """
    rows, cols = (size, size) if isinstance(size, int) else size
    y, x = np.mgrid[:rows, :cols]
    x = x * (2 * np.pi / cols)
    y = y * (2 * np.pi / rows)
    x *= warp_pairs
    y *= pick_pairs
    height = 0.077 * np.cos(x) * np.cos(y) + 0.048 * np.cos(2 * x)
    du = np.roll(height, 1, axis=1) - np.roll(height, -1, axis=1)
    dv = np.roll(height, 1, axis=0) - np.roll(height, -1, axis=0)
    n = np.stack((du, dv, np.ones_like(du)), axis=2)
    return n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5


def spin(rgb, warp, pick, yarn, rng):
    """Over and under, with stray undyed flecks in the yarn."""
    n = pick.shape[1]
    reed = np.sin(warp * 2.18)
    thread = np.sin(pick * 2.62)
    grain = (
        1
        + 0.125 * rng.standard_normal(pick.shape, dtype="f")
        + 0.11 * rng.standard_normal((1, n), dtype="f")
        + 0.13 * (yarn - 0.5)
        + 0.12 * reed
        + 0.105 * thread
        + 0.145 * reed * thread
    )
    fleck = (rng.random(pick.shape, dtype="f") + 0.48 * yarn) > 1.17
    rgb[fleck] = 0.45 * rgb[fleck] + 0.55 * np.array([0.65, 0.59, 0.49])
    rgb *= grain[:, :, None]


def ends(edge, uv):
    """Uneven warp bundles and the material coordinates of their roots."""
    rng = np.random.default_rng(1612)
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    u = np.linspace(0, distance[-1], 488, endpoint=False)
    i = np.searchsorted(distance, u, side="right") - 1
    mix = ((u - distance[i]) / (distance[i + 1] - distance[i]))[:, None]
    start = edge[i] + mix * (edge[i + 1] - edge[i])
    across = edge[i + 1] - edge[i]
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    tip = start + rng.normal(0, 0.0012, start.shape)
    tip[:, 2] -= rng.uniform(0.010, 0.018, len(u)) + 0.002 * np.sin(145 * u)
    tip[:, :2] += 0.0027 * np.cos(169 * u[:, None] + np.array([0, 2]))
    w = across * rng.uniform(0.00045, 0.0016, (len(u), 1))
    points = np.stack((start - w, start + w, tip + 0.4 * w, tip - 0.4 * w), 1)
    roots = uv[i] + mix * (uv[i + 1] - uv[i])
    return points, roots
