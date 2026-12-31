"""Oil palms near enough to touch, *Elaeis guineensis*.

A palm makes no bark and no branches. Each leaf clasps the stem. When the leaf is cut, or dies and
breaks, its base stands on the trunk for years. The bases fall from the bottom up, and each leaves a
ring of scar. So an old palm is ringed below and clad under its crown, and a young one is clad to
the clay. The stem never thickens, and an old one stands on a mound of its own roots.

The stem, its roots, the leaf bases and the feet of the lowest leaves are one skin (limbs.py). The
leaves are a second mesh. Each sways about its own foot, so a leaflet never parts from its stalk.
"""

import math
from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np
from kit import smoothstep, srgb

from . import plants, sight
from .geometry import Batch, unit
from .habit import UP
from .limbs import STRIP, TILE, Branch, Detail, Side, Skin, normal
from .surface import ONE_SIDED

GOLDEN = math.radians(137.5)  # Each leaf stands this far round the stem from the one before it.
DETAIL = (
    Detail(row=0.8, least=0.11, blend=3, crotch=4, thinnest=5, facet=0.062),
    Detail(row=1.8, least=0.22, blend=2, crotch=2, thinnest=4, facet=0.11),
    Detail(row=5, least=0.6, blend=1, crotch=2, thinnest=4, facet=0.2),
    Detail(row=12, least=1.4, blend=1, crotch=2, thinnest=4, facet=0.32),
)
BURIED = 0.25  # The skin starts this far under the clay.
PLAIN = (528, 16, 600, 180)  # A cell of the leaf sheet with no picture on it.

# Tints multiply the trunk's sheet. Lichen alone is paler than the scan: the export moves what is over one
# into the sheet (place/tints.py).
STEM = np.array([0.80, 0.80, 0.78])
SPLASH = np.array([0.98, 0.72, 0.50])  # Rain throws red clay up the foot.
DAMP = np.array([0.58, 0.55, 0.50])  # The stem stays wet where the crown drips and where the sun never comes.
MOSS = np.array([0.56, 0.62, 0.40])  # Green on the side away from the afternoon.
WEATHER = np.array([0.52, 0.48, 0.44])  # What years of rain make of a bare stem.
POCKET = np.array([0.42, 0.37, 0.33])  # Earth and rot lodge above each ledge.
LIP = np.array([1.32, 1.27, 1.2])  # The edge of a ledge is worn pale.
MOSSY = np.array([0.37, 0.50, 0.17])  # Moss, whatever it grows on.
LICHEN = np.array([1.72, 1.80, 1.55])  # Grey-green crusts, four times as pale as the wet stem they grow on.
LEDGE = 0.085  # From one ledge of the bare stem to the next.
FERN = np.array([0.50, 0.62, 0.30])
BASE = np.array([0.62, 0.52, 0.42])  # A dead leaf base is browner than the stem.
GREYED = np.array([0.74, 0.80, 0.88])  # What twenty years of weather do to one: grey, and a little darker.
CUT = np.array(
    [1.0, 0.88, 0.66]
)  # Where the blade went through, for a season. Then it weathers to the colour of the base.
ROOT = np.array([0.66, 0.50, 0.38])
MATTED = np.array([0.46, 0.39, 0.33])  # The mat of old roots that the foot of the stem is, on the stem's own sheet.
STALK = np.array([0.92, 1.0, 0.50])  # The foot of a live leaf is olive.
SHEET = np.array([0.136, 0.117, 0.100])  # About the mean colour of the trunk's sheet (bark.rings).
RIB = np.array([0.27, 0.335, 0.105])  # A leaf's rib is yellower and paler than its leaflets.
GREEN = np.array(
    [0.30, 0.46, 0.10]
)  # What the pictured blade in the leaf sheet does to a tint, for a cell that has none.
# Half of the pictured strap blade, lying on its side: its pleats then run the way a leaflet's veins do.
VEINS = (613, 404, 665, 468)
BENEATH = (576, 16, 640, 180)  # The cell with no picture, about the pale line down its middle.
LEAF = np.array([0.269, 0.362, 0.281])
DRY = np.array([0.49, 0.226, 0.132])
STRAW = np.array([0.25, 0.185, 0.095])  # The dry tip of a living leaflet: paler and less red than a dead leaf.
# A leaflet's two sides, next to the one colour a leaf has from far off. The upper side is dark and
# shines. The under side is pale, greyer and dull, and has no picture over it.
BOW = 0.3  # How far a half leaflet's face leans from its rib to its edge, as a slope.
UPPER = np.array([0.50, 0.50, 0.93])
UNDER = np.array([0.50, 0.535, 0.31])
SPINE = np.array([0.42, 0.33, 0.20])
YELLOW = np.array([1.75, 1.30, 0.55])  # What the oldest leaf's colour is next to a leaf in its prime.
BEGIN = 0.27  # This much of a leaf is stalk, with spines and no leaflets.


@dataclass(frozen=True)
class Habit:
    name: str
    height: float  # From the clay to the growing point.
    lean: tuple  # Where the growing point stands off its foot.
    girth: tuple  # Heights and radii of the bare stem, from under the clay to the spear.
    clad: tuple  # Where the first leaf bases still stand, where all of them do, and where the last one is.
    step: float  # The stem's rise from one leaf to the next.
    base: tuple  # Half the width of a leaf base where it clasps, and how far it stands out.
    leaves: int
    length: float  # A grown leaf, foot to tip.
    feet: tuple  # Heights of the nodes where two leaves leave through the skin, lowest first.
    tilt: tuple  # The oldest leaf's angle from upright, and the youngest's.
    pairs: tuple  # Leaflets along each side of a leaf, by level.
    blade: tuple  # A leaflet's length and half its width.
    dead: int  # Dry leaves that hang against the stem.
    fruit: tuple  # Where the bunch hangs, from the foot of the palm.
    bare: tuple = ()  # The heights between which the stem shows the ledges that fallen leaves left.
    boss: float = 0.17  # New roots break out of the stem as high as this.
    roots: int = 72


