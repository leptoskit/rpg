"""The doe from The Shy Leaf. Profiles are in mm, +X towards the nose, +Y left.

blender -b -t 4 --factory-startup --python-exit-code 1 -P art/blender/goat.py -- OUT [--clay | --strands | --model] [--reuse]
"""

import argparse
import json
import os
import sys
from math import copysign, cos, exp, radians, sin, tau
from pathlib import Path

import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
import bpy
import gpu_textures
import kit
from mathutils import Vector

# Each rib gives x, height, half width, depth radius and inclination. Turn the
# plane of the ribs through the brisket to keep the throat continuous.
BARREL = [
    (-302, 352, 0, 0, 0),
    (-293, 349, 43, 62, 0),
    (-273, 348, 69, 80, 0),
    (-252, 345, 88, 97, 0),
    (-217, 344, 98, 109, 0),
    (-175, 337, 100, 114, 0),
    (-138, 327, 103, 112, 0),
    (-94, 306, 114, 126, 0),
    (-36, 299, 121, 128, 0),
    (16, 298, 123, 128, 0),
    (66, 301, 117, 130, 0),
    (108, 305, 106, 134, 2),
    (149, 311, 99, 129, 9),
    (189, 320, 92, 129, 16),
    (214, 347, 83, 112, 25),
    (246, 382, 76, 96, 36),
    (263, 415, 68, 83, 47),
    (278, 452, 59, 72, 53),
    (297, 489, 54, 66, 53),
    (328, 517, 53, 61, 42),
    (354, 530, 50, 49, 34),
    (388, 546, 0, 0, 30),
]


def trunk(i, x, z, w, d, angle, y, v):
    """Hip points, hollow of the flank, ribs and shoulder under the coat."""
    z += cos(angle) * v * d
    x -= sin(angle) * v * d
    if i <= 16:
        crest = exp(-(((z - 413) / 32) ** 2) - ((x + 177) / 42) ** 2)
        tuck = exp(-(((z - 352) / 60) ** 2) - ((x + 118) / 38) ** 2)
        blade = exp(-(((x + 0.48 * (z - 360) - 165) / 43) ** 2) - ((z - 365) / 87) ** 2)
        rib = exp(-(((x - 14 + 0.29 * (z - 323)) / 88) ** 2) - ((z - 337) / 59) ** 2)
        w = w * (1 - 0.14 * v - 0.10 * v * v) + 38 * crest - 26 * tuck + 31 * blade
        w += 8 * exp(-(((x - 129 + 0.48 * (z - 374)) / 15) ** 2) - ((z - 370) / 60) ** 2)
        w -= 10 * exp(-(((x - 102 + 0.46 * (z - 354)) / 18) ** 2) - ((z - 346) / 74) ** 2)
        w += 3.1 * rib * cos((x + 0.31 * z) / 6.5)
        z += max(0, v) ** 12 * (3 + 15 * exp(-(((x - 125) / 38) ** 2)))
        z += 13 * exp(-(((x + 185) / 39) ** 2) - ((abs(y) - 0.54) / 0.21) ** 2) * max(0, v) ** 3
        if 11 <= i <= 14:
            w *= 1 - 0.27 * max(0, -v) ** 2
    if i >= 15:
        keel = max(0, -v) ** 10 * (7, 11, 9, 4, 0, 0, 0)[i - 15]
        x += sin(angle) * keel
        z -= cos(angle) * keel
        # Two oblique folds above the breastbone and a narrow windpipe.
        w *= 1 + 0.08 * v - 0.27 * min(0, v) ** 2
        w += 2.6 * exp(-(((z - 400) / 60) ** 2)) * sin((x - 0.34 * z) / 7)
    # Short loin between shoulder and pelvis. The upper and lower
    # halves of each rib meet at the same station.
    x += 48 * min(1, max(0, (110 - x) / 270))
    return x, w * y, z


