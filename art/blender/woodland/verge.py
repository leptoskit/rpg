"""Low, hand-sized leaves and windrows along the unswept side of the path."""

import math

import numpy as np
from place.geometry import Batch, unit
from place.materials import material
from place.plants import BLADE, UP, fan, wind

from . import broadleaf


def build(out, level, grove, ground):
    leaves, wood, litter, sprays = Batch(), Batch(), Batch(), Batch()
    layout = np.random.default_rng(514)
    greens = ([0.89, 1, 0.67], [0.76, 0.88, 0.79], [1, 0.87, 0.42])
    for i in range(87):
        x = layout.uniform(-19, -4)
        gap = -12.3 < x < -11.14 or -9.35 < x < -8.02
        y = 8.25 + 1.63 * math.sin(x * 1.47) + layout.uniform(-0.24, 4.62) + (4.4 if gap else 0)
        foot = np.array([x, y, float(ground(x, y)) - 0.052])
        size = layout.choice([0.31, 0.46, 0.64]) * layout.uniform(0.81, 1.25)
        if i % 3 == 0:
            size *= 1.19
            foot[1] += 2.1
        rng = np.random.default_rng([54, i])
        tint = np.array(greens[i % 3])
        for j in range([12, 8, 6, 4][level]):
            angle = j * 2.4 + 1.47 * i
            length = size * rng.uniform(0.65, 1.13)
            spread = rng.uniform(0.38, 1.12)
            colour = tint * rng.uniform(0.68, 1.0)
            if j % 9 == 0:
                colour = [1, 0.39, 0.19]
                spread = 0.12
            broadleaf.blade(leaves, foot, angle, length, spread, rng.uniform(-0.93, 0.92), colour, [8, 4, 3, 2][level])
    for i in range(45):
        # Where the brush ends, long blades reach up past the dead leaves.
        x = layout.uniform(-19, -6)
        y = layout.uniform(11, 16.5) + math.sin(x * 1.55) * 1.74
        if -12.6 < x < -11.8 or -9.6 < x < -8.4:
            continue
        size = layout.uniform(0.37, 0.89)
        start = np.array([x, y, -0.054])
        rng = np.random.default_rng([168, i])
        for k in range([9, 6, 5, 3][level]):
            broadleaf.blade(
                leaves,
                start,
                2.4 * k + i,
                size * rng.uniform(0.68, 1.18),
                rng.uniform(0.45, 1.42),
                rng.uniform(-0.97, 0.93),
                greens[k % 3],
                [5, 3, 3, 2][level],
            )
    for i, (x, y, h) in enumerate([(-15.7, 10.5, 7.8), (-8.24, 13.8, 9.1), (-11.93, 11.4, 10.05), (-20, 17.4, 8.7)]):
        foot = np.array([x, y, -0.11])
        axis = unit(i * 2.4)
        t = np.linspace(0, 1, 11)
        path = foot + np.outer(t * h, UP) + np.outer(t * t * 1.46 + 0.17 * np.sin(7 * t), axis)
        wood.tube(
            path, 0.18 * (1.43 - t) + 0.14 * np.exp(-t * 24), [0.123, 0.132, 0.091], 7 - level, caps=False, rough=0.08
        )
        # Exposed roots run out into the litter. One dry limb, two climbers.
        for j in range(6):
            angle = i * 1.5 + j * 2.4
            base = foot + UP * 0.42
            run = base + np.outer(t * 1.65, unit(angle)) + np.outer(0.103 * np.sin(t * 7), unit(angle + 1.57))
            run[:, 2] -= 0.48 * t**0.39
            wood.tube(run, 0.123 * (1.02 - t), [0.31, 0.27, 0.2], 5, caps=False, rough=0.13)
        for j in range(2):
            strand = (
                path
                + np.outer(0.26 * np.sin(t * 12 + i + j), axis)
                + np.outer(0.21 * np.cos(t * 8 + j), unit(i * 2.4 + 1.57))
            )
            wood.tube(strand, 0.015, [0.36, 0.4, 0.17], 3, caps=False)
        for j in range(6):
            if i == 1 and j in (3, 5):
                continue
            a = 2.4 * j + i
            start = path[5 + j]
            arc = (
                start
                + np.outer(t, unit(a) * 1.54 + UP * (1.13 + 0.78 * math.sin(a)))
                + np.outer(0.31 * np.sin(t * 4), unit(a + 0.96))
            )
            wood.tube(arc, 0.057 * (1.03 - t), [0.3, 0.29, 0.23], 4, caps=False)
            # Forks near the path carry individual leaves.
            rng = np.random.default_rng([54, i, j])
            for k in range([7, 4, 3, 2][level]):
                origin = arc[10 - k % 6]
                hand = unit(2.4 * k + a)
                end = origin + 0.42 * hand + UP * rng.uniform(-0.22, 0.27)
                wood.tube([origin, end], [0.009, 0.002], [0.38, 0.31, 0.21], 3, caps=False)
                for m in range([8, 6, 4, 2][level]):
                    fan(
                        sprays,
                        end,
                        2.4 * m + a,
                        0.353 + 0.06 * math.sin(m + k),
                        math.cos(2.4 * m + k),
                        [0.241, 0.365, 0.094],
                    )
                for b in range([9, 5, 4, 3][level]):
                    broadleaf.blade(
                        leaves,
                        origin + (end - origin) * (0.4 + b * 0.072),
                        2.4 * b + a + k,
                        rng.uniform(0.14, 0.216),
                        rng.uniform(-0.53, 0.37),
                        rng.uniform(-0.7, 0.93),
                        greens[k % 3],
                        3,
                    )
    thickets(level, leaves, wood, sprays)
    overhead(level, sprays, wood, ground)
    # Upper boughs of the trees by the track. Each side shoot carries
    # several small sprays, with open sky between adjoining limbs.
    for i, (x, y) in enumerate([(-10.16, 10.2), (-2.3, 8.8), (1.23, 11.91), (4.8, 9.7), (7.2, 12)]):
        base = np.array([x, y, -0.11])
        fork = base + UP * 6.1 + unit(i * 2.4) * 0.81
        head = fork + UP * 5.87 + unit(i * 2.4 + 1.3) * 1.72
        wood.tube([base, fork, head], [0.232, 0.141, 0.037], [0.105, 0.089, 0.071], 5, caps=False)
        for j in range(9 if level < 3 else 6):
            a = 2.4 * j + i
            start = fork + (head - fork) * (j / 9)
            mid = start + unit(a) * 1.37 + UP * 0.54
            end = mid + unit(a + 0.29) * 1.1 + UP * 0.53
            wood.tube([start, mid, end], [0.063, 0.027, 0.003], [0.11, 0.12, 0.081], 3, caps=False)
            for k in range([12, 8, 6, 3][level]):
                p = end + (mid - end) * (k * 0.13)
                fan(
                    sprays,
                    p,
                    a + k * 2.4,
                    0.72 + 0.113 * math.cos(k * 0.81 + i),
                    0.81 * math.sin(k * 2.4 + j),
                    [0.17, 0.24, 0.073],
                )
    colors = [[0.21, 0.092, 0.035], [0.39, 0.18, 0.059], [0.119, 0.081, 0.026], [0.54, 0.29, 0.11]]
    for i in range([1650, 437, 330, 180][level]):
        x = layout.uniform(-19, -4)
        y = 8.26 + 1.63 * math.sin(x * 1.47) + layout.normal(0.44, 0.81)
        p = np.array([x, y, float(ground(x, y)) + 0.007 if -12 < x and y < 8 else -0.03])
        a = layout.uniform(0, math.tau)
        length = layout.uniform(0.094, 0.29)
        axis = unit(a) * length
        half = unit(a + math.pi / 2) * length * 0.19
        mid = p + axis * 0.53 + UP * length * 0.071
        litter.grid([[p, p + 0.09 * half], [mid - half, mid + half], [p + axis, p + axis + 0.08 * half]], colors[i % 4])
    litter.make("fallen_leaves", material("forest litter", rough=0.84))
    wood.make("verge_wood", grove.bark)
    wind(leaves.make("verge_plants", broadleaf.material(out)))
    wind(sprays.make("verge_sprays", grove.green))