TALL = Habit(
    name="tall",
    height=8.5,
    lean=(-0.18, 0.17),
    girth=(
        (-BURIED, 0.47),
        (0.0, 0.42),
        (0.12, 0.355),
        (0.27, 0.285),
        (0.42, 0.250),
        (0.8, 0.222),
        (1.5, 0.206),
        (3.5, 0.195),
        (6.0, 0.192),
        (7.3, 0.204),
        (8.1, 0.222),
        (8.5, 0.205),
        (8.78, 0.12),
        (9.0, 0.04),
    ),
    clad=(0.45, 2.3, 8.0),
    step=0.052,
    base=(0.125, 0.20),
    leaves=24,
    length=4.9,
    feet=(7.62, 7.90, 8.18),
    tilt=(2.05, 0.20),
    pairs=(22, 11, 0, 0),
    blade=(0.90, 0.024),
    dead=4,
    fruit=(0.16, -0.17, 7.89),
    bare=(0.5, 2.4),
    boss=0.27,
    roots=230,
)
YOUNG = Habit(
    name="young",
    height=1.0,
    lean=(0.03, -0.02),
    girth=(
        (-BURIED, 0.30),
        (0.0, 0.275),
        (0.2, 0.250),
        (0.5, 0.236),
        (0.8, 0.226),
        (1.0, 0.200),
        (1.2, 0.12),
        (1.4, 0.04),
    ),
    clad=(0.0, 0.06, 0.98),
    step=0.024,
    base=(0.150, 0.30),
    leaves=14,
    length=3.3,
    feet=(0.40, 0.69, 0.98),
    tilt=(1.25, 0.14),
    pairs=(50, 16, 0, 0),
    blade=(0.84, 0.021),
    dead=0,
    fruit=(0.30, 0.18, 0.56),
)


def column(habit, level):
    """The stem, from under the clay to the spear above its growing point."""
    heights, radii = np.transpose(habit.girth)
    z = np.arange(heights[0], heights[-1] + 1e-6, 0.05)
    t = z / habit.height
    bow = np.sin(t * 4)[:, None] * [0.038, 0.034, 0] * min(1, habit.height / 8.5)
    path = np.column_stack([habit.lean[0] * t, habit.lean[1] * t, z]) + bow
    # Good years and lean years.
    r = np.interp(z, heights, radii) * (1 + 0.03 * np.sin(z * 3.7 + 0.8) * np.sin(z * 1.3 + 2.1))
    r *= 1 + 0.022 * np.sin(z * 11.3 + 0.4) * smoothstep(0.5, 1.2, z)
    if level >= 2:
        # Too far off to count its leaf bases: their thickness is all that shows.
        r += 0.055 * smoothstep(habit.clad[0], habit.clad[1], z) * smoothstep(habit.height + 0.3, habit.height, z)
    return Branch(path, r, tint=STEM)


def about(trunk, p):
    """The angle of each point about the stem, and its height."""
    x, y, z = np.asarray(p, float).T
    return (
        np.arctan2(
            y - np.interp(z, trunk.path[:, 2], trunk.path[:, 1]), x - np.interp(z, trunk.path[:, 2], trunk.path[:, 0])
        ),
        z,
    )


def knobs(trunk, mark):
    """New roots swell the foot of the stem into knobs. Higher up it is only a little out of true, but for
    the ledges that fallen leaves left. `mark` says which side of a ledge the ring being laid is, and
    which ledge."""

    def lumps(p):
        angle, z = about(trunk, p)
        slow = 0.030 * np.sin(2 * angle + 1.3 * z) + 0.022 * np.sin(3 * angle - 2.9 * z + 1)
        knob = 0.085 * np.sin(7 * angle + 6 * z) * np.sin(21 * z + 2 * angle + 0.7) * smoothstep(0.46, 0.08, z)
        # No ledge is whole. Each is broken away in places and stands proud in others.
        # Each leaf clasped a third of the stem, so a ledge is an arc, and the arcs lie like tiles.
        k = mark["ledge"]
        ragged = smoothstep(-0.3, 0.7, np.sin(3 * angle + 2.4 * k) + 0.5 * np.sin(2 * angle - 1.3 * k + 0.6))
        ledge = (0.078 * (0.15 + 0.85 * ragged), 0, -0.04 * (0.3 + 0.7 * ragged))[1 - mark["side"]]
        return slow + knob + ledge

    return lumps


def along(trunk, height):
    """How far up the stem's centre line a height above the clay is."""
    return float(np.interp(height, trunk.path[:, 2], trunk.along))


def first_ring(skin, trunk):
    d = trunk.direction(0)
    first = normal(np.cross([0, 1, 0], d))
    n = skin.detail.sides(trunk.width(along(trunk, 0.25)))  # The boot is wider. The stem sheds the spare sides.
    points = skin.plain(trunk, 0, first, np.cross(d, first), np.arange(n) * math.tau / n)
    step = max(1, round(math.tau * trunk.width(along(trunk, 1.2)) / STRIP)) / n
    u = np.column_stack([np.arange(n), np.arange(1, n + 1)]) * step
    return skin.ring(points, STEM, u, np.zeros(n))


def ledges(skin, trunk, habit, mark, ring, s, rng):
    """The bare stem, ring by ring. Each leaf that fell left a ledge: its upper edge stands out, ragged, and
    the stem is cut back above it, where the next leaf sat. The answer says which points are which."""
    low, high = habit.bare
    lips, pockets = [], []
    plain = skin.detail
    skin.detail = replace(plain, row=0, least=LEDGE)  # One ring for each call.
    z = max(low, float(trunk.at(s)[2]) + 0.8 * LEDGE)
    while z < high:
        for side, rise, into in ((1, 0, lips), (-1, 0.3 * LEDGE, pockets)):
            mark.update(side=side)
            before = len(skin.p)
            ring, s = skin.run(trunk, ring, s, along(trunk, z + rise))
            into.extend(range(before, len(skin.p)))
        mark.update(ledge=mark["ledge"] + 1)
        z += LEDGE * rng.uniform(0.72, 1.3)
    mark.update(side=0)
    skin.detail = plain
    return ring, s, lips, pockets


