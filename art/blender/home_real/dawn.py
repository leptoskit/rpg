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
EV = 11.5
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
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")
