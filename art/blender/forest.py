"""Grow the village plants, using the textures from forest_bake.py."""

import argparse
import json
import sys
from math import cos, exp, pi, sin, tau
from pathlib import Path
from random import Random

import bpy
import numpy as np
from mathutils import Vector as V

sys.path.insert(0, str(Path(__file__).parent))
import forest_pack
import kit
from forest_bake import BROAD, CLOUD, FERN, FROND, FRUIT, LEAFLET, SOLID, SPRAY
from shapes import curve

UP = V((0, 0, 1))
WHITE = (1, 1, 1)


def ray(angle):
    return V((cos(angle), sin(angle), 0))


def uv(box, u, v):
    x, y, x1, y1 = box
    return ((x + (x1 - x) * u) / 1024, (y + (y1 - y) * v) / 1024)


def materials(out):
    bark = kit.pbr_material("Forest bark", kit.load_maps("bark", out))
    leaf = bpy.data.materials.new("Forest leaves")
    leaf.use_nodes = True
    nodes, links = leaf.node_tree.nodes, leaf.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.53
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(out / "leaves.png"))
    tint = nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "Color"
    mul = nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1
    links.new(tex.outputs["Color"], mul.inputs["A"])
    links.new(tint.outputs["Color"], mul.inputs["B"])
    links.new(mul.outputs["Result"], shader.inputs["Base Color"])
    mask = nodes.new("ShaderNodeMath")
    mask.operation = "GREATER_THAN"
    mask.inputs[1].default_value = 0.5
    links.new(tex.outputs["Alpha"], mask.inputs[0])
    links.new(mask.outputs[0], shader.inputs["Alpha"])
    return bark, leaf


class Plant:
    """Wind lives in UV1, independently of the material UV and pigment."""

    def __init__(self):
        self.points, self.pigment, self.normals, self.wind = [], [], [], []
        self.faces, self.uvs, self.slots = [], [], []

    def vertex(self, p, c=WHITE, bend=0, phase=0, normal=(0, 0, 0)):
        self.points.append(p)
        self.pigment.append((*c, 1))
        self.normals.append(normal)
        self.wind.append((bend, 1 - phase))  # Blender flips V on glTF export
        return len(self.points) - 1

    def face(self, ids, coords, leaf=False):
        self.faces.append(ids)
        self.uvs.extend(coords)
        self.slots.append(int(leaf))

    def bridge(self, a, b, s, t, leaf=False):
        for i in range(len(a)):
            j = (i + 1) % len(a)
            self.face([a[i], a[j], b[j], b[i]], [s[i], s[i + 1], t[i + 1], t[i]], leaf)

    def tube(self, path, radii, n, color=WHITE, bend=0, phase=0, leaf=False):
        """Transport the cross section along a crooked stem without twisting it."""
        along = 0
        side = (path[1] - path[0]).orthogonal().normalized()
        last, prev = None, None
        for i, (p, r) in enumerate(zip(path, radii, strict=True)):
            direction = (
                path[min(i + 1, len(path) - 1)] - path[max(0, i - 1)]
            ).normalized()
            axis = direction.cross(side).normalized()
            side = axis.cross(direction)
            ring = [
                self.vertex(
                    p + float(r) * (side * cos(tau * j / n) + axis * sin(tau * j / n)),
                    color,
                    bend * i / (len(path) - 1),
                    phase,
                )
                for j in range(n)
            ]
            if i:
                along += (p - path[i - 1]).length
            coords = [
                uv(SOLID, j / n, i / (len(path) - 1))
                if leaf
                else (j / n * pi * radii[0], along / 2)
                for j in range(n + 1)
            ]
            if i:
                self.bridge(last, ring, prev, coords, leaf)
            else:
                self.cap(ring[::-1], leaf)
            last, prev = ring, coords
        self.cap(ring, leaf)

    def cap(self, ring, leaf=False):
        n = len(ring)
        chart = [
            uv(SOLID, 0.5 + 0.4 * cos(tau * i / n), 0.5 + 0.4 * sin(tau * i / n))
            for i in range(n)
        ]
        for j in range(1, n - 1):
            self.face(
                [ring[0], ring[j], ring[j + 1]],
                [chart[0], chart[j], chart[j + 1]],
                leaf,
            )

    def build(self, name, mats):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.faces)
        for material in mats:
            mesh.materials.append(material)
        mesh.polygons.foreach_set(
            "material_index", np.array(self.slots, dtype=np.int32)
        )
        mesh.polygons.foreach_set("use_smooth", np.ones(len(self.faces), dtype=bool))
        mesh.uv_layers.new(name="Surface").data.foreach_set(
            "uv", np.array(self.uvs, dtype="f").ravel()
        )
        wind = mesh.uv_layers.new(name="Wind")
        wind.data.foreach_set(
            "uv",
            np.array(
                [self.wind[l.vertex_index] for l in mesh.loops], dtype="f"
            ).ravel(),
        )
        mesh.uv_layers.active_index = 0
        pigment = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        pigment.data.foreach_set("color", np.array(self.pigment, dtype="f").ravel())
        mesh.update()
        assert not mesh.validate(), name
        mesh.normals_split_custom_set_from_vertices(self.normals)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def centre(z):
    return V((0.024 * z + 0.33 * sin(z * 0.29), 0.022 * z + 0.26 * sin(0.47 * z), z))


