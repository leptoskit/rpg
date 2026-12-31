"""Fit a shared identity and neutral expression across independent cameras."""

import json
import sys
import tomllib
from functools import lru_cache
from pathlib import Path

import bases as B
import numpy as np

L = json.loads((B.ICT / "vertex_indices.json").read_text())["idx_to_landmark_verts"]
V, IDS = B.identity()
# widest point of each nostril wing: most lateral vertex just in front of the crease
AL, AR = 4853, 5312
X, Y, ZZ = 0, 1, 2


def rows(T, extra=(), *, neutral=None, identity=None):
    anchors = L + list(extra)

    def point(index):
        return anchors[index] if index >= 0 else {-1: AL, -2: AR}[index]

    neutral = V if neutral is None else neutral
    identity = IDS if identity is None else identity
    A, b = [], []
    for i, j, ax, t, w in T:
        i, j = point(i), point(j)
        s = np.sign(neutral[i, ax] - neutral[j, ax]) or 1
        A.append(w * s * (identity[:, i, ax] - identity[:, j, ax]))
        b.append(w * (t - s * (neutral[i, ax] - neutral[j, ax])))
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


@lru_cache(maxsize=64)
def delta(name):
    return B.read_v(B.ICT / f"{name}.obj") * 10 - V


@lru_cache(maxsize=1)
def mirror_pairs():
    """Correspondences on the unposed ICT skin, independent of the chosen identity."""
    skin = V[:11248]
    positions = {tuple(point): i for i, point in enumerate(skin)}
    reflected = skin * [-1, 1, 1]
    pairs = np.array([positions.get(tuple(point), -1) for point in reflected])
    for i in np.flatnonzero(pairs < 0):
        pairs[i] = np.argmin(np.sum((skin - reflected[i]) ** 2, axis=1))
    if (
        not np.array_equal(pairs[pairs], np.arange(len(pairs)))
        or np.max(abs(skin[pairs] - reflected)) > 0.05
    ):
        raise ValueError(
            "Cannot pair ICT neutral skin vertices across the sagittal plane"
        )
    return pairs


def mirror_skin(values):
    pairs = mirror_pairs()
    skin = values[..., : len(pairs), :]
    skin[:] = (skin + skin[..., pairs, :] * [-1, 1, 1]) * 0.5


def fit(target):
    """Damped least squares. All image and anatomy residuals are in mm."""
    if hasattr(target, "PROFILE_FIT"):
        config = tomllib.loads(Path(__file__).with_name(target.PROFILE_FIT).read_text())
        if "solution" in config:
            lock = config["solution"]
            identity, cameras = np.array(lock["identity"]), np.array(lock["cameras"])
            if identity.shape != (len(IDS),) or cameras.shape != (3, 6):
                raise ValueError("Invalid saved identity or camera dimensions")
            return identity, config["fit"]["rest"], cameras
        return fit_profile(target, config)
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


def _profile_edges(edges, projected, rows, sign):
    """Nearest visible edge at each scan line, including its fractional endpoints."""
    a, b = edges.T
    x, y = projected[:, :2].T
    lower, upper = np.minimum(y[a], y[b]), np.maximum(y[a], y[b])
    # Only evaluate edges that straddle the row, then take the outside envelope.
    ids = []
    t = []
    for row in rows:
        crossing = np.flatnonzero((lower <= row) & (row < upper))
        if not len(crossing):
            raise ValueError(f"Profile extends beyond the mesh on row {row}")
        i, j = edges[crossing].T
        f = (row - y[i]) / (y[j] - y[i])
        best = np.argmax(sign * (x[i] + f * (x[j] - x[i])))
        ids.append(crossing[best])
        t.append(f[best])
    return edges[ids], np.asarray(t)


def _between(values, a, b, t):
    return values[..., a, :] * (1 - t[:, None]) + values[..., b, :] * t[:, None]


