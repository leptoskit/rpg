"""Fit a shared identity and neutral expression across independent cameras."""

import json

import bases as B
import numpy as np

L = json.loads((B.ICT / "vertex_indices.json").read_text())["idx_to_landmark_verts"]
V, IDS = B.identity()
# widest point of each nostril wing: most lateral vertex just in front of the crease
AL, AR = 4853, 5312
X, Y, ZZ = 0, 1, 2


def rows(T):
    p = lambda a: L[a] if a >= 0 else {-1: AL, -2: AR}[a]
    A, b = [], []
    for i, j, ax, t, w in T:
        i, j = p(i), p(j)
        s = np.sign(V[i, ax] - V[j, ax]) or 1
        A.append(w * s * (IDS[:, i, ax] - IDS[:, j, ax]))
        b.append(w * (t - s * (V[i, ax] - V[j, ax])))
    return np.array(A), np.array(b), T


def rotation(yaw, pitch, roll):
    sy, sp, sr = np.sin(np.radians([yaw, pitch, roll]))
    cy, cp, cr = np.cos(np.radians([yaw, pitch, roll]))
    return (
        np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
        @ np.array([[1, 0, 0], [0, cp, sp], [0, -sp, cp]])
        @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    )


DISTANCE = 1320


def project(p, camera):
    q = p @ rotation(*camera[:3]).T
    return q[:, :2] * [camera[3], -camera[3]] / (1 - q[:, 2:] / DISTANCE) + camera[4:]


from functools import lru_cache


@lru_cache(maxsize=64)
def delta(name):
    return B.read_v(B.ICT / f"{name}.obj") * 10 - V


def fit(target):
    """Damped least squares. All image and anatomy residuals are in mm."""
    anchors = L + target.EXTRA
    views = [target.FRONT, target.THREE, target.PROFILE]
    expressions = ["eyeBlink", "eyeSquint", "browDown", "mouthPress"]
    basis = np.concatenate(
        [
            IDS[:, anchors],
            np.array(
                [(delta(n + "_L") + delta(n + "_R"))[anchors] for n in expressions]
            ),
        ]
    )
    base = V[anchors]
    A, b, _ = rows(target.ANATOMY)
    start = np.r_[np.zeros(100), 0.18, 0.25, 0.3, 0.2, target.START.ravel()]
    penalty = np.r_[
        np.full(100, 1.45), 3, 3, 2, 2, np.tile([0.28, 0.35, 0.65, 12, 0.04, 0.04], 3)
    ]
    penalty[-6] = 3.0

    def points(x):
        p = base + np.tensordot(x[:104], basis, 1)
        return p - p[36:48].mean(0)

    def residual(x, report=False):
        p = points(x)
        blocks = [
            penalty * (x - start),
            4.5 * (x[:100] / 2.5) ** 6,
            0.26 * (A @ x[:100] - b),
        ]
        for i, (view, cam) in enumerate(zip(views, x[104:].reshape(3, 6))):
            keys = list(view)
            diff = (project(p[keys], cam) - np.array(list(view.values()))) / cam[3]
            weights = np.array(
                [
                    0.55
                    if k < 17 or 17 <= k <= 26 or k >= 70
                    else 3
                    if 48 <= k <= 69
                    else 1
                    for k in keys
                ]
            )
            blocks.append((diff * weights[:, None]).ravel() * (0.5 if i == 2 else 1))
            if report:
                d = np.linalg.norm(diff, axis=1)
                print(
                    "fit",
                    i,
                    "n",
                    len(d),
                    "mean mm",
                    round(float(d.mean()), 2),
                    "worst",
                    [(keys[j], round(float(d[j]), 1)) for j in d.argsort()[:-5:-1]],
                    "camera",
                    cam.round(3),
                )
        return np.concatenate(blocks)

    x = start.copy()
    lo = np.r_[np.full(100, -2.5), np.zeros(4), np.full(18, -np.inf)]
    hi = np.r_[np.full(100, 2.5), 0.48, 0.8, 1.0, 1.0, np.full(18, np.inf)]
    for _ in range(12):
        r = residual(x)
        J = np.array(
            [(residual(x + step) - r) / 0.0001 for step in 0.0001 * np.eye(len(x))]
        ).T
        step = np.linalg.solve(J.T @ J + 0.01 * np.eye(len(x)), -J.T @ r)
        # Optimise the free variables after a bound is reached.
        for _ in range(5):
            fixed = (x + step < lo) | (x + step > hi)
            if not fixed.any():
                break
            step = np.clip(x + step, lo, hi) - x
            free = J[:, ~fixed]
            step[~fixed] = np.linalg.solve(
                free.T @ free + 0.01 * np.eye(free.shape[1]),
                -free.T @ (r + J[:, fixed] @ step[fixed]),
            )
        x = np.clip(x + step, lo, hi)
        if np.linalg.norm(step) < 1.0e-5:
            break
    residual(x, True)
    print("largest identity weight", abs(x[:100]).max(), "expressions", x[100:104])
    print("largest", np.sort(abs(x[:100]))[-8:])
    return x[:100], dict(zip(expressions, x[100:104])), x[104:].reshape(3, 6)


