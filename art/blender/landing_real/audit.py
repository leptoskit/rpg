"""Check the shipped mesh payload, including instance counts and ground channels."""

import json
import math
import struct
import sys
from collections import Counter
from pathlib import Path

import handover

ENGINE_FILE_LIMIT = 128 * 1024 * 1024


def inspect(path):
    with path.open("rb") as f:
        magic, version, size, length, kind = struct.unpack("<4sIIII", f.read(20))
        if (magic, version, size, kind) != (b"glTF", 2, path.stat().st_size, 0x4E4F534A):
            raise ValueError(f"Bad GLB header: {path}")
        if size > ENGINE_FILE_LIMIT:
            print(
                f"Warning: {path.name} ({size:,} bytes) exceeds the engine's 128 MiB file limit. "
                "Keep it for Blender checks and build with --shared for the engine.",
                file=sys.stderr,
            )
        document = json.loads(f.read(length))
    nodes = {n["name"]: n for n in document["nodes"]}
    if handover.SPECULAR_EXTENSION not in document.get("extensionsUsed", []):
        raise ValueError("Missing specular material extension")
    for mat in document["materials"]:
        extension = mat.get("extensions", {}).get(handover.SPECULAR_EXTENSION, {})
        if not math.isclose(extension.get("specularFactor", 1), handover.specular_factor(mat), abs_tol=1e-6):
            raise ValueError(f"Wrong specular strength on {mat['name']}")
    meshes = document["meshes"]
    counts = Counter(n["mesh"] for n in nodes.values() if "mesh" in n)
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
    tiles = [meshes[n["mesh"]] for name, n in nodes.items() if name.startswith("landing_ground")]
    if len(tiles) != 80:
        raise ValueError("Expected 80 ground tiles")
    level = int(path.stem[-1])
    tile_limit = 51200 // 4**level
    for ground in tiles:
        for primitive in ground["primitives"]:
            attrs = primitive["attributes"]
            if not {"TEXCOORD_0", "TEXCOORD_1", "TANGENT"} <= attrs.keys() or "COLOR_1" in attrs:
                raise ValueError(f"Incorrect tile attributes {attrs}")
            mat = document["materials"][primitive["material"]]
            if mat["normalTexture"].get("texCoord") != 1 or mat["extras"]["ground"]["mask"] != "landing_mask.ktx2":
                raise ValueError("Missing tile normal or surface mask")
            if any(mat["extras"]["ground"].get(k) != v for k, v in handover.GROUND_RESPONSE.items()):
                raise ValueError(f"Wrong dry or wet terms on {mat['name']}")
            if sum(document["accessors"][p["indices"]]["count"] // 3 for p in ground["primitives"]) > tile_limit:
                raise ValueError(f"Tile exceeds {tile_limit:,} triangles at level {level}")

    def triangles(m):
        return sum(document["accessors"][p["indices"]]["count"] // 3 for p in m["primitives"])

    numbers = {m["name"]: {"instances": counts[i], "triangles": triangles(m)} for i, m in enumerate(meshes)}
    palm = {k: v for k, v in numbers.items() if k.startswith("leaflets_")}
    if len(palm) > 24 or sum(m["instances"] for m in palm.values()) < 300:
        raise ValueError("Lost palm instancing")
    bank = sum(map(triangles, tiles))
    if bank > 250000:
        raise ValueError(f"Bank has {bank} triangles")
    # Include every placement, even behind the camera. The distant shelf is
    # authored in world space, the linked trees have local origins at the roots.
    views = {}
    for name, eye in (("wide", handover.EYE), ("waterline", handover.EDGE_EYE)):
        near = far = 0
        for node in nodes.values():
            if "mesh" not in node:
                continue
            m = meshes[node["mesh"]]
            distance = math.dist(handover.gltf(eye), node.get("translation", [0, 0, 0]))
            if distance > 60 or m["name"] == "far mud bank":
                far += triangles(m)
            else:
                near += triangles(m)
        views[name] = {"near": near, "far": far}
        scale = 1 if level == 0 else 2
        if near * scale > 1200000 or far * scale > 600000 or bank * scale > 250000:
            raise ValueError(f"Over budget at {name}: {near} near, {far} far, {bank} ground")
    report = {
        "file": path.name,
        "views": views,
        "max_tile_triangles": max(map(triangles, tiles)),
        "ground_triangles": bank,
        "ground_tiles": len(tiles),
        "bytes": size,
        "meshes": len(meshes),
        "nodes": len(nodes),
        "primitives": sum(len(m["primitives"]) for m in meshes),
        "textures": len(document["textures"]),
        "images": len(document["images"]),
        "materials": len(document["materials"]),
        "stored_triangles": sum(map(triangles, meshes)),
        "placed_triangles": sum(triangles(meshes[k]) * v for k, v in counts.items()),
        "bundles": len(palm),
        "bundle_instances": sum(v["instances"] for v in palm.values()),
        "roof_triangles": sum(
            v["instances"] * v["triangles"]
            for k, v in numbers.items()
            if k.startswith(("leaflets_", "palm verge", "palm undersides"))
        ),
    }
    path.with_suffix(".json").write_text(json.dumps({**report, "parts": numbers}, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    for name in sys.argv[1:]:
        inspect(Path(name))
