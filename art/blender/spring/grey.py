"""The Spring as grey solids, to judge where things stand before any of it is detailed.

Ground and bed, the stones, the trunks and the plants that close it on every side. Nothing here is kept as a
model: the detailed place is built from the Landing's plants and the scanned ground, on this layout.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import kit
import layout
import scene
from place.geometry import Batch, link

# Greys, as linear reflectance. Lighter is what he walks on, darker is what closes the place.
EARTH, TRODDEN, BED, STONE, BARK, FROND, BUSH, CROWN, SHY = 0.20, 0.36, 0.27, 0.44, 0.10, 0.17, 0.085, 0.05, 0.62
EDGE = layout.rounded(layout.outline())
UP = np.array([0.0, 0.0, 1.0])


def grey(value):
    return np.full(3, value)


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


def outside(points):
    """How far outside the open ground each point is. Inside it is less than 0."""
    points = np.asarray(points, float)
    away = layout.to_line(points, EDGE, closed=True)
    return np.where(layout.within(points, EDGE), -away, away)


def flat(xy, z=0.0):
    xy = np.asarray(xy, float)
    return np.column_stack([xy, np.broadcast_to(z, len(xy))])


def depth(xy):
    """How far inside the water each point is. On dry ground it is less than 0."""
    pool, shallows = layout.wet(xy[:, 0], xy[:, 1])
    return np.maximum(pool, shallows)


def terrain():
    """One sheet for the earth and the bed. The engine's water reads its depth from this."""
    x = spread(-38, 36, -15, 9, 0.16, 1.7)
    y = spread(-42, 42, -19, 17, 0.16, 1.7)
    gx, gy = np.meshgrid(x, y)
    xy = np.column_stack([gx.ravel(), gy.ravel()])
    # Move the points beside the waterline on to it, so that the shore runs along edges and not across them.
    inside, step = depth(xy), 0.01
    slope = np.column_stack([depth(xy + [step, 0]) - inside, depth(xy + [0, step]) - inside]) / step
    near = np.abs(inside) < 0.085
    xy[near] -= (inside[:, None] * slope / np.maximum((slope**2).sum(1, keepdims=True), 0.25))[near]
    dry = -depth(xy)
    dry[near] = 0.0
    trodden = (1 - kit.smoothstep(0.5, 0.95, layout.to_line(xy, layout.PATH))) * kit.smoothstep(0.0, 0.5, dry)
    bumps = 0.05 * kit.fbm(flat(xy), 0.4, 4, seed=3) * kit.smoothstep(0.2, 1.5, dry)
    z = layout.ground(xy[:, 0], xy[:, 1]) + bumps - 0.035 * trodden
    z[near] = layout.WATER + 0.004
    damp = kit.smoothstep(0.7, 0.0, dry)
    tint = (EARTH + (TRODDEN - EARTH) * trodden) * (1 - 0.4 * damp)
    tint = np.where(dry < 0, BED * (0.9 + 0.2 * kit.noise(flat(xy), 9, seed=5)), tint)
    batch = Batch()
    batch.grid(np.column_stack([xy, z]).reshape(*gx.shape, 3), np.repeat(tint, 3).reshape(*gx.shape, 3))
    return batch


def stones(batch, table):
    """Four lumps where the shore pack's stepping stones go, each as wide, as long and as high as the real one."""
    around = np.linspace(0, 2 * math.pi, 17)[None, :]
    # A rounded slab: the outline of a soft rectangle, drawn in to nothing at the middle of the top.
    soft = (np.abs(np.cos(around)) ** 2.6 + np.abs(np.sin(around)) ** 2.6) ** (-1 / 2.6)
    for i, each in enumerate(table):
        top = layout.stone(i, table)
        rows = np.array(
            [(1.0, -0.3), (1.04, -0.02), (0.98, each["top"] * 0.7), (0.8, each["top"]), (0, each["top"] * 1.04)]
        )
        across = rows[:, :1] * soft * np.cos(around) * each["half_width"]
        along = rows[:, :1] * soft * np.sin(around) * each["half_length"]
        turn = each["turn_rad"] - layout.STONES_TURN
        x = top[0] + across * math.cos(turn) - along * math.sin(turn)
        y = top[1] + across * math.sin(turn) + along * math.cos(turn)
        batch.grid(np.stack([x, y, layout.WATER + np.broadcast_to(rows[:, 1:], x.shape)], -1), grey(STONE))


