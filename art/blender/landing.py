"""The Landing: a mud beach on a brown tidal creek, where the boy finds his father.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/landing.py -- OUT_DIR [--textures DIR] [--levels 0 1 2 3] [--rays 48]

Needs `earth` and `palm` from surfaces.py and `craft` from craft.py. x is east
and y is north, in metres from the Landing's place on the map (32, 92). The
creek is to the west, and z = 0 is the height of the village's ground.

**What a player can read here.** Dad's shelter has shavings under it, and no
canoe that needs them. A net lies over two forked sticks. Nets hang in heaps and
sag between whatever holds them. This one runs straight as a rod from end to
end, and something pale and round sticks out of it. It is a fish spear, cut to
the boy's height. Beside the shelter lies a trunk, barked and just begun, too
short for any man. That is the canoe that will follow after the rains.

**The five canoes**, none like another: Efiong's, black and new, still afloat;
Dad's, with his nets in it, half out of the water; the long one the whole
village paddles; an old one turned over to have its split sewn; and a little one
that has been brown for longer than the boy has been alive.

**The trap** is a pen of split palm ribs with two wings. The tide brings fish
over and along the wings. When it goes out, they stay. Then somebody lifts the
door. Fish traps are recorded among the Ibibio (docs/research/setting.md, [10]),
and P. A. Talbot saw one with a door in the water's edge. That it is worked by
the tide alone is our assumption.

**The ground** is one mesh with two sets of vertex colour. The first is what the
engine multiplies the texture by now. The second, `wet`, is for the ground blend
to come: red is how wet the ground is, green is how much of it is mud and not
clay, blue is how much feet and keels have worked it.
"""

import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
import village as v
from kit import noise, smoothstep
from village import FLOOR, OILED, STRIPS, WORN, House, Part

WATER = -0.82  # a little below half tide
HIGH = -0.34  # where the last tide stopped
AREA = (-18.0, 14.0, -20.0, 20.0)

# Dad's shelter: a roof you stoop under, lower on the side the rain comes from.
LOW_ROOF = np.array([(-0.55, 1.70), (-0.42, 1.92), (0.15, 2.42), (0.85, 3.00), (1.45, 3.44)])
LOW_UNDER = np.array([(-0.42, 1.55), (0.35, 2.33), (1.45, 3.26)])
LOW_EAVE = (-0.42, 1.55)
SHELTER = (3.7, -2.1, 24.0)  # x, y, turn
LOG = (-0.55, -6.3, 62.0)
SPEAR = (1.05, 0.75, 118.0)
TRAP = (-7.7, -10.9)

# name: (x, y, turn, canoe arguments, how far it has sunk in, pitch, roll)
CANOES = {
    "canoe_efiong": (
        (-6.4, 3.4, 12),
        {"length": 6.3, "beam": 0.80, "depth": 0.42, "bow": 0.36, "stern": 0.24, "thwarts": 6, "age": 0.12, "seed": 1},
    ),
    "canoe_dad": (
        (-3.1, -1.6, -14),
        {"length": 5.7, "beam": 0.72, "depth": 0.38, "bow": 0.30, "stern": 0.20, "thwarts": 5, "age": 0.50, "seed": 4},
    ),
    "canoe_long": (
        (-3.4, 8.2, 22),
        {"length": 9.4, "beam": 1.02, "depth": 0.52, "bow": 0.66, "stern": 0.44, "thwarts": 7, "age": 0.30, "seed": 3},
    ),
    "canoe_mended": (
        (3.4, 6.7, 71),
        {"length": 5.2, "beam": 0.78, "depth": 0.41, "bow": 0.24, "stern": 0.26, "thwarts": 5, "age": 0.75, "seed": 6},
    ),
    "canoe_little": (
        (1.0, 11.3, -33),
        {"length": 3.7, "beam": 0.56, "depth": 0.31, "bow": 0.16, "stern": 0.15, "thwarts": 3, "age": 1.0, "seed": 2},
    ),
}

BEACHED = ("canoe_dad", "canoe_long", "canoe_little")
SUNK = 0.12  # how deep they have settled

# Where people walk: from home's path to the shelter, on to the log, and down to each canoe.
PATHS = [
    [(14.0, 6.0), (11.0, 4.0), (8.0, 1.6), (5.6, 0.0), (3.4, -2.0)],
    [(3.4, -2.0), (1.6, -4.0), (0.2, -5.6)],
    [(8.0, 1.6), (4.0, 2.4), (0.5, 1.2), (-2.5, 1.4), (-4.6, 2.4)],
    [(4.0, 2.4), (1.4, 5.0), (-0.4, 7.6)],
    [(1.6, -4.0), (-1.6, -7.8), (-4.6, -10.2)],
]


# --- The ground ----------------------------------------------------------


def shore(y):
    """How far east the water comes at half tide."""
    return -4.6 + 1.5 * np.sin(y / 6.5 + 0.6) + 0.55 * np.sin(y / 2.4 + 1.0) - 0.012 * y**2 * (y < 0) * 0.4


def bed(x, y):
    """Height of the bank before anything lay on it."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = x - shore(y)
    p = np.stack([x, y, 0 * x], -1).reshape(-1, 3)
    lumps = (0.050 * noise(p, 0.45, 91) + 0.018 * noise(p, 1.5, 92)).reshape(x.shape)
    beach = WATER + 0.34 * smoothstep(-0.5, 7.5, d) + 0.028 * np.clip(d, 0, 9)
    # A knee-high bank, where the spring tides stop, trodden down at the path.
    bank = 0.25 * smoothstep(7.2, 9.6, d + 6 * lumps)
    under = np.where(d < 0, 0.11 * d + 0.012 * d * np.abs(d) * (d > -9) - 0.97 * (d <= -9), 0)
    z = beach + bank + np.maximum(under, -1.6) + lumps * smoothstep(12.5, 9.0, x)
    edge = smoothstep(11.0, 14.0, x)
    return z * (1 - edge)


def ground(x, y):
    """Height of the bank. Everything here stands on this one function.

    Every canoe drawn up on it has pressed a trough as long as itself.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    z = bed(x, y)
    for name in BEACHED:
        (cx, cy, turn), spec = CANOES[name]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        along = ((x - cx) * c + (y - cy) * s) / (spec["length"] / 2)
        aside = ((y - cy) * c - (x - cx) * s) / (spec["beam"] / 2)
        z = z - SUNK * smoothstep(1.0, 0.72, np.abs(along)) * smoothstep(1.45, 0.75, np.abs(aside))
    return z


def mudness(x, y):
    """0 on the village's clay, 1 on creek mud."""
    p = np.stack([x, y, 0 * np.asarray(x)], -1).reshape(-1, 3)
    ragged = (0.10 * noise(p, 0.8, 93) + 0.05 * noise(p, 2.4, 94)).reshape(np.shape(x))
    return smoothstep(-0.10, -0.33, ground(x, y) + ragged)


def wetness(x, y):
    p = np.stack([x, y, 0 * np.asarray(x)], -1).reshape(-1, 3)
    ragged = (0.07 * noise(p, 0.9, 95) + 0.04 * noise(p, 3.0, 96)).reshape(np.shape(x))
    return smoothstep(HIGH - 0.02, WATER + 0.14, ground(x, y) + ragged)


def trodden(x, y):
    p = np.stack([x, y], -1).reshape(-1, 2)
    return (1 - smoothstep(0.35, 1.5, v.distance_to(PATHS, p))).reshape(np.shape(x))


