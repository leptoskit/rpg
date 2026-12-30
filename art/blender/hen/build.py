"""Build and pose one village hen. Coordinates in mm. The beak points along X."""

import json
import sys
from math import cos, radians, sin, tau
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import gpu_textures
import kit
import plumage
from quadruped import Rig, rotate

SIDES = ((1, ".L"), (-1, ".R"))


def leg_points(s):
    y = 48 * s
    return [np.array(point) for point in ((-8 + 42 * s, y, 151), (-28 + 48 * s, y, 96 - 10 * s), (10 + 95 * s, y, 14))]


def skeleton():
    rig = Rig(
        [
            ("root", None, (0, 0, 0), (0, 0, 60)),
            ("body", "root", (0, 0, 202), (100, 0, 238)),
            ("tail", "body", (-94, 0, 217), (-220, 0, 285)),
            ("breast", "body", (86, 0, 241), (136, 0, 277)),
            ("neck", "breast", (136, 0, 277), (185, 0, 330)),
            ("head", "neck", (185, 0, 330), (249, 0, 363)),
            ("jaw", "head", (241, 0, 350), (276, 0, 351)),
            ("comb", "head", (222, 0, 385), (224, 0, 405)),
        ],
        (),
    )
    for sign, side in SIDES:
        knee, hock, pad = leg_points(sign)
        for name, parent, a, b in [
            ("wing", "body", (88, 58 * sign, 265), (10, 99 * sign, 232)),
            ("wrist", "wing", (10, 99 * sign, 232), (-46, 96 * sign, 221)),
            ("primaries", "wrist", (-46, 96 * sign, 221), (-154, 85 * sign, 213)),
            ("thigh", "body", (0, 42 * sign, 214), knee),
            ("shank", "thigh", knee, hock),
            ("foot", "shank", hock, pad),
            ("toes", "foot", pad, pad + [63, 0, -10]),
        ]:
            rig.add(name + side, parent if parent == "body" else parent + side, a, b)
    rig.build("village_hen")
    return rig


def animate(rig):
    sc = bpy.context.scene
    sc.render.fps = 30
    sc.frame_start = 0
    sc.frame_end = 30
    ad = rig.obj.animation_data_create()
    for name, frames in (("look", 30), ("flap", 12)):
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        ad.action = action
        for i in range(frames + 1):
            lift = sin(np.pi * i / frames) ** 2 if name == "flap" else 0
            glance = np.interp(i, [0, 6, 9, 19, 22, 30], [0, 0, 17, 17, 0, 0]) if name == "look" else 0
            turns = {
                "neck": rotate(y=9 * lift, z=glance * 0.38),
                "head": rotate(y=6 * lift, z=glance * 0.62),
                "tail": rotate(y=-24 * lift),
                "comb": rotate(y=-7 * lift),
            }
            for sign, side in SIDES:
                turns["wing" + side] = rotate(x=sign * 14 * lift, y=66 * lift, z=-sign * 44 * lift)
                turns["wrist" + side] = rotate(y=-1 * lift, z=sign * 3 * lift)
                turns["primaries" + side] = rotate(y=-82 * lift, z=sign * 32 * lift)
            rig.pose(turns, {}, {})
            for bone in rig.obj.pose.bones:
                for channel in ("location", "rotation_quaternion"):
                    bone.keyframe_insert(channel, frame=i, group=bone.name)
    ad.action = bpy.data.actions["look"]
    sc.frame_set(0)


def unit(v):
    return v / np.linalg.norm(v)