def buttresses(tree, lod):
    """One continuous trunk. Deep accordion folds narrow to a round bole."""
    roots = [
        (0.12, 5.4, 7.4),
        (0.86, 3.2, 4.6),
        (1.52, 6.3, 8.5),
        (2.36, 3.1, 6),
        (2.95, 6.3, 5.5),
        (3.76, 4.8, 8.2),
        (4.51, 3.5, 4.3),
        (5.41, 5.1, 9.6),
    ]
    profiles = [
        [
            (-0.5, 0),
            (-0.31, 0.035),
            (-0.21, 0.15),
            (-0.12, 0.28),
            (-0.064, 0.56),
            (-0.032, 0.84),
            (-0.013, 0.968),
            (0, 1),
            (0.016, 0.94),
            (0.043, 0.69),
            (0.10, 0.45),
            (0.143, 0.27),
            (0.22, 0.078),
            (0.33, 0.095),
        ],
        [
            (-0.5, 0),
            (-0.18, 0.13),
            (-0.07, 0.65),
            (-0.024, 0.97),
            (0.02, 1),
            (0.065, 0.69),
            (0.15, 0.13),
        ],
        [(-0.5, 0), (-0.105, 0.22), (0, 1), (0.09, 0.31)],
    ]
    levels = [
        [
            -0.23,
            0.028,
            0.145,
            0.32,
            0.53,
            0.78,
            1.07,
            1.42,
            1.78,
            2.25,
            2.9,
            3.65,
            4.48,
            5.5,
            6.75,
            8.53,
            10.6,
            13.2,
            15.8,
            19,
        ],
        [-0.24, 0.17, 0.78, 1.7, 3.1, 4.7, 6.6, 8.4, 11, 15, 19],
        [-0.24, 0.7, 2, 4.5, 7, 11, 15, 19],
    ][lod]
    peak = max(range(len(profiles[lod])), key=lambda idx: profiles[lod][idx][1])

    def edge(indices, chart, i, j):
        end = chart[j]
        if i % len(profiles[lod]) == peak:
            width = (tree.points[indices[j]] - tree.points[indices[i]]).length
            return [(end[0] - width * 0.33, end[1]), end]
        if j % len(profiles[lod]) == 0:
            width = (tree.points[indices[j]] - tree.points[indices[i]]).length
            end = (chart[i][0] + width * 0.33, chart[i][1])
        return [chart[i], end]

    last, prev = None, None
    for row, z in enumerate(levels):
        ring, coords = [], []
        for k, (a, length, h) in enumerate(roots):
            fall = max(0, 1 - max(z, 0) / h) ** (1.81 + 0.42 * sin(k * 4))
            fall *= 1 + 0.082 * sin(2.6 * z + k * 3) + 0.034 * cos(z * 5.3 + k)
            start = len(ring)
            dist = 0
            for j, (offset, lobe) in enumerate(profiles[lod]):
                neighbour = roots[(k + (1 if offset > 0 else -1)) % len(roots)][0]
                theta = a + abs(offset) * ((neighbour - a + pi) % tau - pi)
                r = (1.76 - 0.036 * z) * (
                    1
                    + 0.041 * sin(theta * 5 + z * 0.45)
                    + 0.026 * sin(9 * theta - z * 0.52)
                )
                groove = sin(19 * theta + 0.65 * sin(z * 1.23 + theta * 3))
                fold = (0.095 * groove + 0.045 * sin(theta * 31 + z)) * (1 - lobe)
                r += fold + length * lobe * fall
                # Secondary rib, with a small recess behind it.
                if 0.2 < offset < 0.39:
                    r += (
                        0.6
                        * max(0, 1 - z / 2.6) ** 1.85
                        * (0.3 + 0.68 * sin(k + 3) ** 2)
                    )
                twist = 0.072 * sin(z * 0.63 + k) + 0.075 * sin(k * 4 + 4 * lobe) * fall
                twist += fall * (
                    0.052 * sin(2.4 * z + k) * lobe + 0.03 * sin(lobe * 11 + z + k)
                )
                p = centre(z) + ray(theta + twist) * r
                near_ground = max(0, 1 - z / 0.62)
                p.z += 0.112 * near_ground * sin(7 * theta + 8 * lobe + z)
                # Worn ochre hollows above the seat and on either side of the entrance.
                hand = (
                    exp(-(((z - 1.07) / 0.41) ** 2))
                    * exp(-(((lobe - 0.69) / 0.21) ** 2))
                    if k in (5, 6, 7)
                    else 0
                )
                p -= ray(theta + pi / 2) * (0.065 * hand * (1 if offset > 0 else -1))
                shade = min(1, 0.65 + 0.39 * lobe + 0.05 * z)
                color = (
                    np.array([0.65, 0.44, 0.31])
                    if z < 0.1
                    else np.array([0.93, 0.99, 0.91])
                )
                shade *= min(1, 0.87 + 0.16 * groove + 0.12 * lobe)
                color = color * (1 - hand) + np.array([1, 0.76, 0.42]) * hand
                ring.append(tree.vertex(p, color * shade))
                # Reset U in the valley of each fold, so the shrinking root
                # above it cannot shear the UVs on the next seven walls.
                if j:
                    dist += (p - tree.points[ring[-2]]).length
                coords.append(
                    (dist * 0.33 + k * 0.32, z * 0.37 + 0.055 * sin(2 * theta))
                )
            # Unwrap back from the other valley. Splitting at the crest avoids
            # stretching the return face by twice the entire length of the fin.
            total = dist * 0.33
            for j in range(start + peak + 1, len(ring)):
                coords[j] = (coords[j][0] - total, coords[j][1])
        if row:
            for i in range(len(ring)):
                j = (i + 1) % len(ring)
                tree.face(
                    [last[i], last[j], ring[j], ring[i]],
                    edge(last, prev, i, j) + edge(ring, coords, i, j)[::-1],
                )
        else:
            tree.cap(ring[::-1])
        last, prev = ring, coords
    tree.cap(ring)
    # Low forks share the parent's grain and lose height faster than width.
    # Their last two rings are underground, so there is no exposed cut end.
    for i, (a, length, h) in enumerate(roots):
        if lod == 2 and i not in (5, 6, 7):
            continue
        rng = Random(821 + i)
        sign = (-1) ** i
        b = a + 0.079 * sin(i * 2 + 1)
        seat = i == 6
        if seat:
            line = [
                (-0.45, -1.07, 1.53),
                (-0.51, -2.21, 0.65),
                (-0.61, -3.33, 0.271),
                (-0.27, -3.92, 0.258),
                (0.21, -4.31, 0.22),
                (0.59, -4.62, 0.125),
                (0.93, -4.91, 0.014),
                (1.09, -5.13, -0.206),
            ]
        else:
            line = [
                ray(b + sign * t) * (1.45 + length * d) + UP * z
                for d, t, z in [
                    (-0.074, 0, 1.92),
                    (0.091, 0.009, 1.36),
                    (0.24, 0.025, 0.85),
                    (0.46, 0.111, 0.43),
                    (0.69, 0.221, 0.13),
                    (0.94, 0.28, 0.009),
                    (1.13, 0.23, -0.25),
                ]
            ]
        points = [V(p) for p in curve(line, np.linspace(0, 1, [12, 8, 5][lod]))]
        n = [8, 7, 4][lod]
        for k, p in enumerate(points):
            v = k / (len(points) - 1)
            along = points[min(k + 1, len(points) - 1)] - points[max(k - 1, 0)]
            side = UP.cross(along).normalized()
            sitting = seat and 0.27 < v < 0.68
            width = 0.348 * (1 - v) ** 0.65 + 0.046
            height = 0.58 * (1 - v) ** 1.51 + 0.058
            if sitting:
                width = 0.42
                height = 0.211
            ring = []
            for j in range(n):
                w = tau * j / n
                rise = sin(w)
                if sitting and rise > 0:
                    rise = rise**0.32
                edge = (
                    p
                    + side * width * cos(w)
                    + UP * (rise * height * rng.uniform(0.94, 1.06))
                )
                if rise < 0:
                    edge.z -= 0.43 * (1 - v)
                worn = sitting and rise > 0.45
                color = (
                    (1, 0.81, 0.56)
                    if worn
                    else (0.83, 0.82, 0.81)
                    if edge.z > 0.11
                    else (0.61, 0.46, 0.34)
                )
                ring.append(tree.vertex(edge, color))
            chart = [(0.83 * j / n, 1.83 * v) for j in range(n + 1)]
            if k:
                tree.bridge(last, ring, prev, chart)
            else:
                tree.cap(ring[::-1])
            last, prev = ring, chart
        tree.cap(ring)


