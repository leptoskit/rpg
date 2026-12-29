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


def mid_stride(sc, arm, path, height):
    """Look across the lead shin when the ankles are furthest apart."""
    from proof import select_clip

    end = select_clip(sc, arm, "Walk")
    bones = arm.pose.bones

    def separation(frame):
        sc.frame_set(frame)
        return (bones["foot_r"].head - bones["foot_l"].head).length

    frame = max(range(int(end) + 1), key=separation)
    sc.frame_set(frame)
    across = bones["upperarm_l"].head - bones["upperarm_r"].head
    across.z = 0
    across.normalize()
    front = across.cross(Vector((0, 0, 1)))
    direction = (0.53 * front - 0.85 * across).normalized()
    centre = arm.matrix_world @ bones["pelvis"].head
    centre.z = 0.88
    centre += front * 0.02
    cam = bpy.data.cameras.new("Stride")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.81
    sc.camera = bpy.data.objects.new("Stride", cam)
    sc.collection.objects.link(sc.camera)
    sc.camera.location = centre + direction * 4
    studio.aim(sc.camera, centre)
    lamp = studio.area(
        sc, centre + direction * 1.9 + Vector((-0.7, 0, 1.9)), 118, 2.9, centre
    )
    sc.render.resolution_x = round(0.70 * height)
    sc.render.resolution_y = height
    sc.render.resolution_percentage = 100
    sc.view_settings.exposure = 1.05
    image = path.parent / f"cycles_{path.stem}_stride_pose.png"
    sc.render.filepath = str(image)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(lamp, do_unlink=True)
    bpy.data.objects.remove(sc.camera, do_unlink=True)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--height", type=int, default=640)
    parser.add_argument("--samples", type=int, default=8)
    parser.add_argument("--eyes", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    path = args.file.resolve()
    os.environ["PEOPLE_SOURCES"] = str(path.parent.parent / "people-study/downloads")
    import dad
    import skin

    if args.eyes:
        import model

        studio.new(1)
        _, _, L, _, rotation, _, _, _, cameras, _ = model.build(dad, None)
        fit = Vector(L[36:48].mean(0)), rotation, cameras
    sc = studio.new(args.samples)
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 48
    bpy.ops.import_scene.gltf(filepath=str(path))
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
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
    if args.eyes:
        eyes(sc, dad, path, fit)
    standing(sc, arm, path, args.height)


if __name__ == "__main__":
    main()