def thickets(level, leaves, wood, sprays):
    # A few open-grown crowns between the Shed and the dense forest.
    # Each lateral has its own sprays of glossy leaves. The lower forks
    # lean into the clearing, the upper ones reach above the roof.
    sites = [
        (-14.2, 14, 3.2),
        (-10.5, 15, 2.2),
        (-7.7, 12.3, 3.1),
        (-5.04, 14, 2.5),
        (-2, 11.57, 3.7),
        (0.97, 13.7, 3.3),
        (4.2, 12.5, 3.7),
        (6.5, 14, 3.18),
        (-9.19, -7.8, 4.42),
        (-8.48, 2.21, 6.24),
    ]
    for i, (x, y, h) in enumerate(sites):
        origin = np.array([x, y, -0.11])
        fork = origin + UP * h * 0.24 + unit(i) * 0.14
        apex = origin + UP * h + unit(2.4 * i) * 0.62
        wood.tube([origin, fork, apex], np.array([0.031, 0.018, 0.005]) * h, [0.114, 0.118, 0.089], 5, caps=False)
        for j in range(10 if level < 2 else 6):
            rng = np.random.default_rng([739, i, j])
            a = i + j * 2.4
            p = fork + (apex - fork) * (j / 10)
            d = unit(a)
            end = p + d * rng.uniform(0.53, 1.48) + UP * rng.uniform(-0.07, 0.42)
            bend = p * 0.45 + end * 0.55 + unit(a + 1.61) * 0.25 - UP * 0.23
            wood.tube([p, bend, end], [0.029, 0.014, 0.006], [0.135, 0.129, 0.084], 3, caps=False)
            for k in range([7, 4, 3, 2][level]):
                rng = np.random.default_rng([739, i, j, k])
                base = bend + (end - bend) * (1 - k * 0.15)
                direction = a + 2.4 * k
                tip = base + 0.26 * unit(direction) + UP * rng.uniform(-0.22, 0.4)
                for m in range(5 if level < 2 else 3):
                    fan(
                        sprays,
                        tip,
                        direction + m * 2.4,
                        0.375 + 0.09 * math.cos(m + j),
                        math.sin(m * 2.4 + k),
                        [0.197, 0.313, 0.075] if j % 3 else [0.353, 0.433, 0.132],
                    )
                half = unit(direction + 1.57) * 0.012
                wood.grid([[base - half, base + half], [tip - 0.26 * half, tip + 0.26 * half]], [0.13, 0.121, 0.061])
                for b in range([9, 6, 5, 4][level]):
                    length = rng.uniform(0.195, 0.28)
                    # Individual leaf tips in the sun. Old leaves turn ochre.
                    tint = ([0.74, 0.91, 0.42], [0.4, 0.57, 0.36], [0.86, 0.78, 0.22], [0.39, 0.66, 0.35])[
                        (i + j + k) % 4
                    ]
                    if level == 0:
                        broadleaf.blade(
                            leaves,
                            tip,
                            direction + b * 2.4,
                            length,
                            rng.uniform(-0.7, 0.54),
                            rng.uniform(-1, 1),
                            tint,
                            3 if length < 0.245 else 4,
                        )
                    else:
                        broadleaf.spear(
                            leaves, tip, direction + b * 2.4, length, rng.uniform(-0.7, 0.54), rng.uniform(-1, 1), tint
                        )


