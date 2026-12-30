"""Map coordinates until the final translation to the Home origin."""

import json
import math
import tomllib
from pathlib import Path

import numpy as np

VILLAGE = tomllib.loads((Path(__file__).resolve().parents[3] / "content/places/village.toml").read_text())
AT = {item["id"]: item["at"] for group in ("landmark", "spot", "thing") for item in VILLAGE[group] if "at" in item}
ORIGIN = np.array([*AT["home"], 0.0])
HEIGHT = 1.30
WEST = AT["painted_wall"][0]
RIDGE = AT["home_roof"]
CAMERAS = {
    "arrive": ((54.65, 109.24, 0.99), (67, 113.94, 1.55), 43),
    "wall": ((64.06, 119.36, 1.27), (67, 116.61, 0.845), 35),
}


def local(p):
    return np.array(p) - ORIGIN


def gltf(p):
    x, y, z = local(p)
    return [x, z, -y]


def join(path):
    data = json.loads(path.read_text())
    points = np.array(data["vertices"])
    normals = np.array(data["normals"])
    if (
        points.shape != (53, 3)
        or not np.all(points[:, 0] == 62)
        or not np.array_equal(points[:, 1], np.arange(104, 130.5, 0.5))
        or normals.shape != points.shape
    ):
        raise ValueError("Expected the Landing edge from (62,104) to (62,130)")
    points[:, 2] -= HEIGHT
    slope = np.hypot(np.maximum(abs(points[1:, 2]), abs(points[:-1, 2])) / 1.5, np.diff(points[:, 2]) / 0.5)
    maximum = math.degrees(math.atan(max(slope)))
    if maximum > 20:
        raise ValueError(f"Ramp too steep: {maximum} degrees")
    print(f"Join: {len(points)} points, max slope {maximum:.2f} degrees")
    return points, normals


def placement():
    return {
        "origin_xy": ORIGIN[:2].tolist(),
        "height_above_landing_m": HEIGHT,
        "axes": ["east", "up", "south"],
        "seam_x": 62,
        "anchors": {
            key: gltf([*AT[key], 0][:3])
            for key in (
                "painted_wall",
                "low_wall",
                "bare_wall",
                "mark_with_ears",
                "mark_that_wanders",
                "wall_clay",
                "west_wall",
                "wall_beside_mum",
                "door_end_of_the_wall",
                "bare_end_of_the_wall",
                "wall_beside_him",
                "under_the_paint",
                "end_of_the_wall",
                "home_roof",
                "roof_edge",
                "roof_corner",
                "roof_back",
                "under_the_roof",
                "home_clay",
                "home_west",
                "home_south_east",
                "home_south_west",
                "behind_home",
                "grey_hen",
                "brown_hen",
                "last_turn",
            )
        },
    }
