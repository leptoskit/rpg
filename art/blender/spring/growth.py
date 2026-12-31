"""What grows at the Spring: ferns and broad leaves at his knees, then trunks and saplings, then the dark wall.

Every plant stands on a site that `layout.py` gives, and is made from the Landing's leaves and bark. A leaf he
can come near is a blade modelled on the pachira scan. A leaf he cannot reach is on a card: a bough drawn from
the same scan by `cards.py`, or a frond from the Landing's leaf sheet.
"""

import math

import barks
import cards
import grey
import ground
import layout
import numpy as np
from kit import fbm, smoothstep
from place import litter, materials, plants
from place.geometry import Batch, unit
from place.habit import DETAIL, girth, lumps, nearest, spline
from place.limbs import STRIP, TILE, Branch, Side, Skin, normal
from place.plants import FERN, FROND, UP, uv
from woodland import broadleaf

# Tints over the pachira scan. It is a very dark leaf, so the bushes are lifted as the sheets of boughs are.
# The scan is a yellow green, with a third as much blue as red. A leaf of the forest floor is a blue green,
# and the drawing's wall has as much blue as red, so every tint here gives the scan its blue back.
BROAD = cards.LIFT * np.array([[0.55, 0.82, 0.85], [0.46, 0.74, 0.90], [0.66, 0.88, 0.75], [0.42, 0.68, 0.85]])
TURNED = np.array([3.2, 2.4, 0.6])  # An old leaf that has gone yellow.
# The great leaves at his knees are older and darker than a bush's, and they shine.
DEEP = cards.LIFT * np.array([[0.34, 0.58, 0.62], [0.30, 0.52, 0.62], [0.40, 0.64, 0.58]])
# Tints over the sheets of boughs and of dead leaves, which hold their own colour.
LEAFY = np.array([[0.62, 0.95, 1.0], [0.52, 0.85, 1.0], [0.70, 0.95, 0.90], [0.46, 0.78, 0.95]])
# A leaf that fell this week is yellow. The rest have gone the brown of the earth, which the sheet's orange
# needs some of its blue back for, but not so much that a leaf in the sun goes grey.
FELL = np.array([0.75, 0.62, 0.48])
DEAD = np.array([[0.48, 0.55, 0.95], [0.40, 0.44, 0.75], [0.34, 0.40, 0.80], [0.52, 0.48, 0.70]])
WHOLE = (0, 0, 1024, 1024)  # All four boughs on one card, for a tree far off.
FRESH = np.array([0.72, 1.0, 0.52])  # Over the Landing's leaf sheet: a fern or a great leaf in the open.
WOOD = np.array([0.16, 0.13, 0.09])
STALK = np.array([0.20, 0.30, 0.10])
SHADE = np.array([0.011, 0.02, 0.013])  # The dark between the leaves of the wall.
# Tints for each of the three barks, over its own sheet: pale and flaking, dark with moss, and crusted with lichen.
BARKS = np.array(
    [
        [[0.70, 0.68, 0.64], [0.58, 0.57, 0.53], [0.64, 0.66, 0.60]],
        [[0.92, 0.92, 0.95], [0.78, 0.78, 0.80], [1.0, 0.98, 0.98]],
        [[0.78, 0.76, 0.70], [0.66, 0.65, 0.60], [0.72, 0.74, 0.66]],
    ]
)
DAMP = np.array([0.42, 0.40, 0.36])  # A trunk's foot, dark with the wet of the ground.
MOSS = np.array([0.45, 0.74, 0.30])
NEAR = 2.0  # A leaf nearer his path than this is folded along its rib, and no flat card.


def reach(at):
    """How near he can come to each point, in metres: to the path, the stones and the lines he and the goat walk."""
    at = np.atleast_2d(np.asarray(at, float))
    lines = [layout.PATH, [layout.END, layout.MAP.spots["fern_bank"]], *layout.walks()]
    return np.minimum.reduce([layout.to_line(at, line) for line in lines])


def rows(near, level):
    """How many rows of points a modelled leaf gets. None means a diamond will do."""
    steps = 5 if near < NEAR else 4 if near < 3.5 else 3 if near < 6.5 else 0
    return max(0, steps - level) if steps - level >= 3 else 0


