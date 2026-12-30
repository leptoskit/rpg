"""Build the two quest handoffs with Blender. See art/readme.md."""

import argparse
import json
import sys
import tempfile
import tomllib
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import boat
import buttress
import forest
import gpu_textures
import grips
import meal
import pigment
import plates
import proof
import seal
import sprig
from place import package, sources

FISH_AT = (-0.044, 0, -0.0055)


def check_scans(landing):
    """Read only the two pinned scan sets from the completed Landing."""
    manifest = json.loads(sources.MANIFEST.read_text())
    for record in (manifest["bank"]["mud_forest"], manifest["scans"]["tree_bark_03"]):
        for entry in sources.reviewed(record):
            name = Path(entry["url"])
            if "_diff_" in name.name or "_disp_" in name.name:
                sources.check(landing / "scans" / name.stem / name.name, entry)


def keys(obj, states):
    obj.shape_key_add(name="Rest")
    for name, shape in states.items():
        key = obj.shape_key_add(name=name, from_mix=False)
        if len(key.data) != len(shape.v):
            raise ValueError(f"Inconsistent topology for {name}")
        key.data.foreach_set("co", np.asarray(shape.v, dtype="f").ravel())


def plant(mat, lod, sites):
    def shape(fold):
        return sprig.rosette(lod, fold, not sites)

    obj = shape(0).make("shy_leaf", mat)
    keys(obj, {"Cup": shape(0.5), "Close": shape(1)})
    for i, (x, y) in enumerate(sites):
        item = obj if i == 0 else obj.copy()
        if i:
            bpy.context.scene.collection.objects.link(item)
        item.name = f"leaf_{i + 1:02d}"
        item.location = (x - sites[0][0], y - sites[0][1], 0)
        item.rotation_euler.z = i * 1.87


def parcel(mat, lod, maps):
    obj = meal.wrapper(lod, 0).make("parcel", mat)
    keys(obj, {"Slack": meal.wrapper(lod, 0, loose=True), "Lift": meal.wrapper(lod, 0.5), "Open": meal.wrapper(lod, 1)})
    fish = meal.fish(lod).make("fish", pigment.material(maps, "fish"))
    fish.location = FISH_AT
    keys(fish, {"Broken": meal.fish(lod, broken=True), "Last": meal.fish(lod, last=True)})


LIMITS = {"leaf_patch": 6000, "shy_leaf": 6000, "parcel": 12000, "hollow_root": 20000, "fallen_leaf": 1000}
KEYS = {
    "leaf_patch": ["Cup", "Close"],
    "shy_leaf": ["Cup", "Close"],
    "parcel": ["Slack", "Lift", "Open"],
    "fish": ["Broken", "Last"],
    "hollow_root": ["Scraped"],
    "fallen_leaf": ["Bitten"],
}


def package_model(source, dest, encode, asset):
    loose = dest.parent / "loose.glb"
    package.separate(source, loose, encode)
    package.compress(loose, dest, gpu_textures.read)
    doc, data = gpu_textures.read(dest)
    if asset in ("leaf_patch", "shy_leaf", "fallen_leaf"):
        original, _ = gpu_textures.read(loose)
        ext = "KHR_materials_diffuse_transmission"
        mat = doc["materials"][0]
        trans = original["materials"][0]["extensions"][ext]
        trans["diffuseTransmissionColorTexture"] = mat["pbrMetallicRoughness"]["baseColorTexture"].copy()
        mat.setdefault("extensions", {})[ext] = trans
        doc["extensionsUsed"] = sorted({*doc["extensionsUsed"], ext})
        gpu_textures.write(dest, doc, data)
        if asset != "fallen_leaf":
            forest.fold_clip(dest)
    loose.unlink()
    names = {n["name"] for n in doc["nodes"] if "mesh" in n}
    expected = {"parcel", "fish"} if asset == "parcel" else {asset}
    if asset == "leaf_patch":
        expected = {f"leaf_{i:02d}" for i in range(1, 7)}
    if names != expected:
        raise ValueError(f"Unexpected nodes in {dest.name}: {names}")
    if asset == "hollow_root" and doc["materials"][0].get("alphaMode") != "MASK":
        raise ValueError("Lost the cutouts for moss and torn bark")
    for n in doc["nodes"]:
        if "mesh" in n:
            name = "fish" if n["name"] == "fish" else asset
            mesh = doc["meshes"][n["mesh"]]
            if mesh.get("extras", {}).get("targetNames") != KEYS[name]:
                raise ValueError(f"Lost morphs on {name}")
    for image in doc["images"]:
        if not (dest.parent / image["uri"]).is_file():
            raise ValueError(f"Missing {image['uri']}")
    parts = [p for m in doc["meshes"] for p in m["primitives"]]
    count = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in parts)
    if count > LIMITS[asset] or len(parts) != (2 if asset == "parcel" else 1):
        raise ValueError(
            f"{dest.name}: {count} triangles, {len(parts)} draws, targets {[len(p.get('targets', [])) for p in parts]}"
        )
    print(dest.name, count, len(parts), flush=True)
    return {"file": dest.name, "triangles": count, "primitives": len(parts)}


