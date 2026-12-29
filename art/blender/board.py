"""The board game on the Shed's west step: a hero prop, seen from 40 cm away.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/board.py -- OUT_DIR [--size 1024]

Writes the `board` texture set (board, seeds, and the one seed that leaves), and
board.glb. shed.py puts the same parts on the step.

**The game is real, and recorded in this region.** K. C. Murray wrote it down
among the Oron clan, on the Cross River estuary, on 7 May 1937. H. J. R. Murray
printed it in *A History of Board-Games Other Than Chess* (1951), p. 186, which
we know through the Ludii database's summary (https://ludii.games/data.php?gameId=208),
where it is called Whyo. Two rows of six pits, two stores, four seeds in a pit,
sown anticlockwise. If the last seed makes four, you take the four. If it lands
in an empty pit your turn ends. Otherwise you lift what is there and sow on.
Whoever won the last round owns seven pits in the next: their own six and the
next one round. K. P. Humpidge (*Nigeria* 16, 1938) gives the same two rows of
six, and says that in the Southern Provinces the counters are "a very hard
grey-green seed" the size of a hazelnut, a Caesalpinia, and that some boards are
"shaped out externally, like rows of adjoining cups". So is this one. He adds
that some carry a carved head. This one does not.

What is ours: this board, its wear, its mend and its notches, and the odd seed.

**The position is legal**, reached by play from the start. It is Etebom's turn,
and he has not seen that his big pit, sown, drops its last seed into Nkoyo's
three and takes four. His other moves take nothing. Nkoyo then lifts those
three out of danger, as the script says.

**What a sharp player can read.** Nkoyo's edge is full of small notches, one for
each game won. Etebom's edge has none. The first pit on his side is as polished
as hers, because the winner owns it.

**The seed that leaves** is not like the others. One was lost years ago, and
somebody made up the number with a sea bean: flat, nearly black, with a band
round its rim. Sea beans float. The tide brought it here from another shore. It
lies on top of the big pit.
"""

import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
from kit import smoothstep, srgb
from mathutils import Euler, Vector
from surfaces import TIMBER_DARK, blend, fbm2, finish, noise2, save_sheet
from village import House, Part

PITCH, ROW = 0.078, 0.092  # from pit to pit along the board, and between the rows
STORE = 0.098
LONG, WIDE, HIGH = 6 * PITCH + 2 * STORE, 2 * ROW, 0.066
RADIUS, DEPTH = 0.0325, 0.0275

# Seeds in each pit, sown from 0 to 11. Etebom owns 0 to 5, Nkoyo 6 to 11.
POSITION = (3, 9, 0, 1, 1, 0, 0, 2, 1, 0, 3, 0)
STORES = {"etebom": 8, "nkoyo": 20}
BIG = 1

SIZE = 1024
DENSE = 1500.0 / SIZE  # texture widths to a metre of wood
EDGE = 12 / SIZE
SIDE = 0.100  # metres of texture for the side of the board, from its foot to its lip
ROWS = {"top": EDGE, "left": EDGE + 0.318, "right": EDGE + 0.476, "ends": EDGE + 0.634}
BEANS = [(0.012 + 0.186 * k, 0.800, 0.180, 0.170) for k in range(3)]  # left, bottom, width, height
SEA_BEAN = (0.575, 0.795, 0.413, 0.193)
TWINE = (0.012, 0.978, 0.55, 0.016)


def pits():
    """(name, x, y, half sizes) for the twelve pits and two stores. Hand cut, so none is true.

    x runs along the board from the boy, y across it from Etebom to Nkoyo.
    """
    rng = np.random.default_rng(71)
    out = []
    for k in range(12):
        column = k if k < 6 else 11 - k
        x = -LONG / 2 + STORE + PITCH * (column + 0.5) + rng.normal(0, 0.0013)
        y = (-ROW / 2 if k < 6 else ROW / 2) + rng.normal(0, 0.0013)
        r = RADIUS * rng.uniform(0.95, 1.06)
        out.append((f"pit_{k + 1:02d}", x, y, r * rng.uniform(0.98, 1.05), r))
    out.append(("store_nkoyo", -LONG / 2 + STORE / 2 + 0.003, 0.002, 0.0375, 0.071))
    out.append(("store_etebom", LONG / 2 - STORE / 2 - 0.003, -0.001, 0.0365, 0.069))
    return out