def folded(batch, origin, angle, length, pitch, twist, tint, steps, crease=0.5, droop=0.3, across=3, slim=None):
    """A blade of the pachira scan, folded along its rib as a living leaf is, and bent by its own weight.

    `crease` is how far each half is turned up, in radians. With five points `across`, the halves are cupped as
    well, which a leaf as long as his forearm needs. `slim` narrows it, or widens it: a bush's long leaves are
    slim, and the great leaves of the forest floor are half as wide as they are long.
    """
    if slim is None:
        slim = 0.62 if length > 0.3 else 0.8 if length > 0.22 else 1.0
    v = np.linspace(0, 1, steps)
    u = np.linspace(-1, 1, across)
    side = unit(angle + math.pi / 2)
    axis = unit(angle) * math.cos(pitch) + UP * math.sin(pitch)
    face = np.cross(axis, side)
    rib = origin + np.outer(v * length, axis) + np.outer((0.42 * v * (1 - v) - droop * v**2.4) * length, UP)
    wide = 0.034 + 0.137 * np.sin(v * math.pi) ** 0.85
    roll = v * twist
    out = np.outer(np.cos(roll), side) + np.outer(np.sin(roll), face)
    up = np.outer(np.cos(roll), face) - np.outer(np.sin(roll), side)
    # Each half rises from the rib, and its margin turns down again a little.
    rise = np.abs(u) * math.sin(crease) - 0.3 * np.abs(u) ** 3 * math.sin(crease)
    span = u * math.cos(crease)
    points = rib[:, None, :] + (length * wide * slim)[:, None, None] * (
        span[None, :, None] * out[:, None, :] + rise[None, :, None] * up[:, None, :]
    )
    # A blade wider than the scan's is the scan's, stretched: its picture never runs past the leaf in the scan.
    over = (u[None, :, None] * (wide * min(slim, 1.0))[:, None, None]) * (cards.INSET * np.array([315, 84]))
    batch.grid(points, tint, ([294, 641] + np.outer(v, [-88, 330])[:, None, :] + over) / 1024)


def foot(at, sink=0.03):
    return np.array([*at, float(ground.land(at)[0]) - sink])


# --- At his knees ----------------------------------------------------------


def fern(batch, at, size, seed, level, cell=FROND, tone=1.0):
    """A crown of arching fronds. Each is a strip three points wide, bent along its rib."""
    rng = np.random.default_rng(seed)
    count = int(rng.integers(8, 13)) if level < 2 else 6
    n = max(3, ((8, 6, 4, 3) if size > 0.7 else (6, 4, 3, 3))[level])
    t = np.linspace(0, 1, n)
    wide = (0.135 if cell is FROND else 0.17) * rng.uniform(0.85, 1.1)
    base = foot(at, 0.02)
    for k in range(count):
        a = k * 2.4 + rng.uniform(-0.3, 0.3)
        length = size * rng.uniform(0.7, 1.12)
        # The young fronds in the middle stand up. The old ones lie out.
        rise = rng.uniform(0.2, 1.0)
        way, side = unit(a), unit(a + math.pi / 2)
        climb = rise * 0.75 * t + 0.95 * t * (1 - t) - 0.2 * (1 - rise) * t * t
        path = base + np.outer(t * length * (0.92 - 0.35 * rise), way) + np.outer(length * climb, UP)
        path += np.outer(t * t, side) * length * rng.uniform(-0.18, 0.18)
        roll = rng.uniform(-0.5, 0.5) * t
        edge = (np.outer(np.cos(roll), side) + np.outer(np.sin(roll), UP)) * length * wide
        lift = 0.22 * length * wide * UP
        strip = np.stack([path - edge + lift, path, path + edge + lift], 1)
        tint = np.broadcast_to(FRESH * tone * rng.uniform(0.62, 1.0), strip.shape) * (0.72 + 0.28 * t)[:, None, None]
        batch.grid(strip, tint, uv(cell, 3, n))