def grip_table(art):
    handoffs = {}
    contacts = {
        key: grips.underside(key, batch)
        for key, batch in [
            ("fallen_leaf", boat.leaf(0)),
            ("shy", sprig.rosette(0, 0, True)),
            ("parcel", meal.wrapper(0, 0)),
            ("fish", meal.fish(0, last=True)),
        ]
    }
    for who, assets in {
        "boy": ["shy", "parcel", "fish", "fallen_leaf"],
        "mum": ["parcel"],
        "dad": ["parcel", "fish"],
    }.items():
        hand = grips.read(art, who)
        spec = {"model": grips.HANDS[who], "sha256": hand[5]}
        for asset in assets:
            pair = who != "dad" and asset != "fish"
            key = "shy_leaf" if asset == "shy" else asset
            spec[key] = [grips.fit(hand, asset, side, contacts[asset], pair=pair) for side in ("lr" if pair else "r")]
        handoffs[who] = spec
    return handoffs


def models(art, landing, out, maps, web):
    village = tomllib.loads((HERE.parents[2] / "content/places/village.toml").read_text())
    sites = next(p["leaves"] for p in village["patch"] if p["id"] == "leaf_patch")
    if len(sites) != 6:
        raise ValueError("Review the six pickup slots")
    out.mkdir()
    levels = {}
    widths = {
        f"{name}_{kind}.ktx2": width
        for name in ("shy", "meal", "bark", "fish")
        for kind, width in [
            ("colour", 512 if web else 1024),
            ("normal", 256 if web else 512),
            ("surface", 256 if web else 512),
        ]
    }
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        encode = package.encoder(tmp, widths=widths)
        for asset in LIMITS:
            levels[asset] = []
            for level in range(2 if asset == "fallen_leaf" else 3):
                bpy.ops.wm.read_factory_settings(use_empty=True)
                mat = pigment.material(maps, {"hollow_root": "bark", "parcel": "meal"}.get(asset, "shy"))
                if asset == "hollow_root":
                    obj = buttress.tree(level).make(asset, mat)
                    keys(obj, {"Scraped": buttress.tree(level, True)})
                elif asset == "fallen_leaf":
                    obj = boat.leaf(level).make(asset, mat)
                    keys(obj, {"Bitten": boat.leaf(level, True)})
                elif asset != "parcel":
                    plant(mat, level, sites if asset == "leaf_patch" else [])
                else:
                    parcel(mat, level, maps)
                source = Path(tmp) / f"{asset}_lod{level}.glb"
                proof.export(source)
                levels[asset].append(package_model(source, out / source.name, encode, asset))
    meta = {
        "space": "glTF metres, +Y up. Multiply joint world by the recorded local grip. Solve the second wrist to the same item world.",
        "models": levels,
        "hollow_root": {
            "node": "hollow_root",
            "east_north": buttress.AT.tolist(),
            "landing_height": buttress.path(landing),
            "yaw_from_east_rad": float(buttress.HEADING),
            "climb_height": 1.10,
            "facing": "Local +Z faces the path. Balance along X.",
            "states": {"mossy": 0, "scraped": 1},
            "key": "Scraped",
            "toe_scrape_m": 0.20,
        },
        "fallen_leaf": {
            "node": "fallen_leaf",
            "key": "Bitten",
            "states": {"whole": 0, "half": 1},
            "float": "Place pivot at water level. Follow the scenario points and ripple. Hide after eaten.",
            "goat": {
                "joint": "leaf",
                "parent": "jaw",
                "translation": [0, 0, 0],
                "rotation_xyzw": [0, 0, 0, 1],
                "bind_position": list(boat.socket(art).translation),
            },
        },
        "substitutions": "Nkoyo and Etebom need their own wrist solves when their rigs ship.",
        "grips": grip_table(art),
        "leaf_patch": {
            "origin_east_north": sites[0],
            "sites_east_north": sites,
            "nodes": [f"leaf_{i + 1:02d}" for i in range(6)],
            "ground": "Sample soil height per node. Hide only the lifted node.",
            "clip": "Shy",
            "close_s": 0.34,
            "reopen_s": 6,
            "stagger_s": 0.064,
            "duration_open_s": 0.78,
        },
        "shy_leaf": {
            "node": "shy_leaf",
            "clip": "Shy",
            "pivot": "soil line",
            "states": ["open", "cup", "closed", "reopening", "planted"],
            "lift": "Swap at the soil line. Hold the clod in both palms. Bury the clod at etebom_step.",
        },
        "parcel": {
            "nodes": ["parcel", "fish"],
            "wrapper_keys": ["Slack", "Lift", "Open"],
            "unfold": "Move through consecutive keys, crossfading adjacent weights. Keep Open at one for stained and empty.",
            "fish_in_pieces": "At four seconds running, set Broken on fish while covered.",
            "missed_fish": "Reduce Broken to zero as Last rises to one. Attach fish alone by its node origin. Hide after the handoff ends.",
            "empty": "Show only parcel with Open at one.",
        },
    }
    (out / "quest_things.json").write_text(json.dumps(meta, indent=2) + "\n")
    size = sum(f.stat().st_size for f in out.iterdir())
    if size > (4000000 if web else 12000000):
        raise ValueError(f"{out.name} exceeds budget at {size} bytes")
    print(out.name, size, "bytes", flush=True)


