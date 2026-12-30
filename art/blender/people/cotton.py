"""Finish the cotton on dressed, fitted Blender exports before GPU packing."""

import sys
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import occlusion
import surface_map
import weave
from lap_shape import accessor

SHEEN = {
    "Strip weave": [0.016, 0.013, 0.009],
    "Handwoven cotton": [0.006, 0.007, 0.010],
    "Red cotton": [0.012, 0.004, 0.003],
}


def volume(points, faces):
    """Signed volume about the piece's own centre, positive facing out."""
    tri = points[faces]
    a, b, c = (tri - tri.mean(axis=(0, 1))).transpose(1, 0, 2)
    return np.sum(a * np.cross(b, c)) / 6


def check_normals(points, faces, normals):
    a, b, c = points[faces].transpose(1, 0, 2)
    if np.sum(np.cross(b - a, c - a) * normals[faces].mean(axis=1)) <= 0:
        raise ValueError("Cloth normals oppose the winding")


def check_pieces(points, faces, normals):
    """Weld UV seams for the check only. Open sheets have no signed interior."""
    _, weld = np.unique(points, axis=0, return_inverse=True)
    tri = weld.ravel()[faces]
    labels = np.arange(tri.max() + 1)
    while True:
        roots = labels[tri].min(axis=1, keepdims=True)
        if np.all(labels[tri] == roots):
            break
        np.minimum.at(labels, tri, roots)
        labels = labels[labels]
    ids = labels[tri[:, 0]]
    pieces, counts = np.unique(ids, return_counts=True)
    for piece in pieces[counts >= 4]:
        mask = ids == piece
        edges = np.stack((tri[mask], np.roll(tri[mask], 1, axis=1)), axis=2)
        _, uses = np.unique(
            np.sort(edges.reshape(-1, 2), axis=1), axis=0, return_counts=True
        )
        check_normals(points, faces[mask], normals)
        if np.all(uses == 2) and volume(points, faces[mask]) <= 0:
            raise ValueError("Inside-out closed cloth piece")


def shoulder(doc, data, part, points, faces, normals):
    """Repair the original inward sweep without changing the fitted shape."""
    attrs = part["attributes"]
    uv = accessor(doc, data, attrs["TEXCOORD_0"])
    # The knot is an open-ended tube. Its own strip spans u=0..0.15
    # and v=0.68..0.89 on the left shoulder at all four levels.
    knot = (points[:, 1] > 1) & (uv[:, 0] < 0.2) & (uv[:, 1] > 0.65)
    select = knot[faces].all(axis=1)
    if not select.any() or np.any(knot[faces].any(axis=1) != select):
        raise ValueError("Expected an independent left shoulder knot")
    if volume(points, faces[select]) < 0:
        faces[select] = faces[select, ::-1]
        normals[knot] *= -1
        if "TANGENT" in attrs:
            # The tangent still follows +U. Flip the handedness with N.
            accessor(doc, data, attrs["TANGENT"])[knot, 3] *= -1
        for target in part.get("targets", []):
            if "NORMAL" in target:
                accessor(doc, data, target["NORMAL"])[knot] *= -1
    if volume(points, faces[select]) <= 0:
        raise ValueError("Inside-out shoulder knot")
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    samples = ((Vector(p), Vector(n)) for p, n in zip(points[knot], normals[knot]))
    visibility = occlusion.cloth_samples(tree, samples)
    ramp = accessor(doc, data, attrs["TEXCOORD_1"])
    ramp[knot, 0] = (0.5 + 31 * visibility) / 32


def limit_maps(doc, cloth, level):
    """Take whole mips at distance. Keep the full hair mask."""
    skin = next(m for m in doc["materials"] if m["name"] == "Skin • atlas")
    pbr = skin["pbrMetallicRoughness"]
    slots = [
        pbr["baseColorTexture"],
        pbr["metallicRoughnessTexture"],
        skin["normalTexture"],
        skin["occlusionTexture"],
        cloth["pbrMetallicRoughness"]["baseColorTexture"],
        cloth.get("normalTexture"),
    ]
    if cloth["name"] == "Red cotton":
        hair = next(m for m in doc["materials"] if m["name"] == "Curls and fibres")
        slots.append(hair["pbrMetallicRoughness"]["metallicRoughnessTexture"])
    for slot in slots:
        if slot is not None:
            image = doc["images"][doc["textures"][slot["index"]]["source"]]
            image.setdefault("extras", {})["maxSide"] = 1024 if level == 1 else 512


def finish(doc, data, actor):
    """Check the outside of the fitted cloth and finish its weave and sheen."""
    (part,) = (
        part
        for mesh in doc["meshes"]
        for part in mesh["primitives"]
        if doc["materials"][part["material"]]["name"] in SHEEN
    )
    mat = doc["materials"][part["material"]]
    attrs = part["attributes"]
    points = accessor(doc, data, attrs["POSITION"])
    normals = accessor(doc, data, attrs["NORMAL"])
    faces = accessor(doc, data, part["indices"]).reshape(-1, 3)
    level = 0
    if mat["name"] in {"Strip weave", "Red cotton"}:
        level = int(actor.stem.split("_L")[-1])
    if mat["name"] == "Strip weave":
        shoulder(doc, data, part, points, faces, normals)
    check_pieces(points, faces, normals)
    name = mat["name"]
    if name != "Handwoven cotton" and level < 2:
        if "normalTexture" in mat:
            raise ValueError(f"{name} already has a normal map")
        # Match the yarn frequencies in spin() and the 3.2 texel pitch
        # of the red cotton. Dad already carries weave or baked folds.
        size = (1536, 266, 320) if name == "Strip weave" else (1024, 160, 160)
        base = mat["pbrMetallicRoughness"]["baseColorTexture"]
        sampler = doc["textures"][base["index"]]["sampler"]
        texture = surface_map.embed(
            doc, data, "Cotton weave", weave.normal(*size)[::-1], sampler
        )
        mat["normalTexture"] = {"index": texture, "scale": 0.86}
    if level:
        limit_maps(doc, mat, level)
    key = "KHR_materials_sheen"
    mat.setdefault("extensions", {})[key] = {
        "sheenColorFactor": SHEEN[name],
        "sheenRoughnessFactor": 0.72,
    }
    if key not in doc.setdefault("extensionsUsed", []):
        doc["extensionsUsed"].append(key)


if __name__ == "__main__":
    surface_map.finish(finish)