def deep_leaves(leaves, wood, at, size, seed, near, level):
    """A plant of the forest floor with big, dark, shining leaves, each on its own arching stalk.

    Above a metre and a quarter it is a clump as tall as a man: more leaves, each as long as his arm and half
    as wide, held out flat to the little light there is.
    """
    rng = np.random.default_rng(seed)
    base = foot(at)
    tone = DEEP[seed % len(DEEP)] * rng.uniform(0.8, 1.0)
    close = near < NEAR and level == 0
    steps = max(3, (9 if close else 6) - 2 * level)
    clump = size > 1.25
    for k in range(int(rng.integers(8, 14) if clump else rng.integers(5, 10))):
        a = k * 2.4 + rng.uniform(-0.35, 0.35)
        stalk, lean = size * rng.uniform(0.3 if clump else 0.35, 0.85 if clump else 1.0), rng.uniform(0.2, 0.75)
        top = base + UP * stalk * math.cos(lean) + unit(a) * stalk * math.sin(lean)
        knee = (base + top) / 2 + unit(a) * 0.07 * stalk + UP * 0.04 * stalk
        wood.tube([base, knee, top], np.array([0.008, 0.006, 0.004]) * (0.6 + 0.5 * size), STALK * 0.25, 4, caps=False)
        long = rng.uniform(0.45, 0.78) if clump else (0.24 + 0.3 * size) * rng.uniform(0.75, 1.15)
        tint = tone * rng.uniform(0.75, 1.0) if rng.random() > 0.05 else TURNED * 0.8
        folded(
            leaves,
            top,
            a + rng.uniform(-0.4, 0.4),
            long,
            rng.uniform(-0.3, 0.3) if clump else rng.uniform(-0.1, 0.5),
            rng.uniform(-0.5, 0.5),
            tint,
            steps,
            rng.uniform(0.15, 0.35) if clump else rng.uniform(0.3, 0.6),
            rng.uniform(0.25, 0.6),
            5 if close else 3,
            rng.uniform(1.25, 1.6) if clump else rng.uniform(0.9, 1.3),
        )


def shrub(leaves, wood, at, tall, seed, steps):
    """A bush of thin stems that lean out, with leaves held flat on alternate sides of each."""
    rng = np.random.default_rng(seed)
    base = foot(at)
    tone = BROAD[seed % len(BROAD)] * rng.uniform(0.72, 1.0)
    size = 0.13 + 0.05 * min(tall, 2.0)
    t = np.linspace(0, 1, 6)
    for j in range(max(3, round(2.5 + 2.5 * tall + rng.uniform(-0.5, 0.5)))):
        a = j * 2.4 + rng.uniform(-0.4, 0.4)
        lean, length = rng.uniform(0.12, 0.55), tall * rng.uniform(0.65, 1.1)
        path = base + np.outer(length * t * (1 - 0.22 * lean * t), UP) + np.outer(length * lean * t**1.6, unit(a))
        path += np.outer(np.sin(t * 5 + j) * 0.02 * length, unit(a + math.pi / 2))
        wood.tube(path, (0.005 + 0.007 * tall) * (1.05 - t), WOOD, 4 if steps else 3, caps=False)
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        count = max(6, round(5 + length * 12))
        for k in range(count):
            f = (0.22 + 0.78 * (k + rng.uniform(0, 0.6)) / count) * along[-1]
            p = np.array([np.interp(f, along, path[:, axis]) for axis in range(3)])
            hand = a + (1 if k % 2 else -1) * rng.uniform(0.9, 1.7)
            long = size * rng.uniform(0.75, 1.25)
            # An old leaf here and there has turned.
            tint = tone * rng.uniform(0.8, 1.0) if rng.random() > 0.03 else TURNED
            tilt, twist = rng.uniform(-0.45, 0.4), rng.uniform(-0.9, 0.9)
            if steps >= 5:
                folded(leaves, p, hand, long * 1.2, tilt, twist, tint, steps, rng.uniform(0.3, 0.55), 0.3)
            elif steps:
                broadleaf.blade(leaves, p, hand, long, tilt, twist, tint, steps, cards.INSET)
            else:
                broadleaf.spear(leaves, p, hand, long * 1.15, tilt, twist, tint, cards.INSET)


def floor(wear, level):
    """Ferns, bushes and great leaves on the open ground, along the foot of the thicket and at its edge."""
    fronds, blades, wood = Batch(), Batch(), Batch()
    for i, (x, y, size) in enumerate(layout.FERNS):
        fern(fronds, (x, y), size, 300 + i, level)
    rng = np.random.default_rng(5)
    for i, at in enumerate(layout.foot(1.5, 5)):
        fern(fronds, at, rng.uniform(0.55, 1.0), 400 + i, level, tone=0.8)
    # Great dark leaves stand in front of the bushes, all the way round, and thickest beside the path.
    sites = layout.foot(0.8, 17, (-0.5, 0.25), 0.8)
    near = reach(sites)
    for i, at in enumerate(sites):
        if near[i] > 2.5 and i % (2 if near[i] > 5.0 else 4) == 0:
            # A clump as tall as a man closes the far bank. None stands where it would hide the water from him
            # as he comes down the path.
            deep_leaves(blades, wood, at, rng.uniform(1.3, 2.1), 700 + i, near[i], level)
        elif i % 2 == 0 or near[i] < 3.0:
            deep_leaves(blades, wood, at, rng.uniform(0.5, 1.25), 700 + i, near[i], level)
    sites = layout.foot(1.0, 19, (0.1, 1.4))
    near = reach(sites)
    for i, at in enumerate(sites):
        shrub(blades, wood, at, rng.uniform(0.5, 1.3), 1000 + i, rows(near[i], level))
    sites = layout.floor()
    near = reach(sites)
    for i, at in enumerate(sites):
        kind = rng.random()
        if kind < 0.3:
            fern(fronds, at, rng.uniform(0.28, 0.6), 2000 + i, level, FERN, 0.85)
        elif kind < 0.55:
            deep_leaves(blades, wood, at, rng.uniform(0.25, 0.7), 2000 + i, near[i], level)
        else:
            shrub(blades, wood, at, rng.uniform(0.25, 0.95), 2000 + i, rows(near[i], level))
    # The first row of the thicket is bushes he can touch from the path.
    edge = [(middle, size, seed) for middle, size, seed, row, *_ in layout.masses() if row == 0]
    near = reach([middle[:2] for middle, _, _ in edge])
    for (middle, size, seed), close in zip(edge, near, strict=True):
        if layout.depth(middle[None, :2])[0] < -0.1:
            shrub(blades, wood, middle[:2], size[2] / 0.55 * 0.85, seed, rows(close, level))
    plants.wind(fronds.make("floor_leaves", wear["sheet"]))
    plants.wind(blades.make("bushes", wear["broad"]))
    wood.make("bush_wood", wear["twig"])