def spray(tree, p, angle, tilt, size, tint, phase, bend, curved, box=CLOUD):
    side = ray(angle - pi / 2)
    along = ray(angle) * cos(tilt) + UP * sin(tilt)
    up = side.cross(along)
    rows = [0, 0.52, 1] if curved else [0, 1]
    last, prev = None, None
    for row, v in enumerate(rows):
        edge = []
        for u in (0, 1):
            offset = side * ((u - 0.5) * 1.17)
            f = p + size * (
                offset + along * v + up * (0.15 * sin(pi * v) + 0.13 * (u - 0.5) * v)
            )
            normal = (offset + along * (v - 0.12) + UP * 0.35).normalized()
            color = np.array(tint) * (0.54 + 0.46 * v)
            edge.append(tree.vertex(f, color, bend * v, phase, normal))
        if row:
            tree.face(
                [*last, *edge[::-1]],
                [uv(box, u, w) for u, w in ((0, prev), (1, prev), (1, v), (0, v))],
                True,
            )
        last, prev = edge, v


def ceiba(lod):
    tree = Plant()
    buttresses(tree, lod)
    # The lowest, long western arm balances a high double leader on the east.
    arms = [
        (3.54, 12.6, 15.7, 22),
        (0.19, 14.6, 14.3, 23.4),
        (2.28, 15.8, 13.6, 25.6),
        (5.21, 17.2, 12.6, 26.8),
        (1.27, 19.5, 14.1, 29.8),
        (3.19, 21, 13, 31),
        (6.04, 22, 12.3, 31.8),
        (4.26, 23, 10.5, 33),
        (0.69, 25, 7.4, 35.4),
        (2.76, 26.5, 6.7, 36.3),
        (5.32, 28, 3.8, 37.2),
    ]
    heights = [17, 20, 23, 26, 29, 33, 36]
    tree.tube(
        [centre(z) for z in heights],
        [1.28, 1.06, 0.93, 0.76, 0.54, 0.34, 0.1],
        [15, 10, 6][lod],
    )
    for i, (a, z, r, h) in enumerate(arms):
        side = ray(a + pi / 2)
        arm = [
            centre(z)
            + ray(a) * ((r * 1.14) * d)
            + UP * ((h - z) * e)
            + side * (f * (-1) ** i)
            for d, e, f in [
                (0, 0, 0),
                (0.115, 0.31, 0.12),
                (0.25, 0.44, 0.48),
                (0.49, 0.49, 1.11),
                (0.68, 0.72, 0.72),
                (0.82, 0.86, -0.15),
                (1, 1, 0),
            ]
        ]
        tree.tube(
            arm,
            [(1 - i * 0.045) * s for s in [0.88, 0.8, 0.63, 0.51, 0.38, 0.22, 0.08]],
            [9, 6, 4][lod],
        )
        for j in range(5):
            rng = Random(194 + i * 5 + j)
            direction = (-1) ** j
            start = arm[[2, 3, 4, 4, 5][j]]
            goal = (
                (
                    start
                    + side * (direction * rng.uniform(3.6, 5.6))
                    + ray(a) * rng.uniform(1.1, 3.1)
                    + UP * rng.uniform(2, 4.3)
                )
                if j < 4
                else arm[-1]
            )
            if j < 4:
                tree.tube(
                    [
                        start,
                        start.lerp(goal, 0.38) + UP * 0.5,
                        start.lerp(goal, 0.71) - UP * 0.4,
                        goal,
                    ],
                    [0.36, 0.28, 0.19, 0.053],
                    [6, 4, 3][lod],
                )
            tint = np.array(
                rng.choice(
                    [
                        (0.49, 0.68, 0.39),
                        (0.34, 0.5, 0.31),
                        (0.69, 0.81, 0.45),
                        (0.55, 0.63, 0.33),
                    ]
                )
            )
            for k in range([11, 8, 5][lod]):
                turn = k * 2.4 + a + j
                slope = 0.08 + 0.23 * (k % 5) + rng.uniform(-0.26, 0.27)
                size = rng.uniform(2.7, 5.9) * [1, 1.06, 1.11][lod]
                if i > 7:
                    size *= 0.76
                spray(
                    tree,
                    goal,
                    turn,
                    slope,
                    size,
                    tint * rng.uniform(0.76, 1.11),
                    rng.random(),
                    0.32,
                    lod == 0 and k % 3 == 0,
                )
            if lod < 2:
                for k in range(3):
                    turn = a + j * 2 + k * 2.4
                    spray(
                        tree,
                        start.lerp(goal, 0.68),
                        turn,
                        0.52,
                        3.1,
                        tint * 0.83,
                        0.44,
                        0.23,
                        False,
                    )
            if lod == 0:
                for k in range(5):
                    turn = 1.38 * k + a + j
                    spray(
                        tree,
                        goal,
                        turn,
                        rng.uniform(-0.48, 1.1),
                        rng.uniform(2.28, 4.75),
                        tint * 1.18,
                        rng.random(),
                        0.34,
                        False,
                        SPRAY,
                    )
    return tree


def earth(plant, lod):
    """Broken plug of soil. Use its surface to anchor crumbs and fine roots."""
    rng = Random(52)
    n = [23, 12, 7][lod]
    rings = []
    prev = None
    profile = [
        (-0.056, 0.016),
        (-0.048, 0.032),
        (-0.037, 0.041),
        (-0.024, 0.048),
        (-0.014, 0.054),
        (-0.004, 0.052),
        (0.004, 0.036),
        (0.009, 0.015),
    ]
    for i, (z, r) in enumerate(profile):
        ring = []
        for j in range(n):
            a = tau * j / n
            width = r * (
                0.97
                + 0.109 * sin(4 * a + z * 47)
                + 0.068 * cos(7 * a)
                + rng.uniform(-0.095, 0.094)
            )
            p = ray(a) * width + UP * (z + rng.uniform(-0.004, 0.004))
            pigment = np.array([0.61, 0.36, 0.17]) * rng.uniform(0.38, 1.02)
            ring.append(plant.vertex(p, pigment))
        chart = [(j / n * 1.7, i * 0.145) for j in range(n + 1)]
        if i:
            plant.bridge(rings[-1], ring, prev, chart)
        else:
            plant.cap(ring[::-1])
        rings.append(ring)
        prev = chart
    plant.cap(ring)
    for _ in range([59, 13, 4][lod]):
        j = rng.randrange(n)
        row = rng.randrange(len(rings) - 1)
        p = plant.points[rings[row][j]]
        q = plant.points[rings[row + 1][j]]
        point = p.lerp(q, rng.random())
        size = rng.uniform(0.0011, 0.0048)
        color = kit.srgb(rng.choice(["56371e", "6a4828", "503220", "7f5433", "553923"]))
        axis = (point + ray(j * 2.4) * 0.024).normalized() * size
        plant.tube(
            [point - axis * 0.76, point, point + axis * rng.uniform(0.44, 0.79)],
            [size * 0.6, size, size * 0.38],
            5 if lod == 0 else 3,
            color,
            leaf=True,
        )
    for i in range([9, 5, 3][lod]):
        j = round(i * 2.4 * n / tau) % n
        a = j * tau / n
        side = ray(a + pi / 2)
        start = plant.points[rings[2][j]]
        path = [start * 0.68, start, start + ray(a) * 0.002 - UP * 0.005]
        twist = rng.uniform(-0.015, 0.013)
        length = rng.uniform(0.014, 0.039)
        for t in (0.24, 0.49, 0.76, 1):
            drape = side * (twist * t + 0.0035 * sin(8 * t + i))
            path.append(
                start + drape - ray(a) * (0.011 * t) + UP * (-0.005 - length * t)
            )
        tint = kit.srgb(rng.choice(["b38956", "be8d52", "e0b773"]))
        samples = np.linspace(0, 1, 14 if lod == 0 else 7)
        strand = [V(p) for p in curve(path, samples)]
        plant.tube(strand, 0.00121 * (1 - samples) ** 1.4 + 0.00012, 3, tint, leaf=True)
        if lod == 0:
            for k in (3, 5):
                point = path[k]
                tip = (
                    point
                    + side * rng.uniform(-0.009, 0.009)
                    - UP * rng.uniform(0.004, 0.013)
                )
                plant.tube(
                    [point, point.lerp(tip, 0.51) + ray(a) * 0.002, tip],
                    [0.00055, 0.00032, 0.0001],
                    3,
                    tint,
                    leaf=True,
                )


