"""Reopen Dad's walking file. Compare the wrapper and the eyes at two screen sizes."""

import argparse
import os
import subprocess
import sys
from math import cos, sin
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio


def sheet(path, panels):
    cmd = [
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
        "#17191fee",
    ]
    for image, crop, label in panels:
        cmd.extend(
            [
                "(",
                str(image),
                *crop,
                "-background",
                "#17191f",
                "-splice",
                "0x23",
                "-annotate",
                "+3+3",
                label,
                ")",
            ]
        )
    subprocess.run(
        [*cmd, "-background", "#17191f", "+append", str(path)], check=True, timeout=45
    )


def portrait(sc, profile, path, fit):
    """Check the actual skin atlas on the dressed actor, at a 400 px head."""
    import groom

    centre, rotation, cameras = fit
    sc["portrait_scale"] = profile.HEAD_SCALE
    studio.portrait_cameras(sc, cameras, rotation, profile.CAMERAS)
    target = path.parent.parent / "targets" / profile.TURNAROUND
    panels = []
    for view in ("front", "three", "side"):
        x, y, w, h = profile.VIEWS[view][:4]
        image = path.parent / f"cycles_{path.stem}_skin_{view}.png"
        studio.shoot(profile, sc, centre, view, w, image)
        if view == "front":
            front = image
        # Use the same native reference crop as the colour measurements.
        panels.append(
            (
                target,
                [
                    "-crop",
                    f"{w}x{h}+{x}+{y}",
                    "+repage",
                    "-resize",
                    f"{round(w * 400 / 500)}x",
                ],
                "Target / " + view,
            )
        )
        panels.append(
            (image, ["-resize", f"{round(w * 400 / 515)}x"], "Cycles / " + view)
        )
    sheet(path.parent / f"cycles_{path.stem}_skin.png", panels)
    worst = groom.compare_colour(target, front)
    if worst > 5:
        raise ValueError(f"Skin differs by up to {worst:.2f} levels")


def eyes(sc, profile, path, fit):
    centre, rotation, cameras = fit
    sc["portrait_scale"] = profile.HEAD_SCALE
    studio.portrait_cameras(sc, cameras, rotation, profile.CAMERAS)
    target = path.parent.parent / "targets" / profile.TURNAROUND
    panels = []
    for height in (400, 65):
        # The crown to beard distance in the 414-wide Cycles crop is
        # 515 pixels. In the turnaround it spans rows 129 through 629.
        width = round(414 * height / 515)
        image = path.parent / f"cycles_{path.stem}_eyes_{height}.png"
        studio.shoot(profile, sc, centre, "front", width, image)
        panels.extend(
            [
                (
                    target,
                    [
                        "-crop",
                        "414x680+0+92",
                        "+repage",
                        "-resize",
                        f"{round(414 * height / 500)}x",
                    ],
                    "Target",
                ),
                (image, [], "Cycles"),
            ]
        )
    sheet(path.parent / f"cycles_{path.stem}_eyes.png", panels)


def relaxed_arm(arm, side, sign):
    """Pose the imported skeleton even if the importer reorients the bones."""

    def bone(name):
        return arm.pose.bones[name + "_" + side]

    def aim(start, line, target):
        turn = line.rotation_difference(Vector(target))
        start.matrix = (
            Matrix.Translation(start.head)
            @ turn.to_matrix().to_4x4()
            @ start.matrix.to_3x3().to_4x4()
        )
        bpy.context.view_layer.update()

    upper, elbow, hand = (bone(name) for name in ("upperarm", "lowerarm", "hand"))
    aim(upper, elbow.head - upper.head, (sign * 0.052, 0.032, -0.30))
    aim(elbow, hand.head - elbow.head, (sign * 0.046, -0.043, -0.26))
    aim(hand, bone("middle_01").head - hand.head, (0, -0.016, -0.088))
    across = bone("index_01").head - bone("pinky_01").head
    aim(hand, across, (-0.19 * sign, -1, 0.18))
    # Fold the little finger furthest in towards the palm.
    for i, finger in enumerate(("index", "middle", "ring", "pinky")):
        for k, flexion in enumerate((0.14, 0.55, 0.86), 1):
            joint = bone(f"{finger}_0{k}")
            if k < 3:
                line = bone(f"{finger}_0{k + 1}").head - joint.head
            else:
                line = joint.tail - joint.head
            angle = flexion + 0.057 * i
            aim(joint, line, (-sign * sin(angle), -0.07 + 0.041 * i, -cos(angle)))
    thumb = bone("thumb_02")
    aim(thumb, bone("thumb_03").head - thumb.head, (-0.35 * sign, -0.44, -0.87))


