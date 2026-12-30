"""Check the exported bird on the swept yard in both renderers."""

import json
import os
import sys
from math import cos, radians, sin, tan
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from place.sheets import label

TAKES = {"look": 0, "flap": 6}
X, Y = -10.8, -3.7
TURN = -10
W, H = 760, 600


def point(p):
    return Vector((p[0], -p[2], p[1]))


def camera(distance):
    tilt = radians(7 if distance < 2 else 10)
    return {
        "eye": [
            X + distance * cos(tilt) * 0.107,
            0.215 + distance * sin(tilt),
            -Y + distance * cos(tilt) * (1 - 0.107**2) ** 0.5,
        ],
        "target": [X, 0.215, -Y],
        "fov_degrees": 40.167,
    }


def write_scene(folder, home, height, clip):
    shared = home / "shared"
    look = json.loads((shared / "look.json").read_text())
    for key in ("model", "placement", "terrain"):
        look[key] = os.path.relpath(shared / look[key], folder)
    look["sky"]["file"] = os.path.relpath(shared / look["sky"]["file"], folder)
    east, north = json.loads((shared / "placement.json").read_text())["origin_xy"]
    look["figures"] = [
        {
            "model": "../brown_hen.bc7.glb",
            "at": "walls",
            "offset": [east + X, height, -north - Y],
            "turn_degrees": TURN,
            "hold": {"clip": clip, "seconds": TAKES[clip] / 30},
        }
    ]
    look["cameras"] = {"near": camera(1.5), "yard": camera(6)}
    # Half a pixel at the subject plane at 1080p. Compare the two far
    # frames at native resolution to find glints between sampling phases.
    shift = camera(6)
    offset = 6 * tan(radians(shift["fov_degrees"]) / 2) / 1080
    for key in ("eye", "target"):
        shift[key][0] += offset * (1 - 0.107**2) ** 0.5
        shift[key][2] -= offset * 0.107
    look["cameras"]["shift"] = shift
    (folder / "look.json").write_text(json.dumps(look, indent=2) + "\n")


def proof(out, home, samples):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(out / "brown_hen.glb"))
    rig = next(o for o in scene.objects if o.type == "ARMATURE")
    rig.animation_data.use_nla = False
    bpy.ops.import_scene.gltf(filepath=str(home / "home_lod0.glb"))
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    heights = []
    for pad, y in ((-0.085, -0.048), (0.105, 0.048)):
        dx, dy, _ = Matrix.Rotation(radians(TURN), 3, "Z") @ Vector((pad, y, 0))
        hit, p, _, _, obj, _ = scene.ray_cast(depsgraph, Vector((X + dx, Y + dy, 0.13)), Vector((0, 0, -1)))
        if not hit or not obj.name.startswith("home_ground"):
            raise ValueError(f"No yard under foot at {dy}, hit {obj}")
        heights.append(p.z)
    height = sum(heights) / 2
    print("GROUND", heights, flush=True)
    rig.matrix_world = Matrix.Translation((X, Y, height)) @ Matrix.Rotation(radians(TURN), 4, "Z")
    look = json.loads((home / "look.json").read_text())
    scene.world = bpy.data.worlds.new("Home")
    scene.world.use_nodes = True
    tree = scene.world.node_tree
    sky = tree.nodes.new("ShaderNodeTexEnvironment")
    sky.image = bpy.data.images.load(str(home / look["sky"]["file"]))
    tree.links.new(sky.outputs["Color"], tree.nodes["Background"].inputs["Color"])
    tree.nodes["Background"].inputs["Strength"].default_value = look["sky"]["strength"]
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    light = look["sun"]
    sun.data.color = light["colour"]
    sun.data.energy = light["power_cycles"]
    sun.data.angle = radians(light["angle_degrees"])
    sun.rotation_euler = point(light["direction_to_sun"]).to_track_quat("Z", "Y").to_euler()
    scene.view_settings.view_transform = look["view_transform"]
    scene.view_settings.look = look["look"]
    scene.view_settings.exposure = look["exposure_ev"]
    bpy.ops.object.camera_add()
    cam = scene.camera = bpy.context.object
    near = camera(1.5)
    cam.location = point(near["eye"])
    cam.rotation_euler = (point(near["target"]) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.sensor_fit = "VERTICAL"
    cam.data.angle_y = radians(near["fov_degrees"])
    render = scene.render
    render.engine = "CYCLES"
    render.threads_mode = "FIXED"
    render.threads = 4
    scene.cycles.samples = max(1, samples)
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.use_denoising = True
    render.resolution_percentage = 100
    render.resolution_x = W
    render.resolution_y = 1080
    render.use_border = render.use_crop_to_border = True
    render.border_min_y = (1080 - H) / 2160
    render.border_max_y = 1 - render.border_min_y
    render.use_persistent_data = True
    for clip, frame in TAKES.items():
        folder = out / clip
        folder.mkdir(exist_ok=True)
        write_scene(folder, home, height, clip)
        rig.animation_data.action = bpy.data.actions[clip]
        scene.frame_set(frame)
        if samples:
            dest = folder / "cycles_near.png"
            render.filepath = str(dest)
            bpy.ops.render.render(write_still=True)
            label(dest, dest, f"CYCLES   /   {clip.upper()}   /   1.5 m", W)


if __name__ == "__main__":
    proof(Path(sys.argv[-3]).resolve(), Path(sys.argv[-2]).resolve(), int(sys.argv[-1]))