def extra_views(art, landing, base, bench, width, samples):
    from place import camera

    for tag in ["root", "scrape", "boat", "goat", "clod", "last"]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        out = base / (tag + "_free")
        out.mkdir()
        afternoon = tag in ("boat", "goat", "clod")
        if tag in ("root", "scrape"):
            buttress.tree(0, tag == "scrape").make("hollow_root", pigment.material(base, "bark"))
            buttress.path(landing, proof.support(landing, True, None))
            mid = buttress.arch(np.array(0.0), np.array(2.46))
            view = ((0.97, -2.91, 1.71), (-0.18, 0, 0.795), 33)
            if tag == "scrape":
                view = (mid + 0.30 * grips.unit(np.array([0.19, -0.83, 0.51])), mid, 53)
        elif tag in ("boat", "goat"):
            leaf = boat.leaf(0, tag == "goat").make("fallen_leaf", pigment.material(base, "shy"))
            if tag == "goat":
                view = ((0.681, -0.25, 0.483), boat.at_lips(art, leaf), 38)
            else:
                proof.support(landing, True, -0.001)
                view = ((-0.116, -0.203, 0.184), (0, 0, 0.008), 25)
        elif tag == "clod":
            sprig.rosette(0, 0, True).make("shy_leaf", pigment.material(base, "shy"))
            proof.support(landing, True, -0.049)
            view = ((-0.165, -0.222, 0.084), (0, 0, -0.022), 19)
        else:
            meal.wrapper(0, 1).make("parcel", pigment.material(base, "meal"))
            meal.fish(0, last=True).make("fish", pigment.material(base, "fish")).location = (0, 0, FISH_AT[2])
            proof.support(landing, False, -0.021)
            view = ((-0.103, -0.195, 0.198), (0, 0, -0.005), 15.2)
        proof.export(out / "proof.glb")
        if afternoon:
            proof.tint_leaves(bpy.data.materials["shy"])
        s, eye, aim, fov = proof.setup(out, landing, afternoon, False, False, view, backlit=tag == "last")
        camera.shoot(s, out / "cycles_detail.png", width, samples, eye, aim, fov)
        plates.capture(out, bench, width)


def review(art, landing, base, bench):
    for name, who in [
        ("shy", None),
        ("shy", "boy"),
        ("meal", None),
        ("meal", "boy"),
        ("open", None),
        ("meal", "mum"),
        ("meal", "dad"),
    ]:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        out = base / (name + "_" + (who or "free"))
        out.mkdir()
        plant_model = name == "shy"
        mat = pigment.material(base, "shy" if plant_model else "meal")
        batch = sprig.rosette(0, 0, True) if plant_model else meal.wrapper(0, int(name == "open"))
        batch.make("shy_leaf" if plant_model else "parcel", mat)
        if not plant_model:
            meal.fish(0).make("fish", pigment.material(base, "fish")).location = FISH_AT
        contact = grips.underside("shy" if plant_model else "parcel", batch)
        proof.render(out, art, landing, plant_model, who, 960, 9, contact, name == "open")
        plates.capture(out, bench, 960)
    extra_views(art, landing, base, bench, 1120, 12)
    plates.distance_sheet(base, art / "targets/target_quest_things.png", bench)
    plates.sheets(base, art / "targets/target_quest_things.png")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    landing = art / "landing-real/terms-10"
    check_scans(landing)
    base = args.out.resolve()
    base.mkdir(parents=True)
    pigment.bark(base, landing)
    pigment.plant(base, landing)
    pigment.meal(base)
    pigment.fillet(base)
    for web in (False, True):
        models(art, landing, base / ("web" if web else "desktop"), base, web)
    if args.bench:
        review(art, landing, base, args.bench.resolve())
    seal.publish(art, base)


if __name__ == "__main__":
    main()
