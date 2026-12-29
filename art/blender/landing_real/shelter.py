"""A pair of open gables, crossed poles, bound joints and split palm courses."""

import math

import bpy
import numpy as np
from geometry import Batch, link, unit
from kit import srgb
from layout import FRONT
from materials import BARK, material


def pole(batch, start, end, r, rng, level, tint=(0.87, 0.78, 0.64)):
    a, b = np.array(start), np.array(end)
    length = np.linalg.norm(b - a)
    count = max(5, int(length * 14 / (1 + level)))
    t = np.linspace(0, 1, count)
    middle = np.sin(t * np.pi)
    p = a + (b - a) * t[:, None] + np.outer(middle, rng.uniform(-0.022, 0.022, 3))
    p += np.outer(np.sin(3.5 * np.pi * t), rng.uniform(-0.008, 0.008, 3))
    radii = r * (1.07 - 0.17 * t + 0.039 * np.sin(t * 19) + rng.normal(0, 0.024, count))
    c = np.array(tint) * rng.uniform(0.78, 1.12)
    stain = np.clip((p[:, 2] - p[0, 2]) / 0.21, 0, 1) if b[2] > a[2] + 0.5 else t * 0 + 1
    batch.tube(
        p,
        radii,
        c * (0.125 + 0.875 * stain[:, None, None]) * (1 + 1.12 * np.exp(-(((p[:, 2:3, None] - 1.07) / 0.21) ** 2))),
        max(6, round(240 * r / (1 + level))),
        1.45,
        rough=0.043,
    )
    if level == 0 and length > 1.3 and r > 0.04:
        for i in rng.integers(2, count - 2, 3):
            angle = rng.uniform(0, 6.28)
            q = unit(angle) * r
            root = p[i] + q * 0.8
            batch.tube(
                [root, root + q * 0.33 + [0, 0, 0.018], root + q * 0.48 + [0, 0, 0.032]],
                [r * 0.42, r * 0.32, r * 0.19],
                c * 0.74,
                9,
                1.8,
                rough=0.1,
            )


def cable(batch, path, r, level, tint=(0.52, 0.35, 0.16)):
    p = np.asarray(path)
    if level:
        batch.tube(p, r, tint, 5)
        return
    axis = np.gradient(p, axis=0)
    axis /= np.linalg.norm(axis, axis=1, keepdims=True).clip(0.0001)
    # Choose a stable frame for a horizontal wrap or a suspended line.
    ref = [0, 0, 1] if abs(axis[:, 2]).max() < 0.94 else [1, 0, 0]
    u = np.cross(axis, ref)
    u /= np.linalg.norm(u, axis=1, keepdims=True).clip(0.0001)
    v = np.cross(axis, u)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    for strand in range(3):
        a = (s * 2 * np.pi / (r * 5.2) + strand * 2 * np.pi / 3)[:, None]
        line = p + r * 0.49 * (u * np.cos(a) + v * np.sin(a))
        batch.tube(line, r * 0.59, np.array(tint) * (0.88 + 0.095 * strand), 5)


def wrap(batch, at, r, level, turns=4, cord=0.010, skew=0.016):
    t = np.linspace(0, turns * 2 * np.pi, turns * (45 if not level else 13) + 1)
    p = np.column_stack(
        [(r + cord) * np.cos(t), (r + cord) * np.sin(t), (t / np.pi - turns) * cord + skew * np.cos(t + 0.5)]
    )
    cable(batch, p + at, cord, level)
    t = np.linspace(0, 2 * np.pi, 40 if not level else 13)
    cable(
        batch,
        np.column_stack([(r + cord * 2.45) * np.cos(t), (r + cord * 2.45) * np.sin(t), -r * 0.61 * np.cos(t)]) + at,
        cord,
        level,
    )


def split_tip(batch, points, colour, uv, seed):
    """Split the last handspan along the fold, keeping the original triangle count."""
    rng = np.random.default_rng(seed)
    root = len(points) - 3
    batch.grid(points[: root + 1], colour[: root + 1], uv[: root + 1])
    for half, sign in ((slice(0, 2), -1), (slice(1, 3), 1)):
        strip = points[root:, half].copy()
        # The halves shear apart, twist and usually break at different lengths.
        bend = rng.uniform(-0.035, 0.043)
        tip = rng.uniform(-0.061, 0.056)
        for i, f in enumerate((0.0, 0.37, 1.0)):
            strip[i] += [sign * f * 0.009, tip * f, bend * f * f]
            mid = strip[i].mean(axis=0)
            strip[i] = mid + (strip[i] - mid) * (1 - 0.93 * f)
        batch.grid(strip, colour[root:, half], uv[root:, half])


