"""The doe from The Shy Leaf. Profiles are in mm, +X towards the nose, +Y left.

blender -b --factory-startup --python-exit-code 1 -P art/blender/goat.py -- OUT [--clay | --reuse]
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
import bpy
import kit
from mathutils import Vector

# Each rib gives x, height, half width, depth radius and inclination. Turn the
# plane of the ribs through the brisket to keep the throat continuous.
BARREL = [
    (-293, 348, 0, 0, 0),
    (-288, 350, 45, 47, 0),
    (-274, 345, 74, 70, 0),
    (-254, 345, 89, 90, 0),
    (-216, 343, 98, 108, 0),
    (-173, 339, 103, 118, 0),
    (-138, 319, 111, 132, 0),
    (-92, 300, 134, 141, 0),
    (-40, 287, 143, 144, 0),
    (13, 289, 139, 140, 0),
    (68, 300, 128, 133, 0),
    (110, 309, 108, 134, 3),
    (148, 310, 102, 134, 10),
    (187, 301, 96, 141, 19),
    (213, 318, 90, 123, 29),
    (235, 367, 77, 101, 42),
    (255, 407, 67, 87, 52),
    (277, 454, 58, 73, 54),
    (300, 493, 53, 60, 53),
    (330, 523, 51, 56, 42),
    (360, 537, 44, 48, 34),
    (384, 549, 0, 0, 30),
]


def trunk(i, x, z, w, d, angle, y, v):
    """Model the ridge and paired landmarks in sections across the spine."""
    height = z + cos(angle) * v * d
    along = x - sin(angle) * v * d
    if not w:
        return along, 0, height
    if i < 17:
        # The lumbar line sits between the pelvic points. The rib cage
        # widens low down. The shoulder blade runs forward and down.
        half = abs(y) * w * (1 - 0.27 * v - 0.10 * v**2)
        crest = exp(-(((height - 423) / 38) ** 2) - ((along + 172) / 37) ** 2)
        flank = exp(-(((height - 351) / 64) ** 2) - ((along + 121) / 39) ** 2)
        blade = exp(-(((along + 0.56 * (height - 360) - 157) / 42) ** 2) - ((height - 375) / 83) ** 2)
        girth = exp(-(((along - 109) / 35) ** 2) - ((height - 266) / 59) ** 2)
        half += abs(y) * (26 * crest - 14 * flank + 30 * blade - 9 * girth)
        # A narrow spinal ridge, with a saddle behind the withers.
        height += max(0, v) ** 12 * (4 + 4 * exp(-(((along - 129) / 46) ** 2)))
        # Round the brisket between the forelegs, then tuck under the throat.
        if 11 <= i <= 14:
            half *= 1 - 0.29 * max(0, -v) ** 2
            height -= max(0, -v) ** 5 * (0, 4, 1, 0)[i - 11]
    if i >= 15:
        # Flat planes either side of the windpipe, then a loose skin fold.
        neck = w * abs(y) ** 0.91 * (1 + 0.13 * v - 0.28 * min(0, v) ** 2)
        if i < 17:
            half += (neck - half) * (i - 14) / 3
        else:
            half = neck
        keel = max(0, -v) ** 12 * (10, 16, 10, 0, 0, 0)[i - 15]
        along += sin(angle) * keel
        height -= cos(angle) * keel
    return along, copysign(half, y), height


SKULL = [
    (287, 551, 0, 0, 0),
    (295, 555, 33, 39, 0),
    (310, 556, 54, 57, 0),
    (328, 556, 68, 68, 0),
    (346, 554, 75, 73, 0),
    (365, 552, 77, 72, 0),
    (381, 550, 75, 68, 0),
    (397, 548, 69, 62, 0),
    (412, 544, 60, 55, 0),
    (426, 539, 51, 47, 0),
    (442, 533, 44, 40, 0),
    (458, 527, 39, 34, 0),
    (473, 520, 37, 28, 0),
    (487, 516, 36, 24, 0),
    (498, 513, 30, 21, 0),
    (505, 513, 21, 15, 0),
    (510, 514, 0, 0, 0),
]
JAW = [
    (335, 514, 0, 0, 0),
    (356, 510, 52, 32, 0),
    (385, 502, 57, 30, 0),
    (405, 497, 51, 24, 0),
    (431, 490, 41, 19, 0),
    (454, 488, 34, 16, 0),
    (474, 485, 32, 16, 0),
    (488, 486, 27, 14, 0),
    (498, 489, 16, 10, 0),
    (502, 491, 0, 0, 0),
]
FORE = [
    (139, 443, 0, 0),
    (146, 418, 24, 39),
    (166, 384, 42, 58),
    (184, 338, 48, 63),
    (176, 294, 46, 61),
    (161, 259, 42, 54),
    (151, 233, 37, 46),
    (161, 209, 30, 37),
    (176, 172, 18, 22),
    (183, 154, 19, 21),
    (185, 140, 22, 26),
    (182, 123, 16, 17),
    (179, 88, 12, 13),
    (178, 66, 14, 15),
    (176, 52, 19, 22),
    (182, 39, 17, 18),
    (189, 26, 14, 16),
    (192, 22, 0, 0),
]
HIND = [
    (-187, 445, 0, 0),
    (-198, 422, 32, 48),
    (-210, 389, 48, 67),
    (-214, 345, 51, 78),
    (-208, 304, 53, 79),
    (-194, 267, 51, 73),
    (-178, 239, 42, 62),
    (-184, 211, 34, 51),
    (-203, 192, 28, 43),
    (-224, 170, 21, 32),
    (-236, 153, 20, 26),
    (-239, 141, 18, 22),
    (-237, 123, 14, 16),
    (-229, 93, 12, 13),
    (-222, 68, 14, 15),
    (-222, 52, 18, 22),
    (-216, 38, 17, 18),
    (-209, 26, 14, 16),
    (-207, 22, 0, 0),
]
TAIL = [
    (-253, 396, 0, 0, 121),
    (-277, 412, 19, 23, 128),
    (-299, 431, 28, 29, 126),
    (-315, 455, 26, 28, 118),
    (-320, 472, 20, 22, 100),
    (-322, 485, 11, 12, 91),
    (-326, 494, 0, 0, 96),
]
BEARD = [
    (468, 487, 0, 0),
    (466, 473, 23, 19),
    (463, 458, 24, 16),
    (460, 446, 16, 11),
    (456, 437, 11, 8),
    (453, 428, 6, 5),
    (449, 418, 0, 0),
]
HORN = [
    (333, 603, 0, 0, 84),
    (333, 614, 16, 20, 94),
    (331, 624, 17, 20, 102),
    (327, 636, 15, 18, 110),
    (319, 650, 13, 16, 125),
    (305, 665, 11, 13, 142),
    (289, 676, 8, 10, 150),
    (272, 683, 5, 6, 164),
    (256, 686, 0, 0, 175),
]


# Rectangular islands, with room for a mip gutter on every side. Each extremity
# has its own UVs, even where the pigment is identical on the two sides.
class Doe:
    def __init__(self, level):
        self.level = level
        self.points, self.faces, self.uv, self.parts, self.charts = [], [], [], [], []

    def loft(self, name, rect, rings, sides, point, keep=None):
        n = sides[self.level]
        if not n:
            return
        rows = list(range(rings))
        if self.level and keep:
            rows = keep[self.level - 1]
        # Keep silhouette extrema and round the transitions into the leg
        # roots and the brisket. Reuse the same UV chart across all levels.
        if name == "body" and self.level == 0:
            rows = sorted(rows + [j + 0.5 for j in (3, 6, 7, 8, 11, 12, 13, 14, 15, 16, 17, 18)])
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

    def ribs(self, name, rect, profile, sides, keep=None, offset=0):
        def point(i, u):
            x, z, w, d, *angle = profile[i]
            a = radians(angle[0] if angle else -90)
            y = sin(tau * u)
            v = -cos(tau * u)
            if name == "body":
                return trunk(i, x, z, w, d, a, y, v)
            if name.startswith(("fore.", "hind.")):
                # A muscle belly on the outer face, a harder shin and
                # Achilles ridge beneath it. Keep the inner leg close.
                outward = 1 if name.endswith(".L") else -1
                if 1 <= i <= 7:
                    y *= 1 + 0.11 * outward * y * (1 - 0.7 * v)
                if 9 <= i <= 13:
                    y *= 1 - 0.24 * max(0, -v)
                    v = copysign(abs(v) ** 0.88, v)
            if name == "face":
                # Narrow forehead and the flat cheek plane below the eye.
                y = np.sign(y) * abs(y) ** 0.83 * (1 - 0.065 * v)
                v = np.sign(v) * abs(v) ** 0.88
            side = offset(i) if callable(offset) else offset
            return x - sin(a) * v * d, side + w * y, z + cos(a) * v * d

        self.loft(name, rect, len(profile), sides, point, keep)

    def build(self):
        self.ribs(
            "body",
            (0, 0, 1170, 1050),
            BARREL,
            (28, 18, 12),
            ([0, 2, 3, 5, 6, 8, 10, 11, 12, 13, 14, 15, 16, 17, 18, 21], [0, 2, 5, 8, 10, 12, 13, 15, 17, 21]),
        )
        self.ribs(
            "face",
            (1170, 0, 878, 608),
            SKULL,
            (20, 16, 10),
            ([0, 2, 3, 5, 6, 7, 9, 11, 12, 14, 15, 16], [0, 3, 5, 7, 10, 13, 15, 16]),
        )
        self.ribs("jaw", (1170, 608, 570, 310), JAW, (14, 10, 6), ([0, 2, 3, 4, 5, 6, 8, 9], [0, 2, 4, 6, 8, 9]))
        self.ribs("beard", (1740, 608, 308, 310), BEARD, (11, 8, 5), ([0, 2, 3, 4, 6], [0, 2, 4, 6]))
        self.ribs("tail", (1170, 918, 300, 222), TAIL, (12, 9, 5), ([0, 2, 3, 4, 5, 6], [0, 2, 3, 5, 6]))
        for side, s in enumerate((-1, 1)):
            suffix = ".L" if s == 1 else ".R"
            self.leg(side, s, suffix, True)
            self.leg(side + 2, s, suffix, False)
            self.ribs(
                "horn" + suffix,
                (1470 + side * 289, 918, 289, 222),
                HORN,
                (10, 8, 5),
                ([0, 1, 3, 4, 5, 6, 8], [0, 2, 4, 6, 8]),
                lambda i, s=s: s * (32 + 2.5 * i),
            )
            self.ear(side, s, suffix)
            self.eye(side, s, suffix)
        self.muzzle()
        self.locks()
        return self.mesh()

    def locks(self):
        # Separate from the chin and fan in two directions. Vary the curl,
        # the opening between the tips and where each lock sheds its weight.
        tips = [(4, -21, 419), (-18, -14, 406), (9, -6, 394), (-11, 1, 390), (17, 6, 414), (-21, 13, 398), (0, 19, 405)]
        for j, (dx, dy, z) in enumerate(tips):
            lock = []
            brush = []
            for t, radius in zip((0, 0.19, 0.43, 0.68, 0.88, 1), (0, 1, 0.83, 0.59, 0.28, 0)):
                fall = 470 - z
                lock.append(
                    (
                        465 + (0.42 + 0.47 * t) * dx - 0.0041 * (fall * t) ** 2 + 0.09 * fall * t**5,
                        470 - fall * t,
                        9.5 * radius,
                        8 * radius,
                    )
                )
                # The tail has a central plume, then shorter side wisps.
                brush.append(
                    (
                        -308 - 19 * t - 21 * t**3 + dx * (0.36 + 0.34 * t),
                        449 + (452 - z) * t + 13 * t * (1 - t),
                        12 * radius,
                        12 * radius,
                        114 + 19 * t,
                    )
                )
            self.ribs(
                "tuft",
                (680 + 64 * j, 1920, 64, 128),
                lock,
                (5, 3, 3 if j in (2, 3, 5) else 0),
                ([0, 2, 3, 5], [0, 2, 5]),
                offset=lambda i, y=dy: y * (0.67 + 0.07 * i),
            )
            self.ribs(
                "brush",
                (1128 + 64 * j, 1920, 64, 128),
                brush,
                (5, 3, 3 if j in (2, 3, 5) else 0),
                ([0, 2, 5], [0, 2, 5]),
                offset=lambda i, y=dy: y * (0.65 + 0.052 * i),
            )

    def mesh(self):
        mesh = bpy.data.meshes.new("doe")
        mesh.from_pydata(self.points, [], self.faces)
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
        normals = [v.normal.copy() for v in mesh.vertices]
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
        rows = (
            ([0, 2, 4, 6, 7, 9, 10, 11, 13, 14, 16, 17], [0, 3, 6, 10, 12, 14, 17])
            if front
            else ([0, 2, 4, 6, 7, 9, 10, 12, 14, 15, 17, 18], [0, 3, 6, 10, 12, 15, 18])
        )
        self.ribs(
            name + suffix,
            (index * 288, 1050, 288, 694),
            FORE if front else HIND,
            (14, 8, 5),
            rows,
            lambda i: s * (spread + min(0, i - 6) * 3),
        )
        for toe in (-1, 1):
            # Paired accessory claws sit behind the fetlock.
            heel = foot - (30 if front else 31)
            self.ribs(
                name + "Dew" + suffix,
                (1576 + (index * 2 + (toe + 1) // 2) * 59, 1920, 59, 128),
                [(heel + 4, 59, 0, 0), (heel, 52, 6, 7), (heel - 4, 45, 5, 6), (heel - 9, 38, 0, 0)],
                (6, 0, 0),
                offset=s * spread + toe * 10,
            )
            hoof = [
                (foot - 6, 41, 0, 0),
                (foot - 5, 36, 10, 16),
                (foot, 26, 11, 20),
                (foot + 5, 10, 12, 25),
                (foot + 8, 2, 12, 27),
                (foot + 8, 0, 11, 25),
                (foot + 5, 0, 0, 0),
            ]
            self.ribs(
                name + "Hoof" + suffix,
                (index * 288 + (toe + 1) * 72, 1744, 144, 176),
                hoof,
                (10, 6, 4),
                ([0, 1, 3, 4, 6], [0, 2, 4, 6]),
                lambda i, toe=toe: s * spread + toe * (7.4 + 1.75 * i),
            )

    def ear(self, side, s, suffix):
        # Rolled lip around a recessed concha, with a slight droop at the tip.
        path = [
            (343, 49, 584, 0, 0),
            (342, 66, 585, 12, 14),
            (340, 86, 590, 14, 21),
            (337, 107, 598, 14, 25),
            (332, 130, 605, 12, 24),
            (326, 149, 611, 9, 18),
            (320, 166, 616, 6, 10),
            (314, 177, 619, 0, 0),
        ]

        def point(i, u):
            x, y, z, d, w = path[i]
            h = -cos(tau * u)
            a = -s * sin(tau * u)
            cup = a - 1.48 * max(0, a) ** 4
            return x + d * cup - w * h * 0.43, s * y, z + w * h + d * cup * 0.38

        self.loft(
            "ear" + suffix,
            (1152 + side * 448, 1140, 448, 360),
            len(path),
            (16, 10, 6),
            point,
            ([0, 1, 2, 3, 5, 6, 7], [0, 2, 4, 6, 7]),
        )

    def eye(self, side, s, suffix):
        # Local axes along the eye, outward, and up. The cornea faces slightly
        # forward. The dark rim is separate from the surface of the eye.
        def orbit(u, r, d):
            a = -s * sin(tau * u)
            b = -cos(tau * u)
            return (
                398 + 19 * r * a + 0.42 * d,
                s * (65 - 8.8 * r * a + 0.91 * d),
                563 + 11.6 * r * b * (1 - 0.28 * a * a) - 2 * r * a,
            )

        lens = [(0, -16), (0.92, -10), (1, -3), (0.88, 2), (0.63, 5), (0.32, 6.6), (0, 7.1)]
        self.loft(
            "eye" + suffix,
            (1152 + 448 * side, 1500, 448, 288),
            7,
            (18, 12, 8),
            lambda i, u: orbit(u, *lens[i]),
            ([0, 2, 3, 4, 6], [0, 2, 4, 6]),
        )
        rim = [(0, -21), (1.6, -14), (1.38, -6), (1.15, 0.2), (0.98, 3), (0.88, 2.9), (0.81, 1), (0.77, -5), (0, -17)]
        self.loft(
            "rim" + suffix,
            (1152 + 448 * side, 1788, 448, 132),
            9,
            (16, 12, 0),
            lambda i, u: orbit(u, *rim[i]),
            ([0, 1, 3, 4, 5, 7, 8], []),
        )

    def muzzle(self):
        # A single pad with a cleft under the nose and a lip at each wing.
        pad = [
            (482, 520, 0, 0),
            (493, 521, 30, 14),
            (502, 521, 33, 15),
            (508, 520, 30, 14),
            (513, 519, 23, 11),
            (515, 518, 14, 7),
            (516, 518, 0, 0),
        ]

        def point(i, u):
            x, z, w, d = pad[i]
            y = sin(tau * u) * w
            return x - 0.009 * y * y - 1.8 * np.exp(-((y / 3) ** 2)), y, z - cos(tau * u) * d - 0.009 * y * y

        self.loft("nose", (0, 1920, 480, 128), len(pad), (20, 12, 6), point, ([0, 1, 2, 4, 5, 6], [0, 2, 4, 6]))
        self.ribs(
            "mouth",
            (480, 1920, 200, 128),
            [
                (390, 505, 0, 0, 0),
                (418, 500, 32, 12, 0),
                (446, 496, 26, 9, 0),
                (475, 495, 18, 7, 0),
                (488, 494, 0, 0, 0),
            ],
            (10, 6, 0),
        )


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
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--model", action="store_true")
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = opts.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    kit.reset()
    models = []
    from goat_rig import skeleton, weights

    rig = None if opts.clay else skeleton()
    for level in range(3):
        doe = Doe(level)
        obj = doe.build()
        triangles = kit.triangles(obj)
        print(level, triangles, flush=True)
        assert triangles <= (8000, 3000, 1000)[level]
        if level == 0:
            if opts.clay:
                from scene import flat

                material = flat("clay", (0.36, 0.33, 0.31))
            else:
                from goat_coat import bake

                if not opts.reuse:
                    bake(doe, out)
                material = kit.pbr_material("pepper", kit.load_maps("goat", out), cutout=True)
        obj.data.materials.append(material)
        if not opts.clay:
            bpy.context.view_layer.update()
            kit.shade_vertices(obj, [obj], strength=0.53, rays=32, reach=0.083, darkest=0.58, floor=0)
        if rig:
            rig.bind(obj, (weights(*p) for p in doe.parts))
        models.append(obj)
        obj.hide_render = level != 0
    if rig:
        export(out, rig, models)
    if opts.model:
        return
    from goat_look import proofs

    proofs(out, opts.clay)


if __name__ == "__main__":
    main()