# --- Trunks and saplings ---------------------------------------------------


def bole(skin, at, radius, tall, seed, tint, lean=(0.0, 0.0), fork=0.0):
    """One forest trunk as a closed skin, with a foot that swells into the earth.

    `lean` is how many degrees it leans, and the heading it leans to. With `fork` it divides at that height, and
    the two stems lean apart.
    """
    rng = np.random.default_rng(seed)
    base = foot(at, 0.25)
    heading = math.radians(lean[1])
    slope = math.tan(math.radians(lean[0])) * np.array([math.sin(heading), math.cos(heading)])
    sway, bend = rng.normal(0, 0.02, 2) + slope, rng.normal(0, 0.25, 2)
    heights = np.unique(np.r_[0, 0.3, np.arange(1.5, tall, 2.5), tall])
    points = np.array([base + [*(sway * h + bend * math.sin(h / tall * 2.2)), h] for h in heights])
    limb = None
    if fork:
        # Above the fork the stems part: this one a little, and the other more.
        apart = unit(rng.uniform(0, math.tau))[:2]
        above = np.clip(heights - fork, 0, None)
        points[:, :2] += np.outer(above * 0.16 + 0.03 * above**1.5 / max(1.0, tall - fork) ** 0.5, apart)
        crotch = np.array([*(base[:2] + sway * fork + bend * math.sin(fork / tall * 2.2)), base[2] + fork])
        rise = np.r_[0.0, 0.6, 1.6, np.arange(3.5, tall - fork, 2.5)]
        way = np.outer(rise * 0.34 - 0.02 * rise**1.5, -apart)
        limb = np.column_stack([crotch[:2] + way + np.outer(rise, sway), crotch[2] + rise])
    path = spline(points, 0.25)
    h = path[:, 2] - base[2]
    trunk = Branch(path, radius * (1 - 0.35 * h / tall), tint=tint)
    if limb is not None:
        other = spline(limb, 0.25)
        thin = np.interp(
            np.linspace(0, 1, len(other)), [0, 1], [0.74 * radius * (1 - 0.35 * fork / tall), 0.4 * radius]
        )
        trunk.kids.append(Side(nearest(trunk, crotch), Branch(other, thin, tint=tint)))
        girth(trunk, radius, 0.5 * radius)
    trunk.radius = trunk.radius * (1 + 0.75 * np.exp(-np.clip(h - 0.25, 0, None) / 0.4))
    n = skin.detail.sides(trunk.width(0))
    angle = np.arange(n) * math.tau / n
    d = trunk.direction(0)
    first = normal(np.cross([0, 1, 0], d))
    step = max(1, round(math.tau * trunk.width(0) / STRIP)) / n
    u = np.column_stack([np.arange(n), np.arange(1, n + 1)]) * step
    ring = skin.ring(skin.plain(trunk, 0, first, np.cross(d, first), angle), tint, u, np.zeros(n))
    skin.grow(trunk, ring, 0)
    return trunk


