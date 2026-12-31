"""Build the Spring and draw it in our engine.

    blender -b --factory-startup -t 4 --python-exit-code 1 -P art/blender/spring/build.py -- \
        --out <folder> --art <out/art> --bench <rpg-look> --bake --model --views target,arrive

`--art` is the folder that holds the other places' output. The Landing's ground layers, scans and leaves, the
Square's sky, the boy and the quest's own things are read from it, and nothing in it is changed. `--cards`
draws the two sheets of leaves again, `--bake` writes the mask and the tiles' normal maps, `--model` builds and
exports one level, and `--views` draws it. `--sheet` puts the views on one sheet beside the drawing.

The model's pictures are written into a folder beside it, `spring_lod<level>/`, and the model names them.
"""

import argparse
import json
import math
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import barks
import cards
import gpu_textures
import ground
import growth
import kit
import layout
import silk_cotton
import views
from place import bark, materials, sources
from place.export import export
from place.geometry import link

LANDING = "landing-real/terms-12"
# What the Spring borrows from the Landing as it stands: the three ground layers, the leaves and the bark.
BORROWED = [
    *(f"compacted_{kind}.png" for kind in ("diff", "disp", "nor_gl")),
    "dry_clay_arm.png",
    *(f"{layer}_{kind}.png" for layer in ground.LAYERS for kind in ("colour", "normal", "surface")),
    "leaves.png",
    "leaf_grain.png",
    "weathered_bark.png",
    "sources",
]
SCANS = ("red_dirt_mud_01", "brown_mud_02", "tree_bark_03", "japanese_zelkova_bark", "bark_willow_02")
MANIFEST = Path(__file__).resolve().parents[3] / "assets/spring-scans.json"


def prepare(out, art, fresh=False):
    """Link what is borrowed into the Spring's own folder, and fetch the scans that are only the Spring's."""
    for name in BORROWED:
        # The engine reads the layers beside the model, and follows no link out of the model's folder.
        layer = name.startswith(tuple(ground.LAYERS))
        if (out / name).is_symlink() and layer:
            (out / name).unlink()
        if (out / name).exists():
            continue
        source = (art / LANDING / name).resolve()
        if layer:
            shutil.copyfile(source, out / name)
        else:
            (out / name).symlink_to(source)
    (out / "scans").mkdir(exist_ok=True)
    for folder in sorted((art / LANDING / "scans").resolve().iterdir()):
        if folder.name.startswith(SCANS) and not (out / "scans" / folder.name).exists():
            (out / "scans" / folder.name).symlink_to(folder)
    for record in json.loads(MANIFEST.read_text())["scans"].values():
        for entry in sources.reviewed(record):
            name = Path(entry["url"]).name
            sources.fetch(out / "scans" / Path(name).stem / name, entry)
    if not (out / "mangrove_bark_diff.png").exists():
        # The silk-cotton wears the mangroves' grey bark with its lichen, cut into the limb code's strips.
        bark.flakes(out, lambda kind: materials.scan_path(out, materials.FLAKES, kind))
    barks.prepare(out)
    if fresh or not all((out / sheet).exists() for sheet in (cards.BOUGH_SHEET, cards.DEAD_SHEET)):
        cards.bake(out, kit.reset)
    if not (out / "cycles_sky.exr").exists():
        shutil.copyfile(art / "square-real/shared/cycles_sky.exr", out / "cycles_sky.exr")


def node(name, at, turn=0.0, floor=None):
    """An empty node where another model stands, turned `turn` radians to the left."""
    at = np.asarray(at, float)
    empty = link(name, None)
    empty.location = (*at[:2], float(ground.land(at)[0]) if floor is None else floor)
    empty.rotation_euler = (0, 0, turn)
    return empty