SKULL = [
    (284, 550, 0, 0, 0),
    (294, 554, 35, 38, 0),
    (305, 550, 62, 65, 0),
    (334, 552, 70, 77, 0),
    (355, 546, 79, 85, 0),
    (372, 543, 79, 82, 0),
    (385, 543, 76, 73, 0),
    (398, 544, 70, 62, 0),
    (412, 537, 66, 56, 0),
    (426, 532, 60, 48, 0),
    (440, 528, 53, 44, 0),
    (455, 524, 48, 42, 0),
    (466, 521, 44, 40, 0),
    (476, 518, 43, 36, 0),
    (485, 514, 40, 34, 0),
    (492, 512, 39, 32, 0),
    (497, 511, 38, 31, 0),
    (502, 510, 38, 29, 0),
    (506, 509, 36, 28, 0),
    (509, 509, 34, 26, 0),
    (512, 510, 30, 23, 0),
    (514, 510, 25, 20, 0),
    (516, 511, 20, 16, 0),
    (518, 512, 13, 11, 0),
    (519, 512, 8, 7, 0),
    (520, 512, 0, 0, 0),
]
JAW = [
    (337, 502, 0, 0, 0),
    (353, 498, 43, 32, 0),
    (376, 492, 52, 29, 0),
    (398, 487, 51, 22, 0),
    (419, 483, 40, 20, 0),
    (435, 480, 36, 19, 0),
    (450, 475, 36, 18, 0),
    (464, 474, 35, 17, 0),
    (478, 474, 34, 17, 0),
    (490, 474, 32, 16, 0),
    (498, 474, 29, 14, 0),
    (503, 475, 24, 11, 0),
    (506, 477, 17, 8, 0),
    (509, 480, 0, 0, 0),
]
# X, height, transverse and sagittal radii. The kink at the point
# of the hock is higher than the joint, at the end of the Achilles.
FORE = [
    (136, 431, 0, 0),
    (143, 408, 22, 32),
    (164, 377, 38, 57),
    (183, 337, 45, 58),
    (176, 288, 49, 60),
    (160, 254, 41, 53),
    (155, 233, 37, 45),
    (161, 207, 31, 35),
    (177, 168, 15, 20),
    (182, 155, 14, 16),
    (185, 139, 17, 21),
    (184, 126, 12, 14),
    (180, 93, 10, 12),
    (177, 63, 10, 13),
    (176, 52, 14, 16),
    (182, 40, 13, 16),
    (190, 27, 16, 19),
    (193, 19, 0, 0),
]
HIND = [
    (-203, 430, 0, 0),
    (-206, 412, 29, 46),
    (-209, 388, 48, 65),
    (-211, 344, 52, 76),
    (-201, 299, 59, 82),
    (-192, 267, 54, 78),
    (-184, 238, 48, 68),
    (-196, 219, 40, 56),
    (-221, 192, 20, 36),
    (-238, 178, 15, 26),
    (-242, 166, 16, 19),
    (-236, 149, 12, 15),
    (-230, 105, 11, 13),
    (-224, 76, 10, 12),
    (-221, 63, 12, 14),
    (-220, 51, 15, 17),
    (-214, 39, 14, 15),
    (-208, 26, 14, 18),
    (-206, 18, 0, 0),
]
TAIL = [
    (-253, 398, 0, 0, 121),
    (-275, 414, 16, 18, 128),
    (-295, 432, 20, 21, 126),
    (-309, 452, 18, 17, 114),
    (-317, 470, 13, 13, 101),
    (-322, 483, 8, 8, 95),
    (-324, 493, 0, 0, 96),
]


# Retain the actual contact rings and joint rows as contours disappear.
# For each part give the sides at L1–3, then the retained rows at L2/3.
DETAIL = {
    "body": ((32, 18, 10), None, (1, 3, 4, 6, 8, 10, 12, 14, 16, 18, 20)),
    "face": ((48, 26, 14), (1, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 17, 19, 21, 23), (1, 3, 5, 7, 9, 11, 14, 18, 21, 23)),
    "jaw": ((16, 10, 8), (1, 3, 5, 7, 9, 11, 12), (1, 4, 7, 10, 12)),
    "tail": ((12, 8, 6), (1, 2, 3, 5), (1, 3, 5)),
    "fore": ((14, 10, 6), (1, 3, 4, 5, 6, 7, 9, 10, 11, 13, 14, 16), (2, 4, 6, 8, 10, 12, 14, 16)),
    "hind": ((14, 10, 6), (1, 3, 4, 5, 6, 7, 8, 10, 11, 13, 15, 17), (2, 4, 6, 8, 10, 12, 15, 17)),
    "Dew": ((6, 4, 0), (2,), ()),
    "Hoof": ((10, 8, 5), (2, 4, 6), (2, 6)),
    "horn": ((12, 8, 5), (1, 4, 8, 12, 16, 20, 24, 27, 29), (1, 10, 20, 27)),
    "ear": ((20, 12, 8), (1, 2, 4, 6, 8, 9), (2, 4, 6, 8)),
    "eye": ((22, 12, 6), (5, 8, 10, 12), (7, 12)),
    "rim": ((24, 12, 0), (2, 4, 6, 7, 8), ()),
    "mouth": ((10, 6, 4), (1, 3), (3,)),
}
BUDGET = (45000, 15000, 5000, 1500)


