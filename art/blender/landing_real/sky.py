"""Render the exact world at unity exposure into a linear equirectangular EXR."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio

here = Path(__file__).resolve().parent
sys.path[:0] = [str(here), str(here.parent)]
import frame
from handover import SUN_COLOUR, SUN_POWER


def bake(out):
    """Reset the scene and write the sky and its incident light to out."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 1
    s.cycles.use_denoising = False
    frame.lighting(s)
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.rotation_euler = frame.direction(0, 0).to_track_quat("-Z", "Y").to_euler()
    s.camera.data.type = "PANO"
    s.camera.data.panorama_type = "EQUIRECTANGULAR"
    s.render.resolution_percentage = 100
    s.render.resolution_x = 2048
    s.render.resolution_y = 1024
    s.render.image_settings.file_format = "OPEN_EXR"
    s.render.image_settings.color_depth = "16"
    s.render.filepath = str(out / "cycles_sky.exr")
    bpy.ops.render.render(write_still=True)

    # Integrate cosine-weighted incident radiance over the upward hemisphere.
    # The equirectangular pixel solid angle shrinks with cos(elevation).
    pixels = oiio.ImageBuf(s.render.filepath).get_pixels(oiio.FLOAT)
    height, width = pixels.shape[:2]
    theta = (np.arange(height // 2) + 0.5) * np.pi / height
    weight = np.cos(theta) * np.sin(theta) * 2 * np.pi**2 / (width * height)
    sky = (pixels[: height // 2, :, :3].sum(axis=1, dtype=np.float64) * weight[:, None]).sum(axis=0)
    sun = SUN_POWER * np.array(SUN_COLOUR)
    luminance = np.array([0.2126, 0.7152, 0.0722])
    meter = {
        "sky_horizontal_rgb": sky.tolist(),
        "sun_normal_rgb": sun.tolist(),
        "sun_to_sky_ratio": float((sun @ luminance) / (sky @ luminance)),
    }
    (out / "irradiance.json").write_text(json.dumps(meter, indent=2) + "\n")


if __name__ == "__main__":
    bake(Path(sys.argv[sys.argv.index("--") + 1]))