PITS = pits()


def crown(x, y):
    """How far the top is worn away from flat."""
    end = smoothstep(LONG / 2 - 0.05, LONG / 2, np.abs(x))
    return -0.004 * end - 0.0022 * smoothstep(0.05, ROW, np.abs(y)) + 0.0014 * np.sin(x * 11 + 1) * np.cos(y * 14)


def outline(x, y):
    """Pushes the straight edge of the board into its real shape."""
    a, b = np.abs(x) / (LONG / 2), y / ROW
    # Boat-shaped ends, one blunter than the other, and an edge of adjoining cups.
    blunt = np.where(x > 0, 0.030, 0.021)
    out_x = np.sign(x) * np.where(a > 0.999, 0.014 - blunt * np.abs(b) ** 2.4, 0)
    cup = np.cos(2 * np.pi * (x + LONG / 2 - STORE) / PITCH) * (np.abs(x) < LONG / 2 - STORE + 0.001)
    out_y = np.where(np.abs(b) > 0.999, np.sign(y) * (-0.0009 * cup + 0.0012 * np.sin(23 * x)), 0)
    out_y = out_y - np.sign(y) * 0.006 * smoothstep(LONG / 2 - 0.10, LONG / 2, np.abs(x)) * (np.abs(b) > 0.999)
    return x + out_x, y + out_y


def on_top(x, y):
    return ROWS["top"] * 0 + EDGE + (x + LONG / 2 + 0.016) * DENSE, ROWS["top"] + (y + ROW + 0.006) * DENSE


def board(level=0):
    """The board. Each pit is a ring of quads inside its own share of the top."""
    part = Part()
    around = (16, 10, 6)[level]
    for name, cx, cy, rx, ry in PITS:
        store = name.startswith("store")
        if store:
            left, right = (-LONG / 2, -LONG / 2 + STORE) if cx < 0 else (LONG / 2 - STORE, LONG / 2)
            low, high = -ROW, ROW
            across, up = (4, 8) if level == 0 else (3, 4) if level == 1 else (1, 2)
        else:
            column = round((cx + LONG / 2 - STORE) / PITCH - 0.5)
            left = -LONG / 2 + STORE + PITCH * column
            right, low, high = left + PITCH, (0 if cy > 0 else -ROW), (ROW if cy > 0 else 0)
            across = up = around // 4 if level == 0 else 2 if level == 1 else 1
        square = [(left + (right - left) * t, low) for t in np.arange(across) / across]
        square += [(right, low + (high - low) * t) for t in np.arange(up) / up]
        square += [(right - (right - left) * t, high) for t in np.arange(across) / across]
        square += [(left, high - (high - low) * t) for t in np.arange(up) / up]
        square = np.array([*square, square[0]])
        angle = np.arctan2((square[:, 1] - cy) / (high - low), (square[:, 0] - cx) / (right - left))
        ring = np.stack([np.cos(angle), np.sin(angle)], 1)
        wobble = 1 + 0.030 * np.sin(2 * angle + cx * 40) + 0.018 * np.sin(3 * angle + cy * 50)
        x, y = outline(square[:, 0], square[:, 1])
        rows = [np.stack([x, y, HIGH + crown(square[:, 0], square[:, 1])], 1)]
        deep = DEPTH * (1.10 if store else 1.0)
        steps = (
            [(1.02, 0.02), (0.84, 0.58), (0.42, 0.97), (0.0, 1.02)]
            if level == 0
            else [(1.02, 0.0), (0.6, 0.85), (0.0, 1.0)]
        )
        if level == 2:
            steps = [(1.0, 0.0), (0.0, 1.0)]
        for share, drop in steps:
            px, py = cx + ring[:, 0] * rx * share * wobble, cy + ring[:, 1] * ry * share * wobble
            rows.append(np.stack([px, py, HIGH + crown(px, py) - deep * drop], 1))
        points = np.array(rows)
        u, v = on_top(points[..., 0], points[..., 1])
        index = np.arange(points[..., 0].size).reshape(points.shape[:2])
        quads = np.stack([index[:-2, :-1], index[:-2, 1:], index[1:-1, 1:], index[1:-1, :-1]], -1).reshape(-1, 4)
        part.add(points.reshape(-1, 3), quads, u.ravel(), v.ravel(), None, smooth="board", fixed=True, material="board")
        last = points[-2:].reshape(-1, 3)
        n = points.shape[1]
        fan = np.stack([np.arange(n - 1), np.arange(1, n), np.full(n - 1, n)], 1)
        u, v = on_top(last[:, 0], last[:, 1])
        part.add(last, fan, u, v, None, smooth="board", fixed=True, material="board")
        # The outside of the board under this share of the edge.
        for where, start, stop in (
            ("left", 0, across),
            ("end", across, across + up),
            ("right", across + up, 2 * across + up),
            ("end", 2 * across + up, 2 * across + 2 * up),
        ):
            run = square[start : stop + 1]
            edge = {"left": -ROW, "right": ROW}.get(where)
            if (
                edge is not None
                and abs(run[0, 1] - edge) > 1e-9
                or where == "end"
                and abs(abs(run[0, 0]) - LONG / 2) > 1e-9
            ):
                continue
            sides(part, run, where, level)
    if level < 2:
        mend(part, level)
    return part