def weathered(skin, seed):
    """Darken every trunk of a skin where it stands in the damp, and green it a little way up one side."""
    p, c = np.array(skin.p), np.array(skin.c)
    above = p[:, 2] - ground.land(p[:, :2])
    damp = smoothstep(0.7, 0.05, above) * (0.6 + 0.4 * smoothstep(-0.3, 0.3, fbm(p, 2.3, 2, seed=seed)))
    c += (c * DAMP - c) * (0.8 * damp)[:, None]
    green = smoothstep(2.6, 0.3, above) * smoothstep(-0.1, 0.5, fbm(p * [1, 1, 0.4], 1.1, 3, seed=seed + 1))
    c += (c * MOSS / MOSS.max() - c) * (0.55 * green)[:, None]
    skin.c = list(c)


def sapling(skin, leaves, wood, at, tall, seed, steps):
    """A thin stem with a few tiers of side shoots, each with its leaves."""
    rng = np.random.default_rng(seed)
    lean = (rng.uniform(2, 9), rng.uniform(0, 360))
    stem = bole(skin, at, 0.03 + 0.006 * tall, tall, seed, BARKS[0, seed % 3] * 0.8, lean)
    tone = BROAD[seed % len(BROAD)] * rng.uniform(0.8, 1.0)
    shoots = round(5 + 2 * tall)
    for j in range(shoots):
        s = stem.length * (0.42 + 0.58 * (j + 0.5) / shoots)
        a = j * 2.4 + rng.uniform(-0.3, 0.3)
        start = stem.at(s)
        end = start + unit(a) * rng.uniform(0.45, 1.1) * (1.15 - 0.5 * j / shoots) + UP * rng.uniform(-0.05, 0.3)
        mid = (start + end) / 2 + UP * 0.06
        wood.tube([start, mid, end], [0.011, 0.007, 0.002], WOOD, 4, caps=False)
        for k in range(8):
            p = start + (end - start) * (0.25 + 0.75 * k / 7)
            hand = a + (1 if k % 2 else -1) * rng.uniform(0.8, 1.5)
            long, tilt, twist = rng.uniform(0.17, 0.27), rng.uniform(-0.5, 0.3), rng.uniform(-0.8, 0.8)
            if steps:
                broadleaf.blade(leaves, p, hand, long, tilt, twist, tone * rng.uniform(0.8, 1.0), steps, cards.INSET)
            else:
                broadleaf.spear(leaves, p, hand, long * 1.15, tilt, twist, tone * rng.uniform(0.8, 1.0), cards.INSET)


def rope(batch, line, radius, rng):
    """A liana: a woody rope, with a thinner one wound round it where it is thick enough to show."""
    line = np.asarray(line, float)
    tint = np.array([0.46, 0.40, 0.34]) * rng.uniform(0.7, 1.0)
    batch.tube(line, radius, tint, 6, 1 / TILE, caps=False, rough=0.12)
    if radius < 0.02:
        return
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    s = np.linspace(0, along[-1], max(8, round(along[-1] / 0.12)))
    centre = np.column_stack([np.interp(s, along, line[:, k]) for k in range(3)])
    way = normal(np.gradient(centre, axis=0))
    side = normal(np.cross(way, [0.3, 0.2, 0.93]))
    turn = s * math.tau / 0.9
    wound = centre + (np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * np.cross(way, side)) * radius * 1.25
    batch.tube(wound, radius * 0.45, tint * 0.8, 4, 1 / TILE, caps=False)


