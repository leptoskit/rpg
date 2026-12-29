"""A pair of open gables, crossed poles, bound joints and split palm courses."""

import math

import blades
import bpy
import numpy as np
from kit import srgb
from layout import FRONT
from place.geometry import Batch, link, unit
from place.materials import BARK, material
from place.palm import mat_of_leaves, pole, wrap


def roof(out, level):
    timber, ropes = Batch(), Batch()
    rng = np.random.default_rng(75)
    # Keep the main frame. At a five-degree sun even a slight change
    # in the bend of a post moves its shadow across the path.
    for y in (6.16, 9.55):
        for x, z, r in [(-2.60, 1.94, 0.059), (FRONT[0], 3.47, 0.072), (-0.37, 2.21, 0.052)]:
            pole(timber, (x, y, -0.085), (x - 0.057, y + 0.022, z), r, rng, 0)
            wrap(ropes, (x - 0.041, y, 1.867), r + 0.009, level, 4 if level < 2 else 2)
        pole(timber, (-2.93, y + 0.052, 1.925), (-0.22, y + 0.052, 1.772), 0.053, rng, 0)
        pole(timber, (-2.33, y + 0.041, 2.68), (-0.49, y + 0.04, 2.54), 0.039, rng, 0)
        wrap(ropes, (-1.233, y + 0.011, 2.6), 0.077, level, 3)
        for x in (-3.35, 0.11):
            pole(timber, (-1.24, y - 0.072, 3.31), (x, y - 0.072, 1.72), 0.044, rng, 0)
    for x, z in [(-1.23, 3.33), (-2.67, 1.925), (-0.36, 2.19)]:
        pole(timber, (x, 5.77, z), (x - 0.026, 9.96, z - 0.04), 0.047, rng, 0)
    fiber = material("twisted raffia", rough=0.79)
    straw = blades.material(out, "dried palm", rough=0.77)
    sources = [mat_of_leaves(rng, level, i).make(f"leaflets_{i}", straw) for i in range(24)]
    # The number of vertices per pole or leaflet must never move a bundle.
    placement = np.random.default_rng(1575)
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
            lining.grid(strip, c * rng.uniform(0.7, 1.2), blades.straw_uv(strip, int(q * 100)))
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
        lining.grid(folds, [0.21, 0.124, 0.051], blades.straw_uv(folds, 0, 16))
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
            lining.grid(
                rows, rng.uniform(0.14, 0.34) * np.array([0.8, 0.54, 0.26]), blades.straw_uv(rows, int(y * 100))
            )
        for y in np.linspace(5.77, 10.25, 9):
            pole(timber, (x0, y, 3.245), (x0 + side * reach, y, 1.729), 0.038, rng, level)
        courses = 14
        for j in range(courses):
            t = j / courses
            x = x0 + side * reach * t
            z = 3.51 - 1.57 * t
            pole(timber, (x, 5.81, z - 0.193), (x, 10.38, z - 0.225), 0.021, rng, level)
            for k, y in enumerate(np.linspace(5.75, 10.29, 16)):
                index = int(placement.integers(0, len(sources)))
                obj = link("palm course", sources[index].data)
                sag = 0.052 * math.sin((y - 5.86) * 0.76)
                obj.location = (
                    x - 0.49 * (y - 6.16) + placement.uniform(-0.018, 0.018) * side,
                    y + placement.uniform(-0.026, 0.026),
                    z - sag + placement.uniform(-0.014, 0.014),
                )
                obj.rotation_euler = (
                    -math.atan2(1.57, reach) + placement.uniform(-0.058, 0.058),
                    placement.uniform(-0.064, 0.064),
                    -side * math.pi / 2 + placement.uniform(-0.07, 0.07),
                )
                obj.scale = (placement.uniform(1.0, 1.17), placement.uniform(0.97, 1.26), 1)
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
            # Stagger the tied ends as well as the loose tips.
            stagger = 0.083 * math.sin(103 * t + side) + 0.031 * math.sin(741 * t)
            z += stagger
            tip = rng.uniform(0.15, 0.395) + 0.61 * stagger
            width = rng.uniform(0.009, 0.024) * (level + 1)
            rows = []
            for q in np.linspace(0, 1, 6):
                p = np.array([x + side * tip * 0.45 * q, y - 0.153 * q, z - tip * (0.49 * q + 0.71 * q * q)])
                taper = 1 - 0.94 * q**3
                roll = q * math.sin(761 * t) * 1.25
                v = np.array([width * math.cos(roll), width * math.sin(roll), 0.007]) * taper
                p += [0.022 * math.sin(t * 487) * q**2, 0, 0.039 * math.cos(t * 314) * q**3]
                rows.append([p - v, p - np.array([0, 0.008, 0.003]) * taper, p + v])
            tint = srgb(rng.choice(["967248", "ad8859", "765432", "cda36c", "644326"])) * rng.uniform(0.72, 1.24)
            if level == 0:
                # Curl the cut ends over the top batten. A few of the
                # fibres peel a little way clear of the main strip.
                rows.insert(0, np.array(rows[0]) + [-side * 0.032, 0.083, -0.037])
                if math.sin(t * 197) > 0:
                    thread = np.array(rows[2:])[:, :2]
                    u = np.linspace(0, 1, len(thread))[:, None]
                    thread[:, 1] = thread[:, 0] * 0.87 + thread[:, 1] * 0.13
                    thread += (u**2 * [0.028 * math.sin(t * 529), -0.018, -0.074])[:, None]
                    verge.grid(thread, tint * 0.81, blades.straw_uv(thread, int(t * 93)))
            verge.grid(
                rows, tint * np.linspace(0.48, 1.1, len(rows))[:, None, None], blades.straw_uv(rows, int(t * 741))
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
                1.999 + placement.uniform(-0.041, 0.032),
            )
            fringe.rotation_euler = (-1.197 + placement.uniform(-0.16, 0.18), 0.02 * math.sin(i), -side * math.pi / 2)
            fringe.scale = (1.10, placement.uniform(0.63, 0.95), 1)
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


def sweepings(bank):
    rng = np.random.default_rng(471)
    chips = Batch()
    n = 108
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
    xy = rng.uniform([-3.7, 2.55], [1.9, 7.25], (48, 2))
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
    leaves.make("fallen leaves", material("dry litter"))
