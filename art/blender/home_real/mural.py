"""Mum paints from the door towards the unmarked clay. Coordinates in metres."""

import bpy
import kit
import numpy as np
import painted_wall as brush
from kit import smoothstep
from painted_wall import CHARCOAL, WHITE
from place.earth import png
from surfaces import cracks2, finish, noise2
from survey import AT
from texture_mips import from_srgb, pixels, to_srgb

STATES = ("dry", "wet", "pressed", "printed", "two_prints")
MAPS = ("color", "normal", "orm")
DENSITY = 512


def story(p):
    """One adult's pictures. No border, writing or marks from the children."""

    def stroke(points, w, ink=WHITE, dry=0.34):
        p.stroke(points, w, ink, (0.045, 0.18), dry)

    def oval(x, y, a, b, ink):
        for t in np.linspace(-0.95, 0.95, max(4, int(2 * b / 0.034))):
            r = a * np.sqrt(1 - t * t)
            stroke([(x + r, y + b * t), (x - 0.018, y + b * t + 0.013), (x - r, y + b * t - 0.007)], 0.053, ink, 0.27)

    # The pot with two handles at shoulder height.
    x = 121 - AT["mark_with_ears"][1]
    oval(x, 0.748, 0.245, 0.224, WHITE)
    for sign in [-1, 1]:
        stroke([(x + sign * a, h) for a, h in [(0.16, 0.86), (0.30, 0.94), (0.35, 0.84), (0.21, 0.71)]], 0.042)
    stroke([(x - 0.16, 1.0), (x, 0.977), (x + 0.17, 0.995)], 0.078)
    stroke([(x - 0.12, 1.006), (x, 0.99), (x + 0.11, 1.007)], 0.029, CHARCOAL)
    # A folded leaf.
    for t in np.linspace(0.04, 0.96, 22):
        a = 5.24 + t * 0.94
        b = 0.575 + 0.424 * t
        r = 0.19 * np.sin(t * np.pi) ** 0.75
        stroke([(a - r * 0.38, b + r), (a, b), (a + r * 0.38, b - r)], 0.077, CHARCOAL)
    stroke([(5.19, 0.55), (5.75, 0.81), (6.19, 1.03)], 0.031)
    for i in range(1, 6):
        a = 5.25 + 0.134 * i
        b = 0.56 + 0.064 * i
        stroke([(a, b), (a + 0.03, b + 0.11), (a + 0.02, b + 0.20 * np.sin(i * 0.47))], 0.021)
        stroke([(a, b), (a + 0.14, b - 0.034), (a + 0.21, b - 0.10)], 0.018)
    # Fish, tail, eye, gill and scales.
    oval(7.19, 0.79, 0.45, 0.198, WHITE)
    stroke([(6.58, 0.93), (6.8, 0.78), (6.56, 0.633)], 0.068)
    stroke([(7.43, 0.95), (7.34, 0.81), (7.43, 0.638)], 0.031, CHARCOAL)
    p.dot(7.49, 0.8, 0.026, CHARCOAL)
    for i in range(7):
        a = 6.93 + i * 0.048
        stroke([(a, 0.859), (a - 0.033, 0.82), (a - 0.014, 0.78)], 0.018, CHARCOAL)
    # A creek she has decided to turn into a road. She ran out of paint on the left.
    for offset in [-0.072, 0.069]:
        stroke(
            [(a, 1.294 + offset + 0.087 * np.sin(3.33 * a - 1.2)) for a in np.linspace(7.86, 4.04, 19)], 0.082, dry=0.69
        )
    # Young yams on three mounds, then a canoe.
    for i, a in enumerate([4.44, 5.04, 5.61]):
        for t in np.linspace(0, 1, 7):
            z = 1.56 + t * (0.26 - 0.025 * i)
            r = 0.306 * (1 - t**1.7) ** 0.5
            stroke([(a + r, z), (a, z + 0.02), (a - r, z)], 0.062, dry=0.47)
        for sign in [-1, 1]:
            stroke(
                [(a, z), (a + 0.035 * sign, z + 0.12), (a + 0.116 * sign, z + 0.171), (a + 0.057 * sign, z + 0.091)],
                0.031,
            )
    for t in np.linspace(0, 1, 7):
        stroke([(6.05, 1.88), (6.47, 1.61 + 0.17 * t), (7.05, 1.574 + 0.18 * t), (7.75, 1.896)], 0.048, CHARCOAL)
    stroke([(6.05, 1.88), (6.47, 1.61), (7.05, 1.574), (7.75, 1.896)], 0.027)
    for a in np.linspace(6.48, 7.3, 5):
        stroke([(a, 1.78), (a + 0.11, 1.89)], 0.029)