def silk_cotton(batch):
    """A column with plank roots: one skin, with each root drawn out of the trunk to an edge."""
    x, y = layout.SILK_COTTON
    roots = sorted((math.radians(90 - heading) % (2 * math.pi), reach) for heading, reach in layout.ROOTS)
    heights = np.array([-0.9, -0.3, 0.0, 0.25, 0.6, 1.0, 1.5, 2.1, 2.8, 3.6, 4.6, 6.0, 9.0, 14.0, 20.0, 27.0])
    rings = []
    for z in heights:
        up = max(z, 0.0)
        radius = layout.SILK_COTTON_RADIUS * (1 + 0.22 * math.exp(-up / 1.6)) * (1 - 0.012 * up)
        ring = []
        for k, (at, reach) in enumerate(roots):
            ends = 1.6 + 0.9 * reach
            out = reach * max(0.0, 1 - up / ends) ** 2.4
            # A plank, a hand thick, from the trunk to its edge.
            foot, thick, thin = 0.15, min(0.11, 0.1 / (radius + 0.12 * out)), min(0.08, 0.07 / (radius + 0.6 * out))
            plank = ((foot, 0), (thick, 0.12 * out), (thin, 0.6 * out))
            for turn, far in (*((-a, b) for a, b in plank), (0, out), *plank[::-1]):
                ring.append((at + turn, radius + far))
            after = roots[(k + 1) % len(roots)][0] + (2 * math.pi if k + 1 == len(roots) else 0)
            for part in (1 / 3, 2 / 3):
                ring.append((at + foot + (after - foot - at - foot) * part, radius))
        ring.append((ring[0][0] + 2 * math.pi, ring[0][1]))
        a, r = np.array(ring).T
        rings.append(np.column_stack([x + r * np.cos(a), y + r * np.sin(a), np.full(len(a), z)]))
    batch.grid(np.array(rings), grey(BARK * 1.25))


def trunk(batch, x, y, radius, height, seed):
    rng = np.random.default_rng(seed)
    t = np.array([-0.03, 0, 0.02, 0.05, 0.12, 0.3, 0.55, 0.8, 1.0])
    lean, bend = rng.normal(0, 0.02, 2), rng.normal(0, 0.25, 2)
    z = t * height
    path = np.column_stack(
        [
            x + lean[0] * z + bend[0] * np.sin(t * 2.2),
            y + lean[1] * z + bend[1] * np.sin(t * 2.2),
            z + layout.height((x, y)),
        ]
    )
    girth = radius * (1 + 0.7 * np.exp(-np.clip(z, 0, None) / 0.45)) * (1 - 0.35 * t)
    batch.tube(path, girth, grey(BARK * rng.uniform(0.8, 1.2)), sides=9, caps=False)


def in_the_sun(at, margin):
    """Whether a point on the ground stands under any of the sun's ways down."""
    lit = np.zeros(len(at), bool)
    for (spot, half), (hole, _) in zip(layout.FLECKS, layout.gaps(), strict=True):
        lit |= layout.to_line(at, [spot, hole]) < max(half) + margin
    return lit


def forest(batch):
    """The trunks at the edge, some hung with lianas, the saplings between them, and many more trunks behind."""
    rng = np.random.default_rng(7)
    for i, (x, y, radius, height, hung) in enumerate(layout.TRUNKS):
        trunk(batch, x, y, radius, height, 40 + i)
        for _ in range(3 * hung):
            # A liana hangs from the crowns, swings out, and comes to the ground a step from the trunk.
            foot = np.array([x, y]) + rng.normal(0, 0.9, 2)
            t = np.linspace(0, 1, 12)[:, None]
            top = np.array([x + rng.normal(0, 0.3), y + rng.normal(0, 0.3), layout.CANOPY - 1])
            line = top + (np.array([*foot, layout.height(foot)]) - top) * t
            line[:, :2] += rng.normal(0, 0.5, 2) * np.sin(np.pi * t) ** 2
            batch.tube(line, rng.uniform(0.012, 0.03), grey(BARK * 0.9), sides=5, caps=False)
    for i, (x, y, height) in enumerate(layout.SAPLINGS):
        trunk(batch, x, y, 0.035 + 0.006 * height, height, 70 + i)
        lump(batch, [x, y, layout.height((x, y)) + height * 0.8], [0.9, 0.9, height * 0.28], 6000 + i, BUSH * 1.3)
    at = rng.uniform([-30, -36], [28, 34], (900, 2))
    away = outside(at)
    pool, shallows = layout.wet(at[:, 0], at[:, 1])
    keep = (away > 1.3) & (away < 17) & (np.maximum(pool, shallows) < -0.6) & ~in_the_sun(at, 0.8)
    for i, (x, y) in enumerate(at[keep][:150]):
        trunk(batch, x, y, rng.uniform(0.07, 0.2) + 0.16 * rng.random() ** 3, rng.uniform(12, 26), 100 + i)


