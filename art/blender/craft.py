"""The third shared sheet: hull wood, carved posts, nets, a fish trap, creek mud.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/craft.py -- OUT_DIR [--size 2048]

It is painted, not baked, with the tools in surfaces.py, and laid out in the
same way: strips that repeat every four metres. `net`, `trap`, the footprints
and the chips are cut out by alpha.

**The nine marks on the Shed's posts are invented for this game.** They are
pictures, not writing, and not nsibidi, uli or any other real system. None is
taken from a real society's carving, and no post is a figure. Have a reader
from the region confirm that before they are final. Each of the nine family
compounds keeps one post, oils it, and cut its own mark. In the order they came
to this shore, which is the order up the tall post at the front:

1. **The canoe** and the water it parts. The boy's family. Dad cut the same one
   on his own door.
2. **Three stools**, one lower than the others. Etebom Asuquo's. Somebody in
   that house must always give up the good stool.
3. **The leaf that grows in pairs**, with one leaf picked. Mma Nkoyo's.
4. **The cord with knots.** Mma Adiaha's. Every knot is a debt, and one has
   been undone.
5. **Six yam mounds**, five large and one small. Uko's, for five sisters and Uko.
6. **The net with a hole.** Efiong's. The hole was cut on purpose. The family
   says it is the fish they let go.
7. **The pot on its fire**, with the salt drying in rows under it. The salt boilers.
8. **The palm and the climbing loop.** The wine and oil cutters.
9. **Footprints coming out of the trees.** The family that came last. The mark
   stops half way: they say they have not finished arriving.
"""

import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
from kit import smoothstep, srgb
from surfaces import (
    PERIOD,
    SIZE,
    STRIPS,
    THATCH_NEW,
    TIMBER,
    TIMBER_DARK,
    TIMBER_LIGHT,
    axes,
    blend,
    curve_points,
    fbm2,
    finish,
    line_field,
    noise2,
    save_sheet,
    wood,
)

# The art direction's creek mud is #4B4744. Under a blue sky that grey turns purple, so it is warmed here.
MUD = srgb("4e4439")
MUD_DRY = srgb("6c5f50")
CREEK = srgb("5c5a3c")
FRESH = srgb("b98a55")  # wood cut today
CORD = srgb("86704c")
TARRED = srgb("4d4030")  # net cord, dark from bark dye and years of creek
MARKS = 9
REGISTER = PERIOD / MARKS  # metres of post that one mark takes


def dabs(x, y, seed, rows, long, py):
    """Overlapping adze cuts: shallow scoops in rows along the grain."""
    pitch = py / rows
    height, edge = np.full(x.shape, -1.0), np.zeros(x.shape)
    count = round(PERIOD / long)
    for shift in (0, 1):
        row = np.floor(y / pitch + 0.5 * shift).astype(int)
        offset = 0.5 * shift + 0.37 * row
        column = np.floor(x / long + offset).astype(int)
        jitter = kit._hash(column % count, row % rows, np.full_like(row, shift), seed)
        fx = (x / long + offset) % 1 - 0.5 + 0.22 * (jitter - 0.5)
        fy = (y / pitch + 0.5 * shift) % 1 - 0.5 + 0.18 * (jitter - 0.5)
        bowl = -0.0035 + 0.0125 * (fx * fx * 0.9 + fy * fy * 1.5) - 0.0015 * jitter
        cut = -bowl
        edge = np.where(cut > height, jitter, edge)
        height = np.maximum(height, cut)
    return -height, edge


