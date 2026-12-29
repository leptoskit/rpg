"""Square cameras and measured daylight. Blender metres east, north and up."""

import json
import math

import bpy
import numpy as np
import OpenImageIO as oiio
import scene
from kit import srgb
from mathutils import Vector
from place import camera
from plan import ground
from props import MOVABLE

LUX = 2170
EV = 11.7
HAZE = {"visibility_m": 1850, "start_m": 72, "colour_srgb": "DCE3DE", "strength_cycles": 8.4, "camera_only": True}
EXPOSURE = math.log2(LUX / 1.2) - EV
LOOK = "AgX - Medium High Contrast"
SUN = Vector((-0.175, -0.985, 0)).normalized() * math.cos(math.radians(64))
SUN.z = math.sin(math.radians(64))
COLOUR = srgb("FFF4E2")
LUMA = np.array([0.2126, 0.7152, 0.0722])
POWER = 90000 / (LUX * (COLOUR @ LUMA))
EYE = (-11.2, -34.7, 2.12)
ANGLE = math.radians(67.35)
FORWARD = np.array([math.cos(ANGLE), math.sin(ANGLE), 0])
RIGHT = np.array([FORWARD[1], -FORWARD[0], 0])
F = 2360
HORIZON = 454


def along(depth, column):
    return (EYE + depth * (FORWARD + (column - 832) / F * RIGHT))[:2]


def walking_eye(x, y):
    return x, y, float(ground(x, y)) + 1.15


CAMERAS = {
    "wide": (EYE, (*along(34, 832), EYE[2] - (468 - HORIZON) * 34 / F), math.degrees(2 * math.atan(468 / F))),
    "post": ((-6.46, -2.14, 1.09), (-4.86, -0.44, 0.54), 45),
    "root": ((-5.74, -25.4, 1.32), (-2.81, -24.1, 1.26), 39),
    "opening": ((-5.34, -0.13, 0.42), (-5.19, -1.6, -0.04), 78),
    "earth": ((-7.65, -25.2, 1.26), (-7.40, -24.3, 0.54), 45),
    "approach": (walking_eye(-7.94, -28.32), (-3.8, -20.45, 1.88), 57),
    "crossing": (walking_eye(-5.46, -13.11), (-1.36, -2.31, 2.12), 57),
    "step": (walking_eye(-5.53, -2.84), (-4.85, -0.63, 0.71), 64),
}


