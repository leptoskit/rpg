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

EDGE = rounded(outline())  # The edge of the open ground, where the thicket begins.


def spread(low, high, near, far, fine, coarse):
    """Coordinates that are `fine` apart between `near` and `far`, and widen to `coarse` outside."""

    def run(start, end):
        at, step, out = start, fine, []
        while abs(end - at) > 1e-6:
            step = min(step * 1.3, coarse, abs(end - at))
            at += math.copysign(step, end - start)
            out.append(at)
        return out

    core = np.arange(near, far + fine / 2, fine)
    return np.array([*run(near, low)[::-1], *core, *run(core[-1], high)])


def flat(xy, z=0.0):
    xy = np.asarray(xy, float)
    return np.column_stack([xy, np.broadcast_to(z, len(xy))])


def outside(points):
    """How far outside the open ground each point is. Inside it is less than 0."""
    points = np.asarray(points, float)
    away = to_line(points, EDGE, closed=True)
    return np.where(within(points, EDGE), -away, away)


def depth(xy):
    """How far inside the water each point is. On dry ground it is less than 0."""
    pool, shallows = wet(xy[:, 0], xy[:, 1])
    return np.maximum(pool, shallows)


def stations(spacing):
    """Points along the edge of the open ground, and the way out from each."""
    loop = np.vstack([EDGE, EDGE[:1]])
    step = np.diff(loop, axis=0)
    length = np.linalg.norm(step, axis=1)
    total = np.r_[0, np.cumsum(length)]
    along = np.arange(0, total[-1], spacing)
    k = np.searchsorted(total, along, side="right") - 1
    way = step[k] / length[k][:, None]
    # The edge runs clockwise, so the way out is to its left.
    return loop[k] + way * (along - total[k])[:, None], np.column_stack([-way[:, 1], way[:, 0]])


# The buttressed silk-cotton stands between the path and the tongue, a step from the path, with roots in the
# near arm of the pool. The goat's line from the shy leaves to the far bank passes behind it.
SILK_COTTON = (-3.6, 3.2)
SILK_COTTON_RADIUS = 0.62
# Its roots: (heading in degrees, clockwise from +Y, and how far out it runs). The long ones go to the water and
# along the path, and stop short of the stones. The pair on the pool's side is shorter, so that the water shows
# past the tree as he arrives. The short ones face the path's end and leave the goat's line clear: she passes a
# metre and a half from the middle of the tree. The last quarter of a root is a low ridge.
ROOTS = [
    (15, 1.2),
    (44, 1.6),
    (82, 2.1),
    (108, 2.6),
    (135, 2.1),
    (163, 0.7),
    (198, 0.4),
    (232, 0.5),
    (262, 1.2),
    (288, 2.6),
    (325, 1.35),
]
# Oil palms: (x, y, height, the heading it leans to). The first is the drawing's, young, on the pool's far bank.
PALMS = [(1.2, 13.9, 4.6, 200), (7.6, 6.0, 7.5, 265), (-9.4, 10.6, 8.5, 130)]
# Trunks in and just behind the edge, at different depths: (x, y, radius, height, whether lianas hang on it,
# which bark it wears, how many degrees it leans and to which heading, and the height at which it forks, or 0).
# With the saplings they screen the pocket, so that the room is close: about twelve metres across.
PALE, MOSSY, LICHEN = range(3)
TRUNKS = [
    (-6.3, 1.5, 0.22, 21, True, MOSSY, 0, 0, 0),
    (-7.0, 3.5, 0.16, 17, False, PALE, 7, 250, 0),
    (-6.4, 6.7, 0.26, 23, True, LICHEN, 0, 0, 7.5),
    (-7.7, 10.0, 0.20, 19, False, MOSSY, 5, 80, 0),
    (5.5, 6.6, 0.30, 24, True, MOSSY, 0, 0, 0),
    (5.2, 10.2, 0.20, 18, False, LICHEN, 8, 255, 0),
    (5.8, 4.2, 0.18, 16, False, PALE, 6, 50, 0),
    (-1.6, 14.3, 0.34, 25, True, MOSSY, 4, 290, 0),
    (3.5, 12.7, 0.22, 20, False, PALE, 0, 0, 6.0),
    (3.0, -2.3, 0.20, 19, False, LICHEN, 0, 0, 0),
    (-3.0, -2.7, 0.15, 15, False, PALE, 6, 200, 0),
    (-9.0, 8.6, 0.24, 22, False, LICHEN, 0, 0, 0),
]
# Trunks two to four metres behind the edge that the sun finds: (x, y, radius, height, and how high up the
# trunk the patch of sun is). They are why the dark between the nearer trunks has depth. Each stands where its
# beam comes down over the open ground, so that no crown of the wall has to be cut to let it through.
LIT = [(-3.0, 16.8, 0.13, 20, 4.4), (-7.6, 14.2, 0.11, 18, 4.8), (-10.4, 10.4, 0.12, 19, 4.0)]
LIT_PATCH = (1.0, 0.7)  # Half the size of the patch of sun on each.
# Lianas that hang in a loop from one trunk to another: (the two trunks, by their place in TRUNKS, the height
# each end is tied at, and how far the loop sags below a straight line).
LOOPS = [
    (7, 8, 8.0, 6.5, 4.6),
    (4, 5, 7.5, 9.0, 5.2),
    (2, 3, 8.5, 7.0, 4.8),
    (8, 5, 9.0, 8.0, 5.5),
    (0, 2, 9.0, 8.0, 5.5),
    (6, 4, 6.0, 8.5, 4.0),
]
# And lianas that come down from the roof, turn, and go up again: (where each end hangs from, and how near
# the ground the turn is).
DROPS = [((2.9, -0.6), (3.7, 1.3), 1.9), ((-2.5, -1.7), (-3.4, -0.5), 1.5), ((-5.2, 9.2), (-6.3, 8.4), 2.4)]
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