def hull(x, y, _texel):
    """A dugout's skin, a metre of it: adze cuts gone soft, then years of water.

    A new canoe is singed with burning grass, which blackens it. Vertex colour
    says how much of that is left.
    """
    metres = STRIPS["hull"].metres
    grain = fbm2(x, y, 1.25, 48, 500, 4, py=metres)
    broad = fbm2(x, y, 0.75, 4, 501, 3, py=metres)
    scoop, own = dabs(x, y, 502, 9, 0.222, metres)
    worn = smoothstep(-0.25, 0.5, fbm2(x, y, 1, 3, 503, 3, py=metres))
    height = 0.62 * scoop * (1 - 0.55 * worn) + 0.0009 * grain + 0.003 * broad
    color = blend(srgb("6d5a49"), srgb("8b7a68"), np.clip(0.35 + 0.8 * broad + 0.35 * worn, 0, 1))
    color = blend(color, TIMBER_DARK, np.clip(0.18 - 0.75 * grain + 0.3 * (own - 0.5), 0, 0.72))
    # Checks: long splits along the grain where the sun has had it.
    wander = y + 0.012 * noise2(x, y, 1.5, 3, 504, py=metres)
    split = np.abs(noise2(x, wander, 0.75, 15, 505, py=metres))
    split = (1 - smoothstep(0.0, 0.055, split)) * smoothstep(0.15, 0.5, fbm2(x, y, 1, 4, 506, 2, py=metres))
    height -= 0.004 * split
    color = blend(color, TIMBER_DARK * 0.5, 0.8 * split)
    return height, color, 0.80 - 0.16 * worn + 0.05 * grain


def mud(x, y, _texel):
    """Creek mud: soft, brown and mostly rough, sucked into low swells. No holes: those come in families."""
    metres = STRIPS["mud"].metres
    broad = fbm2(x, y, 1, 2, 520, 3, py=metres)
    middle = fbm2(x, y, 5, 7, 521, 3, py=metres)
    fine = fbm2(x, y, 26, 31, 526, 3, py=metres)
    ripple = np.sin(2 * np.pi * (y * 9 + 0.9 * noise2(x, y, 1.5, 2, 522, py=metres) + 0.5 * middle))
    ripple = ripple * smoothstep(-0.1, 0.6, noise2(x, y, 0.75, 2, 523, py=metres))
    height = 0.009 * broad + 0.0040 * middle + 0.0011 * ripple + 0.0009 * fine
    color = blend(MUD, MUD_DRY, np.clip(0.36 + 0.7 * broad + 0.25 * middle + 0.22 * fine, 0, 1))
    rough = 0.80 - 0.08 * broad + 0.05 * middle + 0.05 * fine
    # Bits the tide brought.
    speck = smoothstep(0.86, 0.94, noise2(x, y, 45, 28, 525, py=metres))
    return height + 0.002 * speck, blend(color, srgb("8a6f4c"), 0.6 * speck), np.clip(rough + 0.2 * speck, 0.6, 0.95)


class Carver:
    """Cuts strokes into the posts' strip. `a` runs up the post, `b` round it."""

    def __init__(self, a, b, height, color, rough):
        self.a, self.b, self.height, self.color, self.rough = a, b, height, color, rough
        self.round = STRIPS["carved"].metres

    def cut(self, points, width, deep=0.011, base=0.0):
        """One V-shaped line through (round, up) points, in metres from the mark's middle."""
        line = curve_points([(base + up, self.round / 2 + across) for across, up in points], 40)
        i = (self.a[0] > line[:, 0].min() - 0.06) & (self.a[0] < line[:, 0].max() + 0.06)
        if not i.any():
            return
        a, b = self.a[:, i], self.b[:, i]
        d, _, t = line_field(a, b, line)
        half = width / 2 * np.minimum(1, 0.45 + 2.6 * np.minimum(t, 1 - t))
        self._apply(i, 1 - smoothstep(half * 0.35, half, d), deep, np.exp(-(((d - half - 0.006) / 0.005) ** 2)))

    def sink(self, distance, i, deep=0.012):
        """Takes away the ground where `distance` is below zero."""
        self._apply(i, 1 - smoothstep(-0.006, 0.002, distance), deep, np.exp(-(((distance - 0.006) / 0.005) ** 2)))

    def _apply(self, i, cut, deep, lip):
        self.height[:, i] = np.minimum(self.height[:, i], self.height[:, i] * (1 - cut) - deep * cut)
        self.color[:, i] = blend(self.color[:, i], TIMBER_DARK * 0.55, 0.80 * cut)
        self.color[:, i] = blend(self.color[:, i], TIMBER_LIGHT * 1.25, 0.42 * lip * (1 - cut))
        self.rough[:, i] = self.rough[:, i] + 0.16 * cut - 0.10 * lip * (1 - cut)

    def window(self, base):
        i = (self.a[0] > base - 0.02) & (self.a[0] < base + REGISTER + 0.02)
        return i, self.a[:, i] - base, self.b[:, i] - self.round / 2


