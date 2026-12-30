"""Prop roots at the creek, branch-tip rosettes and oil palms behind them."""

import math

import bpy
import numpy as np
import stilt
from kit import smoothstep, srgb
from layout import WATER
from place import blades, plants
from place.geometry import Batch, link, unit
from place.materials import BARK, material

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


def tree(seed, lod, close=False, *, distant=False, veined=False, bank_level=None, old=False):
    b, leaves = Batch(), Batch()
    rng = np.random.default_rng(seed)
    bark = np.array([0.40, 0.35, 0.29])
    buds = []
    if old:
        stilt.roots(b, seed, bank_level)
    elif bank_level is not None:
        # On dry ground the low forks stand on a fluted tree base.
        for k in range(7):
            direction = unit(2.4 * k + seed)
            b.tube(
                [UP * 0.72, direction * 0.34 + UP * 0.31, direction * 0.92 - UP * 0.27],
                [0.13, 0.14, 0.024],
                [0.58, 0.50, 0.38],
                7,
                rough=0.11,
                caps=False,
            )
    count = 0 if bank_level is not None else [13, 9, 6, 4][lod]
    for i in range(count):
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
    if bank_level is None:
        b.tube(stem, [0.12, 0.235, 0.21, 0.147, 0.06], bark, 5 if distant else 9, rough=0.06, caps=lod < 2)
    else:
        # Start below the swept clay. End at the uppermost fork.
        axis = np.vstack([[0, 0, -0.38], [0.04, -0.03, 0.45], stem[:-1]])
        b.tube(axis, [0.43, 0.34, 0.31, 0.28, 0.19, 0.094], bark, 14 if bank_level == 0 else 8, rough=0.117)
    # Fewer roots and leaves must not move the scaffold of the crown.
    branches = np.random.default_rng(seed + 181)
    for i in range([12, 10, 8, 7][lod]):
        a = i * 2.4
        base = stem[1 + i % 3]
        tip = base + unit(a) * branches.uniform(1.15, 2.7) + UP * branches.uniform(0.62, 1.64)
        mid = base * 0.48 + tip * 0.52 + unit(a + 1.5) * 0.32 + UP * 0.12
        if bank_level is not None:
            collar = base + 0.26 * (mid - base) + 0.069 * UP
            b.tube(
                [base - UP * 0.14, collar, mid, tip],
                [0.194, 0.133, 0.086, 0.019],
                bark,
                8 if not bank_level else 5,
                rough=0.11,
            )
        else:
            b.tube([base, mid, tip], [0.125, 0.088, 0.023], bark, 3 if distant else 5, caps=lod < 2)
        for j in range([5, 4, 4, 3][lod]):
            fork = a + j * 2.4
            start = mid * 0.55 + tip * 0.45 if j % 2 else tip
            tips = np.random.default_rng([seed, i, j])
            p = start + unit(fork) * tips.uniform(0.41, 1.08) + UP * tips.uniform(-0.56, 0.84)
            b.tube([start, p], [0.036, 0.012], bark, 3 if distant else 4, caps=False)
            if bank_level is not None:
                buds.append(p)
                for k in range((11, 7, 5, 3)[bank_level]):
                    az = k * 2.4 + fork
                    q = p + unit(az) * tips.uniform(0.028, 0.39) + UP * tips.uniform(-0.24, 0.33)
                    side = unit(az + math.pi / 2) * 0.007
                    b.grid([[p - side, p + side], [q - side * 0.24, q + side * 0.24]], bark)
                    buds.append(q)
                continue
            for k in range([4, 3, 2, 2][lod]):
                q = p + unit(k * 2.4 + a) * tips.uniform(0.06, 0.51) + UP * tips.uniform(-0.24, 0.43)
                if lod <= 1:
                    b.tube([p, q], [0.013, 0.004], bark, 3, caps=False)
                else:
                    # A tapered, two-sided twig keeps distant sprays attached.
                    side = unit(k * 2.4 + a + math.pi / 2)
                    b.grid([[p - side * 0.012, p + side * 0.012], [q - side * 0.004, q + side * 0.004]], bark)
                size = 0.69 if close else [1.29, 1.69, 3.15, 6.08][lod]
                spray(leaves, q, fork, size, lod, rng, count=4 if distant else None, veined=veined)
    if buds:
        leaves = stilt.crown(buds, seed, bank_level)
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
        b.tube(curve, np.linspace(0.075, 0.009, len(t)), [0.45, 0.39, 0.21], 4, caps=False)
        for j, p in enumerate(curve[1:]):
            for way in (-1, 1):
                width = (0.59 - 0.46 * t[j]) * way
                end = p + unit(a + 1.56) * width + unit(a) * 0.29 - UP * 0.7
                f.grid(
                    [[p, p + unit(a) * 0.24], [end, end + unit(a) * 0.092]], srgb("4c6024") * colour.uniform(0.6, 1.23)
                )
    return b, f


