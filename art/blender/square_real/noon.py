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
from place.surface import CUTOUTS
from plan import FLOOR, ground
from props import MOVABLE

LUX = 2170
EV = 11.7
# Hold the original near-air weight fixed for the distance comparison.
# The current horizon measurement is in sky_share.json.
HAZE = {"visibility_m": 1190, "start_m": 0, "haze_light": 0.02, "camera_only": True}
VOLUME = {
    "extinction_per_m": 3.912 / HAZE["visibility_m"],
    "single_scattering_albedo": 0.95,
    "anisotropy": 0.7,
    "height_range_m": [-4, 36],
}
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
    "post": ((-6.46, -2.14, FLOOR + 0.99), (-4.86, -0.44, FLOOR + 0.44), 45),
    "root": ((-5.74, -25.4, 1.32), (-2.81, -24.1, 1.26), 39),
    "opening": ((-5.34, -0.13, FLOOR + 0.32), (-5.19, -1.6, FLOOR - 0.14), 78),
    "earth": ((-7.65, -25.2, 1.26), (-7.40, -24.3, 0.54), 45),
    "approach": (walking_eye(-7.94, -28.32), (-3.8, -20.45, 1.88), 57),
    "crossing": (walking_eye(-5.46, -13.11), (-1.36, -2.31, 2.12), 57),
    "step": ((-5.53, -2.84, FLOOR + 1.15), (-4.85, -0.63, FLOOR + 0.61), 64),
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
                "haze_light": HAZE["haze_light"],
            },
        },
        "haze": HAZE,
        "cycles_wide_air": VOLUME,
        "ev100": EV,
        "exposure_ev": EXPOSURE,
        "view_transform": "AgX",
        "look": LOOK,
        "terrain": "ground.json",
        "not_in_export": [
            "Grey scale figures",
            "Camera haze",
            "Continuous layer blending",
        ],
    }
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")


def setup(out, gpu, *, volume=False):
    s = camera.settings(gpu, EXPOSURE, LOOK)
    s.cycles.transparent_max_bounces = 72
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
    if volume:
        physical_air()
    else:
        camera_air(tex.image)
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.data.clip_end = 380
    return s


def physical_air():
    """A finite, homogeneous air mass for the shadowed haze reference."""
    # Enclose the entire forest, with the top above the highest leaves.
    bottom, top = VOLUME["height_range_m"]
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, (bottom + top) / 2))
    box = bpy.context.object
    box.name = "cycles_air"
    box.scale = (132, 140, (top - bottom) / 2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mat = bpy.data.materials.new("Forest air")
    mat.use_nodes = True
    box.data.materials.append(mat)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    scatter = nodes.new("ShaderNodeVolumeScatter")
    extinction = VOLUME["extinction_per_m"]
    albedo = VOLUME["single_scattering_albedo"]
    scatter.inputs["Density"].default_value = albedo * extinction
    scatter.inputs["Color"].default_value = (1, 1, 1, 1)
    scatter.inputs["Anisotropy"].default_value = VOLUME["anisotropy"]
    # The scatter closure contributes only sigma_s. Add the remaining
    # extinction as absorption. A black absorption colour has unit weight.
    absorb = nodes.new("ShaderNodeVolumeAbsorption")
    absorb.inputs["Density"].default_value = (1 - albedo) * extinction
    absorb.inputs["Color"].default_value = (0, 0, 0, 1)
    add = nodes.new("ShaderNodeAddShader")
    links.new(scatter.outputs[0], add.inputs[0])
    links.new(absorb.outputs[0], add.inputs[1])
    links.new(add.outputs[0], output.inputs["Volume"])
    print("Forest air", VOLUME, flush=True)


def use_camera_air(s):
    # Removing just the object leaves an orphan mesh. Its volume-only
    # material has no surface for the distance shader to wrap.
    bpy.data.meshes.remove(s.objects["cycles_air"].data, do_unlink=True)
    sky = next(n for n in s.world.node_tree.nodes if n.type == "TEX_ENVIRONMENT")
    camera_air(sky.image)


def camera_air(sky_image):
    air = scene.haze_group("FFFFFF", HAZE["visibility_m"])
    nodes = air.nodes
    # Extinction affects the camera leg only. A surface in shade gets real bounce.
    mix = next(n for n in nodes if n.type == "MIX_SHADER")
    factor = nodes.new("ShaderNodeMath")
    factor.operation = "MULTIPLY"
    air.links.new(mix.inputs[0].links[0].from_socket, factor.inputs[0])
    air.links.new(nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], factor.inputs[1])
    air.links.new(factor.outputs[0], mix.inputs[0])
    # Match air_before in environment.wgsl. Extinction starts at the eye.
    # The new light comes from the sky behind this ray. Near the trees
    # only the horizon gaps admit light. Distant air sees the whole sky.
    radiance = next(n for n in nodes if n.type == "EMISSION")
    incoming = nodes.new("ShaderNodeNewGeometry").outputs["Incoming"]
    direction = nodes.new("ShaderNodeVectorMath")
    direction.operation = "SCALE"
    direction.inputs["Scale"].default_value = -1
    air.links.new(incoming, direction.inputs[0])
    behind = nodes.new("ShaderNodeTexEnvironment")
    behind.image = sky_image
    air.links.new(direction.outputs[0], behind.inputs[0])
    air.links.new(behind.outputs[0], radiance.inputs[0])
    sky_share = nodes.new("ShaderNodeMath")
    sky_share.operation = "MULTIPLY_ADD"
    sky_share.inputs[1].default_value = 1 - HAZE["haze_light"]
    sky_share.inputs[2].default_value = HAZE["haze_light"]
    air.links.new(factor.inputs[0].links[0].from_socket, sky_share.inputs[0])
    air.links.new(sky_share.outputs[0], radiance.inputs[1])
    for m in bpy.data.materials:
        if m.users and m.use_nodes:
            if m.name in CUTOUTS:
                # Only solid parts of each spray can end a camera ray.
                tree = m.node_tree
                cut = tree.nodes["Material Output"].inputs[0].links[0].from_node
                node = tree.nodes.new("ShaderNodeGroup")
                node.node_tree = air
                tree.links.new(cut.inputs[2].links[0].from_socket, node.inputs[0])
                tree.links.new(node.outputs[0], cut.inputs[2])
            else:
                scene.through_haze(m, air)


def shoot(s, path, width, samples, name):
    eye, target, fov = CAMERAS[name]
    camera.shoot(s, path, width, samples, eye, Vector(target) - Vector(eye), fov)
