"""Traced outlines of a turnaround against the same outlines of a head mesh.

Works on plain arrays, so it runs inside Blender during a build and outside it
when measuring. A point on a rounded surface stops being the outline as soon as
the head turns. Each comparison therefore finds the contour of the mesh again.
"""

import numpy as np


def triangles(faces):
    out = []
    for q in faces:
        out.extend((q[0], q[i], q[i + 1]) for i in range(1, len(q) - 1))
    return np.array(out)


class Surface:
    """Edges and triangles of the skin that may carry an outline."""

    def __init__(self, faces, allowed):
        tri = triangles(faces)
        self.tri = tri[allowed[tri].all(1)]
        pairs = {}
        for t, (a, b, c) in enumerate(self.tri):
            for i, j in ((a, b), (b, c), (c, a)):
                pairs.setdefault((min(i, j), max(i, j)), []).append(t)
        shared = [(e, t) for e, t in pairs.items() if len(t) == 2]
        self.edges = np.array([e for e, _ in shared])
        self.sides = np.array([t for _, t in shared])

    def contour(self, points, camera, face):
        """Segments between a triangle that faces the lens and one that doesn't.

        Returns endpoint indices and the outward unit normal in the image.
        """
        image = face.project(points, camera)
        a, b, c = image[self.tri].transpose(1, 0, 2)
        (ux, uy), (vx, vy) = (b - a).T, (c - a).T
        turn = ux * vy - uy * vx
        front = turn < 0
        ids = np.flatnonzero(front[self.sides[:, 0]] != front[self.sides[:, 1]])
        edge = self.edges[ids]
        # The visible triangle lies inside the outline.
        side = self.sides[ids]
        near = np.where(front[side[:, 0]], side[:, 0], side[:, 1])
        middle = image[edge].mean(1)
        along = image[edge[:, 1]] - image[edge[:, 0]]
        normal = np.column_stack((along[:, 1], -along[:, 0]))
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
        inside = image[self.tri[near]].mean(1) - middle
        normal[(normal * inside).sum(1) > 0] *= -1
        return edge, middle, normal


def resample(trace, spacing):
    """Even steps along a traced arc, with the normal at each."""
    p = np.asarray(trace, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, s[-1], max(2, round(s[-1] / spacing) + 1))
    q = np.column_stack([np.interp(t, s, p[:, k]) for k in (0, 1)])
    # Centred over a few pixels, so one uneven click cannot turn the normal.
    ahead = np.column_stack([np.interp(t + 6, s, p[:, k]) for k in (0, 1)])
    behind = np.column_stack([np.interp(t - 6, s, p[:, k]) for k in (0, 1)])
    d = ahead - behind
    n = np.column_stack((d[:, 1], -d[:, 0]))
    return q, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def within(points, polygon):
    """Which points a closed outline contains, by counting crossings."""
    a = np.asarray(polygon, float)
    b = np.roll(a, -1, axis=0)
    x, y = np.asarray(points, float).T[:, :, None]
    spans = (a[:, 1] > y) != (b[:, 1] > y)
    rise = np.where(b[:, 1] == a[:, 1], 1, b[:, 1] - a[:, 1])
    left = x < a[:, 0] + (y - a[:, 1]) / rise * (b[:, 0] - a[:, 0])
    return (spans & left).sum(1) % 2 == 1


def match(surface, points, camera, face, trace, *, inside, spacing=4.0, reach=30.0):
    """For each sample of the trace, the outline segment it should lie on.

    ``inside`` is any pixel well inside the head. The distance is positive
    where the mesh is outside the drawing.
    """
    q, n = resample(trace, spacing)
    n *= np.sign(((q - inside) * n).sum())
    edge, middle, normal = surface.contour(points, camera, face)
    d = middle[None] - q[:, None]
    along = np.abs(d @ np.array([[0, 1], [-1, 0]]) @ n[:, :, None])[:, :, 0]
    across = np.einsum("nek,nk->ne", d, n)
    cost = along + 0.5 * np.abs(across)
    cost[(n @ normal.T) < 0.55] = np.inf
    cost[(np.abs(across) > reach) | (along > 7)] = np.inf
    best = cost.argmin(1)
    ok = np.isfinite(cost[np.arange(len(q)), best])
    return {
        "goal": q[ok],
        "normal": n[ok],
        "edge": edge[best[ok]],
        "distance": across[np.arange(len(q)), best][ok],
        "missed": int((~ok).sum()),
    }