def mid_stride(
    sc, arm, path, height, *, side=False, sample=None, action="Walk", low=False
):
    """Look across the lead shin when the ankles are furthest apart."""
    from proof import select_clip

    end = select_clip(sc, arm, action)
    bones = arm.pose.bones

    def separation(frame):
        sc.frame_set(frame)
        return (bones["foot_r"].head - bones["foot_l"].head).length

    if sample is None:
        frame = max(range(int(end) + 1), key=separation)
        sc.frame_set(frame)
    else:
        frame = sample * sc.render.fps / 60
        if frame > end:
            raise ValueError(f"No such walk sample {sample} at 60 Hz")
        sc.frame_set(int(frame), subframe=frame % 1)
    across = bones["upperarm_l"].head - bones["upperarm_r"].head
    across.z = 0
    across.normalize()
    if sample is not None and not action.startswith("turn"):
        across = Vector((1, 0, 0))
    front = across.cross(Vector((0, 0, 1)))
    direction = -across if side else (0.53 * front - 0.85 * across).normalized()
    if sample is not None and not side:
        direction = front
    centre = arm.matrix_world @ bones["pelvis"].head
    seated = action in ("sit", "sit_look")
    centre.z = 0.68 if seated else 0.88
    centre += front * (0.22 if seated else 0.02)
    cam = bpy.data.cameras.new("Stride")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.47 if seated else 1.81
    sc.camera = bpy.data.objects.new("Stride", cam)
    sc.collection.objects.link(sc.camera)
    sc.camera.location = centre + direction * 4
    if low:
        centre.z = 0.49
        cam.type = "PERSP"
        cam.lens = 65
        sc.camera.location = centre + direction * 1.86
        sc.camera.location.z = 0.4
    studio.aim(sc.camera, centre)
    lamp = studio.area(
        sc, centre + direction * 1.9 + Vector((-0.7, 0, 1.9)), 118, 2.9, centre
    )
    lamp.data.shape = "DISK"
    sc.render.resolution_x = round(0.70 * height)
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.view_settings.exposure = 1.05
    suffix = "stride_side" if side else "stride_pose"
    if sample is not None:
        suffix += f"_{sample:02}"
    image = path.parent / f"cycles_{path.stem}_{suffix}.png"
    sc.render.filepath = str(image)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(lamp, do_unlink=True)
    bpy.data.objects.remove(sc.camera, do_unlink=True)
    if side or sample is not None:
        return image, frame
    target = path.parent.parent / "targets/target_05-dad-standing.png"
    sheet(
        path.parent / f"cycles_{path.stem}_stride.png",
        [
            (
                target,
                ["-crop", "440x1024+1006+0", "+repage", "-resize", f"x{height}"],
                "Target / side",
            ),
            (image, [], f"Cycles / Walk / frame {frame}"),
        ],
    )


def stripe_error(sc):
    """Measure all straight warp lines on the posed mesh, in three dimensions."""
    import numpy as np
    from thread_length import warp_deviation
    from wrap import LENGTH

    skirt = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    mesh = skirt.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    from proof import lap_grid

    ids, rows = lap_grid(mesh)
    xyz = np.empty((len(mesh.vertices), 3), dtype="f")
    mesh.vertices.foreach_get("co", xyz.ravel())
    grid = xyz[ids[rows * LENGTH / 8 >= 0.16 - 1e-6]]
    deviation = warp_deviation(grid)
    print(
        "Standing warp", grid.shape[1], "lines, worst mm", 1000 * deviation, flush=True
    )
    if deviation > 0.01:
        raise ValueError(f"Standing warp bends by {1000 * deviation:.1f} mm")
    return deviation


def ground():
    """A diffuse floor returns the studio key to the feet and the inside of the hem."""
    bpy.ops.mesh.primitive_plane_add(size=9, location=(0, 0, -0.003))
    floor = bpy.context.object
    floor.name = "Studio ground"
    floor.data.materials.append(studio.simple("Matte floor", (0.52, 0.50, 0.47), 0.85))
    return floor


