"""Convert Cycles graphs to glTF materials. Water and scale figures stay in Cycles."""

import json
import sys
from pathlib import Path

import numpy as np
from place import occlusion
from place.export import export as export_place
from terrain import GROUND

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures


def paddle_copy(source, dest):
    """Rebase Dad's rigid paddle without re-exporting his rig or animation."""
    if dest.resolve() == source.resolve():
        raise ValueError("The original character must stay separate")
    doc, binary = gpu_textures.read(source)
    (index,) = (i for i, n in enumerate(doc["nodes"]) if n.get("name") == "Paddle")
    node = doc["nodes"][index]
    if (
        index not in doc["scenes"][doc.get("scene", 0)]["nodes"]
        or set(node) != {"mesh", "name"}
        or sum(n.get("mesh") == node["mesh"] for n in doc["nodes"]) != 1
        or any(c["target"].get("node") == index for a in doc.get("animations", []) for c in a["channels"])
    ):
        raise ValueError("Expected a static Paddle at Dad's origin")
    (primitive,) = doc["meshes"][node["mesh"]]["primitives"]
    accessor = doc["accessors"][primitive["attributes"]["POSITION"]]
    view = doc["bufferViews"][accessor["bufferView"]]
    if (
        accessor["type"] != "VEC3"
        or accessor["componentType"] != 5126
        or "sparse" in accessor
        or view.get("byteStride", 12) != 12
        or "extensions" in view
    ):
        raise ValueError("Expected uncompressed float paddle positions")
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    points = np.frombuffer(binary, "<f4", accessor["count"] * 3, offset).reshape(-1, 3)
    base = (points.min(axis=0) + points.max(axis=0)) / 2
    base[1] = points[:, 1].min()
    local = points - base
    np.testing.assert_allclose(local + base, points, atol=1e-7, rtol=0)
    node["translation"] = base.tolist()
    # Give this node its own buffer range even if another mesh shares the original.
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": local.nbytes, "target": 34962})
    doc["accessors"].append(
        {
            "bufferView": len(doc["bufferViews"]) - 1,
            "componentType": 5126,
            "type": "VEC3",
            "count": len(local),
            "min": local.min(axis=0).tolist(),
            "max": local.max(axis=0).tolist(),
        }
    )
    primitive["attributes"]["POSITION"] = len(doc["accessors"]) - 1
    doc["buffers"][0]["byteLength"] = len(binary) + local.nbytes
    gpu_textures.write(dest, doc, binary + local.tobytes())
    return dest


def export(out, level):
    # Keep the very bright spear off the shared wood, and preserve unscaled
    # leaf grain on the roof. The clay inland wears the ground's own colour sheet as it is: no tint
    # there is above one, so the sheet the terrain shader reads is never brightened.
    variants = {
        "spear wood PBR": "spear_colour",
        "spent leaves PBR": "litter_colour",
    }
    export_place(out, level, "landing", GROUND, variants=variants)
    if "compacted_diff" in json.loads((out / f"landing_lod{level}.tints.json").read_text()):
        raise ValueError("A tint above one on the inland clay would brighten the ground's colour sheet")
    occlusion.bind(out / f"landing_lod{level}.glb", material="dried palm PBR")
