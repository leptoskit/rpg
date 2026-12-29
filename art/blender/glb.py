"""Writes a skinned character with face shapes and clips as one GLB.

Blender's exporter mixes custom and automatic normals when a mesh has shape
keys, which lights a moving face wrongly. Here the shape normals come from the
detailed surface, and unchanged vertices cost nothing.
"""

import json
import struct

import numpy as np

FLOAT, SHORT, BYTE, INT = 5126, 5123, 5121, 5125
_WIDTH = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}


class Writer:
    def __init__(self):
        self.blob = bytearray()
        self.json = {"asset": {"version": "2.0", "generator": "leptoskit/rpg art scripts"}, "buffers": [{}],
                     "bufferViews": [], "accessors": [], "images": [], "textures": [], "samplers": [
                         {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
                     "materials": [], "meshes": [], "nodes": [], "skins": [], "animations": [],
                     "scenes": [{"nodes": []}], "scene": 0}

    def view(self, data, target=None):
        self.blob += b"\0" * (-len(self.blob) % 4)
        entry = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        if target:
            entry["target"] = target
        self.blob += data
        self.json["bufferViews"].append(entry)
        return len(self.json["bufferViews"]) - 1

    def accessor(self, values, component=FLOAT, bounds=False, target=None, normalized=False):
        kind = {FLOAT: np.float32, SHORT: np.uint16, BYTE: np.uint8, INT: np.uint32}[component]
        values = np.asarray(values)
        values = values.reshape(len(values), -1).astype(kind)
        entry = {"bufferView": self.view(values.tobytes(), target), "componentType": component,
                 "count": len(values), "type": _WIDTH[values.shape[1]]}
        if normalized:
            entry["normalized"] = True
        if bounds:
            entry["min"], entry["max"] = values.min(0).tolist(), values.max(0).tolist()
        self.json["accessors"].append(entry)
        return len(self.json["accessors"]) - 1

    def sparse(self, values, tiny):
        """Offsets that are zero for most vertices."""
        values = np.asarray(values, dtype=np.float32)
        moved = np.where(np.abs(values).max(1) > tiny)[0]
        entry = {"componentType": FLOAT, "count": len(values), "type": "VEC3"}
        entry["min"], entry["max"] = np.minimum(values.min(0), 0).tolist(), np.maximum(values.max(0), 0).tolist()
        if len(moved):
            entry["sparse"] = {
                "count": len(moved),
                "indices": {"bufferView": self.view(moved.astype(np.uint16).tobytes()), "componentType": SHORT},
                "values": {"bufferView": self.view(values[moved].tobytes())},
            }
        self.json["accessors"].append(entry)
        return len(self.json["accessors"]) - 1

    def texture(self, path):
        with open(path, "rb") as file:
            view = self.view(file.read())
        mime = "image/jpeg" if path.endswith(".jpg") else "image/png"
        self.json["images"].append({"bufferView": view, "mimeType": mime})
        self.json["textures"].append({"sampler": 0, "source": len(self.json["images"]) - 1})
        return len(self.json["textures"]) - 1

    def material(self, name, color, normal, orm):
        packed = self.texture(orm)
        self.json["materials"].append({
            "name": name,
            "pbrMetallicRoughness": {"baseColorTexture": {"index": self.texture(color)},
                                     "metallicRoughnessTexture": {"index": packed}, "metallicFactor": 1.0,
                                     "roughnessFactor": 1.0},
            "normalTexture": {"index": self.texture(normal)},
            "occlusionTexture": {"index": packed},
        })
        return len(self.json["materials"]) - 1

    def skeleton(self, names, parents, rotation, translation, world_rotation, world_position, root_name):
        """Adds the bones. Returns the skin and the node of each bone."""
        first = len(self.json["nodes"])
        for name, q, t in zip(names, rotation, translation):
            self.json["nodes"].append({"name": name, "rotation": [round(float(x), 6) for x in q],
                                       "translation": [round(float(x), 6) for x in t]})
        for i, p in enumerate(parents):
            if p >= 0:
                self.json["nodes"][first + p].setdefault("children", []).append(first + i)
        inverse = np.tile(np.eye(4), (len(names), 1, 1))
        inverse[:, :3, :3] = np.swapaxes(world_rotation, 1, 2)
        inverse[:, :3, 3] = -np.einsum("bji,bj->bi", world_rotation, world_position)
        self.json["skins"].append({
            "name": root_name, "skeleton": first, "joints": list(range(first, first + len(names))),
            "inverseBindMatrices": self.accessor(np.swapaxes(inverse, 1, 2).reshape(-1, 16)),
        })
        self.json["nodes"].append({"name": root_name, "children": [first]})
        self.json["scenes"][0]["nodes"].append(len(self.json["nodes"]) - 1)
        return len(self.json["skins"]) - 1, first

    def mesh(self, name, part, tangents, joints4, weights4, material, skin, shapes=()):
        """One skinned part. Corners that differ in either UV set are split."""
        corner = part.triangles.reshape(-1)
        uv, uv2 = part.uv.reshape(-1, 2), part.uv2.reshape(-1, 2)
        tangent = tangents.reshape(-1, 4)
        key = np.concatenate([corner[:, None], np.round(uv * 65536).astype(np.int64),
                              np.round(uv2 * 65536).astype(np.int64), tangent[:, 3:].astype(np.int64)], 1)
        _, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
        # Keep triangles in their own order, which is kinder to the vertex cache.
        order = np.argsort(first)
        rank = np.empty_like(order)
        rank[order] = np.arange(len(order))
        index, first = rank[index.ravel()], first[order]
        vertex = corner[first]
        # glTF puts v = 0 at the top.
        flip = lambda t: np.stack([t[:, 0], 1 - t[:, 1]], 1)
        t = tangent[first].copy()
        whole = np.round(weights4[vertex] * 65535).astype(int)
        whole[:, 0] += 65535 - whole.sum(1)
        attributes = {
            "POSITION": self.accessor(part.points[vertex], bounds=True, target=34962),
            "NORMAL": self.accessor(part.normals[vertex], target=34962),
            "TANGENT": self.accessor(t, target=34962),
            "TEXCOORD_0": self.accessor(flip(uv[first]), target=34962),
            "TEXCOORD_1": self.accessor(flip(uv2[first]), target=34962),
            "JOINTS_0": self.accessor(joints4[vertex], BYTE, target=34962),
            "WEIGHTS_0": self.accessor(whole, SHORT, target=34962, normalized=True),
        }
        primitive = {"attributes": attributes, "indices": self.accessor(index, SHORT, target=34963), "material": material}
        entry = {"name": name, "primitives": [primitive]}
        if shapes:
            primitive["targets"] = [{"POSITION": self.sparse(part.shapes[s][vertex], 2e-6),
                                     "NORMAL": self.sparse(part.shape_normals[s][vertex], 2e-3)} for s in shapes]
            entry["weights"] = [0.0] * len(shapes)
            entry["extras"] = {"targetNames": list(shapes)}
        self.json["meshes"].append(entry)
        self.json["nodes"].append({"name": name, "mesh": len(self.json["meshes"]) - 1, "skin": skin})
        node = len(self.json["nodes"]) - 1
        self.json["scenes"][0]["nodes"].append(node)
        return node, len(vertex)

    def clip(self, name, times, tracks, **extras):
        """`tracks` is a list of (node, path, values). Still tracks keep one key."""
        clock = self.accessor(times, bounds=True)
        still = None
        samplers, channels = [], []
        for node, path, values in tracks:
            values = np.asarray(values, dtype=np.float32)
            if path == "rotation":
                flips = np.cumprod(np.where((values[1:] * values[:-1]).sum(1) < 0, -1, 1))
                values = np.concatenate([values[:1], values[1:] * flips[:, None]])
            if np.abs(values - values[:1]).max() < 1e-5:
                if still is None:
                    still = self.accessor(np.array([times[0]]), bounds=True)
                source, values = still, values[:1]
            else:
                source = clock
            data = values.reshape(-1) if path == "weights" else values
            samplers.append({"input": source, "output": self.accessor(data), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": path}})
        self.json["animations"].append({"name": name, "samplers": samplers, "channels": channels, "extras": extras})

    def save(self, path):
        out = {k: v for k, v in self.json.items() if v != []}
        self.blob += b"\0" * (-len(self.blob) % 4)
        out["buffers"] = [{"byteLength": len(self.blob)}]
        text = json.dumps(out, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        with open(path, "wb") as file:
            file.write(struct.pack("<III", 0x46546C67, 2, 28 + len(text) + len(self.blob)))
            file.write(struct.pack("<II", len(text), 0x4E4F534A) + text)
            file.write(struct.pack("<II", len(self.blob), 0x004E4942) + self.blob)
        return 28 + len(text) + len(self.blob)


def read(path):
    """The JSON and binary halves of a GLB."""
    with open(path, "rb") as file:
        data = file.read()
    length = struct.unpack("<I", data[12:16])[0]
    return json.loads(data[20: 20 + length]), data[28 + length:]


def values(document, blob, index):
    """An accessor as an array. Handles the float tracks and meshes we read."""
    entry = document["accessors"][index]
    view = document["bufferViews"][entry["bufferView"]]
    kind = {FLOAT: np.float32, SHORT: np.uint16, BYTE: np.uint8, INT: np.uint32}[entry["componentType"]]
    width = {v: k for k, v in _WIDTH.items()}[entry["type"]]
    start = view.get("byteOffset", 0) + entry.get("byteOffset", 0)
    return np.frombuffer(blob, kind, entry["count"] * width, start).reshape(entry["count"], width)
