"""The Meeting Shed: an open hall where nine families settle their quarrels.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/shed.py -- OUT_DIR [--textures DIR] [--levels 0 1 2 3] [--rays 48]

Needs `earth` and `palm` from surfaces.py and `craft` from craft.py. x is east
and y is north, and the great tree stands 24 m to the south. board.py makes the
game, which stands at the node `board`.

**The shape.** The hall is a horseshoe. Its east end is round, and its west end
is open from the step to the ridge. The ridge climbs toward that end and leans
out over the step, like the bow of a canoe drawn up on a beach. These people
came by water, and build canoes. It covers less ground than the boy's home and
stands a metre and a half higher.

**Nine posts for nine families.** Eight stand round the hall, each cut by its
own family, with its own mark (craft.py says what each means). The ninth, the
tall one at the front in a clay foot, carries all nine marks in the order the
families came. The clay bench inside has nine hollows, worn by nine families of
elders.

**What is borrowed.** G. I. Jones described Cross River meeting houses as long
halls with a high gabled roof, the ridge on three posts in feet of polished
clay, the front post carved, a low wall round the rest, and clay seats against
it. We kept those. Such halls also belonged to closed societies that kept women
out. We left the society, its back room, its rules and its images out: in this
village any adult may speak here, and half of the board game is Mma Nkoyo's.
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
from kit import smoothstep
from village import DETAIL, FLOOR, HALL_ROOF, HALL_UNDER, STREET_EAVE, House

WIDE = 2.5  # from the middle to the line of the low wall
APSE = 1.5  # the round end turns about this x
GABLE = -4.0  # the open end stands here at the eave, before it leans out
FRONT = -4.25  # the hall's floor ends here, and the step begins
STEP = 0.10
STEP_X, STEP_Y = (-6.25, FRONT + 0.1), (-2.35, 2.05)
BOARD = (-5.25, -0.78)
TALL = (-4.05, 0.16)  # the great front post
PLATE = 2.90  # the poles that carry the roof, above the ground

# (which family's mark, x, y): the boy's is the one beside the game.
POSTS = [
    (0, -3.35, -2.86),
    (3, -0.75, -2.90),
    (6, 1.55, -2.84),
    (4, 3.72, -1.72),
    (8, 3.80, 1.60),
    (2, 1.30, 2.88),
    (5, -1.15, 2.84),
    (1, -3.45, 2.90),
]
# Where the elders sit, in metres round the bench from its south end.
HOLLOWS = (1.15, 3.20, 4.45, 5.60, 7.15, 9.35, 10.45, 11.75, 13.0)

# Where feet go: up the step, in, round the drum and out by the open south side.
PATHS = [
    [(-9.0, -5.0), (-6.6, -1.7), (-4.6, -1.35), (-2.4, -1.2), (-0.4, -0.7), (1.4, -0.6), (2.0, 0.4)],
    [(-2.4, -1.2), (-1.6, -3.4), (0.0, -9.0)],
    [(1.4, -0.6), (0.6, 1.1), (-2.2, 1.7)],
    [(-6.6, 0.9), (-4.4, 1.3), (-2.2, 1.7)],
]


def brow(points):
    """Leans the open end out over the step, further the higher it is."""
    out = points.copy()
    edge = GABLE - (0.6 + 2.3 * np.clip(points[:, 2] - 2.15, 0, 9) / 4.65)
    near = points[:, 0] < -2
    out[near, 0] = -2 + (points[near, 0] + 2) * ((edge[near] + 2) / (GABLE + 2))
    return out


def crest(x, _y):
    """The ridge climbs to the open end. House takes a sag, so this is less than nothing."""
    return 0.10 * np.clip(1 - ((x - 0.4) / 2.0) ** 2, 0, 1) - 0.80 * smoothstep(0.5, -6.8, x) ** 1.5


def lift(p):
    """The eave climbs toward the open end too, and dips where the south side is widest."""
    x = p[:, 0]
    return smoothstep(1.7, 2.5, p[:, 2]) * (0.26 * smoothstep(-0.5, -5.0, x) - 0.07 * np.exp(-(((x - 0.6) / 1.6) ** 2)))


def round_end(offset, count):
    """A quarter of the way to three quarters: points round the east end, `offset` outside the wall."""
    a = np.linspace(0, np.pi / 2, count + 1)
    x, y = v.round_corner(WIDE + offset, a)
    first = np.stack([x + APSE, y], 1)
    return np.concatenate([first, (first * (1, -1))[::-1][1:]])


def horseshoe(offset, start, end, step, count):
    """A line round the hall, anticlockwise from above, and the way in from each point of it."""
    side = WIDE + offset
    south = np.linspace(start, APSE, max(1, round((APSE - start) / step)) + 1)
    north = np.linspace(APSE, end, max(1, round((APSE - end) / step)) + 1)
    path = np.concatenate(
        [np.stack([south, 0 * south - side], 1), round_end(offset, count)[1:-1], np.stack([north, 0 * north + side], 1)]
    )
    ahead = np.gradient(path, axis=0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    return path, np.stack([-ahead[:, 1], ahead[:, 0]], 1)


def roof(house):
    level, keep = house.level, DETAIL[house.level]
    seed = 0
    runs = [(-4.0, 2.0), (-2.0, 2.0), (0.0, 1.5)]
    for turn, line in ((0, runs), (180, runs[::-1])):
        for x, long in line:
            at = (x, -WIDE, 0) if turn == 0 else (x + long, WIDE, 0)
            warp = brow if x < -2 else None
            for part in (
                v.thatch(long, level, HALL_ROOF, STREET_EAVE, keep["street"], keep["across"], seed, False, False),
                v.ceiling(long, level),
                *([v.ridge(long, level, seed, (WIDE, HALL_ROOF[-1][1]))] if turn == 0 and level < 3 else []),
            ):
                house.place(part, at, turn, ring="roof", warp=warp)
            seed += 1
        if turn == 0:
            for quarter in (0, 90):
                house.place(v.thatch_corner(level, 7, HALL_ROOF, False), (APSE, 0, 0), quarter, ring="roof")
                house.place(v.ceiling_corner(level), (APSE, 0, 0), quarter, ring="roof")
    house.place(v.verge(level), (GABLE, -WIDE, 0), 0, warp=brow)
    # The other half of the gable is the same part seen in a mirror.
    other = v.verge(level)
    for piece in other.pieces:
        piece["points"] = piece["points"] * (1, -1, 1)
        piece["faces"] = piece["faces"][:, ::-1]
        piece["u"] = piece["u"] + 1.7
    house.place(other, (GABLE, WIDE, 0), 0, warp=brow)
    if level < 3:
        house.place(v.ridge_end(level, HALL_ROOF[-1][1]), (APSE, 0, 0))
    if level < 2:
        # Two poles lashed over the front, where the canoe's stem would stand.
        for way in (-1, 1):
            low, high = (GABLE + 0.10, 0.62 * way, 6.42), (GABLE - 0.02, -0.36 * way, 7.20 + 0.09 * way)
            house.place(v.stick(low, high, 0.062, 5 + way, sides=5 - level, tip=0.62), warp=brow)


def frame(house):
    """The timbers that hold the roof up, all of them in sight."""
    level = house.level
    if level > 2:
        return

    def pole(a, b, thick, seed, sides=4, warp=None, tint=0.85):
        house.place(v.stick(a, b, thick, seed, sides=max(3, sides - level), tip=0.92), warp=warp, tint=tint)

    for way in (-1, 1):
        pole((-4.55, 2.86 * way, PLATE + 0.06), (APSE, 2.86 * way, PLATE + 0.06), 0.085, 3 + way, 5)
    bend = round_end(0.36, 2)
    for k, (a, b) in enumerate(zip(bend, bend[1:])):
        pole((*a, PLATE + 0.06), (*b, PLATE + 0.06), 0.075, 7 + k)
    for k, (x, z) in enumerate(((-3.40, PLATE + 0.20), (-0.95, PLATE + 0.22), (1.42, PLATE + 0.19))):
        pole((x, -3.02, z), (x + 0.10, 3.02, z + 0.02), 0.088, 11 + k, 5)
    if level < 2:
        lean = HALL_UNDER + (0.09, -0.09)
        for k, x in enumerate((-3.98, -3.1, -2.2, -1.25, -0.3, 0.65, 1.5)[:: 1 + level]):
            for way in (-1, 1):
                points = [(x, way * (WIDE - d), z) for d, z in lean]
                for a, b in zip(points, points[1:]):
                    pole(a, b, 0.045, k * 3 + way, 3, warp=brow)
        for k, a in enumerate(np.radians((-52, -18, 16, 50)[:: 1 + level])):
            points = [(APSE + (WIDE - d) * math.cos(a) * 1.04, (WIDE - d) * math.sin(a) * 1.04, z) for d, z in lean]
            for p, q in zip(points, points[1:]):
                pole(p, q, 0.045, 40 + k, 3)
        for k, (d, z) in enumerate(lean[1:3] + (0.05, -0.06)):
            for way in (-1, 1):
                pole((GABLE - 0.16, way * (WIDE - d), z), (APSE, way * (WIDE - d), z), 0.055, 50 + k, 4, warp=brow)
        if level == 0:
            pole((GABLE - 0.10, 0, 6.30), (APSE + 0.1, 0, 6.32), 0.09, 61, 5, warp=brow)


def posts(house):
    level = house.level
    for k, (mark, x, y) in enumerate(POSTS):
        # The boy lies beside the first. From there he can see the whole of his own family's mark.
        foot = 0.78 + 0.07 * math.sin(k * 2.7) if k else 0.50
        part = v.carved_post(level, k, mark, PLATE - FLOOR, 0.118 + 0.010 * math.sin(k * 4.1), foot=foot)
        house.place(part, (x, y, 0))
    # The ridge stands on three. Its front one is the village's own.
    top = HALL_UNDER[-1][1] - FLOOR
    house.place(v.carved_post(level, 21, 0, top + 0.02, 0.158, marks=9, foot=0.46), (*TALL, 0))
    house.place(v.pedestal(level, 0.42, 0.40), (*TALL, 0))
    for k, x in enumerate((-0.30, 1.42)):
        r = 0.115 - 0.01 * k
        rows = [(FLOOR, r * 1.2), (1.4, r), (3.4, r * 0.95), (top + FLOOR - 0.02, r * 0.8)][:: 1 if level == 0 else 3]
        house.place(
            v.turned(rows, (7, 5, 4, 3)[level], "timber", k, start=k, smooth=f"ridge{k}"), (x, 0.05 - 0.1 * k, 0)
        )
        if level < 3:
            house.place(v.pedestal(level, 0.33, 0.27, k + 1), (x, 0.05 - 0.1 * k, 0))


def seats(house):
    """The low wall and the clay bench that grows out of it, worn by nine families."""
    level = house.level
    path, inwards = horseshoe(0, 0.55, -3.15, (0.30, 0.6, 1.4, 4.0)[level], (9, 5, 3, 2)[level])
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    if level == 0:
        # Round the ends over.
        extra = [0.05, 0.14, walked[-1] - 0.14, walked[-1] - 0.05]
        marks = np.sort(np.concatenate([walked, extra]))
        path, inwards = (np.stack([np.interp(marks, walked, q[:, k]) for k in (0, 1)], 1) for q in (path, inwards))
        walked = marks
    ends = np.minimum(walked, walked[-1] - walked)
    full = np.clip(np.sqrt(1 - np.clip(1 - ends / 0.30, 0, 1) ** 2), 0.001, 1) if level == 0 else np.ones(len(walked))
    # Nobody plastered it level.
    sway = 0.030 * np.sin(walked * 1.1 + 1.0) + 0.018 * np.sin(walked * 2.9)
    worn = sum(np.exp(-(((walked - h) / 0.25) ** 2)) * (0.75 + 0.25 * math.sin(h * 9)) for h in HOLLOWS)
    middle = 0.41  # everything shrinks toward here at the ends

    def row(d, z, sit=0.0, back=0.0):
        return middle + (d - back * worn - middle) * full, FLOOR - 0.02 + (
            z + sway * min(1, z / 0.4) - sit * worn
        ) * full**0.3

    # The wall outside, its back, the seat that everyone has polished, and the dusty front of it.
    runs = [
        ("wall", [row(0.0, 0.0), row(0.035, 0.22), row(0.06, 0.60)], (0.0, 0.26), 1.0),
        (
            "wall",
            [row(0.06, 0.60), row(0.12, 0.70), row(0.21, 0.70), row(0.27, 0.62, 0, 0.03), row(0.31, 0.46, 0.07, 0.03)],
            (0.55, 0.92),
            0.95,
        ),
        (
            "burnished",
            [row(0.31, 0.46, 0.07, 0.03), row(0.50, 0.41, 0.085), row(0.72, 0.42, 0.065), row(0.80, 0.36, 0.035)],
            (0.45, 0.98),
            1.0,
        ),
        ("wall", [row(0.80, 0.36, 0.035), row(0.835, 0.18), row(0.83, 0.0)], (0.26, 0.10), 0.94),
    ]
    keep = {5: [0, 2, 4], 4: [0, 2, 3], 3: [0, 2]}
    for k, (strip, rows, (low, high), tint) in enumerate(runs):
        if level > 2 and k == 1:
            continue
        rows = rows if level == 0 else [rows[q] for q in keep[len(rows)]]
        if level > 2:
            rows = [rows[0], rows[-1]]
        # Between two people the clay keeps its dust.
        rub = 1 - 0.20 * (1 - np.clip(worn, 0, 1)) if strip == "burnished" else np.ones(len(walked))
        shade = np.tile(tint * rub, len(rows))
        part = v.sweep(path, inwards, rows, strip, np.linspace(low, high, len(rows)), smooth="bench", tint=shade)
        house.place(part)


def clay_floor(house, outline, inwards, near, far, half, z, across, seed=0.0, name="floor"):
    """A swept floor with a rounded, polished rim. No edge of it is straight.

    The floor runs from `near(y)` to `far(y)` for y up to `half`. The rim rolls over its edge.
    """
    level = house.level
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(outline, axis=0), axis=1))])
    turn = 2 * np.pi * walked / walked[-1]
    wander = 0.045 * np.sin(3 * turn + seed) + 0.028 * np.sin(7 * turn + 2 * seed) + 0.012 * np.sin(17 * turn)
    rim = [(-0.15, -0.03), (-0.10, z - 0.055), (0.0, z + 0.012), (0.17, z - 0.012)]
    rim = rim if level < 2 else [rim[0], rim[2], rim[3]] if level == 2 else [rim[0], rim[2]]
    rim = [(d + wander, height) for d, height in rim]
    v_rim = np.linspace(0.02, 0.62, len(rim))
    house.place(v.sweep(outline, inwards, rim, "burnished", v_rim, smooth=f"{name}_rim"))
    # Each pass of the broom is a metre wide, and comes back the other way.
    whole = np.arange(math.ceil(-half + 0.05), half - 0.04)
    rows = [-half, *whole, half] if level < 3 else [-half, half]
    if level == 0:
        rows = sorted([*rows, -half + 0.12, half - 0.12])
    columns = np.linspace(0, 1, across)
    points = np.array([[(near(y) + (far(y) - near(y)) * t, y, z) for t in columns] for y in rows])
    # Keep off the strip's edges: a small mip mixes them with the strip next door, which draws a line.
    pass_v = 0.04 + 0.92 * np.abs((points[..., 1] + 1) % 2 - 1)
    part = v.Part()
    part.grid(points, points[..., 0], v.STRIPS["ground"].v(pass_v), "ground", smooth=name)
    house.place(part)


def floors(house):
    """The hall's floor and the west step."""
    level = house.level
    side, corner = WIDE + 0.60, 0.40

    def far(y):
        a = np.linspace(0, np.pi / 2, 60)
        x, q = v.round_corner(side, a)
        return APSE + np.interp(-abs(y), q, x)

    def rounding(y, half, r):
        return r - math.sqrt(max(0.0, r * r - max(0.0, abs(y) - half + r) ** 2))

    path, _ = horseshoe(0.60, FRONT + corner, FRONT + corner, (0.9, 1.8, 3.0, 6.0)[level], (7, 4, 3, 2)[level])
    bend = np.linspace(0, np.pi / 2, (4, 3, 2, 2)[level])
    round_off = np.stack([FRONT + corner - corner * np.sin(bend), side - corner + corner * np.cos(bend)], 1)
    front = np.linspace(side - corner, corner - side, (8, 5, 3, 2)[level])[1:-1]
    closing = [round_off[1:], np.stack([0 * front + FRONT, front], 1), (round_off * (1, -1))[::-1]]
    path = np.concatenate([path, *closing])
    ahead = np.roll(path[:-1], -1, 0) - np.roll(path[:-1], 1, 0)
    ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
    inwards = np.stack([-ahead[:, 1], ahead[:, 0]], 1)
    inwards = np.concatenate([inwards, inwards[:1]])
    across = (9, 6, 3, 2)[level]
    clay_floor(house, path, inwards, lambda y: FRONT + rounding(y, side, corner), far, side, FLOOR, across, seed=1.0)
    if level > 2:
        return
    # The step has sunk where people climb it, and where two of them sit.
    a, b, r = (STEP_X[1] - STEP_X[0]) / 2, (STEP_Y[1] - STEP_Y[0]) / 2, 0.50
    step = House(level)
    outline, inwards = v.rounded(a, b, r, (4, 3, 2)[level])
    if level < 2:
        # More corners along the straights, so that they can wander.
        walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(outline, axis=0), axis=1))])
        more = np.arange(0, walked[-1], 0.75 + 0.5 * level)
        marks = np.sort(np.concatenate([walked, [m for m in more if np.abs(walked - m).min() > 0.2]]))
        outline, inwards = (
            np.stack([np.interp(marks, walked, q[:, k]) for k in (0, 1)], 1) for q in (outline, inwards)
        )
    left, right = (lambda y: rounding(y, b, r) - a), (lambda y: a - rounding(y, b, r))
    clay_floor(step, outline, inwards, left, right, b, STEP, (6, 4, 2)[level], seed=4.0, name="step")
    for piece in step.placed:
        part = v.Part()
        part.pieces.append(piece)
        house.place(part, (sum(STEP_X) / 2, sum(STEP_Y) / 2, 0))


