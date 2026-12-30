"""A pair of open gables, crossed poles, bound joints and split palm courses."""

import math
from itertools import pairwise

import bpy
import numpy as np
from kit import srgb
from layout import FRONT, GABLES, POSTS, SKEW
from mathutils.bvhtree import BVHTree
from place import blades, litter, occlusion
from place.geometry import Batch, link, unit
from place.materials import WOOD, material
from place.palm import folded_end, mat_of_leaves, wrap
from place.palm import pole as sapling


def pole(batch, start, end, radius, rng, level):
    """Keep the crooked sapling and its scars, with the rough outer bark stripped off."""
    first = len(batch.v)
    sapling(batch, start, end, radius, rng, level, tint=(1.19, 0.83, 0.54), peeled=True)
    # Run the fibres along the pole. Take a different strip from within the
    # board for each member, clear of the split on either side of the scan.
    x, y, z = start
    phase = 5.7 * x + 3.9 * y + 2.3 * z
    uv = np.asarray(batch.uv[first:])
    uv *= [0.234, 0.57]
    uv += [0.49 + 0.025 * math.sin(phase), math.cos(phase)]
    batch.uv[first:] = uv


def stripped(out):
    if wood := bpy.data.materials.get("stripped poles"):
        return wood
    wood = material("stripped poles", out, WOOD)
    normal = next(n for n in wood.node_tree.nodes if n.type == "NORMAL_MAP")
    normal.inputs["Strength"].default_value = 0.125
    return wood


def straw_visibility(courses):
    """One six-bundle sample for each master, excluding the frame and the rest of the roof."""
    bpy.context.view_layer.update()
    directions = list(occlusion.hemisphere(16))
    done = set()
    for slope in courses:
        for above, row in pairwise(slope):
            for k, obj in enumerate(row[1:-1], start=1):
                mesh = obj.data
                if mesh in done:
                    continue
                done.add(mesh)
                points, faces = [], []
                for neighbour in row[k - 1 : k + 2] + above[k - 1 : k + 2]:
                    start = len(points)
                    points.extend(neighbour.matrix_world @ v.co for v in neighbour.data.vertices)
                    faces.extend(tuple(start + i for i in f.vertices) for f in neighbour.data.polygons)
                tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
                normal = obj.matrix_world.to_3x3().inverted().transposed()
                visibility = np.ones(len(mesh.vertices))
                for i, vertex in enumerate(mesh.vertices):
                    n = (normal @ vertex.normal).normalized()
                    if not n.length_squared:
                        continue
                    p = obj.matrix_world @ vertex.co
                    u = n.orthogonal().normalized()
                    v = n.cross(u)
                    # Both faces share the ramp. Do not count the leaf itself
                    # where the ray starts, or anything beyond the local weave.
                    open_rays = 0
                    for x, y, z in directions:
                        for side in (-1, 1):
                            ray = x * u + y * v + side * z * n
                            open_rays += tree.ray_cast(p + 0.0005 * ray, ray, 0.2495)[0] is None
                    visibility[i] = open_rays / (2 * len(directions))
                occlusion.store(mesh, visibility)
    if len(done) != 24:
        raise ValueError("Each straw master needs a sample inside a complete course")


