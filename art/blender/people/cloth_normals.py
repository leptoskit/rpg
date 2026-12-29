"""Bake normal deltas only for the cloth, including cuts added after glTF export."""

import bpy
import numpy as np


def field(doc, data, index):
    """Read a Blender scalar index or vector, including sparse position deltas."""
    acc = doc["accessors"][index]
    width = {"VEC3": 3, "SCALAR": 1}[acc["type"]]

    def rows(ref, count, kind, size):
        dtype = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[kind])
        view = doc["bufferViews"][ref["bufferView"]]
        return np.ndarray(
            (count, size),
            dtype,
            data,
            view.get("byteOffset", 0) + ref.get("byteOffset", 0),
            (view.get("byteStride", size * dtype.itemsize), dtype.itemsize),
        )

    n, kind = acc["count"], acc["componentType"]
    result = (
        rows(acc, n, kind, width).copy()
        if "bufferView" in acc
        else np.zeros((n, width), "f")
    )
    if sparse := acc.get("sparse"):
        ids = sparse["indices"]
        indices = rows(ids, sparse["count"], ids["componentType"], 1)
        result[indices.ravel()] = rows(sparse["values"], sparse["count"], kind, width)
    return result


def add_cloth_normals(doc, data):
    """Append NORMAL to each exported cloth target. data is the mutable BIN body.

    Use Blender on the final indexed triangles so the seated shape follows
    the same rule as the walking cuts. Leave facial and hair targets alone.
    """
    for mesh in doc.get("meshes", []):
        if mesh["name"] not in {"Lap wrap", "Shoulder wrapper"}:
            continue
        for part in mesh["primitives"]:
            missing = [t for t in part.get("targets", []) if "NORMAL" not in t]
            if not missing:
                continue
            attrs = part["attributes"]
            rest = field(doc, data, attrs["POSITION"])
            normal = field(doc, data, attrs["NORMAL"])
            tri = field(doc, data, part["indices"]).reshape(-1, 3)
            surface = bpy.data.meshes.new("Cloth normal bake")
            try:
                surface.from_pydata(rest.tolist(), [], tri.tolist())
                for target in missing:
                    move = field(doc, data, target["POSITION"])
                    surface.vertices.foreach_set("co", (rest + move).ravel())
                    surface.update()
                    posed = np.empty_like(normal)
                    surface.vertices.foreach_get("normal", posed.ravel())
                    delta = posed - normal
                    # The shoulder wrap and tie may share this draw.
                    # Preserve their authored split normals exactly.
                    moved = np.any(move != 0, axis=1)
                    active = np.unique(tri[moved[tri].any(axis=1)])
                    delta[~np.isin(np.arange(len(rest)), active)] = 0
                    if not np.isfinite(delta).all():
                        raise ValueError("Non-finite cloth normal")
                    target["NORMAL"] = len(doc["accessors"])
                    doc["accessors"].append(
                        {
                            "componentType": 5126,
                            "count": len(rest),
                            "type": "VEC3",
                            "bufferView": len(doc["bufferViews"]),
                        }
                    )
                    doc["bufferViews"].append(
                        {
                            "buffer": 0,
                            "byteOffset": len(data),
                            "byteLength": delta.nbytes,
                            "target": 34962,
                        }
                    )
                    data.extend(delta.tobytes())
            finally:
                bpy.data.meshes.remove(surface)
    doc["buffers"][0]["byteLength"] = len(data)
