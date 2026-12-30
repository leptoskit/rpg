"""Pack and seal the shore things. See SHORE.md."""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import crossing
import gpu_textures
import kapok
import proof
import shore
from place import package, sources

NODES = {
    "stepping_stones": ["stepping_stones"],
    "white_fluff": ["white_fluff"],
    "seed_pod": ["seed_pod"],
    "split_pod": ["split_pod", "floss"],
    "burnt_stick": ["burnt_stick"],
    "tide_twig": ["tide_twig"],
    "planted_leaf": ["planted_leaf", "leaf_mud"],
}
NEAR, FAR = 6000, 600
MODE = {"schist": "MASK", "floss": "BLEND"}
TRANSMISSION = "KHR_materials_diffuse_transmission"
# Widest side of each map, on desktop and on the web.
WIDTHS = {
    "schist": {"colour": (2048, 1024), "normal": (2048, 512), "surface": (1024, 512)},
    "wood": {"colour": (1024, 512), "normal": (1024, 512), "surface": (512, 256)},
    "pod": {"colour": (1024, 512), "normal": (1024, 512), "surface": (512, 256)},
    "floss": {"colour": (1024, 512), "normal": (512, 256), "surface": (512, 256)},
}


def check_scans(landing):
    """The wood comes from two pinned scans in the finished Landing."""
    library = json.loads(sources.MANIFEST.read_text())["scans"]
    for name, channel in (("rough_wood", "_diff_"), ("tree_bark_03", "_disp_")):
        for entry in sources.reviewed(library[name]):
            file = Path(entry["url"])
            if channel in file.name:
                sources.check(landing / "scans" / file.stem / file.name, entry)


def pack(source, dest, encode):
    loose = dest.with_name("loose.glb")
    package.separate(source, loose, encode)
    package.compress(loose, dest, gpu_textures.read)
    loose.unlink()
    # gltfpack drops the light that comes through silk and leaf. Put it back.
    doc, data = gpu_textures.read(dest)
    for mat in doc["materials"]:
        if share := shore.THIN.get(mat["name"]):
            colour = mat["pbrMetallicRoughness"]["baseColorTexture"].copy()
            mat.setdefault("extensions", {})[TRANSMISSION] = {
                "diffuseTransmissionFactor": share,
                "diffuseTransmissionColorTexture": colour,
            }
            doc["extensionsUsed"] = sorted({*doc["extensionsUsed"], TRANSMISSION})
    gpu_textures.write(dest, doc, data)
    return doc


def check(doc, dest, asset, level):
    """What was packed is what was built, and it stays inside its limits."""
    solid = [n for n in doc["nodes"] if "mesh" in n]
    names = [n["name"] for n in solid]
    # From far off, hairs and clods are too small to draw.
    expected = NODES[asset][: 1 if level == 2 else None]
    if sorted(names) != sorted(expected):
        raise ValueError(f"{dest.name}: nodes {names}")
    for mat in doc["materials"]:
        if mat.get("alphaMode", "OPAQUE") != MODE.get(mat["name"], "OPAQUE"):
            raise ValueError(f"{dest.name}: {mat['name']} is {mat.get('alphaMode')}")
        if (mat["name"] in shore.THIN) != (TRANSMISSION in mat.get("extensions", {})):
            raise ValueError(f"{dest.name}: light through {mat['name']}")
    for image in doc["images"]:
        if not (dest.parent / image["uri"]).is_file():
            raise ValueError(f"Missing {image['uri']}")
    parts = [p for m in doc["meshes"] for p in m["primitives"]]
    keys = [m.get("extras", {}).get("targetNames", []) for m in doc["meshes"]]
    if keys != [["Worn"] if asset == "burnt_stick" else [] for _ in keys]:
        raise ValueError(f"{dest.name}: keys {keys}")
    if any(any(m.get("weights", [])) for m in doc["meshes"]):
        raise ValueError(f"{dest.name}: starts with a key pressed")
    count = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in parts)
    if count > (FAR if level == 2 else NEAR) or len(parts) != len(expected):
        raise ValueError(f"{dest.name}: {count} triangles, {len(parts)} draws")
    return {"file": dest.name, "triangles": count, "draws": len(parts)}