def carved(x, y, _texel):
    """Nine marks, one after another up the post, each cut twice round it."""
    metres = STRIPS["carved"].metres
    height, color, rough = wood(x, y, 540, 0.10, py=metres)
    scoop, _ = dabs(x, y, 541, 6, 0.16, metres)
    height = height + 0.30 * scoop
    color, rough = np.clip(color * 1.30, 0, 1), rough - 0.10  # each family oils its own
    knife = Carver(x, y, height, color, rough)
    for k in range(MARKS):
        base = k * REGISTER
        # A pair of cut rings divides the marks. No two gaps are the same.
        for at, wide in ((0.022, 0.024), (0.055 + 0.006 * (k % 3), 0.014)):
            wave = [(b, at + 0.004 * np.sin(9 * b + k)) for b in np.linspace(-metres / 2 - 0.02, metres / 2 + 0.02, 7)]
            knife.cut(wave, wide, 0.010, base)
        for side in (-metres / 4, metres / 4):
            mark(knife, k, base, side)
    return knife.height, knife.color, knife.rough


def mark(knife, k, base, side):
    """The mark of family `k` + 1, on one face of the post. About 34 by 34 cm."""
    low, tall = 0.085, REGISTER - 0.105
    i, a, b = knife.window(base)
    b = b - side

    def line(points, width=0.017, deep=0.011):
        knife.cut([(side + px, low + pz * tall) for px, pz in points], width, deep, base)

    def hole(px, pz, rx, rz, lean=0.0):
        """A sunk oval. Sizes in metres."""
        dx, dz = b - px, a - low - pz * tall
        dx, dz = dx * np.cos(lean) + dz * np.sin(lean), dz * np.cos(lean) - dx * np.sin(lean)
        knife.sink((np.hypot(dx / rx, dz / rz) - 1) * min(rx, rz), i)

    if k == 0:
        up = np.clip((a - low) / tall, 0, 1)
        half = 0.050 * np.sin(np.pi * up) ** 0.6
        knife.sink(np.where((a > low) & (a < low + tall), np.abs(b - 0.006 * np.sin(up * 4)) - half, 0.05), i, 0.014)
        for way in (-1, 1):
            for n in range(2):
                line(
                    [
                        (way * (0.026 + 0.036 * n), 0.0),
                        (way * (0.078 + 0.028 * n), 0.5),
                        (way * (0.030 + 0.036 * n), 1.0),
                    ]
                )
    elif k == 1:
        for px, low_z, high_z, wide in (
            (-0.095, 0.04, 0.62, 0.044),
            (0.0, 0.04, 0.40, 0.046),
            (0.097, 0.04, 0.74, 0.042),
        ):
            line([(px - wide, high_z + 0.05), (px, high_z - 0.02), (px + wide, high_z + 0.05)], 0.026)
            line([(px - 0.6 * wide, low_z), (px - 0.30 * wide, high_z - 0.08)], 0.015)
            line([(px + 0.6 * wide, low_z), (px + 0.30 * wide, high_z - 0.08)], 0.015)
    elif k == 2:
        line([(0.004, 0.0), (-0.006, 0.5), (0.008, 1.0)], 0.013)
        for n, pz in enumerate((0.20, 0.47, 0.74)):
            for way in (-1, 1):
                if (n, way) == (1, 1):
                    line([(0.010, pz - 0.10), (0.036, pz - 0.05)], 0.011)  # the leaf that was picked
                    continue
                hole(way * 0.066, pz + 0.03, 0.052, 0.024, way * -0.55)
    elif k == 3:
        cord = [(-0.13, 0.80), (-0.07, 0.62), (0.0, 0.78), (0.07, 0.60), (0.135, 0.74)]
        line(cord, 0.015)
        for px, drop, knots in (
            (-0.105, 0.62, 3),
            (-0.045, 0.58, 2),
            (0.018, 0.68, 4),
            (0.075, 0.52, 0),
            (0.122, 0.58, 1),
        ):
            line([(px, 0.70), (px + 0.010, 0.70 - drop / 2), (px - 0.006, 0.70 - drop)], 0.009, 0.007)
            for n in range(knots):
                hole(px + 0.004, 0.52 - 0.145 * n, 0.015, 0.012)
    elif k == 4:
        mounds = [(-0.085, 0.04, 1.0), (0.0, 0.04, 1.08), (0.088, 0.04, 0.95), (-0.045, 0.40, 1.0), (0.046, 0.40, 0.95)]
        for px, pz, size in (*mounds, (0.0, 0.76, 0.55)):
            w = 0.036 * size
            line(
                [
                    (px - w, pz),
                    (px - 0.5 * w, pz + 0.20 * size),
                    (px, pz + 0.27 * size),
                    (px + 0.5 * w, pz + 0.20 * size),
                    (px + w, pz),
                ]
            )
            hole(px, pz + 0.09 * size, 0.012 * size, 0.018 * size)
    elif k == 5:
        for n in range(5):
            for way in (-1, 1):
                start = -0.24 + 0.12 * n
                points = [(way * (start + 0.27 * s), s) for s in np.linspace(0, 1, 9)]
                run = []
                for px, pz in points:
                    inside = abs(px) < 0.145 and not (abs(px - 0.03) < 0.045 and abs(pz - 0.56) < 0.15)
                    if inside:
                        run.append((px, pz))
                    elif len(run) > 1:
                        line(run, 0.011, 0.008)
                        run = []
                    else:
                        run = []
                if len(run) > 1:
                    line(run, 0.011, 0.008)
    elif k == 6:
        up = np.clip((a - low - 0.40 * tall) / (0.42 * tall), 0, 1)
        half = 0.030 + 0.075 * np.sin(np.pi * np.clip(up * 0.92 + 0.10, 0, 1)) ** 0.8
        knife.sink(np.where((a > low + 0.40 * tall) & (a < low + 0.82 * tall), np.abs(b) - half, 0.05), i, 0.014)
        line([(-0.072, 0.90), (0.0, 0.87), (0.074, 0.91)], 0.018)
        for px, tall_z in ((-0.066, 0.30), (0.0, 0.35), (0.064, 0.27)):
            line([(px - 0.012, 0.13), (px + 0.014, 0.22), (px, tall_z)], 0.020)
        for n in range(7):
            hole(-0.114 + 0.038 * n, 0.045, 0.012, 0.011)
    elif k == 7:
        line([(-0.018, 0.0), (-0.004, 0.40), (0.010, 0.74)], 0.013)
        line([(0.022, 0.0), (0.028, 0.40), (0.032, 0.72)], 0.013)
        for bend, rise in ((-0.135, 0.62), (-0.110, 0.90), (-0.035, 1.0), (0.075, 0.98), (0.135, 0.84), (0.150, 0.58)):
            line([(0.020, 0.75), (0.45 * bend + 0.012, 0.5 * (0.78 + max(rise, 0.86)) + 0.03), (bend, rise)], 0.015)
        line(
            [
                (-0.075, 0.36),
                (-0.020, 0.27),
                (0.062, 0.30),
                (0.092, 0.42),
                (0.030, 0.47),
                (-0.050, 0.45),
                (-0.075, 0.36),
            ],
            0.014,
        )
        for pz in (0.10, 0.19, 0.55, 0.64):
            line([(-0.014, pz), (0.026, pz + 0.025)], 0.009, 0.006)
    else:
        for px in (-0.12, -0.070, 0.068, 0.118):
            line([(px, 0.52), (px + 0.004, 0.76), (px - 0.003, 1.0)], 0.018)
        for px, pz, lean in ((0.022, 0.90, 0.15), (-0.026, 0.68, -0.1), (0.026, 0.45, 0.12), (-0.020, 0.22, -0.12)):
            hole(px, pz + 0.045, 0.017, 0.021, lean)
            hole(px, pz - 0.050, 0.012, 0.014, lean)
        # The last one is only pricked out.
        for n in range(4):
            hole(0.026 + 0.012 * np.cos(n * 1.6), 0.05 + 0.03 * np.sin(n * 1.6), 0.0035, 0.0035)