def stain(skin, trunk, habit, lee, lips=(), pockets=()):
    """What weather does to the stem. Rain throws red clay up the foot. Water runs down from the crown and
    leaves dark streaks, and earth lodges in the pocket above each ledge. Grey lichen crusts the bare stem
    where it dries, and the side away from the afternoon sun is green. `lee` is that side, as an angle
    about the stem. The spear at the top is leaves that have not opened."""
    p, c = np.asarray(skin.p), np.asarray(skin.c)
    angle, z = about(trunk, p)
    x, y = p[:, 0], p[:, 1]
    splash = smoothstep(0.34, 0.03, z + 0.05 * np.sin(x * 31 + y * 27))
    # Under the new roots the mound is old ones, matted and dark with the earth they hold.
    matted = smoothstep(1.3 * habit.boss, 0.8 * habit.boss, z + 0.03 * np.sin(9 * angle))
    # Patches a hand or two across, longer than they are wide, as water leaves them.
    patch = np.sin(3 * angle + 1.9 * z + 0.8) * np.sin(1.3 * z - 2 * angle + 2.1) + 0.6 * np.sin(5 * angle - 4.1 * z)
    damp = smoothstep(-0.1, 0.9, patch) * (0.35 + 0.65 * smoothstep(2.6, 0.3, z)) * (1 - splash)
    away = np.cos(angle - lee)
    shaded = smoothstep(-0.2, 0.7, away) * smoothstep(0.1, 1.2, patch + 0.5) * smoothstep(3.2, 0.5, z)
    spear = smoothstep(habit.height - 0.05, habit.height + 0.2, z)
    tint = (1 + (SPLASH - 1) * splash[:, None]) * (1 + (MATTED - 1) * matted[:, None])
    tint = tint * (1 + (DAMP - 1) * damp[:, None]) * (1 + (MOSS - 1) * (shaded * (1 - splash))[:, None])
    if habit.bare:
        bare = smoothstep(habit.bare[0] - 0.35, habit.bare[0], z) * smoothstep(habit.clad[1] + 0.9, habit.clad[1], z)
        # Years of rain. Streaks run down from where water leaves the crown.
        streak = 0.5 + 0.5 * np.sin(9 * angle + 1.4 * np.sin(1.7 * z) + 0.5) * np.sin(4 * angle - 0.9 * z + 2.0)
        worn = 1 + (WEATHER - 1) * (bare * (0.7 + 0.3 * streak))[:, None]
        # Lichen lies in crusts a hand across, with small ones about them, and keeps to the side that dries.
        crust = np.sin(5 * angle + 3 * z + 1.1) * np.sin(14 * z - angle + 0.4) + 0.5 * np.sin(3 * angle - 6 * z + 1.9)
        lichen = smoothstep(0.2, 0.3, crust - 0.2 * away) * bare * smoothstep(3.4, 1.9, z)
        # Moss wants shade and wet: the side away from the sun, low down, and the pockets above all.
        green = smoothstep(0.0, 0.7, away + 0.35 * patch) * bare * smoothstep(2.5, 0.5, z)
        pocket = np.zeros(len(p))
        pocket[list(pockets)] = 1
        lip = np.zeros(len(p))
        lip[list(lips)] = 1
        moss = np.clip(green * (0.6 + 0.4 * pocket), 0, 1) * (1 - lichen)
        earth = pocket * (1 - lichen) * (0.55 + 0.45 * streak)
        worn = worn * (1 + (POCKET - 1) * earth[:, None]) * (1 + (LIP - 1) * (lip * (1 - lichen))[:, None])
        worn = worn + (MOSSY / STEM - worn) * moss[:, None]
        tint = tint * (worn + (LICHEN / STEM - worn) * lichen[:, None])
    # A live stalk that passes the spear is as green as the sheet allows already.
    skin.c = list(np.minimum(LICHEN.max(), c * tint * (1 + (STALK / STEM - 1) * spear[:, None])))


def roots(skin, trunk, habit, level, rng):
    """The boss: the foot of an old stem is a mound, and the mound is roots. New ones break out all over it,
    as high as a shin and no thicker than a finger, and go down its slope into the clay, crossing one
    another, so close that they are its surface. One in seven stands off it. A few are new, pale and dry.
    The rest are the colour of the earth, and so is the mound under them (`stain`)."""
    ground = trunk.width(along(trunk, 0))
    centre = trunk.at(along(trunk, 0))
    for i in range((habit.roots, habit.roots // 3, 0, 0)[level]):
        angle = i * GOLDEN + rng.uniform(-0.3, 0.3)
        height = 0.02 + (habit.boss - 0.02) * rng.random() ** 1.2
        thick = rng.uniform(0.008, 0.014) * (1 + level)
        s = along(trunk, height)
        start = trunk.at(s) + unit(angle) * trunk.width(s) * 0.97
        out = unit(angle + rng.uniform(-0.25, 0.25))  # Few go straight down.
        reach = ground + (rng.uniform(0.08, 0.16) if rng.random() < 0.15 else rng.uniform(0.01, 0.05))
        dry = rng.random() < 0.1
        tint = ROOT * (rng.uniform(1.0, 1.25) if dry else rng.uniform(0.4, 0.8))
        skin.twig([start, centre + out * reach - UP * 0.06], thick, tint, foot=1.25)


def leaf_base(skin, trunk, height, angle, spread, length, width, tint, fresh, sides, rng):
    """One leaf base: a crescent that clasps the stem, narrowing to the stalk, and the face where that was cut
    or where it broke. `fresh` is how much of the cut's first colour is left. No two are alike: each is
    twisted a little on its foot, and a broken one ends in splinters."""
    s = along(trunk, height)
    axis = trunk.direction(s)
    out = normal(unit(angle) - (unit(angle) @ axis) * axis)
    across = np.cross(axis, out)
    way = math.cos(spread) * axis + math.sin(spread) * out
    under = math.cos(spread) * out - math.sin(spread) * axis  # The keel is on the side away from the stem.
    roll = rng.uniform(-0.32, 0.32)
    twisted = math.cos(roll) * across + math.sin(roll) * under
    keel = math.cos(roll) * under - math.sin(roll) * across
    r, centre = trunk.width(s), trunk.at(s)
    # Across the stub and down to its keel, anticlockwise about the way it points.
    shape = np.array(
        [(-1, 0), (-0.62, 0.78), (0, 1), (0.62, 0.78), (1, 0)] if sides == 5 else [(-1, 0), (0, 1), (1, 0)]
    )
    broken = rng.random() < 0.3
    slant = rng.uniform(-0.45, 0.45)  # A blade seldom goes through square.
    cut = CUT * (rng.uniform(0.4, 0.7) if broken else rng.uniform(0.75, 1))
    cut = tint * 0.9 + (cut - tint * 0.9) * fresh
    waist = rng.uniform(0.3, 0.5)
    rows = [(0, 1, 0.8, tint * 0.5)]
    if sides == 5:
        rows.append((waist, rng.uniform(0.66, 0.8), 0.5, tint * rng.uniform(0.8, 1)))
    rows += [(1, rng.uniform(0.42, 0.62), 0.36, tint), (1, 0.4, 0.27, cut)]
    rings = []
    for k, (reach, wide, deep, shade) in enumerate(rows):
        a, b = shape[:, :1] * wide * width, shape[:, 1:] * deep * width
        if k == 0:
            # The foot lies on the stem, a little under its surface. The pocket behind a base is dark.
            turn = a / r
            points = centre - axis * b + (np.cos(turn) * out + np.sin(turn) * across) * r * 0.955
        else:
            last = k == len(rows) - 1
            end = (
                reach * length
                + slant * a * (reach == 1)
                + (rng.uniform(-0.3, 0.3, a.shape) * width if broken and reach == 1 else 0)
            )
            points = centre + out * r * 0.93 + way * end + twisted * a + keel * (b + last * 0.05 * width)
        edge = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))] / TILE
        # The sheet lies on its side here, so that the scars run along the stub as its fibres do.
        u = np.full((len(points), 2), (height * 3.1 + reach * length + (k == len(rows) - 1) * 0.03) / STRIP)
        rings.append(skin.ring(points, shade, u, angle + edge))
    for low, high in pairwise(rings):
        skin.bridge(low, high)
    middle = np.array([skin.p[i] for i in rings[-1].ids]).mean(0)
    skin.close(rings[-1], middle - way * 0.05 * width, cut * 0.85)


