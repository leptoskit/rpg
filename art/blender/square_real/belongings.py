"""Separate things hands and feet can move. Geometry is local to its pivot."""

import math

import board
import bpy
import numpy as np
import shed
from kit import srgb
from noon import FORWARD, RIGHT, along
from place.geometry import Batch, link, unit
from place.materials import WOOD, material
from place.palm import basket, wrap
from plan import FLOOR, UP, ground

# Clear the north bench with the high end of the turned log.
DRUM = (shed.DRUM[0], 0.06, shed.DRUM[2] + 27)


def stand(xy):
    return np.array([*xy, float(ground(*xy))])


def place(obj, where, turn=0, parent=None):
    obj.parent = parent
    obj.location = where
    obj.rotation_euler.z = math.radians(turn)
    return obj


def stool(wood, name, at, h, level, turn):
    b = Batch()
    for i in range(4):
        v = unit(1.57 * i + 0.66)
        b.tube(
            [
                v * r + UP * z
                for r, z in [(0.165, 0), (0.163, 0.018), (0.148, 0.05), (0.126, h - 0.12), (0.093, h - 0.047)]
            ],
            [0.032, 0.039, 0.037, 0.033, 0.049],
            [0.93, 0.75, 0.54],
            14 - 3 * level,
            1.82,
            rough=0.046,
        )
    seat = len(b.v)
    b.tube(
        [UP * (h + z) for z in [-0.078, -0.067, -0.042, -0.014, -0.003, 0]],
        [0.168, 0.184, 0.189, 0.186, 0.176, 0.13],
        [1.0, 0.87, 0.64],
        38 - 8 * level,
        1.59,
        rough=0.02,
    )
    # The grain continues straight across the seat, including its edge.
    points = np.array(b.v[seat:])
    b.uv[seat:] = points[:, :2] * 1.3 + points[:, 2:] * [0.33, 0.56]
    place(b.make(name, wood), at, turn)


