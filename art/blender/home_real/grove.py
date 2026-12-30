"""The tree straddling the approach, with a distant fringe beyond the roofs."""

import bpy
import garden
import numpy as np
from place import plants
from place.geometry import Batch, unit
from place.materials import BARK, material
from woodland import cards
from woodland.views import BUSH, FAR, SAPLING


def build(out, level, ground):
    b, g = Batch(), garden.Leaves()
    rng = np.random.default_rng(731)
    base = np.array([63.25, 121.82, 0.02])
    stem = base + [
        [0, 0, -0.22],
        [0, 0, 0.19],
        [0.12, -0.08, 0.84],
        [0.19, 0.09, 1.45],
        [0.32, 0.01, 2.54],
        [0.08, -0.31, 3.46],
        [-0.18, -0.37, 5.38],
    ]
    b.tube(stem, [1.09, 0.89, 0.67, 0.58, 0.534, 0.48, 0.36], [0.61, 0.59, 0.46], 28 - 5 * level, 0.58, rough=0.095)
    for i in range(9):
        a = unit(i * 2.399)
        b.tube(
            [
                base + [0, 0, 1.19],
                base + a * 0.65 + [0, 0, 0.33],
                base + a * 1.57 + [0, 0, 0.06],
                base + a * 2.05 - [0, 0, 0.1],
            ],
            [0.33, 0.286, 0.153, 0.065],
            [0.39, 0.36, 0.27],
            12 - level * 2,
            rough=0.12,
        )
    for i in range(7):
        a = unit(2.4 * i + 2.8)
        start = stem[4] + [0, 0, i * 0.19]
        elbow = start + 1.9 * a + [0, 0, 1.48]
        end = elbow + 2.47 * a + [0.2, -0.1, 1.13 + 0.43 * (i % 3)]
        b.tube(
            [start, elbow + [0.1, 0.17, -0.29], elbow + 0.65 * a, end],
            [0.325, 0.228, 0.18, 0.063],
            [0.59, 0.57, 0.485],
            16 - 3 * level,
            0.67,
            rough=0.084,
        )
        plants.crown(b, g, end, 2.15, np.random.default_rng(557 + i), level, spread=1.14)
    # Match the distant bank's profiles and leave the path behind Home open.
    screen = Batch()
    for i in range(105):
        x, y = (
            (rng.uniform(62.4, 98), rng.uniform(129, 139)) if i < 43 else (rng.uniform(89.4, 101), rng.uniform(97, 134))
        )
        p = np.array([x, y, -0.52])
        height = rng.uniform(5.2, 13.9)
        b.tube(
            [p, p + [0.17, 0, 2.1], p + [0.11, 0.34, height * 0.62]],
            [0.32, 0.222, 0.133],
            [0.49, 0.42, 0.33],
            6,
            caps=False,
        )
        for shape, size in ((FAR, (height + 1.67) / 5.25), (SAPLING, rng.uniform(0.68, 1.55)), (BUSH, 1.13)):
            cards.plant(screen, shape, p, rng.uniform(-0.4, 0.4), i, size, [0.62, 0.83, 0.51], eye=(68, 115, 1))
    # Root low vegetation in the rising bank, well east of the path.
    bank = np.random.default_rng(219)
    for i in range(54):
        x, y = bank.uniform(80.1, 83.98), bank.uniform(104.6, 117.7)
        rise = (x - 78) / 6 * np.interp(y, [104, 130], [2.02984, 0.32509])
        if 107.6 < y < 109.4 and x > 82:
            continue
        root = np.array([x, y, rise - 0.085])
        cards.plant(
            screen,
            BUSH,
            root,
            bank.uniform(-0.6, 0.6),
            i,
            bank.uniform(0.56, 1.28),
            [0.58, 0.74, 0.49],
            eye=(68, 115, 1),
        )
        if i % 3 == 0:
            plants.rosette(g, root, bank.uniform(0.55, 1.16), 747 + i, level)

    for i in range(92):
        if i < 36:
            x, y = rng.uniform(62.4, 65), rng.uniform(121.11, 124.5)
        else:
            x, y = rng.uniform(82.4, 83.9), rng.uniform(117.9, 129)
        size = rng.uniform(0.41, 1.46)
        if i < 36:
            if np.hypot(x - garden.EYE[0], y - garden.EYE[1]) < 0.69 + 1.35 * size:
                continue
            plants.rosette(g, ground(x, y) - [0, 0, 0.018], size, i + 510, level)
        else:
            plants.rosette(g, ground(x, y) - [0, 0, 0.018], size, i + 510, min(3, level + 2))
    garden.build(b, g, screen, ground, level)
    screen.make("forest", cards.material(out))
    bark = material("home bark", out, BARK, smooth_bark=True)
    b.make("shade_tree", bark)
    leaves = g.make("canopy", plants.foliage(out))
    plants.wind(leaves)
    leaves["wind"] = "bend_phase"
    grove = plants.Grove(out, level, bark=bark)
    for i, (x, y, scale) in enumerate([(77.6, 127, 0.94), (88.6, 116, 0.86), (88, 109, 0.91)]):
        grove.put(plants.palm, f"palm_{i}", np.array([x, y, 0]), 41 + i, scale, i * 2.1, distance=2)

    # Keep the three fruit pivots. The trunks and fronds can share the
    # existing bark and leaf draws, including the wind UVs.
    bpy.context.view_layer.update()
    for target, part in (("shade_tree", "stem"), ("canopy", "leaves")):
        obj = bpy.data.objects[target]
        group = [obj, *(bpy.data.objects[f"palm_{i}_{part}"] for i in range(3))]
        with bpy.context.temp_override(active_object=obj, selected_editable_objects=group):
            bpy.ops.object.join()
