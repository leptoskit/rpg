"""Check the exported bird on the swept yard in both renderers."""

import json
import os
import sys
from math import cos, radians, sin, tan
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures
from place.plants import cutout
from place.sheets import label
from place.surface import DIFFUSE_TRANSMISSION

TAKES = {"look": 0, "flap_up": 5, "peck": 12}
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


def write_scene(folder, home, height, clip, coat):
    shared = home / "shared"
    look = json.loads((shared / "look.json").read_text())
    for key in ("model", "placement", "terrain"):
        look[key] = os.path.relpath(shared / look[key], folder)
    look["sky"]["file"] = os.path.relpath(shared / look["sky"]["file"], folder)
    east, north = json.loads((shared / "placement.json").read_text())["origin_xy"]
    look["figures"] = [
        {
            "model": f"../{coat}_hen.bc7.glb",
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


def light_through_quills(path):
    """Blender's importer leaves out KHR_materials_diffuse_transmission."""
    doc, _ = gpu_textures.read(path)
    mat = next(m for m in doc["materials"] if m["name"] == "quills")
    amount = mat["extensions"][DIFFUSE_TRANSMISSION]["diffuseTransmissionFactor"]
    tree = bpy.data.materials["quills"].node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    thin = tree.nodes.new("ShaderNodeBsdfTranslucent")
    for src, dst in (("Base Color", "Color"), ("Normal", "Normal")):
        tree.links.new(shader.inputs[src].links[0].from_socket, thin.inputs[dst])
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = amount
    tree.links.new(shader.outputs[0], mix.inputs[1])
    tree.links.new(thin.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], tree.nodes["Material Output"].inputs[0])
    # Clip both sides of a vane at the exported threshold.
    alpha = shader.inputs["Alpha"]
    link = alpha.links[0]
    cutout(tree, link.from_socket)
    tree.links.remove(link)
    alpha.default_value = 1


def proof(out, home, samples, coat):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(out / f"{coat}_hen.glb"))
    light_through_quills(out / f"{coat}_hen.glb")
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
        if (clip == "peck") != (coat == "grey"):
            continue
        folder = out / clip
        folder.mkdir(exist_ok=True)
        write_scene(folder, home, height, clip, coat)
        rig.animation_data.action = bpy.data.actions[clip]
        scene.frame_set(frame)
        if samples:
            dest = folder / "cycles_near.png"
            render.filepath = str(dest)
            bpy.ops.render.render(write_still=True)
            label(dest, dest, f"CYCLES   /   {clip.upper()}   /   1.5 m", W)


if __name__ == "__main__":
    for coat in ("brown", "grey"):
        proof(Path(sys.argv[-3]).resolve(), Path(sys.argv[-2]).resolve(), int(sys.argv[-1]), coat)