def standing(sc, arm, path, height):
    for side, sign in [("l", 1), ("r", -1)]:
        relaxed_arm(arm, side, sign)
        # The photographed stance has a 19 cm gap between ankle centres.
        thigh = arm.pose.bones["thigh_" + side]
        ankle = arm.pose.bones["foot_" + side]
        line = ankle.head - thigh.head
        across = line.copy()
        across.x = sign * 0.095 - thigh.head.x
        thigh.matrix = (
            Matrix.Translation(thigh.head)
            @ line.rotation_difference(across).to_matrix().to_4x4()
            @ thigh.matrix.to_3x3().to_4x4()
        )
    bpy.context.view_layer.update()
    stripe_error(sc)
    ground()
    centre = Vector((0, 0, 0.88))
    cam = bpy.data.cameras.new("Turnaround")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.81
    sc.camera = bpy.data.objects.new("Turnaround", cam)
    sc.collection.objects.link(sc.camera)
    sc.render.resolution_x = round(height * 440 / 1024)
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.view_settings.exposure = 1.05
    target = path.parent.parent / "targets/target_05-dad-standing.png"
    panels = []
    for name, left, direction in [
        ("front", 98, (0, -1, 0)),
        ("back", 550, (0, 1, 0)),
        ("side", 1006, (-1, 0, 0)),
    ]:
        back = Vector(direction)
        sc.camera.location = centre + back * 4
        studio.aim(sc.camera, centre)
        lamp = studio.area(
            sc, centre + back * 1.9 + Vector((-0.7, 0, 1.9)), 118, 2.9, centre
        )
        image = path.parent / f"cycles_{path.stem}_standing_{name}.png"
        sc.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(lamp, do_unlink=True)
        panels.extend(
            [
                (
                    target,
                    ["-crop", f"440x1024+{left}+0", "+repage", "-resize", f"x{height}"],
                    "Target / " + name,
                ),
                (image, [], "Cycles / " + name),
            ]
        )
    sheet(path.parent / f"cycles_{path.stem}_standing.png", panels)


def compare_stride(before, after, height, samples):
    """Compare the same cut on two rigs, including the exported bind coordinates."""
    import numpy as np

    target = after.parent.parent / "targets/target_05-dad-standing.png"
    crop = ["-crop", "440x1024+1006+0", "+repage", "-resize", f"x{height}"]
    panels = [(target, crop, "Target / side")]
    original = {}
    for path, label in [(before, "Before"), (after, "After")]:
        sc = studio.new(samples)
        sc.render.fps = 30
        sc.cycles.transparent_max_bounces = 48
        bpy.ops.import_scene.gltf(filepath=str(path))
        arm = next(o for o in sc.objects if o.type == "ARMATURE")
        # Compare the actual bind coordinates. The importer displays the
        # active expression and can reorder vertices at material boundaries.
        from close_hair import read

        _, doc, chunk = read(path)
        for name in ("Face", "Body"):
            mesh = next(m for m in doc["meshes"] if m["name"] == name)
            pieces = []
            for part in mesh["primitives"]:
                position = doc["accessors"][part["attributes"]["POSITION"]]
                view = doc["bufferViews"][position["bufferView"]]
                offset = 8 + view.get("byteOffset", 0) + position.get("byteOffset", 0)
                pieces.append(
                    np.ndarray(
                        (position["count"], 3),
                        dtype="<f4",
                        buffer=chunk,
                        offset=offset,
                        strides=(view.get("byteStride", 12), 4),
                    )
                )
            points = np.concatenate(pieces)
            points = points[np.lexsort(points.T)]
            if name in original:
                delta = np.linalg.norm(points - original[name], axis=1)
                print("Bind displacement", name, delta.max() * 1000, "mm", flush=True)
                if delta.max() > 1e-7:
                    raise ValueError(f"Joint fit changed the {name} bind pose")
            original[name] = points
        image, frame = mid_stride(sc, arm, path, height, side=True)
        panels.append((image, [], f"Cycles / {label} / Walk {frame}"))
    sheet(after.parent / f"cycles_{after.stem}_hips.png", panels)