class Doe:
    def __init__(self, level):
        self.level = level
        self.points, self.faces, self.uv, self.parts, self.charts = [], [], [], [], []

    def loft(self, name, rect, rings, sides, point, *, smooth=False):
        """Skin a closed set of sections. Subdivide in the long direction
        only on organic forms. Preserve the hard keratin and lid margins."""
        n = sides
        rows = list(range(rings))
        if self.level:
            part = name.split(".")[0]
            if part.endswith(("Dew", "Hoof")):
                part = part[4:]
            counts, middle, far = DETAIL[part]
            n = counts[self.level - 1]
            if not n:
                return
            retained = (None, middle, far)[self.level - 1]
            if retained:
                rows = [0, *retained, rings - 1]
            elif part == "horn":
                rows = [0, *range(1, rings - 1, 2), rings - 1]
        elif smooth:
            rows = sorted(rows + [i + 0.5 for i in range(1, rings - 2)])
        # Five-texel gutters keep adjacent charts apart at lower mip levels.
        x, y, w, h = rect
        self.charts.append((name, rect, point, rings))
        previous = []
        last = 0
        for i in rows:
            indices = []
            for j in range(1 if i in (0, rings - 1) else n):
                indices.append(len(self.points))
                if isinstance(i, float):
                    a, b, c, d = (Vector(point(int(i) + k, j / n)) for k in (-1, 0, 1, 2))
                    vertex = (9 * (b + c) - a - d) / 16
                else:
                    vertex = Vector(point(i, j / n))
                if name == "face":
                    vertex.x, vertex.z = muzzle(*vertex)
                if name == "body":
                    x0, y0, z0 = vertex
                    # Last ribs and the two edges of the scapular spine.
                    ridge = x0 + 0.32 * (z0 - 320)
                    wave = cos((ridge - 18) * 0.28) * exp(-(((ridge - 19) / 48) ** 2) - ((z0 - 324) / 61) ** 2)
                    vertex.y += copysign(1, y0) * 1.9 * wave
                    shoulder = exp(-(((x0 - 199) / 26) ** 2) - ((z0 - 327) / 28) ** 2)
                    vertex.y += copysign(1, y0) * 13 * shoulder
                    vertex.x += 6 * shoulder
                self.points.append(vertex / 1000)
                self.parts.append((name, i, j / n))
            if previous:
                for j in range(n):
                    a, b = j / n, (j + 1) / n
                    face, tex = [], []
                    for ring, k, t in [
                        (previous, j, last),
                        (previous, j + 1, last),
                        (indices, j + 1, i),
                        (indices, j, i),
                    ]:
                        if len(ring) == 1 and ring[0] in face:
                            continue
                        face.append(ring[k % len(ring)])
                        u = (a + b) / 2 if len(ring) == 1 else k / n
                        tex.append(((x + 5 + (w - 10) * u) / 2048, (y + 5 + (h - 10) * t / (rings - 1)) / 2048))
                    self.faces.append(face)
                    self.uv.extend(tex)
            previous, last = indices, i

    def ribs(self, name, rect, profile, sides, offset=0):
        def point(i, u):
            x, z, w, d, *angle = profile[i]
            a = radians(angle[0] if angle else -90)
            y, v = sin(tau * u), -cos(tau * u)
            if name == "body":
                return trunk(i, x, z, w, d, a, y, v)
            if name.startswith(("fore.", "hind.")):
                s = 1 if name.endswith(".L") else -1
                if i <= 7:
                    y *= 1 + 0.09 * s * y * (1 - 0.8 * v)
                if 8 <= i <= 14:
                    # Two sides of the extensor tendon, and a hard front ridge.
                    y *= 1 - 0.17 * max(0, -v) - 0.115 * exp(-(((v + 0.36) / 0.16) ** 2))
                    v = copysign(abs(v) ** 0.89, v)
                if name.startswith("hind.") and 7 <= i <= 10:
                    y *= 1 - 0.57 * max(0, -v) ** 2 - 0.47 * exp(-(((v + 0.65) / 0.16) ** 2))
                    v -= 0.045 * max(0, -v) ** 6
            if name in {"face", "jaw"}:
                y = copysign(abs(y) ** 0.83, y)
                v = copysign(abs(v) ** 0.81, v)
                if name == "face":
                    h = z + v * d
                    orbit = exp(-(((x - 399) / 20) ** 2) - ((h - 563) / 13) ** 2)
                    brow = exp(-(((x - 393) / 22) ** 2) - ((h - 582 + 0.3 * (x - 398)) / 10) ** 2)
                    cheek = exp(-(((x - 386) / 37) ** 2) - ((h - 535 + 0.5 * (x - 398)) / 14) ** 2)
                    tear = exp(-(((x - 414 + 0.42 * (h - 547)) / 5.2) ** 2) - ((h - 547) / 14) ** 2)
                    w += (
                        8 * brow
                        - 14 * orbit
                        + 15 * cheek
                        - 5 * tear
                        - 13 * exp(-(((x - 414) / 14) ** 2) - ((h - 563) / 10) ** 2)
                        - 2 * exp(-(((x - 418) / 20) ** 2) - ((h - 526) / 18) ** 2)
                    )
                    z -= max(0, -v) ** 2 * (4 * exp(-(((x - 367) / 48) ** 4)) + 6 * exp(-(((x - 411) / 29) ** 4)))
                    z -= 4.7 * max(0, -v) ** 1.3 * exp(-(((x - 493) / 23) ** 2))
                    z += 2.1 * max(0, -v) ** 1.7 * exp(-(((x - 453) / 21) ** 2))
                    if i >= 10:
                        w *= 1 - 0.17 * max(0, v) ** 2 * min(1, (x - 425) / 19)
                        return x, w * y, z + v * d
                else:
                    w *= 1 - 0.21 * max(0, -v) ** 2 - 0.17 * exp(-(((x - 393) / 55) ** 4))
                    z += 2.1 + 2.3 * exp(-(((x - 450) / 24) ** 2))
                    if x > 430:
                        w += 1.8 * exp(-(((z + d * v - 482) / 3) ** 2))
            centre = offset(i) if callable(offset) else offset
            if name == "tail" or name.startswith("hind"):
                x += 48
            return x - sin(a) * v * d, centre + w * y, z + cos(a) * v * d

        self.loft(name, rect, len(profile), sides, point, smooth=True)

    def build(self):
        self.ribs("body", (0, 0, 1170, 1050), BARREL, 52)
        self.ribs("face", (1170, 0, 878, 608), SKULL, 92)
        self.ribs("jaw", (1170, 608, 570, 310), JAW, 26)
        self.ribs("tail", (1170, 918, 300, 222), TAIL, 16)
        for side, s in enumerate((-1, 1)):
            suffix = ".L" if s == 1 else ".R"
            self.leg(side, s, suffix, True)
            self.leg(side + 2, s, suffix, False)
            self.horn(side, s, suffix)
            self.ear(side, s, suffix)
            self.eye(side, s, suffix)
        self.muzzle()
        return self.mesh()

    def mesh(self):
        mesh = bpy.data.meshes.new("doe")
        mesh.from_pydata(self.points, [], self.faces)
        mesh.update()
        # Ease the small folds across the loft stations, keeping hoof edges hard.
        import bmesh

        bm = bmesh.new()
        bm.from_mesh(mesh)
        soften = [v for v in bm.verts if self.parts[v.index][0] in {"face", "body", "jaw", "ear.L", "ear.R"}]
        for _ in range((3, 1, 0, 0)[self.level]):
            bmesh.ops.smooth_vert(bm, verts=soften, factor=0.27, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.polygons.foreach_set("use_smooth", np.ones(len(self.faces), dtype=bool))
        for name in ("Coat", "Marks"):
            layer = mesh.uv_layers.new(name=name)
            layer.data.foreach_set("uv", np.asarray(self.uv, dtype=np.float32).ravel())
        mesh.uv_layers.active_index = 0
        tint = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        tint.data.foreach_set("color", np.ones(4 * len(self.points), dtype=np.float32))
        obj = bpy.data.objects.new(f"village_doe_lod{self.level}", mesh)
        bpy.context.collection.objects.link(obj)

        # Carry the barrel normal over the broad muscle insertions. The
        # separate limb loops can then fold well under the chest.
        def region(prefix):
            return BVHTree.FromPolygons(self.points, [f for f in self.faces if self.parts[f[0]][0].startswith(prefix)])

        barrel, muscles = region("body"), region(("fore.", "hind."))
        # Blend the broad orbital muscles into the temple. Only adjust
        # normals here. Projecting the lid mesh onto the skull can break
        # the clearance over a rotating globe.
        skin = region("face")
        normals = [v.normal.copy() for v in mesh.vertices]
        for k, (name, i, u) in enumerate(self.parts):
            if name.startswith("rim.") and i in (1, 2, 3, 4):
                _, normal, _, _ = skin.find_nearest(mesh.vertices[k].co)
                blend = (0, 1, 0.99, 0.86, 0.36)[i]
                normals[k] = normals[k].lerp(normal, blend).normalized()
        for k, (name, _, _) in enumerate(self.parts):
            point = self.points[k]
            if point.z > 0.22 and (name == "body" or name.startswith(("fore.", "hind."))):
                other = muscles if name == "body" else barrel
                _, normal, _, d = other.find_nearest(point)
                if normal.dot(normals[k]) <= 0:
                    continue
                fade = min(1, (point.z - 0.22) / 0.11)
                amount = 0.5 * fade * exp(-((d / 0.026) ** 2))
                normals[k] = normals[k].lerp(normal, amount).normalized()
        mesh.normals_split_custom_set_from_vertices(normals)
        return obj

    def leg(self, index, s, suffix, front):
        name = "fore" if front else "hind"
        foot, spread = (190, 70) if front else (-208, 76)
        self.ribs(
            name + suffix,
            (index * 288, 1050, 288, 694),
            FORE if front else HIND,
            22,
            lambda i: s * (spread + min(0, i - 6) * 3),
        )
        section = [
            (-5, 36, 0, 0),
            (-5, 32, 12, 8),
            (-2, 28, 15, 9),
            (1, 22, 18, 10),
            (6, 11, 23, 10.2),
            (8, 2, 25, 10.5),
            (8, 0, 24, 10),
            (6, 0, 0, 0),
        ]
        for toe in (-1, 1):
            heel = foot - 28
            self.ribs(
                name + "Dew" + suffix,
                (1576 + (index * 2 + (toe + 1) // 2) * 59, 1920, 59, 128),
                [(heel + 4, 57, 0, 0), (heel, 52, 5, 6), (heel - 3, 46, 4, 5), (heel - 7, 40, 0, 0)],
                8,
                s * spread + toe * 9,
            )

            def claw(i, u, toe=toe):
                x, z, r, w = section[i]
                t = -cos(tau * u)
                lateral = sin(tau * u)
                # A flat medial wall, a wider heel and a polished, splayed point.
                width = w * (1 - 0.2 * t)
                gap = (0.7 + 0.03 * (33 - z)) * (1 + 0.68 * t)
                y = toe * (gap + width) + lateral * width * (1 + 0.06 * toe * lateral)
                return foot + x + r * t + (0 if front else 48), s * spread + y, z

            self.loft(name + "Hoof" + suffix, (index * 288 + (toe + 1) * 72, 1744, 144, 176), len(section), 14, claw)

    def horn(self, side, s, suffix):
        def point(i, u):
            t = i / 30
            p = t * (0.88 if s < 0 else 1)
            r = (22 - 9.3 * p - 10 * p * p) * (1 + 0.024 * sin(69 * p + 0.4 * sin(tau * u)))
            if i in (0, 30):
                r = 0
            a = 1.68 + 1.08 * p
            v = -cos(tau * u) * r * 1.21
            # Overlying growth rings, with the worn right tip cut on a bias.
            z = 608 + 119 * p - 51 * p * p + (6 * p if s > 0 else -6 * p) + v * cos(a)
            if s < 0 and i > 27:
                z += 1.9 * sin(tau * u) * (i == 29)
            return 340 - 10 * p - 62 * p * p - v * sin(a), s * (34 + 66 * p + 26 * p * p) + r * sin(tau * u), z

        self.loft("horn" + suffix, (1470 + side * 289, 918, 289, 222), 31, 16, point)

    def ear(self, side, s, suffix):
        # The hollow is deep at the root. The rim rolls forward then flares
        # into a thin, slightly recurved point. Right ear towards the voice.
        path = [
            (49, 0, 0),
            (63, 15, 18),
            (74, 21, 23),
            (85, 23, 29),
            (99, 21, 33),
            (116, 18, 33),
            (133, 14, 30),
            (148, 12, 26),
            (161, 9, 20),
            (173, 6, 13),
            (179, 0, 0),
        ]

        def point(i, u):
            length, d, w = path[i]
            t = i / 10
            h = -cos(tau * u)
            a = -s * sin(tau * u)
            cavity = max(0, a)
            cup = a - 1.64 * cavity**3.4
            cup += 0.87 * exp(-(((h + 0.08 + 0.5 * t) / 0.16) ** 2)) * cavity
            cup += 1.3 * exp(-(((abs(h) - 0.84) / 0.14) ** 2)) * cavity
            roll = radians((16 + 8 * t) if s < 0 else (39 + 53 * t))
            t2 = t * t
            along = length - ((43 * t2 - 18 * t) if s < 0 else -49 * t)
            if s < 0:
                w *= 1.21
                d *= 1.38
                if i >= 7:
                    w += (4, 5, 1, 0)[i - 7]
            x = 343 - 24 * t + (79 * t if s < 0 else 0) + d * cup * cos(roll) - w * h * sin(roll)
            z = 578 + 32 * t - 12 * t**3 + 6 * t**10 + w * h * cos(roll) + sin(roll) * d * cup
            if s < 0:
                z += 49 * t - 12 * t * t
                x += 0.37 * w * h * t
                along -= 0.45 * w * h * t
            else:
                z += 24 * t
            return x, s * along, z

        self.loft("ear" + suffix, (1152 + side * 448, 1140, 448, 360), len(path), 32, point, smooth=True)

    def eye(self, side, s, suffix):
        from goat_rig import orbit

        centre, axis, forward = orbit(s)
        up = Vector((0, 0, 1))

        def globe(i, u):
            t = tau * (1 - i / 14) / 2
            return centre + 15.1 * (axis * cos(t) - sin(t) * (s * sin(tau * u) * forward + cos(tau * u) * up))

        self.loft("eye" + suffix, (1152 + 448 * side, 1500, 448, 288), 15, 40, globe)

        def lid(i, u):
            a = -s * sin(tau * u)
            h = -cos(tau * u)
            if i in (0, 10):
                return centre - axis * 17
            if i < 3:
                radius, depth = (23, -11) if i == 1 else (22, 1.9)
                return centre + axis * depth + radius * (a * forward + 0.85 * h * up)
            # The wet edge follows a parallel on the sphere. Close it
            # by rotating that parallel, including the tear corner.
            radius, width, opening = [
                (19.25, 74, 37),
                (17.84, 67, 21),
                (16.93, 64, 10),
                (16.15, 62, 3),
                (15.96, 61, 0),
                (15.86, 63, 4),
                (16.16, 68, 14),
            ][i - 3]
            az = radians(width * a)
            el = radians((8.5 + opening if h > 0 else -27 - opening) * abs(h) ** 0.85 - 6 * a**4)
            return centre + radius * (sin(az) * forward + cos(az) * (axis * cos(el) + up * sin(el)))

        self.loft("rim" + suffix, (1152 + 448 * side, 1788, 448, 132), 11, 48, lid)

    def muzzle(self):
        self.ribs(
            "mouth",
            (480, 1920, 200, 128),
            [
                (390, 489, 0, 0, 0),
                (418, 490, 30, 14, 0),
                (446, 491, 31, 11, 0),
                (475, 485, 28, 10, 0),
                (497, 484, 23, 6, 0),
                (510, 484, 0, 0, 0),
            ],
            14,
        )


def muzzle(x, y, z):
    """Carve paired comma slits directly into the rounded end of the face."""
    t = min(1, max(0, (x - 487) / 25))
    a = abs(y)
    # Nasal pad rolls down into the cleft. Wing curls over a slit
    # that narrows to a point as it runs away from the midline.
    dz = z - 507 - 0.71 * (a - 11) - 0.027 * (a - 11) ** 2
    slit = ((a - 13) / 7.9) ** 2 + (dz / (4.25 - 0.12 * (a - 15))) ** 2
    lip = exp(-(((slit**0.5 - 1.23) / 0.34) ** 2))
    x += t * (2.6 * lip - 12 * exp(-(slit**1.3)))
    x += 2.6 * t * exp(-(((z - 518) / 15) ** 2)) * exp(-((y / 24) ** 4))
    x -= 2.5 * t * exp(-(((z - 492) / 8) ** 2)) * exp(-((y / 20) ** 4))
    x -= 4.3 * exp(-((y / 2.85) ** 2)) * exp(-(((z - 496) / 14) ** 2)) * t
    z += 2.1 * exp(-((y / 4) ** 2)) * max(0, (500 - z) / 15) * t
    return x, z


def export(out, rig, models):
    from goat_motion import animate

    actions = animate(rig)
    for obj in models:
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = rig.obj
        rig.obj.select_set(True)
        obj.select_set(True)
        path = out / (obj.name + ".glb")
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=True,
            export_tangents=True,
            export_vertex_color="MATERIAL",
            export_yup=True,
            export_animation_mode="ACTIONS",
            export_frame_range=False,
            export_force_sampling=True,
            export_optimize_animation_size=True,
            export_anim_single_armature=True,
        )
        # Preserve coverage within each lock, including sparse whisker
        # tiles. The packer addresses PNG rows from the top.
        document, data = gpu_textures.read(path)
        level = int(obj.name[-1])
        for image in document["images"]:
            extras = image.setdefault("extras", {})
            if image["name"] == "guard":
                extras["alphaTiles"] = {str(i): [128 * (i % 4), 384 - 128 * (i // 4), 128, 0.5] for i in range(16)}
                extras["maxSide"] = (512, 256, 128)[level]
            else:
                extras["maxSide"] = (2048, 1024, 512, 512)[level]
        gpu_textures.write(path, document, data)
        print(
            json.dumps(
                {
                    "file": path.name,
                    "bytes": path.stat().st_size,
                    "bones": len(rig.joints),
                    "triangles": kit.triangles(obj),
                    "actions": list(actions),
                }
            )
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--clay", action="store_true")
    mode.add_argument("--model", action="store_true", help="Export all levels without rendering")
    mode.add_argument("--strands", action="store_true", help="Render the individual undercoat hairs in Cycles")
    parser.add_argument("--reuse", action="store_true", help="Use existing colour, normal and ORM maps for export")
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = opts.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    kit.reset()
    from goat_coat import bake
    from goat_fibres import atlas, groom, undercoat
    from goat_rig import skeleton, weights

    models = []
    if opts.clay:
        from scene import flat

        Doe(0).build().data.materials.append(flat("clay", (0.36, 0.33, 0.31)))
    elif opts.strands:
        from goat_look import setup, shot
        from goat_strands import strand_model

        doe = Doe(0)
        obj = doe.build()
        bake(doe, out, strand_model(doe, obj))
        undercoat(doe, obj, kit.load_maps("goat", out))
        rig = skeleton()
        rig.bind(obj, (weights(*p) for p in doe.parts))
        groom(doe, obj, rig, atlas(out))
        setup()
        shot(out / "pictures", "strands", (0.86, -0.52, 0.63), (0.394, 0, 0.55), 0.392, (620, 496))
        return
    else:
        rig = skeleton()
        guard = atlas(out)
        for level, limit in enumerate(BUDGET):
            doe = Doe(level)
            obj = doe.build()
            if level == 0:
                if not opts.reuse:
                    bake(doe, out)
                maps = kit.load_maps("goat", out)
            undercoat(doe, obj, maps)
            rig.bind(obj, (weights(*p) for p in doe.parts))
            groom(doe, obj, rig, guard)
            assert kit.triangles(obj) <= limit
            models.append(obj)
            obj.hide_render = level != 0
        export(out, rig, models)
        from goat_sheet import manifest

        manifest(out)
    if opts.model:
        return
    from goat_look import proofs

    proofs(out, opts.clay)


if __name__ == "__main__":
    main()