def _projection_jacobian(pts, directions, cam, image, i):
    """Differentiate perspective for all shape controls and just this camera."""
    axes = rotation(*cam[:3])
    denominator = 1 - (pts @ axes[2]) / DISTANCE
    movement = directions @ axes.T
    projected = (
        movement[:, :, :2] * [cam[3], -cam[3]]
        + (image - cam[4:]) * movement[:, :, 2:] / DISTANCE
    ) / denominator[:, None]
    lens = np.array(
        [(project(pts, cam + step) - image) / 1e-5 for step in 1e-5 * np.eye(6)]
    )
    matrix = np.zeros((len(pts), 2, len(directions) + 18))
    matrix[:, :, : len(directions)] = projected.transpose(1, 2, 0)
    c = len(directions) + 6 * i
    matrix[:, :, c : c + 6] = lens.transpose(1, 2, 0)
    return matrix


def fit_profile(target, config):
    """Fit three views to one identity with a prior on the anatomical spans.

    PROFILE_FIT names a TOML file beside this module. Its side.arcs are
    [row, column] samples within the side crop. At each step find the outside
    edge again, so the nose or chin can slide across mesh edges. A solution
    table freezes identity and cameras for subsequent sculpting and baking.
    """
    options, side = config["fit"], config["side"]
    if list(target.VIEWS["side"][2:4]) != side["size"]:
        raise ValueError("Profile trace and camera crop have different dimensions")
    trace = np.vstack(list(side["arcs"].values()))[:, ::-1] + target.VIEWS["side"][:2]
    sign = {"left": -1, "right": 1}[side["facing"]]
    pose = options["rest"]
    base = V.copy()
    for key, amount in pose.items():
        base += amount * (delta(key + "_L") + delta(key + "_R"))
    base -= base[L[36:48]].mean(0)
    basis = IDS - IDS[:, L[36:48]].mean(1)[:, None, :]
    anchors = np.array(L + target.EXTRA)
    q = np.array(B.topology()[:11144])
    edges = np.column_stack((q.ravel(), np.roll(q, 1, axis=1).ravel()))
    # Only the outward skin of the neutral head can define the profile.
    edges = edges[np.all((abs(base[:, 0]) < 48)[edges], axis=1)]
    if getattr(target, "MIRRORED", False):
        mirror_skin(base)
        mirror_skin(basis)
        A, b, _ = rows(options["prior"], target.EXTRA, neutral=base, identity=basis)
    else:
        A, b, _ = rows(options["prior"])
    eye = np.eye(len(basis))
    penalty = options["identity"]
    prior = np.linalg.lstsq(
        np.vstack((A, penalty * eye)), np.r_[b, np.zeros(len(basis))], rcond=None
    )[0]
    coefficients = prior.copy()
    cameras = target.START.astype(float).copy()
    stiffness = np.array(
        [
            [0.6, 0.65, 0.8, 12, 0.08, 0.08],
            [0.5, 0.7, 0.8, 12, 0.08, 0.08],
            [2, 1.5, 1.5, 28, 0.14, 0.14],
        ]
    )
    for _ in range(12):
        head = base + np.tensordot(coefficients, basis, 1)
        error = [
            penalty * (coefficients - prior),
            A @ coefficients - b,
            (stiffness * (cameras - target.START)).ravel(),
        ]
        jac = [
            np.pad(penalty * eye, ((0, 0), (0, 18))),
            np.pad(A, ((0, 0), (0, 18))),
            np.pad(np.diag(stiffness.ravel()), ((0, 0), (len(basis), 0))),
        ]
        for i, (obs, cam) in enumerate(
            zip((target.FRONT, target.THREE, target.PROFILE), cameras)
        ):
            idx = anchors[list(obs)]
            goal = np.array(list(obs.values()))
            wt = (
                np.array(
                    [
                        0.45 if 17 <= k <= 26 else 0.68 if k < 17 or k >= 70 else 1
                        for k in obs
                    ]
                )
                * options["views"][i]
            )
            pts = head[idx]
            directions = basis[:, idx]
            if i == 2:
                bound, t = _profile_edges(edges, project(head, cam), trace[:, 1], sign)
                left, right = bound.T
                pts = np.vstack((pts, _between(head, left, right, t)))
                directions = np.concatenate(
                    (directions, _between(basis, left, right, t)), axis=1
                )
                goal = np.vstack((goal, trace))
                wt = np.r_[wt, np.full(len(trace), options["outline"])]
            image = project(pts, cam)
            diff = image - goal
            matrix = _projection_jacobian(pts, directions, cam, image, i)
            if i == 2:
                # Point-to-normal error lets the tangential position slide
                # along a sloping nose instead of sticking to the first edge.
                segment = np.diff(project(head, cam)[bound], axis=1)[:, 0]
                normal = segment[:, ::-1] * [1, -1]
                normal /= np.linalg.norm(normal, axis=1, keepdims=True)
                start = len(idx)
                matrix[start:, 0] = np.einsum("ni,nij->nj", normal, matrix[start:])
                diff[start:, 0] = (normal * diff[start:]).sum(1)
                diff[start:, 1] = 0
                matrix[start:, 1] = 0
            scale = wt[:, None] / cam[3]
            error.append((diff * scale).ravel())
            jac.append((matrix * scale[:, :, None]).reshape(-1, matrix.shape[2]))
        J = np.vstack(jac)
        change = np.linalg.solve(
            J.T @ J + 0.08 * np.eye(J.shape[1]), -J.T @ np.concatenate(error)
        )
        coefficients = np.clip(coefficients + 0.76 * change[: len(basis)], -2.5, 2.5)
        cameras += 0.76 * change[len(basis) :].reshape(3, 6)
        if np.linalg.norm(change) < 1e-4:
            break
    if "outlines" in config:
        import refine

        views = refine.drawing(target, config["outlines"], anchors, B.topology())
        coefficients, cameras = refine.identity(
            base,
            basis,
            coefficients,
            views,
            cameras,
            B.topology(),
            sys.modules[__name__],
            config["outlines"]["identity"],
        )
    # The rig locates each camera at the final eye midpoint. Preserve the lens
    # registration when the sculpt shifts both sockets along their depth axis.
    shift = getattr(target, "SOCKET_ADVANCE", 0)
    for camera in cameras:
        camera[4:] = project(np.array([[0, 0, shift]]), camera)[0]
    print(
        "Profile samples",
        len(trace),
        "identity max",
        abs(coefficients).max(),
        "norm",
        np.linalg.norm(coefficients),
        "lenses",
        cameras.round(3),
    )
    return coefficients, pose, cameras


