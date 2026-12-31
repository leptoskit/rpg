"""Prop roots at the creek, branch-tip rosettes and oil palms behind them."""

import math

import bpy
import numpy as np
import track
from kit import smoothstep, srgb
from layout import WATER
from mathutils import Euler, Matrix
from place import blades, plants
from place.geometry import Batch, link, unit
from place.habit import spline
from place.limbs import TILE
from place.materials import MANGROVE, material

UP = np.array([0.0, 0.0, 1.0])
FORK = np.array([-0.04, 0, 1.73])


def spray(batch, base, angle, size, lod, rng, *, count=None, veined=False, foreground=False):
    # A leathery leaf holds a shallow V along the midrib. Model both flanks.
    count = count or [8, 7, 6, 5][lod]
    for i in range(count):
        # Opposite pairs crowd around the terminal bud. The last pair
        # turns upright, leaving gaps between neighbouring sprays.
        pair = i // 2
        a = angle + 1.48 * pair + (i % 2) * math.pi + rng.uniform(-0.26, 0.26)
        axis = unit(a)
        length = rng.uniform(0.11, 0.185) * size
        start = base + UP * (0.0019 * pair)
        tilt = rng.uniform(-0.38, 0.19) + (i / count) ** 2 * 0.87
        if size < 0.75:
            length = rng.uniform(0.081, 0.119) / math.hypot(1, tilt)
        if veined:
            length *= 0.91
            tilt -= 0.12
        end = start + (axis + UP * tilt) * length
        across = unit(a + math.pi / 2) + UP * rng.uniform(-0.51, 0.51)
        tint = srgb(rng.choice(["435b21", "657d2e", "33441f", "576f25", "88983f"])) * rng.uniform(0.81, 1.55)
        rows = []
        sections = ([0, 0.22, 0.56, 0.81, 1], [0, 0.32, 0.7, 1], [0, 0.57, 1], [0, 0.57, 1])[lod]
        if veined and lod < 2:
            sections = [0, 0.14, 0.38, 0.68, 0.89, 1] if lod == 0 else [0, 0.22, 0.61, 0.86, 1]
            if foreground:
                # Narrow stalk first, then a broad, asymmetrically rolled
                # shoulder. Keep the drip tip even in the second level.
                sections = (
                    [0, 0.086, 0.19, 0.38, 0.59, 0.75, 0.88, 0.96, 1] if not lod else [0, 0.12, 0.36, 0.65, 0.88, 1]
                )
                if not lod and base[2] < 2.56 and base[1] < 5.5:
                    sections = [0, 0.075, 0.11, 0.17, 0.27, 0.40, 0.53, 0.66, 0.78, 0.87, 0.933, 0.972, 1]
            if math.sin(11 * a + i) > 0.83:
                tint = 0.53 * tint + 0.47 * srgb("b4a741")
        for t in sections:
            side = across
            p = start * (1 - t) + end * t + UP * (t * (1 - t) * 0.56 * length)
            width = (0.006 + (0.213 + 0.045 * t) * math.sin(t * math.pi) ** 0.61) * length
            if veined:
                p += across * 0.112 * length * math.sin(math.pi * t) * math.cos(a)
                p -= UP * length * 0.174 * t**3
                width = length * (0.177 + 0.085 * t) * math.sin(math.pi * t) ** 0.54
                side = across + UP * (0.39 * (t - 0.35) * math.sin(a))
            if foreground and lod < 2:
                u = max(0, (t - 0.078) / 0.922)
                width = length * (0.156 + 0.055 * u) * math.sin(math.pi * u) ** 0.59
                width += 0.0013 * (1 - u)
                side = across + UP * (0.64 * (t - 0.36) * math.sin(a))
                p += UP * length * (0.11 * math.sin(2 * a) * t**2 - 0.028 * math.sin(math.pi * t * 2))
            rim = UP * width * (0.11 if veined else 0.27)
            if foreground:
                rim *= 1.47 + 0.29 * math.cos(5 * t + a)
            rows.append(
                [p - side * width + rim, p, p + side * width + rim] if lod < 2 else [p - side * width, p + side * width]
            )
        # Face the upper lamina toward the sky and catch a narrow highlight
        # along its raised midrib. The distant pairs keep the same tips.
        blade = np.asarray(rows)[:, ::-1]
        tones = np.array([0.79, 1.24, 0.92])[:, None] * tint if lod < 2 else tint
        if veined:
            # A waxy underside goes pale at the midrib. Let the turned
            # edge catch light without folding each half into a flat panel.
            halves = [0.79, 1.19, 0.99] if lod < 2 else [0.84, 1.04]
            tones = tint * np.linspace(0.83, 1.41, len(blade))[:, None, None] * np.array(halves)[None, :, None]
            uv = blades.veins(blade, i, np.linspace(-1, 1, blade.shape[1]))
            if lod < 2:
                # One vertex at the petiole and the drip tip buys an extra
                # section for the rounded shoulders at the same face count.
                first = len(batch.v)
                batch.grid(blade[1:-1], tones[1:-1], uv[1:-1])
                last = len(batch.v) - 3
                for k, row, direction in [(0, first, 1), (-1, last, -1)]:
                    tip = len(batch.v)
                    batch.v.append(blade[k, 1])
                    batch.c.append(tones[k, 1])
                    batch.uv.append(uv[k, 1])
                    mid = row + 1
                    batch.f.extend([(tip, mid, mid - direction), (tip, mid + direction, mid)])
            else:
                batch.grid(blade, tones, uv)
        else:
            batch.grid(blade, tones)