def shy(lod, fold=0, carry=False):
    plant = Plant()
    if carry:
        earth(plant, lod)
    base = UP * 0.048
    plant.tube(
        [V((0, 0, 0)), V((0.003, 0, 0.026)), base],
        [0.0038, 0.0029, 0.0025],
        6,
        (0.48, 0.26, 0.095),
        leaf=True,
    )
    for i in range([10, 9, 7][lod]):
        a = i * 2.4 + 0.28
        outward, side = ray(a), ray(a + pi / 2)
        phase = (i * 0.382) % 1
        younger = i >= 7
        length = (0.088 + 0.008 * sin(i * 4)) * (0.73 if younger else 1)
        tilt = (0.43 if younger else -0.04) + 0.155 * sin(i * 2)
        tilt += (1.51 - 0.046 * cos(i) - tilt) * fold
        along = outward * cos(tilt) + UP * sin(tilt)
        normal = along.cross(side)

        def at(t, outward=outward, length=length, along=along, normal=normal):
            return (
                base
                + outward * 0.003
                + length * (along * t + normal * (0.12 - 0.23 * fold) * sin(pi * t))
            )

        steps = [5, 3, 2][lod]
        stem = [at(j / steps) for j in range(steps + 1)]
        plant.tube(
            stem,
            np.linspace(0.00145, 0.00058, steps + 1),
            [4, 3, 3][lod],
            (0.63, 0.48, 0.14),
            0.012,
            phase,
            True,
        )
        count = [8, 7, 5][lod]
        for j in range(count):
            t = (j + 1) / count
            for sign in (-1, 1):
                s = (t - 0.028) * steps
                p = stem[int(s)].lerp(stem[int(s) + 1], s % 1)
                angle = 0.37 + 0.49 * t * t + fold * 0.24
                curl = 0.20 + 1.10 * fold
                cross = side * sign * cos(curl) + normal * sin(curl)
                axis = cross * cos(angle) + along * sin(angle)
                width = sign * (along * cos(angle) - cross * sin(angle))
                size = (0.011 + 0.011 * t) * (0.84 if younger else 1)
                hue = np.array(
                    (0.45, 0.68, 0.41) if not younger else (0.82, 0.91, 0.53)
                ) * (0.77 + 0.20 * t + 0.12 * sin(i))
                last, prev = None, None
                for k, v in enumerate([0, 0.5, 1] if lod == 0 else [0, 1]):
                    row = []
                    for u in [0, 1]:
                        offset = width * (u - 0.5) * (0.62 + lod * 0.13)
                        q = p + size * (
                            axis * v
                            + offset
                            + normal * (0.12 * sin(v * pi) - 0.09 * v * v)
                        )
                        light = (
                            normal * 0.9 + outward * 0.4 + offset + axis * 0.3
                        ).normalized()
                        row.append(plant.vertex(q, hue, 0.012 * t, phase, light))
                    if k:
                        plant.face(
                            [*last, *row[::-1]],
                            [
                                uv(LEAFLET, x, y)
                                for x, y in [(0, prev), (1, prev), (1, v), (0, v)]
                            ],
                            True,
                        )
                    last, prev = row, v
    # A five-lobed apricot flower just visible between the folded hands.
    for i in range(5):
        axis, side = ray(i * tau / 5), ray(i * tau / 5 + pi / 2)
        p = base + UP * 0.016
        if lod == 0:
            last = None
            for k, (length, width, rise, hue) in enumerate(
                [
                    (0.0004, 0.0006, 0, "c75821"),
                    (0.0042, 0.0028, 0.003, "f28a23"),
                    (0.009, 0.0053, 0.0057, "ffbc53"),
                    (0.0127, 0.0042, 0.0063, "ffe4a8"),
                    (0.014, 0.0018, 0.007, "f2c077"),
                ]
            ):
                row = []
                for u in (-1, 0, 1):
                    q = (
                        p
                        + axis * length
                        + side * (u * width)
                        + UP * (rise + 0.34 * abs(u) * width + 0.00062 * sin(i + k))
                    )
                    row.append(plant.vertex(q, kit.srgb(hue), 0.002, 0.5))
                if k:
                    for j in (0, 1):
                        plant.face(
                            [last[j], row[j], row[j + 1], last[j + 1]],
                            [
                                uv(SOLID, x, y)
                                for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)]
                            ],
                            True,
                        )
                last = row
            kernel(
                plant,
                p + axis * 0.0016 + UP * 0.0053,
                UP,
                0.00096,
                0.0016,
                kit.srgb("ffc138"),
            )
            continue
        ids = [
            plant.vertex(
                p + axis * x + side * y + UP * z,
                kit.srgb("efa443" if x < 0.006 else "efd290"),
                0.002,
                0.5,
            )
            for x, y, z in [
                (0, 0, 0),
                (0.009, -0.005, 0.006),
                (0.013, -0.002, 0.008),
                (0.013, 0.002, 0.008),
                (0.009, 0.005, 0.006),
            ]
        ]
        plant.cap(ids, True)
    plant.tube(
        [base, base + UP * 0.021], [0.003, 0.002], 6, kit.srgb("db7832"), leaf=True
    )
    return plant


def pose(obj, fold):
    keys = obj.data.shape_keys.key_blocks
    keys["Cup"].value = 1 - abs(fold * 2 - 1)
    keys["Close"].value = max(0, fold * 2 - 1)