# The mud strip's mean colour over the clay strip's, in linear light, both measured from the sheets.
# It hides the line where one strip gives way to the other. Measure again if either is repainted.
CLAY_TO_MUD = np.array([0.178, 0.268, 0.361])


def bank_tint(x, y):
    """What the mud's texture is multiplied by: darker where it is wet."""
    wet, worn = wetness(x, y), trodden(x, y)
    return np.clip((0.88 + 0.12 * worn * (1 - wet)) * (1 - 0.42 * wet), 0, 1)[..., None] * np.array([1.0, 0.985, 0.95])


def bank(level):
    """The ground: clay above, mud below. Finer near the water, where people look."""
    step = (0.5, 1.0, 2.0, 4.0)[level]
    x0, x1, y0, y1 = AREA
    xs = np.unique(
        np.concatenate([np.arange(x0, -9, 2 * step), np.arange(-9, 7, step), np.arange(7, x1 + 0.1, max(1.0, step))])
    )
    ys = np.unique(
        np.concatenate(
            [np.arange(y0, -13, 2 * step), np.arange(-13, 13, step), np.arange(13, y1 + 0.1, 2 * step), [y1]]
        )
    )
    # Every texture strip is a metre wide and folds back. Far off it may stretch to fit the rows.
    ys = np.unique(np.concatenate([ys, np.arange(y0, y1 + 0.1)])) if level < 2 else np.arange(y0, y1 + 0.1, step)
    gx, gy = np.meshgrid(xs, ys)
    points = np.stack([gx, gy, ground(gx, gy)], -1)
    mud, wet, worn = mudness(gx, gy), wetness(gx, gy), trodden(gx, gy)
    rows, columns = gx.shape
    index = np.arange(rows * columns).reshape(rows, columns)
    quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
    # Keep off the strip's edges: a small mip mixes them with the strip next door, which draws a line.
    fold = 0.04 + 0.92 * np.abs((gy / (step if level > 1 else 1) + 1) % 2 - 1).ravel()
    is_mud = mud.ravel()[quads].min(1) > 0.97
    part = Part()
    clay = (1 - 0.16 * (1 - worn)) * (1 - 0.42 * wet)
    mud_tint = bank_tint(gx, gy)
    clay = (1 - mud[..., None]) * clay[..., None] + mud[..., None] * CLAY_TO_MUD * mud_tint
    for faces, strip, tint in ((quads[~is_mud], "ground", clay), (quads[is_mud], "mud", mud_tint)):
        part.add(points, faces, gx.ravel(), STRIPS[strip].v(fold), strip, smooth="bank", tint=tint.reshape(-1, 3))
    return part


def paint_wet(obj):
    """Adds the second vertex colour, for the engine's ground blend."""
    p = np.array([q.co[:] for q in obj.data.vertices])
    rgba = np.stack(
        [wetness(p[:, 0], p[:, 1]), mudness(p[:, 0], p[:, 1]), trodden(p[:, 0], p[:, 1]), np.ones(len(p))], 1
    )
    obj.data.color_attributes.new("wet", "FLOAT_COLOR", "POINT").data.foreach_set(
        "color", rgba.astype(np.float32).ravel()
    )


def laid(points, lift=0.012):
    """Drops flat things on to the ground."""
    points = np.asarray(points, float)
    points[..., 2] = np.maximum(ground(points[..., 0], points[..., 1]), WATER - 0.05) + lift
    return points