def bases(skin, trunk, habit, level, feet, rng):
    """The bases that still stand: every one under the crown, fewer and fewer towards the clay. No two stood
    the same number of years, so no two are as long, as wide or at the same angle. The answer is where each
    one is, for what lodges behind it."""
    stood = []
    if level >= 2:
        return stood
    half, stand = habit.base
    first, full, last = habit.clad
    for i in range(round((last - first) / habit.step)):
        height = first + (i + rng.uniform(-0.4, 0.4)) * habit.step
        angle = i * GOLDEN + rng.uniform(-0.22, 0.22)
        age = 1 - (height - first) / (
            last - first
        )  # The lowest base is the oldest. It stands widest and is worn shortest.
        fallen = rng.random() > smoothstep(first, full, height) ** 1.15
        spread, size, long = (
            0.50 + 0.36 * age + rng.uniform(-0.16, 0.16),
            rng.uniform(0.7, 1.18),
            rng.uniform(0.55, 1.4),
        )
        # A live leaf's foot needs the room.
        crowded = any(abs(height - h - 0.10) < 0.17 and abs(np.angle(np.exp(1j * (angle - a)))) < 0.5 for h, a in feet)
        if fallen or crowded or (level == 1 and i % 2):
            continue
        tint = BASE * rng.uniform(0.62, 1.3) * (1 + (GREYED - 1) * smoothstep(0.25, 0.9, age))
        sides = 5 if level == 0 and height < 3.4 else 3  # Above that no eye comes near enough to count them.
        fresh = smoothstep(0.3, 0.04, age) * rng.uniform(0.5, 1)  # Only the leaves cut in the last year or two.
        length = stand * long * (1 - 0.35 * age)
        leaf_base(skin, trunk, height, angle, spread, length, half * size, tint, fresh, sides, rng)
        stood.append((height, angle, spread, length))
    return stood


def lodgers(leaves, trunk, habit, level, stood, rng):
    """What lives behind the leaf bases of an old palm. Ferns root in the earth that lodges there, and the
    brown fibre that wrapped each leaf hangs in rags from the ones it has not yet left."""
    if level >= 2 or not habit.bare:
        return
    for height, angle, spread, length in stood:
        if not 1.3 < height < 5.2:
            continue  # Lower, people and goats keep them off. Higher, no eye can tell a fern from a leaf.
        s = along(trunk, height)
        axis = trunk.direction(s)
        out = normal(unit(angle) - (unit(angle) @ axis) * axis)
        across = np.cross(axis, out)
        seat = trunk.at(s) + out * trunk.width(s)
        if rng.random() < (0.26, 0.13)[level]:
            # A fern: a few fronds from one crown, each arching out and over.
            for _ in range(rng.integers(3, 6)):
                turn = rng.uniform(-1.2, 1.2)
                way = normal(out * math.cos(turn) + across * math.sin(turn) + axis * rng.uniform(0.5, 1.3))
                long, wide = rng.uniform(0.18, 0.36), rng.uniform(0.035, 0.055)
                flat = normal(np.cross(way, UP))
                foot = seat + axis * 0.03 + out * 0.5 * length * math.sin(spread)
                rows = [
                    foot + way * long * t - UP * long * 0.55 * t * t + UP * 0.02 * math.sin(t * math.pi)
                    for t in (0, 0.5, 1)
                ]
                leaves.grid(
                    [[q - flat * wide, q + flat * wide] for q in rows],
                    FERN * rng.uniform(0.45, 0.75),
                    plants.uv(plants.FERN, 2, 3),
                )
                leaves.far(np.repeat(long * np.array([0, 0.5, 1]), 2))
        if rng.random() < (0.42, 0.2)[level]:
            # Fibre: a rag that hangs from the edge of the base and lies against the stem.
            hand = rng.choice((-1, 1))
            long, wide = rng.uniform(0.16, 0.36), rng.uniform(0.035, 0.07)
            top = seat + across * hand * rng.uniform(0.04, 0.1) + out * 0.02 + axis * rng.uniform(-0.02, 0.06)
            rows = [top - UP * long * t + out * 0.03 * math.sin(t * math.pi) for t in (0, 0.5, 1)]
            leaves.grid(
                [[q - across * wide, q + across * wide] for q in rows],
                DRY * rng.uniform(0.2, 0.4),
                plants.uv(plants.FROND, 2, 3),
            )
            leaves.far(np.zeros(6))


