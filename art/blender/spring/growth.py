"""What grows at the Spring: ferns and broad leaves at his knees, then trunks and saplings, then the dark wall.

Every plant stands on a site that `layout.py` gives, and is made from the Landing's leaves and bark. A leaf he
can come near is a blade modelled on the pachira scan. A leaf he cannot reach is on a card: a bough drawn from
the same scan by `cards.py`, or a frond from the Landing's leaf sheet.
"""

import math

import cards
import grey
import ground
import layout
import numpy as np
from kit import fbm, smoothstep
from place import litter, materials, plants
from place.geometry import Batch, unit
from place.habit import DETAIL, lumps, spline
from place.limbs import STRIP, Branch, Skin, normal
from place.plants import BLADE, FERN, FROND, UP, uv
from woodland import broadleaf

# Tints over the pachira scan. It is a very dark leaf, so the bushes are lifted as the sheets of boughs are.
BROAD = cards.LIFT * np.array([[0.80, 0.95, 0.62], [0.66, 0.84, 0.66], [0.95, 0.98, 0.55], [0.58, 0.78, 0.60]])
TURNED = np.array([3.2, 2.4, 0.6])  # An old leaf that has gone yellow.
# Tints over the sheets of boughs and of dead leaves, which hold their own colour.
LEAFY = np.array([[0.95, 1.0, 0.85], [0.80, 0.92, 0.80], [1.0, 0.98, 0.70], [0.72, 0.85, 0.75]])
DEAD = np.array([[1.0, 1.0, 1.0], [0.9, 0.8, 0.7], [0.7, 0.7, 0.75], [1.0, 0.9, 0.6]])
WHOLE = (0, 0, 1024, 1024)  # All four boughs on one card, for a tree far off.
FRESH = np.array([0.72, 1.0, 0.52])  # Over the Landing's leaf sheet: a fern or a great leaf in the open.
WOOD = np.array([0.16, 0.13, 0.09])
STALK = np.array([0.20, 0.30, 0.10])
SHADE = np.array([0.010, 0.017, 0.010])  # The dark between the leaves of the wall.
BARKS = np.array([[0.74, 0.70, 0.60], [0.60, 0.55, 0.45], [0.66, 0.68, 0.55], [0.52, 0.47, 0.40]])


def reach(at):
    """How near he can come to each point, in metres: to the path, the stones and the lines he and the goat walk."""
    at = np.atleast_2d(np.asarray(at, float))
    lines = [layout.PATH, [layout.END, layout.MAP.spots["fern_bank"]], *layout.walks()]
    return np.minimum.reduce([layout.to_line(at, line) for line in lines])


def rows(near, level):
    """How many rows of points a modelled leaf gets. None means a diamond will do."""
    steps = 4 if near < 2.5 else 3 if near < 6.5 else 0
    return max(0, steps - level) if steps - level >= 3 else 0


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


def great_leaves(leaves, wood, at, size, seed, level):
    """A few great blades on long stalks, as on an arrowroot or a young plantain."""
    rng = np.random.default_rng(seed)
    base = foot(at)
    n = (6, 5, 4, 3)[level]
    t = np.linspace(0, 1, n)
    for k in range(int(rng.integers(4, 8))):
        a = k * 2.4 + rng.uniform(-0.3, 0.3)
        stalk, lean = size * rng.uniform(0.45, 0.9), rng.uniform(0.15, 0.5)
        top = base + UP * stalk * math.cos(lean) + unit(a) * stalk * math.sin(lean)
        knee = (base + top) / 2 + unit(a) * 0.04 * stalk
        wood.tube([base, knee, top], np.array([0.011, 0.008, 0.005]) * size, STALK, 4, caps=False)
        long = size * rng.uniform(0.5, 0.8)
        # The blade leaves its stalk rising, and its own weight bends it over.
        start = rng.uniform(0.3, 1.0)
        pitch = start - (start + rng.uniform(0.3, 1.0)) * t**1.3
        out = np.r_[0, np.cumsum(np.cos(pitch[:-1]))] * long / (n - 1)
        up = np.r_[0, np.cumsum(np.sin(pitch[:-1]))] * long / (n - 1)
        spine = top + np.outer(out, unit(a)) + np.outer(up, UP)
        half = unit(a + math.pi / 2 + rng.uniform(-0.25, 0.25)) * long * 0.18
        lift = 0.3 * np.linalg.norm(half) * UP
        strip = np.stack([spine - half + lift, spine, spine + half + lift], 1)
        leaves.grid(strip, FRESH * rng.uniform(0.5, 0.95), uv(BLADE, 3, n))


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
            if steps:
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
    for i, at in enumerate(layout.foot(1.15, 17, (-0.5, 0.1), 0.8)):
        if i % 3 == 0:
            great_leaves(fronds, wood, at, rng.uniform(0.7, 1.3), 700 + i, level)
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
        elif kind < 0.42:
            great_leaves(fronds, wood, at, rng.uniform(0.35, 0.6), 2000 + i, level)
        else:
            shrub(blades, wood, at, rng.uniform(0.25, 0.95), 2000 + i, rows(near[i], level))
    # The first row of the thicket is bushes he can touch from the path.
    edge = [(middle, size, seed) for middle, size, seed, row, _ in layout.masses() if row == 0]
    near = reach([middle[:2] for middle, _, _ in edge])
    for (middle, size, seed), close in zip(edge, near, strict=True):
        if layout.depth(middle[None, :2])[0] < -0.1:
            shrub(blades, wood, middle[:2], size[2] / 0.55 * 0.85, seed, rows(close, level))
    plants.wind(fronds.make("floor_leaves", wear["sheet"]))
    plants.wind(blades.make("bushes", wear["broad"]))
    wood.make("bush_wood", wear["twig"])