def net(x, y, _texel):
    """Thin dark cord, knotted by hand. No two meshes are the same size, and none is square."""
    metres = STRIPS["net"].metres
    mesh = metres / 12
    count = round(PERIOD / mesh)
    wide = PERIOD / count
    pull = 0.017 * noise2(x, y, 2, 3, 560, py=metres) + 0.007 * noise2(x, y, 7, 9, 564, py=metres)
    slip = 0.015 * noise2(x, y, 2.5, 3, 565, py=metres) + 0.006 * noise2(x, y, 8, 8, 566, py=metres)
    u, w = (x + pull) / wide, (y + slip) / mesh
    p, q = u + w, u - w
    a = np.abs((p + 0.5) % 1 - 0.5) * mesh / np.sqrt(2)
    b = np.abs((q + 0.5) % 1 - 0.5) * mesh / np.sqrt(2)
    knot = np.hypot(a, b)
    radius = 0.0030 * (1 + 0.22 * noise2(x, y, 30, 30, 561, py=metres))
    near = np.minimum(a, b)
    height = 0.004 * np.sqrt(np.maximum(1 - (near / radius) ** 2, 0)) + 0.005 * np.exp(-((knot / 0.0055) ** 2))
    alpha = np.maximum(1 - smoothstep(radius * 0.5, radius * 1.3, near), 1 - smoothstep(0.0050, 0.0085, knot))
    # Far off, a texture shows its average. If the holes were quite clear, that would fall below the
    # cut-off and the net would vanish. So they keep a little alpha, just short of showing.
    alpha = np.maximum(alpha, 0.41 + 0.03 * noise2(x, y, 3, 3, 563, py=metres))
    twist = np.sin(2 * np.pi * (x + y) * 130)
    tone = np.clip(0.42 + 0.5 * fbm2(x, y, 2, 3, 562, 3, py=metres) + 0.12 * twist, 0, 1)
    return height, blend(TARRED * 0.62, TARRED * 1.25, tone), np.full(x.shape, 0.92), alpha


