"""The Meeting Shed. Each part starts at the original survey marks."""

import math

import bpy
import craft
import numpy as np
import OpenImageIO as oiio
import shed
import village
from kit import noise, smoothstep
from mathutils import Matrix, Vector
from place import blades, materials
from place.earth import png
from place.geometry import Batch, link
from place.materials import CLAY, WOOD, material
from place.palm import folded_end, mat_of_leaves, wrap
from plan import UP, ridge, roof, roof_base


def sapwood(out):
    # The peeled drum and the cuts in the posts expose the lighter sapwood.
    wood = material("peeled timber", out, WOOD)
    source = oiio.ImageBuf(str(materials.path(out, WOOD, "diff"))).get_pixels(oiio.FLOAT)[:, :, :3]
    sample = source.reshape(1024, 2, 1024, 2, 3).mean(axis=(1, 3))
    file = out / "sapwood.png"
    png(file, sample * [1.48, 1.33, 1.19] + [0.077, 0.047, 0.015])
    tex = next(n for n in wood.node_tree.nodes if n.type == "TEX_IMAGE")
    tex.image = bpy.data.images.load(str(file), check_existing=True)
    return wood


def dais(b, level, xy, half, radius, height):
    path, normal = village.rounded(*half, radius, [12, 8, 5, 3][level])
    arc = np.r_[0, np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    distance = np.linspace(0, arc[-1], round(arc[-1] / [0.054, 0.091, 0.16, 0.28][level]))
    ring, inside = (np.stack([np.interp(distance, arc, a) for a in v.T], axis=-1) for v in (path, normal))
    ring += xy
    rough = 0.016 * np.sin(3 * distance) + 0.012 * np.cos(8 * distance)
    rough[-1] = rough[0]
    rows = []
    for d, h in [
        (-0.062, -0.143),
        (-0.057, 0.017),
        (-0.04, height - 0.065),
        (-0.014, height - 0.019),
        (0.043, height),
        (0.098, height),
        (0.16, height),
    ]:
        p = np.column_stack((ring + (d + rough[:, None]) * inside, np.full(len(ring), h)))
        chip = noise(p, 9, 4)
        p[:, :2] += inside * chip[:, None] * 0.014
        p[:, 2] += 0.011 * chip + 0.004 * np.sin(5 * ring[:, 0])
        rows.append(p)
    p = np.array(rows)
    uv = np.stack(np.meshgrid(distance, np.linspace(0, height + 0.36, len(rows))), -1) * 0.64
    dirt = smoothstep(-0.02, height - 0.03, p[..., 2])
    stain = 0.22 + 0.51 * dirt + 0.26 * noise(p.reshape(-1, 3), 3, 84).reshape(dirt.shape)
    b.grid(p, np.array([0.27, 0.148, 0.091]) * stain.clip(0.15, 1)[..., None], uv)
    for t in np.linspace(0.94, 0, [23, 14, 7, 3][level]):
        inner = rows[-1].copy()
        inner[:, :2] = xy + (rows[-1][:, :2] - xy) * t
        inner[:, 2] = height + 0.004 * noise(inner, 3, 18)
        rows.append(inner)
    top = np.array(rows[6:])
    b.grid(top, [0.59, 0.37, 0.29], top[:, :, :2] * 0.62)


def bench(b, level):
    path, inward = shed.horseshoe(0, 0.52, -3.15, [0.042, 0.079, 0.128, 0.23][level], [91, 57, 35, 17][level])
    arc = np.r_[0, np.linalg.norm(np.diff(path, axis=0), axis=1).cumsum()]
    worn = sum(np.exp(-(((arc - h) / 0.233) ** 2)) for h in shed.HOLLOWS)
    profile = [
        (0, 0),
        (0.018, 0.36),
        (0.036, 0.4),
        (0.022, 0.43),
        (0.067, 0.81),
        (0.091, 0.87),
        (0.19, 0.89),
        (0.27, 0.84),
        (0.298, 0.54),
        (0.35, 0.46),
        (0.58, 0.444),
        (0.76, 0.434),
        (0.838, 0.374),
        (0.86, 0.02),
    ]
    rows = []
    for i, (width, h) in enumerate(profile):
        z = h + village.FLOOR + 0.022 * np.sin(3 * arc) + 0.017 * np.sin(1.53 * arc)
        if 8 <= i <= 12:
            z -= worn * (0.078 if 9 <= i <= 11 else 0.032)
        p = np.column_stack((path + inward * width, z))
        p += noise(p, 6, 3)[:, None] * 0.013
        rows.append(p)
    p = np.array(rows)
    tint = np.broadcast_to([0.60, 0.39, 0.30], p.shape).copy()
    tint[9:12] *= 1 - 0.22 * worn[None, :, None]
    b.grid(p, tint, np.stack(np.meshgrid(arc * 0.61, np.linspace(0, 1.4, len(rows))), -1))
    for end in [0, -1]:
        edge = p[:, end]
        b.grid([edge, np.broadcast_to(edge.mean(axis=0), edge.shape)], 0.73)


def posts(b, level):
    # Reuse the family's actual cuts. Sample the knife in metres and displace
    # the timber so a mark catches light at the edge of a silhouette too.
    steps = [37, 18, 13, 7][level]
    sides = [81, 41, 29, 15][level]
    for index, (family, x, y) in enumerate([*shed.POSTS, (-1, *shed.TALL)]):
        tall = family < 0
        rad = 0.215 if tall else 0.178 + 0.007 * math.sin(index * 76)
        foot = 0.46 if tall else 0.62
        marks = range(9) if tall else (family,)
        top = float(ridge(0.283)) - 0.05 if tall else 3.10
        h = np.array([0.147, 0.18, 0.25, 0.33, foot])
        for k in range(len(marks)):
            h = np.r_[h, foot + craft.REGISTER * (k + np.arange(1, steps + 1) / steps)]
        h = np.r_[h, np.linspace(h[-1] + 0.09, top, 12)]
        a, z = np.meshgrid(np.linspace(0, math.tau, sides), h)
        cut = np.zeros_like(a)
        width = craft.STRIPS["carved"].metres
        for j, mark in enumerate(marks):
            local = (a / (math.tau) * width).T
            vertical = (z - foot - j * craft.REGISTER).T
            shape = vertical.shape
            knife = craft.Carver(vertical, local, np.zeros(shape), np.ones((*shape, 3)), np.full(shape, 0.55))
            for side in (-width / 4, width / 4):
                craft.mark(knife, mark, 0, side)
            for ring in (0.024, 0.055):
                knife.cut([(-width / 2, ring), (0, ring + 0.004), (width / 2, ring)], 0.018)
            cut += knife.height.T
        r = (
            rad
            * (
                1.03
                - 0.032 * z
                + 0.055 * np.cos(a * 6 + z)
                + 0.016 * np.sin(a * 19 + z * 1.4)
                + 0.009 * np.cos(31 * a + 2.38 * z + index)
                + 0.018 * np.sin(10 * z + index)
            )
            + 1.36 * cut
        )
        angle = a - 0.46
        p = np.stack(
            (
                x + r * np.cos(angle) + 0.012 * np.sin(z * 3),
                y + r * np.sin(angle) + 0.018 * np.cos(z * 3.46 + index),
                z,
            ),
            axis=-1,
        )
        tone = (
            (0.33 + 0.67 * smoothstep(0.19, 0.55, z))
            * np.maximum(0.12, 1 + cut * 67)
            * (0.91 + 0.08 * np.sin(6 * a + index))
        )
        # The stain follows the grain. The oiled cuts darken more than the face.
        tone *= 0.91 + 0.137 * np.sin(23 * a + z * 2.1 + 0.8 * index) + 0.088 * np.cos(53 * a + z)
        uv = np.stack((a * rad * 1.23 + 0.18 * index, z * 0.87), -1)
        b.grid(p, tone[..., None] * [0.47, 0.69, 0.87], uv)


def straw_mesh(batch, name, material):
    # The split-fibre map is the dry half of the shared leaf atlas.
    batch.uv = np.asarray(batch.uv) * [2, 1]
    return batch.make(name, material)


def fringe(lining, rng, level):
    """Cut leaves fold down over the gable and the two long eaves."""
    first = len(lining.v)
    for side in (-1, 1):
        for t in np.linspace(0, 1, [240, 106, 69, 33][level]):
            x, y, z = roof(0, t, side)
            start = len(lining.v)
            folded_end(
                lining,
                rng,
                level,
                t,
                -side,
                (-y - 0.065 * side, x + rng.uniform(-0.095, 0.037), z + 0.088),
                samples=[4, 3, 2, 2][level],
            )
            for p in lining.v[start:]:
                p[0], p[1] = p[1], -p[0]
                p[2] += 0.46 * (p[2] - z)
        for u in np.linspace(0, 1, [374, 166, 77, 43][level]):
            x, y, z = roof(u, 1, side)
            start = len(lining.v)
            folded_end(
                lining,
                rng,
                level,
                u,
                rng.choice([-1, 1]),
                (-side * x, -side * y + rng.uniform(-0.043, 0.07), z + 0.039),
                samples=[3, 3, 2, 2][level],
            )
            for p in lining.v[start:]:
                p[:2] *= -side
                p[2] += 0.19 * (p[2] - z)
    lining.c[first:] = np.asarray(lining.c[first:]) * [0.64, 0.74, 1.04]


def thatch(level, straw, frame):
    rng = np.random.default_rng(75)
    proto = []
    vertices = {}
    variants = 8
    for i in range(2 * variants):
        # Sun and rain grey the outer leaves. Older strips among them
        # have darkened or lost more of their colour than their neighbours.
        n = [5, 3, 3, 2][level]
        tints = np.tile([0.395, 0.515, 0.843], (n, 1))
        tints[i % 4 :: 4] *= [0.62, 0.72, 0.89] if i % 3 else [0.59, 0.53, 0.52]
        # The lower courses take the run-off from the upper ones.
        if i >= variants:
            tints *= 0.85
        bundle = mat_of_leaves(rng, level, i, count=n, overlap=14, tints=tints)
        obj = straw_mesh(bundle, f"split_palm_{i}", straw)
        proto.append(obj.data)
        vertices[obj.data.name] = np.array([v.co for v in obj.data.vertices])
        bpy.data.objects.remove(obj, do_unlink=True)
    courses = 12
    count = [35, 29, 24, 19][level]
    for side in (-1, 1):
        for j in range(courses):
            lip = j % 3 == 2
            offset = variants if j >= courses // 2 else 0
            for k in range(count):
                u = (k + rng.uniform(0.30, 0.71)) / count
                t = (j + 0.055 * math.sin(27 * u + j) + rng.uniform(-0.047, 0.032)) / courses
                pos = roof(u, t, side)
                down = Vector(roof(u, t + 1 / courses, side) - pos)
                along = Vector(roof(u + 0.01, t, side) - pos) * side
                normal = along.cross(down).normalized()
                # The survey lines run diagonally across the flared hip.
                # Project gravity onto the roof to find the fall line.
                fall = (normal * normal.z - Vector(UP)).normalized()
                basis = Matrix([fall.cross(normal), fall, normal]).transposed()
                basis @= Matrix.Rotation(rng.uniform(0.105, 0.145) + 0.025 * lip, 3, "X")
                basis @= Matrix.Rotation(rng.uniform(-0.048, 0.048), 3, "Z")
                o = link("palm_course", proto[offset + rng.integers(variants)])
                o.location = Vector(pos) + normal * (rng.uniform(0.041, 0.055) + 0.015 * lip)
                o.rotation_mode = "QUATERNION"
                o.rotation_quaternion = basis.to_quaternion()
                o.scale = (rng.uniform(1, 1.21) * 35 / count, down.dot(fall) * rng.uniform(3.15, 3.44), 0.82)
                # Pull projecting stalks in under the last binding. This keeps
                # linked bundles whole and leaves an uneven fringe at all LODs.
                p = vertices[o.data.name] * np.asarray(o.scale) @ np.asarray(basis).T + np.array(o.location)
                lo, hi = p.min(axis=0), p.max(axis=0)
                margin = 0.035 * (1 + math.sin(k * 35 + j * 61))
                o.location.x += max(0, -7.08 + margin - lo[0]) - max(0, hi[0] - 5.52 + margin)
                o.location.y += max(0, -3.90 + margin - lo[1]) - max(0, hi[1] - 3.90 + margin)
                o.location.z -= max(0, hi[2] - 8.27)
            if lip:
                # The lashing bears across each mat before the loose fringe.
                path = []
                for u in np.linspace(0, 1, 43):
                    row = (j + 0.85 + 0.064 * math.cos(39 * u + j)) / courses
                    bound = roof(u, row, side)
                    along = side * (roof(u + 0.01, row, side) - bound)
                    normal = np.cross(along, roof(u, row + 0.01, side) - bound)
                    path.append(bound + normal * 0.119 / np.linalg.norm(normal))
                frame.tube(path, 0.036, [0.46, 0.37, 0.26], 6 - level, rough=0.063)
                if level < 2:
                    for knot in range(1, 42, 4):
                        centre = path[knot]
                        axis = path[knot + 1] - path[knot - 1]
                        axis /= np.linalg.norm(axis)
                        cross = np.cross(axis, UP)
                        for hand in (-1, 1) if level == 0 else (1,):
                            arc = np.linspace(0, 2 * math.pi, 9 - 4 * level)
                            cord = centre + np.outer(np.cos(arc), UP) * 0.043 + np.outer(np.sin(arc), cross) * 0.043
                            cord += np.outer(hand * (arc - math.pi) * 0.012, axis)
                            frame.tube(cord, 0.015, [0.78, 0.63, 0.42], 4 - level, caps=False)
        for u in np.linspace(0.02, 0.98, [16, 14, 11, 7][level]):
            path = [roof(u, t, side) - UP * 0.09 for t in np.linspace(0, 0.98, 10)]
            frame.tube(path, 0.058, [0.82, 0.65, 0.46], 7 - level, rough=0.034)
        # Eaves pole at 2.9 m. Forks above each post carry the taller west rake.
        frame.tube(
            [[-4.48, side * 2.86, 2.91], [0.34, side * 2.86, 2.87], [3.82, side * 1.7, 2.9]],
            0.096,
            0.86,
            10 - level,
            rough=0.03,
        )
        for u in [0.018, 0.24, 0.47, 0.73, 0.976]:
            start = roof(u, 0, side)
            frame.tube([start + [0, side * 0.51, -0.4], start - [0.077, side * 0.31, -0.46]], 0.056, 0.82, 8)
        # Open gable. Full length rafters and cross ties show under each mat.
        for u in [0.0, 0.059, 0.123, 0.181]:
            frame.tube(
                [roof(u, t, side) - UP * 0.14 for t in np.linspace(0, 1, 12)], 0.076, [1.0, 0.71, 0.47], 8, rough=0.016
            )
        for t in np.linspace(0.09, 0.97, 12 - level * 2):
            frame.tube(
                [roof(u, t, side) - UP * 0.132 for u in np.linspace(0, 0.74, 12)],
                0.052,
                [1.0, 0.68, 0.42],
                7,
                rough=0.021,
            )
    for u in np.linspace(0, 1, 13):
        root = roof(u, 0, -1)
        for sign in (-1, 1):
            start = root + [0, 0.51 * sign, -0.33]
            end = root + [0.28 * sign, -0.47 * sign, 0.39]
            frame.tube([start, end], 0.043, 0.87, 6, rough=0.04)
    frame.tube(
        [roof(u, 0, 1) + UP * 0.16 for u in np.linspace(-0.009, 1.01, 39)], 0.081, [0.83, 0.69, 0.46], 10, rough=0.035
    )


def build(out, level):
    earth, wood, frame, lining = Batch(), Batch(), Batch(), Batch()
    dais(earth, level, (0.16, 0), (4.52, 3.21), 0.48, village.FLOOR)
    dais(earth, level, (-5.24, -0.15), (1.06, 2.2), 0.27, shed.STEP)
    bench(earth, level)
    earth.tube(
        [[*shed.TALL, h] for h in [0.14, 0.22, 0.42, 0.53, 0.55]],
        [0.44, 0.43, 0.37, 0.32, 0.24],
        [0.84, 0.6, 0.51],
        25,
        rough=0.035,
    )
    earth.make("clay_hall", material("polished earth", out, CLAY))
    posts(wood, level)
    wood.make("family_posts", sapwood(out))
    roof_base(lining, level)
    fringe(lining, np.random.default_rng(741), level)
    straw = blades.material(out, "dried palm", 0.77, straw_only=True)
    straw_mesh(lining, "palm_underlay", straw)
    thatch(level, straw, frame)
    for x in (-0.3, 1.42):
        frame.tube(
            [[x, 0.02, 0.14], [x + 0.027, 0, 3.19], [x, 0, ridge((x + 7) / 10.65)]],
            [0.147, 0.121, 0.115],
            0.84,
            13 - level * 2,
            rough=0.03,
        )
    for k, (_, x, y) in enumerate(shed.POSTS):
        end = roof((x + 4.56) / 10, 0.78, np.sign(y))
        frame.tube([[x, y, 2.8], [x, y, 3.06], end], [0.095, 0.089, 0.067], 0.75, 7)
        if level < 3:
            wrap(frame, np.array([x, y, 2.82]), 0.15, max(level, 1), 3)
    # Size the overhanging ends of the poles to the survey. Keep the
    # bearings above the posts and the 2.90 m plate in their original places.
    p = np.asarray(frame.v)
    for axis, lower, upper, inside in [(0, -7.08, 5.52, 4.7), (1, -3.9, 3.9, 3.21), (2, None, 8.35, 7.1)]:
        a = p[:, axis]
        a += np.maximum(0, a - inside) * (upper - a.max()) / (a.max() - inside)
        if lower is not None:
            a += np.maximum(0, -a - inside) * (lower - a.min()) / (-inside - a.min())
    frame.v = p
    frame.make("roof_frame", material("bound timber", out, WOOD))