def sides(part, run, where, level):
    x, y = outline(run[:, 0], run[:, 1])
    out = np.stack([np.where(where == "end", np.sign(x), 0), np.where(where == "end", 0, np.sign(y))], 1)
    if where != "end":
        # Below the lip each pit shows outside as its own cup.
        cup = np.abs(np.sin(np.pi * (run[:, 0] + LONG / 2 - STORE) / PITCH)) ** 0.7
        cup = np.where(np.abs(run[:, 0]) > LONG / 2 - STORE + 1e-6, 0.8, cup)
    else:
        cup = np.full(len(x), 0.85)
    top = HIGH + crown(run[:, 0], run[:, 1])
    rows = [(0.0, top), (-0.004 - 0.017 * (1 - cup), 0.55 * top), (-0.022 - 0.026 * (1 - cup), 0 * top)]
    if level:
        rows = [rows[0], rows[2]]
    points = np.array([np.stack([x + out[:, 0] * d, y + out[:, 1] * d, z], 1) for d, z in rows])
    along = x if where != "end" else y + math.copysign(0.33, x[0]) * 0.5
    u = EDGE + (along + LONG / 2 + 0.016) * DENSE
    v = ROWS["ends" if where == "end" else where] + np.linspace(SIDE, 0.0, len(rows)) * DENSE
    part.grid(points, u, v, None, smooth="board", fixed=True, material="board", flip=True)


CRACK = [(LONG / 2 + 0.01, 0.034), (LONG / 2 - 0.04, 0.040), (LONG / 2 - 0.10, 0.034), (LONG / 2 - 0.155, 0.043)]
STITCHES = [(LONG / 2 - 0.012, 0.036), (LONG / 2 - 0.108, 0.036), (LONG / 2 - 0.133, 0.039)]


def mend(part, level):
    """The end split once. Somebody drilled it and sewed it shut."""
    left, bottom, wide, tall = TWINE
    for n, (cx, cy) in enumerate(STITCHES):
        lean = (0.004, -0.003, 0.002)[n]
        path = np.array([(-0.0125, -0.0030), (-0.009, 0.0016), (0.0, 0.0030), (0.009, 0.0016), (0.0125, -0.0030)])
        if level:
            path = path[[0, 2, 4]]
        for shift in (-0.0017, 0.0017):
            ring = []
            for across, rise in path:
                x, y = cx + shift + lean * across / 0.0125, cy + across
                centre = np.array([x, y, HIGH + float(crown(np.array(x), np.array(y))) + rise])
                ring.append(
                    [centre + (0.0017 * math.cos(a), 0, 0.0017 * math.sin(a)) for a in np.linspace(math.pi, 0, 4)]
                )
            points = np.array(ring)
            v = bottom + tall * np.linspace(0.05, 0.95, 4)
            u = left + wide * np.linspace(0, 0.05, len(path)) + 0.07 * wide * n
            part.grid(
                points,
                np.broadcast_to(u[:, None], points.shape[:2]),
                np.broadcast_to(v, points.shape[:2]),
                None,
                smooth=f"twine{n}{shift}",
                fixed=True,
                material="board",
                flip=True,
            )


