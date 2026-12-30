"""Shade the loose crown curls separately from the moving facial fibres."""

import sys
from copy import deepcopy
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import surface_map
from lap_shape import accessor

DAD_HOOKS = 0.33


def visibility(strength):
    """Keep the shell ramp on the middle row and give the tips their own strip."""
    x = np.arange(32)
    ramp = np.tile(1 - strength + strength * x / 31, (32, 1))
    # Only the outer bend of a hook sees the whole sky. Mirror the peak
    # into the padding so a small, filtered card still has a dark root.
    tip = np.maximum(0, 1 - abs(23 - x) / 16)
    ramp[:9] = 0.05 + 0.95 * tip**10
    return np.repeat(ramp[:, :, None], 3, axis=2)


def map_cards(doc, data, part, dad):
    """Find whole cards by their atlas row. The upper quarter holds the hooks."""
    attrs = part["attributes"]
    faces = accessor(doc, data, part["indices"]).reshape(-1, 3)
    atlas = accessor(doc, data, attrs["TEXCOORD_0"])
    card = atlas[faces, 1].mean(axis=1) < 0.25
    vertices = np.unique(faces[card])
    if np.intersect1d(vertices, faces[~card]).size:
        raise ValueError("Loose curls must have separate vertices from the shells")
    uv = accessor(doc, data, attrs["TEXCOORD_1"])
    # Both grooms already give roots less than half visibility and tips more.
    # Map that span to texel centres 7 and 23 without changing the alpha mask.
    uv[vertices, 0] = (7.5 + 16 * (uv[vertices, 0] > 0.5)) / 32
    uv[vertices, 1] = 0.125
    if dad and vertices.size:
        # The mask clips a soft perimeter into solid rings against the sky.
        # Narrow just the loose fibres, leaving the dense shells untouched.
        colour = accessor(doc, data, attrs["COLOR_0"], raw=True)
        colour[vertices, 3] = np.rint(colour[vertices, 3] * DAD_HOOKS)
    return len(vertices)


def shade(doc, data, actor):
    """Fit the sky visibility and low-sun highlight on the boy's and Dad's hair."""
    names = {n.get("name") for n in doc["nodes"]}
    if not names.intersection({"Boy", "Dad"}):
        raise ValueError(f"{actor.name} needs the boy's or Dad's loose curl atlas")
    (crown,) = (m for m in doc["meshes"] if m["name"] == "Coils")
    (part,) = crown["primitives"]
    index = part["material"]
    mat = doc["materials"][index]
    if (
        mat["name"] != "Curls and fibres"
        or mat["occlusionTexture"].get("texCoord") != 1
    ):
        raise ValueError("Expected the original dressed crown with a visibility ramp")
    # The face uses the same material at speaking distance. Its original
    # texture, highlight and material assignment must survive this pass.
    if any(
        p is not part and p["material"] == index
        for mesh in doc["meshes"]
        for p in mesh["primitives"]
    ):
        mat = deepcopy(mat)
        part["material"] = len(doc["materials"])
        doc["materials"].append(mat)
    mat["name"] = "Crown coils"
    mat["extensions"]["KHR_materials_specular"]["specularFactor"] = 0.052
    if map_cards(doc, data, part, "Dad" in names):
        old = mat["occlusionTexture"]
        sampler = doc["textures"][old["index"]]["sampler"]
        rgb = visibility(old.get("strength", 1))
        texture = surface_map.embed(doc, data, "Crown visibility", rgb, sampler)
        mat["occlusionTexture"] = {"index": texture, "texCoord": 1}


if __name__ == "__main__":
    surface_map.finish(shade)