def bounds(doc):
    boxes = [doc["accessors"][p["attributes"]["POSITION"]] for m in doc["meshes"] for p in m["primitives"]]
    low = np.min([b["min"] for b in boxes], axis=0)
    high = np.max([b["max"] for b in boxes], axis=0)
    return [[round(float(v), 4) for v in side] for side in (low, high)]


def describe(models, boxes):
    return {
        "space": "glTF metres, +Y up. Facing -Z is north.",
        "models": models,
        "detail": {
            "rule": "size / (2 * distance * tan(fov / 2)), against the share of the picture's height",
            "screen": shore.SCREEN,
            "size": {name: shore.STONE if name == "stepping_stones" else shore.SMALL for name in NODES},
            "max_level": 2,
        },
        "bounds": boxes,
        "stepping_stones": {
            "node": "stepping_stones",
            "pivot": "The middle of the first stone, at still water. The others follow towards -Z.",
            "stones": [
                {"at": [x, -y], "half_width": w, "half_length": d, "top": h, "turn_rad": yaw}
                for x, y, w, d, h, yaw in crossing.STEPS
            ],
            "wet": {
                state: {"base_colour": colour, "roughness": rough} for state, (colour, rough) in crossing.WATER.items()
            },
        },
        "seed_pod": {"node": "seed_pod", "pivot": "Middle of the pod. It rolls about X.", "hull": kapok.hull()},
        "split_pod": {
            "nodes": NODES["split_pod"],
            "pivot": "The hinge, between the halves. Both lie open side up.",
            "order": "Draw `floss` after everything solid. It is blended, and writes no depth.",
        },
        "white_fluff": {"node": "white_fluff", "pivot": "Where the pod split. The trail leads away to +X and -Z."},
        "burnt_stick": {
            "node": "burnt_stick",
            "pivot": "Middle of the stick. The burnt end points to +X.",
            "key": "Worn",
            "states": {"fresh": 0, "worn": 1},
        },
        "tide_twig": {"node": "tide_twig", "pivot": "Where it enters the mud."},
        "planted_leaf": {"nodes": NODES["planted_leaf"], "pivot": "Where the stalk enters the mud."},
    }


def build(maps, disp, out, web):
    out.mkdir()
    widths = {f"{name}_{kind}.ktx2": wide[web] for name, kinds in WIDTHS.items() for kind, wide in kinds.items()}
    models, boxes = {}, {}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        encode = package.encoder(tmp, widths=widths)
        for asset in NODES:
            models[asset] = []
            for level in range(3):
                bpy.ops.wm.read_factory_settings(use_empty=True)
                shore.make(maps, asset, level, disp)
                source = Path(tmp) / f"{asset}_lod{level}.glb"
                proof.export(source, shore.THIN)
                if level == 0:
                    boxes[asset] = bounds(gpu_textures.read(source)[0])
                dest = out / source.name
                models[asset].append(check(pack(source, dest, encode), dest, asset, level))
                print(dest.name, models[asset][-1], flush=True)
    (out / "shore_things.json").write_text(json.dumps(describe(models, boxes), indent=2) + "\n")
    print(out.name, sum(f.stat().st_size for f in out.iterdir()), "bytes", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path, help="a new folder")
    p.add_argument("--seal", action="store_true", help="write the checksums. Nothing changes after that.")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art, base = args.art.resolve(), args.out.resolve()
    if args.seal and (base / "desktop").is_dir():
        if (base / "locked.sha256").exists():
            raise FileExistsError("The pack is sealed already")
        files = [f for name in ("desktop", "web") for f in sorted((base / name).iterdir())]
        sources.seal(base, files, shared=False, web=False)
        return
    landing = art / shore.LANDING
    check_scans(landing)
    maps = base / "maps"
    maps.mkdir(parents=True)
    disp = shore.maps(maps, landing, art / "quest-things/shore")
    for web in (False, True):
        build(maps, disp, base / ("web" if web else "desktop"), web)


if __name__ == "__main__":
    main()