# --- Seeds ---------------------------------------------------------------


def ball(cell, shape, sides, rows, material="board"):
    """A closed round thing with its poles at each end of x, wrapped once in `cell`."""
    left, bottom, wide, tall = cell
    a, b = np.linspace(0, 2 * np.pi, sides + 1), np.linspace(0, np.pi, rows + 1)
    ga, gb = np.meshgrid(a, b)
    points = shape(np.stack([-np.cos(gb), np.sin(gb) * np.cos(ga), np.sin(gb) * np.sin(ga)], -1))
    part = Part()
    part.grid(
        points,
        left + wide * a / (2 * np.pi),
        bottom + tall * b / np.pi,
        None,
        smooth="seed",
        fixed=True,
        material=material,
    )
    return part


def seed(kind, level=0):
    """A nicker nut, two centimetres long. Three of them, all a little lopsided."""
    size = np.array([(0.0104, 0.0090, 0.0082), (0.0097, 0.0092, 0.0086), (0.0108, 0.0087, 0.0080)][kind])

    def shape(p):
        lump = 1 + 0.05 * np.sin(p[..., :1] * 2.4 + kind) + 0.035 * np.sin(p[..., 1:2] * 3.1 + 2 * kind)
        return p * size * lump

    return ball(BEANS[kind], shape, (9, 7, 5)[level], (6, 4, 3)[level])


def sea_bean(level=0):
    """The odd one: a flat, heavy disc, worn on one face by a thumb."""

    def shape(p):
        x, y, z = p[..., 0], p[..., 1], p[..., 2]
        round_ = np.hypot(x, y)
        squash = np.maximum(round_, 1e-6) ** -0.18  # fuller at the rim than a ball
        flat = 1 - 0.10 * smoothstep(0.55, 1.0, -y)  # and a straighter side, where it grew
        thumb = 0.0011 * np.exp(-(((x - 0.15) / 0.5) ** 2) - ((y + 0.05) / 0.45) ** 2) * (z > 0)
        return np.stack([x * squash * 0.0152, y * squash * 0.0140 * flat, z * 0.0074 - thumb], -1)

    return ball(SEA_BEAN, shape, (18, 10, 6)[level], (10, 6, 3)[level])


def pit_seeds():
    """How many seeds go into each pit and store, by name."""
    counts = {f"pit_{k + 1:02d}": n for k, n in enumerate(POSITION)}
    return counts | {f"store_{who}": n for who, n in STORES.items()}


