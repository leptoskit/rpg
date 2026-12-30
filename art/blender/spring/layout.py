"""Where the Spring is, in its own metres: +Y looks along the path as he arrives, +X is to his right, +Z is up.

The village's map fixes the end of the path, the first stepping stone, the shy leaves, the pool and the spots the
goat walks to. They are read from it here, and never typed again. Everything else is built round them.
"""

import math
import tomllib
from itertools import pairwise
from pathlib import Path

import numpy as np

VILLAGE = Path(__file__).resolve().parents[3] / "content/places/village.toml"


def smoothstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


class Map:
    """The village's points, turned into the Spring's own frame."""

    def __init__(self, path=VILLAGE):
        doc = tomllib.loads(path.read_text())
        spots = {s["id"]: s for s in doc["spot"]}
        things = {t["id"]: t for t in doc["thing"]}
        self.origin = np.array(spots["spring_edge"]["at"], float)
        bend = np.array(spots["path_bend"]["at"], float)
        self.forward = (self.origin - bend) / np.linalg.norm(self.origin - bend)
        self.right = np.array([self.forward[1], -self.forward[0]])
        # Degrees from north through east, as the map gives the Landing's.
        self.bearing = math.degrees(math.atan2(self.forward[0], self.forward[1])) % 360
        self.spots = {key: self.local(spot["at"]) for key, spot in spots.items()}
        self.reach = {key: spot.get("radius", 0) for key, spot in spots.items()}
        self.things = {key: self.local(thing["at"]) for key, thing in things.items() if "at" in thing}
        (patch,) = (p for p in doc["patch"] if p["id"] == "leaf_patch")
        self.leaves = self.local(patch["leaves"])
        (pool,) = (o for o in doc["obstacle"] if o["name"] == "the pool")
        self.pool, self.too_deep = self.local(pool["circle"][:2]), pool["circle"][2]
        # Where the leaf he floats goes: in at the bank, out to the middle, and ashore again.
        leaf = things["fallen_leaf"]
        afloat = np.array(leaf["at"][:2]) + leaf["shows"]["floating"][0]["moved"][:2]
        drifts = [c["at"] for c in doc["change"] if c.get("on") == "fallen_leaf" and "at" in c]
        self.voyage = self.local([afloat, *drifts])

    def local(self, east_north):
        p = np.asarray(east_north, float)[..., :2] - self.origin
        return np.stack([p @ self.right, p @ self.forward], -1)

    def village(self, xy):
        xy = np.asarray(xy, float)
        return self.origin + xy[..., :1] * self.right + xy[..., 1:2] * self.forward


MAP = Map()
END = MAP.spots["spring_edge"]  # (0, 0): where the path ends, and where he arrives.
BEND = MAP.spots["path_bend"]
STONES = MAP.things["stepping_stones"]
POOL = MAP.pool

# --- The water -----------------------------------------------------------

# Still water, below the end of the path. The engine draws one level of water, so pool, ford and channel share it.
WATER = -0.145
# The stones go off to the right of the path, to land beside the ferns where the goat waits.
STONES_TURN = math.radians(24)
# The spring comes up in the pool. It runs out down the right of the shy leaves, spreads over the end of the path,
# where the stones cross it, and leaves under the thicket on the right. So the leaves, the ferns and the far bank
# are one piece of dry ground, and the goat keeps her feet dry. Each point is (x, y, half the water's width).
CHANNEL = [(-0.9, 9.3, 0.9), (0.9, 8.3, 0.62), (2.3, 7.0, 0.55), (2.95, 5.6, 0.6), (3.0, 4.3, 0.8), (3.0, 3.1, 1.45)]
FORD = [
    (-2.6, 3.3, 0.55),
    (-1.4, 3.2, 1.25),
    (0.0, 3.2, 1.7),
    (1.4, 3.2, 1.72),
    (3.0, 3.1, 1.45),
    (4.6, 2.2, 0.9),
    (6.6, 0.9, 0.65),
    (9.5, -0.8, 0.55),
    (12.5, -2.5, 0.5),
]
SHALLOW, DEEP = 0.13, 0.9


def _chain(p, chain):
    """How far inside a run of water each point is. Less than 0 is dry."""
    chain = np.asarray(chain, float)
    best = np.full(len(p), -np.inf)
    for a, b in pairwise(chain):
        along = np.clip((p - a[:2]) @ (b[:2] - a[:2]) / ((b[:2] - a[:2]) @ (b[:2] - a[:2])), 0, 1)
        gap = np.linalg.norm(p - a[:2] - along[:, None] * (b[:2] - a[:2]), axis=1)
        best = np.maximum(best, a[2] + along * (b[2] - a[2]) - gap)
    return best


def pool_edge(angle):
    """How far the pool's waterline is from its middle. It bulges to where the goat comes down to drink."""
    out = MAP.spots["pool_edge"] - POOL
    toward = np.cos(angle - math.atan2(out[1], out[0]))
    return 2.78 + 0.42 * np.clip(toward, 0, 1) ** 2


