"""The silk-cotton tree, the two palms on the path and the forest beyond."""

import math

import noon
import numpy as np
from mathutils.bvhtree import BVHTree
from place import plants as kit
from place.geometry import Batch, unit
from place.materials import BARK, material
from plan import TREE, UP, buttresses, grade, ground
from woodland import stand, verge


def great_tree(out, level):
    b, g = Batch(), Batch()
    buttresses(b, level)
    # L1 keeps every blade. Drop the thin twigs before changing its shade.
    cover = 0 if level == 1 else level
    rng = np.random.default_rng(129)
    for side in (-1, 1):
        b.tube(
            [
                TREE + [0, 0, 7],
                TREE + [side * 0.75, 0.1, 10],
                TREE + [side * 1.1, 0.51, 14],
                TREE + [side * 1.64, 1.15, 18],
            ],
            [0.86, 0.68, 0.48, 0.24],
            [0.98, 0.94, 0.82],
            22 - 4 * level,
            0.49,
            rough=0.052,
        )
    # The main forks run above the crown rim. Smaller sprays form two
    # overlapping tiers between 18 and 25 m above the path.
    for i in range(13):
        a = i * 2.4
        direction = unit(a)
        hub = TREE + direction * (8.2 + 0.93 * np.sin(i)) + UP * (18.63 + 1.3 * np.cos(i))
        if i == 7:
            hub += [-1.46, 0.59, 0.38]
        # Shorten the north limbs, leaving a window onto the clay step.
        hub[1] = min(hub[1], -19.32 + 0.63 * np.sin(i))
        joint = TREE + direction * 4.7 + UP * 17.23
        b.tube([TREE + UP * (12.5 + i * 0.21), joint, hub], [0.21, 0.13, 0.056], 0.89, 8 - level, rough=0.03)
        kit.crown(b, g, hub, 4.38, rng, min(3, cover + 1), spread=0.396, twigs=level != 1)
    kit.crown(b, g, TREE + UP * 16.6, 7.2, rng, cover, True, 0.68, twigs=level != 1)
    # The low crown above the approach has an open centre. Fan clusters at
    # the edges break up the broad windows between the main limbs.
    for j in range(7):
        hub = TREE + [-12 + 2.2 * j, -9.3 + 0.56 * np.cos(3.4 * j), 19.4 + np.sin(j)]
        anchor = TREE + [-7 + 1.46 * j, -6.2, 18.8]
        b.tube([anchor, hub], [0.084, 0.031], 0.9, 6 - level)
        kit.crown(b, g, hub, 3.32, rng, min(3, cover + 1), spread=0.334, twigs=level != 1)
    for j in range(4):
        hub = TREE + [-12 + j * 2.14, -13.45 - 0.73 * np.sin(j), 18.25 + np.sin(j)]
        joint = TREE + [-9 + j * 1.4, -9.3, 19.8]
        b.tube([TREE + UP * 16.5, joint, hub], [0.114, 0.072, 0.033], 0.78, 6 - level)
        kit.crown(b, g, hub, 3.26, rng, min(3, cover + 1), spread=0.385, twigs=level != 1)
    # Lower branches bear the densest leaves. Keep the approach open at
    # walking height. The old tree casts shade over the path in both directions.
    for i in range([18, 13, 9, 6][cover]):
        x = -14 + 4 * (i % 6)
        y = -9.6 + 5.72 * (i // 6)
        hub = TREE + [x, y, 12.7 + 1.24 * np.sin(i)]
        elbow = TREE + [x * 0.64, y * 0.58, 14.3]
        b.tube([TREE + UP * 11, elbow, hub], [0.184, 0.083, 0.037], 0.67, 6 - level)
        kit.crown(b, g, hub, 3.72, rng, min(3, 2 + cover), spread=0.21, forest=True, twigs=level != 1)
    # Wind breaks up the southern boughs. Keep groups of fronds together
    # and leave windows through successive tiers above the yard and roots.
    blades = np.asarray(g.v).reshape(-1, 4, 3)
    centre = blades.mean(axis=1)
    x, y, z = centre.T
    x = x + 0.085 * (z - 20)
    y = y + 0.43 * (z - 20)
    kept = np.ones(len(blades), dtype=bool)
    gaps = [(-3.89, -31.51, 0.395), (-4.42, -33.56, 1.02), (-3.07, -33.15, 0.84), (-5.26, -34.47, 0.83)]
    gaps.append((-7.82, -35.1, 0.86))
    winds = np.random.default_rng(891)
    for i in range(52):
        gaps.append((winds.uniform(-13, -3), winds.uniform(-39, -21), winds.uniform(0.45, 0.72)))
    for east, north, radius in gaps:
        kept &= (x - east) ** 2 + 0.73 * (y - north) ** 2 > radius**2
    g.v = blades[kept].reshape(-1, 3)
    g.c = np.asarray(g.c).reshape(-1, 4, 3)[kept].reshape(-1, 3)
    g.uv = np.asarray(g.uv).reshape(-1, 4, 2)[kept].reshape(-1, 2)
    g.f = (np.arange(len(g.v) // 4)[:, None, None] * 4 + np.array([[0, 1, 3], [0, 3, 2]])).reshape(-1, 3)
    bark = BVHTree.FromPolygons(b.v, b.f, all_triangles=True)

    def cling(p):
        direction = TREE - p
        direction[2] = 0
        direction /= np.linalg.norm(direction)
        hit = bark.ray_cast(p - 3 * direction, direction, 7)[0]
        return np.array(hit) - 0.014 * direction if hit else p

    b.make("silk_cotton", material("ceiba bark", out, BARK, smooth_bark=True), TREE)
    green = kit.foliage(out)
    kit.wind(g.make("ceiba_crown", green, TREE))
    b, g = Batch(), Batch()
    for i, (x, y, r) in enumerate(
        [
            (-3.35, -24.03, 0.56),
            (-2.58, -24.56, 0.49),
            (-3.14, -25.1, 0.29),
            (-2.58, -26, 0.35),
            (-3.65, -22.68, 0.39),
            (-4.97, -21.69, 0.42),
            (-3.24, -26.92, 0.46),
            (-1.56, -26, 0.69),
            (-1.75, -24.5, 0.54),
            (-3.89, -23.64, 0.22),
        ]
    ):
        p = np.array([x, y, float(ground(x, y))])
        kit.rosette(g, p, r, i + 42, level)
        if i in (1, 7, 8):
            kit.vine(b, g, p, 1.8, i, level, cling)
    b.make("climbing_stems", material("vine stem", out, BARK, smooth_bark=True), TREE)
    kit.wind(g.make("root_pockets", green, TREE))
    return bark


def village(out, level):
    grove = kit.Grove(out, level)

    def at(d, col):
        x, y = noon.along(d, col)
        return np.array([x, y, float(ground(x, y)) - 0.03])

    grove.put(kit.palm, "path_palm", at(54, 1046), 41, 1.105, 0.12)
    grove.put(kit.palm, "far_palm", at(76, 1390), 41, 1.02, -0.23)
    grove.put(kit.palm, "west_palm", np.array([-12.13, 12.6, -0.11]), 41, 0.48, 0.46)
    stand.build(out, level, grove.bark, grade)
    verge.build(out, level, grove, ground)
    # Keep the same random stream for the upper canopy in both near levels.
    # Lower the tessellation of individual blades without moving the branches.
    cover = 0 if level == 1 else level
    greens, stems = Batch(), Batch()
    for d, col, s in [
        (12, -41, 0.43),
        (14, 34, 0.41),
        (20, -143, 0.86),
        (25, -11, 1.12),
        (37, 1031, 0.58),
        (39, 953, 0.85),
        (49, 1280, 0.62),
        (52, 1335, 0.54),
    ]:
        rng = np.random.default_rng([221, d, col + 200])
        base = at(d, col)
        for i in range([9, 6, 4, 2][cover]):
            p = base + unit(i * 2.4) * rng.uniform(0.01, 1.2) * s
            p[2] = ground(*p[:2])
            kit.rosette(greens, p, s * rng.uniform(0.48, 1.21), i + 70, min(3, level + (d > 18)))
    rng = np.random.default_rng(984)
    # The west stand reaches over the ridge. Its lower forks end short
    # of the near eave, leaving the sun on the straw between branches.
    trunk = np.array([-11.6, -5.85, 0])
    elbow = trunk + [1.81, 2.49, 11.95]
    stems.tube([trunk - 0.23 * UP, trunk + 5.13 * UP, elbow], [0.44, 0.25, 0.168], [0.72, 0.64, 0.52], 9)
    for i in range(5):
        tip = np.array([-9.38 + i * 1.78, -3.37 + 0.61 * np.cos(i), 12.35 + 0.67 * np.sin(i)])
        # The limbs sweep north over the ridge. Keep an opening between
        # the low sprays and the end forks so the sun can reach the game.
        crook = (elbow + tip) / 2 + unit(i * 2.4) * 0.71 + [0, 1.14, 0.48 + 0.62 * np.cos(i)]
        stems.tube([elbow, crook, tip], [0.175, 0.097, 0.048], 0.6, 6)
        for j in range(6):
            pivot = crook + (tip - crook) * (j / 9)
            end = pivot + unit(2.4 * j) * 0.61 + [0, 0.48, 0.43 * math.cos(i + j * 1.2)]
            stems.tube([pivot, end], [0.043, 0.009], [0.56, 0.55, 0.44], 3, caps=False)
            for k in range(3):
                kit.fan(greens, end, k * 2.4 + j, 0.32, np.sin(j + k * 2.4), [0.21, 0.33, 0.19])
        kit.crown(stems, greens, tip, 2.62, rng, min(3, cover + 1), spread=0.111, forest=True, twigs=level != 1)
    # Branches from the near edge droop across the path. Each spray has
    # a twig and individual blades, so the edge also holds up from below.
    for d, c, hand in [(12.6, -94, 1), (16.7, 1780, -1)]:
        rng = np.random.default_rng(212 + hand)
        root = at(d, c) + 4.9 * UP
        toward = noon.RIGHT * hand
        foot = root - 1.53 * toward
        foot[2] = ground(*foot[:2]) - 0.13
        stems.tube([foot, foot + UP * 3.8, root], [0.19, 0.15, 0.079], 0.77, 7)
        end = root + 2.52 * toward + 0.27 * UP
        stems.tube([root, root + toward * 1.4 - 0.18 * UP, end], [0.09, 0.061, 0.019], 0.72, 8 - level)
        for i in range([33, 21, 13, 7][cover]):
            t = rng.uniform(0.02, 0.99)
            start = root + t * (end - root) - UP * 0.19 * np.sin(t * np.pi)
            tip = start + unit(i * 2.4) * rng.uniform(0.24, 0.74) - UP * rng.uniform(0.24, 0.96)
            stems.tube([start, tip], [0.011, 0.004], 0.8, 4, caps=False)
            for j in range([10, 8, 5, 3][cover]):
                v = (j + 1) / [10, 8, 5, 3][cover]
                at_leaf = start + v * (tip - start)
                angle = j * 2.4 + i
                length = rng.uniform(0.075, 0.149)
                blade = unit(angle) * length
                side = unit(angle + math.pi / 2) * length * 0.26
                lift = UP * length * rng.uniform(-0.94, 0.46)
                rows = []
                for f in np.linspace(0, 1, [5, 3, 3, 2][level]):
                    mid = at_leaf + f * (blade + lift) + UP * length * 0.54 * f * (1 - f)
                    width = side * (0.016 + np.sin(f * np.pi) ** 0.72)
                    rows.append([mid + width * k + UP * 0.01 * abs(k) for k in [-1, 0, 1]])
                greens.grid(
                    rows, np.array([0.87, 0.86, 0.35]) * rng.uniform(0.51, 1.0), kit.uv(kit.BLADE, 3, len(rows))
                )
    # Tall second-growth trees lean into the clearing. Their crowns meet
    # high overhead, leaving the path and the space below clear.
    for i in range(22):
        a = math.tau * i / 22
        rng = np.random.default_rng([252, i])
        v = unit(a)
        p = np.array([-5.2, -17.6, 0.0]) + v * (17.4 + 1.12 * np.cos(4 * a))
        if p[1] > -10 and p[0] > -9:
            continue
        if p[0] < -9 and p[1] < -28:
            p[0] -= 5.8
        foot = p.copy()
        foot[2] = ground(*foot[:2]) - 0.12
        pivot = p + UP * (9.5 + 1.7 * np.sin(i)) - v * 1.46
        tip = pivot - v * 5.2 + UP * 1.83
        if i == 17:
            tip += [2.6, -1.6, 0.85]
        knee = foot + UP * 5.2
        stems.tube([foot, knee, pivot, tip], [0.43, 0.26, 0.17, 0.066], [0.63, 0.63, 0.47], 7 - level)
        for j in range(4):
            branch = pivot + (tip - pivot) * (j * 0.22)
            axis = unit(2.4 * j + a)
            end = branch + 1.47 * axis - UP * (0.34 + 0.57 * math.cos(i + j))
            stems.tube([branch, end], [0.075, 0.027], [0.66, 0.61, 0.44], 4, caps=False)
            for k in range(6):
                kit.fan(
                    greens, end, 2.4 * k + i, 1.42 + 0.28 * math.sin(k + j), math.cos(k * 3.1 + i), [0.29, 0.38, 0.22]
                )
        kit.crown(
            stems,
            greens,
            tip,
            4.3,
            rng,
            min(3, cover + 2),
            spread=0.19 if v[1] < -0.68 or i == 7 else 0.54,
            forest=True,
            twigs=level != 1,
        )
    for i, (x, y) in enumerate(
        [(-4.53, -22.16), (-3.96, -23.61), (-2.35, -26.47), (-9.23, -25.55), (-9.84, -23.48), (-3.12, -25.98)]
    ):
        p = np.array([x, y, ground(x, y)])
        kit.rosette(greens, p, 0.19 + 0.063 * (i % 3), 325 + i, min(3, level + 1))
    stems.make("understorey_stems", grove.bark)
    kit.wind(greens.make("understorey", grove.green))