def trunks(wear, level):
    """The trunks in and just behind the edge, the saplings between them, the lianas, and the trunks beyond."""
    skins = [Skin(DETAIL[level], lambda p: 0.5 * lumps(p)) for _ in range(3)]
    blades, wood, far = Batch(), Batch(), Batch()
    top = layout.CANOPY + 2.0
    for i, (x, y, radius, tall, _, kind, lean, heading, fork) in enumerate(layout.TRUNKS):
        bole(skins[kind], (x, y), radius, min(tall, top), 40 + i, BARKS[kind, i % 3], (lean, heading), fork)
    for i, (x, y, radius, tall, _) in enumerate(layout.LIT):
        bole(skins[i % 3], (x, y), radius, min(tall, top), 60 + i, BARKS[i % 3, i % 3])
    near = reach([each[:2] for each in layout.SAPLINGS])
    for i, (x, y, tall) in enumerate(layout.SAPLINGS):
        sapling(skins[0], blades, wood, (x, y), tall, 70 + i, rows(near[i], level))
    for kind, (name, bark) in enumerate((("pale", "pale"), ("mossy", "mossy"), ("lichen", "bark"))):
        weathered(skins[kind], 80 + kind)
        skins[kind].make(f"trunks_{name}", wear[bark])
    plants.wind(blades.make("sapling_leaves", wear["broad"]))
    wood.make("sapling_wood", wear["twig"])
    rng = np.random.default_rng(13)
    for line, radius in layout.lianas():
        rope(far, line, radius, rng)
    for x, y, radius, tall in layout.back_trunks():
        t = np.array([-0.03, 0, 0.03, 0.12, 0.3, 0.6, 1.0])
        z = t * min(tall, top)
        lean, bend = rng.normal(0, 0.035, 2), rng.normal(0, 0.3, 2)
        path = np.column_stack([*(c + l * z + b * np.sin(t * 2.2) for c, l, b in zip((x, y), lean, bend)), z])
        path[:, 2] += layout.height((x, y))
        girth_ = radius * (1 + 0.7 * np.exp(-np.clip(z, 0, None) / 0.45)) * (1 - 0.35 * t)
        tint = np.array([0.60, 0.58, 0.56]) * rng.uniform(0.55, 1.0)
        far.tube(path, girth_, tint, 7 - level, 1 / TILE, caps=False, rough=0.05)
    # A few fallen sticks lie on the floor.
    sites = layout.floor(260, 29)[:: 6 * (level + 1)]
    for at in sites:
        a, long = rng.uniform(0, math.tau), rng.uniform(0.4, 1.3)
        t = np.linspace(-0.5, 0.5, 4)
        line = at + np.outer(t * long, unit(a)[:2]) + np.outer(np.sin(t * 4), unit(a + 1.57)[:2]) * 0.05 * long
        thick = rng.uniform(0.007, 0.016)
        path = np.column_stack([line, ground.land(line) + thick * 0.7])
        far.tube(path, thick, [0.34, 0.27, 0.2], 4, caps=True)
    far.make("far_trunks", wear["forest"])


# --- The wall and the roof -------------------------------------------------


def card(batch, p, along, across, length, tint, cell):
    """A square card from a sheet of leaves: `along` runs from its stalk to its tip."""
    half = across * length / 2
    end = p + along * length
    batch.grid([[p - half, p + half], [end - half, end + half]], tint, uv(cell, 2, 2))


def clothe(batch, middle, size, seed, count, long, light, towards=None, whole=False):
    """Hang boughs on a mass, turned out and a little down.

    `towards` is the side he sees it from. Without it he sees every side.
    """
    rng = np.random.default_rng([seed, 3])
    way = rng.normal(size=(count * 3, 3))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    if towards is not None:
        way = way[way @ towards > -0.3]
    way = way[:count]
    # The same swellings as the dark mass behind, so that the leaves sit on it. Some hang clear of it.
    swell = 1 + 0.34 * fbm(way + seed * 1.37, 2.6, 4, seed=seed)
    at = middle + way * size * (swell * rng.uniform(0.95, 1.3, len(way)))[:, None]
    for p, out in zip(at, way, strict=True):
        loose = rng.normal(size=3)
        along = normal(loose - (loose @ out) * out + 0.35 * out - 0.45 * UP)
        across = normal(np.cross(along, out))
        turn = rng.uniform(-0.6, 0.6)
        across = across * math.cos(turn) + out * math.sin(turn)
        tint = (LEAFY[rng.integers(len(LEAFY))] * light * rng.uniform(0.7, 1.0)).clip(0, 1)
        cell = WHOLE if whole else cards.BOUGHS[rng.integers(len(cards.BOUGHS))]
        card(batch, p, along, across, rng.uniform(*long), tint, cell)


def wall(wear, level):
    """The thicket beyond the first bushes: dark masses, hung with boughs on the side he can see."""
    boughs, shade, stems = Batch(), Batch(), Batch()
    # For each row: cards to a square metre, and how long a card is. A bough is 0.8 m at its true size.
    cover = {1: (8.0, (0.7, 0.95)), 2: (6.5, (0.9, 1.25)), 3: (1.9, (2.2, 3.0)), 4: (1.1, (2.2, 3.0))}
    rng = np.random.default_rng(15)
    for middle, size, seed, row, light, lift in layout.masses():
        if row == 0:
            continue
        grey.lump(shade, middle, size * (0.82 if lift else 1.0), seed, SHADE, 7, 10)
        nudge = 0.3
        slope = [layout.outside([middle[:2] + d])[0] - layout.outside([middle[:2] - d])[0] for d in np.eye(2) * nudge]
        # A mass over the path, or up on a stem, is seen from below and from every side.
        inward = None if seed >= 5000 or lift else -np.array([*slope, 0.0]) / max(np.linalg.norm(slope), 1e-6)
        each, long = cover[row]
        count = int(math.tau * size[0] * size[2] * each / (level + 1))
        clothe(boughs, middle, size, seed, count, long, light, inward, whole=row >= 3)
        if lift:
            # The young tree whose crown this is: a pole that leans a little, from the ground into its leaves.
            at = middle[:2] + rng.normal(0, 0.25, 2)
            t = np.linspace(0, 1, 6)[:, None]
            path = np.array([*at, layout.height(at) - 0.1]) + (middle - [*at, layout.height(at) - 0.1]) * t
            path[:, :2] += rng.normal(0, 0.18, 2) * np.sin(np.pi * t)
            thick = rng.uniform(0.045, 0.085) * (1 - 0.4 * t.ravel())
            stems.tube(
                path, thick, np.array([0.6, 0.55, 0.45]) * rng.uniform(0.6, 1.0), 6 - level, 1 / TILE, caps=False
            )
    plants.wind(boughs.make("thicket", wear["boughs"]))
    stems.make("thicket_stems", wear["forest"])
    return shade


