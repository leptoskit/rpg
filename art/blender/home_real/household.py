"""Movable household things, with origins at their supports or grips."""

import numpy as np
from kit import noise
from place.geometry import Batch, unit
from place.materials import material

ROOM = {
    "sleeping_mat": (73.52, 112.74, 0.15),
    "room_water_pot": (72.9, 111.57, 0.15),
    "room_small_pot": (72.39, 111.88, 0.15),
    "room_basket": (73.28, 114.78, 0.17),
    "room_stool": (70.5, 113.98, 0.15),
    "room_pegs": (73.98, 112.67, 1.71),
    "room_wrapper": (73.81, 112.67, 1.71),
}
MOVABLE = {
    *ROOM,
    "stool",
    "white_bowl",
    "charcoal_bowl",
    "brush",
    "mat",
    "water_jar",
    "small_jar",
    "fire",
    "cooking_pot",
    "hearth_1",
    "hearth_2",
    "hearth_3",
}
UP = np.array([0.0, 0.0, 1.0])


def pot(mat, level, name, at, r, h, colour, paint=None, liquid=None):
    # Lathe a hollow clay belly, roll the lip and turn down into the neck.
    b = Batch(weld=True)
    bowl = paint is not None
    shape = (
        [
            (0.01, 0),
            (0.47, 0),
            (0.6, 0.08),
            (0.81, 0.31),
            (0.94, 0.68),
            (1, 0.91),
            (1, 0.98),
            (0.95, 1),
            (0.89, 0.97),
            (0.83, 0.64),
            (0.6, 0.21),
            (0.01, 0.13),
        ]
        if bowl
        else [
            (0.01, 0),
            (0.24, 0.022),
            (0.55, 0.089),
            (0.83, 0.21),
            (0.972, 0.37),
            (1, 0.51),
            (0.96, 0.65),
            (0.82, 0.757),
            (0.53, 0.86),
            (0.44, 0.904),
            (0.49, 0.949),
            (0.54, 0.964),
            (0.54, 0.99),
            (0.49, 1),
            (0.42, 0.985),
            (0.391, 0.94),
            (0.39, 0.90),
            (0.44, 0.85),
            (0.81, 0.71),
            (0.87, 0.54),
            (0.8, 0.32),
            (0.5, 0.17),
            (0.001, 0.11),
        ]
    )
    q, z = np.asarray(shape).T
    angle = np.linspace(0, 2 * np.pi, 56 - 12 * level)[None, :]
    rad = r * q[:, None] * (1 + 0.015 * np.cos(3 * angle + z[:, None]) + 0.008 * np.sin(7 * angle + 3 * z[:, None]))
    high = h * z[:, None] * (1 + 0.016 * np.sin(4 * angle) + 0.008 * np.cos(7 * angle + 1.7))
    rad *= 1 + 0.009 * np.sin(11 * angle + z[:, None] * 4)
    p = np.stack([rad * np.cos(angle), rad * np.sin(angle), high], axis=-1)
    tint = np.broadcast_to(colour, p.shape).copy()
    grit = noise(p.reshape(-1, 3), 27, 41).reshape(p.shape[:2])
    smoke = np.clip(0.14 + 0.74 * z[:, None] + 0.23 * grit + 0.093 * np.cos(angle * 4 + 1.8), 0.085, 1)
    tint *= smoke[..., None] * [0.65, 0.51, 0.46]
    if name == "cooking_pot":
        soot = 0.102 + 0.16 * z[:, None] + 0.029 * np.sin(angle * 7) + 0.028 * np.sin(angle * 5 + z[:, None])
        tint *= 1.3 * soot[:, :, None]
    if bowl:
        tint *= np.clip(0.76 + 0.42 * noise(p.reshape(-1, 3), 67, 77).reshape(p.shape[:2]), 0.31, 1.16)[..., None]
        # A dried rim and a few runs of pigment, with a continuous lip.
        stain = np.maximum(0, np.cos(3 * angle + 0.7)) ** 14 + np.maximum(0, np.cos(7 * angle - 0.3)) ** 24
        coverage = np.clip(0.06 * stain + (np.arange(len(shape))[:, None] >= 7), 0, 1)
        coverage[:4] = 0
        tint += (paint - tint) * coverage[..., None]
        if name == "white_bowl":
            for theta, length in [(1.92, 0.038), (2.73, 0.062), (3.02, 0.023), (3.13, 0.014), (3.85, 0.047)]:
                heights = np.linspace(h * 0.994, h - length, 9)
                radii = np.interp(heights / h, z[:7], rad[:7, round(theta / (2 * np.pi) * (rad.shape[1] - 1))])
                drip = np.stack(
                    [
                        unit(theta + 0.007 * np.sin(k)) * radius + UP * ht
                        for k, (radius, ht) in enumerate(zip(radii, heights, strict=True))
                    ]
                )
                b.tube(drip, [0.004, 0.004, 0.002, 0.002, 0.0015, 0.0015, 0.0015, 0.0027, 0.001], paint, 6)
        b.tube([[0, 0, 0.84 * h], [0, 0, 0.87 * h]], r * 0.914, paint, 34 - 6 * level)
    b.grid(p, tint, np.stack(np.meshgrid(angle.ravel() * r, np.linspace(0, 2.1 * h, len(shape))), -1))
    obj = b.make(name, mat)
    obj.location = at
    if bowl:
        # The top cap already belongs to the bowl. Only its paint is wet.
        mesh = obj.data
        mesh.materials.append(liquid)
        for face in mesh.polygons:
            if all(abs(mesh.vertices[i].co.z - 0.87 * h) < 1e-6 for i in face.vertices):
                face.material_index = 1
                face.use_smooth = False


