"""Rig the crab, key its clips and write it out: once for near, and once for four metres and beyond."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import anatomy as an
import body
import gpu_textures
import kit
import motion
import rig
from mathutils import Vector
from place.sheets import label, magick

# The file of each level, which of the maps it wears, and the most triangles it may have.
LEVELS = {"ghost_crab": ("near", 6000), "ghost_crab_far": ("far", 800)}
# The furthest a limb may fall short of where a pose wants it, in centimetres, before the clip is refused.
REACH = 0.1


def animate(bones, joints, skeleton):
    """Key every clip, and say how well each pose could be reached and whether a clip that goes round closes."""
    scene = bpy.context.scene
    scene.render.fps = motion.FPS
    scene.frame_start, scene.frame_end = 0, max(last for last, *_ in motion.CLIPS.values())
    stage = motion.Stage(skeleton)
    track = bones.animation_data_create()
    report = {}
    for name, (last, loop, speed, pose) in motion.CLIPS.items():
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        track.action = action
        short = apart = 0.0
        ends = []
        for frame in range(last + 1):
            turns, missed = skeleton.solve(pose(stage, frame))
            short = max(short, missed)
            apart = max(apart, rig.pose(bones, joints, turns))
            for bone in bones.pose.bones:
                bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)
            bones.pose.bones["body"].keyframe_insert("location", frame=frame, group="body")
            if frame in (0, last):
                ends.append(np.concatenate([np.concatenate([turn.ravel(), shift]) for turn, shift in turns.values()]))
        gap = float(np.abs(ends[0] - ends[1]).max()) if loop else 0.0
        report[name] = {
            "last_key": last,
            "seconds": last / motion.FPS,
            "loops": loop,
            "metres_a_second_to_its_left": round(speed, 4),
            "degrees_a_second_to_its_left": motion.SPIN.get(name, 0.0),
            "short_of_reach_mm": round(10 * short, 3),
            "joints_apart_mm": round(1000 * apart, 4),
            "loop_gap": round(gap, 6),
        }
        print("CLIP", name, json.dumps(report[name]), flush=True)
        if short > REACH or apart > 1e-5 or gap > 1e-4:
            raise ValueError(f"{name} cannot be played as it is keyed: {report[name]}")
    track.action = bpy.data.actions["idle"]
    scene.frame_set(0)
    return report


def export(path, most):
    """Write the model with its clips, and count what the file holds."""
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_tangents=True,
        export_vertex_color="NAME",
        export_vertex_color_name="tint",
        export_all_vertex_colors=False,
        export_animation_mode="ACTIONS",
        export_frame_range=False,
        export_force_sampling=True,
        export_anim_single_armature=True,
    )
    doc, _ = gpu_textures.read(path)
    primitives = [p for mesh in doc["meshes"] for p in mesh["primitives"]]
    found = {
        "triangles": sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives),
        "draws": len(primitives),
        "joints": len(doc["skins"][0]["joints"]),
        "clips": [a["name"] for a in doc["animations"]],
        "bytes": path.stat().st_size,
    }
    if found["triangles"] > most or len(doc["skins"]) != 1 or sorted(found["clips"]) != sorted(motion.CLIPS):
        raise ValueError(f"{path.name} is not what was asked for: {found}")
    return found


def model(out, name):
    """One level of the crab in an empty scene, on its bones, with every clip keyed."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    level = LEVELS[name][0]
    obj, joints = body.build(*body.worn(out, level), body.MAPS[level][1])
    obj.name = obj.data.name = name
    skeleton = rig.Skeleton(joints)
    bones = rig.armature(joints)
    rig.bind(obj, bones, joints)
    return obj, bones, joints, skeleton


def stand_in(length=7.5, wide=1.3):
    """A plain grey finger, to show where his is. It lies along +Z from its tip, which is at the origin."""
    profile = [(0, 0), (0.30, 0.22), (0.45, 0.50), (0.50, 0.90), (0.52, length), (0, length)]
    points, faces = [], []
    for radius, height in profile:
        ring = [
            (wide * radius * math.cos(a), wide * radius * math.sin(a), height)
            for a in np.linspace(0, math.tau, 13)[:-1]
        ]
        points.extend(k for k in ring)
    for i in range(len(profile) - 1):
        for j in range(12):
            a, b = i * 12 + j, i * 12 + (j + 1) % 12
            faces.append((a, b, b + 12, a + 12))
    mesh = bpy.data.meshes.new("stand_in_finger")
    mesh.from_pydata([tuple(body.CM * np.array(point)) for point in points], [], faces)
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    grey = bpy.data.materials.new("stand_in")
    grey.use_nodes = True
    grey.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.16, 0.16, 0.16, 1)
    grey.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.7
    mesh.materials.append(grey)
    finger = bpy.data.objects.new("stand_in_finger", mesh)
    bpy.context.scene.collection.objects.link(finger)
    return finger


