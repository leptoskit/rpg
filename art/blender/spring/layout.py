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

# Still water, just below the end of the path. It is one sheet at one level, which is also all the engine draws.
WATER = -0.14
# The stones go off to the right of the path, to land beside the ferns where the goat waits.
STONES_TURN = math.radians(24)
# The spring comes up in the deep of the pool. The pool reaches round the right of the shy leaves to the end of
# the path, where the stones cross its shallow near arm, and it runs out under the thicket on the right. So the
# leaves stand on a low tongue of dry ground that comes in from the left, and the goat keeps her feet dry between
# her spots. Each point of an arm is (x, y, half the water's width), and each arm has its own depth.
NEAR = [(-2.2, 3.25, 0.7), (-1.2, 3.2, 1.35), (0.0, 3.2, 1.7), (1.4, 3.2, 1.72), (3.0, 3.3, 1.75)]
RIGHT = [(3.0, 3.3, 1.75), (3.45, 5.0, 1.5), (3.3, 7.0, 1.5), (2.2, 8.8, 2.0), (0.6, 9.9, 2.2), (-1.0, 10.6, 2.4)]
OUT = [(3.4, 2.6, 1.3), (5.0, 1.9, 0.8), (6.8, 0.8, 0.6), (9.5, -0.8, 0.55), (12.5, -2.5, 0.5)]
ARMS = [(NEAR, 0.13), (RIGHT, 0.34), (OUT, 0.15)]
DEEP = 0.9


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


def _points(x, y):
    return np.stack([np.ravel(x), np.ravel(y)], 1).astype(float)


def wet(x, y):
    """How far inside the pool, and inside its arms, each point is, in metres. Less than 0 is dry."""
    p = _points(x, y)
    off = p - POOL
    pool = pool_edge(np.arctan2(off[:, 1], off[:, 0])) - np.linalg.norm(off, axis=1)
    arms = np.maximum.reduce([_chain(p, chain) for chain, _ in ARMS])
    return pool.reshape(np.shape(x)), arms.reshape(np.shape(x))


def ground(x, y):
    """The height of the earth, and of the bed under the water.

    The place is a hollow: the path comes down a metre to the water over its last eight, and every bank rises as
    it leaves the water. The bank has a lip, so the waterline is sharp.
    """
    p = _points(x, y)
    pool, arms = (each.ravel() for each in wet(x, y))
    deep = (0.05 + (DEEP - 0.05) * smoothstep(0, 2.3, pool)) * (pool > 0)
    for chain, depth in ARMS:
        inside = _chain(p, chain)
        deep = np.maximum(deep, (0.04 + (depth - 0.04) * smoothstep(0, 0.5, inside)) * (inside > 0))
    dry = -np.maximum(pool, arms)
    bank = 0.03 + 0.08 * smoothstep(0, 0.5, dry) + 1.05 * smoothstep(0.8, 10.5, dry)
    return np.where(dry < 0, WATER - deep, WATER + bank).reshape(np.shape(x))


# --- The ground he can walk on ---------------------------------------------

