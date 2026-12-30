"""The tree straddling the approach, with a distant fringe beyond the roofs."""

import numpy as np
from place import plants
from place.geometry import Batch, unit
from place.materials import BARK, material


def build(out, level):
    b, g = Batch(), Batch()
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
    for i in range(38):
        x, y = (
            (rng.uniform(62.4, 89), rng.uniform(126, 129.8)) if i < 16 else (rng.uniform(81, 89), rng.uniform(104, 128))
        )
        p = np.array([x, y, -0.06])
        end = p + [0.13, -0.29, rng.uniform(2.4, 7.2)]
        b.tube([p, (p + end) / 2 + [0.26, 0.14, 0.2], end], [0.295, 0.194, 0.089], [0.56, 0.51, 0.394], 7, rough=0.07)
        plants.crown(
            b,
            g,
            end,
            rng.uniform(2.8, 4.3),
            np.random.default_rng(321 + i),
            min(level + 1, 3),
            forest=True,
            twigs=False,
            spread=1.08,
        )
    for i in range(92):
        if i < 36:
            x, y = rng.uniform(62.4, 65), rng.uniform(121.11, 124.5)
        else:
            x, y = rng.uniform(83, 89), rng.uniform(104, 129)
        plants.rosette(g, np.array([x, y, max(0, (63.5 - x) * 0.24) - 0.018]), rng.uniform(0.41, 1.46), i + 510, level)
    for i in range(28):
        p = np.array([rng.uniform(83, 89), rng.uniform(104, 128), 0.34])
        plants.crown(
            b, g, p, 1.82, np.random.default_rng(111 + i), min(3, level + 2), spread=1.25, forest=True, twigs=False
        )
    bark = material("home bark", out, BARK, smooth_bark=True)
    b.make("shade_tree", bark)
    leaves = g.make("canopy", plants.foliage(out))
    plants.wind(leaves)
    leaves["wind"] = "bend_phase"
    grove = plants.Grove(out, level, bark=bark)
    for i, (x, y, scale) in enumerate([(76.6, 123, 1.03), (80.1, 116, 0.85), (79, 106, 0.98)]):
        grove.put(plants.palm, f"palm_{i}", np.array([x, y, 0]), 41 + i, scale, i * 2.1, distance=1)