def trap(x, y, _texel):
    """Split palm ribs side by side, bound every hand's breadth with a double twine."""
    metres = STRIPS["trap"].metres
    ribs = 14
    pitch = metres / ribs
    row = np.floor(y / pitch).astype(int) % ribs
    own = kit._hash(row, row * 0 + 3, row * 0, 580)
    middle = (y / pitch) % 1 - 0.5 + 0.14 * noise2(x, row + 0.5, 1.25, 1, 581, py=None) + 0.16 * (own - 0.5)
    half = 0.315 + 0.06 * (own - 0.5)
    rib = np.maximum(1 - (middle / half) ** 2, 0)
    alpha = 1 - smoothstep(half * 0.88, half * 1.10, np.abs(middle))
    height = 0.006 * np.sqrt(rib)
    grain = noise2(x, y, 2, 190, 582)
    hue = blend(THATCH_NEW[4] * 0.80, srgb("8c7a5e") * 0.78, np.clip(own + 0.3 * grain, 0, 1))
    color = hue * (0.90 + 0.10 * grain)[..., None]
    count = 33
    step = PERIOD / count
    along = (x + 0.006 * noise2(x, y, 1, 9, 583, py=metres)) / step
    near = np.abs((along % 1) - 0.5) * step
    for shift, phase in ((-0.007, 0), (0.007, 1)):
        d = np.abs(((along % 1) - 0.5) * step - shift)
        over = np.cos(np.pi * (y / pitch + phase))
        band = 1 - smoothstep(0.0045, 0.0070, d)
        height = np.where(
            band > 0.5, 0.006 + 0.004 * over + 0.003 * np.sqrt(np.maximum(1 - (d / 0.007) ** 2, 0)), height
        )
        color = blend(color, CORD * (0.62 + 0.16 * over)[..., None], band)
        alpha = np.maximum(alpha, band)
    return height + 0 * near, color, np.full(x.shape, 0.80), alpha