def resting_hands(sc, arm, path, action, samples, height):
    """Look down along the fingers, where the front view hides penetration."""
    import dad
    from clip_proof import select_clip

    end = select_clip(sc, arm, action)
    x, y, w, h, *_ = dad.VIEWS["hand"]
    target = path.parent.parent / "targets" / dad.WORK
    crop = ["-crop", f"{w}x{h}+{x}+{y}", "+repage", "-resize", f"x{height}"]
    panels = [(target, crop, "Target / hands at work")]
    data = bpy.data.cameras.new("Knees")
    data.type = "ORTHO"
    data.ortho_scale = 0.59
    camera = bpy.data.objects.new(data.name, data)
    sc.collection.objects.link(camera)
    sc.camera = camera
    sc.render.resolution_x = round(height * w / h)
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.view_settings.exposure = 1.05
    for sample in samples:
        frame = sample * sc.render.fps / 60
        if not 0 <= frame <= end:
            raise ValueError(f"No such hand pose {sample} at 60 Hz")
        sc.frame_set(int(frame), subframe=frame % 1)
        left, right = [
            arm.matrix_world @ arm.pose.bones["hand_" + side].tail for side in "lr"
        ]
        centre = (left + right) * 0.5 + Vector((0, -0.04, -0.035))
        camera.location = centre + Vector((-0.32, -1.8, 2.25))
        studio.aim(camera, centre)
        light = studio.area(sc, centre + Vector((-0.7, -1.9, 1.9)), 118, 2.9, centre)
        image = path.parent / f"cycles_{path.stem}_hands_{sample:03}.png"
        sc.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(light, do_unlink=True)
        panels.append(
            (image, [], f"Cycles / {action} / resting hands / {sample} at 60 Hz")
        )
    sheet(path.parent / f"cycles_{path.stem}_hands.png", panels)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--height", type=int, default=640)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--eyes", action="store_true")
    parser.add_argument(
        "--portrait",
        action="store_true",
        help="Dressed skin beside the turnaround, front and profile",
    )
    parser.add_argument("--side-walk", action="store_true")
    parser.add_argument(
        "--low",
        action="store_true",
        help="Inspect the seated hem from 40 cm above the floor",
    )
    parser.add_argument(
        "--hands",
        action="store_true",
        help="Look down at the fingers resting on the lap",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--library", type=Path, help="Compare the dressed adult clips")
    source.add_argument(
        "--embedded",
        action="store_true",
        help="Read the simulated cloth and skeleton together",
    )
    parser.add_argument("--clip", default="walk_wrapped")
    parser.add_argument("--frames", type=int, nargs="+", help="Samples at 60 Hz")
    parser.add_argument("--compare-stride", type=Path, metavar="BEFORE")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    path = args.file.resolve()
    os.environ["PEOPLE_SOURCES"] = str(path.parent.parent / "people-study/downloads")
    import dad
    import skin

    if args.compare_stride:
        compare_stride(args.compare_stride.resolve(), path, args.height, args.samples)
        return
    if args.eyes or args.portrait:
        import model

        studio.new(1)
        _, _, L, _, rotation, _, _, _, cameras, _ = model.build(dad, None)
        fit = Vector(L[36:48].mean(0)), rotation, cameras
    sc = studio.new(args.samples)
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 48
    action = "Walk"
    if args.library:
        import clip_proof

        action = args.clip
        arm = clip_proof.load(sc, path, args.library, [action])
        path = path.with_stem(path.stem + "_adult_" + action)
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
        arm = next(o for o in sc.objects if o.type == "ARMATURE")
    if args.embedded:
        action = args.clip
        path = path.with_stem(path.stem + "_sim_" + action)
    if args.low:
        if action not in ("sit", "sit_look"):
            parser.error("The low camera needs a seated action")
        path = path.with_stem(path.stem + "_low")
    if args.hands:
        resting_hands(sc, arm, path, action, args.frames or [0], args.height)
        return
    if args.side_walk or args.library or args.embedded:
        target = path.parent.parent / "targets/target_05-dad-standing.png"
        views = [("side", 1006)]
        moments = (0, 14, 28, 42)
        if args.library or args.embedded:
            views.append(("front", 98))
            from proof import select_clip

            end = select_clip(sc, arm, action) * 60 / sc.render.fps
            moments = args.frames or tuple(round(end * i / 8) for i in range(8))
        for name, left in views:
            crop = [
                "-crop",
                f"440x1024+{left}+0",
                "+repage",
                "-resize",
                f"x{args.height}",
            ]
            panels = [(target, crop, "Target / " + name)]
            for frame in moments:
                image, _ = mid_stride(
                    sc,
                    arm,
                    path,
                    args.height,
                    side=name == "side",
                    sample=frame,
                    action=action,
                    low=args.low,
                )
                label = "Cycles / camera 0.40 m" if args.low else "Cycles"
                panels.append((image, [], f"{label} / {action} {frame} at 60 Hz"))
            sheet(path.parent / f"cycles_{path.stem}_{name}_walk.png", panels)
        return
    if not args.portrait:
        mid_stride(sc, arm, path, args.height)
    arm.animation_data_clear()
    for bone in arm.pose.bones:
        bone.matrix_basis = Matrix.Identity(4)
    for data in bpy.data.shape_keys:
        data.animation_data_clear()
        for key in data.key_blocks[1:]:
            key.value = 0
    bpy.context.view_layer.update()
    face = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Face")
    mat = next(m for m in face.data.materials if m.name.startswith("Skin"))
    bs = mat.node_tree.nodes["Principled BSDF"]
    for name, expected in [
        ("IOR", skin.IOR),
        ("Specular IOR Level", skin.specular(dad)),
    ]:
        value = bs.inputs[name].default_value
        print("Imported skin", name, value, flush=True)
        if abs(value - expected) > 0.001:
            raise ValueError(f"Skin {name} changed during export")
    if args.portrait:
        portrait(sc, dad, path, fit)
        return
    if args.eyes:
        eyes(sc, dad, path, fit)
    standing(sc, arm, path, args.height)


if __name__ == "__main__":
    main()