def lump(batch, centre, size, seed, tint, rings=11, around=18):
    """A mass of leaves: a ball pushed in and out."""
    lat = np.linspace(-0.5, 0.5, rings)[:, None] * math.pi
    lon = np.linspace(0, 2 * math.pi, around)[None, :]
    way = np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat) * np.ones_like(lon)], -1)
    swell = 1 + 0.34 * kit.fbm(way.reshape(-1, 3) + seed * 1.37, 2.6, 4, seed=seed).reshape(rings, around, 1)
    batch.grid(np.asarray(centre) + way * np.asarray(size) * swell, grey(tint))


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


# Each row of the thicket: how far apart, how far out from the edge, how wide and how high its masses are.
ROWS = [
    (0.9, 0.55, (0.8, 1.2), (1.2, 2.2)),
    (1.3, 2.2, (1.5, 2.1), (3.2, 5.2)),
    (2.0, 4.8, (2.4, 3.3), (6.5, 10.0)),
    (3.2, 9.0, (3.8, 5.0), (10.0, 14.0)),
    (4.5, 15.0, (5.0, 6.5), (9.0, 13.0)),
]


def thicket(batch):
    """Leaves from the ground to the crowns, all the way round. He can look anywhere, so there is no back to it."""
    rng = np.random.default_rng(11)
    for row, (spacing, away, wide, high) in enumerate(ROWS):
        at, out = stations(spacing)
        centre = (
            at + out * (away + rng.uniform(-0.3, 0.3, (len(at), 1)) * math.sqrt(away)) + rng.normal(0, 0.15, at.shape)
        )
        # Where the edge turns inwards, the rows run into each other. Drop what lands on the open ground.
        for i in np.flatnonzero(outside(centre) > 0.25 * away):
            width, height = rng.uniform(*wide), rng.uniform(*high)
            middle = [*centre[i], layout.height(centre[i]) + height * 0.5]
            lump(batch, middle, [width, width, height * 0.55], row * 1000 + int(i), BUSH * rng.uniform(0.8, 1.25))
    # Over the path the bushes meet, and he walks in under them.
    line = np.array(layout.PATH)
    for i, t in enumerate(np.linspace(0.02, 0.86, 11)):
        k = min(int(t * (len(line) - 1)), len(line) - 2)
        at = line[k] + (line[k + 1] - line[k]) * (t * (len(line) - 1) - k)
        if outside(at[None])[0] > -2.2 and at[1] < -5.5:
            lump(batch, [*at, layout.height(at) + rng.uniform(4.4, 5.2)], [2.4, 2.4, 1.3], 5000 + i, BUSH * 0.9)


def frond(batch, base, heading, length, width, rise, droop, tint, steps=8):
    """One leaf of a fern or a palm: a strip that rises, bends over and comes to a point."""
    s = np.linspace(0, 1, steps + 1)
    pitch = np.radians(rise - (rise + droop) * s**1.2)
    out = np.r_[0, np.cumsum(np.cos(pitch[:-1]))] * length / steps
    up = np.r_[0, np.cumsum(np.sin(pitch[:-1]))] * length / steps
    way = np.array([math.sin(heading), math.cos(heading), 0])
    side = np.array([math.cos(heading), -math.sin(heading), 0])
    spine = np.asarray(base) + out[:, None] * way + up[:, None] * UP
    half = width * np.sin(np.pi * (0.06 + 0.94 * s) ** 0.75)[:, None]
    batch.grid(np.stack([spine - side * half, spine + side * half], 1), grey(tint))


