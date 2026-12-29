"""Round-trip the exported meshes, rig and animation into an empty Cycles scene."""

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
import math

import bpy
import numpy as np
import studio
from mathutils import Vector


def landing(sc, folder):
    """Use the Landing's sun, sky and display transform for the imported asset."""
    look = json.loads((folder / "look.json").read_text())
    sun = look["sun"]
    light = bpy.data.lights.new("Landing", "SUN")
    light.energy = sun["power_cycles"]
    light.color = sun["colour"]
    light.angle = math.radians(sun["angle_degrees"])
    item = bpy.data.objects.new(light.name, light)
    sc.collection.objects.link(item)
    x, y, z = sun["direction_to_sun"]
    item.location = (x, -z, y)
    studio.aim(item, (0, 0, 0))
    t = sc.world.node_tree
    background = t.nodes["Background"]
    env = t.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(folder / look["sky"]["file"]))
    t.links.new(env.outputs[0], background.inputs[0])
    background.inputs[1].default_value = look["sky"]["strength"]
    sc.view_settings.view_transform = look["view_transform"]
    sc.view_settings.look = look["look"]
    sc.view_settings.exposure = look["exposure_ev"]


def render(sc, arm, out, frame, width, seat, side=False, close=False):
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    hip = arm.matrix_world @ arm.pose.bones["pelvis"].head
    target = hip + Vector((-0.066, -0.23, 0.19) if seat else (0, 0, 0.04))
    print(
        "world joints",
        frame,
        [
            (n, tuple(round(x, 3) for x in arm.matrix_world @ arm.pose.bones[n].head))
            for n in ("pelvis", "hand_l", "hand_r", "foot_l", "Head")
        ],
        flush=True,
    )
    cam = bpy.data.cameras.new("Reference")
    camera = bpy.data.objects.new("Camera", cam)
    sc.collection.objects.link(camera)
    if close and not seat:
        # Frame the brows from the line between the eyes, independent of gait.
        l, r = [arm.matrix_world @ arm.pose.bones["eye_" + side].head for side in "lr"]
        across = (l - r).normalized()
        front = across.cross(Vector((0, 0, 1))).normalized()
        up = front.cross(across)
        target = (l + r) * 0.5 - up * 0.010
        cam.sensor_fit = "HORIZONTAL"
        studio.area(
            sc,
            target + 1.15 * front - 0.7 * across + up * 1.2,
            42,
            2.12,
            target,
            (1, 0.97, 0.93),
        )
        fill = studio.area(
            sc, target + 1.65 * front + up * 0.39, 5, 0.62, target, (0.85, 0.92, 1.0)
        )
        fill.data.shape = "RECTANGLE"
        fill.data.size_y = 0.51
        sc.view_settings.exposure = 1.32
        camera.location = target + front * 1.32
    elif close:
        # Match the Landing portrait's camera-to-subject vector and vertical FOV.
        # Camera expressed in Dad's frame after the seat transform and the
        # 410 mm origin offset. Blender is Z up with forward along negative Y.
        target = Vector((0.0019, -0.1676, 1.1134))
        camera.location = Vector((0.0061, -1.4889, 1.0434))
    elif seat:
        camera.location = target + Vector((-0.16, -3.5, 0.34))
    else:
        bones = arm.pose.bones
        across = arm.matrix_world.to_3x3() @ (
            bones["upperarm_l"].head - bones["upperarm_r"].head
        )
        across.z = 0
        across.normalize()
        front = across.cross(Vector((0, 0, 1)))
        camera.location = (
            target
            + 3.57 * ((front * 0.44 + across * 0.9) if side else front)
            + Vector((0, 0, 0.18))
        )
    cam.lens = (
        (36 * 9 / 16) / (2 * math.tan(math.radians(14)))
        if close and seat
        else 1.32 * 36 * 2.12 * 1000 / 414
        if close
        else 73
        if seat
        else 53
    )
    studio.aim(camera, target)
    if close and not seat:
        from mathutils import Matrix

        camera.rotation_euler = Matrix((across, up, front)).transposed().to_euler()
    sc.camera = camera
    size = (
        (width, round(width * 9 / 16))
        if close and seat
        else (414, 500)
        if close
        else (width, width)
        if seat
        else (width, round(width * 1.15))
    )
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.resolution_percentage = 100

    sc.render.filepath = str(out)
    start = time.monotonic()
    bpy.ops.render.render(write_still=True)
    print("cycles", out.name, size, round(time.monotonic() - start, 2), "s", flush=True)
    if "L0" in out.name and ((seat and close) or frame == 49):
        bpy.ops.file.pack_all()
        sc.render.filepath = "//cycles_render"
        sc.frame_start = 0
        sc.frame_end = 120 if seat else 245
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(
            filepath=str(out.parent / ("dad_seated.blend" if seat else "dad.blend")),
            compress=True,
            copy=True,
        )
    bpy.data.objects.remove(camera, do_unlink=True)