def things(house):
    """What people left a minute ago, in a mesh of its own."""
    level = house.level
    if level > 1:
        return

    def put(part, x, y, z=FLOOR, turn=0.0, tint=1.0):
        house.place(part, (x, y, z), turn, name="things", tint=tint, bent=False)

    # His stool is the low one: he gave up the good one.
    put(v.round_stool(level, 4), BOARD[0] - 0.62, BOARD[1] - 0.10, STEP, 20)
    put(v.round_stool(level, 1), BOARD[0] + 0.62, BOARD[1] - 0.06, STEP, -35)
    # Inside, four more, where the last quarrel left them. One has gone over.
    put(v.stool(level, 7), -2.55, -1.75, FLOOR, 60)
    put(v.round_stool(level, 6), -0.15, -1.40, FLOOR, 10)
    fallen = v.stool(level, 9)
    for piece in fallen.pieces:
        x, y, z = piece["points"].T
        piece["points"] = np.stack([z, y, 0.145 - x], 1)
    put(fallen, 0.95, -1.75, FLOOR, 115)
    put(v.floor_mat(level, 1.5), 1.35, 0.75, FLOOR, 12)
    put(v.jar(level, 0.46, 0.80), 3.05, -0.75, FLOOR, 40)
    put(v.bowl(level, "timber", 0.6), 2.72, -0.62, FLOOR, 0)
    put(v.broom(level), -3.02, 2.42, FLOOR, 160)
    # Etebom's stick leans on the great post. Nobody sits in that corner now.
    put(
        v.stick(
            (TALL[0] - 0.52, TALL[1] + 0.10, STEP), (TALL[0] - 0.15, TALL[1] + 0.03, 1.16), 0.019, 3, 5 - level, 1.0
        ),
        0,
        0,
        0,
    )
    # The beaters lie where the drummer dropped them.
    put(v.peg((-2.45, 0.30, 1.075), (-1.95, 0.40, 1.09), 0.024, 5 - level, 1, 0.7), 0, 0, 0)
    put(v.peg((-2.62, -0.12, FLOOR + 0.03), (-2.20, -0.34, FLOOR + 0.025), 0.024, 5 - level, 2, 0.7), 0, 0, 0)