def midrib(foot, angle, tilt, length, droop, sweep, count):
    """A leaf's stalk and rib. It leaves at `tilt` from upright, and its own weight bends it over."""
    s = np.linspace(0, length, count)
    way = math.sin(tilt) * unit(angle) + math.cos(tilt) * UP
    t = s / length
    return (
        foot
        + np.outer(s, way)
        - np.outer(droop * length * t**2.2, UP)
        + np.outer(sweep * length * t * t, unit(angle + math.pi / 2))
    )


@dataclass(frozen=True)
class Leaflet:
    foot: np.ndarray  # Where it leaves the rib.
    along: float  # How far that is from the foot of the leaf.
    hand: int  # Which side of the rib it stands on.
    way: np.ndarray  # The way it points.
    flat: np.ndarray  # Across it.
    fold: np.ndarray  # The way its ridge stands.
    size: float
    droop: float  # How far its tip hangs under where it points.
    torn: bool

    def middle(self, t):
        """A point on its own rib, from its foot at 0 to its tip at 1. It bends over under its own weight,
        and is no longer for that."""
        out = math.sqrt(max(0.2, 1 - (self.droop / self.size) ** 2))
        return self.foot + self.way * self.size * out * t - UP * self.droop * t * t


def leaflets(path, reach, habit, pairs, rng, limp=1.0):
    """The leaflets of one leaf. They stand in threes with the rib bare between, one of each three stands up
    from the rib and one hangs under it, and no two are as long. That is what makes an oil palm ragged.
    `limp` is how much more an old leaf's leaflets hang than a young one's."""
    length = habit.blade[0]
    total = reach[-1]
    for j in range(pairs):
        group, member = divmod(j, 3)
        for hand in (-1, 1):
            # The two sides of a rib do not match.
            slot = 3 * group + 0.3 + 0.8 * member + rng.uniform(-0.15, 0.15) + 0.9 * (hand > 0)
            share = min(1.0, slot / (pairs + 1))
            k = BEGIN + (1 - BEGIN) * share
            d = k * total
            p = np.array([np.interp(d, reach, path[:, i]) for i in range(3)])
            ahead = normal(np.array([np.interp(min(total, d + 0.2), reach, path[:, i]) for i in range(3)]) - p)
            side = normal(np.cross(ahead, UP))
            lift = np.cross(side, ahead)
            # The first are hardly more than spines. The longest stand past the middle.
            long = length * (0.30 + 0.70 * math.sin(math.pi * (0.08 + 0.80 * share**0.8)) ** 0.8)
            size = long * rng.uniform(0.8, 1.06)
            torn = rng.random() < 0.07
            if torn:
                size *= rng.uniform(0.5, 0.8)
            plane = (0.36, 0.05, -0.24)[(member + (hand > 0)) % 3] + rng.uniform(-0.1, 0.1)
            forward = 0.30 + 0.75 * k**2
            way = normal(hand * side * math.cos(plane) + lift * math.sin(plane) + ahead * forward)
            # One that stands up from the rib arches over. One that hangs under it hangs straight down at its tip.
            droop = size * min(0.86, rng.uniform(0.3, 0.62) * (0.55 + 0.6 * k) * limp * (1.15 - 0.8 * plane))
            flat = normal(np.cross(way, lift)) * hand
            fold = normal(np.cross(flat, way)) * hand  # The rib is the ridge.
            yield Leaflet(p, d, hand, way, flat, fold, size, droop, torn)


def outline(leaf):
    """A leaf as its outline: the sheet between its rib and the tips of its leaflets."""
    sheet = []
    for hand in (-1, 1):
        side = sorted((one for one in leaf if one.hand == hand), key=lambda one: one.along)
        for a, b in pairwise(side):
            sheet += [(a.foot, a.middle(1), b.middle(1)), (a.foot, b.middle(1), b.foot)]
    return np.array(sheet)