def warp(head, target, cameras):
    """Biharmonic interpolation in 3D. Triangulate visible feature anchors,
    then extend the displacement with the r kernel and an affine tail.
    Eye globes, ears and the neck seam must stay registered.
    """
    origin = head[L[36:48]].mean(0)
    mm = (head - origin) * 1000
    p = mm[L + target.EXTRA]
    views = (target.FRONT, target.THREE, target.PROFILE)
    controls = (
        list(range(17))
        + list(range(19, 25))
        + list(range(27, 70))
        + list(range(70, 81))
    )
    d = np.zeros_like(p)
    for k in [19, 20, 21, 22, 23, 24, 30, 31, 33, 35, *range(48, 70)]:
        A, b = [], []
        for cam, obs, wt in zip(cameras, views, [1.0, 1.0, 0.5]):
            if k not in obs:
                continue
            xy = (np.array(obs[k]) - cam[4:]) / [cam[3], -cam[3]]
            R = rotation(*cam[:3])
            block = R[:2] + np.outer(xy / DISTANCE, R[2])
            A.extend(wt * block)
            b.extend(wt * (xy - block @ p[k]))
        if not A:
            continue
        d[k] = np.linalg.lstsq(
            np.vstack([A, 0.44 * np.eye(3)]), np.r_[b, 0, 0, 0], rcond=None
        )[0]
    # The two halves of the face share depth constraints. Keep the cupid's bow.
    for l, r in [
        (19, 24),
        (20, 23),
        (21, 22),
        (31, 35),
        (48, 54),
        (49, 53),
        (50, 52),
        (55, 59),
        (56, 58),
        (60, 64),
        (61, 63),
        (65, 67),
        (68, 69),
    ]:
        d[l, 1:] = d[r, 1:] = (d[l, 1:] + d[r, 1:]) * 0.5
        d[l, 0] = (d[l, 0] - d[r, 0]) * 0.5
        d[r, 0] = -d[l, 0]
    # The smile is absent at rest. Close the inner loops without folding them.
    level = (p[62, 1] + p[66, 1]) * 0.5
    d[60:68, 1] = level - p[60:68, 1]
    d[[48, 54], 1] = level - p[[48, 54], 1] - 0.5
    target.relief(p, d)
    limit = np.full(len(d), 6.0)
    limit[48:68] = 10
    d *= np.minimum(1.0, limit / np.maximum(np.linalg.norm(d, axis=1), 1.0e-6))[:, None]
    c = p[controls]

    def basis(q):
        return np.c_[np.linalg.norm(q[:, None] - c, axis=2), np.ones(len(q)), q]

    m = basis(c)
    # Small diagonal smoothing makes coincident upper and lower lip targets safe.
    m[:, : len(c)] -= np.eye(len(c)) * getattr(target, "WARP_SMOOTHING", 0.8)
    coef = np.linalg.solve(
        np.block([[m], [np.c_[m[:, -4:].T, np.zeros((4, 4))]]]),
        np.vstack([d[controls], np.zeros((4, 3))]),
    )
    shift = basis(mm[:21451]) @ coef
    from sculpt import smooth

    shift *= smooth(-45, -12, mm[:21451, 2])[:, None]
    mm[:21451] += shift
    if hasattr(target, "contour"):
        target.contour(mm)
    for cam, obs in zip(cameras, views):
        diff = project(mm[np.array(L + target.EXTRA)[list(obs)]], cam) - np.array(
            list(obs.values())
        )
        print(
            "warp mean mm",
            round(float(np.mean(np.linalg.norm(diff, axis=1)) / cam[3]), 2),
        )
    return origin + mm / 1000