def rims(batch):
    """Boughs round each gap in the roof, and a few across the widest, so that the sun comes down through leaves."""
    sun = layout.to_sun()[:2] / np.linalg.norm(layout.to_sun()[:2])
    across_sun = np.array([-sun[1], sun[0]])
    rng = np.random.default_rng(37)
    for hole, half in layout.gaps():
        size = min(1.0, 1.1 * min(half))
        around = round(14 + 10 * max(half))
        for k in range(around):
            a = math.tau * k / around + rng.uniform(-0.15, 0.15)
            edge = hole + math.cos(a) * half[0] * sun + math.sin(a) * half[1] * across_sun
            inward = normal([*(hole - edge), 0.0])
            length = size * rng.uniform(0.8, 1.2)
            # The stalk is in the roof, and part of the bough reaches out over the gap.
            p = np.array([*edge, layout.CANOPY + rng.uniform(-0.9, 0.3)]) - inward * length * rng.uniform(0.4, 0.75)
            along = normal(inward + UP * rng.uniform(-0.35, 0.2) + rng.normal(0, 0.25, 3))
            card(batch, p, along, normal(np.cross(along, UP)), length, LEAFY[k % len(LEAFY)] * 0.9, cards.BOUGHS[k % 4])
        for k in range(6 if min(half) > 1.2 else 0):
            a, far = rng.uniform(0, math.tau), rng.uniform(0.15, 0.7)
            p = hole + far * (math.cos(a) * half[0] * sun + math.sin(a) * half[1] * across_sun)
            along = normal([*unit(rng.uniform(0, math.tau))[:2], rng.uniform(-0.3, 0.1)])
            p = np.array([*p, layout.CANOPY + rng.uniform(-0.6, 0.6)]) - along * 0.4
            card(batch, p, along, normal(np.cross(along, UP)), 0.8, LEAFY[k % len(LEAFY)] * 0.9, cards.BOUGHS[k % 4])


