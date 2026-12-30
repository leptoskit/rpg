"""Check the actual glTF nodes and package the five materials for one wall patch."""

import json
import math
import shutil
from pathlib import Path

import gpu_textures
from place import surface

# Home 01 used 580,898 triangles. Allow the close roof ten per cent more.
LIMITS = (638_987, 450000, 280000, 155000)


# Use the same dielectric response on both sides of the wall UV seam.
# Keep this constant across states. A hand changes roughness in the ORM.
REFLECTION = {"wall plaster": 0.12, "wall slip": 0.12, "hewn wood": 0.31, "fired clay": 0.025}


def response(mat):
    return REFLECTION.get(mat["name"].removesuffix(" movable").removesuffix(" PBR"), surface.specular_factor(mat))


def reflect(path):
    doc, binary = gpu_textures.read(path)
    for mat in doc["materials"]:
        strength = response(mat)
        if strength != surface.specular_factor(mat):
            mat.setdefault("extensions", {})[surface.SPECULAR_EXTENSION] = {"specularFactor": strength}
    gpu_textures.write(path, doc, binary)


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
        if name in layout["anchors"] and math.dist(nodes[name]["translation"], layout["anchors"][name]) > 1e-4:
            raise ValueError(f"Wrong pivot on {name}")
    if math.dist(nodes["wall_clay"]["translation"], layout["anchors"]["wall_clay"]) > 1e-4:
        raise ValueError("Wet patch moved")
    if not {"walls", "painted_wall", "posts", "home_roof", "shade_tree", "canopy"} <= nodes.keys():
        raise ValueError("Missing house or tree")
    draws = triangles = tiles = 0
    for name, node in nodes.items():
        primitives = doc["meshes"][node["mesh"]]["primitives"]
        if name in {"white_bowl", "charcoal_bowl"}:
            rough = {
                doc["materials"][p["material"]]["name"]: doc["materials"][p["material"]]["pbrMetallicRoughness"].get(
                    "roughnessFactor", 1
                )
                for p in primitives
            }
            if rough["fired clay PBR movable"] < 0.8 or rough["wet paint movable"] > 0.35:
                raise ValueError(f"Bad glaze on {name}")
        for primitive in primitives:
            mat = doc["materials"][primitive["material"]]
            ext = mat.get("extensions", {}).get(surface.SPECULAR_EXTENSION, {})
            if not math.isclose(ext.get("specularFactor", 1), response(mat), abs_tol=1e-5):
                raise ValueError(f"Specular response changed on {name}")
            if name in layout["movable_nodes"] and mat["occlusionTexture"]["texCoord"] != 1:
                raise ValueError(f"Missing self visibility on {name}")
            if name.startswith("home_ground"):
                tiles += 1
                if mat["normalTexture"].get("texCoord") != 1 or mat["extras"]["ground"]["mask"] != "home_mask.ktx2":
                    raise ValueError("Missing terrain mask or UV")
            draws += 1
            triangles += doc["accessors"][primitive["indices"]]["count"] // 3
    if tiles != 24 or draws > 65 or triangles > LIMITS[level] or path.stat().st_size >= 128_000_000:
        raise ValueError(f"{tiles} tiles, {draws} draws, {triangles} triangles, {path.stat().st_size} bytes")
    print(f"{path.parent.name} L{level}: {draws} draws, {triangles} triangles, {path.stat().st_size} bytes", flush=True)
    return {name: nodes[name]["translation"] for name in layout["movable_nodes"]}


def pack(out):
    from place import package

    dest = out / "shared"
    dest.mkdir(exist_ok=True)
    shutil.copyfile(out / "placement.json", dest / "placement.json")
    package.pack(out)
    package.build(out, "home", inspect)
    pack_states(out, dest, json.loads((dest / "placement.json").read_text()))


def pack_states(out, dest, layout):
    """Stream optional wall maps. The default is embedded in every raw level."""
    import texture_mips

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
