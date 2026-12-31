"""Metres in the Landing's local frame. +Y looks along the approach at bearing 238.5°."""

from math import cos, radians, sin

import landing
import numpy as np
from kit import noise, smoothstep
from place.geometry import link
from village import distance_to

WATER, HIGH, REST = landing.WATER, landing.HIGH, landing.REST
FRONT = (-1.18, 6.16)
POSTS = ((-2.60, 1.94, 0.059), (FRONT[0], 3.47, 0.072), (-0.37, 2.21, 0.052))
GABLES = (FRONT[1], 9.55)
SKEW = 0.49
DAD = (-1.64, 5.66)
BOY = (0, 3.10)
SPEAR = (-1.91, 8.65, -4)
LOG = (-4.75, 16.9, 9)
TRAP = (8.4, 23.8)
STAKE = (4.29, 7.04)
SECOND = (-0.34, 24.33)
PATHS = [
    [(0, -2), (0, 3.1), (-1.64, 5.66)],
    [(-1.64, 5.66), (-1.91, 8.65), (-4.75, 16.9)],
    [(0, 3.1), (1.55, 6.4), (1.98, 8.4)],
]
# Forward tip is +x in canoe space. The mended hull is on shore.
BERTHS = {
    "canoe_long": (3.85, 12.25, -84),
    "canoe_dad": (-2.79, 27.91, -65),
    "canoe_efiong": (2.95, 22.92, 151),
    "canoe_little": (9.23, 17.67, -24),
    "canoe_mended": (-6, 5, 50),
}
CANOES = {key: (pos, {**landing.CANOES[key][1], "thwarts": 2}) for key, pos in BERTHS.items()}
CANOES["canoe_long"][1].update(beam=1.21, depth=0.435, bow=0.36, stern=0.29, thwarts=3)


def forest_front(y):
    """How far west the swept clay goes behind the work area and the log, and whether the forest falls back
    there. No forest ends on a line: it comes forward in thickets and stands back in bays."""
    front = -12.3 + 1.5 * sin(0.37 * y + 1.1) + 0.8 * sin(0.93 * y + 0.4)
    return front, sin(0.55 * y + 2.0) + 0.6 * sin(1.31 * y) > 0.3


def shore(y):
    old = (
        np.interp(
            y,
            [-12, 0, 3, 5, 7, 8.7, 11.3, 15.45, 20, 26, 34, 50],
            [18, 12, 8.6, 6.06, 3.53, 2.09, 1.61, 0.51, -1.3, -2.55, -4.1, -9.2],
        )
        + 0.13 * np.sin(2.45 * y)
        + 0.071 * np.sin(5.22 * y)
    )
    spit = -0.82 - 0.22 * (y - 24) + 0.014 * np.sin(4.1 * y)
    return old + (spit - old) * smoothstep(2.7, 0.95, abs(y - 24))


def swells(x, y):
    p = np.column_stack([x.ravel(), y.ravel(), np.zeros(x.size)])
    return (noise(p, 0.85, 181) * 0.024 + noise(p, 3.1, 78) * 0.009).reshape(x.shape)


def ground(x, y):
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    lumps = swells(x, y)
    lumps *= 1 - 0.73 * smoothstep(2.2, 0.9, abs(y - 24))
    d = shore(y) - x
    beach = (
        WATER
        + 0.047 * smoothstep(-0.33, 0.80, d)
        + 0.292 * smoothstep(0.46, 2.45, d)
        + 0.48 * smoothstep(1.45, 3.74, d)
    )
    whole = beach + np.clip((d + 0.075) * 0.219, -1.15, 0) + lumps
    # Shoal at Efiong's painter. The first 30 cm outboard are only 2 cm deep.
    patch = smoothstep(1.93, 1.23, abs(y - 24.25)) * smoothstep(1.48, 0.54, abs(d))
    shoal = WATER + 0.072 * (d + 0.045) + lumps * 0.17
    return whole * (1 - patch) + shoal * patch


def trodden(x, y):
    return 1 - smoothstep(0.38, 1.45, distance_to(PATHS, np.column_stack([x, y])))


def place_of(name):
    (x, y, angle), spec = CANOES[name]
    if name == "canoe_mended":
        return x, y, float(ground(x, y)) + 0.57, angle, 0, np.pi - 0.05
    if name == "canoe_dad":
        return x, y, WATER - 0.03, angle, -0.077, -0.082
    return x, y, WATER - spec["depth"] * 0.39, angle, 0, 0.02


def nodes(bank):
    x, y, angle = LOG

    def seat(distance):
        return (x + distance * cos(radians(angle)), y + distance * sin(radians(angle)), angle + 90, 0.41)

    # glTF +Z is Blender -Y. The layout angles are measured from Blender
    # +X, hence the quarter turn for figures. Props retain their own axes.
    people = {
        "seat_dad": seat(-0.52),
        "seat_boy": seat(0.46),
        "dad_carve": (*DAD, -73, 0.41),
        "dad_kneel": (-2.16, 6.51, -58, None),
        "path_home": (0, 0, 90, None),
    }
    heights = bank.surface(np.array([p[:2] for p in people.values()]))[0]
    for (name, (px, py, facing, height)), z in zip(people.items(), heights, strict=True):
        node = link(name, None)
        node.location = (px, py, z)
        node.rotation_euler.z = radians(facing + 90)
        if height is not None:
            node["seat_height_m"] = height

    points = {
        "under_net": (*SPEAR[:2], float(ground(*SPEAR[:2])) + REST, SPEAR[2]),
    }
    for key, ((x, y, angle), spec) in CANOES.items():
        r = spec["length"] / 2
        x += r * cos(radians(angle))
        y += r * sin(radians(angle))
        points["mooring_" + key.split("_")[1]] = (x, y, max(WATER, float(ground(x, y))), angle)
    for key, (x, y, z, angle) in points.items():
        node = link(key, None)
        node.location = (x, y, z)
        node.rotation_euler.z = radians(angle)
