"""Read only geometry, landmarks and skin weights from the two published models."""

import os
from pathlib import Path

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


def body(coef):
    with (
        np.load(Path(D) / "mhr_lod1/x/lod1.npz") as z,
        np.load(Path(D) / "mhr_common/x/rig.npz") as r,
    ):
        v = z["base_shape"] + np.tensordot(coef, z["shape_vectors"][: len(coef)], 1)
        ib = r["inverse_bind_pose"]
        from mathutils import Quaternion, Vector

        joints = {
            str(n): np.array(
                Quaternion((q[6], *q[3:6])).inverted() @ Vector(-q[:3] / q[7])
            )
            / 100
            for n, q in zip(r["joint_names"], ib)
        }
        return v / 100, z["faces"], joints, z["skin_indices"], z["skin_weights"]
