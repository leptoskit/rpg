"""One light table for Home's two views, in village axes."""

import json
import math

from kit import srgb
from mathutils import Vector
from survey import CAMERAS, gltf

SUN = Vector((0.91, -0.415, 0)).normalized() * math.cos(math.radians(4))
SUN.z = math.sin(math.radians(4))
LIGHT = {"zenith": "8FA6B8", "horizon": "F2D3B8", "cloud": "CFC5C6", "bounce": 1, "fill": 1}
COLOUR = srgb("FFC9A0")
LUMA = [0.2126, 0.7152, 0.0722]
LUX = 2170
POWER = 9500 / (LUX * (COLOUR @ LUMA))
# The dawn table meters open ground. Expose both cameras for the shaded face.
EV = 9.1
EXPOSURE = math.log2(LUX / 1.2) - EV
LOOK = "AgX - Medium High Contrast"


def write(out, model):
    data = {
        "model": model,
        "cameras": {
            k: {"eye": gltf(a), "target": gltf(b), "fov_degrees": f, "target_image": f"../target_home_{k}.png"}
            for k, (a, b, f) in CAMERAS.items()
        },
        "sun": {
            "direction_to_sun": [SUN.x, SUN.z, -SUN.y],
            "colour": COLOUR.tolist(),
            "angle_degrees": 0.53,
            "power_cycles": POWER,
            "sun_to_sky_ratio": 9500 / 4000,
            "normal_lux": 9500,
            "elevation_degrees": 4,
        },
        "sky": {
            "file": "cycles_sky.exr",
            "horizontal_lux": 4000,
            "draw": dict(
                **{k: srgb(LIGHT[k]).tolist() for k in ("zenith", "horizon", "cloud")},
                zenith_height=0.55,
                blend=0,
                glow=[0, 0, 0],
                ground=[0.23, 0.111, 0.062],
                visibility=400,
                haze_light=0.08,
            ),
        },
        "ev100": EV,
        "exposure_ev": EXPOSURE,
        "view_transform": "AgX",
        "look": LOOK,
        "local_exposure": False,
    }
    if model != "home_grey.glb":
        data["terrain"] = "ground.json"
        data["placement"] = "placement.json"
        for name, cam in data["cameras"].items():
            cam["cycles_image"] = f"cycles_{name}.png"
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")


def bake(out):
    """Meter the visible equirectangular sky before lighting any surfaces."""
    import bpy
    import numpy as np
    import OpenImageIO as oiio
    import scene

    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    s.world = scene.sky(LIGHT)
    bpy.ops.object.camera_add()
    cam = s.camera = bpy.context.object
    cam.rotation_euler = Vector((0, 1, 0)).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "PANO"
    cam.data.panorama_type = "EQUIRECTANGULAR"
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 1024, 512, 100
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.filepath = str(out / "cycles_unit.exr")
    bpy.ops.render.render(write_still=True)
    pixels = oiio.ImageBuf(s.render.filepath).get_pixels(oiio.FLOAT)[:, :, :3]
    h, w = pixels.shape[:2]
    theta = (np.arange(h // 2) + 0.5) * np.pi / h
    weights = np.cos(theta) * np.sin(theta) * 2 * np.pi**2 / (w * h)

    def lux(rgb):
        return float(weights @ rgb[: h // 2].sum(axis=1, dtype=np.float64) @ LUMA) * LUX

    pixels[h // 2 :] = [0.23, 0.111, 0.062]
    pixels *= 4000 / lux(pixels)
    path = str(out / "cycles_sky.exr")
    buf = oiio.ImageBuf(np.ascontiguousarray(pixels))
    if not buf.write(path, oiio.HALF):
        raise RuntimeError(buf.geterror())
    measured = lux(oiio.ImageBuf(path).get_pixels(oiio.FLOAT))
    print("Home dawn sky", measured, "lux")
    if not np.isfinite(measured) or abs(measured - 4000) > 2:
        raise ValueError("Sky outside dawn table")


def render(out, args):
    import bpy
    from place import camera, sheets
    from survey import local

    s = camera.settings(args.gpu, EXPOSURE, LOOK)
    s.cycles.transparent_max_bounces = 48
    bpy.ops.object.light_add(type="SUN")
    lamp = bpy.context.object
    lamp.rotation_euler = SUN.to_track_quat("Z", "Y").to_euler()
    lamp.data.energy = POWER
    lamp.data.color = COLOUR
    lamp.data.angle = math.radians(0.53)
    s.world = bpy.data.worlds.new("Daybreak")
    s.world.use_nodes = True
    tree = s.world.node_tree
    tex = tree.nodes.new("ShaderNodeTexEnvironment")
    tex.image = bpy.data.images.load(str(out / "cycles_sky.exr"))
    tree.links.new(tex.outputs[0], tree.nodes["Background"].inputs[0])
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    for name in args.views:
        eye, at, fov = CAMERAS[name]
        raw = out / f"cycles_{name}_plain.png"
        camera.shoot(s, raw, args.width, args.samples, local(eye), Vector(at) - Vector(eye), fov)
        sheets.compare(
            out,
            raw,
            f"cycles_{name}",
            out.parent / f"target_home_{name}.png",
            f"CYCLES    /    HOME    /    {name.upper()}",
        )
