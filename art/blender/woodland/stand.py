"""Tree rows at the Square. One stream sets the stand, another fills each crown."""

import math

import numpy as np
from place.geometry import Batch, unit
from place.plants import UP, wind

from . import cards, texels
from .views import BUSH, FAR, NEAR, SAPLING


def rise(x, y):
    # A low bank behind the brush. Leave the road between the houses level.
    road = np.clip((abs(x - 0.56 * (y + 10)) - 9) / 9, 0, 1)
    bank = np.clip((np.hypot(x, y + 12) - 29) / 49, 0, 1)
    return (
        0.24
        * bank**1.35
        * (6.2 + 1.53 * np.sin(x * 0.24) + 1.83 * np.sin(y * 0.12))
        * np.maximum(road, np.clip((y - 51) / 21, 0, 1))
    )


def rows(grade):
    layout = np.random.default_rng(4411)
    for row, (distance, count) in enumerate(((47, 52), (66, 63), (99, 102))):
        for i in range(count):
            angle = math.tau * (i + layout.uniform(-0.32, 0.32)) / count
            # Leave room for both compounds and the road between them.
            road = 0.48 < angle < 1.51
            radius = distance + layout.uniform(-3, 5)
            if road:
                radius = max(radius, 83 + row * 9 + layout.uniform(-4, 6))
            # The old trail re-enters the forest between two stands.
            if row == 0 and 1.77 < angle < 2.17:
                radius += 30
            foot = radius * unit(angle) - [0, 12, 0]
            foot[2] = float(grade(*foot[:2]) + rise(*foot[:2])) - 0.27
            height = layout.uniform(0.62, 1.36) * (10, 14.7, 19.3)[row]
            yield row, i, foot, angle, height