def overhead(level, sprays, wood, ground):
    # Low branches of the two trees leaning over the south approach.
    # The leaves grow in whorls along drooping twigs and light from both sides.
    for i, (x, y, sign) in enumerate([(-12.24, -23.55, 1), (4.93, -18.35, -1)]):
        root = np.array([x, y, ground(x, y) - 0.13])
        turn = 0 if sign > 0 else math.pi
        fork = root + UP * (4.91 + 0.31 * i) + unit(turn + 0.36) * 0.86
        high = fork + UP * 3.8 + unit(turn + 0.93) * 1.24
        wood.tube([root, fork, high], [0.22, 0.147, 0.051], [0.31, 0.243, 0.16], 6, caps=False)
        for j in range(4):
            rng = np.random.default_rng([310, i, j])
            axis = turn + 0.83 - 0.41 * j
            side = unit(axis + 1.57)
            base = fork + (high - fork) * (0.09 * j + 0.06)
            tip = base + unit(axis) * rng.uniform(3.58, 5.09) + UP * (0.16 - 0.24 * j)
            t = np.linspace(0, 1, 9)
            branch = base + np.outer(t, tip - base) + np.outer(np.sin(t * 5), side * 0.12 + UP * 0.37)
            wood.tube(branch, 0.079 * (1.06 - t), [0.195, 0.182, 0.126], 4, caps=False)
            for k in range([13, 10, 6, 3][level]):
                rng = np.random.default_rng([921, i, j, k])
                a = axis + (-1) ** k * (1.3 + 0.48 * math.cos(j * 5 + k))
                start = branch[8 - k % 7]
                end = start + unit(a) * rng.uniform(0.65, 1.51) - UP * rng.uniform(0.48, 1.11)
                crook = (start + end) / 2 + UP * 0.14 + side * 0.08 * math.sin(k)
                wood.tube([start, crook, end], [0.028, 0.016, 0.003], [0.29, 0.27, 0.16], 3, caps=False)
                # A spray opens at the tip and in one or two axils. Keep
                # short clear runs between pairs, even on the dense level.
                for r in range([6, 4, 3, 2][level]):
                    rng = np.random.default_rng([581, i, j, k, r])
                    split = (1, 0.92, 0.39, 0.33, 0.76, 0.71)[r]
                    origin = crook + (end - crook) * (split + rng.uniform(-0.07, 0.07))
                    origin += side * rng.uniform(-0.052, 0.052)
                    tint = ([0.93, 0.98, 0.36], [0.77, 0.93, 0.21], [0.5, 0.67, 0.27], [0.98, 0.84, 0.32])[
                        (i + j + r + k) % 4
                    ]
                    for b in range([8, 5, 4, 3][level]):
                        fan(
                            sprays,
                            origin,
                            a + b * 2.4 + r + rng.uniform(-0.36, 0.36),
                            rng.uniform(0.095, 0.189),
                            rng.uniform(-1.4, 0.86),
                            tint,
                            BLADE,
                        )
