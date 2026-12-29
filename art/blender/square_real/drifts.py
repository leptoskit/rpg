"""Curled leaves caught by the buttresses, path edges and step."""

import numpy as np
import plan
from place import materials
from place.geometry import Batch
from place.litter import blade, drift

# Each run follows a shallow hollow. Distance along the run, then crossfall.
RUNS = {
    "litter_root": (
        (-3.14, -24.19),
        [
            (441, 0.29, [(-5.74, -28.85), (-5.3, -27.08), (-4.39, -26.8), (-4.15, -25.6), (-3.1, -25.44)]),
            (347, 0.26, [(-4.68, -25.1), (-3.04, -24.35), (-3.17, -23.56)]),
            (426, 0.22, [(-4.11, -24.31), (-4.4, -23.17), (-3.75, -22.27), (-3.82, -20.85)]),
            (248, 0.135, [(-4.24, -26.31), (-4.28, -25.52), (-4.28, -25.09), (-3.45, -24.92)]),
            (158, 0.14, [(-2.78, -27.61), (-2.18, -28.53), (-1.43, -28.91)]),
        ],
    ),
    "litter_west": (
        (-10.42, -24.1),
        [
            (510, 0.33, [(-10.84, -27.18), (-10.23, -24.56), (-10.16, -23.25), (-9.48, -21.34)]),
            (190, 0.22, [(-10.22, -21.4), (-9.56, -19.55), (-9.68, -18.73)]),
        ],
    ),
    "litter_open": (
        (-5, -18),
        [
            (95, 0.72, [(-4.78, -21.9), (-3.35, -19.1), (-2.77, -16.95), (-1.15, -14.41)]),
            (35, 0.88, [(-9.24, -23.8), (-8.15, -20.14), (-7.71, -18.3)]),
        ],
    ),
    "litter_step": (
        (0.13, plan.SOUTH - 0.30),
        [
            (251, 0.12, [(-4.42, -3.74), (-4.05, -3.78), (3.82, -3.75), (4.68, -3.32)]),
        ],
    ),
}


def build(level, land, bark):
    def pocket(x, y):
        z = land(x, y)
        # Let the edges of a curled leaf rest on a low root lip. A steep
        # wall catches the leaf at its foot, never half way up the trunk.
        hit = bark.ray_cast((x, y, z + 0.052), (0, 0, -1), 0.052)[0]
        return hit.z if hit is not None else z

    material = materials.material("dry litter", rough=0.79)
    for group, (name, (origin, runs)) in enumerate(RUNS.items()):
        b = Batch()
        for run, (count, spread, path) in enumerate(runs):
            seed = [77, group, run]
            points = drift(seed, count, spread, path)
            rng = np.random.default_rng([*seed, 1])
            for xy in points[: round(count * [1, 0.66, 0.48, 0.21][level])]:
                blade(b, rng, level, xy, pocket if bark is not None and name == "litter_root" else land)
        b.make(name, material, [*origin, float(plan.ground(*origin))])