def fold_clip(path):
    """Share one mesh but give each plant its own opening time in a single clip."""
    doc, data = forest_pack.read(path)
    data = bytearray(data)

    def channel(values):
        flat = np.array(values, dtype="<f4").ravel()
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": flat.nbytes}
        )
        data.extend(flat.tobytes())
        doc["accessors"].append(
            {
                "bufferView": view,
                "componentType": 5126,
                "count": len(flat),
                "type": "SCALAR",
                "min": [float(flat.min())],
                "max": [float(flat.max())],
            }
        )
        return len(doc["accessors"]) - 1

    clip = {"name": "Shy", "channels": [], "samplers": []}
    phases = np.linspace(0, 1, 13)
    ease = phases * phases * (3 - 2 * phases)
    weights = np.concatenate((ease, 1 - ease))
    output = channel(
        np.column_stack((1 - abs(2 * weights - 1), np.maximum(0, 2 * weights - 1)))
    )
    for index, node in enumerate(doc["nodes"]):
        if "mesh" not in node:
            continue
        times = channel(
            np.concatenate(
                (0.34 * phases, 6 + len(clip["channels"]) * 0.064 + 0.78 * phases)
            )
        )
        clip["channels"].append(
            {
                "sampler": len(clip["samplers"]),
                "target": {"node": index, "path": "weights"},
            }
        )
        clip["samplers"].append(
            {"input": times, "output": output, "interpolation": "LINEAR"}
        )
    doc["animations"] = [clip]
    doc["buffers"][0]["byteLength"] = len(data)
    forest_pack.write(path, doc, data)


def shy_export(obj, out, lod, carry):
    obj.shape_key_add(name="Open")
    for label, fold in [("Cup", 0.5), ("Close", 1)]:
        key = obj.shape_key_add(name=label, from_mix=False)
        key.value = 0.0
        key.data.foreach_set(
            "co", np.asarray(shy(lod, fold, carry).points, dtype="f").ravel()
        )
    active = [obj]
    if not carry and lod == 1:
        rng = Random(41)
        for i in range(1, 20):
            copy = obj.copy()
            bpy.context.collection.objects.link(copy)
            copy.location = ray(i * 2.4) * (0.124 * i**0.5)
            copy.rotation_euler.z = i * 1.87
            copy.scale = (rng.uniform(0.78, 1.13),) * 3
            active.append(copy)
    for count, name in [(1, obj.name)] + ([(20, "patch")] if len(active) > 1 else []):
        bpy.ops.object.select_all(action="DESELECT")
        for item in active[:count]:
            item.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(
            filepath=str(out / (name + ".glb")),
            use_selection=True,
            export_tangents=True,
            export_vertex_color="MATERIAL",
            export_animations=False,
            export_morph=True,
            export_morph_normal=True,
        )
        fold_clip(out / (name + ".glb"))
    for item in active[1:]:
        bpy.data.objects.remove(item, do_unlink=True)
    return (out / (obj.name + ".glb")).stat().st_size


def kernel(plant, p, axis, width, length, color, tip=None):
    """An ovoid with a darker exposed nose. Also used for crumbs of soil."""
    side = axis.orthogonal().normalized() * width
    axis = axis.normalized()
    cross = axis.cross(side)
    low = plant.vertex(p - axis * length, color)
    high = plant.vertex(p + axis * length, color if tip is None else tip)
    ring = [plant.vertex(p + d, color) for d in (side, cross, -side, -cross)]
    for j in range(4):
        a, b = ring[j], ring[(j + 1) % 4]
        chart = [uv(SOLID, u, v) for u, v in ((0.1, 0.1), (0.9, 0.1), (0.5, 0.9))]
        plant.face([a, b, high], chart, True)
        plant.face([b, a, low], chart, True)


def fruit(plant, p, a, lod):
    rng = Random(int(a * 187))
    axis, side = ray(a), ray(a + pi / 2)
    middle = p + axis * 0.49 - UP * 0.23
    plant.tube(
        [middle - UP * 0.24, middle - UP * 0.13, middle + UP * 0.1, middle + UP * 0.2],
        [0.07, 0.195, 0.168, 0.065],
        [8, 6, 4][lod],
        kit.srgb("613827"),
        leaf=True,
    )
    n = [12, 9, 6][lod]
    last = None
    for j, (z, r) in enumerate(
        [
            (-0.28, 0.04),
            (-0.202, 0.156),
            (-0.07, 0.223),
            (0.11, 0.21),
            (0.19, 0.158),
            (0.24, 0.063),
        ]
    ):
        ring = [
            plant.vertex(middle + UP * z + ray(a + k * tau / n) * r) for k in range(n)
        ]
        if j:
            for k in range(n):
                t0 = (k * 3 / n) % 1
                t1 = min(1, t0 + 3 / n)
                plant.face(
                    [last[k], last[(k + 1) % n], ring[(k + 1) % n], ring[k]],
                    [
                        uv(FRUIT, u, v)
                        for u, v in [
                            (t0, (j - 1) % 3 / 3),
                            (t1, (j - 1) % 3 / 3),
                            (t1, ((j - 1) % 3 + 1) / 3),
                            (t0, ((j - 1) % 3 + 1) / 3),
                        ]
                    ],
                    True,
                )
        last = ring
    count = [21, 6, 0][lod]
    for i in range(count):
        angle = 2.4 * i
        z = (i + 0.5) / count * 2 - 1
        radial = (axis * cos(angle) + side * sin(angle)) * (1 - z * z) ** 0.5
        d = radial + UP * z
        q = middle + 0.218 * radial + UP * (0.235 * z - 0.032)
        tint = kit.srgb(rng.choice(["c47326", "e59b2f", "c46621", "a25c23", "844324"]))
        n = 5 if lod == 0 else 4
        u = d.orthogonal().normalized()
        last, prev = None, None
        for j, (offset, radius) in enumerate(
            [(-0.024, 0.034), (0.028, 0.042), (0.057, 0.019)]
        ):
            ring = [
                plant.vertex(
                    q
                    + d * offset
                    + radius * (u * cos(k * tau / n) + d.cross(u) * sin(k * tau / n)),
                    tint if j < 2 else kit.srgb("642f29"),
                )
                for k in range(n)
            ]
            coords = [uv(SOLID, k / n, j * 0.5) for k in range(n + 1)]
            if j:
                plant.bridge(last, ring, prev, coords, True)
            last, prev = ring, coords
        plant.cap(ring, True)


