"""Oil palms near enough to touch, *Elaeis guineensis*.

A palm makes no bark and no branches. Each leaf clasps the stem. When the leaf is cut, or dies and
breaks, its base stands on the trunk for years. The bases fall from the bottom up, and each leaves a
ring of scar. So an old palm is ringed below and clad under its crown, and a young one is clad to
the clay. The stem never thickens, and it stands on a boot of thin roots.

The stem, its roots, the leaf bases and the feet of the lowest leaves are one skin (limbs.py). The
leaves are a second mesh. Each sways about its own foot, so a leaflet never parts from its stalk.
"""

import math
from dataclasses import dataclass, replace
from itertools import pairwise

import numpy as np
from kit import smoothstep, srgb

from . import plants
from .geometry import Batch, unit
from .habit import UP
from .limbs import STRIP, TILE, Branch, Detail, Side, Skin, normal

GOLDEN = math.radians(137.5)  # Each leaf stands this far round the stem from the one before it.
DETAIL = (
    Detail(row=0.8, least=0.11, blend=3, crotch=4, thinnest=5, facet=0.062),
    Detail(row=1.8, least=0.22, blend=2, crotch=2, thinnest=4, facet=0.11),
    Detail(row=5, least=0.6, blend=1, crotch=2, thinnest=4, facet=0.2),
    Detail(row=12, least=1.4, blend=1, crotch=2, thinnest=4, facet=0.32),
)
BURIED = 0.25  # The skin starts this far under the clay.
PLAIN = (528, 16, 600, 180)  # A cell of the leaf sheet with no picture on it.

# Tints multiply the trunk's sheet, so none can be brighter than the scan.
STEM = np.array([0.80, 0.80, 0.78])
SPLASH = np.array([0.98, 0.72, 0.50])  # Rain throws red clay up the foot.
DAMP = np.array([0.58, 0.55, 0.50])  # The stem stays wet where the crown drips and where the sun never comes.
MOSS = np.array([0.56, 0.62, 0.40])  # Green on the side away from the afternoon.
BASE = np.array([0.50, 0.43, 0.35])  # A dead leaf base is darker and browner than the stem.
CUT = np.array(
    [1.0, 0.88, 0.66]
)  # Where the blade went through, for a season. Then it weathers to the colour of the base.
ROOT = np.array([0.66, 0.50, 0.38])
STALK = np.array([0.92, 1.0, 0.50])  # The foot of a live leaf is olive.
SHEET = np.array([0.136, 0.117, 0.100])  # About the mean colour of the trunk's sheet (bark.rings).
RIB = np.array([0.215, 0.250, 0.085])
GREEN = np.array(
    [0.30, 0.46, 0.10]
)  # What the pictured blade in the leaf sheet does to a tint, for a cell that has none.
# Half of the pictured strap blade, lying on its side: its pleats then run the way a leaflet's veins do.
VEINS = (613, 404, 665, 468)
LEAF = np.array([0.269, 0.362, 0.281])
DRY = np.array([0.49, 0.226, 0.132])


@dataclass(frozen=True)
class Habit:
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