def fern(batch, at, size, seed, tint=FROND):
    rng = np.random.default_rng(seed)
    count = int(rng.integers(7, 11))
    base = [*at, layout.height(at) + 0.02]
    for k in range(count):
        heading = 2 * math.pi * k / count + rng.uniform(-0.3, 0.3)
        long = size * rng.uniform(0.75, 1.1)
        frond(
            batch,
            base,
            heading,
            long,
            size * 0.13,
            rng.uniform(58, 78),
            rng.uniform(10, 35),
            tint * rng.uniform(0.85, 1.15),
        )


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
    (1.7, 5.8, 0.65),
    (-2.0, 6.6, 0.55),
    (1.8, 4.9, 0.5),
]


def ferns(batch):
    for i, (x, y, size) in enumerate(FERNS):
        fern(batch, (x, y), size, 300 + i)
    # More stand along the foot of the thicket, all the way round.
    rng = np.random.default_rng(5)
    at, out = stations(1.5)
    at = at - out * rng.uniform(0.2, 1.0, (len(at), 1))
    clear = layout.to_line(at, layout.PATH) > 0.9
    for i in np.flatnonzero((depth(at) < -0.15) & clear):
        fern(batch, at[i], rng.uniform(0.55, 1.0), 400 + int(i))
    # Low plants cover the floor, but not the path, nor the lines the goat and the boy walk.
    at = rng.uniform([-14, -5], [6.5, 16], (620, 2))
    walked = np.minimum.reduce([layout.to_line(at, line) for line in layout.walks()])
    grazed = np.linalg.norm(at - layout.MAP.spots["far_bank"], axis=1) < layout.MAP.reach["far_bank"]
    patch = np.linalg.norm(at[:, None] - layout.MAP.leaves[None], axis=2).min(1) < 0.45
    keep = (outside(at) < -0.4) & (depth(at) < -0.3) & (layout.to_line(at, layout.PATH) > 1.0) & (walked > 0.75)
    for i in np.flatnonzero(keep & ~grazed & ~patch):
        fern(batch, at[i], rng.uniform(0.28, 0.6), 2000 + int(i))


def bushes(batch):
    """Broad leaves in front of the thicket, so that its edge is leaves and not a wall."""
    rng = np.random.default_rng(17)
    at, out = stations(1.15)
    at = at + out * rng.uniform(-0.1, 0.5, (len(at), 1))
    for i in np.flatnonzero(layout.to_line(at, layout.PATH) > 0.8):
        base = [*at[i], layout.height(at[i]) + rng.uniform(0.0, 0.5)]
        size = rng.uniform(0.9, 1.9)
        for k in range(9):
            heading = 2 * math.pi * k / 9 + rng.uniform(-0.3, 0.3)
            frond(
                batch,
                base,
                heading,
                size * rng.uniform(0.7, 1.1),
                size * 0.17,
                rng.uniform(55, 86),
                rng.uniform(20, 70),
                FROND * 0.75,
            )


def palm(batch, x, y, height, heading, seed):
    rng = np.random.default_rng(seed)
    way = np.array([math.sin(math.radians(heading)), math.cos(math.radians(heading)), 0])
    t = np.linspace(0, 1, 9)[:, None]
    stem = np.array([x, y, layout.height((x, y)) - 0.1]) + way * height * 0.16 * t**1.7 + UP * height * t
    batch.tube(stem, 0.24 - 0.06 * t.ravel(), grey(BARK * 1.2), sides=9, caps=False)
    for k in range(18):
        tier = k % 3
        rise = (62, 30, -8)[tier] + rng.uniform(-8, 8)
        heading = 2 * math.pi * k / 18 + rng.uniform(-0.15, 0.15)
        long = height * rng.uniform(0.36, 0.44)
        frond(batch, stem[-1], heading, long, 0.42, rise, (30, 55, 62)[tier], FROND * 0.8, steps=9)