def seeds(wood, base, level):
    b = Batch()
    for piece in board.board(0 if level < 2 else 2).pieces:
        p = piece["points"]
        f = piece["faces"] + len(b.v)
        b.v.extend(p)
        b.uv.extend(np.stack((p[:, 1] * 1.63 + p[:, 2] * 0.78, p[:, 0] * 1.5 + p[:, 2] * 0.4), axis=-1))
        tint = np.clip(0.76 + 4.8 * p[:, 2], 0.74, 1.07)
        b.c.extend(tint[:, None] * [0.93, 0.58, 0.34])
        b.f.extend(f[:, :3])
        if f.shape[1] == 4:
            b.f.extend(f[:, [0, 2, 3]])
    b.grid([[[x, y, 0.001] for x in [0.303, -0.303]] for y in [-0.059, 0.059]], 0.41)
    place(b.make("seed_board", wood), (0, 0, 0), parent=base)
    shell = material("polished seed", rough=0.29)
    prototypes = []
    for i in range(3):
        b = Batch()
        a, t = np.meshgrid(
            np.linspace(0, math.tau, [18, 12, 8, 6][level] + 1), np.linspace(-1.54, 1.54, [11, 8, 6, 4][level])
        )
        r = np.cos(t) * (0.009 + 0.00047 * np.cos(a * 3 + 0.3 * i + t))
        pos = np.stack((r * np.cos(a) * 1.13, r * np.sin(a), 0.0081 * np.sin(t)), -1)
        b.grid(pos, srgb(["b48a57", "684936", "d7b789"][i]) * (1 - 0.61 * (t > 1.12)[..., None]))
        prototypes.append(b)
    counts = board.pit_seeds()
    k = 0
    for name, x, y, rx, ry in board.PITS:
        pit = place(link(name, None), (x, y, board.HIGH), parent=base)
        store = name.startswith("store")
        for j in range(counts[name]):
            if store:
                col, row = j % 2, (j // 2) % 5
                u, v = (col - 0.5) * 0.021, (row - 2) * 0.021
                layer = j // 10
            else:
                layer = j // 7
                a = (j - 1) * math.pi / 3
                u, v = (
                    (0.02 * np.cos(a), 0.02 * np.sin(a))
                    if j and not layer
                    else ((j - 7.5) * 0.02, 0.004)
                    if layer
                    else (0.0, 0.0)
                )
            z = 0.009 - board.DEPTH * (1.1 if store else 1) + 0.009 * ((u / rx) ** 2 + (v / ry) ** 2) + layer * 0.017
            k += 1
            label = "the_seed" if k == 12 else f"seed_{k:02d}"
            proto = prototypes[k % 3]
            if k == 12:
                # The lost nut was replaced with a broad, banded sea bean.
                b = Batch()
                a, t = np.meshgrid(
                    np.linspace(0, math.tau, [26, 17, 10, 7][level] + 1), np.linspace(-1.57, 1.57, [13, 9, 7, 5][level])
                )
                pos = np.stack((0.0125 * np.cos(t) * np.cos(a), 0.011 * np.cos(t) * np.sin(a), 0.0069 * np.sin(t)), -1)
                b.grid(pos, np.where((abs(t) < 0.19)[..., None], srgb("b69264"), srgb("35211e")))
                obj = b.make(label, shell)
                z += 0.003
            elif isinstance(proto, Batch):
                obj = proto.make(label, shell)
                prototypes[k % 3] = obj.data
            else:
                obj = link(label, proto)
            place(obj, (u, v, z), k * 137, pit)


def drum(wood, level):
    b = Batch()
    # A hollow log. Both lips of the slit run into solid end grain.
    axis = np.array([1.0, 0.0, 0.0])
    centre = 0.73 * UP
    low, high = 2.04, 2.24

    def ring(x, r, a):
        return centre + axis * x + r * np.stack((a * 0, np.cos(a), np.sin(a)), axis=-1)

    def wall(x, r, angles, colour):
        # Repeat the left strip of lengthwise grain across the barrel.
        for section in np.array_split(np.arange(len(angles) - 1), 4 if len(angles) > 5 else 1):
            a = angles[section[0] : section[-1] + 2]
            p = np.stack([ring(t, s, a) for t, s in zip(x, r, strict=True)])
            u = 0.018 + (a - a[0]) * 0.24
            b.grid(p, colour, np.stack(np.meshgrid(u, np.array(x) * 0.67), -1))

    shell = np.linspace(high, low + math.tau, [57, 33, 21, 13][level])
    slit = np.linspace(low, high, 5)
    for a in (shell, slit):
        wall([-1.85, -1.81, -1.13], [0.54, 0.573, 0.59], a, [1.0, 0.78, 0.54])
        wall([1.14, 1.81, 1.85], [0.567, 0.548, 0.52], a, [0.98, 0.74, 0.47])
    wall([-1.13, 0.03, 1.14], [0.59, 0.58, 0.567], shell, [0.98, 0.75, 0.46])
    wall([1.14, -1.13], [0.411, 0.43], shell, 0.24)
    for angle in (low, high):
        edge = ring(0, 1, np.array([angle]))[0] - centre
        lip = [[centre + axis * x + edge * r for x in [-1.13, 1.14]] for r in [0.42, 0.58]]
        b.grid(lip, 0.46, np.array([[[0.11, 0], [0.11, 1]], [[0.24, 0], [0.24, 1]]]))
    for sign, radius in [(-1, 0.54), (1, 0.52)]:
        angle = np.r_[shell, slit[1:] + math.tau]
        if sign > 0:
            angle = angle[::-1]
        end = centre + 1.85 * sign * axis
        face = ring(1.85 * sign, radius, angle)
        tile = np.array([0.75, 0.5 - 0.25 * sign])
        first = len(b.v)
        b.v.extend(face)
        b.uv.extend(tile + (face - end)[:, 1:] * (0.243 / radius))
        b.c.extend([[0.79, 0.74, 0.69]] * len(face))
        hub = len(b.v)
        b.v.append(end)
        b.uv.append(tile)
        b.c.append([0.71, 0.66, 0.61])
        b.f.extend((i + 1, i, hub) for i in range(first, hub - 1))
        b.tube([[sign * 1.21, y, 0.102] for y in [-0.47, 0.47]], 0.135, [0.73, 0.52, 0.32], 8, scale=0.48)
    x, y, turn = DRUM
    place(b.make("drum", wood), (x, y, FLOOR), turn)
    b = Batch()
    b.tube(
        [[x, 0, 0] for x in [-0.14, -0.12, 0.06, 0.46, 0.49, 0.58, 0.62]],
        [0.026, 0.031, 0.023, 0.025, 0.056, 0.06, 0.038],
        0.81,
        11 - level * 2,
    )
    # Keep the loose beater on the floor beside the west rest.
    heading = math.radians(turn)
    grip = [x, y, FLOOR + 0.059] - 0.71 * unit(heading) - 0.72 * unit(heading + math.pi / 2)
    place(b.make("drum_beater", wood), grip, turn - 27)


def broom(wood, level, rng):
    b = Batch()
    # A bundle of palm ribs. Pivot at the lower hand.
    origin = stand(along(16.6, 109)) + 0.17 * RIGHT + 0.927 * UP
    neck = 0.197 * RIGHT - 0.383 * UP
    b.tube([-0.24 * RIGHT + 0.31 * UP, 0.012 * UP, neck], [0.021, 0.029, 0.043], 0.87, 9)
    for i in range([137, 78, 35, 15][level]):
        foot = origin + RIGHT * rng.uniform(0.27, 0.76) + FORWARD * rng.uniform(-0.16, 0.15)
        foot[2] = ground(*foot[:2]) + rng.uniform(0.001, 0.022)
        delta = foot - origin
        b.tube(
            [neck + unit(i * 2.4) * rng.uniform(0, 0.038), neck * 0.53 + delta * 0.47 - 0.041 * RIGHT, delta],
            np.array([0.006, 0.005, 0.0025]) * (1 + 0.36 * level),
            np.array([1.0, 0.74, 0.44]) * rng.uniform(0.5, 1.43),
            4,
            caps=False,
        )
    wrap(b, neck + 0.02 * UP, 0.046, level, 5, 0.005)
    place(b.make("broom", wood), origin)


def build(out, level):
    rng = np.random.default_rng(942)
    near = 0 if level == 1 else level
    wood = material("household wood", out, WOOD)
    for name, (x, y, z, angle) in shed.NODES.items():
        seat = name.startswith("seat_")
        person = seat or name == "lie_boy"
        anchor = FLOOR
        if name == "drum_strike":
            anchor += z - shed.FLOOR
            x, y, turn = DRUM
            angle += turn - shed.DRUM[2]
        node = place(link(name, None), (x, y, anchor), angle + 90 * person)
        if seat:
            node["seat_height_m"] = z - shed.STEP
            stool(wood, name.replace("seat", "stool"), node.location, z - shed.STEP, near, angle + 11)
        if name == "board":
            seeds(wood, node, level)
    stool(wood, "stool_guest", (-5.53, 1.09, FLOOR), 0.49, near, 29)
    stool(wood, "stool_low", (-4.71, 1.75, FLOOR), 0.37, near, -15)
    drum(bpy.data.materials["peeled timber"], near)
    broom(wood, level, rng)
    for i, at in enumerate(
        [(-1.18, -2.97, FLOOR), (-2.48, -2.91, FLOOR), (-5.84, 0.71, FLOOR), stand(along(59, 1151)) + 1.75 * UP]
    ):
        b = Batch()
        basket(b, np.zeros(3), 0.26, 0.32, near if i < 3 else level, rng)
        place(b.make(f"basket_{i + 1}", wood), at)
    # Weave density must not move fruit when the level changes.
    rng = np.random.default_rng(1097)
    fruits = material("fallen fruit", rough=0.34)
    for j in range(12):
        point = stand(along(54, 1046) + rng.normal(0, 0.43, 2))
        angle = rng.uniform(0, math.tau)
        if j == 0:
            b = Batch()
            b.tube(
                [UP * z for z in [-0.031, -0.02, 0.003, 0.018, 0.028]],
                [0.004, 0.017, 0.022, 0.017, 0.005],
                np.array([srgb(c) for c in ["592610", "d85311", "d46d14", "893118", "41211b"]])[:, None, :],
                12 - level * 2,
            )
            obj = b.make("windfall_01", fruits)
            data = obj.data
        else:
            obj = link(f"windfall_{j + 1:02d}", data)
        place(obj, point + 0.022 * UP)
        obj.rotation_euler = (0.48, 1.34, angle)
    pot = material("fired clay", rough=0.62)
    for i, at in enumerate([(-3.76, 2.07, FLOOR), (-3.49, 1.76, FLOOR), (1.07, -2.82, FLOOR)]):
        b = Batch()
        b.tube(
            [UP * z for z in [0, 0.015, 0.13, 0.26, 0.32, 0.36, 0.376, 0.38, 0.36, 0.32, 0.26, 0.13, 0.04]],
            [0.09, 0.106, 0.174, 0.175, 0.128, 0.119, 0.132, 0.109, 0.097, 0.1, 0.15, 0.15, 0.07],
            srgb(["8c4c2f", "663a2a", "a96440"][i]),
            31 - 6 * level,
            rough=0.022,
        )
        place(b.make(f"pot_{i + 1}", pot), at)
    b = Batch()
    b.tube([[0, 0, 0], -0.85 * UP], 0.007, srgb("96673b"), 6)
    b.tube(
        [-h * UP for h in [0.74, 0.78, 0.86, 0.97, 1.04, 1.17, 1.24, 1.27]],
        [0.035, 0.052, 0.063, 0.045, 0.123, 0.143, 0.115, 0.041],
        srgb("ba732f"),
        27 - 5 * level,
        rough=0.035,
    )
    place(b.make("hanging_gourd", pot), (2.21, -2.37, 2.91))
    for i, xy in enumerate([(-3.6, -26.1), (-4.64, -24.72), (-9.21, -22.65)]):
        b = Batch()
        b.tube(
            [[0, 0, 0], [0.21, 0.07, -0.006], [0.48, 0.139, 0.012], [0.75 + 0.076 * i, 0.11 - 0.07 * i, 0.006]],
            [0.02, 0.017, 0.01, 0.007],
            0.63,
            6,
        )
        b.tube([[0.48, 0.139, 0.012], [0.69 - 0.08 * i, 0.31 + 0.062 * i, 0.063 - 0.012 * i]], [0.01, 0.004], 0.67, 5)
        place(b.make(f"loose_branch_{i + 1}", wood), stand(xy) + 0.022 * UP, i * 197)