# --- Trunks and saplings ---------------------------------------------------


def bole(skin, at, radius, tall, seed, tint):
    """One straight forest trunk as a closed skin, a little bent, with a foot that swells into the earth."""
    rng = np.random.default_rng(seed)
    base = foot(at, 0.25)
    lean, bend = rng.normal(0, 0.02, 2), rng.normal(0, 0.25, 2)
    heights = np.unique(np.r_[0, 0.3, np.arange(1.5, tall, 2.5), tall])
    points = [base + [*(lean * h + bend * math.sin(h / tall * 2.2)), h] for h in heights]
    path = spline(points, 0.25)
    h = path[:, 2] - base[2]
    girth = radius * (1 + 0.75 * np.exp(-np.clip(h - 0.25, 0, None) / 0.4)) * (1 - 0.35 * h / tall)
    trunk = Branch(path, girth, tint=tint)
    n = skin.detail.sides(trunk.width(0))
    angle = np.arange(n) * math.tau / n
    d = trunk.direction(0)
    first = normal(np.cross([0, 1, 0], d))
    step = max(1, round(math.tau * trunk.width(0) / STRIP)) / n
    u = np.column_stack([np.arange(n), np.arange(1, n + 1)]) * step
    ring = skin.ring(skin.plain(trunk, 0, first, np.cross(d, first), angle), tint, u, np.zeros(n))
    skin.grow(trunk, ring, 0)
    return trunk


def sapling(skin, leaves, wood, at, tall, seed, steps):
    """A thin stem with a few tiers of side shoots, each with its leaves."""
    rng = np.random.default_rng(seed)
    stem = bole(skin, at, 0.03 + 0.006 * tall, tall, seed, BARKS[seed % len(BARKS)] * 0.8)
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


