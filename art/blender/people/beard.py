"""Measure visible beard coverage on a registered, invented turnaround."""

import numpy as np
from sculpt import smooth
from skin_from_target import VIEWS, blur, pixels, sample


def coverage(rgb):
    """Fraction of dark, low-chroma samples in each 7 px (~3 mm) square.

    Use normalised sRGB from the byte PNGs. The second test rejects warm shadows on the
    neck. Use the identical decision on both sides of a comparison.
    """
    r, g, b = np.moveaxis(rgb[:, :, :3], -1, 0)
    value = ((r < 0.35) & (g < 0.32) & (b > 0.68 * r - 0.014)).astype(float)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (4, 3)
        c = np.pad(value, pad, mode="edge").cumsum(axis)
        value = (
            np.take(c, range(7, c.shape[axis]), axis)
            - np.take(c, range(c.shape[axis] - 7), axis)
        ) / 7
    return value


def project(mesh, points, landmarks, folder, target, *, shape=None):
    """Project dark-pixel fractions along visible rays. Mirror an unseen jaw."""
    from mathutils.kdtree import KDTree
    from skin import inside, seg

    rgb = pixels(target)
    ids = np.empty(len(points), np.int32)
    mesh.attributes["source"].data.foreach_get("value", ids)
    numerator = np.zeros(len(points))
    denominator = np.zeros(len(points))
    x, y, z = (points - landmarks[36:48].mean(0)).T
    near = points[:, 1] < landmarks[48, 1] + 0.018
    for view in VIEWS:
        with np.load(folder / f"{view}_mesh.npz") as m:
            if not np.array_equal(ids, m["source"]):
                raise ValueError("Rebuild the portrait projection on this neutral mesh")
            left, top, w, h = m["crop"]
            xy = m["xy"]
            # Preserve the jaw outline. Use the paired marks only around
            # the moving lip, where the placement of roots matters most.
            with np.load(folder / f"{view}_warp.npz") as warp:
                aligned = sample(warp["xy"], xy[:, None])[:, 0]
            mouth = smooth(0.051, 0.027, abs(x)) * near
            uv = xy + (aligned - xy) * mouth[:, None]
            image = coverage(rgb[top : top + h, left : left + w])
            # The cage is coarser than one window on the cheek. Average
            # those windows over a vertex footprint to avoid isolated tufts.
            image = 0.44 * image + 0.56 * blur(image, 5)
            weight = np.maximum(m["cosine"], 0) ** 3
            weight *= ((uv > 0) & (uv < [w, h])).all(1)
            numerator += weight * sample(image[:, :, None], uv[:, None])[:, 0, 0]
            denominator += weight
    measured = numerator / np.maximum(denominator, 0.0001)
    # Reflect only where a better camera ray exists on the opposite cheek.
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    opposite = np.array([tree.find(p)[1] for p in points * [-1, 1, 1]])
    blend = smooth(0.20, 0.01, denominator) * smooth(0.02, 0.22, denominator[opposite])
    measured += blend * (measured[opposite] - measured)
    # Avoid growing on a dark nostril, inside the mouth or on the ear.
    lip = np.vstack([landmarks[48:60], landmarks[48]])[:, [0, 2]]
    q = points[:, [0, 2]]
    top = landmarks[48:55]
    above = points[:, 2] - np.interp(points[:, 0], top[:, 0], top[:, 2])
    upper = smooth(0.029, 0.021, abs(x)) * smooth(-0.001, 0.0001, above)
    # Upper whiskers sweep down over the lip. Keep roots on the skin.
    clearance = seg(q[near], lip) + 0.0028 * upper[near]
    measured[near] *= (~inside(q[near], lip)) * smooth(0.0014, 0.0036, clearance)
    if shape is not None:
        band = smooth(0.000, 0.0009, above) * smooth(0.010, 0.006, above)
        measured = np.maximum(
            measured, (0.54 + 0.28 * smooth(0.001, 0.006, abs(x))) * band * upper * near
        )
    whiskers = smooth(0.031, 0.056, abs(x))
    measured *= smooth(
        0.0005, -0.0025, points[:, 2] - landmarks[33, 2] - 0.062 * whiskers
    )
    if shape is not None:
        measured = shape(x, y, z, measured)
    # The closed mouth has a second, inward-facing surface behind the
    # upper lip. A projected shadow and a mirrored root can land there
    # even though none of its vertices is visible from the outside.
    for face, part in zip(mesh.polygons, mesh.attributes["part"].data):
        if part.value:
            measured[list(face.vertices)] = 0.0
    measured *= smooth(0.005, 0.018, measured)
    measured *= smooth(-0.013, -0.001, points[:, 2] - landmarks[8, 2])
    measured *= smooth(0.012, 0.004, z)
    return measured.clip(0, 1)


def compare(profile, folder, target, label):
    """Compare in reference pixels, without warping the result or fitting a threshold."""
    from skin import inside

    rgb = pixels(target)
    errors = []
    for view in VIEWS:
        left, top, w, h = profile.VIEWS[view][:4]
        ref = coverage(rgb[top : top + h, left : left + w])
        render = pixels(folder / f"cycles_{label}_{view}.png")
        y, x = np.mgrid[:h, :w]
        xy = np.stack([x, y], 2)
        uv = (xy + 0.5) * [render.shape[1] / w, render.shape[0] / h] - 0.5
        got = coverage(sample(render[:, :, :3], uv))
        mask = inside(xy.reshape(-1, 2), np.array(profile.BEARD_REGIONS[view])).reshape(
            h, w
        )
        error = 100 * abs(ref[mask] - got[mask]).mean()
        print(
            view,
            mask.sum(),
            "windows, coverage % target / Cycles",
            round(100 * ref[mask].mean(), 2),
            round(100 * got[mask].mean(), 2),
            "mean absolute error (points)",
            round(error, 2),
            flush=True,
        )
        errors.append(error)
    return errors