# --- The plants that close it ------------------------------------------------

# Each row of the thicket: how far apart its masses are, how far out from the edge, how wide and how tall they
# are, how high their feet are off the ground, and what part of them is there at all. The first is bushes he can
# touch and the second is the understory, a little over his head. The third is the crowns of young trees, up
# on their stems, with the dark showing under them and between them. The last two close the place.
ROWS = [
    (0.9, 0.55, (0.8, 1.2), (1.2, 2.2), (0, 0), 1.0),
    (1.3, 1.9, (1.4, 2.0), (1.9, 3.3), (0, 0), 1.0),
    (2.1, 4.3, (2.3, 3.2), (4.0, 6.0), (3.4, 5.2), 0.55),
    (3.2, 8.5, (3.8, 5.0), (10.0, 14.0), (0, 0), 1.0),
    (4.5, 15.0, (5.0, 6.5), (9.0, 13.0), (0, 0), 1.0),
]


def headroom(at, wide):
    """How high leaves `wide` across may stand at a point before they are in one of the sun's ways down.

    The sun comes down at a slant, so a mass on the sun's side of what a beam is meant for may stand under the
    beam. Only what reaches up into it is in the way, and nothing beyond the trunk a beam lights is.
    """
    sun = to_sun()
    track = sun[:2] / np.linalg.norm(sun[:2])
    rise = sun[2] / np.linalg.norm(sun[:2])
    lowest = np.inf
    for spot, high, half in beams():
        off = np.asarray(at, float) - spot
        along, aside = off @ track, abs(off @ [-track[1], track[0]])
        if along > -max(half) - 0.5 * wide and aside < max(half) + 0.6 * wide:
            lowest = min(lowest, height(spot) + high + rise * max(along - max(half) - 0.5 * wide, 0.0))
    return lowest


def masses():
    """The thicket's masses of leaves, row by row from the edge outwards.

    Each is its middle, half its size, a number of its own, its row, how light it is beside the others, and how
    high its foot is off the ground.
    """
    rng = np.random.default_rng(11)
    for row, (spacing, away, wide, high, lift, part) in enumerate(ROWS):
        at, out = stations(spacing)
        centre = (
            at + out * (away + rng.uniform(-0.3, 0.3, (len(at), 1)) * math.sqrt(away)) + rng.normal(0, 0.15, at.shape)
        )
        # Where the edge turns inwards, the rows run into each other. Drop what lands on the open ground.
        for i in np.flatnonzero(outside(centre) > 0.25 * away):
            width, tall, up = rng.uniform(*wide), rng.uniform(*high), rng.uniform(*lift)
            light, kept = rng.uniform(0.8, 1.25), rng.random() < part
            # Under a beam of sun a mass is as tall as the beam lets it be, so the wall stays closed below it.
            # Its boughs hang out past it: half a metre, or a metre and a half in the rows that close the place.
            floor = height(centre[i])
            tall = min(tall, headroom(centre[i], width + (0.4 if row < 3 else 1.0)) - floor - up)
            middle = np.array([*centre[i], floor + up + tall * 0.5])
            size = np.array([width, width, tall * 0.55])
            if kept and tall >= (1.0 if row < 2 else 2.0):
                yield middle, size, row * 1000 + int(i), row, light, up
    # Over the path the bushes meet, and he walks in under them.
    line = np.array(PATH)
    for i, t in enumerate(np.linspace(0.02, 0.86, 11)):
        k = min(int(t * (len(line) - 1)), len(line) - 2)
        at = line[k] + (line[k + 1] - line[k]) * (t * (len(line) - 1) - k)
        if outside(at[None])[0] > -2.2 and at[1] < -5.5:
            middle = np.array([*at, height(at) + rng.uniform(4.4, 5.2)])
            yield middle, np.array([2.4, 2.4, 1.3]), 5000 + i, 2, 0.9, 0.0