TALL = Habit(
    height=8.5,
    lean=(-0.18, 0.17),
    girth=(
        (-BURIED, 0.40),
        (0.0, 0.345),
        (0.18, 0.295),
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
)
YOUNG = Habit(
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
    pairs=(36, 16, 0, 0),
    blade=(0.74, 0.022),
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


def knobs(trunk):
    """New roots swell the foot of the stem into knobs. Higher up it is only a little out of true."""

    def lumps(p):
        x, y, z = np.asarray(p, float).T
        angle = np.arctan2(
            y - np.interp(z, trunk.path[:, 2], trunk.path[:, 1]), x - np.interp(z, trunk.path[:, 2], trunk.path[:, 0])
        )
        slow = 0.030 * np.sin(2 * angle + 1.3 * z) + 0.022 * np.sin(3 * angle - 2.9 * z + 1)
        knob = 0.085 * np.sin(7 * angle + 6 * z) * np.sin(21 * z + 2 * angle + 0.7) * smoothstep(0.46, 0.08, z)
        return slow + knob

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


def stain(skin, habit):
    """What weather does to the stem. Rain throws red clay up the foot. Water runs down from the crown and
    keeps patches dark, and the side away from the afternoon sun is green. The spear at the top is leaves
    that have not opened."""
    p, c = np.asarray(skin.p), np.asarray(skin.c)
    x, y, z = p.T
    splash = smoothstep(0.34, 0.03, z + 0.05 * np.sin(x * 31 + y * 27))
    angle = np.arctan2(y, x)
    # Patches a hand or two across, longer than they are wide, as water leaves them.
    patch = np.sin(3 * angle + 1.9 * z + 0.8) * np.sin(1.3 * z - 2 * angle + 2.1) + 0.6 * np.sin(5 * angle - 4.1 * z)
    damp = smoothstep(-0.1, 0.9, patch) * (0.35 + 0.65 * smoothstep(2.6, 0.3, z)) * (1 - splash)
    # The sun sets over the creek, to the north of the path.
    shaded = smoothstep(-0.2, 0.7, -np.sin(angle)) * smoothstep(0.1, 1.2, patch + 0.5) * smoothstep(3.2, 0.5, z)
    spear = smoothstep(habit.height - 0.05, habit.height + 0.2, z)
    tint = 1 + (SPLASH - 1) * splash[:, None]
    tint = tint * (1 + (DAMP - 1) * damp[:, None]) * (1 + (MOSS - 1) * (shaded * (1 - splash))[:, None])
    # A live stalk that passes the spear is as green as the sheet allows already.
    skin.c = list(np.minimum(1, c * tint * (1 + (STALK / STEM - 1) * spear[:, None])))


def roots(skin, trunk, level, rng):
    """The boot: new roots break out all round the foot, no thicker than a finger, and go down into the
    clay side by side. They are what makes the foot of a palm wider than its stem."""
    for i in range((72, 24, 0, 0)[level]):
        angle = i * GOLDEN + rng.uniform(-0.3, 0.3)
        height = 0.02 + 0.15 * rng.random() ** 1.5  # A brush about the foot, a hand high.
        thick = rng.uniform(0.007, 0.013)
        lean = rng.uniform(-0.6, 0.6)  # Few go straight down.
        path = []
        # It lies on the boot all the way down, and stands off it only as far as the roots under it push it.
        for k, (z, stand) in enumerate(
            ((height, -0.5 * thick), (height * 0.45, thick + 0.07 * height), (-0.08, 1.5 * thick + 0.2 * height))
        ):
            s = along(trunk, z)
            out = unit(angle + lean * k * 0.07)
            path.append(trunk.at(s) + out * (trunk.width(s) * (1.03 if k else 1) + stand))
        skin.twig(path, thick, ROOT * rng.uniform(0.65, 1.0), foot=1.3)


def leaf_base(skin, trunk, height, angle, spread, length, width, tint, fresh, sides, rng):
    """One leaf base: a crescent that clasps the stem, narrowing to the stalk, and the face where that was cut.
    `fresh` is how much of the cut's first colour is left."""
    s = along(trunk, height)
    axis = trunk.direction(s)
    out = normal(unit(angle) - (unit(angle) @ axis) * axis)
    across = np.cross(axis, out)
    way = math.cos(spread) * axis + math.sin(spread) * out
    under = math.cos(spread) * out - math.sin(spread) * axis  # The keel is on the side away from the stem.
    r, centre = trunk.width(s), trunk.at(s)
    # Across the stub and down to its keel, anticlockwise about the way it points.
    shape = np.array(
        [(-1, 0), (-0.62, 0.78), (0, 1), (0.62, 0.78), (1, 0)] if sides == 5 else [(-1, 0), (0, 1), (1, 0)]
    )
    broken = rng.random() < 0.18
    slant = rng.uniform(-0.3, 0.3)  # A blade seldom goes through square.
    cut = CUT * (rng.uniform(0.5, 0.8) if broken else rng.uniform(0.8, 1))
    cut = tint * 0.9 + (cut - tint * 0.9) * fresh
    rings = []
    for k, (reach, wide, deep, shade) in enumerate(
        ((0, 1, 1.2, tint * 0.5), (1, 0.64, 0.44, tint), (1, 0.50, 0.33, cut))
    ):
        a, b = shape[:, :1] * wide * width, shape[:, 1:] * deep * width
        if k == 0:
            # The foot lies on the stem, a little under its surface. The pocket behind a base is dark.
            turn = a / r
            points = centre - axis * b + (np.cos(turn) * out + np.sin(turn) * across) * r * 0.955
        else:
            end = reach * length + slant * a + (rng.uniform(-0.22, 0.22, a.shape) * width if broken else 0)
            points = centre + out * r * 0.93 + way * end + across * a + under * (b + (k == 2) * 0.05 * width)
        edge = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))] / TILE
        # The sheet lies on its side here, so that the scars run along the stub as its fibres do.
        u = np.full((len(points), 2), (height * 3.1 + reach * length + (k == 2) * 0.03) / STRIP)
        rings.append(skin.ring(points, shade, u, angle + edge))
    for low, high in pairwise(rings):
        skin.bridge(low, high)
    middle = np.array([skin.p[i] for i in rings[-1].ids]).mean(0)
    skin.close(rings[-1], middle - way * 0.05 * width, cut * 0.85)


