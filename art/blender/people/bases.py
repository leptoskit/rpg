"""Read only geometry, landmarks and skin weights from the two published models."""

import os
from itertools import product
from pathlib import Path
from typing import Literal

import numpy as np

D = os.environ["PEOPLE_SOURCES"]
ICT = Path(D) / "ict/x/ICT-FaceKit-master/FaceXModel"


def read_v(p):
    with open(p) as f:
        return np.array(
            [
                [float(x) for x in line.split()[1:4]]
                for line in f
                if line.startswith("v ")
            ]
        )


def topology():
    with open(ICT / "generic_neutral_mesh.obj") as f:
        return [
            [int(x.split("/")[0]) - 1 for x in line.split()[1:]]
            for line in f
            if line.startswith("f ")
        ]


def identity():
    cache = ICT / "cache.npz"
    if cache.exists():
        with np.load(cache) as z:
            return z["v"] * 10, z["ids"] * 10
    v = read_v(ICT / "generic_neutral_mesh.obj")
    return v * 10, np.array(
        [read_v(ICT / f"identity{i:03d}.obj") - v for i in range(100)], np.float32
    ) * 10


def fit_joints(mean, shaped, faces, pivots):
    """Follow opposite skin samples, keeping each pivot's fractional depth.

    MHR supplies one inverse bind for every identity. A nearest vertex
    would move a knee sideways when the calf gets thicker. Instead, carry
    both ends of a line through the joint to the corresponding triangles
    in the new shape. Take the median over 13 lines to reject long chords
    running down a limb or out through another part of the body.
    """
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    tree = BVHTree.FromPolygons(mean.tolist(), faces.tolist(), all_triangles=True)
    directions = [Vector(v) for v in product((-1, 0, 1), repeat=3) if v > (0, 0, 0)]
    offsets = shaped - mean

    def sample(point, direction):
        hit, normal, index, distance = tree.ray_cast(point, direction)
        if hit is None or normal.dot(direction) <= 0:
            return None
        tri = faces[index]
        shift = barycentric_transform(
            hit, *map(Vector, mean[tri]), *map(Vector, offsets[tri])
        )
        return np.array(shift), distance

    result = {}
    for name, pivot in pivots.items():
        shifts = []
        for direction in directions:
            near = sample(pivot, direction)
            far = sample(pivot, -direction)
            if near is not None and far is not None:
                (a, da), (b, db) = near, far
                shifts.append((db * a + da * b) / (da + db))
        # The world origin and external aim markers have no enclosing skin.
        result[name] = pivot + np.median(shifts, axis=0) if shifts else pivot
    return result


def body(coef, *, joints: Literal["mean", "fitted"] = "mean"):
    """Return MHR geometry, bind pivots and weights in source order, in metres."""
    if joints not in ("mean", "fitted"):
        raise ValueError(f"Unknown joint placement: {joints}")
    with (
        np.load(Path(D) / "mhr_lod1/x/lod1.npz") as z,
        np.load(Path(D) / "mhr_common/x/rig.npz") as r,
    ):
        base = z["base_shape"]
        v = base + np.tensordot(coef, z["shape_vectors"][: len(coef)], 1)
        ib = r["inverse_bind_pose"]
        from mathutils import Quaternion, Vector

        pivots = {
            str(n): np.array(
                Quaternion((q[6], *q[3:6])).inverted() @ Vector(-q[:3] / q[7])
            )
            / 100
            for n, q in zip(r["joint_names"], ib)
        }
        vertices, faces = v / 100, z["faces"]
        if joints == "fitted" and np.any(coef):
            pivots = fit_joints(base / 100, vertices, faces, pivots)
        return vertices, faces, pivots, z["skin_indices"], z["skin_weights"]