def roof(wear, level, shade):
    """The dark roof with its gaps for the sun, and the boughs that hang under it."""
    boughs = Batch()
    grey.roof(shade, SHADE * 0.8)
    for i, (x, y, z, wide) in enumerate(layout.boughs()):
        middle, size = np.array([x, y, z]), np.array([wide, wide, wide * 0.55])
        grey.lump(shade, middle, size, 7000 + i, SHADE, 7, 10)
        clothe(boughs, middle, size, 7000 + i, 40 // (level + 1), (2.0, 2.6), 1.0, -UP, whole=True)
    rims(boughs)
    plants.wind(boughs.make("boughs", wear["boughs"]))
    shade.make("leaf_shade", wear["shade"])


def young_palm(level, seed):
    """The Landing's oil palm before it has borne: no fruit yet, and no dead frond left hanging."""
    return plants.palm(level, seed, young=True)


def palms(out, level, wear):
    """The oil palms. The drawing's stands on the pool's far bank, and the others are in the thicket.

    The Landing's palm is a grown one, 8.5 m to its crown. A younger one is the same palm with its stem in the
    earth, so that its fronds stay full size.
    """
    grove = plants.Grove(out, level, bark=wear["forest"])
    for i, (x, y, tall, heading) in enumerate(layout.PALMS):
        scale = 0.9
        base = foot((x, y), max(0.1, scale * 8.5 - tall))
        grove.put(young_palm, f"palm_{i + 1}", base, 41 + i, scale, math.radians(90 - heading), 1 + (i > 0))


# --- What has fallen -------------------------------------------------------


def fallen(batch, rng, at, land, long, tone=1.0, curl=1.0):
    """One dead leaf on the ground: a card that follows the earth, with its tip and one edge curled up."""
    a = rng.uniform(0, math.tau)
    way, side = unit(a)[:2], unit(a + math.pi / 2)[:2]
    ends, edges = np.array([-0.5, 0.0, 0.5])[:, None, None], np.array([-1, 1])[None, :, None]
    spots = at + ends * long * way + edges * 0.205 * long * side
    z = np.array([[land(x, y) for x, y in row] for row in spots]) + 0.003
    z[2] += long * rng.uniform(0, 0.16) * curl
    z[:, int(rng.integers(2))] += long * rng.uniform(0, 0.12) * curl
    tint = (
        FELL * rng.uniform(0.6, 0.9) if rng.random() < 0.1 else DEAD[rng.integers(len(DEAD))] * rng.uniform(0.55, 1.0)
    )
    batch.grid(np.dstack([spots, z]), tint * tone, uv(cards.DEAD[rng.integers(len(cards.DEAD))], 2, 3))


def litter_fall(wear, level, points, faces):
    """Dead leaves: over the floor, thick under the bushes and thin on the path, on the pool's bed, and afloat."""
    land = litter.ground_height(points, faces)
    rng = np.random.default_rng(23)
    at = rng.uniform([-13, -9.5], [7, 16], ((44000, 22000, 9000, 3000)[level], 2))
    _, _, _, dry, trodden = ground.survey(at)
    # They lie in drifts: thick in the hollows and against whatever stops them, and thin between.
    drifts = 0.3 + 0.7 * smoothstep(-0.05, 0.35, fbm(layout.flat(at), 0.55, 3, seed=27)) ** 1.5
    stopped = [layout.SILK_COTTON, *(each[:2] for each in layout.TRUNKS), *(each[:2] for each in layout.SAPLINGS)]
    against = np.linalg.norm(at[:, None] - np.array(stopped)[None], axis=2).min(1)
    drifts = np.maximum(drifts, smoothstep(1.3, 0.4, against))
    keep = (dry > 0.06) & (layout.outside(at) < 2.0) & (rng.random(len(at)) < (1 - 0.93 * trodden) * drifts)
    # The pool keeps what falls in it. Black leaves lie on its bed, most where the water is still.
    sunk = (dry < -0.12) & (rng.random(len(at)) < 0.05 + 0.2 * smoothstep(0.2, 1.5, -dry))
    batch = Batch()
    for xy in at[keep]:
        fallen(batch, rng, xy, land, rng.uniform(0.14, 0.3))
    for xy in at[sunk]:
        fallen(batch, rng, xy, land, rng.uniform(0.14, 0.3), 0.45, 0.3)
    batch.make("fallen_leaves", wear["dead"])
    # A few float, close under the banks and behind the stones, where nothing carries them off. None is near
    # the way the leaf he floats will go.
    at = rng.uniform([-7, 0.5], [6, 13.5], (3000, 2))
    inside = layout.depth(at)
    way = np.array([math.sin(layout.STONES_TURN), math.cos(layout.STONES_TURN)])
    crossing = layout.to_line(at, [layout.STONES, layout.STONES + 3.4 * way])
    clear = (layout.to_line(at, layout.MAP.voyage) > 0.8) & (crossing > 0.35) & (inside > 0.07)
    lee = at[clear & ((inside < 0.5) | (crossing < 0.8))]
    afloat = Batch()
    for xy in [*lee[:: max(1, len(lee) // 16)][:16], *at[clear & (inside > 1.2)][:4]]:
        fallen(afloat, rng, xy, lambda x, y: layout.WATER + 0.003, rng.uniform(0.14, 0.26), 1.0, 0.25)
    afloat.make("floating_leaves", wear["dead"])


def build(out, level, bark, points, faces):
    """Everything that grows here. `bark` is the silk-cotton's, and `points` and `faces` are the ground's."""
    # Every material is made once, so that the exporter sees one of each.
    wear = {
        "sheet": plants.foliage(out),
        "broad": broadleaf.material(out),
        "twig": materials.material("twig wood", rough=0.7),
        "bark": bark,
        "pale": materials.material("pale bark", out, materials.MANGROVE),
        "mossy": barks.material("mossy bark", out, barks.MOSSY),
        "forest": materials.material("forest bark", out, materials.BARK),
        "boughs": cards.sheet("tree profiles", out / cards.BOUGH_SHEET, 0.4),
        "dead": cards.sheet("spent leaves", out / cards.DEAD_SHEET, 0.8),
        "shade": materials.material("leaf shade", rough=0.9),
    }
    floor(wear, level)
    trunks(wear, level)
    roof(wear, level, wall(wear, level))
    palms(out, level, wear)
    litter_fall(wear, level, points, faces)