def ribbon(line, wide, strip, v_across, lifts, tint, wander=0.0, seed=0, step=0.5):
    """A band that follows `line` over the ground: a drag mark, or what the tide left."""
    line = np.asarray(line, float)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    marks = np.linspace(0, walked[-1], max(2, round(walked[-1] / step)) + 1)
    path = np.stack([np.interp(marks, walked, line[:, k]) for k in (0, 1)], 1)
    ahead = np.gradient(path, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    side = np.stack([-ahead[:, 1], ahead[:, 0]], 1)
    rng = np.random.default_rng(seed)
    path = path + side * (wander * rng.normal(0, 1, len(marks)))[:, None]
    offsets = np.linspace(-0.5, 0.5, len(lifts)) * wide
    rows = np.zeros((len(lifts), len(marks), 3))
    for k, off in enumerate(offsets):
        rows[k, :, :2] = path + side * off
    rows = laid(rows, 0.006)
    # Both ends sink away into the ground.
    ends = np.minimum(marks, marks[-1] - marks)
    fade = smoothstep(0.0, 0.8, ends)
    rows[..., 2] += np.asarray(lifts)[:, None] * fade - 0.03 * (1 - fade)
    part = Part()
    tint = np.repeat(np.asarray(tint, float).reshape(len(lifts), -1), len(marks), 0)
    if strip == "mud":
        tint = tint * bank_tint(rows[..., 0], rows[..., 1]).reshape(-1, 3)
    part.grid(rows, marks + seed, STRIPS[strip].v(v_across), strip, smooth=f"ribbon{seed}", tint=tint)
    return part


def prints(line, small=False, stride=0.62, seed=0, start=0.0):
    """Bare feet, one after the other. Each is a cut-out laid on the ground."""
    rng = np.random.default_rng(6500 + seed)
    kind = "small_foot" if small else "foot"
    long, wide = (0.36, 0.24) if small else (0.48, 0.26)
    long, wide = (long * 0.62, wide * 0.62) if small else (long * 0.74, wide * 0.74)
    line = np.asarray(line, float)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    part = Part()
    for k, at in enumerate(np.arange(start, walked[-1], stride * (0.72 if small else 1))):
        at += rng.normal(0, 0.04)
        here = np.array([np.interp(at, walked, line[:, q]) for q in (0, 1)])
        ahead = np.array([np.interp(at + 0.3, walked, line[:, q]) for q in (0, 1)]) - np.array(
            [np.interp(at - 0.3, walked, line[:, q]) for q in (0, 1)]
        )
        turn = math.atan2(ahead[1], ahead[0]) + rng.normal(0, 0.10)
        way = 1 if k % 2 else -1
        a, b = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
        here = here + b * way * (0.07 if small else 0.10)
        corners = np.array([[[*(here + a * p * long / 2 + b * q * wide / 2), 0] for p in (-1, 1)] for q in (-1, 1)])
        # Deep in the mud, only a scuff on the clay.
        soft = float(mudness(here[:1], here[1:])[0])
        if soft < 0.25:
            continue
        wet = float(wetness(here[:1], here[1:])[0])
        shade = 1.0 - 0.34 * wet
        # Water stands only in some of them, and only down where the bank is soaked.
        cell = f"full_{kind}" if rng.random() < 0.55 * smoothstep(0.55, 0.9, wet) else kind
        strip = STRIPS[cell]
        v_side = [0.02, 0.98][::way]
        part.grid(
            laid(corners),
            strip.u([0.0, 1.0]),
            strip.v(v_side),
            cell,
            smooth="print",
            fixed=True,
            tint=shade,
        )
    return part


def burrows(families, seed=0):
    """Crabs' holes in families, each with what it dug out thrown to one side. (x, y, how many, how wide)"""
    rng = np.random.default_rng(6650 + seed)
    part, strip = Part(), STRIPS["burrow"]
    for x, y, count, wide in families:
        for k in range(count):
            size = 0.115 * (1.5 if k == 0 else rng.uniform(0.45, 1.05))  # half the length of the cell
            px, py = x + rng.normal(0, wide), y + rng.normal(0, wide)
            if float(mudness(np.array([px]), np.array([py]))[0]) < 0.9 or ground(px, py) < WATER + 0.03:
                continue
            turn = rng.uniform(0, 2 * math.pi)
            a, b = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
            q, p = np.meshgrid((-1, 0, 1), (-1, -0.15, 0.35, 1), indexing="ij")
            grid = np.zeros((3, 4, 3))
            grid[..., :2] = (px, py) + a * (p * size)[..., None] + b * (q * size * 0.67)[..., None]
            grid = laid(grid, 0.007)
            grid[1, 2, 2] += 0.30 * size  # the heap
            grid[1, 1, 2] += 0.06 * size
            part.grid(grid, strip.u((p[0] + 1) / 2), strip.v([0, 0.5, 1]), "burrow", smooth="burrow", fixed=True)
    return part


def chips(spots, seed=0):
    """Handfuls of chips and shavings on the ground."""
    rng = np.random.default_rng(6600 + seed)
    part, strip = Part(), STRIPS["chips"]
    for k, (x, y, size) in enumerate(spots):
        turn = rng.uniform(0, 2 * math.pi)
        a, b = np.array([math.cos(turn), math.sin(turn)]), np.array([-math.sin(turn), math.cos(turn)])
        grid = np.array([[[x, y, 0]] * 3] * 3, float)
        for i, q in enumerate((-1, 0, 1)):
            for j, p in enumerate((-1, 0, 1)):
                grid[i, j, :2] += a * p * size + b * q * size * 0.36
        lifted = laid(grid, 0.010 + 0.004 * (k % 4))
        lifted[1, 1, 2] += 0.02
        part.grid(
            lifted,
            strip.u([0, 0.5, 1]),
            strip.v([0, 0.5, 1]),
            "chips",
            smooth="chips",
            fixed=True,
            tint=rng.uniform(0.85, 1),
        )
    return part


# --- What stands on it ---------------------------------------------------


def shelter(level):
    """Four posts, a roof of old mats, and everything Dad needs within reach. 3.4 by 2.9 m."""
    house = House(
        level, seed=6, lean=(0.07, 0.0), sag=lambda x, _y: 0.16 * np.clip(1 - (x / 1.9) ** 2, 0, 1) - 0.05 * x
    )
    deep, long = LOW_ROOF[-1][0], 3.4
    count, across = (3, 3, 2, 1)[level], (3, 2, 1, 1)[level]
    for turn in (0, 180):
        at = (-long / 2, -deep, 0) if turn == 0 else (long / 2, deep, 0)
        house.place(v.thatch(long, level, LOW_ROOF, LOW_EAVE, count, across, turn, False, False), at, turn, ring="roof")
        house.place(v.ceiling(long, level, 0.70, LOW_UNDER), at, turn, ring="roof")
        for side in (-1, 1):
            # Both gables are open. The same part serves, mirrored.
            part = v.verge(level, LOW_ROOF, LOW_EAVE, LOW_UNDER, count)
            if side * (1 if turn == 0 else -1) > 0:
                for piece in part.pieces:
                    piece["points"] = piece["points"] * (-1, 1, 1)
                    piece["faces"] = piece["faces"][:, ::-1]
                    piece["bend"] = piece["bend"] * (-1, 1, 1)
            house.place(part, (side * long / 2, -deep if turn == 0 else deep, 0), turn)
    if level < 3:
        for k, x in enumerate((-long / 2, 0.0)):
            house.place(v.ridge(long / 2, level, 3 + k, (deep, LOW_ROOF[-1][1])), (x, -deep, 0), ring="roof")
    for k, (x, y) in enumerate(((-1.38, -1.18), (1.42, -1.22), (-1.44, 1.20), (1.36, 1.16))):
        house.place(v.post(level, 70 + k, height=1.72), (x, y, -FLOOR))
    if level < 3:
        for k, x in enumerate((-1.40, 1.40)):
            house.place(v.post(level, 80 + k, height=3.12), (x, 0.04, -FLOOR))
        for way in (-1, 1):
            house.place(
                v.stick(
                    (-1.95, 1.19 * way, 1.74), (1.95, 1.19 * way, 1.76), 0.052, way + 2, 4 if level == 0 else 3, 0.9
                )
            )
    if level < 2:
        for k, x in enumerate((-1.62, -0.85, -0.1, 0.7, 1.6)[:: 1 + level]):
            for way in (-1, 1):
                (a, za), (b, zb), (c, zc) = LOW_UNDER + (0.05, -0.05)
                house.place(v.stick((x, way * (deep - a), za), (x, way * (deep - b), zb), 0.030, k + way))
                house.place(v.stick((x, way * (deep - b), zb), (x, way * (deep - c), zc), 0.028, k + way))
        # Things kept off the ground: paddles across the poles, a net bag, a coil.
        house.place(v.paddle(level, 1.5, 1), (-0.9, 0.62, 2.42), 4, tint=0.8)
        house.place(v.paddle(level, 1.4, 2), (-0.7, 0.86, 2.20), -5, tint=0.7)
        house.place(v.stick((-1.3, 0.55, 2.30), (-1.2, 1.15, 1.79), 0.03, 4))
        house.place(v.stick((0.95, 0.50, 2.32), (1.0, 1.15, 1.80), 0.03, 6))
        for k in range(2):
            coil = Part()
            v.lathe(
                coil,
                [(0.13, 0.0), (0.17, 0.035), (0.13, 0.07), (0.10, 0.035), (0.13, 0.0)],
                (9, 6)[level],
                "rope",
                [0, 0.5, 1, 0.5, 0],
                smooth=f"coil{k}",
            )
            for piece in coil.pieces:
                x, y, z = piece["points"].T
                piece["points"] = np.stack([x, z - 0.03, y], 1)
            house.place(coil, (-1.36, 0.02 - 0.13 * k, 1.52 - 0.22 * k), 90 + 14 * k, tint=0.8)
    return house


def workplace(level):
    """Dad's block, his adzes, and the trunk he has begun."""
    house = House(level, seed=6)
    if level > 1:
        return None
    # The trunk: bark off, one end already cut to a bow. Too short for a man.
    trunk = v.log(level, 2.75, 0.21, seed=5, strip="fresh")
    for piece in trunk.pieces:
        p = piece["points"]
        near = smoothstep(0.55, 1.375, p[:, 0])
        p[:, 1] *= 1 - 0.72 * near
        p[:, 2] = np.minimum(p[:, 2], 0.335 + 0.02 * np.sin(p[:, 0] * 9)) + 0.12 * near**2
        flat = p[:, 2] > 0.30
        piece["tint"] = np.where(flat[:, None], (1.0, 0.97, 0.92), piece["tint"] * (0.86, 0.80, 0.74))
    house.place(trunk, (0.15, -2.28, 0.05), -6)
    for x in (-0.55, 1.15):
        house.place(v.peg((x, -2.62, 0.035), (x + 0.06, -1.94, 0.035), 0.05, 5 - level, 1), tint=0.8)
    # A block to kneel at, scarred and pale on top, and a second to put things on.
    block = v.turned(
        [(0.0, 0.23), (0.05, 0.21), (0.34, 0.20), (0.36, 0.185)],
        (10, 6)[level],
        "hull",
        0.4,
        smooth="block",
        tint=OILED * 0.8,
    )
    house.place(block, (-0.35, -0.15, 0))
    face = Part()
    a = np.linspace(0, 2 * np.pi, (10, 6)[level] + 1) + 0.4
    rings = np.array(
        [np.stack([r * np.cos(a), r * np.sin(a), np.full(len(a), z)], 1) for r, z in ((0.185, 0.36), (0.0, 0.35))]
    )
    face.grid(
        rings, 1.0 + rings[..., 0], STRIPS["fresh"].v(0.5 + rings[..., 1]), "fresh", smooth="block_top", tint=0.82
    )
    house.place(face, (-0.35, -0.15, 0))
    # Two adzes: iron on a branch that grew the right way. One is stuck in the block.
    for k, (x, y, z, turn, tip) in enumerate(((-0.35, -0.12, 0.40, 40, 1), (0.42, -0.42, 0.03, 115, 0))):
        tool = Part()
        end = (0.44, 0, 0.20) if tip else (0.46, 0, 0.02)
        head = (-0.10, 0, 0.015) if tip else (-0.03, 0.14, 0.01)
        tool.merge(v.peg((0.0, 0, 0.055 if tip else 0.02), end, 0.016, 5 - level, k, 0.9, tint=WORN * 0.9))
        tool.merge(v.peg((0.02, 0, 0.065 if tip else 0.02), head, 0.024, 4, k, 0.7, "timber", tint=0.45))
        house.place(tool, (x, y, z), turn)
    house.place(v.stool(level, 12), (-1.02, 0.42, 0), 75)
    house.place(v.jar(level, 0.36, 0.85), (1.18, -0.72, 0), 20)
    house.place(v.bowl(level, "timber", 0.6), (0.98, -0.42, 0), 0)
    return house


def spear():
    """The goat: a fish spear 1.55 m long, still white from the adze. x runs to its points."""
    part = Part()
    cuts = np.array([0.0, 0.30, 0.31, 0.37, 0.38, 0.41, 0.42, 1.22])
    x = cuts - 0.70
    a = np.linspace(0, 2 * np.pi, 7)
    fat = np.interp(cuts, [0, 0.05, 0.6, 1.22], [0.013, 0.0155, 0.0165, 0.0135])
    ring = np.stack([np.broadcast_to(x, (7, len(x))), np.cos(a)[:, None] * fat, np.sin(a)[:, None] * fat], -1)
    # Mum's mark: one broad black band and one narrow, the way she ends a wall.
    black = np.isin(np.arange(len(x)), (2, 3, 5, 6))
    dark = np.where((x[None] > cuts[1] - 0.70 - 1e-6) & (x[None] < cuts[6] - 0.70 + 1e-6) & black, 0.07, 1.0)
    part.grid(
        ring,
        x + 1,
        STRIPS["fresh"].v(np.linspace(0.1, 0.4, 7)),
        "fresh",
        smooth="shaft",
        flip=True,
        tint=np.broadcast_to(dark, ring.shape[:2]).ravel(),
    )
    part.add(
        [(x[0], 0, 0), *ring[:-1, 0]],
        [(0, k + 1, (k + 1) % 6 + 1) for k in range(6)],
        1.0,
        STRIPS["fresh"].v(0.3),
        "fresh",
        smooth="butt",
    )
    part.merge(
        v.turned(
            [(0, 0.021), (0.02, 0.023), (0.10, 0.021), (0.12, 0.018)],
            7,
            "rope",
            along_u=False,
            smooth="binding",
            tint=0.9,
        )
    )
    binding = part.pieces[-1]
    px, py, pz = binding["points"].T
    binding["points"] = np.stack([pz + 0.42, px, -py], 1)
    for k, turn in enumerate((0.2, 2.3, 4.4)):
        out = np.array([0, math.cos(turn), math.sin(turn)])
        tip = np.array([0.86, 0, 0]) + out * 0.045
        part.merge(v.peg(np.array([0.47, 0, 0]) + out * 0.012, tip, 0.0075, 4, k, 0.25, "timber", tint=0.55))
        barb = tip * 0.45 + np.array([0.47, 0, 0]) * 0.55 + out * 0.012
        part.merge(v.peg(barb, barb + out * 0.022 - (0.05, 0, 0), 0.004, 3, k, 0.3, "timber", tint=0.55))
    return part


REST = 0.64  # how high the spear lies


def hidden(level):
    """Two forked sticks, and the net thrown over what lies on them."""
    sticks, net = House(level, seed=4), House(level, seed=4)
    for k, x in enumerate((-0.46, 0.40)):
        lean = 0.05 * (-1) ** k
        sticks.place(v.stick((x - lean, 0.02, -0.12), (x, 0, REST - 0.02), 0.026, k, 5 - min(level, 2), 0.85))
        for way in (-1, 1):
            sticks.place(v.stick((x, 0, REST - 0.045), (x + 0.02, 0.085 * way, REST + 0.07), 0.016, k + way, 3, 0.7))
    # Thrown over in one go. It lies tight along the shaft, straight as a rod, because that is what
    # holds it. Below, it falls in pleats of its own weight and heaps up where it meets the mud.
    strip = STRIPS["net"].metres
    joins = np.arange(-2, 3) * strip
    extra = {0: (-1.05, -0.80, -0.36, -0.06, 0.06, 0.36, 0.86), 1: (-0.98, -0.3, 0.3, 0.86)}
    down = np.unique(np.concatenate([joins, extra.get(level, (-0.95, 0.90))]))
    down = down[(down >= -1.06) & (down <= 0.93)] if level < 2 else np.array([-strip, 0.0, strip])
    long = np.linspace(-0.52, 1.02, (23, 12, 5, 3)[level])
    points = np.zeros((len(down), len(long), 3))
    # Each pleat is as wide as it likes.
    pleat = 27 * long + 1.6 * np.sin(5.1 * long + 0.6) + 0.8 * np.sin(11.3 * long)
    past = smoothstep(0.84, 1.02, long)  # beyond the points nothing holds it
    for k, d in enumerate(down):
        side, far = np.sign(d), abs(d)
        ragged = 1 + 0.16 * np.sin(4.3 * long + 2 * side) + 0.09 * np.sin(9.7 * long + side)
        drop = np.maximum(far * ragged - 0.012, 0)
        top = REST + 0.020 - 0.30 * past
        open_ = smoothstep(0.03, 0.42, far)
        hang = top - drop
        spill = np.maximum(0.03 - hang, 0)  # what has reached the ground lies in folds on itself
        heap = spill * (0.16 + 0.12 * np.sin(1.7 * pleat + side)) + 0.022 + 0.030 * np.sin(2.3 * pleat + 9 * far) ** 2
        points[k, :, 0] = long + open_ * (0.040 * np.cos(pleat) - 0.16 * (long - 0.2)) - 0.12 * past * far
        points[k, :, 1] = side * (0.017 + 0.045 * far + 0.50 * spill) + open_ * (0.078 + 0.06 * spill) * np.sin(pleat)
        points[k, :, 2] = np.where(spill > 0, np.maximum(heap, hang), hang)
    # More net than width, so the meshes close to thin diamonds.
    net.place(v.cloth_net(points, long * 1.75, down, tint=0.95), name="net")
    if level == 0:
        # The far side, seen through the near one.
        few = np.abs(down) < 0.9
        behind = v.cloth_net(points[few][:, ::2], long[::2] * 1.75, down[few], flip=True, tint=0.62)
        net.place(behind, name="net")
    return sticks, net


def rack(level, length, height, seed):
    """Two crossed pairs of poles, a rail between them, and nets hung to dry."""
    house = House(level, seed=seed)
    rng = np.random.default_rng(6700 + seed)
    sides = 5 - min(level, 2)
    for k, x in enumerate((0, length)):
        for way in (-1, 1):
            foot = (x + rng.normal(0, 0.05), 0.62 * way + rng.normal(0, 0.04), -0.15)
            house.place(
                v.stick(foot, (x + rng.normal(0, 0.02), -0.12 * way, height + 0.24), 0.040, k * 2 + way, sides, 0.8)
            )
    house.place(v.stick((-0.45, 0, height), (length + 0.5, 0.03, height + 0.05), 0.040, 5, sides, 0.85))
    strip = STRIPS["net"].metres
    for n, (a, b, tall) in enumerate(((0.22, 0.55 * length, 1.12), (0.60 * length, length - 0.18, 1.36))):
        columns = np.linspace(a, b, (15, 9, 4, 3)[level])
        down = {0: np.array([0, 0.22, strip, 0.92, tall]), 1: np.array([0, strip, tall])}.get(
            level, np.array([0, tall])
        )
        down = np.minimum(down, 2 * strip)
        # Tied up in a few places, never evenly. Between them it sags, and pulls in below.
        ties = np.array([a, a + (b - a) * (0.30 + 0.09 * n), a + (b - a) * (0.74 - 0.07 * n), b])
        gap = np.clip(np.searchsorted(ties, columns, side="right") - 1, 0, 2)
        t = (columns - ties[gap]) / (ties[gap + 1] - ties[gap])
        swag = 4 * t * (1 - t)
        depth = (ties[gap + 1] - ties[gap]) * 0.34
        points = np.zeros((len(down), len(columns), 3))
        middle = (ties[gap] + ties[gap + 1]) / 2
        for k, d in enumerate(down):
            share = d / tall
            fold = np.sin(columns * 21 + 2.2 * np.sin(columns * 5 + n) + 3 * n)
            hem = 1 + share * (0.16 * np.sin(columns * 3.7 + 2 * n) + 0.10 * np.sin(columns * 8.9 + n))
            points[k, :, 0] = columns + share * (0.20 * (columns.mean() - columns) + 0.22 * (middle - columns))
            points[k, :, 1] = 0.045 + 0.075 * smoothstep(0, 0.5, share) * fold + 0.05 * share
            points[k, :, 2] = height + 0.02 - depth * swag * (1 - 0.25 * share) - d * hem
        low = 0.03 + 0.05 * np.abs(np.sin(columns * 17 + n))
        spill = np.maximum(low - points[..., 2], 0)
        points[..., 1] += 0.7 * spill
        points[..., 2] = np.maximum(points[..., 2], low)
        house.place(v.cloth_net(points, columns * 1.45, down, both=True, tint=0.96 - 0.1 * n), name="nets")
    return house


def fence(line, level, seed=0, tall=3):
    """Mats of split rib, stood on edge between stakes, along `line` (rows of x, y)."""
    part = Part()
    line = np.asarray(line, float)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    foot = ground(line[:, 0], line[:, 1])
    rng = np.random.default_rng(6800 + seed)
    top = max(foot.max(), WATER) + 0.52
    strip = STRIPS["trap"]
    low = foot - 0.06
    for k in range(tall):
        # The upper mat has slipped here and there.
        z0 = low + (top - low) * k / tall
        z1 = low + (top - low) * (k + 1) / tall + 0.012 + (rng.normal(0, 0.025, len(line)) if k == tall - 1 else 0)
        rows = np.array([np.column_stack([line, z0]), np.column_stack([line, z1])])
        part.grid(
            rows,
            walked + k * 1.1,
            strip.v([0.0, 1.0]),
            "trap",
            smooth="fence",
            tint=[[0.52 + 0.16 * k]] * len(line) + [[0.68 + 0.16 * k]] * len(line),
        )
    for k, (x, y) in enumerate(line):
        if level < 2 or k % 2 == 0:
            lean = rng.normal(0, 0.03, 2)
            part.merge(
                v.stick(
                    (x, y, foot[k] - 0.2),
                    (x + lean[0], y + lean[1], top + rng.uniform(0.10, 0.34)),
                    0.026,
                    k,
                    4 if level == 0 else 3,
                    0.8,
                )
            )
    return part


def trap(level):
    """The pen and its two wings, and the door as a part of its own."""
    house, door = House(level, seed=9), House(level, seed=9)
    x, y = TRAP
    radius = 1.12
    count = (12, 8, 5, 4)[level]
    a = np.radians(np.linspace(28, 332, count + 1))
    pen = np.stack([x + radius * np.cos(a), y + radius * 0.92 * np.sin(a)], 1)
    house.place(fence(pen, level, 1))
    for k, (start, end) in enumerate(
        (((x - 0.78, y + 0.86), (x + 1.4, y + 4.7)), ((x - 1.05, y - 0.35), (x - 4.6, y - 2.8)))
    ):
        n = (5, 4, 2, 2)[level]
        t = np.linspace(0, 1, n)[:, None]
        line = np.array(start) * (1 - t) + np.array(end) * t
        line[:, 0] += 0.22 * np.sin(t[:, 0] * np.pi) * (1 - 2 * k)
        house.place(fence(line, level, 3 + k, tall=2))
    # The door slides up between two taller posts on the landward side.
    left, right = pen[0], pen[-1]
    foot = float(min(ground(*left), ground(*right)))
    top = WATER + 0.60
    for k, (px, py) in enumerate((left, right)):
        house.place(
            v.stick((px + 0.03, py, foot - 0.3), (px + 0.03, py, top + 0.72), 0.042, k + 3, 5 - min(level, 2), 0.85)
        )
    if level < 3:
        house.place(
            v.stick(
                (left[0] + 0.03, left[1] + 0.2, top + 0.60), (right[0] + 0.03, right[1] - 0.2, top + 0.57), 0.032, 7, 4
            )
        )
    wide = abs(left[1] - right[1])
    panel = Part()
    ys = np.linspace(-wide / 2 + 0.05, wide / 2 - 0.05, 3)
    tall = top - foot + 0.02
    for k in range(3):
        rows = np.array([[(0, q, tall * (k + j) / 3) for q in ys] for j in (0, 1)])
        panel.grid(rows, ys + k, STRIPS["trap"].v([0, 1]), "trap", smooth="door", tint=0.70 + 0.12 * k)
    for q in (0.02, tall * 0.55, tall + 0.01):
        panel.merge(v.stick((0.02, ys[0] - 0.02, q), (0.02, ys[-1] + 0.02, q), 0.020, 2, 4 if level == 0 else 3, 1.0))
    if level == 0:
        # A cord over the bar, and a smooth stick to pull it by.
        panel.merge(v.stick((0.03, 0, tall), (0.04, 0.02, tall + 0.58), 0.010, 1, 3, 1.0, "rope"))
        panel.merge(v.stick((0.045, -0.16, tall + 0.16), (0.045, 0.16, tall + 0.18), 0.016, 1, 4, 1.0))
    door.place(panel, name="door", bent=False)
    return house, door, (x + radius * math.cos(a[0]) + 0.05, y, foot - 0.03)


def moorings(level):
    """Poles, lines, rollers, and what people put down when they came ashore."""
    house = House(level, seed=12)
    rng = np.random.default_rng(12)

    def z(x, y):
        return float(ground(x, y))

    poles = {
        "canoe_efiong": (-3.0, 4.7),
        "canoe_dad": (0.35, -1.9),
        "canoe_long": (1.75, 9.9),
        "canoe_little": (3.2, 9.7),
    }
    for k, (name, (x, y)) in enumerate(poles.items()):
        height = 0.75 + 0.2 * math.sin(k * 2)
        house.place(
            v.stick((x, y, z(x, y) - 0.2), (x + 0.05, y - 0.03, z(x, y) + height), 0.048, k, 6 - min(level, 3), 0.85)
        )
        if level > 1:
            continue
        spot = place_of(name)
        (cx, cy, turn), spec = CANOES[name]
        end = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))]) * spec["length"] * 0.47 + (cx, cy)
        a, b = np.array([x, y, z(x, y) + height * 0.55]), np.array([*end, spot[2] + spec["depth"] + spec["bow"] * 0.9])
        middle = (a + b) / 2
        middle[2] = max(z(*middle[:2]) + 0.02, min(a[2], b[2]) - 0.35)
        for p, q in (
            (a, (a + middle) / 2 - (0, 0, 0.06)),
            ((a + middle) / 2 - (0, 0, 0.06), middle),
            (middle, (b + middle) / 2 - (0, 0, 0.06)),
            ((b + middle) / 2 - (0, 0, 0.06), b),
        ):
            house.place(v.stick(p, q, 0.012, k, 3, 1.0, "rope"))
        for h in (0.52, 0.57):
            loop = Part()
            v.lathe(loop, [(0.056, 0.0), (0.060, 0.02), (0.056, 0.04)], 6 - level, "rope", [0, 0.5, 1], smooth="loop")
            house.place(loop, (x + 0.03, y - 0.015, z(x, y) + height * h))
    if level < 2:
        # Rollers, where the long canoe comes up, and one that got away.
        for k, (x, y, turn) in enumerate(((-0.9, 9.3, 112), (0.5, 9.9, 104), (1.6, 7.9, 60))):
            house.place(v.peg((-0.62, 0, 0.05), (0.62, 0.02, 0.05), 0.062, 6 - level, k), (x, y, z(x, y)), turn)
        # The mended canoe lies on two logs.
        for k, t in enumerate((-1.25, 1.25)):
            (cx, cy, turn), _ = CANOES["canoe_mended"]
            c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
            x, y = cx + t * c, cy + t * s
            house.place(v.log(level + 1, 1.25, 0.12, seed=20 + k), (x, y, z(x, y) - 0.02), turn + 86)
        # Baskets of split rib, one on its side.
        for k, (x, y, r, tall) in enumerate(
            ((-1.05, -3.7, 0.21, 0.30), (-0.62, -4.1, 0.17, 0.24), (-1.5, 6.0, 0.20, 0.27))
        ):
            basket = Part()
            sides = (10, 7)[level]
            v.lathe(
                basket,
                [(0.74 * r, 0.0), (r, tall * 0.6), (0.94 * r, tall)],
                sides,
                "trap",
                [0.0, 0.5, 0.9],
                smooth=f"basket{k}",
                tint=0.92,
            )
            v.lathe(
                basket,
                [(0.92 * r, tall), (0.94 * r, tall * 0.6), (0.6 * r, 0.03), (0.0, 0.03)],
                sides,
                "trap",
                [0.9, 0.5, 0.1, 0.4],
                smooth=f"basket_in{k}",
                tint=0.35,
            )
            if k == 1:
                for piece in basket.pieces:
                    px, py, pz = piece["points"].T
                    piece["points"] = np.stack([pz - tall / 2, py, r * 0.95 - px], 1)
            house.place(basket, (x, y, z(x, y)), rng.uniform(0, 90))
        house.place(v.paddle(level, 1.5, 7), (-0.9, 2.3, z(-0.9, 2.3) + 0.02), 160)
    return house