def oil(lod, young=False):
    plant = Plant()
    height = 1.65 if young else 9.8

    def trunk(t):
        return V((0.11 * sin(t * pi) ** 2 + 0.24 * t * t, -0.14 * t * t, t * height))

    t_values = [0, 0.045, 0.14, 0.35, 0.58, 0.78, 0.88, 0.94, 1]
    plant.tube(
        [trunk(t) for t in t_values],
        [0.54, 0.46, 0.375, 0.307, 0.302, 0.34, 0.39, 0.42, 0.34],
        [16, 12, 7][lod],
        (0.73, 0.61, 0.48),
    )
    # Broken boots in spirals. The older trunk loses its lower boots.
    for i in range([80, 40, 15][lod]):
        rng = Random(407 + i)
        a = i * 2.39996
        t = 1 - i / [80, 40, 15][lod] * (0.88 if young else 0.44)
        d, side = ray(a), ray(a + pi / 2)
        p = trunk(t)
        root = p + d * (0.295 if t < 0.78 else 0.35)
        tip = root + d * rng.uniform(0.105, 0.239) + UP * rng.uniform(0.12, 0.32)
        hue = kit.srgb(rng.choice(["986c44", "c19765", "775138", "ad8553"]))
        lower = [
            plant.vertex(root + side * x - UP * 0.14, hue * 0.43)
            for x in (-0.165, 0.165)
        ]
        upper = [
            plant.vertex(tip + side * x + UP * rng.uniform(-0.039, 0.039), hue)
            for x in (-0.105, 0.105)
        ]
        back = plant.vertex(root + UP * 0.19, hue * 0.57)
        for face in [
            [*lower, *upper[::-1]],
            [upper[0], upper[1], back],
            [lower[0], upper[0], back],
            [upper[1], lower[1], back],
        ]:
            plant.face(
                face,
                [
                    (u * 0.2, v * 0.24)
                    for u, v in [(0, 0), (1, 0), (1, 1), (0, 1)][: len(face)]
                ],
            )
    for a in (-1.41, 0.8, 3.3):
        fruit(plant, trunk(1), a, lod)
    for i in range([34, 29, 23][lod]):
        rng = Random(i + 404)
        a = i * 2.39996
        t = i / [34, 29, 23][lod]
        d, side = ray(a), ray(a - pi / 2)
        start = trunk(1) + d * 0.18 + UP * (t * 0.62 + 0.07)
        slope = 0.21 + t * 1.26 + rng.uniform(-0.22, 0.17)
        drop = (1 - t) * 1.72 + 0.38
        length = rng.uniform(4.55, 5.85) * (0.72 if young else 1)
        if young:
            slope += 0.46 * (1 - t)
        n = [12, 8, 5][lod]
        tint = np.array([0.44, 0.54, 0.34]) * (1 + 0.79 * t)
        if i < 3:
            tint = np.array([0.68, 0.49, 0.23])
        p = start
        path = [p.copy()]
        phase = rng.random()
        last, prev = None, None
        for k in range(n + 1):
            v = k / n
            b = slope - drop * v**1.18
            if k:
                p += (
                    length / n * (ray(a + 0.14 * sin(a + v * 3)) * cos(b) + UP * sin(b))
                )
                path.append(p.copy())
            normal = UP * cos(b) - d * sin(b)
            edge = []
            for u in (-1, 0, 1):
                offset = side * (0.154 * u) - normal * (
                    0.065 * abs(u) + 0.024 * u * sin(5 * v + a)
                )
                q = p + length * offset
                light = (
                    d * 0.7 + side * u * 0.47 + UP * (0.15 + t) - UP * 0.42 * v
                ).normalized()
                edge.append(
                    plant.vertex(
                        q,
                        tint * (0.62 + 0.38 * v),
                        0.056 * length * v**1.72,
                        phase,
                        light,
                    )
                )
            if k:
                for j in range(2):
                    plant.face(
                        [last[j], last[j + 1], edge[j + 1], edge[j]],
                        [
                            uv(FROND, x / 2, y)
                            for x, y in ((j, prev), (j + 1, prev), (j + 1, v), (j, v))
                        ],
                        True,
                    )
            last, prev = edge, v
        if lod < 2:
            plant.tube(
                path[:3],
                [0.084, 0.062, 0.031],
                3 if lod else 4,
                (0.61, 0.54, 0.25),
                0.006,
                phase,
                True,
            )
    return plant


def canopy(plant, p, spread, lod, seed, dark=1):
    """Short forks and sprays from one terminal branch."""
    rng = Random(seed)
    tint = np.array((0.36, 0.54, 0.38)) * rng.uniform(0.75, 1.33) * dark
    for k in range([11, 8, 5][lod]):
        angle = 2.4 * k + seed
        tilt = rng.uniform(-0.21, 1.1)
        size = spread * rng.uniform(0.76, 1.2) * [1, 1.09, 1.17][lod]
        spray(
            plant,
            p,
            angle,
            tilt,
            size,
            tint * rng.uniform(0.84, 1.12),
            rng.random(),
            0.06 * size,
            lod == 0,
            SPRAY,
        )


def iroko(lod, fork=False):
    plant = Plant()
    seed = 423 if fork else 182

    def trunk(z):
        return UP * z + V(
            (
                0.32 * sin(z * 0.31) + z * (-0.105 if fork else 0.049),
                0.29 * sin(z * 0.44),
                0,
            )
        )

    n = [54, 30, 12][lod]
    levels = [-0.15, 0.12, 0.54, 1.33, 2.73, 4.25, 7, 11, 15, 18, 21, 23, 25]
    if lod == 2:
        levels.remove(0.54)
        levels.remove(21)
    if lod == 0:
        levels[2:5] = [0.28, 0.5, 0.88, 1.24, 1.79, 2.44, 3.29]
    last, prev = None, None
    for j, z in enumerate(levels):
        p = trunk(z)
        ring = []
        for i in range(n):
            a = i * tau / n
            fin = (
                max(0, cos(6 * a)) ** 1.65 * max(0, 1 - z / (4 + sin(3 * a + 1))) ** 1.6
            )
            radius = (
                0.76
                - 0.021 * z
                + fin * (1.77 + 0.6 * sin(a * 3 + 1))
                + 0.065 * cos(3 * a + z)
                + 0.036 * sin(11 * a + z * 1.96)
            )
            ring.append(
                plant.vertex(
                    p
                    + ray(a + 0.067 * sin(z * 1.93 + a) + 0.13 * fin * sin(z + 4 * a))
                    * radius,
                    (0.71, 0.76, 0.65) if z > 0.15 else (0.35, 0.31, 0.22),
                )
            )
        # Each fin gets two vertical charts, measured out from the bole.
        # A continuous unwrap would drag the grain sideways as fins recede.
        chart = []
        for i, idx in enumerate(ring):
            angle = tau * (i + 0.5) / n
            fin = round(angle * 6 / tau) * tau / 6
            axis = ray(fin) * (1 if angle < fin else -1) + ray(fin + pi / 2) * 0.61
            chart.append(
                [
                    ((plant.points[k] - p).dot(axis) * 0.48, z * 0.48)
                    for k in [idx, ring[(i + 1) % n]]
                ]
            )
        if j:
            for i in range(n):
                k = (i + 1) % n
                plant.face(
                    [last[i], last[k], ring[k], ring[i]], prev[i] + chart[i][::-1]
                )
        else:
            plant.cap(ring[::-1])
        last, prev = ring, chart
    plant.cap(ring)
    if lod < 2:
        for i in range(6):
            a = i * tau / 6
            path = [
                trunk(1.2),
                trunk(0.82) + ray(a) * 1.18,
                ray(a + 0.09) * 1.68 + UP * 0.4,
                ray(a + 0.26) * 2.18 + UP * 0.168,
                ray(a + 0.32) * 2.44 + UP * 0.044,
                ray(a + 0.39) * 2.91 - UP * 0.14,
            ]
            plant.tube(
                path,
                [0.34, 0.3, 0.26, 0.18, 0.118, 0.052],
                [7, 4][lod],
                (0.59, 0.65, 0.52),
            )
    for i in range(10):
        rng = Random(seed + i)
        a = i * 2.4 + (0.16 if fork else 0.39)
        z = 13 + i * 1.18 if fork else 16 + i * 0.91
        start = trunk(z)
        direction = ray(a)
        perp = ray(a + pi / 2)
        reach = (8.4 if fork else 6.4) * (1 - 0.047 * i) * rng.uniform(0.71, 1.16)
        height = rng.uniform(3, 6) if fork else rng.uniform(4, 7)
        if fork and i == 0:
            height, reach = 13.2, 9.6
        if fork and i in (1, 3):
            direction = ray(0.35 if i == 1 else -0.2)
            height, reach = 9 + i, 7 + i
        end = start + direction * reach + UP * height
        mid = (
            start.lerp(end, 0.5)
            + UP * rng.uniform(-1.1, 1.3)
            + perp * rng.uniform(-0.8, 0.8)
        )
        elbow = mid.lerp(end, 0.55) - UP * 0.58
        plant.tube(
            [start, start.lerp(mid, 0.42) + UP * 0.58, mid, elbow, end],
            [0.38, 0.31, 0.234, 0.15, 0.07],
            [7, 5, 3][lod],
            (0.8, 0.83, 0.72),
        )
        for k in range(3):
            tip = end
            if k:
                origin = mid if k == 1 else elbow
                tip = (
                    origin
                    + perp * ((-1) ** k * rng.uniform(1.7, 3.4))
                    + UP * rng.uniform(0.91, 2.96)
                )
                if lod < 2:
                    plant.tube(
                        [origin, origin.lerp(tip, 0.61) + direction * 0.61, tip],
                        [0.17, 0.11, 0.039],
                        [5, 3][lod],
                    )
                else:
                    plant.tube([origin, tip], [0.17, 0.039], 3)
            canopy(plant, tip, 4.1 if fork else 3.7, lod, seed + 31 * i + k, 0.8)
    return plant


