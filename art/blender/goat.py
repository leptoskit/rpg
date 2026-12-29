"""The doe from The Shy Leaf. Profiles are in mm, +X towards the nose, +Y left.

blender -b --factory-startup --python-exit-code 1 -P art/blender/goat.py -- OUT [--clay | --reuse]
"""

import argparse
import json
import os
import sys
from math import cos, radians, sin, tau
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
    (-296, 339, 0, 0, 0),
    (-291, 343, 40, 46, 0),
    (-274, 346, 73, 79, 0),
    (-245, 339, 97, 106, 0),
    (-213, 331, 110, 124, 0),
    (-176, 325, 118, 132, 0),
    (-133, 316, 127, 137, 0),
    (-82, 306, 135, 139, 0),
    (-26, 297, 139, 145, 0),
    (26, 298, 136, 146, 0),
    (74, 303, 129, 144, 0),
    (118, 312, 117, 138, 3),
    (160, 324, 110, 129, 10),
    (193, 345, 101, 114, 21),
    (220, 372, 92, 100, 36),
    (242, 401, 84, 92, 47),
    (264, 433, 76, 84, 51),
    (287, 467, 68, 76, 52),
    (309, 495, 62, 70, 49),
    (334, 521, 56, 62, 39),
    (360, 537, 44, 48, 34),
    (384, 549, 0, 0, 30),
]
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
    (169, 428, 0, 0),
    (176, 407, 20, 37),
    (184, 374, 36, 58),
    (189, 332, 44, 67),
    (181, 301, 43, 62),
    (166, 268, 37, 51),
    (157, 236, 30, 40),
    (164, 207, 23, 31),
    (177, 177, 19, 24),
    (183, 153, 20, 23),
    (184, 138, 21, 24),
    (183, 121, 17, 18),
    (180, 87, 14, 15),
    (178, 64, 15, 16),
    (178, 51, 18, 19),
    (183, 39, 17, 17),
    (190, 26, 14, 15),
    (192, 22, 0, 0),
]
HIND = [
    (-204, 440, 0, 0),
    (-208, 415, 27, 43),
    (-212, 384, 43, 61),
    (-212, 344, 53, 76),
    (-208, 305, 52, 78),
    (-190, 268, 48, 72),
    (-171, 239, 40, 57),
    (-178, 218, 32, 44),
    (-200, 195, 26, 38),
    (-226, 169, 20, 28),
    (-240, 151, 19, 25),
    (-241, 139, 18, 22),
    (-237, 125, 15, 17),
    (-229, 91, 14, 15),
    (-222, 65, 15, 17),
    (-220, 51, 18, 20),
    (-215, 38, 16, 17),
    (-208, 26, 14, 14),
    (-207, 22, 0, 0),
]
TAIL = [
    (-253, 396, 0, 0, 121),
    (-277, 412, 19, 23, 128),
    (-299, 431, 28, 29, 126),
    (-315, 455, 29, 30, 118),
    (-321, 480, 24, 24, 100),
    (-323, 499, 15, 15, 91),
    (-320, 517, 0, 0, 88),
]
BEARD = [
    (468, 487, 0, 0),
    (466, 473, 23, 19),
    (463, 458, 24, 16),
    (459, 439, 20, 13),
    (452, 420, 14, 9),
    (442, 407, 8, 5),
    (433, 396, 0, 0),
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
        x, y, w, h = rect
        self.charts.append((name, rect, point, rings))
        previous = []
        last = 0
        for i in rows:
            indices = []
            for j in range(1 if i in (0, rings - 1) else n):
                indices.append(len(self.points))
                self.points.append(Vector(point(i, j / n)) / 1000)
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
                # Soft triangular withers, fuller under the last ribs.
                y *= 1 - 0.15 * v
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
            (24, 18, 12),
            ([0, 1, 2, 3, 5, 7, 9, 11, 12, 13, 14, 16, 17, 18, 19, 21], [0, 2, 4, 7, 9, 12, 14, 16, 19, 21]),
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
        for j in range(7):
            # Narrow locks on the profile keep their shape even in the opaque
            # shadow pass. Stagger the ends so they do not form a comb.
            t = j - 3
            x = 461 + 8 * sin(4 * j)
            z = 392 + abs(t) * 5 + 9 * sin(j * 2.4)
            lock = [(x, 457, 0, 0), (x - 2, 440, 8, 7), (x - 8, 420, 6, 5), (x - 22 + 3 * t, z, 0, 0)]
            self.ribs(
                "tuft", (680 + 64 * j, 1920, 64, 128), lock, (5, 3, 0), offset=lambda i, t=t: t * (4.5 + i * 0.25)
            )
            brush = [
                (-296, 440, 0, 0, 120),
                (-311 + 3 * t, 461, 11, 11, 120),
                (-319 + 4 * t, 485, 9, 9, 100),
                (-329 + 8 * t, 509 + 7 * sin(j * 4) - 4 * abs(t), 0, 0, 100),
            ]
            self.ribs("brush", (1128 + 64 * j, 1920, 64, 128), brush, (5, 0, 0), offset=13 * sin(2 * j))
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
        barrel = BVHTree.FromPolygons(self.points, [f for f in self.faces if self.parts[f[0]][0] == "body"])
        normals = [v.normal.copy() for v in mesh.vertices]
        for k, (name, i, _) in enumerate(self.parts):
            if name.startswith(("fore.", "hind.")) and i <= 7:
                _, normal, _, d = barrel.find_nearest(self.points[k])
                t = min(1, max(0, (self.points[k].z - 0.21) / 0.10)) * max(0, 1 - d / 0.07)
                normals[k] = normals[k].lerp(normal, t).normalized()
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
            (10, 8, 5),
            rows,
            lambda i: s * (spread + min(0, i - 6) * 2),
        )
        for toe in (-1, 1):
            hoof = [
                (foot - 6, 41, 0, 0),
                (foot - 5, 36, 10, 15),
                (foot, 26, 11, 19),
                (foot + 5, 10, 12, 24),
                (foot + 6, 2, 12, 24),
                (foot + 6, 0, 10, 22),
                (foot + 5, 0, 0, 0),
            ]
            self.ribs(
                name + "Hoof" + suffix,
                (index * 288 + (toe + 1) * 72, 1744, 144, 176),
                hoof,
                (8, 5, 4),
                ([0, 1, 3, 4, 6], [0, 2, 4, 6]),
                lambda i, toe=toe: s * spread + toe * (8 + i),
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
        assert triangles <= (6000, 3000, 1000)[level]
        if level == 0:
            if opts.clay:
                from scene import flat

                material = flat("clay", (0.36, 0.33, 0.31))
            else:
                from goat_coat import bake

                if not opts.reuse:
                    bake(doe, out)
                material = kit.pbr_material("pepper", kit.load_maps("goat", out))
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