def bases(skin, trunk, habit, level, feet, rng):
    """The bases that still stand: every one under the crown, fewer and fewer towards the clay."""
    if level >= 2:
        return
    half, stand = habit.base
    first, full, last = habit.clad
    for i in range(round((last - first) / habit.step)):
        height = first + i * habit.step
        angle = i * GOLDEN + rng.uniform(-0.12, 0.12)
        age = 1 - (height - first) / (
            last - first
        )  # The lowest base is the oldest. It stands widest and is worn shortest.
        fallen = rng.random() > smoothstep(first, full, height) ** 1.15
        spread, size, long = (
            0.56 + 0.34 * age + rng.uniform(-0.06, 0.06),
            rng.uniform(0.9, 1.08),
            rng.uniform(0.8, 1.15),
        )
        # A live leaf's foot needs the room.
        crowded = any(abs(height - h - 0.10) < 0.17 and abs(np.angle(np.exp(1j * (angle - a)))) < 0.5 for h, a in feet)
        if fallen or crowded or (level == 1 and i % 2):
            continue
        tint = BASE * rng.uniform(0.6, 1.1)
        sides = 5 if level == 0 and height < 3.4 else 3  # Above that no eye comes near enough to count them.
        fresh = smoothstep(0.3, 0.04, age) * rng.uniform(0.5, 1)  # Only the leaves cut in the last year or two.
        leaf_base(
            skin, trunk, height, angle, spread, stand * long * (1 - 0.35 * age), half * size, tint, fresh, sides, rng
        )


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


def veins(part):
    """Where the three by two points of half a leaflet lie in the leaf sheet: the rib along the middle of
    VEINS, and one edge of the leaflet along one edge of it."""
    x, y, r, t = VEINS
    across = ((y, (y + t) / 2), ((y + t) / 2, t))[part]
    return np.stack(np.meshgrid(np.linspace(x, r, 3), across, indexing="ij"), -1) / 1024


class Leaves(Batch):
    """Leaves that sway about their own feet. `reach` is how far each point is from the foot of its leaf."""

    def __init__(self):
        super().__init__()
        self.reach = []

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
        return obj

    def rib(self, path, reach, radius, tint, sides):
        """A round stalk in the leaves' own mesh. Its seam is underneath. `tint` is one colour for each point of the path."""
        path = np.asarray(path, float)
        axis = normal(np.gradient(path, axis=0))
        side = normal(np.cross(axis, UP))
        down = np.cross(side, axis)
        turn = np.linspace(0, math.tau, sides + 1)[None, :, None]
        ring = down[:, None] * np.cos(turn) + side[:, None] * np.sin(turn)
        colour = np.repeat(np.asarray(tint)[:, None], sides + 1, axis=1)
        self.grid(
            path[:, None] + ring * np.asarray(radius)[:, None, None], colour, plants.uv(PLAIN, sides + 1, len(path))
        )
        self.far(np.repeat(reach, sides + 1))

    def leaflets(self, path, reach, habit, level, tint, rng, near):
        """Leaflets stand in twos and threes, and not all in one plane. That is what makes an oil palm ragged."""
        pairs = habit.pairs[level]
        length, half = habit.blade
        total = reach[-1]
        if near:
            half *= (60 / pairs) ** 0.75  # Fewer leaflets are each wider, to keep the mass.
        else:
            half *= 1.3 * (1 + level)  # The cutout along the rib is the mass. These stand out of it.
        begin = 0.27  # The stalk carries spines and no leaflets.
        for j in range(pairs):
            k = begin + (1 - begin) * (j + rng.uniform(0.1, 0.9)) / pairs
            d = k * total
            p = np.array([np.interp(d, reach, path[:, i]) for i in range(3)])
            ahead = normal(np.array([np.interp(min(total, d + 0.2), reach, path[:, i]) for i in range(3)]) - p)
            side = normal(np.cross(ahead, UP))
            lift = np.cross(side, ahead)
            long = length * (0.55 + 0.45 * math.sin(math.pi * min(1, (k - begin) / (1 - begin) * 1.25 + 0.12)) ** 0.7)
            for hand in (-1, 1):
                size = long * rng.uniform(0.8, 1.08)
                # One of each group stands up from the rib and the next lies down.
                plane = (0.42, -0.18, 0.10)[(j + (hand > 0)) % 3] + rng.uniform(-0.12, 0.12)
                forward = 0.30 + 0.75 * k**2
                way = normal(hand * side * math.cos(plane) + lift * math.sin(plane) + ahead * forward)
                droop = size * rng.uniform(0.18, 0.5) * (0.6 + 0.6 * k)
                flat = normal(np.cross(way, lift)) * hand
                fold = normal(np.cross(flat, way)) * hand  # The rib is the ridge.
                colour = tint * rng.uniform(0.82, 1.16)
                if near:
                    # Folded along its rib, the edges hanging, and bending over under its own weight.
                    rows = []
                    for t, wide in ((0, 0.55), (0.5, 1), (1, 0.05)):
                        mid = p + way * size * t - UP * droop * t * t
                        edge = flat * half * wide
                        sag = fold * half * wide * 0.55 * (1 - 0.5 * t)
                        rows.append([mid - edge - sag, mid, mid + edge - sag])
                    rows = np.array(rows)
                    # The rib is paler than the blade, and a tip is the first part to dry.
                    worn = DRY * 0.5 / GREEN if rng.random() < 0.3 else colour * 0.9
                    rib = colour * [1.5, 1.32, 1.1]
                    # Two halves that share no points, so that the light breaks at the rib.
                    for part in (0, 1):
                        shades = np.array([[colour, rib], [colour, rib * 0.9], [worn, worn]])
                        self.grid(rows[:, part : part + 2], shades[:, :: 1 - 2 * part], veins(part))
                    self.far(np.tile(np.repeat(d + size * np.array([0, 0.5, 1.0]) * 0.6, 2), 2))
                else:
                    w = flat * half
                    mid = p + way * size * 0.6 - UP * droop * 0.36
                    tip = p + way * size - UP * droop
                    card = [[p - w, p + w], [mid - w, mid + w], [tip - 0.06 * w, tip + 0.06 * w]]
                    self.grid(card, colour, plants.uv(plants.BLADE, 2, 3))
                    self.far(np.repeat(d + size * np.array([0, 0.36, 0.6]), 2))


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


