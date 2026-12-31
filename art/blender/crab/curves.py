"""Smooth curves through measured points, and the marks a shell is painted with. Lengths are in centimetres."""

import itertools

import kit
import numpy as np


def spline(knots, values, t):
    """A cubic through `values` (K, ...) at `knots`, which never bulges past two neighbours that are level."""
    knots, values, t = np.asarray(knots, float), np.asarray(values, float), np.asarray(t, float)
    gaps = np.diff(knots).reshape(-1, *[1] * (values.ndim - 1))
    slope = np.diff(values, axis=0) / gaps
    m = np.empty_like(values)
    m[0], m[-1] = slope[0], slope[-1]
    a, b = slope[:-1], slope[1:]
    # The harmonic mean keeps a crease a crease.
    flat = a * b <= 0
    m[1:-1] = np.where(flat, 0, 2 * a * b / np.where(flat, 1, a + b))
    i = np.clip(np.searchsorted(knots, t, side="right") - 1, 0, len(knots) - 2)
    h = (knots[i + 1] - knots[i]).reshape(-1, *[1] * (values.ndim - 1))
    s = ((t - knots[i]) / (knots[i + 1] - knots[i])).reshape(h.shape)
    s2, s3 = s * s, s * s * s
    return (
        (2 * s3 - 3 * s2 + 1) * values[i]
        + (s3 - 2 * s2 + s) * h * m[i]
        + (3 * s2 - 2 * s3) * values[i + 1]
        + (s3 - s2) * h * m[i + 1]
    )


def spline_each(knots, values, t):
    """As `spline`, where every point has a row of `values` (N, K) of its own, and is read at its own `t` (N,)."""
    knots, values, t = np.asarray(knots, float), np.asarray(values, float), np.asarray(t, float)
    slope = np.diff(values, axis=1) / np.diff(knots)
    m = np.empty_like(values)
    m[:, 0], m[:, -1] = slope[:, 0], slope[:, -1]
    a, b = slope[:, :-1], slope[:, 1:]
    flat = a * b <= 0
    m[:, 1:-1] = np.where(flat, 0, 2 * a * b / np.where(flat, 1, a + b))
    i = np.clip(np.searchsorted(knots, t, side="right") - 1, 0, len(knots) - 2)
    n = np.arange(len(t))
    h = knots[i + 1] - knots[i]
    s = (t - knots[i]) / h
    s2, s3 = s * s, s * s * s
    return (
        (2 * s3 - 3 * s2 + 1) * values[n, i]
        + (s3 - 2 * s2 + s) * h * m[n, i]
        + (3 * s2 - 2 * s3) * values[n, i + 1]
        + (s3 - s2) * h * m[n, i + 1]
    )


def cells(p, size, seed=0, wrap=None):
    """Distance to the nearest scattered point and to the next, in cells, and a number for each cell.

    `p` may be flat, (N, 2), or solid, (N, 3). With `wrap` the second axis repeats after that many cells.
    """
    q = np.asarray(p, float) / size
    flat = q.shape[1] == 2
    cell = np.floor(q).astype(np.int64)
    near, second = np.full(len(q), 9.0), np.full(len(q), 9.0)
    name = np.zeros(len(q))
    for step in np.ndindex(*[3] * q.shape[1]):
        c = cell + np.array(step) - 1
        key = [c[:, 0], c[:, 1] % wrap if wrap else c[:, 1], np.zeros(len(c), np.int64) if flat else c[:, 2]]
        at = c + np.stack([0.15 + 0.7 * kit._hash(*key, seed + k) for k in range(q.shape[1])], 1)
        d = np.linalg.norm(at - q, axis=1)
        closer = d < near
        second = np.where(closer, near, np.minimum(second, d))
        near = np.where(closer, d, near)
        name = np.where(closer, kit._hash(*key, seed + 7), name)
    return near, second, name


def pearls(p, size, seed=0, wide=0.42, wrap=None):
    """Round grains that stand on the surface, each its own size. 1 at the top of the largest."""
    near, _, name = cells(p, size, seed, wrap)
    r = wide * (0.62 + 0.38 * name)
    return np.sqrt(np.clip(1 - (near / r) ** 2, 0, 1)) * r / wide


def grain(p, size, seed=0, wrap=None):
    """Low domes packed against each other, as on a shell. 0 in the gaps and 1 on top."""
    near, second, _ = cells(p, size, seed, wrap)
    return np.clip((second - near) * 1.8, 0, 1) ** 0.6


def unrolled(u, a, round_, size):
    """The skin of a tube laid flat, `round_` about it, cut so that a whole number of cells of `size` go round."""
    count = max(3, round(round_ / size))
    return np.stack([a, u * count * size], 1), count


def line(p, points, width):
    """How close each point is to a drawn curve: 1 on it, falling away over `width`."""
    p, points = np.asarray(p, float), np.asarray(points, float)
    for _ in range(2):  # Round its corners.
        near, far = 0.75 * points[:-1] + 0.25 * points[1:], 0.25 * points[:-1] + 0.75 * points[1:]
        points = np.vstack([points[:1], np.stack([near, far], 1).reshape(-1, points.shape[1])[1:-1], points[-1:]])
    best = np.full(len(p), np.inf)
    for a, b in itertools.pairwise(points):
        along = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        best = np.minimum(best, np.linalg.norm(p - a - along[:, None] * (b - a), axis=1))
    return np.exp(-((best / width) ** 2))