# The ferns the drawing shows in front, and those the shy leaves grow among: (x, y, how long a leaf is).
FERNS = [
    (-1.05, -4.35, 1.35),
    (1.3, -4.5, 1.45),
    (-1.5, -3.5, 1.25),
    (-2.6, -2.2, 0.95),
    (1.7, -3.3, 1.3),
    (2.7, -1.9, 1.0),
    (-1.5, -1.0, 0.7),
    (1.6, 0.2, 0.7),
    (-1.9, 5.0, 0.6),
    (0.9, 6.2, 0.55),
    (-0.2, 7.1, 0.6),
    (1.45, 6.1, 0.65),
    (-2.0, 6.6, 0.55),
    (1.55, 5.45, 0.5),
]


def foot(spacing, seed, inwards=(0.2, 1.0), clear=0.9):
    """Sites along the foot of the thicket, all the way round: dry, and off the path."""
    rng = np.random.default_rng(seed)
    at, out = stations(spacing)
    at = at - out * rng.uniform(*inwards, (len(at), 1))
    return at[(depth(at) < -0.15) & (to_line(at, PATH) > clear)]


def floor(count=620, seed=5):
    """Sites for the low plants that cover the open ground.

    None is on the path, on a line the goat or the boy walks, on the grass she eats or among the shy leaves.
    """
    rng = np.random.default_rng(seed)
    at = rng.uniform([-14, -5], [6.5, 16], (count, 2))
    walked = np.minimum.reduce([to_line(at, line) for line in walks()])
    grazed = np.linalg.norm(at - MAP.spots["far_bank"], axis=1) < MAP.reach["far_bank"]
    patch = np.linalg.norm(at[:, None] - MAP.leaves[None], axis=2).min(1) < 0.45
    keep = (outside(at) < -0.4) & (depth(at) < -0.3) & (to_line(at, PATH) > 1.0) & (walked > 0.75)
    return at[keep & ~grazed & ~patch]


def back_trunks(count=150, seed=7):
    """The trunks that stand in the thicket, out of his reach: (x, y, radius, height)."""
    rng = np.random.default_rng(seed)
    at = rng.uniform([-30, -36], [28, 34], (900, 2))
    away = outside(at)
    keep = (away > 1.3) & (away < 17) & (depth(at) < -0.6) & ~in_the_sun(at, 0.8)
    at = at[keep][:count]
    radius = rng.uniform(0.07, 0.2, len(at)) + 0.16 * rng.random(len(at)) ** 3
    return np.column_stack([at, radius, rng.uniform(12, 26, len(at))])


def trunk_at(k, high):
    """Where trunk `k` of TRUNKS is at a height above its foot."""
    x, y, _, _, _, _, lean, heading, _ = TRUNKS[k]
    out = math.tan(math.radians(lean)) * high
    return np.array([x + out * math.sin(math.radians(heading)), y + out * math.cos(math.radians(heading))])


def lianas(seed=9):
    """Lianas: (line, radius). Some hang from the crowns and come to the ground a step from their trunk, some
    loop from one trunk to the next, and some come down from the roof and go up again."""
    rng = np.random.default_rng(seed)
    for x, y, _, _, hung, *_ in TRUNKS:
        for _ in range(3 * hung):
            base = np.array([x, y]) + rng.normal(0, 0.9, 2)
            if depth(base[None])[0] > -0.3:
                continue
            t = np.linspace(0, 1, 26)[:, None]
            top = np.array([x + rng.normal(0, 0.3), y + rng.normal(0, 0.3), CANOPY - 1])
            line = top + (np.array([*base, height(base)]) - top) * t
            # No liana hangs plumb: it bellies out, kinks where it once held a branch, and lies along the
            # ground before it roots.
            line[:, :2] += rng.normal(0, 0.55, 2) * np.sin(np.pi * t) ** 2
            line[:, :2] += rng.normal(0, 0.2, 2) * np.sin(3 * np.pi * t) + rng.normal(0, 0.09, 2) * np.sin(
                7 * np.pi * t
            )
            slack = rng.uniform(0.3, 0.9) * smoothstep(0.82, 1.0, t)
            line[:, :2] += slack * rng.normal(0, 1.0, 2)
            line[:, 2] = np.maximum(line[:, 2], [height(p) + 0.02 for p in line[:, :2]])
            yield line, rng.uniform(0.012, 0.03)
    t = np.linspace(0, 1, 30)[:, None]
    for a, b, high_a, high_b, sag in LOOPS:
        ends = [np.array([*trunk_at(k, high), height(TRUNKS[k][:2]) + high]) for k, high in ((a, high_a), (b, high_b))]
        line = ends[0] + (ends[1] - ends[0]) * t - np.array([0, 0, sag]) * 4 * t * (1 - t)
        # It hangs a little out of true, as a rope with knots in it does.
        line[:, :2] += rng.normal(0, 0.25, 2) * np.sin(np.pi * t) + rng.normal(0, 0.06, 2) * np.sin(5 * np.pi * t)
        yield line, rng.uniform(0.02, 0.034)
    for a, b, low in DROPS:
        a, b = np.array(a), np.array(b)
        across = a + (b - a) * (3 * t**2 - 2 * t**3)
        z = height((a + b) / 2) + low + (CANOPY - 0.5 - low) * np.abs(2 * t - 1) ** 1.7
        yield np.column_stack([across, z]), rng.uniform(0.022, 0.03)