def settle(board_mesh, protos):
    """Drops every seed where it belongs and lets it come to rest. Returns name: (kind, matrix).

    The solver dislikes small things, so it works at twenty times life size.
    """
    big = 20.0
    scene = bpy.context.scene
    rng = np.random.default_rng(9)
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.substeps_per_frame, world.solver_iterations = 60, 60
    world.point_cache.frame_end = 400
    scene.gravity = (0, 0, -4.0)
    objects = []

    def body(obj, kind, shape):
        scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.ops.rigidbody.object_add(type=kind)
        obj.rigid_body.collision_shape = shape
        obj.rigid_body.friction, obj.rigid_body.restitution = 0.55, 0.05
        obj.rigid_body.use_margin, obj.rigid_body.collision_margin = True, 0.012
        obj.rigid_body.linear_damping, obj.rigid_body.angular_damping = 0.25, 0.55

    tray = board_mesh.copy()
    tray.transform([[big, 0, 0, 0], [0, big, 0, 0], [0, 0, big, 0], [0, 0, 0, 1]])
    body(bpy.data.objects.new("tray", tray), "PASSIVE", "MESH")
    number = 0
    for name, count in pit_seeds().items():
        _, cx, cy, rx, ry = next(p for p in PITS if p[0] == name)
        for k in range(count):
            number += 1
            odd = name == f"pit_{BIG + 1:02d}" and k == count - 1
            kind = "sea" if odd else int(rng.integers(3))
            mesh = protos[kind].copy()
            mesh.transform([[big, 0, 0, 0], [0, big, 0, 0], [0, 0, big, 0], [0, 0, 0, 1]])
            obj = bpy.data.objects.new("the_seed" if odd else f"seed_{number:02d}", mesh)
            # Laid out in layers that do not touch, then let go.
            store = name.startswith("store")
            slots = (
                [(a, b) for a in (-0.5, 0.5) for b in (-2, -1, 0, 1, 2)]
                if store
                else [(-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)]
            )
            a, b = slots[(k * 7) % 10 if store else k % 4]
            layer = k // len(slots)
            x = cx + (a + 0.06 * rng.uniform(-1, 1)) * 0.0235 + 0.004 * (-1) ** layer
            y = cy + (b + 0.06 * rng.uniform(-1, 1)) * 0.0235
            obj.location = (
                Vector(
                    (
                        x if not odd else cx,
                        y if not odd else cy,
                        HIGH - (-0.004 if store else 0.006) + 0.0235 * layer + (0.006 if odd else 0),
                    )
                )
                * big
            )
            obj.rotation_euler = Euler((0.05, 0.08, 0.7) if odd else rng.uniform(0, 6, 3))
            body(obj, "ACTIVE", "CONVEX_HULL")
            objects.append((obj, kind))
    for frame in range(1, 401):
        scene.frame_set(frame)
    graph = bpy.context.evaluated_depsgraph_get()
    rest = {}
    for obj, kind in objects:
        matrix = obj.evaluated_get(graph).matrix_world.copy()
        matrix.translation = matrix.translation / big
        rest[obj.name] = (kind, matrix)
    bpy.ops.rigidbody.world_remove()
    for obj in [o for o in scene.objects if o.name == "tray" or o.name.startswith(("seed_", "the_seed"))]:
        bpy.data.objects.remove(obj)
    scene.frame_set(1)
    return rest


# --- The texture ---------------------------------------------------------


def wood_top(x, y):
    """Thirty years of oil and fingers, seen from above."""
    wander = y + 0.004 * noise2(x, y, 6, 9, 700, px=99)
    grain = fbm2(x, wander, 9, 420, 701, 4, px=99)
    broad = fbm2(x, y, 9, 26, 702, 3, px=99)
    fine = fbm2(x, y, 160, 420, 703, 2, px=99)
    ring = np.sin(2 * np.pi * (wander * 74 + 1.6 * noise2(x, y, 3, 8, 704, px=99)))
    height = 0.00034 * grain + 0.0009 * broad + 0.00012 * ring
    dark, middle, pale = srgb("4f3324"), srgb("7b5236"), srgb("b08a5e")
    color = blend(middle, dark, np.clip(0.36 - 0.85 * grain - 0.16 * ring, 0, 1))
    rough = 0.56 + 0.06 * grain
    # Open pores: short dark strokes along the grain.
    pore = smoothstep(0.42, 0.62, noise2(x, wander, 55, 640, 706, px=99)) * smoothstep(-0.5, 0.3, broad)
    height -= 0.00022 * pore
    near = np.full(x.shape, 9.0)
    inside = np.zeros(x.shape)
    for k, (_, cx, cy, rx, ry) in enumerate(PITS):
        d = np.hypot((x - cx) / rx, (y - cy) / ry)
        near = np.minimum(near, np.abs(d - 1.0) * min(rx, ry))
        # The pits have been rubbed pale. Hers, and the one she wins, more than his.
        love = (0.62 if 6 <= k < 12 or k in (0, 12) else 0.36) + 0.16 * broad
        hollow = 1 - smoothstep(0.955, 1.0, d)
        color = blend(color, blend(middle, pale, np.clip(love - 0.45 * grain - 0.12 * ring, 0, 1)), hollow)
        # Seeds fall in the middle, and leave it bruised.
        bruise = (1 - smoothstep(0.25, 0.75, d)) * smoothstep(-0.1, 0.5, fbm2(x, y, 130, 130, 705 + k, 2, px=99))
        color = blend(color, dark * 0.9, 0.42 * bruise)
        height -= 0.00035 * bruise
        # The gouge that cut the pit went round it.
        height += 0.00022 * np.sin(d * 34 + 3 * noise2(x, y, 40, 40, 730 + k, px=99)) * hollow
        rough = rough * (1 - hollow) + (0.52 + 0.16 * bruise + 0.10 * broad) * hollow
        inside = np.maximum(inside, hollow)
    color = blend(color, dark * 0.62, 0.50 * pore)
    height += 0.0005 * np.exp(-((near / 0.0016) ** 2))
    # Rims shine. The flat between them keeps old oil and red dust.
    rim = np.exp(-((near / 0.0021) ** 2)) + 0.30 * np.exp(-((near / 0.006) ** 2))
    color = blend(color, pale * 1.10, np.clip(0.72 * rim * (0.75 + 0.5 * broad), 0, 0.85))
    rough -= 0.16 * rim
    dust = smoothstep(0.10, 0.55, fbm2(x, y, 26, 30, 740, 3, px=99)) * (1 - inside) * (1 - rim)
    color = blend(color, srgb("9a6446"), 0.34 * dust)
    rough += 0.22 * dust
    # Nicks from the odd knife.
    rng = np.random.default_rng(741)
    for _ in range(34):
        cx, cy = rng.uniform(-LONG / 2, LONG / 2), rng.uniform(-ROW, ROW)
        a, long = rng.normal(0.3, 0.8), rng.uniform(0.004, 0.018)
        p, q = (x - cx) * np.cos(a) + (y - cy) * np.sin(a), (y - cy) * np.cos(a) - (x - cx) * np.sin(a)
        nick = np.exp(-((q / 0.0005) ** 2)) * smoothstep(long, long * 0.7, np.abs(p))
        height -= 0.0005 * nick
        color = blend(color, pale, 0.30 * nick)
    return height, color, rough + 0.03 * fine