def wet(x, y):
    """How far inside the pool, and inside the shallows, each point is, in metres. Less than 0 is dry."""
    p = np.stack([np.ravel(x), np.ravel(y)], 1).astype(float)
    off = p - POOL
    pool = pool_edge(np.arctan2(off[:, 1], off[:, 0])) - np.linalg.norm(off, axis=1)
    shallows = np.maximum(_chain(p, CHANNEL), _chain(p, FORD))
    return pool.reshape(np.shape(x)), shallows.reshape(np.shape(x))


def ground(x, y):
    """The height of the earth, and of the bed under the water. The bank has a lip, so the waterline is sharp."""
    pool, shallows = wet(x, y)
    inside = np.maximum(pool, shallows)
    deep = (0.05 + (DEEP - 0.05) * smoothstep(0, 2.3, pool)) * (pool > 0)
    shallow = (0.04 + (SHALLOW - 0.04) * smoothstep(0, 0.5, shallows)) * (shallows > 0)
    dry = -inside
    bank = 0.03 + 0.075 * smoothstep(0, 0.4, dry) + 0.10 * smoothstep(0.4, 3.0, dry) + 0.22 * smoothstep(3, 8, dry)
    return np.where(inside > 0, WATER - np.maximum(deep, shallow), WATER + bank)


# --- The ground he can walk on ---------------------------------------------

# The path comes in from the bend, and goes on towards the Shed behind it.
_back = MAP.spots["shed_turn"] - BEND
PATH = [tuple(BEND + _back / np.linalg.norm(_back) * 9.0), tuple(BEND), (0.0, 1.5)]
# The edge of the open ground, clockwise from the left of the path's mouth. The thicket stands along it.
GLADE = [
    (-1.35, -4.8),
    (-2.5, -3.7),
    (-4.2, -2.7),
    (-6.4, -1.9),
    (-9.5, -0.4),
    (-12.3, 2.3),
    (-13.0, 5.0),
    (-12.0, 7.6),
    (-9.6, 9.8),
    (-8.2, 12.0),
    (-6.6, 14.2),
    (-3.6, 15.4),
    (-0.6, 15.0),
    (1.6, 13.4),
    (3.4, 11.2),
    (5.0, 8.6),
    (5.6, 6.0),
    (5.4, 3.4),
    (4.9, 0.8),
    (3.9, -1.4),
    (2.6, -3.4),
    (1.35, -4.8),
]
HALF_PATH = 1.25


def outline():
    """The whole edge, clockwise: the glade, then down one side of the path, round its end past the bend, and back."""
    far, bend = np.array(PATH[0]), np.array(PATH[1])
    turn = (far - bend) / np.linalg.norm(far - bend)
    side = np.array([-turn[1], turn[0]]) * HALF_PATH
    right = [(HALF_PATH, -8.0), tuple(bend + side), tuple(far + side)]
    left = [tuple(far - side), tuple(bend - side), (-HALF_PATH, -8.0)]
    return np.array([*GLADE, *right, *left])


def rounded(points, rounds=2):
    """A closed line with its corners cut."""
    p = np.asarray(points, float)
    for _ in range(rounds):
        after = np.roll(p, -1, 0)
        p = np.stack([0.75 * p + 0.25 * after, 0.25 * p + 0.75 * after], 1).reshape(-1, 2)
    return p


def within(points, loop):
    """Which points are inside a closed line."""
    x, y = np.asarray(points, float).T
    inside = np.zeros(len(x), bool)
    for (ax, ay), (bx, by) in zip(loop, np.roll(loop, -1, 0), strict=True):
        crosses = (ay > y) != (by > y)
        inside ^= crosses & (x < ax + (y - ay) / np.where(by == ay, 1e-9, by - ay) * (bx - ax))
    return inside


def to_line(points, line, closed=False):
    """The distance from each point to a broken line."""
    p, line = np.asarray(points, float), np.asarray(line, float)
    ends = zip(line, np.roll(line, -1, 0), strict=True) if closed else pairwise(line)
    best = np.full(len(p), np.inf)
    for a, b in ends:
        along = np.clip((p - a) @ (b - a) / max((b - a) @ (b - a), 1e-12), 0, 1)
        best = np.minimum(best, np.linalg.norm(p - a - along[:, None] * (b - a), axis=1))
    return best


# --- What stands on it -----------------------------------------------------

# The buttressed silk-cotton, on the pool's bank with two roots in the water, as the drawing has it. It stands
# 1.5 m or more clear of every straight line the goat walks between her spots.
SILK_COTTON = (-5.9, 6.9)
SILK_COTTON_RADIUS = 0.62
# Its roots: (heading in degrees, clockwise from +Y, and how far out it runs). The long ones go to the water.
ROOTS = [(15, 1.4), (60, 2.3), (108, 2.6), (160, 1.6), (212, 1.9), (268, 1.7), (328, 1.2)]
# Oil palms: (x, y, height, the heading it leans to). The first is the drawing's, young, on the pool's far bank.
PALMS = [(1.5, 13.0, 4.6, 205), (7.0, 5.2, 7.5, 265), (-11.2, 10.4, 8.5, 130)]
# Old trunks in the thicket that the drawing shows: (x, y, radius, height).
TRUNKS = [
    (6.6, 9.4, 0.42, 24),
    (-7.4, 15.4, 0.36, 22),
    (-0.6, 17.0, 0.3, 20),
    (-14.8, 3.6, 0.4, 23),
    (3.6, -3.4, 0.3, 19),
]