def mat_of_leaves(rng, level, variant):
    leaves = Batch()
    count = [18, 11, 5, 2][level]
    for i in range(count):
        x = 0.32 * ((i + rng.uniform(-0.34, 0.34)) / count - 0.5)
        width = rng.uniform(0.016, 0.025) * 30 / count
        length = rng.uniform(0.35, 0.49)
        split = rng.uniform(-0.014, 0.014)
        fall = rng.uniform(0.016, 0.058)
        roll = rng.uniform(-0.23, 0.23)
        t = np.linspace(0, 1, [5, 4, 3, 2][level])
        tint = srgb(rng.choice(["a69987", "cfb787", "bfbcb1", "debe87", "d6cfbd", "988b7b"])) * rng.uniform(0.74, 1.1)
        v = np.array([-1, 0, 1] if level < 2 else [-1, 1])
        tt, vv = np.meshgrid(t, v, indexing="ij")
        half = width * (1 - rng.uniform(0.05, 0.83) * tt**6)
        p = np.stack(
            [
                x + split * tt**2 + vv * half + np.sin(tt * 5 + i) * 0.003,
                tt * length + vv * rng.uniform(-0.023, 0.023) * tt**4,
                0.002 * np.sin(7 * tt + i)
                - fall * tt**4
                + roll * vv * half
                + (1 - abs(vv)) * 0.0032
                + rng.uniform(-0.008, 0.008),
            ],
            -1,
        )
        uv = np.stack([vv * width * 1.5 + rng.random(), tt * length * 0.81 + rng.random()], -1)
        colour = tint * (0.76 + 0.24 * tt[..., None]) * (1 + 0.12 * vv[..., None])
        if level < 2 and (i + variant) % 4:
            split_tip(leaves, p, colour, uv, 8820 + variant * 32 + i)
        else:
            p[-1] = p[-1].mean(axis=0) + 0.12 * (p[-1] - p[-1].mean(axis=0))
            leaves.grid(p, colour, uv)
    return leaves