class Leaves(Batch):
    """Leaves that sway about their own feet. `reach` is how far each point is from the foot of its leaf."""

    def __init__(self):
        super().__init__()
        self.reach = []
        self.round = {}  # Which way a point faces, where that is not what its flat faces say.

    def far(self, reach):
        """Say how far along its leaf everything added since the last call is."""
        self.reach.extend(np.broadcast_to(reach, len(self.v) - len(self.reach)))

    def make(self, name, material, origin=None):
        obj = super().make(name, material, origin)
        data = obj.data
        x, y, z = np.asarray(self.v, float).T
        reach = np.asarray(self.reach, float)
        # Bend in metres and phase in turns, as plants.wind writes them. A gust crosses the crown as one wave.
        bend = np.minimum(0.19, 0.011 * reach**2)
        phase = (0.61 * x + 0.24 * y + 0.031 * z) % 1
        ids = np.empty(len(data.loops), np.int32)
        data.loops.foreach_get("vertex_index", ids)
        layer = data.uv_layers.new(name="wind")
        layer.data.foreach_set("uv", np.stack((bend, 1 - phase), axis=-1)[ids].ravel())
        data.uv_layers.active_index = 0
        if self.round:
            faces = np.empty(len(data.vertices) * 3, np.float32)
            data.vertices.foreach_get("normal", faces)
            faces = faces.reshape(-1, 3)
            faces[list(self.round)] = list(self.round.values())
            data.normals_split_custom_set_from_vertices(faces.tolist())
        return obj

    def faces(self, points, tints, uv, faces, towards, reach, lean=None):
        """Triangles that show one side only, turned so that it is the side that looks `towards`. `lean` is
        how far each point's own face leans off that, for a sheet that is not as flat as its triangles."""
        points = np.asarray(points, float)
        start = len(self.v)
        if lean is not None:
            self.round.update((start + i, normal(towards + off)) for i, off in enumerate(np.asarray(lean, float)))
        self.v.extend(points)
        self.c.extend(np.asarray(tints, float))
        self.uv.extend(np.asarray(uv, float))
        for a, b, c in faces:
            out = np.cross(points[b] - points[a], points[c] - points[a]) @ towards > 0
            self.f.append((start + a, start + b, start + c) if out else (start + a, start + c, start + b))
        self.far(reach)

    def rib(self, path, reach, radius, tint, sides, cut=None):
        """A stalk in the leaves' own mesh, wider than it is deep, with its seam underneath. `tint` is one
        colour for each point of the path. `cut` is the colour of the face where a blade went through it."""
        path = np.asarray(path, float)
        axis = normal(np.gradient(path, axis=0))
        side = normal(np.cross(axis, UP))
        down = np.cross(side, axis)
        turn = np.linspace(0, math.tau, sides + 1)[None, :, None]
        ring = down[:, None] * np.cos(turn) * 0.8 + side[:, None] * np.sin(turn) * 1.25
        colour = np.repeat(np.asarray(tint)[:, None], sides + 1, axis=1)
        start = len(self.v)
        self.grid(
            path[:, None] + ring * np.asarray(radius)[:, None, None], colour, plants.uv(PLAIN, sides + 1, len(path))
        )
        self.far(np.repeat(reach, sides + 1))
        if cut is not None:
            last = start + (len(path) - 1) * (sides + 1)
            self.v.append(path[-1] + axis[-1] * radius[-1] * 0.3)
            self.c.append(cut)
            self.uv.append(self.uv[last])
            self.f.extend((len(self.v) - 1, last + i, last + i + 1) for i in range(sides))
            self.far(reach[-1])

    def spines(self, path, reach, radius, stop, rng):
        """The stalk of a leaf has no leaflets. It has spines on both edges, as long as a finger joint, hard
        and sharp, and longer towards the first leaflet."""
        d = 0.24
        while d < stop:
            for hand in (-1, 1):
                at = d + rng.uniform(0, 0.03)
                p = np.array([np.interp(at, reach, path[:, i]) for i in range(3)])
                ahead = normal(np.array([np.interp(at + 0.1, reach, path[:, i]) for i in range(3)]) - p)
                side = normal(np.cross(ahead, UP))
                lift = np.cross(side, ahead)
                long = rng.uniform(0.018, 0.042) * (0.6 + 0.9 * (at - 0.24) / max(0.1, stop - 0.24))
                way = normal(hand * side + ahead * rng.uniform(0.3, 0.9) + lift * rng.uniform(-0.2, 0.4))
                root = p + hand * side * float(np.interp(at, reach, radius)) * 1.1
                thick = long * 0.16
                foot = [root + ahead * thick, root - ahead * thick * 0.6 + lift * thick, root - lift * thick]
                points = np.array([*foot, root + way * long])
                shade = SPINE * rng.uniform(0.7, 1.1)
                self.faces(
                    points,
                    [shade, shade, shade, shade * 0.45],
                    plants.uv(PLAIN, 2, 2).reshape(-1, 2),
                    ((0, 1, 3), (1, 2, 3), (2, 0, 3)),
                    points[:3].mean(0) - points[3],
                    at,
                )
            d += rng.uniform(0.05, 0.09)

    def blade(self, leaf, half, upper, under, rng):
        """A leaflet near enough to touch. It is folded along its rib like a roof and its last third hangs.
        Its two sides are two sheets, and each shows from its own side only."""
        bend = 0.58
        lines = []
        for t, wide in ((0, 0.75), (bend, 1.0)):
            mid = leaf.middle(t)
            edge = leaf.flat * half * wide
            sag = leaf.fold * half * wide * (0.5 - 0.2 * t)
            lines.append((mid - edge - sag, mid, mid + edge - sag))
        (l0, m0, r0), (l1, m1, r1) = lines
        tip = leaf.middle(1)
        # The tip is the first part to dry, and a torn leaflet is dry where it tore.
        dry = leaf.torn or rng.random() < 0.16
        end, low = (STRAW / GREEN, STRAW * 0.9) if dry else (upper * 0.9, under)
        ridge = upper * [1.25, 1.2, 1.0]
        x, y, r, t = np.array(VEINS) / 1024
        u = x + (r - x) * np.array([0, bend, 1])
        reach = leaf.along + leaf.size * 0.6 * np.array([0, 0, bend, bend, 1])
        # Each half is a little rounded from its rib to its edge, so the sun draws a line down a leaflet
        # where a flat one would light from end to end at once. The left point of each pair leans left.
        bow = leaf.flat * BOW
        for a0, b0, a1, b1, v0, v1 in ((l0, m0, l1, m1, y, (y + t) / 2), (m0, r0, m1, r1, (y + t) / 2, t)):
            first = v0 == y  # The ridge is the second point of the left half and the first of the right.
            face = normal(np.cross(a1 - a0, b0 - a0))
            self.faces(
                [a0, b0, a1, b1, tip],
                [upper, ridge, upper, ridge, end] if first else [ridge, upper, ridge, upper, end],
                [(u[0], v0), (u[0], v1), (u[1], v0), (u[1], v1), (u[2], (y + t) / 2)],
                ((0, 1, 3), (0, 3, 2), (2, 3, 4)),
                face if face @ leaf.fold > 0 else -face,
                reach,
                [-bow, bow, -bow, bow, np.zeros(3)],
            )
        x, y, r, t = np.array(BENEATH) / 1024
        v = y + (t - y) * np.array([0, bend, 1])
        self.faces(
            [l0, r0, l1, r1, tip],
            [under, under, under, under, low],
            [(x, v[0]), (r, v[0]), (x, v[1]), (r, v[1]), ((x + r) / 2, v[2])],
            ((0, 1, 3), (0, 3, 2), (2, 3, 4)),
            -leaf.fold,
            reach,
        )

    def card(self, leaf, half, tint):
        """A leaflet seen from further off: one cutout that bends once."""
        w = leaf.flat * half
        p, mid, tip = leaf.middle(0), leaf.middle(0.6), leaf.middle(1)
        self.grid(
            [[p - w, p + w], [mid - w, mid + w], [tip - 0.06 * w, tip + 0.06 * w]],
            tint,
            plants.uv(plants.BLADE, 2, 3),
        )
        self.far(np.repeat(leaf.along + leaf.size * np.array([0, 0.36, 0.6]), 2))