def walks():
    """The straight lines the goat and the boy take between the map's spots. Nothing tall may stand on them."""
    spot = MAP.spots
    return [
        [END, spot["far_bank"]],
        [spot["fern_bank"], spot["through_the_leaves"], spot["far_bank"], spot["pool_edge"]],
        [spot["through_the_leaves"], MAP.things["fallen_leaf"], MAP.voyage[0]],
        [MAP.things["fallen_leaf"], spot["pool_edge"]],
    ]


# --- The light -------------------------------------------------------------

# The quest's afternoon, at the season the Landing's sunset fixes: the sun stands 55 degrees up, in the
# south-south-west. That is behind his right shoulder as he arrives.
SUN_BEARING, SUN_HEIGHT = 216.0, 55.0
# One gap in the crowns lets it down on the shy leaves and the bank behind them. `GAP` is half its size.
SUNLIT = (-0.7, 6.6)
CANOPY = 13.0
GAP = (2.3, 1.7)


def to_sun():
    """The way to the sun, in the Spring's own frame."""
    b, h = math.radians(SUN_BEARING), math.radians(SUN_HEIGHT)
    east_north = np.array([math.sin(b), math.cos(b)]) * math.cos(h)
    return np.array([east_north @ MAP.right, east_north @ MAP.forward, math.sin(h)])


def gap():
    """Where the sun comes through the crowns, to land on `SUNLIT`."""
    sun = to_sun()
    return np.array(SUNLIT) + sun[:2] / sun[2] * CANOPY


# --- Where to look from ----------------------------------------------------

# The game's camera, from `crates/rpg_game/src/camera.rs`: at his ear, over his right shoulder.
EAR, PITCH, BEHIND, ASIDE, LENS, DOWN = 1.15, -0.07, 2.7, 0.6, 0.366, -0.6
GAME_FOV = math.degrees(2 * math.atan(LENS))
# The drawing's lens is 28 mm on a frame 20.25 mm high.
TARGET_FOV = math.degrees(2 * math.atan(10.125 / 28))


def height(at):
    return float(ground(*np.asarray(at, float)[:2]))


def behind(at, toward, pitch=PITCH, floor=None):
    """The game's camera for a boy who stands at `at` and faces `toward`. `floor` is what he stands on, if not earth."""
    at, toward = np.asarray(at, float), np.asarray(toward, float)
    way = (toward - at) / np.linalg.norm(toward - at)
    right = np.array([way[1], -way[0]])
    floor = height(at) if floor is None else floor
    pivot = np.array([*(at + right * ASIDE), floor + EAR + BEHIND * PITCH])
    look = np.array([*(way * math.cos(pitch)), math.sin(pitch)])
    return {"eye": pivot - look * BEHIND, "target": pivot + look, "fov_degrees": GAME_FOV}


def stone(i, stones):
    """The middle of the top of a stepping stone. `stones` is the list in the shore pack's `shore_things.json`."""
    c, s = math.cos(STONES_TURN), math.sin(STONES_TURN)
    across, along = stones[i]["at"][0], -stones[i]["at"][1]
    at = STONES + [across * c + along * s, along * c - across * s]
    return np.array([*at, WATER + stones[i]["top"]])


def stands(stones):
    """Where he stands for the pictures, and which way he faces: arriving, at the leaves, on the third stone."""
    leaves = MAP.leaves.mean(0)
    third = stone(2, stones)
    return {
        "arrive": (END, leaves),
        "kneel": (MAP.leaves[1] + [0.62, -0.28], MAP.leaves[1]),
        "stone": (third[:2], stone(3, stones)[:2]),
    }


def cameras(stones):
    """The drawing's camera, the game's three, and a full turn at the leaves."""
    eye = np.array([0.15, -5.4, 0])
    eye[2] = height(eye) + 1.28
    yaw, pitch = math.radians(-4.4), math.radians(-6.1)
    look = np.array([math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)])
    views = {"target": {"eye": eye, "target": eye + look, "fov_degrees": TARGET_FOV}}
    places = stands(stones)
    views["arrive"] = behind(*places["arrive"])
    views["kneel"] = behind(*places["kneel"], pitch=DOWN)
    views["stone"] = behind(*places["stone"], floor=stone(2, stones)[2])
    # He turns on the bank between the last stone and the leaves.
    centre = (MAP.spots["fern_bank"] + MAP.leaves[1]) / 2
    eye = np.array([*centre, height(centre) + EAR])
    for degrees in range(0, 360, 60):
        a = math.radians(degrees)
        look = np.array([math.sin(a), math.cos(a), math.tan(PITCH)])
        views[f"turn_{degrees:03}"] = {"eye": eye, "target": eye + look, "fov_degrees": GAME_FOV}
    return views