def crack(x, y):
    from surfaces import curve_points, line_field

    line = curve_points([(px, py) for px, py in CRACK], 40)
    d, _, t = line_field(x, y + 0.0009 * noise2(x, y, 140, 90, 750, px=99), line)
    return 1 - smoothstep(0.0003, 0.0016 * (1.05 - t) + 0.0004, d)


def seed_skin(u, w, kind):
    """A nicker nut's shell: grey-green gone dark with hands, crazed in fine rings."""
    a = 2 * np.pi * u
    p = np.stack([-np.cos(np.pi * w), np.sin(np.pi * w) * np.cos(a), np.sin(np.pi * w) * np.sin(a)], -1).reshape(-1, 3)
    broad = kit.fbm(p, 1.6, 3, 760 + kind).reshape(u.shape)
    fine = kit.fbm(p, 9.0, 3, 770 + kind).reshape(u.shape)
    ring = np.abs(np.sin(np.pi * (11 * w + 0.35 * broad)))
    crazed = (1 - smoothstep(0.02, 0.13, ring)) * smoothstep(-0.35, 0.15, fine)
    base = [srgb("4f4a36"), srgb("453c2c"), srgb("5f5843")][kind]
    color = blend(base, base * 0.42, np.clip(0.45 + 0.9 * broad, 0, 1))
    color = blend(color, base * 1.7, 0.30 * smoothstep(0.1, 0.5, fine))
    color = blend(color, base * 0.25, 0.6 * crazed)
    eye = np.exp(-(((w - 0.03) / 0.05) ** 2))
    color = blend(color, srgb("2a2119"), 0.9 * eye)
    return -0.00010 * crazed + 0.00005 * fine, color, 0.40 + 0.16 * crazed + 0.12 * np.abs(broad) + 0.3 * eye