def build(level, wood, straw):
    from release import REFLECTION

    clay = material("fired clay", rough=0.94)
    clay.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = REFLECTION["fired clay"] / 2
    room(level, wood, straw, clay)
    dark = material("charcoal and stone", rough=0.89)
    liquid = material("wet paint", rough=0.265)
    white = [0.84, 0.74, 0.585]
    pot(clay, level, "white_bowl", (66.41, 116.93, 0.15), 0.122, 0.131, [0.31, 0.125, 0.057], white, liquid)
    pot(
        clay,
        level,
        "charcoal_bowl",
        (66.46, 116.62, 0.15),
        0.113,
        0.117,
        [0.064, 0.036, 0.019],
        [0.016, 0.013, 0.009],
        liquid,
    )
    b = Batch()
    b.tube([[0, 0.18, 0.053], [0, 0, 0], [0.013, -0.071, -0.026]], [0.012, 0.009, 0.012], [0.82, 0.59, 0.32], 10)
    for i in range(19):
        a = unit(i * 2.4)
        b.tube([[0.012, -0.065, -0.023], np.array([0.012, -0.096, -0.035]) + a * 0.014], 0.004, white, 4)
    b.make("brush", wood).location = (66.41, 116.965, 0.285)
    pot(clay, level, "water_jar", (65.61, 108.16, 0.003), 0.303, 0.69, [0.315, 0.145, 0.067])
    pot(clay, level, "small_jar", (65.04, 108.12, 0.003), 0.247, 0.54, [0.474, 0.248, 0.126])
    root = np.array([66.74, 109.32, 0])
    pot(clay, level, "cooking_pot", root + UP * 0.192, 0.243, 0.318, [0.295, 0.137, 0.073])
    for i in range(3):
        b = Batch()
        a = unit(2 * np.pi * i / 3 + 0.12)
        b.tube(
            [UP * z for z in [-0.01, 0.041, 0.159, 0.225, 0.263]],
            [0.119, 0.151, 0.131, 0.115, 0.071],
            [0.069, 0.058, 0.05],
            14 + i - level * 2,
            rough=0.109,
        )
        b.make(f"hearth_{i + 1}", dark).location = root + 0.275 * a
    b = Batch()
    rng = np.random.default_rng(45)
    for i in range(38):
        a = unit(2.4 * i)
        p = a * rng.uniform(0.02, 0.235) + UP * rng.uniform(0.014, 0.078)
        b.tube(
            [p, p + a * rng.uniform(0.055, 0.215)],
            rng.uniform(0.011, 0.033),
            [0.128, 0.09, 0.061] if i % 4 else [0.38, 0.36, 0.33],
            5,
        )
    b.make("fire", dark).location = root
    b = Batch()
    for i in range(18):
        p = [66.32 + 0.135 * (i % 4), 108.12, 0.056 + 0.1 * (i // 4)]
        b.tube([p, p + rng.uniform(-0.05, 0.05, 3) + [0, 0.52, 0.02]], 0.061, 0.83, 7, rough=0.112)
    b.make("kindling", wood)
    b = Batch()
    # Woven rushes bound along two edges.
    for i in range([164, 100, 64, 36][level]):
        t = i / [164, 100, 64, 36][level]
        p = np.array([1.52 * t, 0, 0.009 + 0.003 * np.sin(i)])
        b.tube(
            [p, p + [0.002, 0.44, 0.001], p + [0.016, 0.86, 0.003]],
            0.84 / [164, 100, 64, 36][level],
            [0.62, 0.374, 0.157] if i % 9 else [0.22, 0.11, 0.053],
            5,
        )
    for y in [0.025, 0.835]:
        b.tube([[0, y, 0.02], [1.52, y, 0.02]], 0.013, [0.236, 0.123, 0.06], 7)
    b.make("mat", straw).location = (63.61, 109.15, 0.003)


def room(level, wood, straw, clay):
    from belongings import stool
    from place.palm import basket

    simple = min(3, level + 2)
    stool(wood, "room_stool", ROOM["room_stool"], 0.34, simple, 28)
    pot(clay, simple, "room_water_pot", ROOM["room_water_pot"], 0.287, 0.66, [0.53, 0.29, 0.17])
    pot(clay, simple, "room_small_pot", ROOM["room_small_pot"], 0.191, 0.47, [0.213, 0.126, 0.088])
    b = Batch(weld=True)
    basket(b, np.zeros(3), 0.23, 0.31, simple, np.random.default_rng(374))
    b.c = np.array(b.c) * [0.41, 0.39, 0.32]
    b.make("room_basket", straw).location = ROOM["room_basket"]

    # A rolled mat against the wall. Show the spiral at each end.
    b = Batch()
    a = np.linspace(0, 4.9 * np.pi, 56 - level * 9)
    radius = np.linspace(0.052, 0.154, len(a))
    face = np.column_stack((radius * np.cos(a), a * 0, 0.155 + radius * np.sin(a)))
    mat = np.stack((face - [0, 0.476, 0], face + [0, 0.476, 0]))
    b.grid(mat, [0.54, 0.39, 0.22], np.stack(np.meshgrid(a * 0.106, [0, 1]), -1))
    for side in (-0.31, 0.31):
        a = np.linspace(0, 2 * np.pi, 24 - 3 * level)
        b.tube(
            np.column_stack((0.154 * np.cos(a), side + 0 * a, 0.155 + 0.154 * np.sin(a))),
            0.012,
            [0.145, 0.073, 0.03],
            4,
        )
    b.make("sleeping_mat", straw).location = ROOM["sleeping_mat"]

    b = Batch()
    for y in (-0.68, -0.28, 0.28, 0.68):
        b.tube([[0.065, y, -0.028], [-0.22, y, 0.01]], [0.035, 0.026], [0.55, 0.41, 0.26], 6)
    b.make("room_pegs", wood).location = ROOM["room_pegs"]
    # The hem hangs below the two middle pegs. Keep the hanging point as pivot.
    u, t = np.meshgrid(np.linspace(-1, 1, 32 - 5 * level), [0, 0.07, 0.17, 0.38, 0.7, 0.84, 0.868, 0.9, 0.937, 0.96, 1])
    y = (0.36 + 0.075 * t) * u
    z = 0.014 - 0.97 * t - 0.13 * np.cos(2.15 * u) * (1 - t) + 0.022 * np.sin(8 * u) * t
    x = 0.048 * np.sin(14 * u + 0.9 * t) - 0.044 * t - 0.015
    rows = np.stack([x, y, z], axis=-1)
    tint = np.broadcast_to([0.044, 0.079, 0.19], rows.shape).copy()
    tint[[1, 5, 6, 8]] = [0.67, 0.49, 0.27]
    tint[7] = [0.22, 0.068, 0.03]
    b = Batch()
    b.grid(rows, tint, np.stack([0.25 + 0.24 * u, t], axis=-1))
    b.make("room_wrapper", straw).location = ROOM["room_wrapper"]
