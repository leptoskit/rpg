"""Validate the board position, character pivots and plant data after packing."""

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from place import audit, surface
from props import FURNITURE, MOVABLE, PROPS, SEEDS
from woodland import texels


def check_nodes(document, nodes, meshes):
    if sum(len(m["primitives"]) for m in meshes) > 160:
        raise ValueError("Over 160 instanced draws in the Square")

    def bounds(name):
        prim = meshes[nodes[name]["mesh"]]["primitives"][0]
        attr = document["accessors"][prim["attributes"]["POSITION"]]
        return attr["min"], attr["max"]

    def image_name(slot):
        texture = document["textures"][slot["index"]]
        source = texture.get("extensions", {}).get("KHR_texture_basisu", texture)["source"]
        image = document["images"][source]
        return Path(image.get("uri") or image["name"]).stem

    for name in ("silk_cotton", "climbing_stems", "understorey_stems"):
        prim = meshes[nodes[name]["mesh"]]["primitives"][0]
        mat = document["materials"][prim["material"]]
        if image_name(mat["occlusionTexture"]) != "ceiba_arm":
            raise ValueError(f"Wrong bark occlusion on {name}")
    for name, colour, normal, roughness in [
        ("family_posts", "carving_colour", "carving_normal", "carving_surface"),
        ("drum", "sapwood", "sapwood_normal", "rough_wood_arm_2k"),
    ]:
        prim = meshes[nodes[name]["mesh"]]["primitives"][0]
        mat = document["materials"][prim["material"]]
        pbr = mat["pbrMetallicRoughness"]
        maps = (pbr["baseColorTexture"], mat["normalTexture"], pbr["metallicRoughnessTexture"])
        if tuple(map(image_name, maps)) != (colour, normal, roughness):
            raise ValueError(f"Wrong timber maps on {name}")
    lo, hi = bounds("roof_frame")
    if math.dist((hi[0] - lo[0], hi[2] - lo[2], hi[1]), (12.6, 7.8, 8.35)) > 0.001:
        raise ValueError("Shed frame outside the survey")
    lining = meshes[nodes["palm_underlay"]["mesh"]]["primitives"][0]
    straw = document["materials"][lining["material"]]
    if not straw.get("doubleSided") or straw.get("alphaMode", "OPAQUE") != "OPAQUE":
        raise ValueError("Roof lining must block the sky from either side")
    for node in document["nodes"]:
        if "mesh" not in node:
            continue
        bundle = meshes[node["mesh"]]
        if not bundle["name"].startswith("split_palm_"):
            continue
        if bundle["primitives"][0]["material"] != lining["material"]:
            raise ValueError("Palm bundles and lining must use the same dry fibres")
        # In glTF local X runs across the bundle and -Z runs from heel to tip.
        # Their vertical components give the angle from the steepest descent.
        x, y, z, w = node["rotation"]
        angle = math.atan2(x * y + w * z, y * z - w * x)
        if abs(angle) > math.radians(15):
            raise ValueError(f"{node['name']} is {math.degrees(angle):.1f} degrees off the fall line")
    lo, hi = bounds("seed_board")
    size = [b - a for a, b in zip(lo, hi, strict=True)]
    if any(abs(a - b) > 0.007 for a, b in zip(size, [0.69, 0.07, 0.19], strict=True)):
        raise ValueError(f"Wrong board dimensions {size}")
    anchors = {
        "board": (-5.25, 0.30, 0.78),
        "lie_boy": (-5.23, 0.30, -0.14),
        "seat_etebom": (-5.87, 0.30, 0.88),
        "seat_nkoyo": (-4.63, 0.30, 0.84),
        "step_top": (-5.9, 0.30, 1.9),
        "drum": (-1.75, 0.30, -0.06),
        "drum_strike": (-1.75, 1.42, -0.06),
        "pot_2": (-3.49, 0.30, -1.76),
        "silk_cotton": (0, 0, 24),
    }
    for name, pivot in anchors.items():
        if math.dist(nodes[name].get("translation", [0, 0, 0]), pivot) > 1e-5:
            raise ValueError(f"Wrong origin on {name}")
    for name in FURNITURE - {"basket_4"}:
        if abs(nodes[name]["translation"][1] - 0.30) > 1e-5:
            raise ValueError(f"{name} must rest on the platform")
    for name, yaw, height in [
        ("lie_boy", 0, None),
        ("seat_etebom", 90, 0.27),
        ("seat_nkoyo", 270, 0.31),
        ("drum", 38, None),
        ("drum_strike", 117, None),
    ]:
        node = nodes[name]
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        aim = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))
        a = math.radians(yaw)
        if math.dist(aim, (math.sin(a), 0, math.cos(a))) > 1e-5:
            raise ValueError(f"Heading lost on {name}")
        if height and abs(node.get("extras", {}).get("seat_height_m", 0) - height) > 1e-5:
            raise ValueError(f"Seat height lost on {name}")
    for name in PROPS:
        if "mesh" not in nodes[name] or (name != "seed_board" and "translation" not in nodes[name]):
            raise ValueError(f"Lost mesh or pivot on {name}")
    for name in sorted(MOVABLE):
        for prim in meshes[nodes[name]["mesh"]]["primitives"]:
            ao = document["materials"][prim["material"]].get("occlusionTexture", {})
            if ao.get("texCoord") != 1 or "TEXCOORD_1" not in prim["attributes"]:
                raise ValueError(f"Lost self occlusion on {name}")
            if image_name(ao) != "prop_visibility":
                raise ValueError(f"Wrong visibility texture on {name}")
    pits = {f"pit_{j + 1:02d}": n for j, n in enumerate((3, 9, 0, 1, 1, 0, 0, 2, 1, 0, 3, 0))}
    pits.update(store_etebom=8, store_nkoyo=20)
    want = SEEDS.copy()

    def children(name):
        return [document["nodes"][i]["name"] for i in nodes[name].get("children", [])]

    if set(children("board")) != set(pits) | {"seed_board"}:
        raise ValueError("The pits must move with the board")
    for name, count in pits.items():
        actual = children(name)
        if len(actual) != count or not want.issuperset(actual):
            raise ValueError(f"Wrong position in {name}")
        for seed in actual:
            if "mesh" not in nodes[seed] or "translation" not in nodes[seed]:
                raise ValueError(f"Lost movable seed {seed}")
            want.remove(seed)
    if "the_seed" not in children("pit_02"):
        raise ValueError("The sea bean must start in pit 2")
    if want:
        raise ValueError(f"Missing seeds {sorted(want)}")
    if surface.DIFFUSE_TRANSMISSION not in document["extensionsUsed"]:
        raise ValueError("Missing diffuse transmission on foliage")
    for name in (
        "palm_underlay",
        "ceiba_crown",
        "path_palm_leaves",
        "west_palm_leaves",
        "far_palm_leaves",
        "verge_sprays",
        "root_pockets",
        "understorey",
        "woodland",
        "verge_plants",
    ):
        node = nodes[name]
        prim = meshes[node["mesh"]]["primitives"][0]
        mat = document["materials"][prim["material"]]
        pbr = mat["pbrMetallicRoughness"]
        leaf_name = {"palm_underlay": "dried palm", "woodland": "tree profiles", "verge_plants": "broad leaves"}.get(
            name, "backlit leaves"
        )
        if mat["name"] != leaf_name + " PBR" or not mat.get("doubleSided"):
            raise ValueError(f"Wrong leaf material on {name}")
        transmission = mat["extensions"][surface.DIFFUSE_TRANSMISSION]
        if transmission.get("diffuseTransmissionColorTexture") != pbr["baseColorTexture"] or not math.isclose(
            transmission["diffuseTransmissionFactor"], surface.TRANSLUCENCY[leaf_name], abs_tol=1e-6
        ):
            raise ValueError(f"Wrong transmitted light on {name}")
        if name == "palm_underlay":
            if image_name(pbr["baseColorTexture"]) != "split_fibre":
                raise ValueError("The roof lost its dry palm fibres")
            continue
        if name == "woodland":
            for slot, role in [
                (pbr["baseColorTexture"], "colour"),
                (mat["normalTexture"], "normal"),
                (mat["occlusionTexture"], "arm"),
            ]:
                if image_name(slot) != "woodland_" + role:
                    raise ValueError(f"Missing {role} on woodland")
        if leaf_name in surface.CUTOUTS and (mat.get("alphaMode") != "MASK" or mat.get("alphaCutoff", 0.5) != 0.5):
            raise ValueError(f"Bad cutout in {name}")
        if "TEXCOORD_1" not in prim["attributes"] or node.get("extras", {}).get("wind") != "bend_phase":
            raise ValueError(f"Missing wind data in {name}")
    if any(k.startswith("cycles_") for k in nodes):
        raise ValueError("Reference objects in the game model")


