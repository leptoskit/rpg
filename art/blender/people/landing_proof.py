"""Judge the dressed export under the Landing roof, with matching engine cameras."""

import argparse
import json
import math
import os
import struct
import subprocess
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
import proof
import studio


def engine_scene(art, file, views, clip, seconds, shift, offset):
    """Stage a private copy of the compressed scene when testing prop placement."""
    shared = art / "landing-real/terms/shared"
    folder = file.parent / ("landing_" + file.stem)
    folder.mkdir(exist_ok=True)
    look = json.loads((shared / "look.json").read_text())
    terms = json.loads((art / "landing-terms-real/look.json").read_text())
    for key in ("water", "sky"):
        look[key]["draw"] = terms[key]["draw"]
    look["terrain"] = os.path.relpath(shared / look["terrain"], folder)
    look["sky"]["file"] = os.path.relpath(shared / look["sky"]["file"], folder)
    model = shared / look["model"]
    if shift:
        raw = model.read_bytes()
        size = struct.unpack_from("<I", raw, 12)[0]
        doc = json.loads(raw[20 : 20 + size])
        prop = next(n for n in doc["nodes"] if n.get("name") == "loose_log")
        prop["translation"][0] += shift
        for image in doc["images"]:
            if "uri" in image:
                image["uri"] = os.path.relpath(shared / image["uri"], folder)
        data = json.dumps(doc, separators=(",", ":")).encode()
        data += b" " * (-len(data) % 4)
        header = struct.pack(
            "<4sIII4s", b"glTF", 2, len(raw) + len(data) - size, len(data), b"JSON"
        )
        model = folder / "placement.glb"
        model.write_bytes(header + data + raw[20 + size :])
    look["model"] = os.path.relpath(model, folder)
    look["figures"] = [
        {
            "at": "dad_carve",
            "offset": offset,
            "model": "../" + file.name,
            "hold": {"clip": clip, "seconds": seconds},
        }
    ]
    look["cameras"] = views
    (folder / "look.json").write_text(json.dumps(look, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--width", type=int, default=512)
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--log-x", type=float, default=0)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    file = args.file.resolve()
    art = file.parent.parent
    folder = art / "landing-real/terms"
    seated = "seated" in file.stem
    clip, frame = ("Carve", 24) if seated else ("Walk", 0)
    views = (
        {
            "seated": {
                "eye": [-0.555, 1.01, -3.54],
                "target": [-1.55, 0.71, -5.43],
                "fov_degrees": 45,
            },
            "portrait": {
                "eye": [-1.205, 1.05, -4.236],
                "target": [-1.59, 1.12, -5.50],
                "fov_degrees": 26,
            },
            "grip": {
                "eye": [-1.56, 0.905, -4.37],
                "target": [-1.46, 0.665, -5.23],
                "fov_degrees": 28,
            },
        }
        if seated
        else {
            "standing": {
                "eye": [-0.39, 1.06, -3.07],
                "target": [-1.64, 0.88, -5.66],
                "fov_degrees": 40,
            },
            "waist": {
                "eye": [-1.20, 0.85, -4.18],
                "target": [-1.62, 0.77, -5.65],
                "fov_degrees": 38,
            },
        }
    )
    # Move the standing figure and his cameras together, clear of the seat.
    offset = [0.0, 0.0, 0.0] if seated else [0.43, 0.0, 0.53]
    for view in views.values():
        for attr in ("eye", "target"):
            view[attr] = [a + b for a, b in zip(view[attr], offset)]
    sc = studio.new(args.samples)
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 40
    proof.landing(sc, folder)
    bpy.ops.import_scene.gltf(filepath=str(folder / "landing_lod0.glb"))
    bpy.data.objects["loose_log"].location.x += args.log_x
    bpy.context.view_layer.update()
    placement = bpy.data.objects["dad_carve"].matrix_world.copy()
    from mathutils import Vector

    placement.translation += Vector((offset[0], -offset[2], offset[1]))
    before = set(sc.objects)
    bpy.ops.import_scene.gltf(filepath=str(file))
    actor = set(sc.objects) - before
    arm = next(o for o in actor if o.type == "ARMATURE")
    proof.select_clip(sc, arm, clip)
    sc.frame_set(frame)
    for obj in actor:
        if obj.parent is None:
            obj.matrix_world = placement @ obj.matrix_world
    bpy.context.view_layer.update()
    engine_scene(art, file, views, clip, frame / sc.render.fps, args.log_x, offset)
    bpy.ops.object.camera_add()
    camera = sc.camera = bpy.context.object
    sc.render.resolution_x = sc.render.resolution_y = args.width
    sc.render.resolution_percentage = 100
    sc.render.use_persistent_data = True
    panels = [
        "(",
        str(art / "targets/target_01-landing.png"),
        "-crop",
        "405x405+229+285",
        "+repage",
        "-resize",
        str(args.width) + "x",
        "-annotate",
        "+5+5",
        "Target / Landing",
        ")",
    ]
    for name, view in views.items():

        def blender(v):
            return v[0], -v[2], v[1]

        camera.location = blender(view["eye"])
        studio.aim(camera, blender(view["target"]))
        camera.data.angle = math.radians(view["fov_degrees"])
        path = file.parent / f"cycles_{file.stem}_roof_{name}.png"
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        caption = "Cycles / " + name
        if args.log_x:
            caption += f" / loose_log {args.log_x:+.2f} m X"
        panels.extend(["(", str(path), "-annotate", "+5+5", caption, ")"])
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "14",
            "-gravity",
            "NorthWest",
            "-fill",
            "white",
            "-undercolor",
            "#151719ee",
            *panels,
            "+append",
            str(file.parent / f"cycles_{file.stem}_roof.png"),
        ],
        check=True,
        timeout=30,
    )


if __name__ == "__main__":
    main()
