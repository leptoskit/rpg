"""Check the actual glTF nodes and package the five materials for one wall patch."""

import json
import math
import shutil
from pathlib import Path

import gpu_textures
from place import surface

LIMITS = (1200000, 450000, 280000, 155000)


def inspect(path):
    doc, _ = gpu_textures.read(path)
    level = int(path.stem[-1])
    nodes = {n["name"]: n for n in doc["nodes"] if "mesh" in n}
    layout = json.loads((path.parent / "placement.json").read_text())
    if len(nodes) != sum("mesh" in n for n in doc["nodes"]):
        raise ValueError("Duplicate mesh names")
    if "review_track" in nodes:
        raise ValueError("Review ground in game package")
    for name in layout["movable_nodes"]:
        if "translation" not in nodes[name]:
            raise ValueError(f"Missing pivot on {name}")
    if math.dist(nodes["wall_clay"]["translation"], layout["anchors"]["wall_clay"]) > 1e-4:
        raise ValueError("Wet patch moved")
    if not {"walls", "painted_wall", "posts", "home_roof", "shade_tree", "canopy"} <= nodes.keys():
        raise ValueError("Missing house or tree")
    draws = triangles = tiles = 0
    for name, node in nodes.items():
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            mat = doc["materials"][primitive["material"]]
            ext = mat.get("extensions", {}).get(surface.SPECULAR_EXTENSION, {})
            if not math.isclose(ext.get("specularFactor", 1), surface.specular_factor(mat), abs_tol=1e-5):
                raise ValueError(f"Specular response changed on {name}")
            if name in layout["movable_nodes"] and mat["occlusionTexture"]["texCoord"] != 1:
                raise ValueError(f"Missing self visibility on {name}")
            if name.startswith("home_ground"):
                tiles += 1
                if mat["normalTexture"].get("texCoord") != 1 or mat["extras"]["ground"]["mask"] != "home_mask.ktx2":
                    raise ValueError("Missing terrain mask or UV")
            draws += 1
            triangles += doc["accessors"][primitive["indices"]]["count"] // 3
    if tiles != 24 or draws > 60 or triangles > LIMITS[level] or path.stat().st_size >= 128_000_000:
        raise ValueError(f"{tiles} tiles, {draws} draws, {triangles} triangles, {path.stat().st_size} bytes")
    print(f"{path.parent.name} L{level}: {draws} draws, {triangles} triangles, {path.stat().st_size} bytes", flush=True)
    return {name: nodes[name]["translation"] for name in layout["movable_nodes"]}


def pack(out):
    import texture_mips
    from place import package

    dest = out / "shared"
    dest.mkdir(exist_ok=True)
    shutil.copyfile(out / "placement.json", dest / "placement.json")
    package.pack(out)
    package.build(out, "home", inspect)
    # Stream the optional states on demand. The default is embedded in every raw level.
    layout = json.loads((dest / "placement.json").read_text())
    for state, images in layout["wall_materials"].items():
        if state == layout["default_state"]:
            continue
        for role, uri in images.items():
            texture_mips.encode(
                out / Path(uri).with_suffix(".png"),
                dest / uri,
                {"orm": "data", "color": "colour", "normal": "normal"}[role],
                "bc5" if role == "normal" else "bc7",
            )