def place_of(name):
    """(x, y, z, turn, pitch, roll): each canoe lies as the ground, or the water, lets it."""
    (x, y, turn), spec = CANOES[name]
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    reach = spec["length"] * 0.33
    front, back = float(bed(x + reach * c, y + reach * s)), float(bed(x - reach * c, y - reach * s))
    if name == "canoe_mended":
        return x, y, (front + back) / 2 + spec["depth"] + 0.30, turn, 0.02, math.pi - 0.05
    front, back = (max(z - (name in BEACHED) * SUNK, WATER - 0.15) for z in (front, back))
    roll = {"canoe_efiong": 0.02, "canoe_dad": -0.06, "canoe_long": 0.09, "canoe_little": -0.20}[name]
    return x, y, (front + back) / 2 + 0.012, turn, -math.atan2(front - back, 2 * reach), roll


def outside_of(name, part):
    """The points of the hull's outside, where it lies."""
    from mathutils import Euler

    x, y, z, turn, pitch, roll = place_of(name)
    points = part.pieces[0]["points"]
    spin = np.array(Euler((roll, pitch, math.radians(turn)), "XYZ").to_matrix())
    return points @ spin.T + (x, y, z)


def soil(name, part):
    """What the creek has left on a hull: wet to the waterline, then splashes that dried."""
    p = outside_of(name, part)
    ripple = 0.030 * noise(p, 2.2, 97) + 0.016 * noise(p, 7.0, 98)
    lapped = p[:, 2] - WATER + 0.4 * ripple
    buried = p[:, 2] - ground(p[:, 0], p[:, 1]) + ripple
    wet = smoothstep(0.060, 0.022, lapped)
    coat = smoothstep(0.20, 0.03, buried) if name in BEACHED else 0 * wet
    scum = smoothstep(0.045, 0.075, lapped) * smoothstep(0.13, 0.085, lapped) * (name not in BEACHED)
    tint = part.pieces[0]["tint"]
    tint = tint * (1 - coat[:, None]) + np.array([0.50, 0.50, 0.46]) * coat[:, None]
    tint = tint * (1 - 0.35 * scum[:, None]) + np.array([0.95, 0.95, 0.80]) * 0.35 * scum[:, None]
    part.pieces[0]["tint"] = tint * (1 - 0.66 * np.maximum(wet, 0.45 * coat)[:, None])


