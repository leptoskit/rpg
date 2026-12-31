"""Blender source meshes for the two repeating forest materials."""

import math
import sys
from pathlib import Path
from random import Random

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import kit
from kit import mix, smoothstep, srgb


def bark(u, v, _points):
    """A two metre square. Integer harmonics keep the relief continuous at seams."""
    rng = np.random.default_rng(71)

    def grain(x, y, width, height):
        value = np.zeros_like(x)
        for _ in range(10):
            fx = rng.integers(width, 2 * width)
            fy = rng.integers(-height, height + 1)
            value += np.sin(math.tau * (x * fx + y * fy + rng.random()))
        return value / 5

    # Bark closes over old cuts. Narrow, paired lips run with the grain.
    x = u + 0.044 * grain(u, v, 2, 1) + 0.009 * grain(u, v, 6, 3)
    figure = grain(x, v, 3, 1)
    flakes = grain(x, v, 14, 8) + 0.35 * grain(u, v, 60, 50)
    patina = smoothstep(0.05, 0.83, grain(u, v, 2, 3) + flakes * 0.52)
    lichen = smoothstep(0.49, 0.93, grain(u, v, 6, 8) + patina * 0.25 + flakes * 0.46)
    scars = np.zeros_like(x)
    rim = np.zeros_like(x)
    for a, b, w, h, lean in [
        (0.14, 0.37, 0.024, 0.19, 0.12),
        (0.71, 0.19, 0.037, 0.076, -0.18),
        (0.46, 0.69, 0.035, 0.2, -0.05),
        (0.88, 0.73, 0.013, 0.096, 0.11),
        (0.21, 0.85, 0.017, 0.05, -0.44),
        (0.66, 0.57, 0.016, 0.17, 0.21),
    ]:
        dy = (v - b + 0.5) % 1 - 0.5
        dx = (x - a - lean * dy + 0.5) % 1 - 0.5
        ring = (dx / w) ** 2 + (dy / h) ** 2
        scars += np.exp(-3 * ring)
        rim += np.exp(-((ring - 0.91) ** 2) * 4)
    fibre = grain(x, v, 73, 17)
    cracks = smoothstep(0.43, 0.91, grain(x, v, 18, 3) + flakes * 0.28)
    relief = (
        0.024 * figure
        + 0.002 * flakes
        + 0.00034 * fibre
        - 0.004 * cracks
        + 0.007 * rim
        - 0.014 * scars
    )
    color = mix(srgb("887664"), srgb("a39885"), patina)
    color = mix(color, srgb("798359"), lichen * 0.85)
    color *= (
        1 + 0.24 * figure + 0.09 * flakes - 0.24 * cracks + 0.064 * fibre + 0.14 * rim
    )[:, None]
    color = mix(color, srgb("57442e"), scars)
    return relief, color, 0.71 + 0.12 * patina - 0.15 * rim


def bake_bark(out):
    kit.reset()
    plane = kit.Patch(
        lambda u, v: np.stack([2 * u, 2 * v, 0 * u], 1), bark, (0, 0, 1, 1)
    )
    low, high = kit.MeshData(), kit.MeshData()
    kit.add_low(low, plane, 1, 1)
    kit.add_high(high, plane, 768, 768)
    maps = kit.bake(
        low.build("tile"),
        high.build("relief"),
        1024,
        cage=0.065,
        ao_samples=12,
        ao_distance=0.08,
    )
    kit.save_maps("bark", maps, out, ao_in_color=0)


# Coordinates in the orthographic bake, from the lower left.
CLOUD = (0, 512, 512, 1024)
FROND = (704, 0, 1024, 1024)
FRUIT = (36, 36, 216, 216)
BROAD = (512, 192, 704, 680)
FERN = (256, 0, 512, 512)
SPRAY = (0, 256, 256, 512)
LEAFLET = (516, 704, 700, 1010)
SOLID = (536, 24, 680, 168)