def build(out, level, bark, grade):
    leaves, stems = Batch(), Batch()

    def grow(p, tree, tilt, size, rng, pigment=None):
        scale = size * rng.uniform(0.83, 1.13)
        # Keep even the outer corner below one pixel at the closest
        # walking-camera position. The exported triangles are tested too.
        x, south, north = texels.REACH
        distance = math.hypot(max(0, abs(p[0]) - x), max(0, -p[1] - south, p[1] - north))
        if tree == BUSH and distance < scale * 35:
            tree = SAPLING
        if tree == SAPLING and distance < scale * 23:
            tree = NEAR
        scale = min(scale, distance / (tree.pitch * 4300 + tree.height * 1.28))
        direction = tilt / np.linalg.norm(tilt)
        tint = rng.uniform(0.66, 0.99) * np.array([0.88, 0.96, 0.72])
        if pigment is not None:
            tint *= pigment
        cards.plant(leaves, tree, p, rng.uniform(-1, 1), int(rng.integers(8)), scale, tint, direction)

    for row, i, foot, angle, height in rows(grade):
        rng = np.random.default_rng([841, row, i])
        side = unit(angle + math.pi / 2)
        lean = unit(rng.uniform(0, math.tau))
        knee = foot + UP * height * 0.22 + lean * 0.36
        top = foot + UP * height + lean * rng.uniform(0.67, 2.65)
        radius = height * rng.uniform(0.012, 0.023)
        stems.tube(
            [foot, knee, top],
            [radius * 1.3, radius * 0.72, radius * 0.14],
            [0.32, 0.33, 0.28],
            4 if level < 2 else 3,
            rough=0.08,
            caps=False,
        )
        crown, brush = ((NEAR, NEAR), (SAPLING, BUSH), (FAR, FAR))[row]

        grow(top, crown, UP, 1.06, rng)
        for k in range(7 if level < 3 else 5):
            a = k * 2.4 + angle
            start = knee + (top - knee) * (k / 9)
            d = unit(a)
            end = start + d * rng.uniform(0.15, 0.29) * height + UP * rng.uniform(-0.41, 1.3)
            middle = (start + end) / 2 + unit(a + 1.17) * 0.39 + UP * 0.17
            if level == 0 and not row:
                stems.tube([start, middle, end], [0.087, 0.044, 0.012], [0.34, 0.31, 0.25], 3, caps=False)
            else:
                half = side * 0.058
                stems.grid([[start - half, start + half], [end - 0.29 * half, end + 0.29 * half]], [0.36, 0.33, 0.24])
            grow(end, crown, UP * 0.84 + d * 0.66, 1.05, rng)
            grow(middle, crown, UP + 0.72 * unit(a + 1.51), 1.32, rng)
            grow(end, crown, UP + 0.84 * unit(a - 1.41), 1.34, rng)
            if row < 2:
                grow(start, brush, unit(a + 0.71) + 0.54 * UP, 1.45, rng)
                grow(middle, brush, unit(a - 0.91) + 0.88 * UP, 1.32, rng)
        under = np.random.default_rng([358, row, i])
        for j in range((12, 8, 9)[row] if level < 3 else 5):
            p = foot + side * under.normal(0, 2.21) + unit(angle) * under.uniform(-2, 2)
            p[2] = grade(*p[:2]) + rise(*p[:2]) - 0.29
            grow(p, brush, UP + unit(j * 2.4) * under.uniform(0.05, 0.74), under.uniform(0.77, 1.52), under)
            if j % 2 == 0 and row == 2:
                grow(p, FAR, UP + unit(j * 1.38) * 0.26, 1.11, under)
    # Clumps on the inner bank leave two deep views of the old trail.
    # Tilt the sprays out from real branch ends so the high sun can
    # reach some leaves even where most of the crown is in deep shade.
    sites = [
        (-26, 18),
        (-21, 21),
        (-19, 23),
        (-13, 27),
        (-11, 22),
        (-9, 26),
        (-7, 23),
        (-6, 25),
        (-4, 23),
        (-2, 26),
        (-0.2, 27),
        (2, 24),
        (4, 26),
        (5, 23),
        (8, 24),
        (10, 23),
    ]
    for i, (x, y) in enumerate(sites):
        rng = np.random.default_rng([1112, i])
        h = rng.uniform(9.4, 15.1)
        foot = np.array([float(x), float(y), grade(x, y) + rise(x, y) - 0.16])
        mid = foot + unit(2.4 * i) * 0.72 + UP * h * 0.14
        apex = foot + unit(i) * 1.15 + UP * h
        stems.tube([foot, mid, apex], [0.21, 0.137, 0.042], [0.124, 0.106, 0.086], 5, caps=False)
        for j in range(14 if level < 3 else 9):
            rng = np.random.default_rng([1112, i, j])
            angle = i + j * 2.4
            d = unit(angle)
            base = mid + (apex - mid) * (j / 15)
            tip = base + d * rng.uniform(1.1, 3.04) + UP * rng.uniform(0.25, 2.47)
            fork = (base + tip) / 2 - UP * 0.21 + unit(angle + 1.45) * 0.31
            stems.tube([base, fork, tip], [0.09, 0.052, 0.012], [0.155, 0.141, 0.102], 3, caps=False)
            # At the edge the low forks grow out towards the clearing.
            # Keep just one spray at each joint above them to admit sun.
            open_edge = -12 < x < 1 and j >= 2
            sprays = (4 if open_edge else 8) if level < 3 else (3 if open_edge else 5)
            for k in range(sprays):
                tilt = unit(k * 2.4 + j) + UP * rng.uniform(-0.47, 1.31)
                p = fork + (tip - fork) * ((k % 4) / 3)
                pigment = ([0.38, 0.48, 0.26], [0.97, 0.94, 0.35], [0.39, 0.58, 0.39], [0.22, 0.34, 0.24])[
                    int(rng.integers(4))
                ]
                grow(p, NEAR, tilt, 1.08, rng, pigment)
        for j in range(23 if level < 3 else 11):
            rng = np.random.default_rng([9217, i, j])
            p = foot + unit(j * 2.4 + i) * rng.uniform(0.29, 2.9)
            for k in range(3):
                grow(p, NEAR, UP * 1.5 + unit(2.4 * k + j), rng.uniform(0.47, 1.1), rng, [0.77, 0.92, 0.39])
    # Low growth runs behind the west step and on into the crook of
    # the road. Several young stems grow from the same root.
    layout = np.random.default_rng(429)
    for i in range(196 if level < 3 else 126):
        x = layout.uniform(-32, 14)
        y = layout.uniform(19, 37) + 2.61 * math.sin(x * 0.61)
        if x > 7 and y < 26:
            continue
        if abs(x + 16 + 0.48 * (y - 26)) < 2.9 and y < 31:
            continue
        p = np.array([x, y, grade(x, y) + rise(x, y) - 0.12])
        brush_size = layout.uniform(0.45, 1.3)
        rng = np.random.default_rng([7031, i])
        for k in range(3 if level < 3 else 2):
            axis = unit(k * 2.4 + i)
            grow(p + axis * k * 0.31, NEAR, UP + axis * rng.uniform(0.21, 0.84), brush_size, rng)
        if i % 4 == 0 and (x > -12 or x < -21):
            top = p + UP * layout.uniform(2.3, 4.8) + unit(i) * 0.53
            stems.tube([p, top], [0.077, 0.032], [0.22, 0.24, 0.19], 3, caps=False)
            for j in range(5):
                grow(p + (top - p) * (0.42 + 0.141 * j), NEAR, UP * 0.73 + unit(j * 2.4 + i), brush_size, rng)
    print("Tree rows", len(leaves.f), "profile triangles", len(stems.f), "wood", flush=True)
    stems.make("forest_stems", bark)
    wind(leaves.make("woodland", cards.material(out)))