def crowns(batch):
    """The roof of leaves, with a gap for each patch of sun."""
    x, y = spread(-40, 38, -13, 10, 0.4, 2.4), spread(-44, 44, -9, 17, 0.4, 2.4)
    gx, gy = np.meshgrid(x, y)
    xy = np.column_stack([gx.ravel(), gy.ravel()])
    sun = layout.to_sun()[:2] / np.linalg.norm(layout.to_sun()[:2])
    # The roof and the ground are both level, so each patch of sun has its gap's own shape. The points beside a
    # gap's edge are moved on to it, so that the edge is clean.
    inside = np.zeros(len(xy), bool)
    for hole, half in layout.gaps():
        off = xy - hole
        own = np.column_stack([off @ sun / half[0], off @ [-sun[1], sun[0]] / half[1]])
        ragged = 1 + 0.14 * np.sin(5 * np.arctan2(own[:, 1], own[:, 0]) + hole[0])
        far = np.linalg.norm(own, axis=1) / ragged
        near = np.abs(far - 1) * min(half) < 0.28
        xy[near] = hole + off[near] / far[near, None]
        inside |= (far < 1) & ~near
    away = np.clip(outside(xy), 0, None)
    z = layout.CANOPY + 1.8 * kit.fbm(flat(xy), 0.12, 3, seed=21) - 11.5 * kit.smoothstep(6, 24, away)
    first = len(batch.f)
    batch.grid(np.column_stack([xy, z]).reshape(*gx.shape, 3), grey(CROWN))
    faces = np.array(batch.f[first:])
    batch.f[first:] = map(tuple, faces[~inside[faces].any(1)])
    # Boughs hang under the roof, but none in the sun's way.
    rng = np.random.default_rng(31)
    at = np.column_stack([rng.uniform([-16, -20], [9, 19], (160, 2)), rng.uniform(10.6, 12.6, 160)])
    wide = rng.uniform(1.8, 3.0, len(at))
    clear = np.ones(len(at), bool)
    for hole, half in layout.gaps():
        off = at - [*hole, layout.CANOPY]
        from_ray = np.linalg.norm(off - (off @ layout.to_sun())[:, None] * layout.to_sun(), axis=1)
        clear &= from_ray > wide + max(half) + 0.2
    for i in np.flatnonzero((outside(at[:, :2]) < 6) & clear)[:70]:
        lump(batch, at[i], [wide[i], wide[i], wide[i] * 0.55], 7000 + int(i), CROWN * 1.5)


def shy_leaves(batch):
    """A pale tuft at each of the six sites the map gives the shy leaves."""
    for i, at in enumerate(layout.MAP.leaves):
        fern(batch, at, 0.2, 600 + i, SHY)


def kneeler(batch, at):
    """A grey boy on his knees, 0.8 m high. He has no kneeling clip yet."""
    floor = layout.height(at)
    lump(batch, [*at, floor + 0.3], [0.17, 0.2, 0.3], 901, SHY * 0.5, 7, 10)
    lump(batch, [*at, floor + layout.KNEELING - 0.1], [0.095, 0.1, 0.1], 902, SHY * 0.5, 7, 10)


def stand(name, at, toward, floor=None):
    """An empty node where a person stands. People are exported to face Blender's -Y."""
    node = link(name, None)
    way = np.asarray(toward, float) - np.asarray(at, float)
    node.location = (*at, layout.height(at) if floor is None else floor)
    node.rotation_euler = (0, 0, math.atan2(way[0], -way[1]))
    return node


def build(table):
    """Every part of the grey Spring, as its own node, so that a picture can leave one out."""
    material = scene.flat("spring grey", (1, 1, 1), 0.82)
    material.use_backface_culling = False
    tinted(material)
    terrain().make("spring_ground", material)
    parts = {
        "spring_stones": lambda b: stones(b, table),
        "spring_silk_cotton": silk_cotton,
        "spring_trunks": forest,
        "spring_thicket": thicket,
        "spring_ferns": ferns,
        "spring_bushes": bushes,
        "spring_crowns": crowns,
        "spring_shy_leaves": shy_leaves,
        "kneeling_boy": lambda b: kneeler(b, layout.stands(table)["kneel"][0]),
    }
    for name, make in parts.items():
        batch = Batch()
        make(batch)
        batch.make(name, material)
    batch = Batch()
    for i, each in enumerate(layout.PALMS):
        palm(batch, *each, 800 + i)
    batch.make("spring_palms", material)
    for name, (at, toward) in layout.stands(table).items():
        floor = layout.stone(2, table)[2] if name == "stone" else None
        stand(f"stand_{name}", at, toward, floor)


def tinted(material):
    """Multiply the white material by each point's grey."""
    nodes, links = material.node_tree.nodes, material.node_tree.links
    tint = nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "tint"
    links.new(tint.outputs["Color"], nodes["Principled BSDF"].inputs["Base Color"])


def triangles():
    return {o.name: len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"}