# The path comes in from the bend, and goes on towards the Shed behind it.
_back = MAP.spots["shed_turn"] - BEND
PATH = [tuple(BEND + _back / np.linalg.norm(_back) * 9.0), tuple(BEND), (0.0, 1.5)]
# The edge of the open ground, clockwise from the left of the path's mouth. The thicket stands along it.
GLADE = [
    (-1.35, -4.8),
    (-2.6, -3.6),
    (-4.2, -2.2),
    (-5.6, -0.6),
    (-6.6, 0.8),
    # A pocket behind the silk-cotton, where the goat grazes at `far_bank`.
    (-8.2, 1.5),
    (-10.2, 1.6),
    (-12.0, 2.6),
    (-12.8, 4.4),
    (-12.3, 6.4),
    (-10.6, 7.9),
    (-8.6, 8.9),
    (-7.6, 10.2),
    (-7.0, 12.0),
    (-5.6, 13.6),
    (-3.4, 14.4),
    (-0.8, 14.3),
    (1.6, 13.5),
    (3.6, 11.9),
    (4.9, 9.7),
    (5.6, 7.6),
    (5.8, 5.5),
    (5.6, 3.4),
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

# The buttressed silk-cotton stands between the path and the tongue, a step from the path, with roots in the
# near arm of the pool. The goat's line from the shy leaves to the far bank passes behind it.
SILK_COTTON = (-3.6, 3.2)
SILK_COTTON_RADIUS = 0.62
# Its roots: (heading in degrees, clockwise from +Y, and how far out it runs). The long ones go to the water and
# towards the path. The short ones leave the goat's line clear.
ROOTS = [(10, 1.2), (62, 2.0), (105, 2.5), (150, 2.3), (200, 1.7), (255, 1.8), (310, 1.3)]
# Oil palms: (x, y, height, the heading it leans to). The first is the drawing's, young, on the pool's far bank.
PALMS = [(1.2, 13.9, 4.6, 200), (7.6, 6.0, 7.5, 265), (-9.4, 10.6, 8.5, 130)]
# Trunks in and just behind the edge, at different depths: (x, y, radius, height, whether lianas hang on it).
# With the saplings they screen the pocket, so that the room is close: about twelve metres across.
TRUNKS = [
    (-6.3, 1.5, 0.22, 21, True),
    (-7.0, 3.5, 0.16, 17, False),
    (-6.4, 6.7, 0.26, 23, True),
    (-7.7, 10.0, 0.20, 19, False),
    (5.5, 6.6, 0.30, 24, True),
    (5.2, 10.2, 0.20, 18, False),
    (5.8, 4.2, 0.18, 16, False),
    (-1.6, 14.3, 0.34, 25, True),
    (3.5, 12.7, 0.22, 20, False),
    (3.0, -2.3, 0.20, 19, False),
    (-3.0, -2.7, 0.15, 15, False),
    (-9.0, 8.6, 0.24, 22, False),
]
# Saplings between them: (x, y, height).
SAPLINGS = [
    (-5.6, 0.6, 3.4),
    (-6.7, 2.5, 4.6),
    (-7.4, 4.3, 3.0),
    (-5.9, 7.7, 4.2),
    (-7.2, 6.0, 5.0),
    (-6.9, 11.6, 3.8),
    (5.3, 8.3, 4.4),
    (5.4, 2.6, 3.2),
    (4.6, 11.0, 3.6),
    (0.2, 14.2, 4.0),
    (-4.2, 14.2, 3.4),
    (2.3, -2.9, 3.0),
    (-2.2, -3.3, 2.6),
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
# Where it reaches the ground, and half the size of each patch along the sun's way and across it. The big one
# is on the shy leaves and the bank behind them. The small ones are on the far water and on the silk-cotton's
# roots, so that the view has depth and the water glints.
FLECKS = [((-0.7, 6.6), (2.3, 1.7)), ((0.9, 10.7), (0.9, 0.7)), ((-2.1, 2.5), (0.85, 0.6)), ((3.6, 6.2), (0.5, 0.4))]
SUNLIT = FLECKS[0][0]
CANOPY = 13.0


def to_sun():
    """The way to the sun, in the Spring's own frame."""
    b, h = math.radians(SUN_BEARING), math.radians(SUN_HEIGHT)
    east_north = np.array([math.sin(b), math.cos(b)]) * math.cos(h)
    return np.array([east_north @ MAP.right, east_north @ MAP.forward, math.sin(h)])


def gaps():
    """Where the sun comes through the crowns, for each patch: the middle of the gap, and half its size."""
    sun = to_sun()
    return [(np.array(at) + sun[:2] / sun[2] * CANOPY, half) for at, half in FLECKS]


# --- Where to look from ----------------------------------------------------

# The game's camera, from `crates/rpg_game/src/camera.rs`: at his ear, over his right shoulder.
EAR, PITCH, BEHIND, ASIDE, LENS, DOWN = 1.15, -0.07, 2.7, 0.6, 0.366, -0.6
# He has no kneeling clip yet. On his knees he is about 0.8 m high, and his ear this far from the ground.
KNEELING, KNEELING_EAR = 0.8, 0.68
GAME_FOV = math.degrees(2 * math.atan(LENS))
# The drawing's lens is 28 mm on a frame 20.25 mm high.
TARGET_FOV = math.degrees(2 * math.atan(10.125 / 28))


def height(at):
    return float(ground(*np.asarray(at, float)[:2]))


def behind(at, toward, pitch=PITCH, floor=None, ear=EAR):
    """The game's camera for a boy who stands at `at` and faces `toward`. `floor` is what he stands on, if not earth."""
    at, toward = np.asarray(at, float), np.asarray(toward, float)
    way = (toward - at) / np.linalg.norm(toward - at)
    right = np.array([way[1], -way[0]])
    floor = height(at) if floor is None else floor
    pivot = np.array([*(at + right * ASIDE), floor + ear + BEHIND * PITCH])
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
    views["kneel"] = behind(*places["kneel"], pitch=DOWN, ear=KNEELING_EAR)
    views["stone"] = behind(*places["stone"], floor=stone(2, stones)[2])
    # He turns on the bank between the last stone and the leaves.
    centre = (MAP.spots["fern_bank"] + MAP.leaves[1]) / 2
    eye = np.array([*centre, height(centre) + EAR])
    for degrees in range(0, 360, 60):
        a = math.radians(degrees)
        look = np.array([math.sin(a), math.cos(a), math.tan(PITCH)])
        views[f"turn_{degrees:03}"] = {"eye": eye, "target": eye + look, "fov_degrees": GAME_FOV}
    return views
