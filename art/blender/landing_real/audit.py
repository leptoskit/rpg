"""Landing landmarks, pivots and headings."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import handover
import turn
from place import audit


def check_nodes(document, nodes, meshes):
    placements = sum(len(meshes[n["mesh"]]["primitives"]) for n in nodes.values() if "mesh" in n)
    if placements > 1272:
        raise ValueError(f"Too many primitive placements in the Landing: {placements}")
    if "stool" not in nodes:
        raise ValueError("Missing stool camera origin")
    required = {
        "dad_kneel",
        "dad_carve",
        "seat_dad",
        "seat_boy",
        "under_net",
        "path_home",
        "landing_ground",
        "mooring_efiong",
        "mooring_long",
        "mooring_dad",
        "mooring_little",
        "mooring_mended",
    }
    required.update(
        {"trap_door", "spear_net", "spear", "log", "rack_a", "rack_b", "rest", "trap", "canoe_dad_net", "shelter"}
    )
    if missing := required - nodes.keys():
        raise ValueError(f"Missing {sorted(missing)}")
    leaves = {"dried palm PBR", "gable leaves PBR", "creek leaves PBR", "spent leaves PBR"}
    grain = set()
    litter = set()
    for mat in document["materials"]:
        if (
            mat["name"] == "inland clay PBR"
            and "KHR_texture_basisu" in document.get("extensionsUsed", [])
            and mat["pbrMetallicRoughness"].get("metallicFactor", 1) != 0
        ):
            raise ValueError("Packed clay must not read soak as metal")
        if mat["name"] == "dried palm PBR":
            ao = mat.get("occlusionTexture", {})
            if ao.get("texCoord") != 1 or not math.isclose(ao.get("strength", 1), 0.605, abs_tol=1e-6):
                raise ValueError("Missing local straw visibility")
        if mat["name"] in leaves:
            leaves.remove(mat["name"])
            mode = "MASK" if mat["name"] == "spent leaves PBR" else "OPAQUE"
            if mat.get("alphaMode", "OPAQUE") != mode or not mat.get("doubleSided"):
                raise ValueError(f"Expected {mode}, two-sided blades on {mat['name']}")
            group = litter if mat["name"] == "spent leaves PBR" else grain
            group.add(mat["pbrMetallicRoughness"]["baseColorTexture"]["index"])
        ground = mat.get("extras", {}).get("ground")
        if ground is not None and (
            ground.get("normal_scale") != handover.GROUND_NORMAL_SCALE
            or not math.isclose(mat["normalTexture"].get("scale", 1), ground["normal_scale"], abs_tol=1e-6)
        ):
            raise ValueError(f"Ground layers and tile normals disagree on {mat['name']}")
    if leaves or len(grain) != 1 or len(litter) != 1 or litter == grain:
        raise ValueError("Expected shared canopy grain and its separately exposed litter variant")
    for mesh in meshes:
        for part in mesh["primitives"]:
            mat = document["materials"][part["material"]]
            if mat["name"] == "dried palm PBR" and "TEXCOORD_1" not in part["attributes"]:
                raise ValueError(f"Lost straw visibility on {mesh['name']}")
            texture = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture", {})
            if texture.get("index") in grain | litter and not {"COLOR_0", "TEXCOORD_0"} <= part["attributes"].keys():
                raise ValueError(f"Lost blade tint or grain coordinates on {mesh['name']}")
    # These objects can be lifted independently. Packing must preserve both
    # the local origins and the material shared by each family.
    for family in (
        ("basket_path", "basket_shelter", "basket_net", "basket_creek", "stool"),
        ("painter_long", "painter_efiong"),
        ("trunk", "loose_log", "log"),
    ):
        props = [nodes[name] for name in family]
        if len({n["mesh"] for n in props}) != len(family) or any("translation" not in n for n in props):
            raise ValueError(f"Lost an independent mesh or pivot in {family}")
        materials = [p["material"] for n in props for p in meshes[n["mesh"]]["primitives"]]
        if len(materials) != len(family) or len(set(materials)) != 1:
            raise ValueError(f"Expected one shared material and one primitive per object in {family}")
    # Apply the actual glTF quaternion to a character's local +Z.
    for name, yaw in {"dad_carve": 17, "dad_kneel": 32, "seat_dad": 189, "seat_boy": 189, "path_home": 180}.items():
        node = nodes[name]
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        forward = (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y))
        angle = math.radians(yaw)
        if math.dist(forward, (math.sin(angle), 0, math.cos(angle))) > 1e-5:
            raise ValueError(f"Wrong character heading on {name}")
        height = node.get("extras", {}).get("seat_height_m")
        if name in ("dad_carve", "seat_boy", "seat_dad"):
            if height is None or not math.isclose(height, 0.41, abs_tol=1e-6):
                raise ValueError(f"Missing seat height on {name}")
        elif height is not None:
            raise ValueError(f"Unexpected seat height on {name}")


def inspect(path):
    eyes = {"wide": handover.gltf(handover.EYE), "waterline": handover.gltf(handover.EDGE_EYE)}
    # Count every placement before culling, including the removable Home approach.
    # Terms 09 had 1,928,239 triangles and 1,272 single-primitive placements.
    # The return bank now carries the first two solid rows of hill trees.
    # Terms 13 lets the twelve trees along the walk spend up to 1.6 times their old triangles near the eye.
    audit.inspect(
        path,
        "landing",
        80,
        eyes,
        check_nodes,
        extension_limit=462_000,
        limits={0: 1_928_239 * 11 // 10},
        near_limit_l0=1_376_000,
        original_ground=(192_831, 66_370, 23_380, 12_076),
        view_counts=turn.audit,
    )


if __name__ == "__main__":
    for name in sys.argv[1:]:
        inspect(Path(name))
