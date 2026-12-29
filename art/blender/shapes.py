"""Small geometry helpers shared by the asset scripts."""

import numpy as np


def stack(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), 1)


def curve(points, t):
    """Catmull-Rom through `points` (N, D), with t from 0 to 1 along them."""
    points = np.asarray(points, dtype=float)
    padded = np.vstack([2 * points[0] - points[1], points, 2 * points[-1] - points[-2]])
    s = np.asarray(t, dtype=float) * (len(points) - 1)
    inside = np.clip(s, 0, len(points) - 1)
    i = np.minimum(inside.astype(int), len(points) - 2)
    f = (inside - i)[:, None]
    a, b, c, d = (padded[i + k] for k in range(4))
    # Past either end, carry straight on.
    beyond = np.where(s < 0, s, np.maximum(s - (len(points) - 1), 0))[:, None]
    straight = beyond * np.where(s < 0, 1, 0)[:, None] * (points[1] - points[0])
    straight = straight + beyond * np.where(s > 0, 1, 0)[:, None] * (points[-1] - points[-2])
    return straight + 0.5 * (2 * b + (c - a) * f + (2 * a - 5 * b + 4 * c - d) * f**2 + (3 * b - a - 3 * c + d) * f**3)
