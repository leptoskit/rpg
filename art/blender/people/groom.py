"""Test a portable short groom on a clothed bind pose before rebaking the walk."""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio


def compare_colour(target, image):
    """Compare display RGB in fixed areas of the 414 pixel front crop."""
    import numpy as np
    from skin_from_target import pixels

    reference = pixels(target)[92:772, :414, :3]
    actual = pixels(image)[:, :, :3]
    if reference.shape != actual.shape:
        raise ValueError("Use --width 414 for colour measurements")
    samples = {}
    for name, x, y, w, h in [
        ("forehead", 143, 156, 130, 69),
        ("cheek", 87, 326, 63, 50),
        ("nose", 187, 325, 43, 25),
        ("neck", 118, 552, 124, 36),
        ("chest", 42, 604, 155, 65),
        ("lip", 181, 420, 55, 14),
        ("chin", 166, 450, 24, 14),
        ("sclera", 126, 289, 7, 7),
        ("brow", 112, 249, 61, 14),
        ("above", 112, 225, 61, 14),
    ]:
        pair = (
            np.stack(
                [
                    crop[y : y + h, x : x + w].mean((0, 1))
                    for crop in (reference, actual)
                ]
            )
            * 255
        )
        print(name, "target / Cycles", pair.astype(float).round(1).tolist(), flush=True)
        samples[name] = pair
    errors = {}
    for top, bottom in [("lip", "chin"), ("sclera", "cheek"), ("brow", "above")]:
        luma = np.array([0.2126, 0.7152, 0.0722])
        ratios = (samples[top] @ luma) / (samples[bottom] @ luma)
        print(top, bottom, "luma ratios", ratios.round(3).tolist(), flush=True)
        if top == "lip":
            errors["lip to chin brightness"] = float(100 * abs(ratios[1] - ratios[0]))
    for name in ("forehead", "cheek", "nose", "chin", "neck"):
        pair = samples[name].astype(float)
        ratios = 100 * pair[:, :2] / np.maximum(pair[:, 1:], 1e-6)
        errors[name] = float(np.max(abs(ratios[1] - ratios[0])))
        print(name, "R/G and G/B (%) target / Cycles", ratios.round(2).tolist())
    worst = max(errors, key=errors.get)
    if errors[worst] > 5:
        raise ValueError(f"{worst} differs by {errors[worst]:.2f} ratio points")
    return max(
        np.max(abs(samples[k][0] - samples[k][1]))
        for k in ("forehead", "cheek", "neck")
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--level", type=int, default=0, choices=(0, 1, 2))
    parser.add_argument("--label", default="tufts")
    parser.add_argument("--width", type=int, default=398)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--size", type=int, choices=(512, 1024, 2048), default=2048)
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--close", action="store_true")
    parser.add_argument("--check-beard", action="store_true")
    parser.add_argument("--check-skin", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    folder = args.folder.resolve()
    os.environ["PEOPLE_SOURCES"] = str(folder.parent / "people-study/downloads")
    path = folder / (args.label + ".glb")
    import dad

    if not args.reuse:
        build(folder, path, args.level, args.close, args.size)
    sc = studio.new(args.samples)
    sc.cycles.transparent_max_bounces = 48
    bpy.ops.import_scene.gltf(filepath=str(path))
    pose = json.loads(path.with_suffix(".cameras.json").read_text())
    studio.portrait_cameras(sc, pose["cameras"], pose["rotation"], dad.CAMERAS)
    eye = Vector(pose["eye"])
    for view in ("front", "three", "side"):
        look(sc, path, view, eye, dad.VIEWS[view])
        studio.shoot(
            dad, sc, eye, view, args.width, folder / f"cycles_{args.label}_{view}.png"
        )

    if args.check_skin:
        worst = compare_colour(
            folder.parent / "targets" / dad.TURNAROUND,
            folder / f"cycles_{args.label}_front.png",
        )
        if worst > 5:
            raise ValueError(f"Skin differs by up to {worst:.2f} levels")
    if args.check_beard:
        import beard

        errors = beard.compare(
            dad, folder, folder.parent / "targets" / dad.TURNAROUND, args.label
        )
        if max(errors) >= 10:
            raise ValueError(
                "Beard coverage differs by at least 10 points in one or more views"
            )


def look(sc, path, view, eye, crop):
    """Use the same projection centre, framing and key direction in rpg-look."""
    from mathutils import Matrix

    axes = Matrix(sc[view + "_axes"])
    right, up, back = axes.col
    scale, ex, ey = sc[view + "_camera"]
    x, y, w, h = crop[:4]
    target = eye + (right * (x + w / 2 - ex) + up * (ey - y - h / 2)) / (1000 * scale)
    sun = back * 1.15 - right * 0.7 + Vector((0, 0, 1.2))

    def gltf(v):
        return [v.x, v.z, -v.y]

    folder = path.parent / (path.stem + "_" + view)
    folder.mkdir(exist_ok=True)
    shot = {
        "model": "../" + path.name,
        "cameras": {
            "wide": {
                "eye": gltf(eye + back * 1.32),
                "target": gltf(target),
                "fov_degrees": math.degrees(2 * math.atan(h / (2 * 1320 * scale))),
            }
        },
        "sun": {
            "direction_to_sun": gltf(sun),
            "colour": [1, 0.97, 0.93],
            "power_cycles": 1.65,
            "sun_to_sky_ratio": 1.30,
            "angle_degrees": 52,
        },
        "sky": {"file": "studio"},
        "exposure_ev": 1.32,
        "view_transform": "AgX",
        "look": "AgX - Medium High Contrast",
    }
    (folder / "look.json").write_text(json.dumps(shot, indent=2))


def build(folder, path, level, close, size):
    import coils
    import dad
    import eyes
    import model
    import strands

    sc = studio.new(1)
    bpy.ops.import_scene.gltf(filepath=str(folder / "dad_L0.glb"))
    parts = []
    for obj in list(sc.objects):
        if obj.type == "MESH" and obj.data.name in (
            "Shoulder cloth",
            "Lap wrap",
        ):
            obj.parent = None
            obj.modifiers.clear()
            if obj.data.shape_keys:
                obj.shape_key_clear()
            parts.append(obj)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)
    body, H, L, faces, rotation, joints, _, _, cameras, _ = model.build(
        dad, studio.simple("Base", (0.1, 0.1, 0.1), 0.8)
    )
    path.with_suffix(".cameras.json").write_text(
        json.dumps(
            {
                "rotation": rotation.tolist(),
                "eye": L[36:48].mean(0).tolist(),
                "cameras": cameras.tolist(),
            }
        )
    )
    import game
    import work

    mat, growth, _ = work.prepare(sc, body, H, L, joints, folder, size)
    import skin

    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = skin.IOR
    shader.inputs["Specular IOR Level"].default_value = skin.specular(dad)
    parts.extend(eye for eye, _ in game.eyes(H, min(level, 1), dad))
    body.data.materials[0] = mat
    import materials

    eyes.lashes(sc, L, materials, body)
    strands.brows(sc, body, dad.brow_guides(L))
    parts.append(
        coils.build(
            body,
            L,
            folder,
            level,
            beard=True,
            close=close,
            growth=growth,
            brow_width=dad.BROW_WIDTH,
        )
    )
    import bmesh

    crop = bmesh.new()
    crop.from_mesh(body.data)
    bmesh.ops.delete(
        crop, geom=[v for v in crop.verts if v.co.z < 1.39], context="VERTS"
    )
    crop.to_mesh(body.data)
    crop.free()
    mouth = game.oral_parts(body, H, faces, dad, min(level, 1))
    game.mouth_shadows(body, mouth)
    parts.extend(mouth)
    parts.append(body)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in parts:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_vertex_color="ACTIVE",
        use_selection=True,
        export_animations=False,
        export_yup=True,
    )


if __name__ == "__main__":
    main()