def save(out, name, maps):
    for key, v in maps.items():
        png(out / f"{name}_{key}.png", (to_srgb(v) if key == "color" else v)[::-1])


def bake(out):
    p = brush.Painting(DENSITY)
    # Preserve the fissures through the pigment. Use the same laterite grains as the foot.
    scan = pixels(out / "dry_clay_colour.png")
    for sl in [slice(0, 2048), slice(2048, 4096)]:
        grit = scan[::2, :, 3]
        dust = from_srgb(scan[::2, :, :3])
        p.color[:, sl] = p.color[:, sl] * 0.49 + dust * [0.39, 0.277, 0.23]
        p.height[:, sl] += 0.007 * (grit - grit.mean())
    uneven = np.random.default_rng(79).normal(0, 0.00029, p.height.shape)
    p.height += uneven
    p.color *= np.clip(1 + uneven[:, :, None] * 281, 0.66, 1.38)
    del uneven
    dry = p.color.copy()
    story(p)
    # The mineral wash settles into pores but leaves some ground showing at the ridges.
    for j in range(0, 1024, 128):
        v = slice(j, j + 128)
        scratch = noise2(p.x[v], p.y[v], 118, 215, 795)
        p.color[v] += (dry[v] - p.color[v]) * smoothstep(0.25, 0.93, scratch[..., None]) * 0.53
    for j in range(0, 1024, 128):
        sl = slice(j, j + 128)
        x, y = p.x[sl], p.y[sl]
        w = 0.018 * noise2(x, y, 14, 13, 7)
        cut = (1 - smoothstep(0.002, 0.010, cracks2(x + w, y - w, 2.6, 93))) * smoothstep(
            0.12, 0.42, noise2(x, y, 1.3, 1.2, 61)
        )
        p.color[sl] += (dry[sl] * 0.49 - p.color[sl]) * cut[..., None]
        p.height[sl] -= 0.0032 * cut
    del dry
    maps = finish(p.height, p.color, p.rough, DENSITY, cavity=0)
    save(out, "mural", {k: np.concatenate(np.split(v, 2, axis=1)) for k, v in maps.items()})
    del maps
    # The square metre under the player's hand is its own UV island, cut out
    # of this wall. Every state keeps its four edges and the same geometry.
    cut = np.s_[128:640, 1280:1792]

    def patch():
        return [v[cut].copy() for v in (p.height, p.color, p.rough)]

    def write(name, fields):
        save(out, name, finish(*fields, DENSITY, cavity=0))

    write("dry", patch())
    background = p.height[cut].copy()
    brush.wet_patch(p, False)
    height, colour, rough = patch()
    x, y = p.x[cut], p.y[cut]
    u = x - 3.04
    v = y - 0.80
    wipe = smoothstep(0.98, 0.66, np.hypot(u / 0.39, v / 0.31) + 0.077 * noise2(x, y, 9, 18, 703))
    height += (background * 0.23 + 0.0026 + 0.00056 * np.sin(136 * (v + 0.85 * u * u)) - height) * wipe * 0.86
    colour += (brush.WET_CLAY * 0.84 - colour) * wipe[..., None] * 0.77
    rough += (0.27 - rough) * wipe * 0.86
    write("wet", (height, colour, rough))
    x, y = p.x[cut], p.y[cut]
    for name, offset, length, push in [
        ("pressed", 0, 0.14, 0.6),
        ("printed", 0, 0.14, 1),
        ("two_prints", 0.2, 0.09, 1),
    ]:
        d = brush.hand(
            x, y, (3 - offset, 0.75 - offset / 2), length, 0.14 if offset == 0 else -0.18, 1 if offset == 0 else -1
        )
        dent = smoothstep(0.002, -0.003, d)
        lip = np.exp(-(((d - 0.003) / 0.003) ** 2))
        fields = (
            height + push * (0.002 * lip - 0.005 * dent),
            colour * (1 - 0.22 * push * dent[..., None]),
            rough - 0.09 * push * dent,
        )
        write(name, fields)
        if name == "printed":
            height, colour, rough = fields


def material(out, name):
    images = {}
    for key in MAPS:
        image = bpy.data.images.load(str(out / f"{name}_{key}.png"), check_existing=True)
        if key != "color":
            image.colorspace_settings.name = "Non-Color"
        images[key] = image
    mat = kit.pbr_material(name, images)
    for node in mat.node_tree.nodes:
        if node.type == "VERTEX_COLOR":
            node.layer_name = "tint"
    return mat