def tree(seed, lod, *, distant=False, veined=False):
    """A mangrove that stands in the water, across the creek or down its banks."""
    b, leaves = Batch(), Batch()
    rng = np.random.default_rng(seed)
    bark = np.array([0.40, 0.35, 0.29])
    for i in range([13, 9, 6, 4][lod]):
        a = i * 2.4 + rng.uniform(-0.33, 0.33)
        start = UP * rng.uniform(1.14, 3.3)
        end = unit(a) * rng.uniform(0.54, 2.74) - UP * rng.uniform(0.38, 0.72)
        knee = end * 0.8 + UP * rng.uniform(0.53, 2.25)
        t = np.linspace(0, 1, [8, 6, 4, 3][lod])[:, None]
        curve = start * (1 - t) ** 2 + 2 * knee * t * (1 - t) + end * t * t
        root = curve + unit(a + 1.57) * np.sin(t * 6.28) * rng.uniform(-0.16, 0.16)
        b.tube(
            root,
            np.linspace(0.114, 0.026, len(t)),
            bark * (0.35 + 0.65 * np.clip(root[:, 2:3, None] * 1.9, 0, 1)),
            [7, 5, 4, 3][lod],
            # At distance the ends are buried in the bed and the trunk.
            caps=lod < 2,
        )
        if lod < 2 and i % 3 == 0:
            anchor = root[len(t) // 3]
            toe = anchor * [1, 1, 0] - UP * 0.26 + unit(a + 0.68) * 0.36
            bend = anchor * 0.59 + toe * 0.41 + unit(a - 0.44) * 0.12
            b.tube([anchor, bend, toe], [0.022, 0.017, 0.012], bark * 0.74, 4)
        toes = rng.uniform(0.31, 0.84, 2)
        if lod == 0:
            for k, reach in zip((-1, 1), toes):
                tip = end + unit(a + 1.44 * k) * reach
                b.tube(
                    [root[len(t) // 2], knee * 0.47 + tip * 0.53 + UP * 0.25, tip],
                    [0.048, 0.033, 0.022],
                    bark * 0.86,
                    4,
                )
    stem = np.array([[0, 0, 1.08], FORK, [0.15, 0.12, 2.4], [0.13, 0.04, 3.6], [0, 0.15, 4.53]])
    b.tube(stem, [0.12, 0.235, 0.21, 0.147, 0.06], bark, 5 if distant else 9, rough=0.06, caps=lod < 2)
    # Fewer roots and leaves must not move the scaffold of the crown.
    branches = np.random.default_rng(seed + 181)
    for i in range([12, 10, 8, 7][lod]):
        a = i * 2.4
        base = stem[1 + i % 3]
        tip = base + unit(a) * branches.uniform(1.15, 2.7) + UP * branches.uniform(0.62, 1.64)
        mid = base * 0.48 + tip * 0.52 + unit(a + 1.5) * 0.32 + UP * 0.12
        b.tube([base, mid, tip], [0.125, 0.088, 0.023], bark, 3 if distant else 5, caps=lod < 2)
        for j in range([5, 4, 4, 3][lod]):
            fork = a + j * 2.4
            start = mid * 0.55 + tip * 0.45 if j % 2 else tip
            tips = np.random.default_rng([seed, i, j])
            p = start + unit(fork) * tips.uniform(0.41, 1.08) + UP * tips.uniform(-0.56, 0.84)
            b.tube([start, p], [0.036, 0.012], bark, 3 if distant else 4, caps=False)
            for k in range([4, 3, 2, 2][lod]):
                q = p + unit(k * 2.4 + a) * tips.uniform(0.06, 0.51) + UP * tips.uniform(-0.24, 0.43)
                if lod <= 1:
                    b.tube([p, q], [0.013, 0.004], bark, 3, caps=False)
                else:
                    # A tapered, two-sided twig keeps distant sprays attached.
                    side = unit(k * 2.4 + a + math.pi / 2)
                    b.grid([[p - side * 0.012, p + side * 0.012], [q - side * 0.004, q + side * 0.004]], bark)
                size = [1.29, 1.69, 3.15, 6.08][lod]
                spray(leaves, q, fork, size, lod, rng, count=4 if distant else None, veined=veined)
    return b, leaves


def palm(seed, lod):
    rng = np.random.default_rng(seed)
    colour = np.random.default_rng(seed + 1)
    b, f = Batch(), Batch()
    top = np.array([rng.uniform(-1.0, 1.0), 0.1, rng.uniform(7.0, 10.6)])
    b.tube([[0, 0, -1], top * 0.46 + unit(1) * 0.44, top], [0.35, 0.24, 0.23], [0.45, 0.37, 0.23], 8)
    for i in range(24 - lod * 3):
        a = 2.4 * i
        t = np.linspace(0, 1, 16 - lod * 2)
        reach = unit(a) * rng.uniform(2.65, 4.05)
        curve = top + np.outer(t, reach) + np.outer(3.95 * t * (1 - t) - rng.uniform(-0.95, 3.3) * t, UP)
        # A rib across the creek is thinner than a pixel of the picture: three sides are enough to carry its line.
        b.tube(curve, np.linspace(0.075, 0.009, len(t)), [0.45, 0.39, 0.21], 4 if lod < 2 else 3, caps=False)
        for j, p in enumerate(curve[1:]):
            for way in (-1, 1):
                width = (0.59 - 0.46 * t[j]) * way
                end = p + unit(a + 1.56) * width + unit(a) * 0.29 - UP * 0.7
                f.grid(
                    [[p, p + unit(a) * 0.24], [end, end + unit(a) * 0.092]], srgb("4c6024") * colour.uniform(0.6, 1.23)
                )
    return b, f


def seedlings(plates, green, level, land, mangoes, forest_stems):
    """A clutch of young mangroves just inside the first painter. Their thin stems share the leaves' sheet.
    `forest_stems` adds the stems of the forest behind the shoulder to the wood that lies on it."""
    leaves = Batch()
    brown = np.array([0.22, 0.18, 0.14])  # The straw in that sheet is nearly white.
    for i, (x, y, height) in enumerate(
        [
            (2.85, 5.49, 0.19),
            (2.98, 5.58, 0.26),
            (3.07, 5.51, 0.22),
            (3.18, 5.63, 0.41),
            (3.23, 5.50, 0.32),
            (3.30, 5.37, 0.21),
            (3.42, 5.53, 0.34),
            (2.86, 5.38, 0.13),
        ]
    ):
        rng = np.random.default_rng([625, i])
        angle = i * 2.4
        base = np.array([x, y, land(x, y)])
        tip = base + UP * height + unit(angle) * 0.055
        bend = base * 0.54 + tip * 0.46 - unit(angle + 1.1) * 0.021
        leaves.tube([base - UP * 0.03, bend, tip], [0.011, 0.006, 0.003], brown * [0.58, 0.38, 0.14], 4, caps=False)
        spray(leaves, tip, angle, 0.62, level, rng, count=6, veined=True)
        if height > 0.16 and level < 2:
            shoot = bend + unit(angle - 1.67) * 0.062 + UP * 0.039
            leaves.tube([bend, shoot], [0.004, 0.002], brown * [0.42, 0.36, 0.19], 3, caps=False)
            spray(leaves, shoot, angle + 1.1, 0.53, level, rng, count=4, veined=True)
    # A bush mango's roots carry on from its own flare, over the clay and down into it.
    roots = Batch()
    for index, flare in mangoes.items():
        rng = np.random.default_rng([1282, index])
        for k, (start, way, girth, tint) in enumerate(flare[: 9 // (level + 1)]):
            t = np.linspace(0, 1, 10 if level == 0 else 7)
            a = math.atan2(way[1], way[0])
            v = unit(a)[:2] * rng.uniform(1.11, 1.82)
            xy = start[:2] + t[:, None] * v + unit(a + 1.57)[:2] * (np.sin(9 * t + k) * t * 0.104)[:, None]
            z = np.array([land(*p) for p in xy]) + 0.013 * np.sin(11 * t + k) - 0.009 - 0.039 * t**5
            z += (start[2] - 0.03 - z) * (1 - smoothstep(0, 0.28, t))
            roots.tube(
                np.column_stack([xy, z]),
                girth * (0.35 + 0.65 * smoothstep(0, 0.16, t)) * (1 - t) + 0.012,
                # The far end takes the colour of the wet ground.
                (tint * (1 - 0.42 * smoothstep(0.2, 0.9, t))[:, None])[:, None],
                7 if not level else 6,
                scale=1 / TILE,
                caps=False,
                rough=0.13,
            )
    # The model stands at its limit of placements, so the stems of the forest behind these trees are in this
    # mesh, which is wood of the same shoulder, and wear the same bark.
    forest_stems(roots, level)
    roots.make("bush mango roots", plates)
    # Young shoots and narrow tufts fill the lip of the root bed, outside the walk.
    edge = np.random.default_rng(451)
    clumps = [
        (-6.68, 13.52),
        (-8.51, 15.16),
        (-6.37, 12.23),
        (-7.18, 14.02),
        (-9.98, 18.02),
        (-9.37, 21.51),
        (-10.56, 24.33),
        (-10.18, 27.31),
        (-9.56, 30.47),
        (-11.87, 16.61),
        (-8.93, 25.65),
        (-6.52, 22.54),
        (-9.01, 16.97),
        (-11.37, 19.34),
        (-11.84, 29.46),
    ]
    for i in range(327 // (1 + level)):
        x, y = edge.normal(clumps[i % len(clumps)], (0.43, 0.61) if i % 3 else (0.84, 1.16))
        if x > -5.93 or y > 34.4:
            continue
        p = np.array([x, y, land(x, y) - 0.008])
        if i % 6 == 0:
            top = p + unit(i) * 0.086 + UP * edge.uniform(0.12, 0.69 if x < -9 else 0.39)
            leaves.tube(
                [p, (p + top) * 0.5 + unit(i + 1) * 0.049, top],
                [0.009, 0.006, 0.002],
                brown * [0.82, 0.67, 0.43],
                5,
                caps=False,
            )
            spray(leaves, top, i, 0.47, min(3, level + 1), edge, count=5, veined=True)
        for j in range(7 if level < 2 else 4):
            direction = unit(i + 2.4 * j)
            root = p + direction * 0.024
            tip = p + direction * edge.uniform(0.048, 0.19) + UP * edge.uniform(0.041, 0.196)
            side = unit(i + 2.4 * j + math.pi / 2) * 0.006
            mid = (root + tip) * 0.5 + UP * 0.041
            strip = np.array([[root - side, root + side], [mid - side, mid + side], [tip, tip + side * 0.01]])
            leaves.grid(
                strip, srgb(edge.choice(["889942", "927a39", "536029", "587532"])), blades.veins(strip, j, [-1, 1])
            )
    leaves.make("young mangrove leaves", green)


def forest(out, level, bank_mesh):
    import horizon
    import mango
    import mangrove

    land = bank_mesh.land
    rng = np.random.default_rng(270)
    bark = material("tidal bark", out, MANGROVE)
    # The trunks across the creek are mangroves and palms too far off to tell a sheet by. They wear the
    # mangroves', whose colour is within a twentieth of the scan they wore before.
    rough = material("palm bark", out, MANGROVE)
    green = material("wax leaf", rough=0.29)
    stems, crowns, mangoes, trunks, leafage = {}, {}, {}, {}, {}
    boughs = [bough(0), bough(1)]  # The middles of the boughs that frame the gable, as they stand in the world.

    def plant(x, y, scale, lod, oil=False, *, lean=0, shoulder=None):
        lod = min(3, lod + level)
        variant = int(rng.integers(0, 3))
        rot = rng.uniform(-math.pi, math.pi)
        size = (scale, scale, scale * rng.uniform(0.8, 1.16))
        rise = min(2.8, max(0, (y - 105) * 0.1))
        z = WATER + rise + (0.34 if oil else -0.08 * (variant + 1))
        if shoulder is not None:
            # Vary the lean independently of the view and set each foot in the clay.
            z = land(x, y) - 0.16
            size = (scale, scale, scale * (0.94 + 0.12 * math.sin(shoulder * 1.38)))
            lean = 0.18 * math.sin(1.45 * shoulder + 0.26)
        if shoulder in (3, 5, 8):
            sources = fruit_tree
            z += 0.11
            if shoulder == BY_LOG and level == 0:
                sources = fruit_tree[0], canopy_by_the_log(Matrix.LocRotScale((x, y, z), Euler((0, lean, rot)), size))
        else:
            if shoulder is None:
                key = ("oil" if oil else "creek", lod, variant)
            else:
                habit = mangrove.OLD if shoulder == 11 else mangrove.LOW if shoulder % 2 else mangrove.TALL
                if shoulder in BEHIND_LOG:
                    habit = mangrove.WIDE[habit]
                placed = np.array(Matrix.LocRotScale((x, y, z), Euler((0, lean, rot)), size))
                trunks[shoulder] = mangrove.stem(habit) @ placed[:3, :3].T + placed[:3, 3]
                framing = ()
                if shoulder == GABLE:
                    # It carries the boughs that frame the gable, so it is a mesh of its own.
                    framing = gable_boughs(trunks[shoulder], placed)
                    for limb in mangrove.frame(habit, mangrove.scaffold(habit)[0], framing):
                        boughs.append(limb.path @ placed[:3, :3].T + placed[:3, 3])
                key = habit, shoulder == GABLE
            if key not in crowns:
                if oil:
                    wood, leaves = palm(89 + variant, lod)
                elif shoulder is not None:
                    wood, leaves = mangrove.tree(habit, level, framing)
                else:
                    wood, leaves = tree(89 + variant, lod, distant=lod == 3)
                stems[key] = wood.make("roots", rough if oil else bark)
                # A wide cage holds up the same crown. Both trees wear the one mesh.
                plain = next((k for k, wide in mangrove.WIDE.items() if shoulder is not None and wide is habit), None)
                same = crowns.get((plain, False))
                if same and leafage[plain, False] != len(leaves.v):
                    raise ValueError("A mangrove's crown changed with its roots")
                leafage[key] = len(leaves.v)
                crowns[key] = same or leaves.make("crown", living if shoulder is not None else green)
            sources = stems[key], crowns[key]
        for source in sources:
            o = link("oil palm" if oil else "mangrove", source.data)
            o.location = (x, y, z)
            o.rotation_euler.z = rot
            o.rotation_euler.y = lean
            o.scale = size
            if shoulder in (3, 5, 8):
                mangoes[shoulder] = list(mango.runners(np.array(o.matrix_basis), land))
        return np.array(o.location) + np.array(o.rotation_euler.to_matrix()) @ (FORK * size)

    def canopy_by_the_log(placed):
        """This bush mango hangs over the way from the net to the log, and he walks under it on ground higher than
        its foot. So its sprays fold by how near his eye passes, and its leaves are a mesh of their own."""
        placed = np.array(placed)
        route = track.route()
        route = route[np.linalg.norm(route - placed[:2, 3], axis=1) < 9]
        eye = np.array([[x, y, land(x, y) + track.EYE] for x, y in route])

        def near(p):
            return np.linalg.norm(eye - (placed[:3, :3] @ p + placed[:3, 3]), axis=1).min()

        crowns["by the log"] = mango.canopy(level, near).make(
            "bush mango canopy by the log", fruit_tree[1].data.materials[0]
        )
        return crowns["by the log"]

    living = blades.material(out, "gable leaves", 0.37)
    grove = plants.Grove(out, level, bark=rough)
    original = set(bpy.context.scene.objects)
    fruit_tree = mango.grow(out, level, horizon.foot(-6.7, -5.13), grove.green, living)
    for obj in set(bpy.context.scene.objects) - original:
        obj["extension"] = True
    for i in range(10):
        y = 5.84 + i * 3.09
        plant(
            -6.07 - 0.075 * y - (2.2 if y > 13 else 0) + rng.normal(0, 0.37),
            y,
            rng.uniform(0.74, 0.96),
            0 if i < 2 else (1 if i < 4 else 2),
            shoulder=i,
        )
    seedlings(fruit_tree[0].data.materials[0], living, level, land, mangoes, horizon.forest_stems)
    plant(-6.34, 9.14, 0.89, 1, shoulder=GABLE)
    near_sprays(bark, living, level, boughs)
    plant(-6.61, 13.6, 0.82, 1, shoulder=11)
    for i in range(12):
        y = 15 + i * 2.35
        plant(10.9 + 0.105 * y + rng.normal(0, 1.2), y, rng.uniform(0.6, 0.99), 2 if y > 22 else 1)
    # Twelve metres across the water from the mooring, as far as its neighbours. It is drawn as they are.
    plant(11.4, 19.32, 0.76, 1)
    plant(12.66, 21.22, 0.68, 1)
    for d in (96, 112, 132):
        for x in np.arange(-65, 98, 4.5):
            bend = 14 * math.exp(-(((x - 12) / 17) ** 2))
            growth = (0.74 + 0.63 * min(1, abs(x - 15) / 23)) * (1.34 if d == 132 else 1)
            plant(x, d + bend + rng.uniform(-4, 4), rng.uniform(0.78, 1.16) * growth, 3)
    for x in (-35, -22, -15, -9, 1, 6, 23, 28.5, 32, 38, 42.8, 48, 56, 67):
        plant(x, 105 + rng.uniform(0.1, 13), rng.uniform(0.76, 0.99), 2, True)
    # Low intertidal shelf and a second line of younger trees under the tall crowns.
    for x in np.arange(-49, 74, 3.15):
        plant(x, 91 + 14 * math.exp(-(((x - 12) / 17) ** 2)) + rng.uniform(-3, 3), rng.uniform(0.50, 0.88), 3)
    for sign in [-1, 1]:
        for y in np.arange(36, 94, 3.1):
            x = (9 + 0.17 * y if sign > 0 else -6 - 0.1 * y) + rng.uniform(-1.6, 1.6)
            plant(x, y, rng.uniform(0.63, 1.11), 2 if y < 45 else 3)
    for x in [23.8, 28.4, 31.95, 35.42, 39.3, 42.93, 45.61]:
        plant(x, 99 + rng.uniform(-3, 3), rng.uniform(0.74, 0.88), 2, True)
    for x in np.arange(-42, 93, 3.85):
        scale = 0.79 + min(abs(x - 21) / 19, 1) * 1.42
        plant(x, 136 + rng.uniform(-4, 5), scale, 3)
    # A narrow island behind the second berth. Keep the low sun clear
    # between the outermost prop roots when seen from the path.
    island = plant(-3.8, 32.9, 1.03, 2)
    plant(-2.31, 31.71, 0.86, 2)
    mooring_limb(plant(9.48, 27.11, 0.77, 2), bark, green, level)
    reflections(island, bark, green, level)
    bank = Batch()
    xs = np.linspace(-102, 102, 214)
    bank.grid(
        [
            [
                [
                    x,
                    y + 14 * math.exp(-(((x - 12) / 17) ** 2)) + 0.85 * math.sin(0.65 * x) + rng.uniform(-0.7, 0.7),
                    z + rng.uniform(-0.16, 0.16),
                ]
                for x in xs
            ]
            for y, z in [(88, -1.47), (93, -0.65), (98, 0.26), (110, 1.12), (121, 2.1), (138, 3.4)]
        ],
        srgb("374125"),
    )
    bank.make("far mud bank", material("deep green"))
    original = set(bpy.context.scene.objects)
    horizon.build(out, level, bank_mesh, plant, grove, living)
    for obj in set(bpy.context.scene.objects) - original:
        obj["extension"] = True
    for obj in {*stems.values(), *crowns.values()}:
        bpy.data.objects.remove(obj, do_unlink=True)


# The tree that leans over the left gable: its leader, node by node from under the clay to its last bud.
LEANER = np.array(
    [
        [-5.61, 4.3, -0.18],
        [-5.34, 4.43, 1.31],
        [-4.93, 4.34, 2.79],
        [-3.47, 4.46, 3.41],
        [-1.8, 5.63, 3.74],
        [-0.81, 6.61, 3.4],
        [-0.29, 6.78, 2.97],
        [0.15, 6.96, 2.54],
        [0.49, 7.18, 2.41],
    ]
)
# Low boughs that frame the gable, from where each leaves its trunk to its last bud. The first two are the
# leaner's. The last two grow from the mangrove behind the shelter, at these heights on its trunk.
BOUGHS = (
    ((-5.34, 4.43, 1.31), (-2.21, 5.86, 3.23)),
    ((-4.93, 4.34, 2.79), (-2.35, 4.68, 2.16)),
    ((-6.34, 9.14, 1.7), (-1.59, 10.63, 2.84)),
    ((-6.34, 9.14, 1.94), (-2.7, 9.72, 1.82)),
)
GABLE = 10  # The shoulder that mangrove stands on.
BY_LOG = 3  # The shoulder of the bush mango he walks under.
BEHIND_LOG = (4, 6, 7)  # The mangroves that stand behind the log, as he sees them from it.


def bend(start, finish):
    """Where a low bough bends: it rises from its trunk before it reaches for the light."""
    return np.asarray(start, float) * 0.51 + np.asarray(finish, float) * 0.49 + UP * 0.37


def bough(k):
    """The middle of one of the leaner's two boughs, which turns a little at each pair of leaves it ever dropped."""
    import mangrove

    start, finish = np.array(BOUGHS[k])
    mid = bend(start, finish)
    return mangrove.crooked([start, start + (mid - start) * 0.12 + UP * 0.03, mid, finish], k, 0.11)


def gable_boughs(trunk, placed):
    """The two boughs of the mangrove behind the shelter, in its own space: where each bends and where it ends.

    `trunk` is the middle of its trunk and `placed` its matrix, both in the world.
    """
    back = np.linalg.inv(placed)
    lines = []
    for base, end in BOUGHS[2:]:
        mid = bend(trunk[np.argmin(abs(trunk[:, 2] - base[2]))], end)
        lines.append([(back @ [*p, 1])[:3] for p in (mid, end)])
    return lines


def leaner(level):
    """The leaning mangrove by the left gable: its skin, the twigs of its rosettes and their leaves.

    Its roots, trunk, boughs and side shoots are one skin. The twigs that carry the leaves stand on it.
    """
    import mangrove
    from place.habit import DETAIL, lumps
    from place.limbs import Branch, Side, Skin

    wood = Batch()
    leaves = Batch()
    rng = np.random.default_rng(761)
    path = LEANER
    # Preserve every fork, bending the leader midway between successive buds.
    leader = np.empty((2 * len(path) - 1, 3))
    leader[::2] = path
    leader[1::2] = 0.5 * (path[1:] + path[:-1])
    leader[1::2] += np.sin(np.arange(len(path) - 1)[:, None] * 2.7 + 1.2) * [0.022, -0.038, 0.054]
    line = spline(leader, 0.05)
    # It thins evenly from the clay to its last bud, as it did when it was a plain tube.
    reach = np.r_[0, np.cumsum(np.linalg.norm(np.diff(leader, axis=0), axis=1))]
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    share = np.interp(along * reach[-1] / along[-1], reach, np.linspace(0, 1, len(leader)))
    girth = 0.24 * (0.013 / 0.24) ** share
    clay, waist = 0.0, 1.1
    cut = int(np.argmax(line[:, 2] > clay + waist))
    upper = Branch(line[cut:], girth[cut:], tint=mangrove.BARK)
    lower = Branch(np.vstack([line[cut::-1], line[0] - UP * 0.4]), np.r_[girth[cut::-1], girth[0]], tint=mangrove.BARK)
    skin = Skin(DETAIL[level], lambda p: 0.4 * lumps(p))
    # Four pairs of stilt roots hold the lean. They stay short: the mended canoe lies a stride behind.
    draws = np.random.default_rng(762)
    heights = (0.94, 0.75, 0.56, 0.37)
    for index, (height, azimuth, far, thin) in enumerate(mangrove.cage(762, heights, (0.46, 0.78), (0.030, 0.022))):
        nine = draws.uniform(size=9)
        if mangrove.kept(index, level):
            s = lower.along[np.argmin(abs(lower.path[:, 2] - clay - height))]
            mangrove.stilt(lower, s, azimuth, far, thin, upper.width(0), nine, level, clay, line[0] * [1, 1, 0])
    mangrove.slim(lower, clay, clay + heights[-1], clay + waist - 0.15)

    def node(point):
        return float(upper.along[np.argmin(np.linalg.norm(upper.path - point, axis=1))])

    for k in range(2):
        limb = bough(k)
        along = np.linspace(0, 1, len(limb))
        wide = np.interp(along, [0, 0.5, 1], [0.078, 0.051, 0.012])
        upper.kids.append(Side(node(limb[0]), Branch(limb, wide, tint=mangrove.BARK)))
    for i in range(3, len(path)):
        s = min(node(path[i]), upper.length - 0.16)
        for side in (-1, 1):
            root = upper.at(s)
            reach_ = np.array([rng.uniform(0.13, 0.47), side * rng.uniform(0.24, 0.78), rng.uniform(-0.19, 0.38)])
            # A tapering lateral rises out of the limb. Shoot pairs join
            # successive nodes instead of radiating from a single elbow.
            u = np.linspace(0, 1, 7)[:, None]
            bend = [0.038 * side, -0.028, -0.048 if i == len(path) - 1 else 0.046]
            curve = root + u * reach_ + np.sin(u * math.pi) * bend
            thick = (0.037 - 0.003 * i) * (1 - 0.79 * u[:, 0])
            # One of each pair joins the skin: the one that turns away from where the leader is heading.
            # Its partner would want the same side of the wood, so it is a twig, as both are at the last buds.
            if side * upper.direction(s)[1] <= 0 and upper.width(s) > 0.022 and level < 3:
                upper.kids.append(Side(s, Branch(curve, np.minimum(thick, 0.8 * upper.width(s)), tint=mangrove.YOUNG)))
            else:
                skin.twig(curve[::3] if level else curve[::2], thick[0], mangrove.YOUNG, blunt=level == 0)
            for j in range(6):
                tip = curve[j + 1]
                a = j * 2.4 + 0.71 * i
                end = tip + unit(a) * rng.uniform(0.17, 0.33) + UP * rng.uniform(-0.14, 0.21)
                rosette(wood, leaves, tip, end, rng, level)
    ring = mangrove.waist(skin, upper, level)
    skin.grow(upper, ring, 0)
    skin.grow_roots(lower, ring)
    mangrove.stain(skin, clay)
    return skin, wood, leaves


def overhang(out, level):
    """One leaning mangrove by the left gable, with a low spray over the light."""
    skin, wood, leaves = leaner(level)
    bark = material("branch bark", out, MANGROVE)
    skin.make("overhanging branch", bark)
    wood.make("overhanging forks", bark)
    leaves.make("overhanging leaves", blades.material(out, "creek leaves", 0.35))


def rosette(twigs, leaves, base, tip, rng, level):
    # Opposed pairs on a woody tip. A thin turned rim gives each blade an
    # underside. Preserve a pale central rib even when the sun is behind it.
    twigs.tube([base, (base + tip) * 0.5 + UP * 0.008, tip], [0.008, 0.005, 0.0016], [0.56, 0.43, 0.31], 3, caps=False)
    a0 = math.atan2(*(tip - base)[1::-1])
    for j in range(6):
        a = a0 + (1 if j % 2 else -1) * (1.3 - 0.17 * j) + rng.normal(0, 0.19)
        t = 0.66 + 0.139 * (j // 2) + 0.012 * (j % 2)
        p = (1 - t) * base + t * tip + UP * (0.008 * (1 - abs(2 * t - 1)))
        long = unit(a) + UP * rng.uniform(-0.31, 0.6)
        cross = unit(a + math.pi / 2) + UP * rng.uniform(-0.52, 0.46)
        length = rng.uniform(0.081, 0.122) / np.linalg.norm(long)
        colour = srgb(rng.choice(["465921", "4d6425", "687a2d", "384e19", "879436"]))
        rows = []
        tint = []
        width = rng.uniform(0.187, 0.242)
        bend = rng.uniform(0.23, 0.73)
        for u in np.linspace(0, 1, 8):
            c = p + long * length * u + UP * (bend * u * (1 - u) * length)
            r = length * width * (0.026 + math.sin(u * math.pi) ** 0.74) * rng.uniform(0.94, 1.04)
            twist = 0.46 * math.sin(a * 3) * (u - 0.5)
            left = c - r * cross + UP * r * (0.13 + twist)
            right = c + cross * r + UP * r * (0.08 - twist)
            # One closed section, with actual thickness at the cut edge.
            rows.append(
                [
                    left,
                    c - cross * 0.001,
                    c + cross * 0.001,
                    right,
                    right - UP * 0.00091,
                    c - UP * 0.0012,
                    left - UP * 0.00091,
                    left,
                ]
            )
            light = 1 + 0.33 * u + rng.uniform(-0.09, 0.09)
            tint.append(np.array([1.08, 1.19, 1.21, 1.02, 1.27, 1.42, 1.29, 1.08])[:, None] * colour * light)
        if not level:
            # Six sections keep the turned edge. Spend the saved triangles
            # on the forks, which stand out in silhouette from the path.
            ids = [0, 1, 3, 5, 6, 7]
            cols = range(8)
        else:
            # Retain the blade tips and branch shadows. Drop the turned rim.
            ids = [0, 2, 5, 7] if level == 1 else [0, 4, 7]
            cols = [0, 1, 3] if level == 1 else [0, 3]
        rows = np.asarray(rows)[ids][:, cols]
        tint = np.asarray(tint)[ids][:, cols]
        across = np.array([-1, -0.044, 0.044, 1, 1, 0, -1, -1])[cols]
        leaves.grid(rows[:, ::-1], tint[:, ::-1], blades.veins(rows, j, across[::-1]))


def near_sprays(bark, green, level, boughs):
    """Shoots and leaves along the outer half of each bough that frames the gable. Preserve pairs of 6–12 cm blades.

    The boughs themselves are in their trees' skins. `boughs` are their middles, in the order of BOUGHS.
    """
    rng = np.random.default_rng(150)
    b, leaves = Batch(), Batch()
    for (_, end), line in zip(BOUGHS, boughs):
        if end[1] > 10:
            b.make("gable spray stems", bark)
            leaves.make("gable spray leaves", green)
            b, leaves = Batch(), Batch()
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        for i in range(14):
            at = along[-1] * (0.5 + 0.5 * rng.uniform(0.06, 1.0))
            branch = np.array([np.interp(at, along, line[:, k]) for k in range(3)])
            angle = rng.uniform(-1.3, 1.3)
            tip = branch + unit(angle) * rng.uniform(0.27, 0.64) + UP * rng.uniform(-0.38, 0.43)
            bend = branch * 0.52 + tip * 0.48 + UP * 0.039
            b.tube([branch, bend, tip], [0.017, 0.009, 0.004], [0.42, 0.32, 0.27], 4, caps=False)
            for k in range(6):
                a = k * 2.4 + i
                p = tip + unit(a) * rng.uniform(0.09, 0.25) + UP * rng.uniform(-0.144, 0.234)
                start = tip + (bend - tip) * (k % 3) * 0.34
                if level == 0 and p[2] < 2.95:  # Within reach of the eye, a twig bends.
                    elbow = (start + p) * 0.5 + unit(a + 1.8) * 0.012 + UP * 0.012
                    b.tube([start, elbow, p], [0.006, 0.0038, 0.0018], [0.32, 0.24, 0.17], 3, caps=False)
                else:
                    b.tube([start, p], [0.005, 0.0018], [0.32, 0.24, 0.17], 3, caps=False)
                spray(leaves, p, a, 0.642, level, rng, count=8, veined=True, foreground=end[1] < 7 and p[2] < 2.95)
    b.make("rear spray stems", bark)
    leaves.make("rear spray leaves", green)


# Trees that stand in the creek are wet to their first limbs, and darker for it.
CREEK, SHOOT = np.array([0.43, 0.36, 0.28]), np.array([0.38, 0.29, 0.21])


def wood(points, widths, step=0.08, crook=None, **more):
    """A branch through `points`, as thick at each as `widths` says, that bends without corners.

    With `crook` it also turns a little at every pair of leaves it ever dropped, each limb in its own way.
    """
    import mangrove
    from place.limbs import Branch

    points = np.asarray(points, float)
    line = spline(points, step) if crook is None else mangrove.crooked(points, crook, step)
    reach = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    return Branch(line, np.interp(along * reach[-1] / along[-1], reach, widths), **more)


def nearest(branch, point):
    return float(branch.along[np.argmin(np.linalg.norm(branch.path - point, axis=1))])


def mooring_limb(fork, bark, green, level):
    """A low, rooted limb over the deep water beyond the hull. It is one skin with the two roots it has dropped."""
    import mangrove
    from place.habit import DETAIL, lumps
    from place.limbs import Side, Skin

    detail = min(3, level + 1)
    skin, leaves = Skin(DETAIL[detail], lambda p: 0.4 * lumps(p)), Batch()
    path = np.array(
        [
            fork,
            [8.95, 26.94, 1.14],
            [8.36, 26.58, 1.58],
            [7.37, 26.46, 1.77],
            [6.46, 25.98, 1.59],
            [5.79, 25.81, 1.76],
            [4.86, 25.17, 2.28],
            [4.02, 25.02, 2.21],
            [3.14, 24.73, 2.04],
            [2.74, 24.42, 1.49],
            [2.24, 24.28, 1.19],
        ]
    )
    girth = [0.15, 0.128, 0.116, 0.098, 0.108, 0.087, 0.068, 0.047, 0.039, 0.023, 0.011]
    limb = wood(path, girth, crook=5, tint=CREEK)
    # The second root must arch east of the low sun crossing the long
    # canoe before turning down. At y = 25 the last ray clears x = 7.13.
    for i, side in [(3, 1), (4, -1)]:
        arch = path[i] + np.array(
            [
                [0.86, 0.57 * side, -0.26],
                [1.09, 0.81 * side, -0.62],
                [1.18, 0.96 * side, -1.12],
                [1.11, 0.93 * side, -1.67],
                [1.17, 1.06 * side, -2.21],
                [1.43, 1.19 * side, -3.62],
            ]
        )
        # It comes through the bark on the limb's flank, then arches as a root does.
        s = nearest(limb, path[i])
        start = limb.at(s)
        clear = start + mangrove.leave(limb, s, arch[0], 1.8) * 0.3
        root = wood([start, clear, *arch], [0.079, 0.077, 0.071, 0.062, 0.058, 0.045, 0.036, 0.027], even=True)
        root.tint = CREEK * 0.86
        limb.kids.append(Side(s, root))
    rng = np.random.default_rng(131)
    for i, count in [(3, 2), (5, 3), (6, 2), (8, 5), (10, 4)]:
        for j in range(count):
            offset = np.array(
                [rng.uniform(-0.27, 0.29), (j % 2 * 2 - 1) * rng.uniform(0.12, 0.55), rng.uniform(-0.16, 0.39)]
            )
            if i == 8 and j == 3:
                offset[1] = 0.77
            # Shoots stand a hand apart along the limb, and clear of the root at its third bend.
            s = nearest(limb, path[i]) + 0.16 * (j - (count - 1) / 2) + (0.5 if i == 3 else 0)
            start = limb.at(min(s, limb.length - 0.03))
            tip = start + offset
            shoot = [start, start + offset * 0.57 + UP * 0.067, tip]
            if j == 0 and detail < 2 and limb.width(s) > 0.06:
                limb.kids.append(Side(s, wood(shoot, [0.021, 0.013, 0.006], tint=SHOOT)))
            else:
                skin.twig(shoot, 0.014, SHOOT, blunt=level == 0)
            for k in range(4):
                angle = 2.4 * k + j
                bud = tip + unit(angle) * rng.uniform(0.09, 0.243) + UP * rng.uniform(-0.18, 0.117)
                if detail < 3:
                    skin.twig([tip, bud], 0.005, SHOOT, 1.3)
                spray(leaves, bud, angle, 1.47, min(3, level + 1), rng, count=7)
    skin.grow(limb, mangrove.waist(skin, limb, detail), 0)
    mangrove.stain(skin, WATER)
    skin.make("rooted limb", bark)
    leaves.make("mooring leaves", green)


def reflections(island, bark, green, level):
    """Leaning limbs from the two outer trees at the second mooring. Each is one skin with its thicker shoots."""
    import mangrove
    from place.habit import DETAIL, lumps
    from place.limbs import Side, Skin

    rng = np.random.default_rng(311)
    detail = min(3, level + 1)
    skin, blades = Skin(DETAIL[detail], lambda p: 0.4 * lumps(p)), Batch()
    # The island leader rises clear of the low light on the overturned
    # hull before bending over the berth. Its gaps reflect in both prints.
    west = [
        island,
        [-3.93, 32.61, 2.22],
        [-3.78, 32.25, 3.49],
        [-3.22, 31.7, 3.86],
        [-1.93, 30.21, 3.98],
        [-0.94, 27.17, 4.12],
    ]
    east = [[9.48, 27.11, 1.13], [7.77, 28.32, 2.39], [5.85, 29.68, 2.69]]
    for crook, path in enumerate((west, east)):
        limb = wood(path, np.linspace(0.136, 0.022, len(path)), crook=crook, tint=CREEK)
        elbow = nearest(limb, path[-2])
        joined = []
        for k in range(22):
            s = elbow + rng.uniform(0.26, 1) * (limb.length - elbow)
            p = limb.at(s)
            a = k * 2.4
            q = p + unit(a) * rng.uniform(0.39, 0.97) + UP * rng.uniform(-0.46, 0.58)
            # Half a metre of limb has room for one shoot in its skin. The rest stand on it.
            w = limb.width(s)
            if detail < 2 and w > 0.03 and all(abs(s - other) > 0.5 for other in joined):
                joined.append(s)
                shoot = wood([p, (p + q) / 2 + UP * 0.03, q], [min(0.028, 0.7 * w), 0.014, 0.007], tint=SHOOT)
                limb.kids.append(Side(s, shoot))
            elif detail < 3:
                skin.twig([p, (p + q) / 2 + UP * 0.03, q], 0.016, SHOOT)
            for i in range(7):
                v = q + unit(i * 2.4) * rng.uniform(0.16, 0.48) + UP * rng.uniform(-0.27, 0.34)
                if detail < 2:
                    skin.twig([q, v], 0.006, SHOOT, 1.3)
                spray(blades, v, a, 1.48, min(3, level + 2), rng, count=6)
        skin.grow(limb, mangrove.waist(skin, limb, detail), 0)
    skin.make("low branches at the mooring", bark)
    blades.make("low crowns at the mooring", green)