def mango_spray(i):
    """Spray `i` of the four bush mango sprays in the leaf sheet, in its texels: the foot and the tip of its
    stalk, and for each leaf the joint where it leaves the stalk, its foot, its tip, half its width, how far it
    bows and its colour. The picture is drawn from this, and so is a spray whose leaves are modelled one by one."""
    rng = Random(602 + i)
    offset = np.array([256 * (i % 2), 512 + 256 * (i // 2)])
    root = offset + [128, 5]
    apex = offset + [rng.uniform(105, 151), 179]
    leaves = []
    for j in range(9):
        side = 1 if j % 2 == 0 else -1
        if j == 8:
            joint = apex
            start = apex + [0, 4]
            tip = start + [rng.uniform(-12, 12), 60]
        else:
            joint = root + (apex - root) * (0.095 + 0.105 * j)
            start = joint + [side * rng.uniform(10, 25), rng.uniform(1, 8)]
            tip = start + [side * rng.uniform(49, 62), rng.uniform(3, 21) + j * 1.83]
        shade = rng.choice(["a0b857", "75943e", "94aa48", "b7c367", "849d46"])
        width, bend = rng.uniform(8.9, 12.4), rng.uniform(-0.21, 0.21)
        leaves.append((joint, start, tip, width, bend, shade))
    return root, apex, leaves


class Sprig:
    """Folded blades, ribs and petioles. Distances in texels of the 1K bake."""

    def __init__(self):
        self.mesh = kit.MeshData()
        self.random = Random(407)
        self.depth = 0

    def broad(self):
        # Ribbed blades form a shallow accordion. A thin stalk sits on the fold.
        def shape(u, v):
            width = 82 * np.sin(v * math.pi) ** 0.29
            return np.column_stack(
                (
                    608 + (2 * u - 1) * width,
                    208 + 458 * v,
                    self.depth
                    + 8 * abs(2 * u - 1)
                    + 1.2 * np.cos(2 * math.pi * (v * 49 - abs(u - 0.5) * 3)),
                )
            )

        def paint(u, v, _):
            flutes = np.cos(2 * math.pi * (v * 49 - abs(u - 0.5) * 3))
            hue = mix(srgb("83a943"), srgb("afbf59"), 0.46 + 0.28 * flutes + 0.18 * u)
            return 0 * v, hue, np.full(len(v), 0.43)

        kit.add_high(
            self.mesh,
            kit.Patch(shape, paint, (0, 0, 1, 1), pole0=True, pole1=True),
            42,
            252,
        )
        self.depth += 11
        self.blade((608, 203), (608, 669), 2.7, srgb("c9ce76"), taper=0.29)

    def fern(self):
        self.blade((385, 7), (385, 498), 3.6, srgb("b9b653"), taper=0.27)
        for sign in (-1, 1):
            for j in range(32):
                t = j / 32
                y = 64 + t * 412 + self.random.uniform(-3, 3)
                length = (25 + 74 * math.sin(math.pi * t**0.66) ** 0.65) * (
                    1 - 0.44 * t**5
                )
                tip = (385 + sign * length, y + length * (0.13 + 0.42 * t))
                self.blade(
                    (385 - sign * 5, y),
                    tip,
                    self.random.uniform(6.4, 8.4),
                    srgb("a0bd54"),
                    sign * 0.73,
                    0.34,
                )

    def broadleaf_spray(self):
        for i in range(9):
            a = i * 2.4
            anchor = np.array([128, 370]) + math.sqrt(i) * np.array(
                [math.sin(a) * 25, math.cos(a) * 27]
            )
            self.blade((128, 267), anchor, 2, srgb("a29b60"), taper=0.06)
            for j in range(9):
                angle = j * 2.4 + a
                length = self.random.uniform(25, 48)
                tip = anchor + length * np.array([math.sin(angle), math.cos(angle)])
                tip = np.clip(tip, [6, 271], [249, 505])
                self.blade(
                    anchor,
                    tip,
                    length * 0.33,
                    srgb(self.random.choice(["86ac52", "bdd372", "789340"])),
                    0.2,
                    0.57,
                )

    def kernels(self):
        rng = Random(21)
        # Six rows of interlocking fruit. The low bunch wraps this bake around
        # its core, with a second ring of actual fruit along its silhouette.
        for j in range(7):
            for i in range(7):
                x = 121 + ((i - 3) * 30) + 15 * (j % 2) + rng.uniform(-4, 4)
                y = 126 + ((j - 3) * 30) + rng.uniform(-5, 5)
                hue = srgb(
                    rng.choice(["b45423", "d88523", "df8b30", "c46523", "b06326"])
                )
                tip = srgb(rng.choice(["462830", "522632", "6b3226", "94452a"]))
                self.depth += 3

                def shape(u, v, x=x, y=y):
                    a = u * math.tau
                    radial = np.sin(v * math.pi) ** 0.58
                    z = -np.cos(v * math.pi)
                    return np.column_stack(
                        (
                            x + 17.7 * np.cos(a) * radial + z * 4,
                            y + 21 * np.sin(a) * radial + z * 10,
                            self.depth + z * 21,
                        )
                    )

                def paint(u, v, _, hue=hue, tip=tip):
                    pigment = mix(
                        hue,
                        tip,
                        smoothstep(0.68, 0.91, v + 0.06 * np.cos(3 * math.pi * u)),
                    )
                    return np.zeros(len(u)), pigment, np.full(len(u), 0.48)

                kit.add_high(
                    self.mesh,
                    kit.Patch(
                        shape, paint, (0, 0, 1, 1), closed=True, pole0=True, pole1=True
                    ),
                    14,
                    11,
                )

    def palm(self):
        rng = self.random
        for sign in (-1, 1):
            for j in range(98):
                t = j / 98
                y = 112 + t * 876 + rng.uniform(-3, 3)
                length = (52 + 91 * math.sin(t**0.74 * math.pi) ** 0.6) * (
                    1 - 0.63 * t**5
                )
                length *= rng.uniform(0.73, 1)
                tip = (
                    864 + sign * length,
                    y + length * (0.18 + 0.79 * t) + rng.uniform(-28, 18),
                )
                color = srgb(
                    rng.choice(["89ac4c", "739b44", "93b151", "8ba742", "669043"])
                )
                self.blade(
                    (864, y),
                    tip,
                    rng.uniform(4.0, 7.5),
                    color,
                    sign * rng.uniform(0.04, 1.92),
                    0.46,
                )
        self.depth += 2
        self.blade((864, 6), (864, 1019), 4.8, srgb("c2b264"), 0.0, 0.1)

    def blade(self, start, end, width, color, bend=0, taper=0.65, ridge=0.14, steps=9):
        start, end = np.array(start), np.array(end)
        dx, dy = end - start
        side = np.array([dy, -dx]) / math.hypot(dx, dy)
        us = np.array([-1, -0.11, 0, 0.11, 1])
        vs = np.linspace(0, 1, steps)
        u, v = np.meshgrid(us, vs)
        u, v = u.ravel(), v.ravel()
        profile = np.maximum(0.01, np.sin(math.pi * v)) ** taper
        shift = width * (u * profile + bend * np.sin(math.pi * v))
        p = start + (end - start) * v[:, None] + side * shift[:, None]
        self.depth += 0.08
        z = self.depth + ridge * width * (1 - abs(u)) * profile
        color = color * (0.76 + 0.22 * v + 0.19 * (u == 0) - 0.09 * u)[:, None]
        self.mesh.grid(
            np.column_stack((p, z)), us, vs, kit.Patch(None, None, (0, 0, 1, 1)), color
        )

    def shy(self):
        """A cupped, round-ended leaflet with a raised midrib and six pairs of veins."""

        def shape(u, v):
            width = 80 * np.sin(v * math.pi) ** 0.38 * (0.7 + 0.45 * v)
            return np.column_stack(
                [
                    608 + (2 * u - 1) * width,
                    710 + 292 * v,
                    self.depth + 13 * (1 - abs(2 * u - 1)) + 3 * np.sin(v * math.pi),
                ]
            )

        def paint(u, v, _):
            base = mix(srgb("86a744"), srgb("d5df79"), v * 0.8 + 0.18 * u)
            return 2 * (1 - abs(2 * u - 1)), base, np.full(len(v), 0.57)

        kit.add_high(
            self.mesh,
            kit.Patch(shape, paint, (0, 0, 1, 1), pole0=True, pole1=True),
            14,
            32,
        )
        self.depth += 21
        self.blade((608, 710), (608, 984), 3.5, srgb("e9d774"), taper=0.28)
        for sign in [-1, 1]:
            for i in range(6):
                length = math.sin((i + 2) * math.pi / 9) ** 0.55
                y = 746 + i * 32
                self.blade(
                    (608, y),
                    (608 + sign * 54 * length, y + 42),
                    1.32,
                    srgb("c8cf74"),
                    0.9,
                )

    def ceiba(self):
        # Each fork ends in a fan of five to seven tapered leaflets.
        rng = self.random
        base = np.array([251, 524])
        for i in range(13):
            a = (i * 2.4) % math.tau
            radius = (i / 13) ** 0.5
            fork = np.array(
                [252 + 163 * radius * math.cos(a), 769 + 158 * radius * math.sin(a)]
            )
            self.blade(base, fork, 3.6, srgb("a78655"), taper=0)
            for j in range(7):
                turn = j * 2.4 + a
                tip = fork + np.array([math.cos(turn), math.sin(turn)]) * (j + 1) * 7
                self.blade(fork, tip, 1.7, srgb("bbbe76"), taper=0)
                hue = srgb(
                    rng.choice(["aac15a", "819f4c", "b8c769", "8ba759", "a6bd68"])
                )
                for k in range(6):
                    angle = k * 0.89 + turn
                    length = rng.uniform(22, 44)
                    end = tip + length * np.array([math.sin(angle), math.cos(angle)])
                    end = np.clip(end, [7, 524], [505, 1016])
                    self.blade(tip, end, length * 0.285, hue, rng.uniform(-0.3, 0.3))

    def mango(self):
        """Four 256 px cutouts. Short petioles keep open air between the blades."""
        for i in range(4):
            root, apex, leaves = mango_spray(i)
            stalk = srgb("ad9353")
            self.blade(root, apex, 2.25, stalk, taper=0.18)
            for joint, start, tip, width, bend, shade in leaves:
                self.blade(joint, start, 1.57, stalk, taper=0.08)
                shade = srgb(shade)
                self.blade(start, tip, width, shade, bend=bend, taper=0.73, steps=21)
                self.blade(start, start + (tip - start) * 0.87, 0.92, shade * 1.52, taper=0.3)

    def build(self, *, mango=False):
        self.kernels()
        self.palm()
        self.shy()

        if mango:
            self.mango()
        else:
            self.ceiba()
        self.broad()
        self.fern()
        self.broadleaf_spray()
        self.blade((608, 6), (608, 186), 88, np.ones(3), taper=0, ridge=0)
        obj = self.mesh.build("sprays")
        obj.data.materials.append(kit._emission_material("pigment", kit._color_output))


def atlas(out, *, mango=False):
    scene = kit.reset()
    Sprig().build(mango=mango)
    camera = bpy.data.objects.new("projection", bpy.data.cameras.new("projection"))
    scene.collection.objects.link(camera)
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 1024
    camera.data.clip_end = 2048
    camera.location = (512, 512, 1024)
    scene.camera = camera
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = 1024
    scene.cycles.samples = 8
    scene.cycles.max_bounces = 0
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.filepath = str(out / "leaves.png")
    bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    out = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    out.mkdir(exist_ok=True, parents=True)
    if "--leaves" not in sys.argv:
        bake_bark(out)
    atlas(out)
