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
from motion import animate
from place.surface import DIFFUSE_TRANSMISSION, SPECULAR_EXTENSION
from quadruped import Rig

SIDES = ((1, ".L"), (-1, ".R"))


def leg_points(s):
    y = 48 * s
    return [np.array(point) for point in ((21, y, 150), (-34, y, 94), (20, y, 14))]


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
            ("wrist", "wing", (26, 95 * sign, 247), (-44, 95 * sign, 221)),
            ("primaries", "wrist", (26, 95 * sign, 247), (-154, 85 * sign, 213)),
            ("middle", "wrist", (26, 95 * sign, 247), (-96, 95 * sign, 212)),
            ("thigh", "body", (0, 42 * sign, 214), knee),
            ("shank", "thigh", knee, hock),
            ("foot", "shank", hock, pad),
            ("toes", "foot", pad, pad + [63, 0, -10]),
        ]:
            rig.add(name + side, parent if parent == "body" else parent + side, a, b)
    rig.build("village_hen")
    return rig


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
        # Centre the wide scutes on the front of the tarsus.
        if tile == "scale":
            rows = np.roll(rows, n // 4, axis=1)
        self.patch(np.array(rows), tile, bone, colour)

    def oval(self, p, r, bone, colour, tile="skin", n=10, m=6):
        a = np.linspace(-1.54, 1.54, m)
        rows = [(p[0] + r[0] * sin(t), p[2], r[1] * cos(t), r[2] * cos(t), 0) for t in a]
        self.loft(rows, tile, bone, colour, n, p[1])

    def feather(self, start, end, side, width, bow, bone, colour, tile="flight", segments=5):
        t = np.linspace(0, 1, segments + 1)[:, None]
        if tile == "tail":
            t = 1 - (1 - t) ** 1.95
        direction = unit(np.subtract(end, start))
        cross = unit(np.array(side) - np.dot(direction, side) * direction)
        centre = start + t * np.subtract(end, start) + 4 * t * (1 - t) * bow
        spread = cross * width * (0.48 + 0.56 * np.sin(np.pi * t * 0.87))
        ridge = unit(np.cross(cross, direction)) * width * (0.045 if tile == "tail" else 0.13)
        if tile == "tail":
            spread *= np.sqrt(1 - t**6)
            spread[-1] = width * 0.22 * cross
        rows = np.stack((centre - spread, centre + ridge, centre + spread), axis=1)
        if tile == "tail":
            rows[-1, 1] += direction * width * 0.15
        self.patch(rows, tile, bone, colour, wrap=False, cut=tile != "tail")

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
            18,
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
                [-107, 39 * s, 221],
                [-244 + 12 * s * s + 7 * sin(15 * s), 49 * s, 337 - 92 * abs(s) ** 1.36 + 4 * cos(19 * s)],
                [0, 0.14 * s, 1],
                26,
                [0, 10 * s, 12 + 3 * cos(i * 9)],
                "tail",
                [0.59 + 0.16 * cos(i * 15)] * 3,
                "tail",
                5,
            )

        # Interpolate along the 45 degree neck. The base and tip of a
        # hackle follow different rings when the bird reaches for grain.
        def hackle(root, tip):
            def weights(t):
                neck = np.interp(t, [404, 438, 462, 490, 515, 545], [0, 0.55, 1, 1, 0.6, 0])
                head = np.interp(t, [490, 515, 545], [0, 0.4, 1])
                return {"breast": max(0, 1 - neck - head), "neck": neck, "head": head}

            return [weights(root), weights(tip)]

        rng = np.random.default_rng(27)
        for sign, _ in SIDES:
            for i in range(6):
                t = i / 5
                self.feather(
                    [-65, sign * (19 + 51 * t), 277 - 32 * t],
                    [-186 + 8 * sin(i * 13), sign * (27 + 34 * t), 298 - 76 * t + 7 * cos(i * 4)],
                    [0, 0.62 * sign, 1],
                    21,
                    [0, sign * 4, 6],
                    "tail",
                    [0.98, 0.87, 0.77],
                    "tail",
                    4,
                )
            # Flyaway tufts on the belly, rump and throat. Most of each
            # feather sits inside the adjoining volume.
            for i in range(28):
                x = rng.uniform(-119, 44)
                y = rng.uniform(1, 46)
                z = 125 + 0.0021 * (x + 19) ** 2 + 0.0045 * y * y
                self.down([x + 29, sign * y, z + 24], [x - 14, sign * (y + 2), z - 7], "body", rng, 6)
            for i in range(21):
                t = rng.uniform(0, 1)
                self.down(
                    [-91 - 33 * t, sign * rng.uniform(3, 32), 169 + 100 * t],
                    [-138 - 35 * t, sign * rng.uniform(11, 42), 141 + 107 * t],
                    "body",
                    rng,
                )
            for i in range(20):
                t = rng.uniform(0, 1)
                self.down(
                    [127 + 68 * t, sign * 12, 302 + 68 * t],
                    [92 + 75 * t, sign * 17, 306 + 50 * t],
                    hackle(429 + 136 * t, 398 + 125 * t),
                    rng,
                    9,
                )
                self.down(
                    [163 + 28 * t, sign * 20, 265 + 58 * t],
                    [130 + 47 * t, sign * 15, 222 + 72 * t],
                    hackle(428 + 86 * t, 352 + 119 * t),
                    rng,
                    9,
                )

    def down(self, start, end, joint, rng, width=8):
        a, b = np.array(start), np.array(end) + rng.uniform(-4, 4, 3)
        direction = unit(b - a)
        across = unit(np.cross(direction, [0, 1, rng.uniform(-1.8, 1.8)])) * rng.uniform(width * 0.52, width)
        rows = np.array([[a - across * 0.58, a + across * 0.58], [b - across, b + across]])
        self.patch(rows, "down", joint, [rng.uniform(0.26, 0.55)] * 3, wrap=False, cut=True)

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
            self.oval([225, s * 28, 367], [9, 3.5, 8.9], "head", "502416", n=10, m=5)
            self.oval([225, 30 * s, 367], [6.2, 2.4, 6.25], "head", "995c19", "eye", 12, 5)
            self.oval([226, 32 * s, 367], [4.15, 2.1, 4.35], "head", "150b06", "eye", 10, 5)
            self.oval([237, 8 * s, 337], [10, 5, 10], "jaw", "ae301d", n=8, m=5)
            self.oval([254, 12.8 * s, 362], [3, 1, 1.3], "head", "391e10", n=6, m=4)
            self.tube(
                [[242, 10 * s, 352], [255, 12.5 * s, 351], [268, 6.5 * s, 351], [277, 1.2 * s, 349]],
                [0.5, 1.2, 0.7, 0.2],
                "jaw",
                "452510",
                4,
            )
            # Small hackles cross the red ear lobe at different heights.
            for j in range(6):
                z = 344 + j * 5
                self.feather(
                    [191, 26 * s, z + 7],
                    [204 + 3 * sin(8 * j), 31 * s, z - 3],
                    [0, 0, 1],
                    3.3,
                    [0, 1.4 * s, 1],
                    "head",
                    [0.66] * 3,
                    segments=1,
                )

        # One soft ridge. Each lobe has a rounded cap and a web that
        # continues to its neighbour. Roll the trailing blade to the side.
        profile = [(188, 386), (190, 398)]
        for x, z, valley in [
            (194, 407, 399),
            (204, 412, 398),
            (214, 406, 396),
            (223, 403, 391),
            (232, 398, 384),
            (240, 390, 377),
        ]:
            profile.extend([(x - 2.4, z - 3), (x - 1, z), (x + 1.3, z - 0.25), (x + 2.8, z - 4), (x + 4, valley)])
        profile.extend([(249, 373), (253, 366)])
        angle = np.arange(6) * tau / 6
        rings = []
        for x, top in profile:
            base = 380 - 0.012 * (x - 211) ** 2
            z = base + (top - base) * (1 - np.cos(angle)) / 2
            bend = -6 * np.clip((211 - x) / 20, 0, 1) * ((z - base) / 29) ** 2
            y = bend + (2.6 + 0.18 * sin(x)) * np.sin(angle)
            rings.append(np.stack([x + (base - z) * 0.09, y, z], axis=1))
        self.patch(np.array(rings), "comb", "comb", "a62f1c", cut=True)

    def leg(self, s, side):
        knee, ankle, foot = leg_points(s)
        self.oval(knee + [0, 0, 20], (41, 34, 51), "thigh" + side, [0.93, 0.85, 0.75], "wing", 8, 6)
        self.tube(
            [knee, knee * 0.7 + ankle * 0.3, knee * 0.36 + ankle * 0.64, ankle, ankle - [0, 0, 6]],
            [29, 27, 21, 14, 8],
            "shank" + side,
            [1, 1, 1],
            8,
            "wing",
        )
        self.tube(
            [ankle, ankle * 0.8 + foot * 0.2, ankle * 0.19 + foot * 0.81, foot, foot - [0, 0, 5]],
            [12.1, 8.0, 7.3, 11.1, 7.3],
            "foot" + side,
            [1, 1, 1],
            10,
            "scale",
        )
        for dx, dy in ((67, 0), (47, 29), (41, -31), (-27, 4)):
            axis = np.array([dx, dy * s, 0.0])
            tip = foot + axis - [0, 0, 8]
            self.tube(
                [
                    foot,
                    foot + axis * 0.24 - [0, 0, 7],
                    foot + axis * 0.48 - [0, 0, 10],
                    foot + axis * 0.64 - [0, 0, 9],
                    tip,
                ],
                [7, 5.7, 4.1, 4.95, 3.2],
                "toes" + side,
                [1.0, 1.0, 1.0],
                6,
                "dust",
            )
            self.tube(
                [tip, tip + unit(axis) * 6 + [0, 0, 1], tip + unit(axis) * 13 - [0, 0, 5]],
                [2.86, 2.32, 0.32],
                "toes" + side,
                "493420",
                5,
            )

        rng = np.random.default_rng(108 + s)
        for i in range(22):
            t = rng.uniform(-1, 1)
            a = knee + [t * 26, s * 20, 9]
            b = ankle + [t * 19, s * rng.uniform(3, 19), rng.uniform(-8, 6)]
            self.down(a, b, "shank" + side, rng, 6)

    def wing(self, s, side):
        arm = "wing" + side
        wrist = "wrist" + side
        self.loft(
            [
                (-100, 216, 2, 3, 0),
                (-78, 225, 8, 22, 0),
                (-40, 235, 16, 34, 0),
                (-5, 246, 17, 46, 0),
                (39, 255, 18, 47, 0),
                (70, 261, 15, 37, 0),
                (96, 262, 11, 23, 0),
                (107, 262, 3, 5, 0),
            ],
            "wing",
            [wrist, {wrist: 0.69, arm: 0.31}, {wrist: 0.28, arm: 0.72}] + [arm] * 5,
            [1] * 3,
            12,
            79 * s,
        )
        # Folded primaries lie below the coverts. At full extension
        # interpolate across three knuckles to retain the length of each tip.
        for i in range(12):
            t = i / 11
            weight = max(0, 1 - 2 * t)
            last = max(0, 2 * t - 1)
            bones = {wrist: weight, "middle" + side: 1 - weight - last, "primaries" + side: last}
            self.feather(
                [23 - 20 * t, s * (83 + 4 * t), 252 - 14 * t],
                [-169 + 57 * t, s * (57 + 17 * t), 228 - 19 * t - 7 * sin(t * 3)],
                [0, 0.16 * s, 1],
                12.4 + 4 * t,
                [0, 5 * s, -4],
                bones,
                [0.39 + 0.067 * cos(i * 9)] * 3,
                segments=5,
            )
        for i in range(9):
            t = i / 8
            self.feather(
                [12 + 57 * t, s * 89, 250 + 14 * t],
                [-112 + 99 * t, s * (75 + 14 * t), 204 + 7 * t - 6 * sin(3 * t)],
                [0, 0.14 * s, 1],
                16,
                [0, 4 * s, 3],
                {arm: t, "primaries" + side: 1 - t},
                [0.48 + 0.06 * sin(i * 4)] * 3,
                segments=3,
            )
        # A continuous, cambered mantle over the folded fan. Stagger the
        # scallops in each course, with the upper course on top at the seam.
        for row in range(2):
            bands = []
            for v in (0, 0.46, 0.82, 1):
                band = []
                for i in range(17):
                    t = i / 16
                    arc = sin(t * tau / 2)
                    x = -55 + 136 * t - v * (43 - 9 * t) + 13 * row
                    y = 78 + 19 * arc + 5 * t + 1.8 * row + 4 * sin(v * tau / 2) - 3 * v
                    z = 254 + 17 * t + 19 * row - (44 + 4 * arc) * v + 2.2 * v**3 * cos((i + row) * 3.10)
                    band.append((x, s * y, z))
                bands.append(band[::s])
            self.patch(np.array(bands), "wing", arm, [0.79 + 0.14 * row] * 3, wrap=False)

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
    if "--geometry-only" not in sys.argv:
        plumage.bake(folder)
    hen = Hen()
    rig = skeleton()
    bird = hen.mesh(folder)
    rig.bind(bird, hen.weights)
    animate(rig)
    for coat in ("brown", "grey"):
        bird.name = bird.data.name = coat + "_hen"
        if coat == "grey":
            for mat in bird.data.materials:
                for node in mat.node_tree.nodes:
                    if node.type == "TEX_IMAGE" and node.image.name.endswith("_color.png"):
                        node.image = bpy.data.images.load(str(folder / ("grey_" + node.image.name)))
        export(folder / (bird.name + ".glb"))


def export(path):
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
    doc, binary = gpu_textures.read(path)
    quills = next(m for m in doc["materials"] if m["name"] == "quills")
    quills.setdefault("extensions", {})[DIFFUSE_TRANSMISSION] = {
        "diffuseTransmissionFactor": 0.12,
        "diffuseTransmissionColorTexture": quills["pbrMetallicRoughness"]["baseColorTexture"].copy(),
    }
    doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), DIFFUSE_TRANSMISSION})
    # Soft keratin on both sheets. Keep the eye glossy through its roughness.
    for material in doc["materials"]:
        material.setdefault("extensions", {})[SPECULAR_EXTENSION] = {"specularFactor": 0.115}
    doc["extensionsUsed"] = sorted({*doc["extensionsUsed"], SPECULAR_EXTENSION})
    gpu_textures.write(path, doc, binary)
    gpu_textures.image_roles(doc)
    primitives = doc["meshes"][0]["primitives"]
    triangles = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in primitives)
    if len(doc["meshes"]) != 1 or len(primitives) != 2 or triangles > 6000 or len(doc["skins"][0]["joints"]) > 24:
        raise ValueError(f"Unexpected L0 budget. Found {triangles} triangles")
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