def grow(habit, level, seed):
    """Wood and leaves about the foot of the palm, before they have materials."""
    rng = np.random.default_rng([seed, 97])
    trunk = column(habit, level)
    skin = Skin(DETAIL[level], knobs(trunk))
    leaves = Leaves()
    near = habit.height < 3  # Its leaflets hang at the height of an eye.
    rows = (11, 7, 5, 4)[level] + (2 if near and level == 0 else 0)
    sides = (5 if near else 4, 3, 3, 3)[level]
    taken = []
    for index, (joined, foot, angle, tilt, length, droop, sweep, age) in enumerate(crown(habit, level, trunk, rng)):
        path = midrib(foot, angle, tilt, length, droop, sweep, 4 * rows)
        reach = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        thick = np.interp(reach / reach[-1], [0, 0.07, 0.25, 1], [0.060, 0.047, 0.032, 0.006])
        thick *= min(1, habit.length / 3.6)
        start = 0.36 if joined else 0.0  # A joined leaf's first hand's breadth is skin.
        if joined:
            stop = int(np.searchsorted(reach, 0.62))
            stalk = Branch(path[: stop + 1], thick[: stop + 1] * 1.04, tint=STALK * (1 - 0.3 * age))
            trunk.kids.append(Side(along(trunk, foot[2]), stalk))
            taken.append((foot[2], angle))
        first = int(np.searchsorted(reach, start))
        keep = np.unique(np.linspace(first, len(path) - 1, rows).astype(int))
        if level < 3:
            # The stalk is the colour of its foot where it leaves the skin, and greener further out.
            green = smoothstep(0.3, 1.3, reach[keep])[:, None]
            dull = SHEET * STALK * (1 - 0.3 * age)
            leaves.rib(
                path[keep], reach[keep], thick[keep] * 1.1, dull + (RIB * (1 - 0.25 * age) - dull) * green, sides
            )
        colour = LEAF * (1.12 - 0.36 * age) * rng.uniform(0.85, 1.12)
        if habit.pairs[level]:
            leaves.leaflets(
                path, reach, habit, level, colour, np.random.default_rng([seed, index, 7]), near and level == 0
            )
        if not (near and level == 0):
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
    bases(skin, trunk, habit, level, taken, rng)
    roots(skin, trunk, level, rng)
    if level < 2:
        # The boot is knobbly, and the stem above it is not. Spend the rings there.
        skin.detail = replace(DETAIL[level], row=0.3, least=0.07 * (1 + level))
        ring, s = skin.run(trunk, ring, 0, along(trunk, min(0.55, min(habit.feet) - 0.22)))
        skin.detail = DETAIL[level]
    skin.grow(trunk, ring, s)
    stain(skin, habit)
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


def tall(level, seed):
    skin, leaves = grow(TALL, level, seed)
    return Wood(skin), leaves, bunch(TALL, level, seed)


def young(level, seed):
    skin, leaves = grow(YOUNG, level, seed)
    return Wood(skin), leaves, bunch(YOUNG, level, seed)


tall.fruit = np.array(TALL.fruit)
young.fruit = np.array(YOUNG.fruit)
