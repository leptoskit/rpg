"""Check the shipped mesh payload, including instance counts and ground channels."""

import json
import math
import struct
import sys
from collections import Counter

from . import surface

ENGINE_FILE_LIMIT = 128 * 1024 * 1024


def inspect(
    path,
    place,
    tile_count,
    eyes,
    check_nodes,
    *,
    limits=None,
    extension_limit=0,
    near_limit_l0=1_200_000,
    original_ground=None,
    view_counts=None,
):
    with path.open("rb") as f:
        magic, version, size, length, kind = struct.unpack("<4sIIII", f.read(20))
        if (magic, version, size, kind) != (b"glTF", 2, path.stat().st_size, 0x4E4F534A):
            raise ValueError(f"Bad GLB header: {path}")
        if size > ENGINE_FILE_LIMIT:
            if place != "landing":
                raise ValueError(f"{path.name} exceeds 128 MiB")
            print(
                f"Warning: {path.name} ({size:,} bytes) exceeds the engine's 128 MiB file limit. "
                "Keep it for Blender checks and build with --shared for the engine.",
                file=sys.stderr,
            )
        document = json.loads(f.read(length))
    nodes = {n["name"]: n for n in document["nodes"]}
    if surface.SPECULAR_EXTENSION not in document.get("extensionsUsed", []):
        raise ValueError("Missing specular material extension")
    for mat in document["materials"]:
        name = mat["name"].removesuffix(" PBR")
        if name in surface.LEAVES:
            leaf = mat.get("extensions", {}).get(surface.DIFFUSE_TRANSMISSION, {})
            pigment = mat.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            if not math.isclose(leaf.get("diffuseTransmissionFactor", 0), surface.TRANSLUCENCY[name], abs_tol=1e-6) or (
                leaf.get("diffuseTransmissionColorTexture") != pigment
            ):
                raise ValueError(f"Wrong leaf transmission on {name}")
        extension = mat.get("extensions", {}).get(surface.SPECULAR_EXTENSION, {})
        if not math.isclose(extension.get("specularFactor", 1), surface.specular_factor(mat), abs_tol=1e-6):
            raise ValueError(f"Wrong specular strength on {mat['name']}")
    meshes = document["meshes"]
    counts = Counter(n["mesh"] for n in nodes.values() if "mesh" in n)
    check_nodes(document, nodes, meshes)
    tiles = [meshes[n["mesh"]] for name, n in nodes.items() if name.startswith(f"{place}_ground")]
    if len(tiles) != tile_count:
        raise ValueError(f"Expected {tile_count} ground tiles")
    level = int(path.stem[-1])
    tile_limit = 51200 // 4**level
    for ground in tiles:
        for primitive in ground["primitives"]:
            attrs = primitive["attributes"]
            if not {"TEXCOORD_0", "TEXCOORD_1", "TANGENT"} <= attrs.keys() or "COLOR_1" in attrs:
                raise ValueError(f"Incorrect tile attributes {attrs}")
            mat = document["materials"][primitive["material"]]
            if mat["normalTexture"].get("texCoord") != 1 or mat["extras"]["ground"]["mask"] != f"{place}_mask.ktx2":
                raise ValueError("Missing tile normal or surface mask")
            if any(mat["extras"]["ground"].get(k) != v for k, v in surface.GROUND_RESPONSE.items()):
                raise ValueError(f"Wrong dry or wet terms on {mat['name']}")
            if sum(document["accessors"][p["indices"]]["count"] // 3 for p in ground["primitives"]) > tile_limit:
                raise ValueError(f"Tile exceeds {tile_limit:,} triangles at level {level}")

    def triangles(m):
        return sum(document["accessors"][p["indices"]]["count"] // 3 for p in m["primitives"])

    numbers = {m["name"]: {"instances": counts[i], "triangles": triangles(m)} for i, m in enumerate(meshes)}
    palm = {k: v for k, v in numbers.items() if k.startswith(("leaflets_", "split_palm_"))}
    if len(palm) > 24 or sum(m["instances"] for m in palm.values()) < 300:
        raise ValueError("Lost palm instancing")
    bank = sum(map(triangles, tiles))
    if bank > 250000:
        raise ValueError(f"Bank has {bank} triangles")
    # Include every placement, even behind the camera. The distant shelf is
    # authored in world space, the linked trees have local origins at the roots.
    extension = sum(
        triangles(meshes[n["mesh"]]) for n in nodes.values() if "mesh" in n and n.get("extras", {}).get("extension")
    )
    # The new prints are part of the same continuous mesh as the old bank.
    # Charge only the increase to the extension, and keep the total tile cap.
    extra_ground = max(0, bank - original_ground[level]) if original_ground else 0
    extension += extra_ground
    if extension > extension_limit:
        raise ValueError(f"Extension has {extension:,} triangles, limit {extension_limit:,}")
    views = {}
    for name, eye in eyes.items():
        near = far = added_far = 0
        added_near = extra_ground
        for node in nodes.values():
            if "mesh" not in node:
                continue
            m = meshes[node["mesh"]]
            distance = math.dist(eye, node.get("translation", [0, 0, 0]))
            added = node.get("extras", {}).get("extension", False)
            if distance > 60 or m["name"] == "far mud bank":
                far += triangles(m)
                if added:
                    added_far += triangles(m)
            else:
                near += triangles(m)
                if added:
                    added_near += triangles(m)
        views[name] = {"near": near, "far": far}
        scale = 1 if level == 0 else 2
        if extension_limit:
            views[name].update(extension_near=added_near, extension_far=added_far)
        max_near = near_limit_l0 if level == 0 else 1_200_000
        if (near - added_near) * scale > max_near or (far - added_far) * scale > 600000 or bank * scale > 250000:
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
        "normal_scales": surface.normal_scales(document),
        "stored_triangles": sum(map(triangles, meshes)),
        "placed_triangles": sum(triangles(meshes[k]) * v for k, v in counts.items()),
        "bundles": len(palm),
        "bundle_instances": sum(v["instances"] for v in palm.values()),
        "roof_triangles": sum(
            v["instances"] * v["triangles"]
            for k, v in numbers.items()
            if k.startswith(("leaflets_", "palm verge", "palm undersides", "split_palm_", "palm_underlay"))
        ),
    }
    if view_counts and level == 0:
        report["frustums"] = view_counts(document)
    if limits and level in limits and report["placed_triangles"] > limits[level]:
        raise ValueError(f"{path.name} exceeds {limits[level]:,} placed triangles")
    path.with_suffix(".json").write_text(json.dumps({**report, "parts": numbers}, indent=2) + "\n")
    print(json.dumps(report))