def berth(name, level):
    """The mud a hull pushed up as it settled: a soft bank along each side, close against the wood."""
    part, ((_, _, turn), spec) = Part(), CANOES[name]
    bow = np.array([math.cos(math.radians(turn)), math.sin(math.radians(turn))])
    canoe = v.canoe(level, **spec)
    across = {0: 17, 1: 7}[level]
    hull = outside_of(name, canoe).reshape(across, -1, 3)
    if level == 0:
        # Twice as many places along it as the hull has: mud is not so smooth as wood.
        fine = np.insert(hull, np.arange(1, hull.shape[1]), (hull[:, 1:] + hull[:, :-1]) / 2, axis=1)
        hull = fine
    keel = across // 2
    clear = hull[..., 2] - ground(hull[..., 0], hull[..., 1])
    for way in (-1, 1):
        rows, walked = [], []
        for k in range(hull.shape[1]):
            side, gap = hull[keel::way, k], clear[keel::way, k]
            if gap[0] > 0.05 or gap[-1] < 0.06:
                continue  # the ends are off the ground
            first = int(np.argmax(gap > 0.035))
            t = np.clip((0.035 - gap[first - 1]) / (gap[first] - gap[first - 1]), 0, 1) if first else 0
            touch = side[max(first - 1, 0)] * (1 - t) + side[first] * t
            out = (side[-1] - side[0])[:2]
            out = out / np.linalg.norm(out)
            rough = float(noise(np.array([[*touch[:2], 0]]), 1.7, 99)[0])
            rise, reach = 0.052 + 0.030 * rough, 0.20 + 0.07 * rough
            row = [(*(touch[:2] + out * d), h) for d, h in ((-0.05, rise), (0.025, rise), (0.45 * reach, 0.55 * rise))]
            row.append((*(touch[:2] + out * reach), -0.012))
            rows.append(row)
            walked.append(touch[:2] @ bow)
        if len(rows) < 3:
            continue
        rows, walked = np.array(rows).transpose(1, 0, 2), np.array(walked)
        # It runs out at both ends.
        fade = np.minimum(1, np.minimum(np.arange(len(walked)), np.arange(len(walked))[::-1]) / 2.0)
        rows[..., 2] = rows[..., 2] * fade - 0.03 * (1 - fade) + ground(rows[..., 0], rows[..., 1])
        tint = bank_tint(rows[..., 0], rows[..., 1]).reshape(-1, 3) * np.repeat(
            [[0.55], [0.74], [0.90], [1.0]], len(walked), 0
        )
        ahead, out = rows[0, -1] - rows[0, 0], rows[-1, 0] - rows[0, 0]
        flip = ahead[0] * out[1] - ahead[1] * out[0] < 0
        part.grid(
            rows, walked, STRIPS["mud"].v([0.1, 0.18, 0.28, 0.40]), "mud", smooth=f"berth{way}", tint=tint, flip=flip
        )
    return part


