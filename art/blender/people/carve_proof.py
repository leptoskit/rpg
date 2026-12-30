"""Play carving on the log, with loose tools attached to the two exported wrists."""

import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).parent))
import carve
import clip_proof
import motion_proof
import proof
import studio
from close_hair import read
from lap_shape import accessor

# Local +Z faces away from the log in glTF. Keep both feet at grade.
SET_BACK = 0.064


def transform(node):
    return Matrix.LocRotScale(
        node.get("translation", [0] * 3),
        carve.quat(node.get("rotation", (0, 0, 0, 1))),
        node.get("scale", (1, 1, 1)),
    )


def scene_log(terms):
    """Measure against the actual bark, in the seat's Blender coordinates."""
    _, doc, tail = read(terms / "landing_lod0.glb")
    seat = next(n for n in doc["nodes"] if n["name"] == "seat_dad")
    log = next(n for n in doc["nodes"] if n["name"] == "log")
    part = doc["meshes"][log["mesh"]]["primitives"][0]
    binary = tail[8:]
    xyz = accessor(doc, binary, part["attributes"]["POSITION"])
    faces = accessor(doc, binary, part["indices"]).reshape(-1, 3)
    anchor = transform(seat)
    m = carve.UP @ anchor.inverted() @ transform(log)
    bark = BVHTree.FromPolygons([m @ Vector(p) for p in xyz], faces, all_triangles=True)
    at = bark.ray_cast((0, 0, 1), (0, 0, -1))[0]
    print(
        "Seat height at anchor",
        round(at.z, 4),
        "specified",
        seat["extras"]["seat_height_m"],
        flush=True,
    )
    return anchor, bark


def meshes(folder):
    for name, socket in json.loads((folder / "grips.json").read_text()).items():
        _, doc, tail = read(folder / (name + ".glb"))
        (part,) = doc["meshes"][0]["primitives"]
        xyz = accessor(doc, tail[8:], part["attributes"]["POSITION"])
        tri = accessor(doc, tail[8:], part["indices"]).reshape(-1, 3)
        yield name, (socket, np.array(xyz, dtype=float), tri)


def placed(skeleton, pose, socket):
    return skeleton.world(pose, socket["hand"]) @ Matrix.Translation(socket["offset"])


def points(frame, xyz):
    return xyz @ np.asarray(frame.to_3x3()).T + np.array(frame.translation)


def check(terms, model, folder):
    _, bark = scene_log(terms)
    sc = studio.new(1)
    sc.render.fps = 30
    library = folder / "dad_clips.glb"
    arm = clip_proof.load(sc, model, library, ["carve"])
    clip_proof.select_clip(sc, arm, "carve")
    _, doc, tail = read(library)
    sk = carve.Skeleton(doc)
    samples = carve.tracks(
        doc, tail[8:], next(a for a in doc["animations"] if a["name"] == "carve")
    )
    tools = dict(meshes(folder))
    skin = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Body")
    panel = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    grid, _ = proof.lap_grid(panel.data)
    for o in sc.objects:
        if o.type == "MESH" and o not in (skin, panel):
            o.hide_set(True)
    graph = bpy.context.evaluated_depsgraph_get()
    metrics = []
    for i, p in enumerate(samples):
        sc.frame_set(i)
        cloth = panel.evaluated_get(graph)
        grid_xyz = motion_proof.coords(cloth)[grid]
        a = grid_xyz.reshape(-1, 3)
        seat = a[(abs(a[:, 0]) < 0.21) & (abs(a[:, 1]) < 0.16) & (a[:, 2] < 0.49)]
        gaps = []
        for v in seat:
            hit, _, _, _ = bark.ray_cast((v[0], v[1] + SET_BACK, 0.6), (0, 0, -1))
            if hit is not None:
                gaps.append(float(v[2] - hit.z))
        row = {
            "frame": i,
            "bark": min(gaps) if gaps else None,
            "hem": float(np.median(grid_xyz[-1, :, 2])),
        }
        if carve.FIRST <= i <= carve.LAST:
            placed_tools = {
                k: points(placed(sk, p, s), xyz) for k, (s, xyz, _) in tools.items()
            }
            blade = placed_tools["knife"]
            board = placed_tools["paddle"]
            # Test the edge against the near face, not against the opposite face.
            tree = BVHTree.FromPolygons(board, tools["paddle"][2], all_triangles=True)
            gaps = []
            for v in blade:
                hit = tree.ray_cast((v[0], -0.75, v[2]), (0, 1, 0), 0.46)[0]
                if hit is not None:
                    gaps.append(float(hit.y - v[1]))
            row["blade"] = min(gaps, default=None)
            skin_xyz = motion_proof.coords(skin.evaluated_get(graph))
            for name, (socket, xyz, tri) in tools.items():
                pos = placed_tools[name]
                box = skin_xyz[
                    np.all(
                        (skin_xyz > pos.min(0) - 0.004)
                        & (skin_xyz < pos.max(0) + 0.004),
                        axis=1,
                    )
                ]
                hull = (
                    tree
                    if name == "paddle"
                    else BVHTree.FromPolygons(pos, tri, all_triangles=True)
                )
                gaps = []
                for vert in box:
                    # A nearest triangle's plane can pass through the hand
                    # outside a rounded rim. Test the first exit instead.
                    ray = Vector((0.023, 1, 0.106))
                    _, n, _, _ = hull.ray_cast(vert, ray)
                    d = hull.find_nearest(vert)[3]
                    gaps.append(-d if n and n.dot(ray) > 0 else d)
                row[name] = min(gaps, default=None)
        metrics.append(row)
    for key in ["bark", "hem", "blade", "paddle", "knife"]:
        values = [(m[key], m["frame"]) for m in metrics if m.get(key) is not None]
        if values:
            print(
                key,
                "mm, frame",
                [(round(x * 1000, 2), i) for x, i in (min(values), max(values))],
            )
    (folder / (model.stem + ".contact.json")).write_text(
        json.dumps(metrics, indent=2) + "\n"
    )