def mangrove(lod):
    plant = Plant()
    bark = (0.62, 0.53, 0.44)

    def stem(z):
        return V((0.15 * sin(z * 2), -0.07 * z, z))

    plant.tube(
        [stem(z) for z in [1.88, 2.14, 2.36, 3.1, 3.8, 4.6, 5.57, 6.21]],
        [0.069, 0.32, 0.33, 0.28, 0.23, 0.19, 0.13, 0.055],
        [12, 9, 6][lod],
        bark,
    )
    # Keep a crawlway along Y. Endpoints splay out to mud on either bank.
    for i in range([14, 12, 10][lod]):
        rng = Random(971 + i)
        sign = (-1) ** i
        z = 2.04 if i < 3 else rng.uniform(2.1, 3.9)
        p = stem(z)
        foot = V((sign * rng.uniform(0.96, 2.72), rng.uniform(-2.46, 2.27), -0.14))
        side = V((0, rng.uniform(-0.39, 0.39), 0))
        arch = p.lerp(foot, 0.64) + UP * (0.43 * z) + side
        knee = arch.lerp(foot, 0.41) + V((sign * 0.28, 0.11, 0.24))
        path = [
            p,
            p.lerp(arch, 0.5) + UP * 0.12,
            arch,
            knee,
            knee.lerp(foot, 0.57) - side * 0.45,
            foot,
        ]
        if lod < 2:
            path = [V(v) for v in curve(path, np.linspace(0, 1, 11 if lod == 0 else 8))]
        if lod == 2:
            path = [p, arch, knee, foot]
        plant.tube(path, np.linspace(0.185, 0.061, len(path)), [7, 5, 4][lod], bark)
        if lod < 2:
            for j in range([2, 1][lod]):
                q = foot + V((sign * rng.uniform(0.14, 1.05), (-1) ** j * 0.71, 0))
                plant.tube(
                    [
                        knee,
                        knee.lerp(q, 0.37) + side * 0.8 + UP * 0.23,
                        q + UP * 0.29,
                        q,
                    ],
                    [0.085, 0.066, 0.041, 0.032],
                    [5, 3][lod],
                    (0.47, 0.44, 0.39),
                )
    for i in range(9):
        a = i * 2.4
        d = ray(a)
        p = stem(2.94 + i * 0.36)
        end = p + d * (3.56 - 0.24 * i) + UP * (1.08 + 0.38 * sin(i))
        elbow = p.lerp(end, 0.58) + ray(a + 1) * 0.35 + UP * 0.57
        plant.tube([p, elbow, end], [0.165, 0.104, 0.031], [7, 5, 3][lod], bark)
        branch = elbow + ray(a - 1.14) * 1.6 + UP * 0.67
        plant.tube([elbow, branch], [0.091, 0.033], [5, 4, 3][lod], bark)
        for j, tip in enumerate((branch, end)):
            canopy(plant, tip, 1.82, lod, 35 * i + j, 1.35)
            if lod == 0:
                # Long green propagules under the lower sprays.
                q = tip + V((0.03, 0.01, -0.31))
                plant.tube(
                    [tip, q, q - UP * 0.075],
                    [0.009, 0.017, 0.012],
                    4,
                    (0.41, 0.56, 0.18),
                    leaf=True,
                )
    return plant


def plume(plant, box, start, a, length, width, slope, drop, n, tint, seed, torn=False):
    """Fold about the rib, split the edges of older plantain blades."""
    rng = Random(seed)
    phase = rng.random()
    side = ray(a - pi / 2)
    p = start.copy()
    last, prev = None, None
    for k in range(n + 1):
        v = k / n
        b = slope - drop * v
        d = ray(a + 0.14 * sin(4 * v + a))
        if k:
            p += length / n * (d * cos(b) + UP * sin(b))
        normal = UP * cos(b) - d * sin(b)
        edge = []
        for u in (-1, 0, 1):
            offset = side * u + normal * (0.14 * abs(u) + 0.26 * sin(4 * v + a) * u)
            light = (normal + offset * 0.65 + UP * 0.5 + d * 0.29).normalized()
            q = p + offset * width * 0.5
            edge.append(
                plant.vertex(
                    q, tint * (0.66 + 0.34 * v), 0.085 * length * v**1.6, phase, light
                )
            )
        if k:
            for j in range(2):
                quad = [last[j], last[j + 1], edge[j + 1], edge[j]]
                if torn and rng.random() < 0.31 and 1 < k < n:
                    idx = j
                    tip = plant.points[quad[idx]] + normal * rng.uniform(0.05, 0.17)
                    quad[idx] = plant.vertex(
                        tip, tint * 0.84, 0.085 * length * v**1.6, phase, normal
                    )
                plant.face(
                    quad,
                    [
                        uv(box, x / 2, y)
                        for x, y in ((j, prev), (j + 1, prev), (j + 1, v), (j, v))
                    ],
                    True,
                )
        last, prev = edge, v


