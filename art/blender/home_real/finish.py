"""Measure the four game levels, build the web set and seal a checked folder."""

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path

from compression import zstd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1])]
import gpu_textures
import release
from place import footprint, sources, web


def seam(out, path):
    doc, data = gpu_textures.read(path)
    join = json.loads((out / "home_join.json").read_text())
    placement = json.loads((out / "placement.json").read_text())
    ox, oy = placement["origin_xy"]
    height = placement["height_above_landing_m"]

    def vectors(index):
        a = doc["accessors"][index]
        view = doc["bufferViews"][a["bufferView"]]
        if a["type"] != "VEC3" or a["componentType"] != 5126:
            raise ValueError(f"Unexpected attribute in {path}")
        start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        for i in range(a["count"]):
            yield struct.unpack_from("<3f", data, start + i * view.get("byteStride", 12))

    found = set()
    east = json.loads((out / "rim.json").read_text())["east"]
    rims = {104: {}, 130: {}}
    distance = normal = 0
    for node in doc["nodes"]:
        if not (node["name"].startswith("home_ground_") or node["name"] == "verge"):
            continue
        tx, ty, tz = node.get("translation", [0] * 3)
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            attrs = prim["attributes"]
            for (x, y, z), n in zip(vectors(attrs["POSITION"]), vectors(attrs["NORMAL"]), strict=True):
                xyz = (x + tx + ox, oy - z - tz, y + ty + height)
                # The upper edge of the south bank and the north verge
                # both have to meet the Landing along the full 22 metres.
                end = round(xyz[1])
                if end in rims and abs(xyz[1] - end) < 1e-4:
                    column = round(xyz[0], 5)
                    rims[end][column] = max(rims[end].get(column, -math.inf), xyz[2])
                if abs(xyz[0] - placement["seam_x"]) > 1e-4:
                    continue
                index = round((xyz[1] - 104) * 2)
                found.add(index)
                distance = max(distance, math.dist(xyz, join["vertices"][index]))
                normal = max(normal, math.dist((n[0], -n[2], n[1]), join["normals"][index]))
    for side, corner in zip(rims.values(), (0, -1), strict=True):
        if not side or min(side) != 62 or max(side) != 84 or len(side) < 10:
            raise ValueError(f"Incomplete yard edge in {path}")
        start = join["vertices"][corner][2]
        rise = east[corner] + height - start
        distance = max(distance, *(abs(z - start - rise * (x - 62) / 22) for x, z in side.items()))
    print(f"{path.name}: {len(found)} seam samples, max delta {distance:.8f} m, normal {normal:.6f}")
    if found != set(range(53)) or distance > 1e-5 or normal > 0.00025:
        raise ValueError("Broken Landing seam")


def check(folder, ref=None):
    for level in range(4):
        path = folder / f"home_lod{level}.glb"
        pivots = release.inspect(path)
        if ref is None:
            ref = pivots
        if pivots.keys() != ref.keys() or any(math.dist(p, ref[k]) > 0.0001 for k, p in pivots.items()):
            raise ValueError(f"Prop origin changed in {path}")
        if (folder / "home_join.json").exists():
            seam(folder, path)
    print(folder.name, len(ref), "matching prop pivots")
    return ref


def report(folder, level, limit):
    layout = json.loads((folder / "placement.json").read_text())
    sizes = json.loads((folder / "sizes.json").read_text())
    if layout["default_state"] != "dry" or set(layout["wall_materials"]) != {
        "dry",
        "wet",
        "pressed",
        "printed",
        "two_prints",
    }:
        raise ValueError("Missing wall states")
    extras = {"placement.json"}
    seen = set()
    for state, maps in layout["wall_materials"].items():
        if set(maps) != {"color", "normal", "orm"}:
            raise ValueError(f"Incomplete {state}")
        for uri in maps.values():
            footprint.texture_bytes(folder / uri)
            if uri not in sizes["resources"]:
                if state == "dry":
                    raise ValueError("Default wall image not bound")
                extras.add(uri)
        colour = hashlib.sha256((folder / maps["color"]).read_bytes()).digest()
        if colour in seen:
            raise ValueError(f"Duplicate state {state}")
        seen.add(colour)
    additions = 0
    for file in sorted(extras):
        raw = (folder / file).read_bytes()
        wire = zstd.compress(raw, level=10)
        if zstd.decompress(wire) != raw:
            raise ValueError(file)
        additions += len(wire)
    summary = {
        "level": level,
        "extra_files": sorted(extras),
        "extra_zstd": additions,
        "with_all_states_zstd": [row["zstd"] + additions for row in sizes["levels"]],
    }
    print(folder.name, summary["with_all_states_zstd"], "bytes with all states")
    if summary["with_all_states_zstd"][level] > limit:
        raise ValueError(f"{folder.name} exceeds {limit} bytes")
    (folder / "transfer.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    seal = parser.add_mutually_exclusive_group()
    seal.add_argument("--seal", action="store_true")
    seal.add_argument("--seal-models", action="store_true", help="Lock the game files alone after a walk review")
    args = parser.parse_args()
    out = args.out
    ref = check(out)
    check(out / "shared", ref)
    doc, _ = gpu_textures.read(out / "shared/home_lod0.glb")
    count = len({i["uri"] for i in doc["images"]})
    footprint.measure(out / "shared", "home", count)
    # Keep the same fingertip relief in both sets. Only the four touched
    # states have 2048 normal samples across the patch.
    layout = json.loads((out / "placement.json").read_text())
    normals = [maps["normal"] for state, maps in layout["wall_materials"].items() if state != "dry"]
    web.build(out, "home", count, full_size=normals)
    check(out / "web", ref)
    report(out / "shared", 0, 95_000_000)
    report(out / "web", 1, 35_000_000)
    for path in out.rglob("*"):
        if path.is_file() and path.stat().st_size >= 128_000_000:
            raise ValueError(f"{path.name} too large")
    if args.seal or args.seal_models:
        files = [out / f"home_lod{i}.{ext}" for i in range(4) for ext in ("glb", "tints.json")]
        files.extend(
            out / name
            for name in (
                "look.json",
                "ground.json",
                "placement.json",
                "home_join.json",
                "rim.json",
                "cycles_sky.exr",
                "roof_edge.glb",
                "roof_edge.json",
            )
        )
        if args.seal_models:
            if (out / "approach").exists() or any(out.rglob("track.glb")):
                raise ValueError("Leave the neighbouring track in the review folder")
            for folder in (out, out / "shared", out / "web"):
                if json.loads((folder / "look.json").read_text()).get("figures"):
                    raise ValueError("Review figures in the Home package")
            return sources.seal(out, files, True, True)
        for view in ("arrive", "wall"):
            files.extend(out / f"{prefix}{view}.png" for prefix in ("target_home_", "cycles_", "engine_"))
            files.append(out / f"engine_{view}_sheet.png")
        files.append(out / "engine_home.jpg")
        files.append(out / "engine_arrive_dry.png")
        files.extend(out / f"engine_wall_{state}.png" for state in layout["wall_materials"])
        sources.seal(out, files, True, True)


if __name__ == "__main__":
    main()