def crown(habit, level, trunk, rng):
    """Where each leaf starts, the way it goes, and whether it leaves through the skin."""
    feet = {}
    for i, height in enumerate(habit.feet if level < 2 else ()):
        feet[2 * i], feet[2 * i + 1] = height, height
    count = habit.leaves
    for j in range(count):
        age = 1 - j / (count - 1)  # The first leaf is the oldest and hangs lowest.
        angle = j * GOLDEN + rng.uniform(-0.1, 0.1)
        tilt = habit.tilt[1] + (habit.tilt[0] - habit.tilt[1]) * age**1.15 + rng.uniform(-0.07, 0.07)
        height = feet.get(j, habit.height + 0.05 + 0.33 * (1 - age) - 0.05 * age)
        # A leaf not yet fully out is shorter, and so is one at the bottom of the crown.
        length = (
            habit.length * (0.72 + 0.28 * math.sin(math.pi * min(1, 0.22 + 1.1 * age)) ** 0.8) * rng.uniform(0.9, 1.08)
        )
        droop = (0.16 + 0.30 * age) * rng.uniform(0.8, 1.2)
        foot = trunk.at(along(trunk, height))
        yield j in feet, foot, angle, tilt, length, droop, rng.uniform(-0.07, 0.07), age


def stalk(habit, level, foot, angle, tilt, length, droop, sweep):
    """A leaf's rib as points, how far along it each is, and how thick it is there."""
    rows = (11, 7, 5, 4)[level] + (2 if habit.height < 3 and level == 0 else 0)
    path = midrib(foot, angle, tilt, length, droop, sweep, 4 * rows)
    reach = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    thick = np.interp(reach / reach[-1], [0, 0.07, 0.25, 1], [0.060, 0.047, 0.032, 0.006])
    return rows, path, reach, thick * min(1, habit.length / 3.6)


def lopped(habit, seed, eyes):
    """The leaves that people have cut off because they hung across the way. `eyes` is every place a walker's
    eye passes, as the palm sees them. A leaf that takes more than a quarter of the picture from any of
    them is cut. The answer is the same at every level, or a leaf would come and go with distance."""
    if eyes is None or not len(eyes):
        return frozenset()
    trunk = column(habit, 0)
    rng = np.random.default_rng([seed, 97])
    cut = set()
    for index, (_, *leaf, age) in enumerate(crown(habit, 0, trunk, rng)):
        _, path, reach, _ = stalk(habit, 0, *leaf)
        own = np.random.default_rng([seed, index, 7])
        sheet = outline(list(leaflets(path, reach, habit, habit.pairs[0], own, 0.75 + 0.6 * age)))
        if sight.fill(sheet, eyes) > sight.QUARTER:
            cut.add(index)
    return frozenset(cut)


def grow(habit, level, seed, cut=frozenset(), lee=-math.pi / 2):
    """Wood and leaves about the foot of the palm, before they have materials. `cut` is the leaves that
    someone has lopped: a stub of stalk is left of each. `lee` is the side of the stem that the afternoon
    sun never reaches, as an angle about it."""
    rng = np.random.default_rng([seed, 97])
    trunk = column(habit, level)
    mark = {"side": 0, "ledge": 0}
    skin = Skin(DETAIL[level], knobs(trunk, mark))
    leaves = Leaves()
    near = habit.height < 3 and level == 0  # Its leaflets hang at the height of an eye.
    sides = (6 if near else 4, 3, 3, 3)[level]
    taken = []
    for index, (joined, foot, angle, tilt, length, droop, sweep, age) in enumerate(crown(habit, level, trunk, rng)):
        rows, path, reach, thick = stalk(habit, level, foot, angle, tilt, length, droop, sweep)
        own = np.random.default_rng([seed, index, 7])
        gone = index in cut
        # What is left of a lopped leaf is as long as a forearm, and the blade seldom went through square.
        end = np.random.default_rng([seed, index, 11]).uniform(0.5, 0.85) if gone else reach[-1]
        last = int(np.searchsorted(reach, end)) if gone else len(path) - 1
        start = 0.36 if joined else 0.0  # A joined leaf's first hand's breadth is skin.
        if joined:
            stop = int(np.searchsorted(reach, min(0.62, end - 0.08)))
            limb = Branch(path[: stop + 1], thick[: stop + 1] * 1.04, tint=STALK * (1 - 0.3 * age))
            trunk.kids.append(Side(along(trunk, foot[2]), limb))
            taken.append((foot[2], angle))
        first = int(np.searchsorted(reach, start))
        keep = np.unique(np.linspace(first, last, 4 if gone else rows).astype(int))
        if level < 3:
            # The stalk is the colour of its foot where it leaves the skin, and greener further out.
            green = smoothstep(0.3, 1.3, reach[keep])[:, None]
            dull = SHEET * STALK * (1 - 0.3 * age)
            fresh = CUT * (0.42 + 0.5 * (1 - age)) if gone else None
            leaves.rib(
                path[keep],
                reach[keep],
                thick[keep] * 1.1,
                dull + (RIB * (1 - 0.25 * age) - dull) * green,
                sides,
                fresh,
            )
        if near:
            leaves.spines(
                path, reach, thick * 1.1, min(end, BEGIN * reach[-1]), np.random.default_rng([seed, index, 13])
            )
        if gone:
            continue
        # The oldest leaf is on its way to yellow.
        colour = LEAF * (1.12 - 0.36 * age) * rng.uniform(0.85, 1.12) * (1 + smoothstep(0.86, 1, age) * (YELLOW - 1))
        half = habit.blade[1]
        for leaf in leaflets(path, reach, habit, habit.pairs[level], own, 0.75 + 0.6 * age):
            shade = colour * own.uniform(0.82, 1.16)
            if near:
                leaves.blade(leaf, half * own.uniform(0.85, 1.15), shade * UPPER, shade * UNDER, own)
            else:
                # The cutout along the rib is the mass. These stand out of it.
                leaves.card(leaf, half * 1.3 * (1 + level), shade)
        if not near:
            # Above the head and far off, a leaf is one cutout bent along its rib. Its leaflets start where the
            # stalk's spines stop.
            begin = int(np.searchsorted(reach, 0.2 * reach[-1])) if level < 2 else first
            span = np.unique(np.linspace(begin, len(path) - 1, rows).astype(int))
            side = normal(np.cross(np.gradient(path[span], axis=0), UP))
            wide = habit.blade[0] * 0.92
            fall = -UP * wide * 0.55
            card = [[p - s * wide + fall, p, p + s * wide + fall] for p, s in zip(path[span], side)]
            leaves.grid(card, colour, plants.uv(plants.FROND, 3, len(span)))
            leaves.far(np.repeat(reach[span], 3))
    dry = np.random.default_rng(seed + 305)
    for i in range(habit.dead if level < 3 else 0):
        # An old leaf, brown, hanging against the stem until it falls.
        angle = (i + 0.4) * 2.4 + dry.uniform(-0.4, 0.4)
        foot = trunk.at(along(trunk, min(habit.feet) - 0.12))
        long = habit.length * dry.uniform(0.5, 0.8)
        path = midrib(foot, angle, 2.6 + dry.uniform(-0.12, 0.2), long, 0.06, dry.uniform(-0.1, 0.1), 7)
        reach = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        side = normal(np.cross(np.gradient(path, axis=0), UP))
        wide = habit.blade[0] * 0.62
        out = normal((path[-1] - path[0]) * [1, 1, 0])
        card = [[p - s * wide + out * wide * 0.35, p, p + s * wide + out * wide * 0.35] for p, s in zip(path, side)]
        leaves.grid(card, DRY * dry.uniform(0.6, 1.2), plants.uv(plants.FROND, 3, len(path)))
        leaves.far(np.repeat(reach, 3))
    ring, s = first_ring(skin, trunk), 0
    stood = bases(skin, trunk, habit, level, taken, rng)
    lodgers(leaves, trunk, habit, level, stood, np.random.default_rng([seed, 17]))
    roots(skin, trunk, habit, level, rng)
    lips, pockets = [], []
    if level < 2:
        # The boot is knobbly, and the stem above it is not. Spend the rings there.
        skin.detail = replace(DETAIL[level], row=0.3, least=0.07 * (1 + level))
        ring, s = skin.run(trunk, ring, 0, along(trunk, min(0.55, min(habit.feet) - 0.22)))
        skin.detail = DETAIL[level]
    if level == 0 and habit.bare:
        ring, s, lips, pockets = ledges(skin, trunk, habit, mark, ring, s, np.random.default_rng([seed, 19]))
    skin.grow(trunk, ring, s)
    stain(skin, trunk, habit, lee, lips, pockets)
    return skin, leaves