def plantain(lod):
    plant = Plant()
    crown = V((0.18, 0, 2.49))
    plant.tube(
        [UP * 0, UP * 0.56, UP * 1.45, crown],
        [0.217, 0.193, 0.147, 0.116],
        [14, 10, 6][lod],
        (0.51, 0.62, 0.23),
    )
    for i in range([13, 11, 9][lod]):
        t = i / [13, 11, 9][lod]
        a = i * 2.4
        d = ray(a)
        start = crown - UP * (0.28 * (1 - t))
        p = start + d * (0.52 - 0.28 * t) + UP * (0.18 + 0.45 * t)
        plant.tube(
            [start, p, p + d * 0.11 + UP * 0.04],
            [0.068, 0.031, 0.016],
            [6, 4, 3][lod],
            (0.61, 0.68, 0.21),
            leaf=True,
        )
        tint = (
            np.array([0.49, 0.73, 0.36]) * (0.6 + 0.59 * t)
            if i > 1
            else np.array([0.75, 0.47, 0.19])
        )
        plume(
            plant,
            BROAD,
            p,
            a,
            2.4 + 0.49 * sin(i),
            0.83,
            0.08 + t * 1.72,
            1.86 - 1.16 * t,
            [15, 9, 6][lod],
            tint,
            i,
            torn=i < 9,
        )
        # Loose sheaths slide down the green pseudostem.
        if lod < 2 and i < 7:
            path = [
                start - d * 0.04,
                start + d * 0.22 - UP * 0.29,
                start + d * 0.26 - UP * 1.09,
                start + d * 0.38 - UP * 1.44,
            ]
            plant.tube(path, [0.075, 0.089, 0.061, 0.016], 4, (0.82, 0.57, 0.34))
    centre = crown + V((0.05, -0.59, -0.49))
    plant.tube(
        [crown, centre + UP * 0.65, centre + UP * 0.4, centre - UP * 0.73],
        [0.064, 0.043, 0.033, 0.014],
        5,
        (0.38, 0.53, 0.17),
        leaf=True,
    )
    for j in range([4, 4, 3][lod]):
        for i in range([8, 6, 5][lod]):
            d = ray(i * tau / [8, 6, 5][lod] + j * 0.46)
            p = centre + UP * (0.19 - j * 0.126)
            path = [
                p,
                p + d * 0.14 - UP * 0.03,
                p + d * 0.23 + UP * 0.045,
                p + d * 0.264 + UP * 0.157,
            ]
            if lod == 0:
                path = [V(v) for v in curve(path, np.linspace(0, 1, 7))]
                plant.tube(
                    path,
                    [0.023, 0.039, 0.043, 0.044, 0.041, 0.026, 0.012],
                    6,
                    (0.43 - 0.035 * j, 0.59 - 0.044 * j, 0.084),
                    leaf=True,
                )
                kernel(plant, path[-1], UP, 0.014, 0.017, kit.srgb("412e24"))
            else:
                plant.tube(
                    path,
                    [0.026, 0.044, 0.041, 0.012],
                    4 if lod == 1 else 3,
                    (0.41, 0.57, 0.09),
                    leaf=True,
                )
    bud = centre - UP * 0.62
    plant.tube(
        [bud + UP * 0.1, bud, bud - UP * 0.09, bud - UP * 0.19],
        [0.04, 0.081, 0.063, 0.005],
        9,
        kit.srgb("763e46"),
        leaf=True,
    )
    return plant


def ground(lod, kind):
    plant = Plant()
    rng = Random(942)
    if kind == "grass":
        for i in range([60, 34, 16][lod]):
            a = i * 2.4
            p = ray(a) * rng.uniform(0.005, 0.12) - 0.011 * UP
            side = ray(a - pi / 2) * rng.uniform(0.006, 0.014)
            height = rng.uniform(0.14, 0.42)
            hue = kit.srgb(rng.choice(["758c37", "7b9b39", "9db04a", "537233"]))
            last = None
            for k, v in enumerate(
                [0, 0.3, 0.59, 0.83, 1] if lod == 0 else [0, 0.64, 1]
            ):
                q = (
                    p
                    + UP * (height * (v - 0.29 * v**3))
                    + ray(a) * height * v * v * 0.53
                )
                row = [
                    plant.vertex(
                        q + side * s * (1 - v * v * 0.96),
                        hue * (0.32 + 0.68 * v),
                        0.042 * v * v,
                        i * 0.38 % 1,
                        (ray(a) * 0.85 + UP * v).normalized(),
                    )
                    for s in (-1, 1)
                ]
                if k:
                    plant.face(
                        [*last, *row[::-1]],
                        [uv(SOLID, u, t) for u, t in [(0, 0), (1, 0), (1, 1), (0, 1)]],
                        True,
                    )
                last = row
        return plant
    fern = kind == "fern"
    for i in range([14, 11, 8][lod] if fern else [9, 7, 5][lod]):
        a = i * 2.4
        t = i / ([14, 11, 8][lod] if fern else [9, 7, 5][lod])
        hue = np.array([0.32, 0.53, 0.34]) * (0.8 + 0.75 * t)
        if fern:
            plume(
                plant,
                FERN,
                ray(a) * 0.039,
                a,
                rng.uniform(0.55, 0.92),
                0.19,
                0.99 + t * 0.6,
                1.91 - 0.97 * t + 0.22 * sin(i * 5),
                [9, 6, 4][lod],
                hue,
                i,
            )
        else:
            p = ray(a) * rng.uniform(0.16, 0.35) + UP * rng.uniform(0.36, 0.92)
            plant.tube(
                [ray(a) * 0.082, p * 0.73 + UP * 0.04, p],
                [0.014, 0.008, 0.006],
                [5, 4, 3][lod],
                (0.21, 0.37, 0.123),
                leaf=True,
            )
            plume(
                plant,
                BROAD,
                p - 0.019 * (ray(a) * cos(0.71 + t * 0.79) + UP * sin(0.71 + t * 0.79)),
                a,
                0.55,
                0.39,
                0.71 + t * 0.79,
                1.67,
                [9, 6, 4][lod],
                hue,
                i,
            )
    return plant


PLANTS = {
    "plantain": plantain,
    "fern": lambda lod: ground(lod, "fern"),
    "broad": lambda lod: ground(lod, "broad"),
    "grass": lambda lod: ground(lod, "grass"),
    "mangrove": mangrove,
    "iroko": iroko,
    "fork": lambda lod: iroko(lod, True),
    "ceiba": ceiba,
    "oil": oil,
    "young": lambda lod: oil(lod, True),
    "shy": shy,
    "carried": lambda lod: shy(lod, carry=True),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("names", nargs="*")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    kit.reset()
    mats = materials(out)
    for kind in args.names or PLANTS:
        for lod in range(3):
            name = f"{kind}_lod{lod}"
            obj = PLANTS[kind](lod).build(name, mats)
            if kind == "ceiba" and lod < 2:
                kit.shade_vertices(
                    obj, [obj], strength=0.48, rays=12, reach=1.6, floor=0
                )
            bpy.context.view_layer.update()
            size = (
                shy_export(obj, out, lod, kind == "carried")
                if kind in ("shy", "carried")
                else kit.export(obj, str(out / f"{name}.glb"))
            )
            print(
                json.dumps(
                    {
                        "model": name,
                        "triangles": kit.triangles(obj),
                        "bytes": size,
                        "metres": list(obj.dimensions),
                    }
                )
            )
            bpy.data.objects.remove(obj, do_unlink=True)


if __name__ == "__main__":
    main()