def boughs(count=70, seed=31):
    """Boughs hang under the roof, but none in the sun's way: (x, y, z, half its width)."""
    rng = np.random.default_rng(seed)
    at = np.column_stack([rng.uniform([-16, -20], [9, 19], (160, 2)), rng.uniform(10.6, 12.6, 160)])
    wide = rng.uniform(1.8, 3.0, len(at))
    clear = np.ones(len(at), bool)
    for hole, half in gaps():
        off = at - [*hole, CANOPY]
        from_ray = np.linalg.norm(off - (off @ to_sun())[:, None] * to_sun(), axis=1)
        clear &= from_ray > wide + max(half) + 0.2
    keep = np.flatnonzero((outside(at[:, :2]) < 6) & clear)[:count]
    return np.column_stack([at[keep], wide[keep]])


# --- The light -------------------------------------------------------------

# The quest's afternoon, at the season the Landing's sunset fixes: the sun stands 55 degrees up, in the
# south-south-west. That is behind his right shoulder as he arrives.
SUN_BEARING, SUN_HEIGHT = 216.0, 55.0
# Where it reaches the ground, and half the size of each patch along the sun's way and across it. The big one
# is on the shy leaves and the bank behind them. The small ones are on the far water and on the silk-cotton's
# roots, so that the view has depth and the water glints.
FLECKS = [((-0.7, 6.6), (2.3, 1.7)), ((0.9, 10.7), (0.9, 0.7)), ((-2.1, 2.5), (0.5, 0.36)), ((3.6, 6.2), (0.5, 0.4))]
SUNLIT = FLECKS[0][0]
CANOPY = 13.0


def to_sun():
    """The way to the sun, in the Spring's own frame."""
    b, h = math.radians(SUN_BEARING), math.radians(SUN_HEIGHT)
    east_north = np.array([math.sin(b), math.cos(b)]) * math.cos(h)
    return np.array([east_north @ MAP.right, east_north @ MAP.forward, math.sin(h)])


def flecks():
    """Every patch of sun: those on the open ground, and one for each lit trunk behind the edge. A lit trunk's
    is where its ray would reach the ground, if the trunk did not stand in it."""
    sun = to_sun()
    back = sun[:2] / sun[2]
    return [*FLECKS, *(((x - back[0] * high, y - back[1] * high), LIT_PATCH) for x, y, _, _, high in LIT)]


def beams():
    """Each of the sun's ways down: what it is meant for, how high above the ground that is, and half its size."""
    open_ground = [(np.array(at), 0.0, half) for at, half in FLECKS]
    return [*open_ground, *((np.array([x, y]), high, LIT_PATCH) for x, y, _, _, high in LIT)]


def gaps():
    """Where the sun comes through the crowns, for each patch: the middle of the gap, and half its size."""
    sun = to_sun()
    return [(np.array(at) + sun[:2] / sun[2] * CANOPY, half) for at, half in flecks()]


def in_the_sun(at, margin):
    """Whether a point on the ground stands under any of the sun's ways down."""
    lit = np.zeros(len(at), bool)
    for (spot, half), (hole, _) in zip(flecks(), gaps(), strict=True):
        lit |= to_line(at, [spot, hole]) < max(half) + margin
    return lit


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


# He comes down the path looking where he will step next: at the stones, which go off a little to his right.
ARRIVES = math.radians(6)


def stands(stones):
    """Where he stands for the pictures, and which way he faces: arriving, at the leaves, on the third stone."""
    third = stone(2, stones)
    return {
        "arrive": (END, END + [math.sin(ARRIVES), math.cos(ARRIVES)]),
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
