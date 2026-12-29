"""Bench hand-off. All vectors here use glTF coordinates, +Y up and -Z forward."""

import json
import math


def gltf(v):
    x, y, z = v
    return [x, z, -y]


EYE = (0, 0, 1.34)
PITCH = 5.5
FOV = math.degrees(2 * math.atan(468 / 1280))
SUN = 8.5
ELEV = 5.0
EDGE_EYE = (-0.861, 22.88, 0.585)
EDGE_TARGET = (-0.128, 24.36, -1.052)
EDGE_FOV = 42.0
EXPOSURE = 0.50
LOOK = "AgX - Medium High Contrast"
SUN_COLOUR = (1.0, 0.652, 0.262)
SUN_POWER = 11.55
SKY_POWER = 1.94
SPECULAR = {"dry": 0.034, "wet": 0.65}
WET_ROUGHNESS = 0.258
WET_COLOUR = [0.77, 0.72, 0.65]
GROUND_RESPONSE = {"specular": SPECULAR, "wet_roughness": WET_ROUGHNESS, "wet_colour": WET_COLOUR}
TRANSLUCENCY = {"spent leaves": 0.12, "dried palm": 0.395, "dry litter": 0.16, "wax leaf": 0.65, "backlit leaves": 0.42}
SPECULAR_EXTENSION = "KHR_materials_specular"


def specular_factor(mat):
    """Weight of the Principled lobe in the Cycles surface mix."""
    if "ground" in mat.get("extras", {}):
        return SPECULAR["dry"]
    return 1 - TRANSLUCENCY.get(mat["name"].removesuffix(" PBR"), 0)


def specular(doc):
    for mat in doc["materials"]:
        strength = specular_factor(mat)
        if strength < 1:
            mat.setdefault("extensions", {})[SPECULAR_EXTENSION] = {"specularFactor": strength}
    doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), SPECULAR_EXTENSION})


def write(out):
    model = "landing_lod0.glb"
    wide = "cycles_wide.png"
    edge = "cycles_waterline.png"
    a, h, p = map(math.radians, (SUN, ELEV, PITCH))
    data = {
        "model": model,
        "cameras": {
            "wide": {
                "eye": gltf(EYE),
                "target": [0, EYE[2] - math.tan(p) * 6, -6],
                "fov_degrees": FOV,
                "target_image": "../targets/target_01-landing.png",
                "cycles_image": wide,
            },
            "waterline": {
                "eye": gltf(EDGE_EYE),
                "target": gltf(EDGE_TARGET),
                "fov_degrees": EDGE_FOV,
                "target_image": "../targets/target_02-waterline.png",
                "cycles_image": edge,
            },
        },
        "sun": {
            "direction_to_sun": [math.sin(a) * math.cos(h), math.sin(h), -math.cos(a) * math.cos(h)],
            "colour": SUN_COLOUR,
            "power_cycles": SUN_POWER,
            **json.loads((out / "irradiance.json").read_text()),
            "angle_degrees": 0.48,
        },
        "sky": {
            "file": "cycles_sky.exr",
            "projection": "equirectangular",
            "rotation_degrees": 0,
            "centre_direction": [0, 0, -1],
            "strength": 1,
            "world_strength_in_file": SKY_POWER,
        },
        "exposure_ev": EXPOSURE,
        "view_transform": "AgX",
        "look": LOOK,
        "water": {
            "height": -0.82,
            "outline_xz": [[-110, 25], [110, 25], [110, -155], [-110, -155]],
            "clip": "Intersect with the bank and subtract the dugout interiors.",
        },
        "not_in_export": [
            "Scale figures, characters and their tools",
            "Reference creek, pools and ripples",
            "Camera haze and environment lighting",
            "Continuous ground material blend and leaf transmission",
        ],
        "terrain": "ground.json",
    }
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")