def roof(out, level, *, bake=False):
    timber, ropes = Batch(weld=True), Batch()
    rng = np.random.default_rng(75)
    # Keep the main frame. At a five-degree sun even a slight change
    # in the bend of a post moves its shadow across the path.
    for y in GABLES:
        # Keep three twisted strands in the foreground. At the rear gable
        # each winding projects to a single cord from the stool.
        binding = level if y == GABLES[0] else max(1, level)
        for x, z, r in POSTS:
            pole(timber, (x, y, -0.085), (x - 0.057, y + 0.022, z), r, rng, 0)
            wrap(ropes, (x - 0.041, y, 1.867), r + 0.009, binding, 4 if level < 2 else 2)
        pole(timber, (-2.93, y + 0.052, 1.925), (-0.22, y + 0.052, 1.772), 0.053, rng, 0)
        pole(timber, (-2.33, y + 0.041, 2.68), (-0.49, y + 0.04, 2.54), 0.039, rng, 0)
        wrap(ropes, (-1.233, y + 0.011, 2.6), 0.077, binding, 3)
        for x in (-3.35, 0.11):
            pole(timber, (-1.24, y - 0.072, 3.31), (x, y - 0.072, 1.72), 0.044, rng, 0)
    for x, z in [(-1.23, 3.33), (-2.67, 1.925), (-0.36, 2.19)]:
        pole(timber, (x, 5.77, z), (x - 0.026, 9.96, z - 0.04), 0.047, rng, 0)
    fiber = material("twisted raffia", rough=0.79)
    straw = blades.dried_palm(out)
    sources = [blades.weathered(mat_of_leaves(rng, level, i)).make(f"leaflets_{i}", straw) for i in range(24)]
    # The number of vertices per pole or leaflet must never move a bundle.
    placement = np.random.default_rng(1575)
    lining = Batch()
    slopes = []
    for side, reach in [(-1, 2.65), (1, 1.37)]:
        slope = []
        slopes.append(slope)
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
            row = []
            slope.append(row)
            t = j / courses
            x = x0 + side * reach * t
            z = 3.51 - 1.57 * t
            pole(timber, (x, 5.81, z - 0.193), (x, 10.38, z - 0.225), 0.021, rng, level)
            for k, y in enumerate(np.linspace(5.75, 10.29, 16)):
                index = int(placement.integers(0, len(sources)))
                obj = link("palm course", sources[index].data)
                row.append(obj)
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
            folded_end(verge, rng, level, t, side, (x, y, z))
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
        cover.rotation_euler = (-1.04 + 0.14 * math.sin(i * 7.2), 0.09 * math.cos(i), 0.16 * math.sin(i * 3.74))
        cover.scale = (1.18, 0.97 + 0.28 * math.sin(i * 1.91), 1)
    # Fold handfuls over the rear rake as well. They turn together under their own weight.
    for side, reach in [(-1, 2.65), (1, 1.37)]:
        for t in np.linspace(0.0, 1.02, 145 // (1 + level)):
            y = 10.39 + rng.uniform(-0.041, 0.088)
            x = -1.23 + side * reach * t - 0.49 * (y - 6.16)
            z = 3.51 - 1.57 * t + 0.024 * math.cos(t * 23)
            start = len(verge.v)
            folded_end(verge, rng, level, t, side, (x, y, z))
            points = np.array(verge.v[start:])
            drop = np.maximum(0, z - points[:, 2])
            points[:, 0] += drop * (0.31 * math.sin(34 * t) + 0.081)
            points[:, 1] = 2 * y - points[:, 1] + drop * 0.21
            points[:, 2] += drop * (0.21 * math.cos(26 * t) + 0.094)
            verge.v[start:] = points
    blades.weathered(verge).make("palm verge", straw)
    for o in sources:
        bpy.data.objects.remove(o, do_unlink=True)
    # The back gable sits to the left of the near one, opening the right soffit.
    for b in (timber, ropes):
        xyz = np.asarray(b.v)
        xyz[:, 0] -= SKEW * (xyz[:, 1] - FRONT[1])
        b.v = xyz
    x, y, z = timber.v.T
    wet = np.clip((0.115 + 0.019 * np.sin(41 * x + 76 * y) - z) / 0.091, 0, 1)
    timber.c = np.asarray(timber.c) * (1 - wet[:, None] * [0.53, 0.59, 0.57])
    blades.weathered(lining).make("palm undersides", straw)
    if bake:
        straw_visibility(slopes)
        occlusion.bake(("palm verge", "palm undersides"), radius=0.2495)
    timber.make("shelter", stripped(out))
    ropes.make("lashings", fiber)


def sweepings(bank, level):
    rng = np.random.default_rng(471)
    chips = Batch()
    # The adze throws most chips between the carver's feet. A few are
    # kicked towards the post or dragged out across the swept clay.
    piles = [
        rng.normal((-1.43, 5.39), (0.12, 0.09), (26, 2)),
        rng.normal((-1.79, 5.32), (0.09, 0.11), (16, 2)),
        rng.normal((-1.16, 4.86), (0.17, 0.09), (7, 2)),
        rng.uniform([-2.32, 4.43], [-0.49, 5.55], (10, 2)),
        rng.normal((-5.34, 17.42), (0.23, 0.13), (29, 2)),
        rng.normal((-4.95, 17.56), (0.28, 0.14), (13, 2)),
    ]
    for i, (x, y) in enumerate(np.concatenate(piles)):
        a = rng.uniform(0, 6.28)
        length = rng.choice([0.039, 0.086, 0.143], p=[0.36, 0.47, 0.17]) * rng.uniform(0.78, 1.16)
        u = unit(a) * length
        v = unit(a + math.pi / 2) * rng.uniform(0.006, 0.015)
        pressed = i % 5 == 0
        curl = length * (0.028 if pressed else rng.uniform(0.09, 0.19))
        rows = []
        for q in np.linspace(0, 1, 4 if pressed else [10, 7, 5, 4][level]):
            bend = max(0, q - 0.48) * 9.4
            along = q if pressed else min(q, 0.48) + 0.115 * math.sin(bend)
            center = [x, y, curl * (1 - math.cos(bend))] + u * (along - 0.35)
            across = v + [0, 0, 0.003 * math.sin(3 * q + i)]
            left, right = center + np.outer([-0.78, 1], across) * (1 - 0.53 * q)
            thickness = 0.0021 * (unit(a) * math.sin(bend) - [0, 0, math.cos(bend)])
            rows.append([right, left, left + thickness, right + thickness, right])
        points = np.asarray(rows)
        # Loose shavings bridge small hollows. The ones stepped on have
        # their flat end just below the local grade.
        rest = max(bank.land(px, py) - z for px, py, z in points.reshape(-1, 3))
        points[:, :, 2] += bank.land(x, y) - 0.0003 if pressed else rest + 0.0008
        tint = srgb("b27c47") * rng.uniform(0.56, 1.06) * (0.71 if pressed else 1)
        chips.grid(points, tint * np.array([0.89, 1, 0.49, 0.58, 0.89])[:, None])
    chips.make("adze curls", material("new fibres", rough=0.85))
    rng = np.random.default_rng(186)
    leaves = Batch()
    loose = rng.uniform([-3.7, 2.55], [1.9, 7.25], (32, 2))
    swept = litter.drift(578, 46, 0.16, [(-3.16, 4.26), (-2.22, 3.94), (-1.81, 3.88), (-1.14, 2.67)])
    for xy in np.concatenate((loose, swept)):
        litter.blade(leaves, rng, level, xy, bank.land, masked=True)
    leaves.make("fallen leaves", bpy.data.materials["spent leaves"])