def sea_bean_skin(u, w):
    """Nearly black, brown where the light goes in, with the band it grew by round its rim."""
    a = 2 * np.pi * u
    x, y, z = -np.cos(np.pi * w), np.sin(np.pi * w) * np.cos(a), np.sin(np.pi * w) * np.sin(a)
    p = np.stack([x, y, z], -1).reshape(-1, 3)
    broad = kit.fbm(p, 2.0, 3, 780).reshape(u.shape)
    fleck = kit.fbm(p * (1, 1, 0.4), 7.5, 3, 781).reshape(u.shape)
    color = blend(srgb("3a1d12"), srgb("1f1512"), np.clip(0.45 + 0.8 * broad, 0, 1))
    color = blend(color, srgb("7a3f20"), 0.75 * smoothstep(0.18, 0.42, fleck))
    # The band runs three quarters of the way round, and is edged in cream.
    rim = np.abs(z) - 0.030 * np.sin(3 * np.arctan2(y, x))
    around = np.arctan2(y, x)  # the gap faces the straight side
    here = smoothstep(-2.75, -2.35, around) * (1 - smoothstep(2.10, 2.40, around))
    here = np.where((around < -1.2) & (around > -2.0), here * 1.0, here)
    band = (1 - smoothstep(0.20, 0.235, rim)) * here
    edge = np.exp(-(((rim - 0.262) / 0.032) ** 2)) * here
    color = blend(color, srgb("17110f"), band)
    color = blend(color, srgb("c9a878"), 0.92 * edge)
    height = -0.00026 * band + 0.00012 * edge
    # A thumb has polished one face for years, down to the red.
    thumb = np.exp(-(((x - 0.15) / 0.42) ** 2) - ((y + 0.05) / 0.36) ** 2) * (z > 0)
    color = blend(color, srgb("6b2f1a"), 0.55 * thumb)
    # One small chip shows how pale it is inside.
    chip = 1 - smoothstep(0.075, 0.115, np.hypot((x + 0.62) * 0.8, (y - 0.42)) + 0.03 * fleck + 9 * (z < 0.2))
    color = blend(color, srgb("d8bd90"), chip)
    height -= 0.00035 * chip
    rough = 0.30 + 0.30 * band - 0.09 * thumb + 0.4 * chip + 0.05 * np.abs(broad)
    return height, color, rough