def point(finger, held):
    """Put the stand-in where a clip wants his finger, or out of sight."""
    finger.hide_render = held is None
    if held is None:
        return
    tip, lies = held
    finger.location = body.world(np.array(tip) * body.CM)
    finger.rotation_euler = Vector(lies * [1, -1, 1]).to_track_quat("Z", "Y").to_euler()


def stills(out, clips, count):
    """A row of moments from each clip, from in front and above, in Cycles: to look at a pose before it is filmed."""
    _, bones, joints, skeleton = model(out, "ghost_crab")
    stage = motion.Stage(skeleton)
    finger = stand_in()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 12
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 480, 400
    scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.6, 0.7, 1)
    bpy.ops.mesh.primitive_plane_add(size=2, location=(0, 0, -0.0002))
    ground = bpy.context.object
    floor = bpy.data.materials.new("floor")
    floor.diffuse_color = (0.3, 0.24, 0.18, 1)
    floor.use_nodes = True
    floor.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.3, 0.24, 0.18, 1)
    ground.data.materials.append(floor)
    bpy.ops.object.light_add(type="SUN", rotation=(math.radians(50), 0, math.radians(-35)))
    bpy.context.object.data.energy = 3.5
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.camera.data.clip_start = 0.01
    scene.camera.data.lens = 70
    for clip in clips:
        last, _, _, pose = motion.CLIPS[clip]
        # What hangs from his finger has no ground under it.
        ground.hide_render = clip == "hang"
        rows = []
        for view, (eye, aim) in {
            "front": ((0.08, -0.27, 0.13), (0, 0, 0.022)),
            "above": ((0.0, -0.04, 0.36), (0, 0, 0.02)),
        }.items():
            if clip == "hang":
                eye, aim = (eye[0], eye[1], eye[2] - 0.05), (0, 0, -0.03)
            if clip.startswith("dive"):
                side = 1 if clip.endswith("left") else -1
                eye, aim = (eye[0] + 0.04 * side, eye[1] * 1.25, eye[2] * 1.25), (0.04 * side, 0, 0.0)
            scene.camera.location = eye
            look = np.array(aim) - np.array(eye)
            scene.camera.rotation_euler = Vector(look).to_track_quat("-Z", "Y").to_euler()
            panels = []
            for k in range(count):
                frame = round(k * last / count) if motion.CLIPS[clip][1] else round(k * last / (count - 1))
                turns, _ = skeleton.solve(pose(stage, frame))
                rig.pose(bones, joints, turns)
                point(finger, motion.finger(clip, frame))
                scene.render.filepath = str(out / "stills" / f"cycles_{clip}_{view}_{k}.png")
                bpy.ops.render.render(write_still=True)
                panels.append(scene.render.filepath)
            rows.append(out / "stills" / f"cycles_{clip}_{view}.png")
            magick(*panels, "+append", rows[-1])
        sheet = out / f"cycles_clip_{clip}.png"
        magick(*rows, "-append", sheet)
        label(sheet, sheet, f"CYCLES   /   {clip}   /   {count} moments, from in front and from above", 480 * count)
        print("STILLS", sheet, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path)
    p.add_argument("--bake", action="store_true", help="make the maps again")
    p.add_argument("--draft", action="store_true", help="bake quickly, and roughly")
    p.add_argument("--stills", nargs="*", help="draw moments of these clips (all, if none is named) and stop")
    p.add_argument("--moments", type=int, default=6)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    for level, (worn, *_) in body.MAPS.items():
        if args.bake or not (out / f"{worn}_color.png").exists():
            kit.reset().cycles.device = "CPU"
            body.bake(out, level, args.draft)
    if args.stills is not None:
        (out / "stills").mkdir(exist_ok=True)
        return stills(out, args.stills or list(motion.CLIPS), args.moments)
    figures = {"keys_a_second": motion.FPS, "levels": {}}
    for name, (_, most) in LEVELS.items():
        _, bones, joints, skeleton = model(out, name)
        figures["clips"] = animate(bones, joints, skeleton)
        figures["levels"][name] = export(out / f"{name}.glb", most)
        print("CRAB", name, json.dumps(figures["levels"][name]), flush=True)
    figures["hole_to_its_side_m"] = motion.HOLE * body.CM
    figures["finger_tip_m"] = [round(k * body.CM, 4) for k in motion.FINGER]
    figures["ride_m"] = an.RIDE * body.CM
    (out / "clips.json").write_text(json.dumps(figures, indent=2) + "\n")


if __name__ == "__main__":
    main()
