"""Reads the MakeHuman base body and its shape targets, without the add-on.

The base mesh, targets, rigs and weights in the MPFB repository are CC0. Its
program is GPL, so none of it is run or copied here: the files are plain text
and this module only parses them.

Everything is in the game's space: metres, Y up, +Z to the front, and the
character's left is +X.
"""

import gzip
import json
import os

import numpy as np

BODY_VERTICES = 13380  # vertices past these are helpers: eyes, teeth, joints
SCALE = 0.1  # the base mesh is in decimetres


class Base:
    """The base mesh: positions, and quads with a UV per corner, by group."""

    def __init__(self, data):
        self.data = data
        positions, uvs = [], []
        self.groups = {}
        current = None
        with open(os.path.join(data, "3dobjs", "base.obj")) as file:
            for line in file:
                part = line.split()
                if not part:
                    continue
                if part[0] == "v":
                    positions.append([float(x) for x in part[1:4]])
                elif part[0] == "vt":
                    uvs.append([float(x) for x in part[1:3]])
                elif part[0] == "g":
                    current = self.groups.setdefault(part[1], [])
                elif part[0] == "f":
                    corners = [[int(i) - 1 for i in corner.split("/")[:2]] for corner in part[1:]]
                    current.append(corners if len(corners) == 4 else corners + corners[-1:])
        self.positions = np.array(positions)
        self.uvs = np.array(uvs)
        self.groups = {name: np.array(faces) for name, faces in self.groups.items()}
        self.vertices = {name: np.unique(faces[:, :, 0]) for name, faces in self.groups.items()}

    def target(self, name):
        """The offsets of one target, for every vertex, in decimetres."""
        path = name if os.path.isabs(name) else os.path.join(self.data, "targets", name + ".target.gz")
        offsets = np.zeros_like(self.positions)
        with (gzip.open if path.endswith(".gz") else open)(path, "rt") as file:
            for line in file:
                part = line.split()
                if len(part) == 4 and part[0].isdigit():
                    offsets[int(part[0])] = [float(x) for x in part[1:]]
        return offsets

    def age(self, years, muscle="averagemuscle", weight="averageweight", region="african", sex="male"):
        """Offsets for a child between one and ten years old."""
        old = (years - 1) / 9
        return sum(
            share * (self.target(f"macrodetails/{region}-{sex}-{age}")
                     + self.target(f"macrodetails/universal-{sex}-{age}-{muscle}-{weight}"))
            for age, share in (("baby", 1 - old), ("child", old))
        )

    def weights(self, rig="game_engine"):
        """Skin weights as {bone: (vertex indices, weights)}."""
        with open(os.path.join(self.data, "rigs", "standard", f"weights.{rig}.json")) as file:
            table = json.load(file)["weights"]
        return {
            bone: (np.array([p[0] for p in pairs], dtype=int), np.array([p[1] for p in pairs], dtype=float))
            for bone, pairs in table.items()
        }


def calm(points, quads, inside, times=300):
    """Smooths a patch flat between its edges. `inside` marks the vertices that may move."""
    edges = np.unique(np.sort(np.stack([quads, np.roll(quads, -1, 1)], 2).reshape(-1, 2), 1), axis=0)
    edges = edges[(edges[:, 0] != edges[:, 1]) & (inside[edges[:, 0]] | inside[edges[:, 1]])]
    a, b = np.concatenate([edges, edges[:, ::-1]]).T
    count = np.maximum(np.bincount(a, minlength=len(points)), 1)[:, None]
    points = points.copy()
    for _ in range(times):
        total = np.zeros_like(points)
        np.add.at(total, a, points[b])
        points[inside] = (total / count)[inside]
    return points


def push(points, canon, moves):
    """Soft pushes, mirrored left and right, placed by canonical position."""
    points = points.copy()
    side = np.sign(canon[:, 0])
    mirrored = np.stack([np.abs(canon[:, 0]), canon[:, 1], canon[:, 2]], 1)
    for center, reach, offset in moves:
        share = np.exp(-2.2 * (((mirrored - center) / np.asarray(reach)) ** 2).sum(1))
        step = np.outer(share, offset) / 1000
        step[:, 0] *= side
        points += step
    return points


def triangulate(quads):
    """Splits quads (N, 4, ...) into triangles, dropping collapsed ones."""
    triangles = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    index = triangles[..., 0] if triangles.ndim == 3 else triangles
    keep = (index[:, 0] != index[:, 1]) & (index[:, 1] != index[:, 2]) & (index[:, 2] != index[:, 0])
    return triangles[keep]


def vertex_normals(positions, triangles):
    """Area-weighted normals, one per position."""
    a, b, c = (positions[triangles[:, k]] for k in range(3))
    face = np.cross(b - a, c - a)
    normals = np.zeros_like(positions)
    for k in range(3):
        np.add.at(normals, triangles[:, k], face)
    return normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