def picture(terms, model, packed, folder, frame, width, samples):
    """Two cameras, one Carve sample, with the same tool placement in both renderers."""
    anchor, _ = scene_log(terms)

    def view(eye, at, fov):
        return {
            "eye": list(anchor @ Vector(eye)),
            "target": list(anchor @ Vector(at)),
            "fov_degrees": fov,
        }

    views = {
        "seated": view((0.72, 1.01, 2.12), (-0.08, 0.68, 0.17), 45),
        "front": view((0, 1.134, 1.98), (0, 0.83, 0.25), 39),
    }
    lib = folder / "dad_clips.glb"
    _, doc, tail = read(lib)
    sk = carve.Skeleton(doc)
    sample = carve.tracks(
        doc, tail[8:], next(a for a in doc["animations"] if a["name"] == "carve")
    )[frame]
    # Stage only the requested pose for the engine bench. Keep the game files separate.
    scratch = folder / "landing"
    scratch.mkdir(exist_ok=True)
    stage = scratch / "packed.glb"
    clip_proof.stage(packed, lib, stage, ["carve"])
    figures = [
        {
            "at": "seat_dad",
            "model": stage.name,
            "hold": {"clip": "carve", "seconds": frame / 30},
        }
    ]
    for name, (socket, _, _) in meshes(folder):
        _, d, b = read(folder / (name + ".glb"))
        local = carve.UP.inverted() @ placed(sk, sample, socket)
        root = d["nodes"][d["scenes"][0]["nodes"][0]]
        root.update(
            translation=list(local.translation),
            rotation=carve.xyzw(local.to_quaternion()),
        )
        tool = scratch / (name + ".glb")
        clip_proof.write(tool, d, b[8:])
        figures.append({"at": "seat_dad", "model": tool.name})
    offset = anchor.to_3x3() @ Vector((0, 0, -SET_BACK))
    for figure in figures:
        figure["offset"] = list(offset)
    shared = terms / "shared"
    look = json.loads((shared / "look.json").read_text())
    for k in ["terrain", "model"]:
        look[k] = os.path.relpath(shared / look[k], scratch)
    look["sky"]["file"] = os.path.relpath(shared / look["sky"]["file"], scratch)
    look.update(figures=figures, cameras=views)
    (scratch / "look.json").write_text(json.dumps(look, indent=2) + "\n")
    sc = studio.new(samples)
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 40
    proof.landing(sc, terms)
    bpy.ops.import_scene.gltf(filepath=str(terms / "landing_lod0.glb"))
    placement = bpy.data.objects["seat_dad"].matrix_world.copy()
    placement.translation += carve.UP @ offset
    before = set(sc.objects)
    arm = clip_proof.load(sc, model, lib, ["carve"])
    clip_proof.select_clip(sc, arm, "carve")
    sc.frame_set(frame)
    for fig in figures[1:]:
        bpy.ops.import_scene.gltf(filepath=str(scratch / fig["model"]))
    for obj in set(sc.objects) - before:
        if obj.parent is None:
            obj.matrix_world = placement @ obj.matrix_world
    bpy.context.view_layer.update()
    bpy.ops.object.camera_add()
    camera = sc.camera = bpy.context.object
    sc.render.resolution_x = sc.render.resolution_y = width
    sc.render.resolution_percentage = 100
    sc.render.use_persistent_data = True
    for name, settings in views.items():
        camera.location = carve.UP @ Vector(settings["eye"])
        studio.aim(camera, carve.UP @ Vector(settings["target"]))
        camera.data.angle = math.radians(settings["fov_degrees"])
        sc.render.filepath = str(folder / f"cycles_carve_{name}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("terms", type=Path)
    parser.add_argument("actor", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--packed", type=Path)
    parser.add_argument("--frame", type=int, default=64)
    parser.add_argument("--width", type=int, default=448)
    parser.add_argument("--samples", type=int, default=8)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if args.packed:
        picture(
            args.terms,
            args.actor,
            args.packed,
            args.folder,
            args.frame,
            args.width,
            args.samples,
        )
    else:
        check(args.terms, args.actor, args.folder)
