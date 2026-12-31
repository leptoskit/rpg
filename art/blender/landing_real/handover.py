"""Bench hand-off. All vectors here use glTF coordinates, +Y up and -Z forward."""

import json
import math
import struct
from pathlib import Path

import turn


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
GROUND_NORMAL_SCALE = 0.39
BANK_SCAN = "brown_mud"
BANK_RELIEF = "brown_mud_03"
# Mean sRGB of the dry, compacted dust before wear and water.
CLAY_TINT = [0.623, 0.476, 0.396]
# What each material is to the game's camera. Ground is the land itself, which the camera stays above. Solid
# stops it. Brush hides nothing from far off, but may not cross the lens. A net is looked through from far off
# as well, and the lens is kept out of its meshes. Debris lies underfoot or moves, and the camera takes no
# notice of it.
CAMERA = {
    "ground": (
        "creek shelf",
        "deep green",
        "inland clay",
        "landing_ground",
    ),
    "solid": (
        "blackened dugout",
        "branch bark",
        "bush mango bark",
        "dried palm",
        "earth courses",
        "hewn wood",
        "oil palm trunk",
        "palm bark",
        "palm stacks",
        "stripped poles",
        "tidal bark",
        "veranda",
        "waterlogged stakes",
        "working timber",
    ),
    "brush": (
        "backlit leaves",
        "creek crowns",
        "creek leaves",
        "gable leaves",
        "palm leaflets",
        "tree profiles",
        "wax leaf",
    ),
    "net": ("tied meshes",),
    "debris": (
        "clods",
        "mango skin",
        "new fibres",
        "oil fruit",
        "palm cord",
        "petioles",
        "spear wood",
        "spent leaves",
        "split cane",
        "twisted raffia",
    ),
}


# Nodes that are not what their material is, by their names before Blender's `.001`. The roof's loose ends
# are dried palm like the thatch above them, and the stems of the sprays and the forks over the creek are bark
# no thicker than a finger. The basket on the verge is hewn wood, and stands where the camera crosses the path.
EXCEPTIONS = {
    "brush": (
        "eave fringe",
        "gable spray stems",
        "overhanging forks",
        "palm undersides",
        "palm verge",
        "rear spray stems",
    ),
    "debris": ("verge_basket_path",),
}


def classes(materials):
    """Every material's own name with what it is to a camera. One that nobody has classed stops the build."""
    kinds = {name: kind for kind, names in CAMERA.items() for name in names}
    found = {}
    for material in materials:
        name = material["name"]
        # Each ground tile has a material of its own, for its normals.
        plain = "landing_ground" if name.startswith("landing_ground_") else name.removesuffix(" PBR")
        if plain not in kinds:
            raise ValueError(f"Say what {name!r} is to a camera in handover.CAMERA: {', '.join(CAMERA)}")
        found[name] = kinds[plain]
    return found


def family(name):
    """A node's name without the number Blender gives a second object of that name."""
    stem, dot, number = name.rpartition(".")
    return stem if dot and number.isdigit() else name


def exceptions(document):
    """Each node that is not what its material is, by its own name. A rule that names no node, or says
    what the material says already, stops the build: it would be a rule about a model that has changed."""
    kinds = {name: kind for kind, names in EXCEPTIONS.items() for name in names}
    by_material = classes(document["materials"])
    found, idle = {}, set(kinds)
    for node in document["nodes"]:
        kind = kinds.get(family(node["name"]))
        if kind is None or "mesh" not in node:
            continue
        own = {
            by_material[document["materials"][part["material"]]["name"]]
            for part in document["meshes"][node["mesh"]]["primitives"]
        }
        if own == {kind}:
            raise ValueError(f"{node['name']!r} is {kind} by its material already. Drop it from handover.EXCEPTIONS")
        found[node["name"]] = kind
        idle.discard(family(node["name"]))
    if idle:
        raise ValueError(f"No node is named {sorted(idle)}. Mend handover.EXCEPTIONS")
    return dict(sorted(found.items()))


def write(out, trunks):
    """Write the guide beside the finished level 0. `trunks` is what `trunks.measure` found in that model."""
    model = "landing_lod0.glb"
    with (out / model).open("rb") as f:
        f.seek(12)
        (size,) = struct.unpack("<I", f.read(4))
        f.seek(20)
        doc = json.loads(f.read(size))
    stool = next(n["translation"] for n in doc["nodes"] if n["name"] == "stool")
    block = next(n["translation"] for n in doc["nodes"] if n["name"] == "trunk")
    wide = "cycles_wide.png"
    edge = "cycles_waterline.png"
    a, h, p = map(math.radians, (SUN, ELEV, PITCH))
    data = {
        "model": model,
        "cameras": {
            **dict(turn.cameras(stool)),
            **dict(turn.workshop(block)),
            **json.loads(Path(__file__).with_name("film-cameras.json").read_text())["cameras"],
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
            "draw": {
                "zenith": [0.15, 0.2384, 0.4233],
                "horizon": [1, 0.624, 0.2542],
                "zenith_height": 0.192,
                "cloud": [0.9047, 0.5711, 0.3325],
                "blend": 0,
                "glow": [1, 0.49, 0.063],
                "ground": [0.2, 0.16, 0.11],
                "visibility": 2810,
                "haze_light": 0.3,
            },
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
            # Tidal optics and the four floating hulls at this waterline.
            "draw": json.loads(Path(__file__).with_name("creek.json").read_text()),
            "outline_xz": [[-110, 25], [110, 25], [110, -155], [-110, -155]],
            "clip": "Intersect with the bank and subtract the dugout interiors.",
        },
        "not_in_export": [
            "Scale figures, characters and their tools",
            "Reference creek, pools and ripples",
            "Camera haze and environment lighting",
        ],
        "terrain": "ground.json",
        # Trunks within reach of the walk. `at` is the foot of the trunk, straight below its middle at
        # chest height. `radius` is measured there. `roots` is as far from `at` as any root stands below
        # a metre, stilt roots and roots hanging from the limbs included: an obstacle that wide holds them all.
        "trunks": trunks,
        # What the camera may pass through, for every material in the model by its name there.
        "materials": classes(doc["materials"]),
        # The nodes that are something else than their material, each by its name there.
        "nodes": exceptions(doc),
    }
    (out / "look.json").write_text(json.dumps(data, indent=2) + "\n")