class Hen:
    def __init__(self):
        self.points = []
        self.weights = []
        self.faces = []
        self.uv = []
        self.colour = []
        self.slots = []

    def patch(self, rows, tile, bones, colour, *, wrap=True, cut=False, reverse=False):
        m, n = rows.shape[:2]
        start = len(self.points)
        tint = kit.srgb(colour) if isinstance(colour, str) else colour
        for j, row in enumerate(rows):
            joint = bones if isinstance(bones, (str, dict)) else bones[j]
            skin = {joint: 1.0} if isinstance(joint, str) else joint
            self.points.extend(row * 0.001)
            self.weights.extend([skin] * n)
            self.colour.extend([tint] * n)
        cols = n if wrap else n - 1
        for j in range(m - 1):
            for i in range(cols):
                face = []
                for x, y in [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]:
                    face.append(start + y * n + x % n)
                    self.uv.append(plumage.uv(tile, x / cols, 1 - y / (m - 1) if reverse else y / (m - 1)))
                self.faces.append(face)
                self.slots.append(int(cut))

    def loft(self, rings, tile, bones, colour, sides=16, offset=0):
        # Sweep ellipses from rump to beak. Turn each ring independently
        # at the throat to keep the transition from chest to neck smooth.
        a = np.arange(sides)[:, None] * tau / sides
        rows = []
        for x, z, w, h, slope in rings:
            angle = radians(slope)
            normal = np.array([-sin(angle), 0, cos(angle)])
            rows.append([x, offset, z] + np.sin(a) * [0, w, 0] - np.cos(a) * h * normal)
        self.patch(np.array(rows), tile, bones, colour, reverse=True)

    def tube(self, path, radii, bone, colour, n=7, tile="horn"):
        path = np.array(path, float)
        axes = np.gradient(path, axis=0)
        a = np.arange(n)[:, None] * tau / n
        ref = np.eye(3)[np.argmin(abs(axes[0]))]
        rows = []
        for p, axis, r in zip(path, axes, radii, strict=True):
            axis = unit(axis)
            ref = unit(ref - axis * np.dot(axis, ref))
            rows.append(p + r * (np.cos(a) * ref + np.sin(a) * np.cross(axis, ref)))
        self.patch(np.array(rows), tile, bone, colour)

    def oval(self, p, r, bone, colour, tile="skin", n=10, m=6):
        a = np.linspace(-1.54, 1.54, m)
        rows = [(p[0] + r[0] * sin(t), p[2], r[1] * cos(t), r[2] * cos(t), 0) for t in a]
        self.loft(rows, tile, bone, colour, n, p[1])

    def feather(self, start, end, side, width, bow, bone, colour, tile="flight", segments=5):
        t = np.linspace(0, 1, segments + 1)[:, None]
        direction = unit(np.subtract(end, start))
        cross = unit(np.array(side) - np.dot(direction, side) * direction)
        centre = start + t * np.subtract(end, start) + 4 * t * (1 - t) * bow
        spread = cross * width * (0.48 + 0.56 * np.sin(np.pi * t * 0.87))
        ridge = unit(np.cross(cross, direction)) * width * 0.13
        rows = np.stack((centre - spread, centre + ridge, centre + spread), axis=1)
        self.patch(rows, tile, bone, colour, wrap=False, cut=True)

    def trunk(self):
        self.loft(
            [
                (-161, 219, 3, 4, 0),
                (-148, 211, 39, 42, 0),
                (-129, 208, 57, 62, 0),
                (-103, 208, 74, 78, 0),
                (-65, 211, 88, 88, 1),
                (-19, 217, 95, 90, 2),
                (26, 222, 91, 89, 4),
                (66, 227, 79, 83, 10),
                (97, 236, 66, 74, 17),
                (118, 249, 58, 65, 29),
                (137, 265, 53, 60, 40),
                (151, 284, 47, 53, 42),
                (162, 301, 41, 45, 44),
                (173, 317, 36, 38, 47),
                (185, 333, 33, 34, 47),
                (198, 346, 31, 31, 43),
                (207, 354, 29, 27, 39),
            ],
            "body",
            ["body"] * 7
            + [{"body": 0.6, "breast": 0.4}]
            + ["breast"] * 3
            + [{"breast": 0.45, "neck": 0.55}]
            + ["neck"] * 2
            + [{"neck": 0.6, "head": 0.4}]
            + ["head"] * 2,
            [1.0, 1.0, 1.0],
            20,
        )
        self.loft(
            [
                (178, 337, 20, 24, 38),
                (192, 351, 30, 31, 30),
                (204, 359, 31, 32, 18),
                (218, 361, 30, 31, 8),
                (232, 361, 26, 27, 0),
                (245, 360, 20, 20, 0),
                (255, 358, 11, 11, 0),
                (259, 357, 2, 3, 0),
            ],
            "hackle",
            "head",
            [1.0, 0.89, 0.75],
            16,
        )
        for i in range(13):
            s = (i - 6) / 6
            self.feather(
                [-89, 44 * s, 201 + 21 * (1 - abs(s))],
                [-277 + 35 * s * s + 7 * sin(16 * s), 56 * s, 329 - 88 * abs(s) + 6 * sin(19 * s)],
                [0, 0.32 * s, 1],
                27,
                [0, 11 * s, 13 + 5 * sin(7 * i)],
                "tail",
                [0.82 - 0.27 * abs(s) + 0.12 * sin(i * 7)] * 3,
                "tail",
                5,
            )
        for i in range(5):
            self.feather(
                [-84, 13 * (i - 2), 213],
                [-244 + 3 * i, 14 * (i - 2), 318 - 2 * (i - 2) ** 2],
                [0, 1, 0],
                22,
                [0, 0, 19],
                "tail",
                [1.0, 0.93, 0.88],
                "tail",
            )

        # Short feathers break the outline of the belly, throat and saddle.
        for sign, _ in SIDES:
            for i in range(10):
                t = i / 9
                self.feather(
                    [-33 - 75 * t, sign * (24 + 18 * sin(8 * t)), 160 + 18 * t],
                    [-69 - 90 * t, sign * (33 + 14 * sin(8 * t)), 127 + 45 * t**2 + 4 * cos(9 * i)],
                    [0, sign, 0.74],
                    13,
                    [0, 0, -8],
                    "body",
                    [0.55 + 0.16 * sin(i * 8)] * 3,
                    segments=2,
                )
            for i in range(9):
                t = i / 8
                self.feather(
                    [151 + 28 * t, sign * (16 + 25 * sin(t * 3.14)), 312 - 46 * t],
                    [86 + 74 * t, sign * (17 + 38 * sin(t * 3.14)), 293 - 88 * t + 5 * cos(i * 4)],
                    [0, 0.5, 1],
                    9,
                    [0, sign * 3, 0],
                    "breast",
                    [0.89, 0.68, 0.45],
                    segments=2,
                )
            for i in range(8):
                t = i / 7
                self.feather(
                    [-62, sign * (24 + 48 * t), 279 - 32 * t],
                    [-167 - 19 * t + 20 * cos(i * 17), sign * (37 + 28 * t), 283 - 50 * t + 9 * sin(19 * t)],
                    [0, 0.58 * sign, 1],
                    16,
                    [0, 0, 3 + 6 * cos(i * 3)],
                    "tail",
                    [0.47 + 0.25 * sin(i * 14)] * 3,
                    segments=3,
                )

    def face(self):
        self.loft(
            [
                (238, 358, 12, 8, 4),
                (254, 359, 13, 9, 0),
                (269, 356, 7, 6, -16),
                (278, 350, 3, 3, -39),
                (280, 346, 0.7, 0.8, -52),
            ],
            "horn",
            "head",
            "8b6131",
            12,
        )
        self.loft(
            [(239, 350, 10, 5, 0), (252, 348, 11, 4, 0), (267, 349, 6, 3, 0), (276, 348, 0.7, 0.6, 0)],
            "horn",
            "jaw",
            "98623c",
            9,
        )
        for s, _ in SIDES:
            self.oval([222, s * 22, 360], [23, 8, 19], "head", "923019")
            self.oval([204, 24 * s, 352], [9, 7, 12], "head", "823720", n=8, m=5)
            self.tube(
                [[211, 27 * s, 370], [217, 30 * s, 376], [227, 30 * s, 378], [235, 28 * s, 374], [240, 24 * s, 365]],
                [1, 2.8, 2.5, 2, 0.9],
                "head",
                "80331b",
                6,
                "skin",
            )
            self.tube(
                [[202, 27 * s, 352], [208, 29 * s, 346], [217, 26 * s, 343], [231, 20 * s, 349], [245, 17 * s, 351]],
                [1, 2.6, 2.1, 2.7, 1],
                "head",
                "aa3821",
                5,
                "skin",
            )
            self.oval([225, s * 28, 367], [11, 3, 10], "head", "502416", n=12)
            self.oval([225, 30 * s, 367], [8.2, 2.4, 8.1], "head", "bd7319", "eye", 14)
            self.oval([226, 32 * s, 367], [5.4, 2.9, 5.8], "head", "150b06", "eye", 12)
            self.oval([237, 8 * s, 337], [10, 5, 10], "jaw", "ae301d", n=8, m=5)
            self.oval([254, 12.8 * s, 362], [3, 1, 1.3], "head", "391e10", n=6, m=4)
            self.tube(
                [[242, 10 * s, 352], [255, 12.5 * s, 351], [268, 6.5 * s, 351], [277, 1.2 * s, 349]],
                [0.5, 1.2, 0.7, 0.2],
                "jaw",
                "452510",
                4,
            )
        # A low, serrated single comb with a trailing lobe.
        top = [398, 406, 393, 403, 394, 398, 391, 398, 389, 393, 384, 377]
        rings = []
        for i, h in enumerate(top):
            x = 193 + 4.9 * i
            lo = 381 - 0.012 * (x - 211) ** 2
            rings.append((x, (h + lo) / 2, 2.5 + 1.1 * sin(i), (h - lo) / 2, 0))
        self.loft(rings, "skin", "comb", "9e2012", 7)

    def leg(self, s, side):
        knee, ankle, foot = leg_points(s)
        self.oval(knee + [0, 0, 20], (41, 34, 51), "thigh" + side, [0.93, 0.85, 0.75], "wing", 10, 6)
        self.tube(
            [knee, knee * 0.7 + ankle * 0.3, knee * 0.36 + ankle * 0.64, ankle, ankle - [0, 0, 6]],
            [29, 27, 21, 14, 8],
            "shank" + side,
            [1, 1, 1],
            10,
            "wing",
        )
        self.tube(
            [ankle, ankle * 0.8 + foot * 0.2, ankle * 0.19 + foot * 0.81, foot, foot - [0, 0, 5]],
            [10, 8.1, 7.4, 10, 6],
            "foot" + side,
            [1, 1, 1],
            10,
            "scale",
        )
        for dx, dy in ((67, 0), (47, 29), (41, -31), (-27, 4)):
            axis = np.array([dx, dy * s, 0.0])
            tip = foot + axis - [0, 0, 8]
            self.tube(
                [foot, foot + axis * 0.24 - [0, 0, 7], foot + axis * 0.57 - [0, 0, 9], tip],
                [7, 6.5, 4.85, 3.6],
                "toes" + side,
                [1.0, 1.0, 1.0],
                6,
                "scale",
            )
            self.tube(
                [tip, tip + unit(axis) * 6, tip + unit(axis) * 11 - [0, 0, 4]],
                [3.65, 2.8, 0.43],
                "toes" + side,
                "8a5b31",
                5,
            )

    def wing(self, s, side):
        self.loft(
            [
                (-68, 222, 2, 3, 0),
                (-59, 222, 11, 25, 0),
                (-36, 229, 17, 39, 0),
                (-4, 240, 24, 52, 0),
                (41, 254, 23, 48, 0),
                (78, 263, 21, 34, 0),
                (104, 264, 12, 23, 0),
                (111, 258, 2, 4, 0),
            ],
            "wing",
            ["wrist" + side] * 3 + ["wing" + side] * 5,
            [1, 1, 1],
            14,
            81 * s,
        )
        for i in range(11):
            t = i / 10
            self.feather(
                [-43 + 18 * t, s * (88 + 5 * t), 234 - 13 * t],
                [-213 + 67 * t + 8 * cos(17 * t), s * (80 + 21 * t), 243 - 48 * t + 4 * sin(17 * t)],
                [0, s * 0.13, 1],
                15 + 1.8 * cos(7 * i),
                [0, 6 * s, -7 + 4 * sin(i * 18)],
                {"wrist" + side: 0.52 * (1 - t), "primaries" + side: 0.48 + 0.52 * t},
                [0.39 + t * 0.21 + 0.17 * sin(i * 4)] * 3,
                segments=5,
            )
        for i in range(9):
            t = i / 8
            self.feather(
                [15 + 54 * t, s * 92, 254],
                [-103 + 106 * t, s * 105, 192 + 10 * t + 4 * cos(i * 7)],
                [0, 0.18 * s, 1],
                18,
                [0, 6 * s, 1],
                {"wrist" + side: 0.52 + 0.48 * t, "primaries" + side: 0.48 * (1 - t)},
                [0.51 + 0.24 * cos(8 * i)] * 3,
                segments=5,
            )
        for i in range(12):
            t = i / 11
            self.feather(
                [27 + 59 * t, s * 94, 285 - 18 * t],
                [-59 + 106 * t + 8 * sin(12 * i), s * 106, 235 - 14 * sin(36 * t)],
                [0, 0.46 * s, 1],
                16,
                [0, 8 * s, 5],
                "wing" + side,
                [0.78 + 0.18 * sin(9 * i), 0.52 + 0.16 * sin(9 * i), 0.41 + 0.15 * sin(9 * i)],
                segments=3,
            )

    def mesh(self, folder):
        self.trunk()
        self.face()
        for sign, side in SIDES:
            self.leg(sign, side)
            self.wing(sign, side)
        data = bpy.data.meshes.new("brown_hen")
        data.from_pydata(self.points, [], self.faces)
        data.update()
        data.polygons.foreach_set("use_smooth", np.ones(len(self.faces), bool))
        data.uv_layers.new(name="Feathers").data.foreach_set("uv", np.array(self.uv, np.float32).ravel())
        col = data.color_attributes.new(name="Color", type="FLOAT_COLOR", domain="POINT")
        rgba = np.ones((len(self.points), 4), np.float32)
        rgba[:, :3] = self.colour
        if np.any(np.diff(rgba[:, :3], axis=1) > 0) or rgba.min() < 0 or rgba.max() > 1:
            raise ValueError("Out of range or cool vertex tint")
        col.data.foreach_set("color", rgba.ravel())
        for name, cut in [("coat", False), ("quills", True)]:
            images = kit.load_maps(name, folder)
            mat = kit.pbr_material(name, images, cut)
            mat.use_backface_culling = False
            data.materials.append(mat)
        data.polygons.foreach_set("material_index", np.asarray(self.slots, np.int32))
        bird = bpy.data.objects.new("brown_hen", data)
        bpy.context.collection.objects.link(bird)
        return bird


def main(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    plumage.bake(folder)
    hen = Hen()
    rig = skeleton()
    rig.bind(hen.mesh(folder), hen.weights)
    animate(rig)
    path = folder / "brown_hen.glb"
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_tangents=True,
        export_vertex_color="MATERIAL",
        export_animation_mode="ACTIONS",
        export_frame_range=False,
        export_force_sampling=True,
        export_anim_single_armature=True,
    )
    doc, _ = gpu_textures.read(path)
    gpu_textures.image_roles(doc)
    primitives = doc["meshes"][0]["primitives"]
    triangles = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives)
    if len(doc["meshes"]) != 1 or len(primitives) != 2 or triangles > 6000 or len(doc["skins"][0]["joints"]) > 24:
        raise ValueError("Unexpected L0 mesh, material, triangle or joint count")
    print(
        json.dumps(
            {
                "joints": len(doc["skins"][0]["joints"]),
                "meshes": len(doc["meshes"]),
                "draws": len(primitives),
                "triangles": triangles,
                "clips": [a["name"] for a in doc["animations"]],
                "bytes": path.stat().st_size,
            }
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[-1]).resolve())