def sky(out):
    """Integrate the visible sky, then use the same linear EXR for all rays."""
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.world = scene.sky(scene.LIGHT["noon"])
    n = s.world.node_tree.nodes
    s.world.node_tree.links.new(n["Background"].outputs[0], next(t for t in n if t.type == "OUTPUT_WORLD").inputs[0])
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.rotation_euler = Vector((0, 1, 0)).to_track_quat("-Z", "Y").to_euler()
    s.camera.data.type = "PANO"
    s.camera.data.panorama_type = "EQUIRECTANGULAR"
    s.render.resolution_percentage = 100
    s.render.resolution_x, s.render.resolution_y = 2048, 1024
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.image_settings.color_depth = "16"
    path = out / "cycles_sky.exr"
    s.render.filepath = str(out / "cycles_unit.exr")
    bpy.ops.render.render(write_still=True)
    pixels = oiio.ImageBuf(s.render.filepath).get_pixels(oiio.FLOAT)[:, :, :3]
    h, w = pixels.shape[:2]
    theta = (np.arange(h // 2) + 0.5) * np.pi / h
    weight = np.cos(theta) * np.sin(theta) * 2 * np.pi**2 / (w * h)

    def meter(p):
        return (p[: h // 2].sum(axis=1, dtype=np.float64) * weight[:, None]).sum(axis=0)

    scale = 28000 / (LUX * (meter(pixels) @ LUMA))
    buf = oiio.ImageBuf(np.ascontiguousarray(pixels * scale, np.float32))
    if not buf.write(str(path), oiio.HALF):
        raise RuntimeError(buf.geterror())
    sky_rgb = meter(oiio.ImageBuf(str(path)).get_pixels(oiio.FLOAT))
    lux = sky_rgb @ LUMA * LUX
    if abs(lux - 28000) > 10:
        raise ValueError(f"Sky measured {lux} lux")
    print("horizontal sky lux", lux, flush=True)

    def gltf(p):
        return [p[0], p[2], -p[1]]

    sky_light = scene.LIGHT["noon"]
    data = {
        "model": "square_lod0.glb",
        "movable_nodes": sorted(MOVABLE),
        "zero_bounce": "cycles_wide_nobounce.png",
        "cameras": {
            name: {
                "eye": gltf(eye),
                "target": gltf(target),
                "fov_degrees": fov,
                "cycles_image": f"cycles_{name}.png",
                **({"target_image": "../targets/target_03-square.png"} if name == "wide" else {}),
            }
            for name, (eye, target, fov) in CAMERAS.items()
        },
        "sun": {
            "direction_to_sun": gltf(SUN),
            "colour": COLOUR.tolist(),
            "power_cycles": POWER,
            "angle_degrees": 0.53,
            "sun_to_sky_ratio": 90000 / lux,
            "sun_normal_rgb": (POWER * COLOUR).tolist(),
            "sky_horizontal_rgb": sky_rgb.tolist(),
            "normal_lux": 90000,
            "elevation_degrees": 64,
        },
        "sky": {
            "file": path.name,
            "projection": "equirectangular",
            "centre_direction": [0, 0, -1],
            "rotation_degrees": 0,
            "strength": 1,
            "horizontal_lux": lux,
            "draw": {
                **{key: srgb(sky_light[key]).tolist() for key in ("zenith", "horizon", "cloud")},
                "zenith_height": 0.55,
                "blend": 0,
                "glow": [0, 0, 0],
                "ground": [0.23, 0.111, 0.062],
                "visibility": HAZE["visibility_m"],
                # The bench has no clear first 72 m. The air here sees about
                # two fifths of the sky through the trees (see meter.py).
                "haze_light": 0.4,
            },
        },
        "haze": HAZE,
        "ev100": EV,
        "exposure_ev": EXPOSURE,
        "view_transform": "AgX",
        "look": LOOK,
        "terrain": "ground.json",
        "not_in_export": [
            "Grey scale figures",
            "Camera haze",
            "Diffuse leaf transmission and continuous layer blending",
        ],
    }
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")


def setup(out, gpu):
    s = camera.settings(gpu, EXPOSURE, LOOK)
    s.cycles.transparent_max_bounces = 24
    bpy.ops.object.light_add(type="SUN")
    lamp = bpy.context.object
    lamp.rotation_euler = SUN.to_track_quat("Z", "Y").to_euler()
    lamp.data.energy = POWER
    lamp.data.color = COLOUR
    lamp.data.angle = math.radians(0.53)
    s.world = bpy.data.worlds.new("Noon")
    s.world.use_nodes = True
    tree = s.world.node_tree
    tex = tree.nodes.new("ShaderNodeTexEnvironment")
    tex.image = bpy.data.images.load(str(out / "cycles_sky.exr"))
    tree.links.new(tex.outputs[0], tree.nodes["Background"].inputs[0])
    air = scene.haze_group(HAZE["colour_srgb"], HAZE["visibility_m"])
    nodes = air.nodes
    # Keep the first two rows of trees in clear air.
    distance = next(n for n in nodes if n.type == "CAMERA").outputs["View Distance"]
    attenuation = distance.links[0].to_socket
    start = nodes.new("ShaderNodeMath")
    start.operation = "SUBTRACT"
    start.inputs[1].default_value = HAZE["start_m"]
    positive = nodes.new("ShaderNodeMath")
    positive.operation = "MAXIMUM"
    positive.inputs[1].default_value = 0
    air.links.new(distance, start.inputs[0])
    air.links.new(start.outputs[0], positive.inputs[0])
    air.links.new(positive.outputs[0], attenuation)
    # Extinction affects the camera leg only. A surface in shade gets real bounce.
    mix = next(n for n in nodes if n.type == "MIX_SHADER")
    factor = nodes.new("ShaderNodeMath")
    factor.operation = "MULTIPLY"
    air.links.new(mix.inputs[0].links[0].from_socket, factor.inputs[0])
    air.links.new(nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], factor.inputs[1])
    air.links.new(factor.outputs[0], mix.inputs[0])
    next(n for n in nodes if n.type == "EMISSION").inputs[1].default_value = HAZE["strength_cycles"]
    for m in bpy.data.materials:
        if m.users and m.use_nodes:
            if m.name == "backlit leaves":
                # Only solid parts of each spray can end a camera ray.
                tree = m.node_tree
                cut = tree.nodes["Material Output"].inputs[0].links[0].from_node
                node = tree.nodes.new("ShaderNodeGroup")
                node.node_tree = air
                tree.links.new(cut.inputs[2].links[0].from_socket, node.inputs[0])
                tree.links.new(node.outputs[0], cut.inputs[2])
            else:
                scene.through_haze(m, air)
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.data.clip_end = 380
    return s


def shoot(s, path, width, samples, name):
    eye, target, fov = CAMERAS[name]
    camera.shoot(s, path, width, samples, eye, Vector(target) - Vector(eye), fov)