def foot(x, y, long, wide, seed, full=False):
    """A bare foot that sank and came out again, toes to the right. The mud has slumped back since.

    A `full` one holds a little creek. It lies in the heel and the ball, and never reaches the rim.
    """
    metres_x, metres_y = x.max() + x.min(), y.max() + y.min()
    u, w = (x - metres_x / 2) / long, (y - metres_y / 2) / wide
    u, w = (q + 0.035 * fbm2(x, y, 11, 11, seed + k, 3, px=99) for k, q in enumerate((u, w)))

    def sunk(cu, cw, ru, rw):
        return np.exp(-(((u - cu) / ru) ** 2) - ((w - cw) / rw) ** 2)

    deep = (
        0.95 * sunk(-0.32, 0.03, 0.155, 0.32)
        + 0.80 * sunk(0.18, -0.03, 0.175, 0.42)
        + 0.50 * sunk(-0.06, 0.14, 0.2, 0.22)
    )
    # Five toes went in. Two can still be told apart.
    deep += 0.55 * sunk(0.40, -0.27, 0.075, 0.13) + 0.30 * sunk(0.40, 0.03, 0.09, 0.22)
    deep = np.clip(deep + 0.07 * fbm2(x, y, 40, 40, seed + 5, 2, px=99), 0, 1.15)
    rim = np.exp(-(((deep - 0.20) / 0.13) ** 2))
    color = blend(MUD * 1.04, MUD * 0.50, smoothstep(0.15, 0.95, deep))
    height = -0.017 * deep + 0.0022 * rim
    rough = 0.82 - 0.16 * smoothstep(0.3, 0.9, deep)
    if full:
        level = 0.66 + 0.10 * fbm2(x, y, 9, 9, seed + 9, 2, px=99)
        water = smoothstep(level, level + 0.05, deep)
        height = np.where(water > 0.5, -0.017 * 0.70, height)
        color = blend(color, blend(MUD * 0.6, CREEK * 0.42, 0.5), 0.9 * water)
        rough = rough * (1 - water) + 0.10 * water
    return height, color, rough, smoothstep(0.03, 0.16, deep)


def burrow(x, y):
    """A crab's hole, and what it dug out: a fan of small wet balls on one side, darker than the bank."""
    wide, tall = x.max() + x.min(), y.max() + y.min()
    cx, cy = 0.30 * wide, 0.50 * tall
    away = np.hypot((x - cx) * 1.0, (y - cy) * 1.12) * (1 + 0.10 * noise2(x, y, 30, 30, 640, px=99))
    hole = 1 - smoothstep(0.021, 0.031, away)
    height, alpha = -0.030 * hole, np.maximum(hole, 1 - smoothstep(0.034, 0.044, away))
    color = blend(MUD * 0.85, MUD * 0.06, hole)
    rng = np.random.default_rng(641)
    for _ in range(150):
        turn, far = rng.normal(0, 0.62), 0.040 + 0.175 * rng.random() ** 1.5
        px, py = cx + far * math.cos(turn), cy + 0.62 * far * math.sin(turn)
        r = rng.uniform(0.006, 0.013) * (1.25 - 2.4 * far)
        ball = 1 - ((x - px) ** 2 + (y - py) ** 2) / r**2
        on = ball > 0
        lift = np.sqrt(np.maximum(ball, 0)) * r + 0.014 * max(0, 1 - far / 0.2)
        higher = on & (lift > height)
        color[higher] = MUD * rng.uniform(0.62, 1.0)
        height = np.where(higher, lift, height)
        alpha = np.maximum(alpha, on)
    return height, color, np.full(x.shape, 0.86) - 0.0 * hole, alpha