def contacts(sc, arm, file):
    """Measure actual sole vertices during flat-foot holds in the imported take."""
    body = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name in ("dad", "Body")
    )
    base = np.array([v.co for v in body.data.vertices])
    feet = {}
    for s, sign in [("l", 1), ("r", -1)]:
        for name, y in [("heel", 0.071), ("ball", -0.058)]:
            mask = (
                (sign * base[:, 0] > 0)
                & (base[:, 2] < 0.012)
                & (np.abs(base[:, 1] - y) < 0.031)
            )
            ids = np.where(mask)[0]
            feet[s, name] = ids[np.argsort(base[ids, 2])[:12]]
            assert len(feet[s, name]) >= 3
    world = {k: [] for k in feet}
    heights = []
    # The true hem is a folded surface. Count triangle collisions with
    # either calf after both the rig and the stride correctives run.
    from mathutils.bvhtree import BVHTree

    skirt = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    calf_faces = [
        list(p.vertices)
        for p in body.data.polygons
        if all(0.16 < base[i, 2] < 0.605 for i in p.vertices)
    ]
    cloth_faces = [
        list(p.vertices)
        for p in skirt.data.polygons
        if any(skirt.data.vertices[i].co.z < 0.66 for i in p.vertices)
    ]
    intersections = {}

    def tree(obj, faces):
        points = np.empty((len(obj.data.vertices), 3), dtype="f")
        obj.data.vertices.foreach_get("co", points.ravel())
        return BVHTree.FromPolygons(points, faces)

    end = int(max(a.frame_range[1] for a in bpy.data.actions))
    graph = bpy.context.evaluated_depsgraph_get()
    for frame in range(end + 1):
        sc.frame_set(frame)
        obj = body.evaluated_get(graph)
        verts = obj.data.vertices
        cloth = skirt.evaluated_get(graph)
        overlaps = tree(obj, calf_faces).overlap(tree(cloth, cloth_faces))
        if overlaps:
            intersections[frame] = len(overlaps)
        for key, ids in feet.items():
            p = np.array([obj.matrix_world @ verts[i].co for i in ids])
            world[key].append(p.mean(0))
            heights.append(p[:, 2].min())
    spells = []
    marked = []
    for s in "lr":
        heel, ball = (np.asarray(world[s, k]) for k in ("heel", "ball"))
        for side, a, b in [("l", 88, 108), ("r", 77, 145), ("r", 199, 245)]:
            if side != s:
                continue

            def travel(p, a=a, b=b):
                q = p[a : b + 1, :2]
                return round(float(1000 * np.linalg.norm(q - q[0], axis=1).max()), 2)

            marked.append(
                {
                    "side": side,
                    "frames": [a, b],
                    "heel_mm": travel(heel),
                    "ball_mm": travel(ball),
                }
            )
        low = np.maximum(heel[:, 2], ball[:, 2]) < 0.013
        changes = np.diff(np.r_[False, low, False].astype(int))
        for a, b in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)):
            if b - a < 6:
                continue
            # Ignore the first and last sample of each foot roll.
            q = (heel[a + 1 : b - 1, :2] + ball[a + 1 : b - 1, :2]) * 0.5
            slip = 1000 * np.linalg.norm(q - q[0], axis=1).max()
            spells.append([s, int(a), int(b - 1), round(float(slip), 2)])
    report = {
        "checks": marked,
        "calf_intersections": intersections,
        "flat_plants": spells,
        "lowest_mm": round(float(min(heights) * 1000), 2),
    }
    print("Contacts", report, flush=True)
    file.with_suffix(".contacts.json").write_text(json.dumps(report, indent=2))


def main():
    path, width, samples = sys.argv[sys.argv.index("--") + 1 :]
    file = Path(path)
    out = file.parent
    seat = "seated" in path
    sc = studio.new(int(samples))
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 36
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    print("Imported bones", len(arm.pose.bones), flush=True)
    portrait_world = sc.world.copy()
    landing(sc, out.parent / "landing-real")
    if not seat:
        contacts(sc, arm, file)
        bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
        bpy.context.object.data.materials.append(
            studio.simple("Ground", (0.245, 0.158, 0.089), 0.85)
        )
    frames = [0] if seat else [33, 49, 74, 111]
    panels = [
        "(",
        str(out.parent / "targets/target_01-landing.png"),
        "-crop",
        "405x405+229+285",
        "+repage",
        "-resize",
        width + "x",
        "-annotate",
        "+5+5",
        "target",
        ")",
    ]
    for idx, frame in enumerate(frames):
        image = out / f"cycles_{file.stem}_{frame}.png"
        render(sc, arm, image, frame, int(width), seat, idx % 2 == 1)
        panels += [
            "(",
            str(image),
            "-annotate",
            "+5+5",
            f"cycles / GLB / {file.stem} / {frame}",
            ")",
        ]
    if not seat and "L0" in file.stem:
        # Use the turnaround's sky and broad key for the brow comparison.
        sc.world = portrait_world
        for obj in sc.objects:
            if obj.type == "LIGHT" or obj.name == "Plane":
                obj.hide_render = True
        image = out / f"cycles_{file.stem}_brows.png"
        render(sc, arm, image, 33, 414, False, close=True)
        panels += [
            "(",
            str(out.parent / "targets/target_05-dad-turnaround.png"),
            "-crop",
            "414x500+0+153",
            "+repage",
            "-annotate",
            "+5+5",
            "target / front",
            ")",
            "(",
            str(image),
            "-annotate",
            "+5+5",
            "cycles / GLB / portrait light",
            ")",
        ]
    if seat:
        image = out / f"cycles_{file.stem}_close.png"
        render(sc, arm, image, 24, int(width) * 2, True, close=True)
        panels += [
            "(",
            str(image),
            "-annotate",
            "+5+5",
            "cycles / Landing light / close",
            ")",
        ]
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
            str(out / f"cycles_{file.stem}.png"),
        ],
        check=True,
        timeout=60,
    )


main()