def roof(out, level):
    timber, ropes = Batch(), Batch()
    rng = np.random.default_rng(75)
    for y in (6.16, 9.55):
        for x, z, r in [(-2.60, 1.94, 0.059), (FRONT[0], 3.47, 0.072), (-0.37, 2.21, 0.052)]:
            pole(timber, (x, y, -0.085), (x - 0.057, y + 0.022, z), r, rng, level)
            wrap(ropes, (x - 0.041, y, 1.867), r + 0.009, level, 4 if level < 2 else 2)
        pole(timber, (-2.93, y + 0.052, 1.925), (-0.22, y + 0.052, 1.772), 0.053, rng, level)
        pole(timber, (-2.33, y + 0.041, 2.68), (-0.49, y + 0.04, 2.54), 0.039, rng, level)
        wrap(ropes, (-1.233, y + 0.011, 2.6), 0.077, level, 3)
        for x in (-3.35, 0.11):
            pole(timber, (-1.24, y - 0.072, 3.31), (x, y - 0.072, 1.72), 0.044, rng, level)
    for x, z in [(-1.23, 3.33), (-2.67, 1.925), (-0.36, 2.19)]:
        pole(timber, (x, 5.77, z), (x - 0.026, 9.96, z - 0.04), 0.047, rng, level)
    fiber = material("twisted raffia", rough=0.79)
    straw = material("dried palm", rough=0.77, transmission=0.395)
    sources = [mat_of_leaves(rng, level, i).make(f"leaflets_{i}", straw) for i in range(24)]
    lining = Batch()
    for side, reach in [(-1, 2.65), (1, 1.37)]:
        x0 = -1.23
        # Packed butt ends. A continuous folded skirt behind the fine blades
        # stops the sun cutting through at the seams between neighbouring bundles.
        # Slender split leaves tied below the packed back. Each is unevenly
        # folded lengthwise, with the paler ridge facing into the shelter.
        for q in np.linspace(5.58, 10.47, 166 // (level + 1)):
            tip = rng.uniform(0.98, 1.055)
            strip = []
            for t in np.linspace(0.016, tip, 9):
                x = x0 + side * reach * t - 0.49 * (q - 6.16) + rng.uniform(-0.009, 0.009)
                z = 3.355 - 1.57 * t + rng.uniform(-0.018, 0.009)
                strip.append([[x, q - 0.019, z], [x - 0.011, q, z - 0.014], [x - 0.019, q + 0.018 * (level + 1), z]])
            c = srgb(rng.choice(["ac8454", "916431", "ceac74", "715234", "af8f68"]))
            lining.grid(strip, c * rng.uniform(0.7, 1.2))
        folds = []
        for t in np.linspace(-0.012, 1.018, 10):
            strip = []
            for k, q in enumerate(np.linspace(5.62, 10.51, 215 // (level + 1))):
                strip.append(
                    [
                        x0 + side * reach * t - 0.49 * (q - 6.16),
                        q,
                        3.452 - 1.57 * t - 0.043 * math.sin((q - 5.76) * 0.70) + 0.011 * math.cos(k * 2.4),
                    ]
                )
            folds.append(strip)
        lining.grid(folds, [0.21, 0.124, 0.051])
        # Bundled dry leaf bases below the loose overlapping courses.
        for y in np.linspace(5.55, 10.46, 84 // (level + 1)):
            rows = []
            for t in np.linspace(0, 0.958, 9):
                rows.append(
                    [
                        [x0 + side * reach * t - 0.49 * (q - 6.16), q, 3.377 - 1.57 * t + rng.uniform(-0.024, 0.024)]
                        for q in (y, y + 0.075 * (1 + level))
                    ]
                )
            lining.grid(rows, rng.uniform(0.14, 0.34) * np.array([0.8, 0.54, 0.26]))
        for y in np.linspace(5.77, 10.25, 9):
            pole(timber, (x0, y, 3.245), (x0 + side * reach, y, 1.729), 0.038, rng, level)
        courses = 14 if level < 2 else 10
        for j in range(courses):
            t = j / courses
            x = x0 + side * reach * t
            z = 3.51 - 1.57 * t
            pole(timber, (x, 5.81, z - 0.193), (x, 10.38, z - 0.225), 0.021, rng, level)
            for k, y in enumerate(np.linspace(5.75, 10.29, 16)):
                index = int(rng.integers(0, len(sources)))
                obj = link("palm course", sources[index].data)
                sag = 0.052 * math.sin((y - 5.86) * 0.76)
                obj.location = (
                    x - 0.49 * (y - 6.16) + rng.uniform(-0.018, 0.018) * side,
                    y + rng.uniform(-0.026, 0.026),
                    z - sag + rng.uniform(-0.014, 0.014),
                )
                obj.rotation_euler = (
                    -math.atan2(1.57, reach) + rng.uniform(-0.058, 0.058),
                    rng.uniform(-0.064, 0.064),
                    -side * math.pi / 2 + rng.uniform(-0.07, 0.07),
                )
                obj.scale = (rng.uniform(1.0, 1.17), rng.uniform(0.97, 1.26) if level < 2 else 1.4, 1)
    print(
        "thatch",
        len(sources),
        "masters",
        len(sources[0].data.polygons),
        "triangles each",
        courses * 32 + 40,
        "instances",
        flush=True,
    )
    # The cut rake is visible edge-on from the path. Short split ends fold
    # forward over the pole rather than terminating on a straight line.
    verge = Batch()
    for side, reach in ((-1, 2.65), (1, 1.37)):
        for t in np.linspace(0, 1.02, 185 // (level + 1)):
            y = rng.uniform(5.43, 5.66)
            x = -1.23 + side * reach * t - 0.49 * (y - 6.16)
            z = 3.53 - 1.57 * t + rng.uniform(-0.043, 0.036)
            tip = rng.uniform(0.11, 0.33)
            width = rng.uniform(0.012, 0.032) * (level + 1)
            rows = []
            for q in np.linspace(0, 1, 6):
                p = np.array([x + side * tip * 0.69 * q, y - 0.131 * q, z - tip * (0.54 * q + 0.54 * q * q)])
                taper = 1 - 0.965 * q**3
                v = np.array([width, 0.006, 0.007]) * taper
                p += [0.022 * math.sin(t * 487) * q**2, 0, 0.039 * math.cos(t * 314) * q**3]
                rows.append([p - v, p - np.array([0, 0.008, 0.003]) * taper, p + v])
            verge.grid(
                rows, srgb(rng.choice(["b8afa3", "cabfa8", "947c62", "c7ab7e", "716351"])) * rng.uniform(0.59, 1.12)
            )
    verge.make("palm verge", straw)
    # A last course hangs loose of the final batten. The cut ends turn
    # down, exposing their pale backs to the low sun.
    for side, reach in [(-1, 2.65), (1, 1.37)]:
        for i, y in enumerate(np.linspace(5.72, 10.31, 16)):
            fringe = link("eave fringe", sources[i].data)
            fringe.location = (
                -1.23 + side * (reach - 0.035) - 0.49 * (y - 6.16),
                y,
                1.999 + rng.uniform(-0.041, 0.032),
            )
            fringe.rotation_euler = (-1.197 + rng.uniform(-0.16, 0.18), 0.02 * math.sin(i), -side * math.pi / 2)
            fringe.scale = (1.10, rng.uniform(0.63, 0.95), 1)
    # Fold a final course over the back gable to shed wind-driven rain.
    for i, x in enumerate(np.linspace(-2.36, 0.02, 8)):
        cover = link("palm skirt", sources[i].data)
        cover.location = (x - 0.49 * (10.27 - 6.16), 10.27, 3.42 - abs(x + 1.23) * (1.08 if x > -1.23 else 0.59))
        cover.rotation_euler = (-1.31, 0.03 * math.cos(i), 0)
        cover.scale = (1.18, 1.17, 1)
    for o in sources:
        bpy.data.objects.remove(o, do_unlink=True)
    # The back gable sits to the left of the near one, opening the right soffit.
    for b in (timber, ropes):
        xyz = np.asarray(b.v)
        xyz[:, 0] -= 0.49 * (xyz[:, 1] - 6.16)
        b.v = xyz
    lining.make("palm undersides", straw)
    timber.make("shelter", material("pole bark", out, BARK))
    ropes.make("lashings", fiber)


def sweepings(bank, level):
    rng = np.random.default_rng(471)
    chips = Batch()
    n = 108 // (level + 1)
    a = rng.uniform(-2.45, -0.25, n)
    r = rng.uniform(0.11, 1.29, n)
    xy = np.column_stack([-1.52 + r * np.cos(a), 5.57 + r * np.sin(a)])
    z = bank.surface(xy)[0]
    for (x, y), h in zip(xy, z):
        a = rng.uniform(0, 6.28)
        u = unit(a) * rng.uniform(0.045, 0.153)
        v = unit(a + 1.57) * rng.uniform(0.006, 0.017)
        root = np.array([x, y, h + 0.003])
        curl = rng.uniform(0.006, 0.019)
        rows = []
        for q in np.linspace(0, 1, 10):
            bend = max(0, q - 0.65) * 13
            center = root + u * (min(q, 0.65) - 0.5 + 0.09 * math.sin(bend)) + [0, 0, curl * (1 - math.cos(bend))]
            rows.append(center + np.outer([-0.78, 1], v) * (1 - 0.63 * q))
        chips.grid(rows, srgb("dbb784") * rng.uniform(0.58, 1.36))
    chips.make("adze curls", material("new fibres"))
    leaves = Batch()
    xy = rng.uniform([-3.7, 2.55], [1.9, 7.25], (48 // (level + 1), 2))
    z = bank.surface(xy)[0]
    for (x, y), h in zip(xy, z):
        a = rng.uniform(0, 6.28)
        root = np.array([x, y, h + 0.002])
        u = unit(a) * rng.uniform(0.078, 0.174)
        v = unit(a + 1.57) * np.linalg.norm(u) * 0.23
        curl = rng.uniform(0.003, 0.011)
        p = []
        for t in np.linspace(0, 1, 7):
            center = root + u * (t - 0.5) + [0, 0, curl * (2 * t - 1) ** 2]
            side = v * (math.sin(t * math.pi) ** 0.7 + 0.02)
            p.append([center - side + [0, 0, 0.009], center, center + side + [0, 0, 0.014]])
        leaves.grid(p, srgb(rng.choice(["9f6724", "ba8d21", "705023", "cfab4c"])) * rng.uniform(0.48, 1.16))
    leaves.make("fallen leaves", material("dry litter", transmission=0.16))