def chips(x, y, seed=600):
    """Adze chips and curled shavings, heaped: bright inside, dark on the bark side."""
    rng = np.random.default_rng(seed)
    height, color = np.zeros(x.shape) - 0.01, np.tile(FRESH * 0.4, (*x.shape, 1))
    alpha = np.zeros(x.shape)
    wide, tall = x.max() + x.min(), y.max() + y.min()
    for n in range(230):
        cx, cy = rng.uniform(0.02, wide - 0.02), rng.uniform(0.02, tall - 0.02)
        # They thin out towards the edge of the patch.
        away = np.hypot((cx - wide / 2) / (wide / 2), (cy - tall / 2) / (tall / 2))
        if away > 0.62 + 0.36 * rng.random():
            continue
        turn, long, half = rng.uniform(0, np.pi), rng.uniform(0.020, 0.062), rng.uniform(0.007, 0.017)
        dx, dy = x - cx, y - cy
        p, q = dx * np.cos(turn) + dy * np.sin(turn), dy * np.cos(turn) - dx * np.sin(turn)
        q = q - rng.uniform(-5, 5) * p * p
        width = half * (1 - 0.55 * (p / long) ** 2)
        inside = (np.abs(p) < long * (0.94 + 0.06 * np.sin(q * 900))) & (np.abs(q) < width)
        if not inside.any():
            continue
        shade = 0.72 + 0.30 * (q / half) + 0.10 * np.sin(q * 2100 + n)
        hue = (TIMBER * 1.2 if rng.random() < 0.14 else blend(FRESH, srgb("d9b27c"), rng.random())) * rng.uniform(
            0.8, 1.08
        )
        color[inside] = (np.clip(shade, 0.4, 1.15)[..., None] * hue)[inside]
        height[inside] = (n * 0.00004 + 0.004 * q / half + 0.003 * (p / long) ** 2)[inside]
        alpha[inside] = 1
    return height, np.clip(color, 0, 1), np.full(x.shape, 0.82), alpha


def fresh(x, y):
    """Wood cut today: pale, with the adze's scoops still crisp."""
    metres = STRIPS["fresh"].metres
    long = (STRIPS["fresh"].right - STRIPS["fresh"].left) / SIZE * PERIOD
    grain = fbm2(x, y, 1.5, 70, 620, 4, px=99)
    scoop, own = dabs(x, y, 621, 4, 0.12, metres)
    color = blend(FRESH, srgb("d3a871"), np.clip(0.4 + 0.5 * grain + 0.6 * (own - 0.5), 0, 1))
    color = blend(color, FRESH * 0.62, np.clip(-0.8 * grain - 0.1, 0, 0.6))
    return 1.1 * scoop + 0.0006 * grain + 0 * long, color, 0.72 + 0.06 * grain


def make_sheet(size):
    texel = size / PERIOD
    sheet = {key: np.zeros((size, size, 3), np.float32) for key in ("color", "normal", "orm")}
    sheet["alpha"] = np.ones((size, size, 1), np.float32)
    for name, make, look in (
        ("hull", hull, {"wrap_y": True}),
        ("mud", mud, {"wrap_y": True}),
        ("carved", carved, {"wrap_y": True, "cavity": 0.6}),
        ("net", net, {"wrap_y": True}),
        ("trap", trap, {"wrap_y": True, "cavity": 0.7}),
        ("foot", lambda x, y, _: foot(x, y, 0.33, 0.135, 590), {}),
        ("small_foot", lambda x, y, _: foot(x, y, 0.25, 0.112, 591), {}),
        ("full_foot", lambda x, y, _: foot(x, y, 0.33, 0.135, 590, True), {}),
        ("full_small_foot", lambda x, y, _: foot(x, y, 0.25, 0.112, 591, True), {}),
        ("burrow", lambda x, y, _: burrow(x, y), {}),
        ("chips", lambda x, y, _: chips(x, y), {}),
        ("fresh", lambda x, y, _: fresh(x, y), {}),
    ):
        strip = STRIPS[name]
        wide = (strip.right - strip.left) / SIZE * PERIOD
        values = make(*axes(wide, strip.metres, texel), texel)
        maps = finish(*values[:3], texel, **look)
        rows = slice(strip.bottom * size // SIZE, strip.top * size // SIZE)
        columns = slice(strip.left * size // SIZE, strip.right * size // SIZE)
        for key, value in maps.items():
            sheet[key][rows, columns] = value
        if len(values) > 3:
            # The colour goes on past the cut, or distant threads would go dark.
            leaf, block = values[3][..., None], sheet["color"][rows, columns]
            mean = block[values[3] > 0.9].mean(0)
            sheet["color"][rows, columns] = block * leaf + mean * (1 - leaf)
            sheet["alpha"][rows, columns] = leaf
            sheet["orm"][rows, columns, 0] = np.maximum(sheet["orm"][rows, columns, 0], 0.7)
    return sheet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=SIZE)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    start = time.perf_counter()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    save_sheet("craft", make_sheet(options.size), out)
    print(json.dumps({"craft": round(time.perf_counter() - start, 1)}))


if __name__ == "__main__":
    main()