def tide_line():
    """The contour where the last high tide stopped."""
    ys = np.arange(-17.5, 17.6, 0.7)
    xs = np.linspace(-6, 9, 151)
    out = []
    for y in ys:
        heights = ground(xs, np.full(len(xs), y)) - HIGH - 0.02 * np.sin(y * 1.7)
        out.append((xs[np.argmax(heights > 0)], y))
    out = np.array(out)
    # The water's own edge has no corners.
    out[1:-1, 0] = (out[:-2, 0] + 2 * out[1:-1, 0] + out[2:, 0]) / 4
    return out


def marks(level):
    """Everything pressed into the ground or left lying on it, a hair above the mesh."""
    house = House(level, seed=14)
    if level > 1:
        return house
    line = tide_line()
    step = 0.5 + 0.5 * level
    # Broken palm and foam where the tide turned, twice, and the dark below it.
    old = np.array([0.26, 0.23, 0.21])  # soaked, and gone grey
    for k, (a, b, back, wide) in enumerate(
        (
            (0, 9, 0.0, 0.20),
            (8, 17, 0.12, 0.13),
            (18, 27, -0.05, 0.22),
            (26, 34, 0.10, 0.14),
            (36, 49, 0.0, 0.19),
            (6, 14, 0.62, 0.10),
            (22, 33, 0.80, 0.12),
        )
    ):
        way = [0.0, 1.0] if k % 2 else [1.0, 0.0]  # tips up the beach, then down it
        house.place(
            ribbon(line[a:b] - (back, 0), wide, "fringe", way, [0.004, 0.012], [old * 0.8, old], 0.07, 1 + k, step)
        )
    for name in BEACHED:
        house.place(berth(name, level))
    mud = np.array([1.0, 0.99, 0.97])
    for k, name in enumerate(("canoe_dad", "canoe_long", "canoe_little", "canoe_mended")):
        (x, y, turn), spec = CANOES[name]
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        back = spec["length"] * 0.42
        start = np.array([x - back * c, y - back * s])
        sea = np.array([float(shore(start[1])) - 0.6, start[1] + (0.8 if k % 2 else -0.9)])
        if name == "canoe_mended":
            start, sea = np.array([x - 0.5, y - 2.4]), np.array([-3.4, 2.9])
        middle = (start + sea) / 2 + (0.0, 0.35 * (-1) ** k)
        wide = spec["beam"] * 0.72
        tint = np.array([mud * 0.95, mud, mud * 0.45, mud * 0.50, mud, mud * 0.92])
        house.place(
            ribbon(
                [start, middle, sea],
                wide,
                "mud",
                [0.1, 0.25, 0.4, 0.6, 0.75, 0.9],
                [-0.010, 0.026, 0.004, 0.004, 0.022, -0.010],
                tint,
                0.02,
                5 + k,
                step,
            )
        )
    walks = [
        ([(-3.0, 1.5), (-1.4, 1.3), (0.6, 1.0), (2.4, 0.4), (3.4, -1.0)], False, 0.62),
        ([(1.9, -3.7), (0.6, -5.2), (-0.8, -5.6)], False, 0.60),
        ([(-0.9, -7.2), (-2.8, -9.0), (-5.4, -10.5)], False, 0.64),
        ([(-5.2, -10.9), (-2.4, -8.8), (-0.2, -7.4)], False, 0.64),
        ([(4.6, 1.8), (2.6, 2.9), (0.4, 4.6), (-1.6, 5.4), (-2.6, 4.8)], False, 0.66),
        ([(3.8, 2.6), (1.8, 4.6), (0.4, 6.4), (-0.6, 7.2)], False, 0.60),
        # Somebody small ran down to the water, went along it, and came back slower.
        ([(5.2, 1.4), (2.0, 0.2), (-0.6, 0.4), (-2.2, 2.4), (-2.4, 5.4), (-1.0, 6.6)], True, 0.80),
        ([(-0.6, 6.0), (0.9, 3.6), (3.0, 2.0)], True, 0.52),
    ]
    for k, (path, small, stride) in enumerate(walks):
        house.place(prints(path, small, stride, k))
    rng = np.random.default_rng(15)
    x0, y0, turn = SHELTER
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    spots = []
    for _ in range(17):
        px, py = rng.normal(-0.3, 0.55), rng.normal(0.0, 0.42)
        spots.append((x0 + px * c - py * s, y0 + px * s + py * c, rng.uniform(0.22, 0.40)))
    for _ in range(9):
        px, py = rng.normal(0.9, 0.5), rng.normal(-2.20, 0.28)
        spots.append((x0 + px * c - py * s, y0 + px * s + py * c, rng.uniform(0.20, 0.34)))
    # A trail of them, to where the net is.
    spots += [(2.3, -0.75, 0.15), (1.72, -0.10, 0.12)]
    for x, y in ((1.25, 0.62), (0.80, 1.12)):
        spots += [(x + rng.normal(0, 0.10), y + rng.normal(0, 0.10), rng.uniform(0.11, 0.21)) for _ in range(4)]
    house.place(chips(spots))
    if level == 0:
        house.place(burrows([(-3.6, -5.3, 9, 0.34), (-1.9, 2.9, 7, 0.28), (-4.1, -8.6, 6, 0.30), (0.2, 6.9, 5, 0.25)]))
    return house