def read_header(file):
    file.seek(12)
    size, _ = struct.unpack("<II", file.read(8))
    return size, json.loads(file.read(size))


def check_pivots(folder):
    """Changing the level must not move a loose prop, including any seed or fruit."""
    for level in range(4):
        with (folder / f"square_lod{level}.glb").open("rb") as file:
            _, doc = read_header(file)
        poses = {
            n["name"]: tuple(n.get(k) for k in ("translation", "rotation", "scale", "matrix"))
            for n in doc["nodes"]
            if n["name"] in MOVABLE
        }
        if level == 0:
            reference = poses
        changed = sorted(name for name in MOVABLE if name not in poses or poses[name] != reference.get(name))
        if changed:
            raise ValueError(f"Moved props at L{level}: {changed}")
    print(f"Matching pivots for {len(MOVABLE)} movable nodes across four levels")


def crown(path, name="ceiba_crown"):
    """Check every leaf position, triangle and cutout UV in the embedded export."""
    # Read just the crown's buffer views. No full model copies during finish.
    with path.open("rb") as file:
        size, document = read_header(file)
        node = next(n for n in document["nodes"] if n["name"] == name)
        primitive = document["meshes"][node["mesh"]]["primitives"][0]
        digest = hashlib.sha256()
        for index in [
            primitive["indices"],
            *(primitive["attributes"][k] for k in ("POSITION", "TEXCOORD_0", "TEXCOORD_1")),
        ]:
            accessor = document["accessors"][index]
            view = document["bufferViews"][accessor["bufferView"]]
            file.seek(28 + size + view.get("byteOffset", 0))
            digest.update(file.read(view["byteLength"]))
        return node.get("translation", [0, 0, 0]), digest.hexdigest()


def inspect(path):
    # Packing calls us before it copies the handover into shared/.
    root = path.parent
    if root.name in ("shared", "web") and not (root / "look.json").exists():
        root = root.parent
    look = json.loads((root / "look.json").read_text())
    if set(look["movable_nodes"]) != MOVABLE:
        raise ValueError("Incorrect static sky exclusions")
    if path.parent.name in ("shared", "web"):
        # Packing verifies the mesh first. The final audit also checks the
        # byte dimensions of the delivered maps, including the browser set.
        for role in ("colour", "normal", "arm"):
            with (path.parent / f"woodland_{role}.ktx2").open("rb") as file:
                file.seek(20)
                if struct.unpack("<II", file.read(8)) != (texels.SIZE, texels.SIZE):
                    raise ValueError(f"Downsampled tree {role}")
    else:
        with path.open("rb") as file:
            size, document = read_header(file)
            texels.check(file, document, 28 + size, look["cameras"])
    eyes = {k: v["eye"] for k, v in look["cameras"].items()}
    audit.inspect(path, "square", 60, eyes, check_nodes, limits={0: 1_500_000, 1: 450_000})


if __name__ == "__main__":
    for name in sys.argv[1:]:
        inspect(Path(name))