def bunch(habit, level, seed):
    """A ripe bunch wedged between the leaf bases: fruit the size of plums packed point outwards, each black
    at its point and orange-red where its neighbours shade it."""
    fruit = Batch()
    rng = np.random.default_rng(seed + 411)
    count = (64, 40, 22, 10)[level]
    size = min(1, 0.55 + habit.height / 12)
    centre = np.array(habit.fruit)
    long, wide = 0.50 * size, 0.185 * size  # The bunch without its fruit.
    core = [(-0.5, 0.25), (-0.3, 0.80), (0.0, 1.0), (0.3, 0.74), (0.5, 0.2)]
    fruit.tube(
        [centre + UP * z * long for z, _ in core], [r * wide for _, r in core], srgb("24130d"), (7, 6, 5, 4)[level]
    )
    r = (0.041, 0.050, 0.068, 0.1)[level] * size
    for i in range(count):
        h = (i + 0.5) / count
        girth = math.sin(h * math.pi) ** 0.6
        way = normal(unit(GOLDEN * i) * girth + UP * (2 * h - 1) * 0.7)
        p = centre + UP * (h - 0.5) * long * 0.9 + unit(GOLDEN * i) * wide * girth * 0.96
        ripe = rng.random() < 0.55
        low = srgb("c2440e" if ripe else "5a1a0c") * rng.uniform(0.75, 1.1)
        point = srgb("1c0d0c" if rng.random() < 0.8 else "6e1f0a") * rng.uniform(0.7, 1.2)
        swell = rng.uniform(0.85, 1.12)
        fruit.tube(
            [p - 0.5 * r * way, p + 0.55 * r * way, p + 1.5 * r * way, p + 2.0 * r * way],
            np.array([0.7, 1.0, 0.70, 0.03]) * r * swell,
            np.array([low, low * 0.8 + point * 0.2, point, point])[:, None, :],
            (4, 4, 3, 3)[level],
            caps=False,  # The open end is in the bunch.
        )
    return fruit


class Wood:
    """A skin that a grove can place as it places a batch."""

    def __init__(self, skin):
        self.skin = skin

    def make(self, name, material, origin=None):
        return self.skin.make(name, material)


class Palm:
    """A palm as a grove takes it: wood, leaves and fruit for a level and a seed. `eyes` is every place a
    walker's eye passes, in the palm's own metres. Leaves that would hang in their faces are cut. `lee`
    is the side of its stem that the afternoon sun never reaches, as an angle about it."""

    def __init__(self, habit, name, eyes=None, lee=-math.pi / 2):
        self.habit, self.__name__, self.eyes, self.lee = habit, name, eyes, lee
        self.fruit = np.array(habit.fruit)
        self.cuts = {}

    def cut(self, seed):
        if seed not in self.cuts:
            self.cuts[seed] = lopped(self.habit, seed, self.eyes)
        return self.cuts[seed]

    def __call__(self, level, seed):
        skin, leaves = grow(self.habit, level, seed, self.cut(seed), self.lee)
        return Wood(skin), leaves, bunch(self.habit, level, seed)

    def wear(self, level):
        """What its leaves wear, if not what the grove's leaves do."""
        return ONE_SIDED[0] if self.habit.height < 3 and level == 0 else None


tall = Palm(TALL, TALL.name)
young = Palm(YOUNG, YOUNG.name)