def make_texture(size=SIZE):
    maps = {key: np.zeros((size, size, 3), np.float32) for key in ("color", "normal", "orm")}
    maps["normal"][:] = (0.5, 0.5, 1)
    maps["orm"][:] = (1, 0.6, 0)
    maps["color"][:] = srgb("5e3a24")
    pixel = (np.arange(size) + 0.5) / size

    def paint(rows, columns, values, texel, **look):
        made = finish(*values, texel, **look)
        for key, value in made.items():
            maps[key][rows, columns] = value

    # finish() wraps across, so every block is painted a little wide and then cut.
    texel = size / DENSE
    rows = slice(0, int((ROWS["left"] - 0.004) * size))
    u, w = np.meshgrid(pixel, pixel[rows])
    x, y = (u - EDGE) / DENSE - LONG / 2 - 0.016, (w - ROWS["top"]) / DENSE - ROW - 0.006
    height, color, rough = wood_top(x, y)
    split = crack(x, y)
    height -= 0.0022 * split
    color = blend(color, TIMBER_DARK * 0.35, 0.92 * split)
    paint(rows, slice(None), (height, color, np.clip(rough + 0.3 * split, 0.12, 1)), texel, depth=3.0, cavity=0.5)
    for n, where in enumerate(("left", "right", "ends")):
        start = ROWS[where] - 0.004
        rows = slice(int(start * size), int((start + 0.158) * size))
        u, w = np.meshgrid(pixel, pixel[rows])
        x, z = (u - EDGE) / DENSE - LONG / 2 - 0.016, (w - ROWS[where]) / DENSE
        grain = fbm2(x, z + 0.003 * noise2(x, z, 6, 9, 790 + n, px=99), 7, 300, 791 + n, 4, px=99)
        broad = fbm2(x, z, 12, 20, 794 + n, 3, px=99)
        tool = np.sin(2 * np.pi * (x * 95 + 2 * noise2(x, z, 14, 20, 797 + n, px=99))) * smoothstep(0.075, 0.05, z)
        color = blend(srgb("6d4027"), srgb("3c2418"), np.clip(0.42 - 0.8 * grain - 0.3 * broad, 0, 1))
        lip = smoothstep(0.080, 0.097, z)
        color = blend(color, srgb("b07c4b"), 0.62 * lip)
        color = blend(color, srgb("a5694a"), 0.65 * (1 - smoothstep(0.0, 0.022, z + 0.006 * broad)))
        height = 0.0004 * grain + 0.0009 * broad + 0.00025 * tool
        rough = 0.52 + 0.08 * grain - 0.20 * lip
        if where == "right":
            # Nkoyo's edge: a notch for every game, in the fives she counts by.
            for k in range(47):
                at = -0.215 + 0.0076 * k + 0.0042 * (k // 5) + 0.0007 * math.sin(k * 5.1)
                notch = np.exp(-(((x - at - 0.02 * (z - 0.09)) / 0.0010) ** 2)) * smoothstep(
                    0.066 + 0.004 * math.sin(k * 3.3), 0.074, z
                )
                height -= 0.0016 * notch
                color = blend(color, TIMBER_DARK * 0.5, 0.75 * notch)
        paint(rows, slice(None), (height, color, rough), texel, depth=3.0, cavity=0.5)
    for cell, skin in [(BEANS[k], lambda a, b, k=k: seed_skin(a, b, k)) for k in range(3)] + [
        (SEA_BEAN, sea_bean_skin)
    ]:
        left, bottom, wide, tall = (round(value * size) for value in cell)
        across, up = np.meshgrid(
            (np.arange(-4, wide + 4) + 0.5) / wide, np.clip((np.arange(-4, tall + 4) + 0.5) / tall, 0, 1)
        )
        around = 0.056 if cell is not SEA_BEAN else 0.088
        values = skin(across % 1, up)
        paint(
            slice(bottom - 4, bottom + tall + 4),
            slice(left - 4, left + wide + 4),
            values,
            wide / around,
            depth=4.0,
            cavity=0.6,
        )
    left, bottom, wide, tall = (round(value * size) for value in TWINE)
    across, up = np.meshgrid(np.arange(wide), np.arange(-2, tall + 2) / tall)
    twist = np.sin(across * 0.55 + up * 4)
    color = srgb("a98d5f") * (0.72 + 0.28 * twist)[..., None]
    maps["color"][bottom - 2 : bottom + tall + 2, left : left + wide] = color
    maps["orm"][bottom - 2 : bottom + tall + 2, left : left + wide] = (0.8, 0.9, 0)
    return maps


# --- Putting it together -------------------------------------------------


def protos(level=0):
    """One mesh for each kind of seed. All the seeds of a kind share it."""
    out = {}
    for kind in (0, 1, 2, "sea"):
        house = House(level, seed=1)
        house.place(sea_bean(level) if kind == "sea" else seed(kind, level), name=f"seed_{kind}", bent=False)
        obj = next(iter(house.build(shade=False).values()))
        out[kind] = obj.data
        bpy.data.objects.remove(obj)
    return out


def build(level=0, rest=None):
    """The board and its seeds round one parent. Returns (objects, where the seeds rest)."""
    house = House(level, seed=1)
    house.place(board(level), name="board", bent=False)
    wood = next(iter(house.build(rays=96, reach=0.075).values()))
    seeds = protos(level)
    if rest is None:
        rest = settle(wood.data, seeds)
    objects = [wood]
    for name, (kind, matrix) in rest.items():
        obj = bpy.data.objects.new(name, seeds[kind])
        obj.matrix_world, obj.parent = matrix, wood
        bpy.context.scene.collection.objects.link(obj)
        objects.append(obj)
    for name, cx, cy, _, _ in PITS:
        node = bpy.data.objects.new(name, None)
        node.empty_display_size = 0.02
        node.location, node.parent = (cx, cy, HIGH - DEPTH * 0.98), wood
        bpy.context.scene.collection.objects.link(node)
        objects.append(node)
    return objects, rest


def main():
    from home import export, materials

    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=SIZE)
    parser.add_argument("--reuse", action="store_true", help="keep the texture")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    textures = os.path.join(out, "textures")
    os.makedirs(textures, exist_ok=True)
    kit.reset()
    if not options.reuse:
        save_sheet("board", make_texture(options.size), textures)
    materials(textures, names=("board",))
    objects, _ = build(0)
    size = export(objects, os.path.join(out, "board.glb"))
    report = {"board": kit.triangles(objects[0]), "seed": kit.triangles(objects[1])}
    report["the_seed"] = kit.triangles(next(o for o in objects if o.name.startswith("the_seed")))
    outside = [
        o.name
        for o in objects
        if o.name.startswith(("seed", "the")) and not HIGH - DEPTH - 0.02 < o.location.z < HIGH + 0.05
    ]
    print(json.dumps(report | {"bytes": size, "fell out": outside}))


if __name__ == "__main__":
    main()