DRUM = (-1.75, 0.72, 11.0)

# name: (x, y, z, which way it faces, in degrees anticlockwise from east)
NODES = {
    "board": (*BOARD, STEP, -90),
    "seat_etebom": (BOARD[0] - 0.62, BOARD[1] - 0.10, STEP + 0.27, 0),
    "seat_nkoyo": (BOARD[0] + 0.62, BOARD[1] - 0.06, STEP + 0.31, 180),
    "lie_boy": (BOARD[0] + 0.02, BOARD[1] + 0.92, STEP, -90),
    "drum_strike": (DRUM[0], DRUM[1], FLOOR + 1.12, 90),
    "step_top": (-5.9, -1.9, STEP, 35),
}


def shed(level):
    house = House(level, seed=8, sag=crest, lean=(0.0, 0.05))
    house.lift = lift
    roof(house)
    frame(house)
    posts(house)
    seats(house)
    floors(house)
    house.place(v.slit_drum(level), (DRUM[0], DRUM[1], FLOOR), DRUM[2], name="drum", bent=False)
    things(house)
    house.paths = PATHS
    return house


def nodes(parent=None):
    out = []
    for name, (x, y, z, turn) in NODES.items():
        node = bpy.data.objects.new(name, None)
        node.empty_display_size = 0.15
        node.location, node.rotation_euler.z = (x, y, z), math.radians(turn)
        bpy.context.scene.collection.objects.link(node)
        out.append(node)
    return out


def main():
    from home import export, materials

    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--textures")
    parser.add_argument("--levels", nargs="+", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--rays", type=int, default=48)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    kit.reset()
    materials(os.path.abspath(options.textures or os.path.join(out, "textures")), names=("earth", "palm", "craft"))
    report, every = {}, []
    for level in options.levels:
        start = time.perf_counter()
        objects = list(shed(level).build(options.rays, reach=3.4).values())
        for obj in objects:
            obj.name = obj.data.name = f"{obj.name.split('.')[0]}_lod{level}"
        marks = nodes()
        path = os.path.join(out, f"shed_lod{level}.glb")
        size = export(objects + marks, path)
        for mark in marks:
            bpy.data.objects.remove(mark)
        report[f"shed_lod{level}.glb"] = {
            "triangles": {o.name: kit.triangles(o) for o in objects},
            "total": sum(kit.triangles(o) for o in objects),
            "draws": sum(len(o.data.materials) for o in objects),
            "bytes": size,
            "seconds": round(time.perf_counter() - start, 1),
        }
        every += objects
    if len(options.levels) == 4:
        report["shed.shape.glb"] = {"bytes": export(every + nodes(), os.path.join(out, "shed.shape.glb"), images=False)}
    with open(os.path.join(out, "shed.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