def warp(head, target, cameras):
    """Biharmonic interpolation in 3D. Triangulate visible feature anchors,
    then extend the displacement with the r kernel and an affine tail.
    Eye globes, ears and the neck seam must stay registered.
    """
    origin = head[L[36:48]].mean(0)
    mm = (head - origin) * 1000
    if getattr(target, "MIRRORED", False):
        # Retain the three-view statistical fit. No independent depth
        # controls at individual lip, canthus or nose vertices.
        mirror_skin(mm)
        config = tomllib.loads(Path(__file__).with_name(target.PROFILE_FIT).read_text())
        if "outlines" in config:
            import refine

            own, faces, traced = sys.modules[__name__], B.topology(), config["outlines"]
            views = refine.drawing(target, traced, L + target.EXTRA, faces)
            start = mm.copy()
            for again in (False, True):
                mm, solved = refine.follow(
                    mm, traced, views, cameras, faces, own, again=again
                )
                # The caller renders and projects with these same cameras.
                cameras[:] = solved
                mirror_skin(mm)
                if not again:
                    target.contour(mm)
            if "soft" in config:
                import soft

                # Lids, lips and folds go on to their own lines last. They
                # move too little to take the outlines with them. The crisp
                # forms that hang from those lines are built once they lie.
                traced = soft.lines(config, faces, mm, L + target.EXTRA)
                mm = soft.fit(mm, traced, config, cameras, own)
                target.edges(mm)
                soft.carry(start, mm)
                soft.report(mm, traced, cameras, own)
        else:
            target.contour(mm)
        # The eyes moved, and every later step measures from between them.
        middle = mm[L[36:48]].mean(0)
        for camera in cameras:
            camera[4:] = project(middle[None], camera)[0]
        return origin + mm / 1000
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