# --- Putting it together --------------------------------------------------


def turned_to(objects, x, y, z=None, turn=0.0, pitch=0.0, roll=0.0):
    from mathutils import Euler

    for obj in objects:
        obj.rotation_euler = Euler((roll, pitch, math.radians(turn)), "XYZ")
        obj.location = (x, y, float(ground(x, y)) if z is None else z)


def empties():
    """The places the scene needs, by name. x points where the person or thing faces."""
    lx, ly, lt = LOG
    c, s = math.cos(math.radians(lt)), math.sin(math.radians(lt))
    sx, sy, st = SHELTER
    kc, ks = math.cos(math.radians(st)), math.sin(math.radians(st))
    kneel = (sx - 0.62 * kc + 0.40 * ks, sy - 0.62 * ks - 0.40 * kc)
    out = {
        "dad_kneel": (*kneel, float(ground(*kneel)), st + 40),
        "seat_dad": (lx - 0.52 * c, ly - 0.52 * s, float(ground(lx, ly)) + 0.41, lt + 118),
        "seat_boy": (lx + 0.46 * c, ly + 0.46 * s, float(ground(lx, ly)) + 0.41, lt + 118),
        "path_home": (13.6, 5.7, 0.0, 33),
        "under_net": (SPEAR[0], SPEAR[1], float(ground(*SPEAR[:2])) + REST, SPEAR[2]),
    }
    for name in CANOES:
        x, y, _, turn, _, _ = place_of(name)
        reach = CANOES[name][1]["length"] * 0.5
        a = math.radians(turn)
        px, py = x + reach * math.cos(a), y + reach * math.sin(a)
        out[f"mooring_{name.split('_')[1]}"] = (px, py, max(float(ground(px, py)), WATER), turn)
    nodes = []
    for name, (x, y, z, turn) in out.items():
        node = bpy.data.objects.new(name, None)
        node.empty_display_size = 0.15
        node.location, node.rotation_euler.z = (x, y, z), math.radians(turn)
        bpy.context.scene.collection.objects.link(node)
        nodes.append(node)
    return nodes