def seedlings(bark, green, level, land, mangoes):
    """A clutch of young mangroves just inside the first painter."""
    stems, leaves = Batch(), Batch()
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
        stems.tube([base - UP * 0.03, bend, tip], [0.011, 0.006, 0.003], [0.58, 0.38, 0.14], 4, caps=False)
        spray(leaves, tip, angle, 0.62, level, rng, count=6, veined=True)
        if height > 0.16 and level < 2:
            shoot = bend + unit(angle - 1.67) * 0.062 + UP * 0.039
            stems.tube([bend, shoot], [0.004, 0.002], [0.42, 0.36, 0.19], 3, caps=False)
            spray(leaves, shoot, angle + 1.1, 0.53, level, rng, count=4, veined=True)
    # Tangled surface roots follow the clay instead of floating over the depressions.
    for index, (x, y) in enumerate([(-6.61, 13.6), (-8.62, 15.11), (-6.86, 12.02), (-9.66, 18.2), (-9.72, 21.29)]):
        root_rng = np.random.default_rng([1282, index])
        # A bush mango's roots carry on from its own buttresses.
        flare = mangoes.get(index, [])
        for k in range(9 // (level + 1)):
            a, start, girth, tint = k * 2.4, np.array([x, y, land(x, y)]), 0.044, np.array([0.72, 0.59, 0.43])
            if k < len(flare):
                start, way, girth = flare[k]
                a = math.atan2(way[1], way[0])
            t = np.linspace(0, 1, 10 if level == 0 else 7)
            if k < len(flare):
                # Leave the pale root before taking the colour of the wet ground.
                tint = tint + ([0.80, 0.72, 0.62] * (1 - smoothstep(0.05, 0.6, t))[:, None])[:, None]
                girth = girth * (0.35 + 0.65 * smoothstep(0, 0.16, t))
            v = unit(a)[:2] * root_rng.uniform(1.39, 2.28) * (0.8 if k < len(flare) else 1)
            xy = start[:2] + t[:, None] * v + unit(a + 1.57)[:2] * (np.sin(9 * t + k) * t * 0.104)[:, None]
            heights = np.array([land(u, v) for u, v in xy])
            z = heights + 0.013 * np.sin(11 * t + k) - 0.009 - 0.039 * t**5
            z += (start[2] - 0.03 - z) * (1 - smoothstep(0, 0.28, t)) * (k < len(flare))
            stems.tube(
                np.column_stack([xy, z]),
                girth * (1 - t) + 0.012,
                tint,
                7 if not level else 6,
                caps=False,
                rough=0.13,
            )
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
            stems.tube(
                [p, (p + top) * 0.5 + unit(i + 1) * 0.049, top],
                [0.009, 0.006, 0.002],
                [0.82, 0.67, 0.43],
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
    stems.make("young mangroves", bark)
    leaves.make("young mangrove leaves", green)


def forest(out, level, bank_mesh):
    import horizon
    import mango

    land = bank_mesh.land
    rng = np.random.default_rng(270)
    bark = material("tidal bark", out, BARK)
    green = material("wax leaf", rough=0.29)
    stems, crowns, mangoes = {}, {}, {}

    def plant(x, y, scale, lod, oil=False, *, lean=0, shoulder=None):
        lod = min(3, lod + level)
        variant = int(rng.integers(0, 3))
        rot = rng.uniform(-math.pi, math.pi)
        size = (scale, scale, scale * rng.uniform(0.8, 1.16))
        rise = min(2.8, max(0, (y - 105) * 0.1))
        z = WATER + rise + (0.34 if oil else -0.08 * (variant + 1))
        if shoulder is not None:
            # The same low forks as the trees beside the canoe. Vary the
            # lean independently of the view and set each foot in the clay.
            z = land(x, y) - 0.16
            size = (scale, scale, scale * (0.94 + 0.12 * math.sin(shoulder * 1.38)))
            lean = 0.18 * math.sin(1.45 * shoulder + 0.26)
        if shoulder in (3, 5, 8):
            sources = fruit_tree
            z += 0.11
        else:
            if shoulder is None:
                key = ("oil" if oil else "creek", lod, variant)
            else:
                key = ("log" if shoulder == 11 else "shoulder", min(3, 1 + level), shoulder % 2)
            if key not in crowns:
                seed = 89 + key[2]
                if oil:
                    wood, leaves = palm(seed, lod)
                elif shoulder is not None:
                    wood, leaves = tree(
                        694 + key[2] + int(shoulder == 11) * 5, key[1], bank_level=level, old=shoulder == 11
                    )
                    for batch in (wood, leaves):
                        points = np.asarray(batch.v)
                        batch.v = points + np.maximum(points[:, 2:3] - 0.81, 0) * [
                            0.14,
                            0.32 if shoulder == 11 else 0.47,
                            -0.073,
                        ]
                else:
                    wood, leaves = tree(seed, lod, distant=lod == 3)
                stems[key] = wood.make("roots", bark)
                crowns[key] = leaves.make("crown", living if shoulder is not None else green)
            sources = stems[key], crowns[key]
        for source in sources:
            o = link("oil palm" if oil else "mangrove", source.data)
            o.location = (x, y, z)
            o.rotation_euler.z = rot
            o.rotation_euler.y = lean
            o.scale = size
            if sources is fruit_tree:
                mangoes[{3: 1, 5: 3, 8: 4}[shoulder]] = list(mango.runners(np.array(o.matrix_basis), land))
        return np.array(o.location) + np.array(o.rotation_euler.to_matrix()) @ (FORK * size)

    living = blades.material(out, "gable leaves", 0.37)
    grove = plants.Grove(out, level, bark=bark)
    original = set(bpy.context.scene.objects)
    fruit_tree = mango.grow(out, level, horizon.foot(-6.7, -5.13), grove.green, living)
    for obj in set(bpy.context.scene.objects) - original:
        obj["extension"] = True
    near_sprays(bark, living, level)
    for i in range(10):
        y = 5.84 + i * 3.09
        plant(
            -6.07 - 0.075 * y - (2.2 if y > 13 else 0) + rng.normal(0, 0.37),
            y,
            rng.uniform(0.74, 0.96),
            0 if i < 2 else (1 if i < 4 else 2),
            shoulder=i,
        )
    seedlings(bark, living, level, land, mangoes)
    plant(-6.34, 9.14, 0.89, 1, shoulder=10)
    plant(-6.61, 13.6, 0.82, 1, shoulder=11)
    for i in range(12):
        y = 15 + i * 2.35
        plant(10.9 + 0.105 * y + rng.normal(0, 1.2), y, rng.uniform(0.6, 0.99), 2 if y > 22 else 1)
    plant(11.4, 19.32, 0.76, 0)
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
    for obj in (*stems.values(), *crowns.values()):
        bpy.data.objects.remove(obj, do_unlink=True)


def overhang(out, level):
    """One leaning tree by the left gable, with a low spray over the light."""
    wood = Batch()
    leaves = Batch()
    rng = np.random.default_rng(761)
    path = np.array(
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
    # Preserve every fork, bending the leader midway between successive buds.
    leader = np.empty((2 * len(path) - 1, 3))
    leader[::2] = path
    leader[1::2] = 0.5 * (path[1:] + path[:-1])
    leader[1::2] += np.sin(np.arange(len(path) - 1)[:, None] * 2.7 + 1.2) * [0.022, -0.038, 0.054]
    wood.tube(leader, np.geomspace(0.24, 0.013, len(leader)), [0.51, 0.46, 0.39], 6 if level else 10, rough=0.055)
    bark = material("branch bark", out, BARK)
    wood.make("overhanging branch", bark)
    wood = Batch()
    for i in range(3, len(path)):
        for side in (-1, 1):
            root = path[i]
            reach = np.array([rng.uniform(0.13, 0.47), side * rng.uniform(0.24, 0.78), rng.uniform(-0.19, 0.38)])
            # A tapering lateral rises out of the limb. Shoot pairs join
            # successive nodes instead of radiating from a single elbow.
            u = np.linspace(0, 1, 7)[:, None]
            bend = [0.038 * side, -0.028, -0.048 if i == len(path) - 1 else 0.046]
            curve = root + u * reach + np.sin(u * math.pi) * bend
            thick = (0.037 - 0.003 * i) * (1 - 0.79 * u[:, 0])
            wood.tube(curve, thick, [0.52, 0.43, 0.31], 4 if level else 6)
            for j in range(6):
                tip = curve[j + 1]
                a = j * 2.4 + 0.71 * i
                end = tip + unit(a) * rng.uniform(0.17, 0.33) + UP * rng.uniform(-0.14, 0.21)
                rosette(wood, leaves, tip, end, rng, level)
    wood.make("overhanging forks", bark)
    leaves.make("overhanging leaves", blades.material(out, "creek leaves", 0.35))


def rosette(twigs, leaves, base, tip, rng, level):
    # Opposed pairs on a woody tip. A thin turned rim gives each blade an
    # underside. Preserve a pale central rib even when the sun is behind it.
    twigs.tube([base, (base + tip) * 0.5 + UP * 0.008, tip], [0.008, 0.005, 0.0016], [0.56, 0.43, 0.31], 5)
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


def near_sprays(bark, green, level):
    """Low branches that frame the gable. Preserve pairs of 6–12 cm blades."""
    rng = np.random.default_rng(150)
    b, leaves = Batch(), Batch()
    for base, end in [
        ((-5.34, 4.43, 1.31), (-2.21, 5.86, 3.23)),
        ((-4.93, 4.34, 2.79), (-2.35, 4.68, 2.16)),
        ((-6.34, 9.14, 1.7), (-1.59, 10.63, 2.84)),
        ((-6.34, 9.14, 1.94), (-2.7, 9.72, 1.82)),
    ]:
        start = np.array(base)
        finish = np.array(end)
        if end[1] > 10:
            b.make("gable spray stems", bark)
            leaves.make("gable spray leaves", green)
            b, leaves = Batch(), Batch()
        mid = start * 0.51 + finish * 0.49 + UP * 0.37
        b.tube([start, mid, finish], [0.076, 0.051, 0.012], [0.51, 0.47, 0.38], 7, rough=0.079)
        for i in range(14):
            u = rng.uniform(0.06, 1.0)
            branch = mid + u * (finish - mid)
            angle = rng.uniform(-1.3, 1.3)
            tip = branch + unit(angle) * rng.uniform(0.27, 0.64) + UP * rng.uniform(-0.38, 0.43)
            bend = branch * 0.52 + tip * 0.48 + UP * 0.039
            b.tube([branch, bend, tip], [0.017, 0.009, 0.004], [0.42, 0.32, 0.27], 4, caps=False)
            for k in range(6):
                a = k * 2.4 + i
                p = tip + unit(a) * rng.uniform(0.09, 0.25) + UP * rng.uniform(-0.144, 0.234)
                start = tip + (bend - tip) * (k % 3) * 0.34
                if level == 0:
                    elbow = (start + p) * 0.5 + unit(a + 1.8) * 0.012 + UP * 0.012
                    b.tube([start, elbow, p], [0.006, 0.0038, 0.0018], [0.32, 0.24, 0.17], 3, caps=False)
                else:
                    b.tube([start, p], [0.005, 0.0018], [0.32, 0.24, 0.17], 3, caps=False)
                spray(leaves, p, a, 0.642, level, rng, count=8, veined=True, foreground=end[1] < 7 and p[2] < 2.95)
    b.make("rear spray stems", bark)
    leaves.make("rear spray leaves", green)


def mooring_limb(fork, bark, green, level):
    """A low, rooted limb over the deep water beyond the hull."""
    wood, leaves = Batch(), Batch()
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
    wood.tube(
        path,
        [0.15, 0.128, 0.116, 0.098, 0.108, 0.087, 0.068, 0.047, 0.039, 0.023, 0.011],
        [0.43, 0.34, 0.26],
        7,
        rough=0.084,
    )
    # The second root must arch east of the low sun crossing the long
    # canoe before turning down. At y = 25 the last ray clears x = 7.13.
    for i, side in [(3, 1), (4, -1)]:
        root = path[i] + np.array(
            [
                [0, 0, 0],
                [0.48, 0.21 * side, -0.062],
                [0.86, 0.57 * side, -0.26],
                [1.09, 0.81 * side, -0.62],
                [1.18, 0.96 * side, -1.12],
                [1.11, 0.93 * side, -1.67],
                [1.17, 1.06 * side, -2.21],
                [1.43, 1.19 * side, -3.62],
            ]
        )
        wood.tube(root, [0.079, 0.076, 0.071, 0.062, 0.058, 0.045, 0.036, 0.027], [0.34, 0.28, 0.205], 6)
    rng = np.random.default_rng(131)
    for i, count in [(3, 2), (5, 3), (6, 2), (8, 5), (10, 4)]:
        for j in range(count):
            offset = np.array(
                [rng.uniform(-0.27, 0.29), (j % 2 * 2 - 1) * rng.uniform(0.12, 0.55), rng.uniform(-0.16, 0.39)]
            )
            if i == 8 and j == 3:
                offset[1] = 0.77
            tip = path[i] + offset
            wood.tube([path[i], path[i] + offset * 0.57 + UP * 0.067, tip], [0.021, 0.013, 0.006], [0.4, 0.31, 0.19], 4)
            for k in range(4):
                angle = 2.4 * k + j
                bud = tip + unit(angle) * rng.uniform(0.09, 0.243) + UP * rng.uniform(-0.18, 0.117)
                wood.tube([tip, bud], [0.007, 0.002], [0.32, 0.24, 0.16], 3, caps=False)
                spray(leaves, bud, angle, 1.47, min(3, level + 1), rng, count=7)
    wood.make("rooted limb", bark)
    leaves.make("mooring leaves", green)


def reflections(island, bark, green, level):
    """Leaning limbs from the two outer trees at the second mooring."""
    rng = np.random.default_rng(311)
    stems, blades = Batch(), Batch()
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
    for path in (west, east):
        elbow, tip = np.array(path[-2:])
        stems.tube(path, np.linspace(0.136, 0.022, len(path)), [0.41, 0.36, 0.28], 6)
        for k in range(22):
            t = rng.uniform(0.26, 1)
            p = elbow * (1 - t) + tip * t
            a = k * 2.4
            q = p + unit(a) * rng.uniform(0.39, 0.97) + UP * rng.uniform(-0.46, 0.58)
            stems.tube([p, q], [0.032, 0.007], [0.37, 0.28, 0.22], 4, caps=False)
            for i in range(7):
                v = q + unit(i * 2.4) * rng.uniform(0.16, 0.48) + UP * rng.uniform(-0.27, 0.34)
                stems.tube([q, v], [0.009, 0.003], [0.31, 0.24, 0.18], 3, caps=False)
                spray(blades, v, a, 1.48, min(3, level + 2), rng, count=6)
    stems.make("low branches at the mooring", bark)
    blades.make("low crowns at the mooring", green)
