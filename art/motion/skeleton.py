"""The game's skeleton and skin, read from a character's GLB with nothing but numpy."""

import json
import struct
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
KIND = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
SIDES = ("l", "r")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")
# The engine or the face moves these on top of a clip.
HELPERS = {"jaw", "eye_l", "eye_r"}


def open_glb(path):
    raw = Path(path).read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    return json.loads(raw[20 : 20 + size]), raw[28 + size :]


def accessor(doc, data, index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    width = WIDTH[a["type"]]
    kind = np.dtype(KIND[a["componentType"]])
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = view.get("byteStride", kind.itemsize * width)
    rows = np.ndarray((a["count"], width), kind, data, start, (stride, kind.itemsize))
    if a.get("normalized"):
        return np.maximum(rows / np.iinfo(kind).max, -1.0)
    return rows.copy()


def trs(node):
    m = np.eye(4)
    m[:3, :3] = Rotation.from_quat(node.get("rotation", [0, 0, 0, 1])).as_matrix()
    m[:3, :3] *= node.get("scale", [1, 1, 1])
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


class Body:
    """Rest pose in the world, parents before children, and the skin."""

    def __init__(self, path):
        self.path = Path(path)
        doc, data = open_glb(path)
        self.doc, self.data = doc, data
        nodes = doc["nodes"]
        above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        skin = doc["skins"][0]
        joints = skin["joints"]

        def depth(n):
            return 1 + depth(above[n]) if n in above else 0

        def world(n):
            m = trs(nodes[n])
            return world(above[n]) @ m if n in above else m

        order = sorted(joints, key=depth)
        self.nodes = order
        self.names = [nodes[n]["name"] for n in order]
        self.index = {name: i for i, name in enumerate(self.names)}
        self.parents = [
            order.index(above[n]) if above.get(n) in order else -1 for n in order
        ]
        inverse = accessor(doc, data, skin["inverseBindMatrices"])
        inverse = inverse.reshape(-1, 4, 4).transpose(0, 2, 1)
        binds = np.array([np.linalg.inv(inverse[joints.index(n)]) for n in order])
        # The bind pose is the rest. The nodes may hold a pose instead.
        self.rest = binds[:, :3, :3] / np.linalg.norm(
            binds[:, :3, :3], axis=1, keepdims=True
        )
        self.head = binds[:, :3, 3]
        self.root_above = world(above[order[0]]) if order[0] in above else np.eye(4)
        self.offset = np.array(
            [
                self.rest[p].T @ (self.head[i] - self.head[p]) if p >= 0 else h
                for i, (p, h) in enumerate(zip(self.parents, self.head))
            ]
        )
        self.parts = {}
        for node in nodes:
            if "mesh" not in node or "skin" not in node:
                continue
            mesh = doc["meshes"][node["mesh"]]
            points, bones, weights, faces, base = [], [], [], [], 0
            for primitive in mesh["primitives"]:
                a = primitive["attributes"]
                points.append(accessor(doc, data, a["POSITION"]))
                bones.append(accessor(doc, data, a["JOINTS_0"]))
                weights.append(accessor(doc, data, a["WEIGHTS_0"]).astype(float))
                faces.append(
                    accessor(doc, data, primitive["indices"]).reshape(-1, 3).astype(int)
                    + base
                )
                base += len(points[-1])
            remap = np.array([order.index(j) for j in joints])
            w = np.concatenate(weights)
            self.parts[mesh["name"]] = (
                np.concatenate(points).astype(float),
                remap[np.concatenate(bones).astype(int)],
                w / w.sum(1, keepdims=True),
                np.concatenate(faces),
            )

    def at(self, name):
        return self.head[self.index[name]]

    def rot(self, name):
        return self.rest[self.index[name]]

    def world(self, local, hips):
        """Local turns (frames x bones x 3 x 3) and the pelvis place in the world: turns and heads."""
        frames = len(local)
        turn = np.empty((frames, len(self.names), 3, 3))
        at = np.empty((frames, len(self.names), 3))
        for i, p in enumerate(self.parents):
            if p < 0:
                turn[:, i], at[:, i] = self.rest[i], self.head[i]
                continue
            turn[:, i] = turn[:, p] @ local[:, i]
            at[:, i] = at[:, p] + turn[:, p] @ self.offset[i]
            if self.names[i] == "pelvis":
                at[:, i] = hips
        return turn, at

    def local(self, turn):
        """World turns back to turns inside each bone's parent."""
        out = np.empty_like(turn)
        for i, p in enumerate(self.parents):
            out[:, i] = (
                turn[:, i] if p < 0 else np.swapaxes(turn[:, p], 1, 2) @ turn[:, i]
            )
        return out

    def skin(self, part, turn, at, rows=slice(None)):
        """The skinned points of one mesh: frames x points x 3."""
        points, bones, weights, _ = self.parts[part]
        points, bones, weights = points[rows], bones[rows], weights[rows]
        out = np.zeros((len(turn), len(points), 3))
        for k in range(bones.shape[1]):
            use = weights[:, k] > 0
            b = bones[use, k]
            inside = np.einsum("nji,nj->ni", self.rest[b], points[use] - self.head[b])
            moved = np.einsum("fnij,nj->fni", turn[:, b], inside) + at[:, b]
            out[:, use] += moved * weights[use, k][None, :, None]
        return out


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def frame(along, side):
    """An axis system with Y on `along` and X as near `side` as it can be."""
    y = unit(along)
    x = unit(side - (side * y).sum(-1, keepdims=True) * y)
    return np.stack((x, y, np.cross(x, y)), -1)


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * x * (x * (6 * x - 15) + 10)