def things(art, stones):
    """Nodes for the quest's own models, and the list that stands each model on its node for a picture."""
    shore, quest = art / "quest-things/shore-01/desktop", art / "quest-things/quest-01/desktop"
    # The first stone's middle at still water. The others follow the way the pack's -Z points.
    node("stepping_stones", layout.STONES, -layout.STONES_TURN, layout.WATER)
    figures = [{"model": str(shore / "stepping_stones_lod0.glb"), "at": "stepping_stones"}]
    # The packs face north. This place's +Y is the way the path arrives.
    north = math.radians(layout.MAP.bearing)
    for i, at in enumerate(layout.MAP.leaves):
        node(f"leaf_{i + 1:02}", at, north + i * 2.4)
        figures.append({"model": str(quest / "shy_leaf_lod0.glb"), "at": f"leaf_{i + 1:02}"})
    node("fallen_leaf", layout.MAP.things["fallen_leaf"], north)
    figures.append({"model": str(quest / "fallen_leaf_lod0.glb"), "at": "fallen_leaf", "offset": [0, 0.004, 0]})
    for name, (at, toward) in layout.stands(stones).items():
        way = np.asarray(toward, float) - np.asarray(at, float)
        floor = layout.stone(2, stones)[2] if name == "stone" else None
        # People are exported to face Blender's -Y.
        node(f"stand_{name}", at, math.atan2(way[0], -way[1]), floor)
    return figures


def beside(path):
    """Move the model's pictures into a folder beside it, named after it.

    With five barks in it, level 0 alone is over the engine's 128 MiB for one file. The engine reads a picture
    the model names as readily as one inside it, so the pixels it draws are the same.
    """
    document, binary = gpu_textures.read(path)
    folder = path.with_suffix("")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    parts, moved = document["bufferViews"], set()
    for i, image in enumerate(document["images"]):
        index = image.pop("bufferView")
        view = parts[index]
        start = view.get("byteOffset", 0)
        kind = {"image/png": "png", "image/jpeg": "jpg"}[image["mimeType"]]
        file = folder / f"{i:02}_{image['name']}.{kind}"
        file.write_bytes(binary[start : start + view["byteLength"]])
        image["uri"] = quote(f"{folder.name}/{file.name}")
        moved.add(index)
    packed, kept = bytearray(), {}
    for i, view in enumerate(parts):
        if i in moved:
            continue
        kept[i] = len(kept)
        start = view.get("byteOffset", 0)
        packed.extend(bytes(-len(packed) % 4))
        view["byteOffset"] = len(packed)
        packed.extend(binary[start : start + view["byteLength"]])
    document["bufferViews"] = [parts[i] for i in kept]
    for accessor in document["accessors"]:
        accessor["bufferView"] = kept[accessor["bufferView"]]
    document["buffers"][0]["byteLength"] = len(packed)
    gpu_textures.write(path, document, bytes(packed))
    print("MODEL", path.name, path.stat().st_size, "with", len(moved), "pictures beside it", flush=True)


def model(out, art, level, stones):
    kit.reset()
    points, faces = ground.build(out, level)
    bark = barks.material("silk-cotton bark", out, barks.SILK)
    silk_cotton.build(ground.land, level, bark)
    growth.build(out, level, bark, points, faces)
    figures = things(art, stones)
    export(out, level, "spring", ground.GROUND, compact=True)
    beside(out / f"spring_lod{level}.glb")
    (out / "figures.json").write_text(json.dumps(figures, indent=2) + "\n")
    count = {o.name: len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"}
    print("TRIANGLES", count, sum(count.values()), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--art", type=Path, required=True)
    parser.add_argument("--bench", type=Path)
    parser.add_argument("--bake", action="store_true")
    parser.add_argument("--cards", action="store_true")
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--level", type=int, choices=range(4), default=0)
    parser.add_argument("--views", default="")
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--ev", type=float, default=0.5)
    parser.add_argument("--sheet", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out, art = args.out.resolve(), args.art.resolve()
    out.mkdir(parents=True, exist_ok=True)
    stones = views.table(art)
    prepare(out, art, args.cards)
    if args.bake:
        ground.bake(out)
    if args.model:
        model(out, art, args.level, stones)
    asked = [name for name in args.views.split(",") if name]
    if asked:
        settings = views.config(art, stones, args.ev, f"spring_lod{args.level}.glb", "spring_")
        settings["terrain"] = "ground.json"
        every = list(layout.cameras(stones))
        figures = json.loads((out / "figures.json").read_text())
        views.shoot(out, art, args.bench, settings, every if asked == ["all"] else asked, args.size, figures)
    if args.sheet:
        kneeling = "framed for 0.8 m, no clip yet; 1.2 stops darker"
        views.sheet(out, art, stones, f"DETAILED, LEVEL {args.level}", kneeling, "engine_spring_detail_sheet.jpg")


if __name__ == "__main__":
    main()