def trunks(wear, level):
    """The trunks in and just behind the edge, the saplings between them, the lianas, and the trunks beyond."""
    skin, blades, wood, far = Skin(DETAIL[level], lambda p: 0.5 * lumps(p)), Batch(), Batch(), Batch()
    top = layout.CANOPY + 2.0
    for i, (x, y, radius, tall, _) in enumerate(layout.TRUNKS):
        bole(skin, (x, y), radius, min(tall, top), 40 + i, BARKS[i % len(BARKS)])
    near = reach([each[:2] for each in layout.SAPLINGS])
    for i, (x, y, tall) in enumerate(layout.SAPLINGS):
        sapling(skin, blades, wood, (x, y), tall, 70 + i, rows(near[i], level))
    skin.make("trunks", wear["bark"])
    plants.wind(blades.make("sapling_leaves", wear["broad"]))
    wood.make("sapling_wood", wear["twig"])
    rng = np.random.default_rng(13)
    for line, radius in layout.lianas():
        far.tube(line, radius, [0.5, 0.42, 0.3], 5, caps=False)
    for x, y, radius, tall in layout.back_trunks():
        t = np.array([-0.03, 0, 0.03, 0.12, 0.3, 0.6, 1.0])
        z = t * min(tall, top)
        lean, bend = rng.normal(0, 0.02, 2), rng.normal(0, 0.25, 2)
        path = np.column_stack([*(c + l * z + b * np.sin(t * 2.2) for c, l, b in zip((x, y), lean, bend)), z])
        path[:, 2] += layout.height((x, y))
        girth = radius * (1 + 0.7 * np.exp(-np.clip(z, 0, None) / 0.45)) * (1 - 0.35 * t)
        far.tube(path, girth, np.array([0.62, 0.58, 0.5]) * rng.uniform(0.55, 1.0), 7 - level, caps=False, rough=0.05)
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
    boughs, shade = Batch(), Batch()
    # For each row: cards to a square metre, and how long a card is. A bough is 0.8 m at its true size.
    cover = {1: (8.0, (0.7, 0.95)), 2: (6.5, (0.9, 1.2)), 3: (1.1, (2.2, 3.0)), 4: (1.1, (2.2, 3.0))}
    for middle, size, seed, row, light in layout.masses():
        if row == 0:
            continue
        grey.lump(shade, middle, size, seed, SHADE, 7, 10)
        nudge = 0.3
        slope = [layout.outside([middle[:2] + d])[0] - layout.outside([middle[:2] - d])[0] for d in np.eye(2) * nudge]
        # A mass over the path is seen from below, and from every side.
        inward = None if seed >= 5000 else -np.array([*slope, 0.0]) / max(np.linalg.norm(slope), 1e-6)
        each, long = cover[row]
        count = int(math.tau * size[0] * size[2] * each / (level + 1))
        clothe(boughs, middle, size, seed, count, long, light, inward, whole=row >= 3)
    plants.wind(boughs.make("thicket", wear["boughs"]))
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


def palms(out, level, wear):
    """The oil palms. The drawing's stands on the pool's far bank, and the others are in the thicket.

    The Landing's palm is a grown one, 8.5 m to its crown. A younger one is the same palm with its stem in the
    earth, so that its fronds stay full size.
    """
    grove = plants.Grove(out, level, bark=wear["forest"])
    for i, (x, y, tall, heading) in enumerate(layout.PALMS):
        scale = 0.9
        base = foot((x, y), max(0.1, scale * 8.5 - tall))
        grove.put(plants.palm, f"palm_{i + 1}", base, 41 + i, scale, math.radians(90 - heading), 1 + (i > 0))


# --- What has fallen -------------------------------------------------------


def fallen(batch, rng, at, land, long):
    """One dead leaf on the ground: a card that follows the earth, with its tip and one edge curled up."""
    a = rng.uniform(0, math.tau)
    way, side = unit(a)[:2], unit(a + math.pi / 2)[:2]
    ends, edges = np.array([-0.5, 0.0, 0.5])[:, None, None], np.array([-1, 1])[None, :, None]
    spots = at + ends * long * way + edges * 0.205 * long * side
    z = np.array([[land(x, y) for x, y in row] for row in spots]) + 0.003
    z[2] += long * rng.uniform(0, 0.16)
    z[:, int(rng.integers(2))] += long * rng.uniform(0, 0.12)
    tint = DEAD[rng.integers(len(DEAD))] * rng.uniform(0.5, 0.9)
    batch.grid(np.dstack([spots, z]), tint, uv(cards.DEAD[rng.integers(len(cards.DEAD))], 2, 3))


def litter_fall(wear, level, points, faces):
    """Dead leaves over the floor: thick under the bushes, thin on the path, none in the water."""
    land = litter.ground_height(points, faces)
    rng = np.random.default_rng(23)
    at = rng.uniform([-13, -9.5], [7, 16], ((44000, 22000, 9000, 3000)[level], 2))
    _, mask, _, dry = ground.survey(at)
    drifts = 0.45 + 0.55 * smoothstep(-0.15, 0.4, fbm(layout.flat(at), 0.9, 3, seed=27))
    keep = (dry > 0.06) & (layout.outside(at) < 2.0) & (rng.random(len(at)) < (1 - 0.93 * mask[:, 1]) * drifts)
    batch = Batch()
    for xy in at[keep]:
        fallen(batch, rng, xy, land, rng.uniform(0.14, 0.3))
    batch.make("fallen_leaves", wear["dead"])


def build(out, level, bark, points, faces):
    """Everything that grows here. `bark` is the silk-cotton's, and `points` and `faces` are the ground's."""
    # Every material is made once, so that the exporter sees one of each.
    wear = {
        "sheet": plants.foliage(out),
        "broad": broadleaf.material(out),
        "twig": materials.material("twig wood", rough=0.7),
        "bark": bark,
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