def landing(level, rays):
    made = {}

    def keep(name, house, reach=2.2, shade=True):
        if house is None or not house.placed:
            return []
        objects = list(house.build(rays, shade, reach).values())
        for obj, given in zip(objects, dict.fromkeys(p["name"] for p in house.placed)):
            label = (
                name
                if given == "house"
                else f"{name}_{given}"
                if len(objects) > 1 or name in ("rack_a", "rack_b")
                else name
            )
            made[label] = obj
        return objects

    land = House(level, seed=2)
    land.place(bank(level), bent=False)
    land.placed[0]["u"] = land.placed[0]["points"][:, 0].copy()
    turned = keep("landing_ground", land, shade=False)
    paint_wet(turned[0])
    keep("landing_marks", marks(level), shade=False)
    x, y, turn = SHELTER
    turned_to(keep("shelter", shelter(level)), x, y, None, turn)
    turned_to(keep("workplace", workplace(level), 1.0), x, y, None, turn)
    for name, (_, spec) in CANOES.items():
        house = House(level, seed=spec["seed"])
        part = v.canoe(level, **spec)
        if name != "canoe_mended":
            soil(name, part)
        if name == "canoe_mended" and level < 2:
            # The split, and the cord that will close it, on the side that faces up.
            part.merge(v.stick((-0.35, 0.07, -0.004), (0.85, 0.03, -0.006), 0.012, 3, 4, 1, "timber"))
            part.pieces[-1]["tint"][:] = 0.12
            for k in range(7):
                part.merge(
                    v.stick((-0.25 + 0.16 * k, -0.02, -0.008), (-0.20 + 0.16 * k, 0.11, -0.008), 0.009, k, 3, 1, "rope")
                )
        if name == "canoe_dad" and level < 2:
            part.merge(v.paddle(level, 1.5, 3), (0.2, 0.05, 0.42))
        if name == "canoe_efiong" and level < 2:
            part.merge(v.paddle(level, 1.4, 5), (-1.9, -0.12, 0.45))
        house.place(part, bent=False)
        turned_to(keep(name, house, 0.9), *place_of(name))
    # His net is still in his canoe, where he dropped it.
    if level < 2:
        x, y, z, turn, _, _ = place_of("canoe_dad")
        heap = House(level, seed=3)
        long, down = np.linspace(-0.55, 0.55, (9, 6)[level]), v.net_rows(2, 2 if level == 0 else 1)
        for k in range(2):
            sheet = np.zeros((len(down), len(long), 3))
            for n, d in enumerate(down):
                sheet[n] = np.stack(
                    [
                        long * (1 - 0.1 * k),
                        np.full(len(long), (d - 0.62) * 0.42) + 0.04 * np.sin(long * 9 + k),
                        0.20 + 0.10 * k + 0.09 * np.sin(long * 8 + d * 7 + k) + 0.12 * np.exp(-((d - 0.6) ** 2) * 9),
                    ],
                    1,
                )
            heap.place(v.cloth_net(sheet, long + k, down, tint=0.85), name="net")
        turned_to(keep("canoe_dad_net", heap, 0.9), x, y, z, turn)
    seat = House(level, seed=5)
    seat.place(v.log(level, 2.55, 0.25, (-0.52, 0.46), seed=1, strip="timber", broken=True))
    if level < 2:
        # The stub of a root, and the rest of it gone smooth.
        seat.place(
            v.peg(
                (-0.84, 0.10, 0.26),
                (-1.00, 0.36, 0.47),
                0.080,
                10 - 4 * level,
                2,
                0.50,
                tint=np.array([0.60, 0.55, 0.50]),
            )
        )
    turned_to(keep("log", seat, 1.0), LOG[0], LOG[1], float(ground(*LOG[:2])) - 0.05, LOG[2])
    sticks, net = hidden(level)
    x, y, turn = SPEAR
    turned_to(keep("rest", sticks, 1.0), x, y, None, turn)
    turned_to(keep("spear_net", net, 0.7), x, y, None, turn)
    if level < 2:
        house = House(level, seed=1)
        house.place(spear(), bent=False)
        turned_to(keep("spear", house, 0.4), x, y, float(ground(x, y)) + REST + 0.005, turn)
    for name, spot, (long, tall, seed) in (
        ("rack_a", (6.0, 9.6, 118), (4.4, 1.72, 1)),
        ("rack_b", (4.6, -8.4, 74), (3.3, 1.55, 2)),
    ):
        turned_to(keep(name, rack(level, long, tall, seed)), spot[0], spot[1], None, spot[2])
    pen, door, hinge = trap(level)
    keep("trap", pen)
    turned_to(keep("trap_door", door, 1.0), *hinge)
    keep("moorings", moorings(level), 1.0)
    return made


def main():
    from home import materials

    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--textures")
    parser.add_argument("--levels", nargs="+", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--rays", type=int, default=48)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    kit.reset()
    materials(os.path.abspath(options.textures or os.path.join(out, "textures")), names=("earth", "palm", "craft"))
    from home import export

    report, every = {}, []
    for level in options.levels:
        start = time.perf_counter()
        made = landing(level, options.rays)
        for name, obj in made.items():
            obj.name = obj.data.name = f"{name}_lod{level}"
        nodes = empties()
        path = os.path.join(out, f"landing_lod{level}.glb")
        size = export([*made.values(), *nodes], path)
        for node in nodes:
            bpy.data.objects.remove(node)
        report[f"landing_lod{level}.glb"] = {
            "triangles": {n: kit.triangles(o) for n, o in made.items()},
            "total": sum(kit.triangles(o) for o in made.values()),
            "draws": sum(len(o.data.materials) for o in made.values()),
            "bytes": size,
            "seconds": round(time.perf_counter() - start, 1),
        }
        every += made.values()
    if len(options.levels) == 4:
        report["landing.shape.glb"] = {
            "bytes": export([*every, *empties()], os.path.join(out, "landing.shape.glb"), images=False)
        }
    with open(os.path.join(out, "landing.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
