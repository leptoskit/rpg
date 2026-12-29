"""Mum's wall: eight metres of clay, painted in rows, half finished.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/painted_wall.py -- OUT_DIR [--size 2048]

Writes a texture set for each state: `half`, with a patch of wet clay, and
`handprints`, with two hands pressed into it. The wall under the paint is the
shared plaster, so the panel meets its neighbours without a join.

**The marks are invented for this game.** They are pictures one woman made up,
not writing, and not nsibidi, uli or any other real system. Have a reader from
the region confirm that before they are final. She started by the door, at the
right, and what they say is:

- top row: a house with something standing on its roof; the eight days of a
  week, and the last is market day; yam mounds; two people in a canoe; the
  night a boy was born
- middle: a creek that she changed into a road. It stops where the paint stops
- bottom: four dabs, two large and two small, which are also carved on the
  door; what swims in the creek; a leaf that shuts when touched; and a pot
"""

import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kit import smoothstep, srgb
from surfaces import (
    PERIOD,
    SIZE,
    WALL_DARK,
    WALL_LIGHT,
    axes,
    blend,
    curve_points,
    fbm2,
    finish,
    line_field,
    noise2,
    plaster,
    save_sheet,
)
from village import DETAIL, FLOOR, WALL_TOP, Part, wall_inset, wall_v

WHITE = srgb("e2d6bd")
CHARCOAL = srgb("332d2a")
WET_CLAY = srgb("7f4a34")  # browner than wet laterite: nothing on this wall is deep red
WIDE, TALL = 8.0, 2.0
PAD = 4  # texels at each edge of the texture that repeat the edge


def panel(level):
    """The painted part of the west wall: the only mesh with a texture of its own."""
    rows = np.array([z for z in DETAIL[level]["rows"] if z <= TALL])
    if rows[-1] < TALL:
        rows = np.append(rows, TALL)
    part = Part()
    scale = SIZE - 2 * PAD
    for half in (0, 1):
        x = np.linspace(half * 4.0, half * 4.0 + 4.0, (5, 3, 2, 2)[level])
        points = np.zeros((len(rows), len(x), 3))
        points[..., 0] = x
        points[..., 1] = wall_inset(rows)[:, None]
        points[..., 2] = FLOOR + rows[:, None]
        u = (PAD + (x - half * 4.0) / 4.0 * scale) / SIZE
        v = 0.5 * half + (PAD + rows / 4.0 * scale) / SIZE
        part.grid(
            points, u, np.minimum(v, 0.5 * half + 0.5 - 2 / SIZE), "wall", smooth="wall", fixed=True, material="painted"
        )
    return part


def collar(level):
    """Shared plaster from the top of the painting up into the thatch."""
    part = Part()
    for half in (0, 1):
        x = np.linspace(half * 4.0, half * 4.0 + 4.0, (5, 3, 2, 2)[level])
        collar = np.zeros((2, len(x), 3))
        collar[..., 0] = x
        z = np.array([TALL, DETAIL[level]["rows"][-1]])
        collar[..., 1], collar[..., 2] = wall_inset(z)[:, None], FLOOR + z[:, None]
        # Outside the wall's run, whose texture starts again at each end of the painting.
        part.grid(collar, x / PERIOD, wall_v(z), "wall", smooth="wall", fixed=True)
    return part


def reach(y):
    """Fits the rows between the burnished foot and the shadow of the eave."""
    return 0.535 + (y - 0.565) * 0.885


# --- The brush -----------------------------------------------------------


class Painting:
    """Colour, height and roughness for the whole wall, in metres."""

    def __init__(self, texel):
        self.texel = texel
        x, y = axes(PERIOD, WALL_TOP, texel)
        rows = round(TALL * texel)
        height, color, rough = (np.concatenate([m[:rows]] * 2, axis=1) for m in plaster(x, y, texel))
        self.height, self.color, self.rough = height, color, rough
        self.x, self.y = axes(WIDE, TALL, texel)
        self.seed = 400

    def window(self, points, margin):
        t = self.texel
        low, high = points.min(0) - margin, points.max(0) + margin
        i0, i1 = max(0, int(low[0] * t)), min(self.x.shape[1], int(high[0] * t) + 1)
        j0, j1 = max(0, int(low[1] * t)), min(self.x.shape[0], int(high[1] * t) + 1)
        return np.s_[j0:j1, i0:i1]

    def coat(self, cut, mask, paint, thick=0.0009, streak=0.0):
        """Lays paint through a mask. It is matt, and it has a body."""
        rough_wall = smoothstep(-0.75, -0.35, fbm2(self.x[cut], self.y[cut], 9, 9, 391, 3, px=WIDE))
        mask = mask * (0.80 + 0.20 * rough_wall)
        tone = 1 + 0.07 * streak
        self.color[cut] = blend(self.color[cut], np.clip(paint * np.asarray(tone)[..., None], 0, 1), mask * 0.96)
        self.height[cut] += (thick + 0.0003 * streak) * mask
        self.rough[cut] = self.rough[cut] * (1 - mask) + 0.88 * mask

    def stroke(self, points, width, paint, press=(0.10, 0.25), dry=0.35):
        """One pull of the brush. It lands, swells, and runs dry."""
        self.seed += 7
        line = curve_points([(x, reach(y)) for x, y in points], 48)
        cut = self.window(line, width)
        x, y = self.x[cut], self.y[cut]
        if x.size == 0:
            return
        distance, side, t = line_field(x, y, line)
        size = np.linalg.norm(np.diff(line, axis=0), axis=1).sum()
        swell = np.minimum(1, (t + 0.02) / press[0]) ** 0.4 * np.minimum(1, (1 - t + 0.02) / press[1]) ** 0.55
        half = width / 2 * swell * (1 + 0.10 * noise2(t * size, side * 0, 9, 1, self.seed, px=99))
        a = distance / np.maximum(half, 1e-4)
        hairs = noise2(side + 5, t * size, 170, 5, self.seed + 1, px=99)
        ragged = (0.0016 * noise2(x, y, 45, 45, self.seed + 2, px=99) + 0.0014 * hairs) / np.maximum(half, 0.006)
        body = 1 - smoothstep(0.84, 1.02, a + ragged)
        thirst = dry * smoothstep(0.45, 1.0, t)
        gaps = smoothstep(1.05 - 1.25 * thirst, 1.30 - 1.25 * thirst, 0.5 + 0.7 * hairs + 0.15 * a)
        self.coat(cut, body * (1 - gaps), paint, streak=hairs)

    def dot(self, x, y, r, paint):
        """A fingertip."""
        self.stroke([(x - r * 0.25, y - r * 0.1), (x + r * 0.25, y + r * 0.12)], r * 1.9, paint, (0.01, 0.01), 0.1)

    def field(self, x0, x1, y0, y1, paint, lean=0.0):
        """A block of ground colour, brushed on sideways, its edges by eye."""
        self.seed += 11
        y0, y1 = reach(y0), reach(y1)
        points = np.array([(x0, y0), (x1, y1)])
        cut = self.window(points, 0.06)
        x, y = self.x[cut], self.y[cut]
        wander = 0.018 * fbm2(x, y, 2.5, 2.5, self.seed, 2, px=99) + 0.0015 * noise2(x, y, 45, 45, self.seed + 1, px=99)
        cx, cy = (x0 + x1) / 2 + lean * (y - (y0 + y1) / 2), (y0 + y1) / 2
        hairs = noise2(x, y, 3, 75, self.seed + 2, px=99)
        # The brush goes sideways, so only the ends show its hairs.
        dx = np.abs(x - cx) - (x1 - x0) / 2 + 0.03 + 0.016 * fbm2(x * 0, y, 1, 28, self.seed + 4, 4, px=99, gain=0.7)
        dy = np.abs(y - cy) - (y1 - y0) / 2 + 0.03
        inside = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - 0.03
        mask = 1 - smoothstep(-0.003, 0.003, inside + wander)
        thin = smoothstep(0.55, 0.85, fbm2(x, y, 2, 14, self.seed + 3, 3, px=99) + 0.35 * hairs)
        self.coat(cut, mask * (1 - 0.55 * thin), paint, thick=0.0006, streak=0.8 * hairs)


# --- The marks -----------------------------------------------------------

# Three rows of different height, as the courses under them are.
LOW, MIDDLE, HIGH = (0.565, 0.985), (1.015, 1.485), (1.515, 1.975)
QUICK = (0.06, 0.12)


def house_with_a_visitor(p):
    """Two heavy arches, one inside the other. Something small stands on top."""
    p.stroke([(7.90, 1.55), (7.83, 1.74), (7.56, 1.845), (7.27, 1.75), (7.19, 1.55)], 0.115, WHITE, (0.04, 0.14), 0.3)
    p.stroke([(7.72, 1.545), (7.67, 1.65), (7.555, 1.695), (7.43, 1.65), (7.39, 1.545)], 0.060, WHITE, (0.05, 0.2), 0.5)
    # She says it is a goat.
    p.stroke([(7.55, 1.928), (7.475, 1.940), (7.415, 1.926)], 0.042, WHITE, (0.05, 0.05), 0.1)
    p.stroke([(7.42, 1.935), (7.385, 1.972)], 0.020, WHITE, QUICK, 0.1)


def week(p):
    """Eight days. The last one is market day."""
    p.field(6.27, 7.10, *HIGH, WHITE, 0.03)
    for k, tall in enumerate((0.215, 0.24, 0.20, 0.225, 0.25, 0.21, 0.235, 0.385)):
        x = 7.035 - 0.092 * k - 0.003 * k * (k % 3)
        lean = 0.012 * np.sin(k * 2.3)
        p.stroke(
            [(x, 1.565 + tall), (x + 0.012 + lean, 1.565 + tall / 2), (x, 1.565)],
            0.050 if k < 7 else 0.078,
            CHARCOAL,
            (0.10, 0.22),
            0.25,
        )


def yam_mounds(p):
    """Three humps of earth, and what climbs out of each."""
    for x, r, top in ((6.03, 0.185, 1.800), (5.73, 0.150, 1.725), (5.51, 0.105, 1.680)):
        for k in np.linspace(0, 1, 5):
            y = 1.552 + (top - 1.552) * k
            reach = r * np.sqrt(max(0.03, 1 - k**2.2))
            p.stroke([(x + reach, y), (x, y + 0.010), (x - reach, y - 0.004)], 0.092, WHITE, (0.03, 0.05), 0.08)
        tip = min(1.950, top + 0.20)
        p.stroke(
            [(x + 0.05, 1.580), (x - 0.010, (top + 1.58) / 2), (x + 0.022, top + 0.03), (x - 0.030, tip)],
            0.044,
            CHARCOAL,
            (0.10, 0.35),
            0.35,
        )


def two_in_a_canoe(p):
    """One long pull, two short ones standing in it, and the pole that moves them."""
    p.field(4.47, 5.34, *HIGH, WHITE, -0.05)
    p.stroke(
        [(5.29, 1.690), (5.12, 1.610), (4.90, 1.590), (4.68, 1.640), (4.53, 1.790)], 0.105, CHARCOAL, (0.20, 0.16), 0.30
    )
    p.stroke([(5.075, 1.855), (5.055, 1.75), (5.06, 1.62)], 0.070, CHARCOAL, (0.10, 0.05), 0.1)
    p.stroke([(4.955, 1.790), (4.935, 1.71), (4.94, 1.61)], 0.058, CHARCOAL, (0.10, 0.05), 0.1)
    p.stroke([(5.225, 1.935), (4.985, 1.750), (4.715, 1.530)], 0.028, CHARCOAL, (0.05, 0.15), 0.35)


def night(p):
    """The dark, with one pale thing in it. He was born at night."""
    p.field(3.74, 4.42, *HIGH, CHARCOAL, 0.04)
    for k in (-0.105, -0.045, 0.015, 0.075, 0.115):
        reach = 0.152 * np.sqrt(1 - (k / 0.150) ** 2)
        p.stroke(
            [(4.14 + reach, 1.735 + k), (4.14, 1.728 + k), (4.14 - reach, 1.735 + k)], 0.075, WHITE, (0.05, 0.08), 0.15
        )
    p.stroke([(4.22, 1.865), (4.265, 1.755), (4.22, 1.645)], 0.085, CHARCOAL, (0.15, 0.15), 0.1)
    for x, y, r in ((3.90, 1.900, 0.024), (3.82, 1.775, 0.016), (3.86, 1.630, 0.020)):
        p.dot(x, y, r, WHITE)


ROAD = [(7.99, 1.150), (7.66, 1.315), (7.24, 1.360), (6.80, 1.205), (6.36, 1.130), (5.93, 1.265), (5.50, 1.370)]
ROAD += [(5.02, 1.240), (4.58, 1.150), (4.16, 1.290), (3.80, 1.345), (3.52, 1.235)]


def creek_that_became_a_road(p):
    p.field(4.30, 7.97, *MIDDLE, CHARCOAL)
    # The creek came first. Its water still runs beside the door end.
    for k, stop, wide in ((-0.150, 6, 0.030), (-0.105, 5, 0.022), (0.130, 5, 0.030), (0.172, 4, 0.022)):
        line = [(x, np.clip(y + k + 0.010 * np.sin(x * 9), 1.04, 1.465)) for x, y in ROAD[:stop]]
        p.stroke(line, wide, WHITE, (0.01, 0.4), 0.75)
    p.stroke(ROAD, 0.165, WHITE, (0.01, 0.04), 0.42)
    # Somebody walks it: left, right, and a little smaller each time.
    line = curve_points(ROAD, 220)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    for k, s in enumerate(np.arange(0.14, walked[-1] - 0.35, 0.172)):
        x, y = (np.interp(s, walked, line[:, i]) for i in (0, 1))
        x2, y2 = (np.interp(s + 0.05, walked, line[:, i]) for i in (0, 1))
        way = np.array([x2 - x, y2 - y]) / np.hypot(x2 - x, y2 - y)
        off = np.array([-way[1], way[0]]) * (0.036 if k % 2 else -0.036)
        size = 0.074 - 0.0013 * k
        a = np.array([x, y]) + off
        p.stroke([a, a + way * size / 2, a + way * size], 0.036, CHARCOAL, (0.05, 0.12), 0.1)
    # Stones, where you may cross.
    for x, y in (
        (6.68, 1.420),
        (6.55, 1.385),
        (6.43, 1.425),
        (6.30, 1.390),
        (5.30, 1.085),
        (5.18, 1.110),
        (5.45, 1.115),
    ):
        p.dot(x, y, 0.024, WHITE)
    for k in range(4):
        p.stroke([(4.93 - 0.078 * k, 1.455), (4.905 - 0.078 * k, 1.335 - 0.012 * k)], 0.036, WHITE, QUICK, 0.25)


def four_of_us(p):
    p.field(7.36, 7.96, *LOW, WHITE, 0.04)
    for x, tall, wide in ((7.855, 0.315, 0.098), (7.715, 0.295, 0.092), (7.585, 0.190, 0.072), (7.475, 0.115, 0.054)):
        p.stroke(
            [(x, 0.615 + tall), (x - 0.010, 0.615 + tall * 0.5), (x + 0.004, 0.615)], wide, CHARCOAL, (0.12, 0.16), 0.2
        )


def what_swims(p):
    """All one way, but for one."""
    for x, y, size, way in (
        (7.08, 0.880, 1.05, 1),
        (6.76, 0.905, 0.85, 1),
        (6.92, 0.755, 1.10, 1),
        (6.60, 0.770, 0.95, 1),
        (7.10, 0.640, 0.80, 1),
        (6.74, 0.632, 0.95, -1),
    ):
        nose, tail = x + 0.115 * size * way, x - 0.115 * size * way
        p.stroke([(nose, y - 0.004), (x, y + 0.012), (tail, y - 0.006)], 0.086 * size, WHITE, (0.48, 0.46), 0.25)
        p.stroke([(tail + 0.018 * way, y), (tail - 0.040 * way, y + 0.026)], 0.026, WHITE, QUICK, 0.3)
    for k in range(3):
        p.stroke(
            [(6.41 - 0.055 * k, 0.94), (6.425 - 0.055 * k, 0.78), (6.40 - 0.055 * k, 0.61)],
            0.028,
            CHARCOAL,
            (0.05, 0.3),
            0.5,
        )


def shy_leaf(p):
    """It shuts when it is touched. The far end has been touched."""
    p.field(5.02, 6.22, *LOW, CHARCOAL, -0.04)
    path = [(6.16, 0.640), (5.88, 0.745), (5.55, 0.790), (5.12, 0.765)]
    rib = curve_points(path, 60)
    p.stroke(path, 0.034, WHITE, (0.03, 0.2), 0.2)
    for t in np.linspace(0.10, 0.93, 8):
        x, y = rib[int(t * (len(rib) - 1))]
        size = 0.185 * np.sin(np.pi * (0.20 + 0.68 * t)) ** 0.6
        shut = smoothstep(0.50, 0.95, t)
        for way in (1, -1):
            end = (x - size * (0.25 + 0.75 * shut), y + way * size * (1 - 0.62 * shut))
            bend = ((x + end[0]) / 2 + 0.012, (y + end[1]) / 2 + 0.006 * way)
            p.stroke([(x, y + 0.012 * way), bend, end], 0.058, WHITE, (0.30, 0.34), 0.15)


def pot_with_ears(p):
    """A pot. It has a neck, a lip, and two handles that stand out like ears."""
    p.field(4.06, 4.97, *LOW, WHITE, 0.02)
    x, y = 4.52, 0.745
    for k in (-0.115, -0.060, 0.0, 0.060, 0.105):
        reach = 0.178 * np.sqrt(1 - (k / 0.158) ** 2)
        p.stroke([(x + reach, y + k), (x, y + k - 0.008), (x - reach, y + k)], 0.085, CHARCOAL, (0.05, 0.06), 0.10)
    for way in (1, -1):
        loop = [(0.165, 0.075), (0.262, 0.120), (0.292, 0.035), (0.175, -0.030)]
        p.stroke([(x + a * way, y + b) for a, b in loop], 0.044, CHARCOAL, (0.05, 0.08), 0.12)
    p.stroke([(x + 0.075, y + 0.150), (x, y + 0.158), (x - 0.078, y + 0.148)], 0.060, CHARCOAL, (0.05, 0.05), 0.1)
    p.stroke([(x + 0.150, y + 0.208), (x, y + 0.190), (x - 0.155, y + 0.212)], 0.040, CHARCOAL, (0.08, 0.12), 0.15)
    # Finger dots in three short rows, because one curved row reads as a grin.
    for row, count in enumerate((4, 5, 4)):
        for k in range(count):
            p.dot(x + 0.048 * (k - (count - 1) / 2), y + 0.052 - 0.050 * row, 0.0125 + 0.002 * ((k + row) % 2), WHITE)


def rules(p):
    """Lines along the joins, drawn from the shoulder."""
    p.stroke([(7.97, 1.500), (6.6, 1.507), (5.2, 1.496), (3.72, 1.503)], 0.026, WHITE, (0.005, 0.04), 0.5)
    p.stroke([(7.97, 1.000), (6.6, 1.004), (5.3, 0.995), (4.02, 1.001)], 0.026, WHITE, (0.005, 0.04), 0.5)
    p.stroke([(7.97, 0.540), (6.5, 0.548), (5.1, 0.539), (4.00, 0.546)], 0.028, CHARCOAL, (0.005, 0.05), 0.6)


def not_yet(p):
    """What she has only drawn with a burnt stick, and where she tried her brush."""

    def burnt(points, width=0.011):
        p.stroke(points, width, CHARCOAL * 1.25, (0.04, 0.35), 0.75)

    burnt([(3.72, 1.503), (3.0, 1.508), (2.25, 1.500)])
    burnt([(3.98, 1.001), (3.45, 1.004), (3.38, 1.002)])
    burnt([(2.72, 1.000), (2.42, 0.998)])
    # The next block, and in it five long strokes that spread from one place:
    # the great tree's roots, perhaps.
    burnt([(3.70, 1.965), (3.20, 1.972), (2.78, 1.960)])
    burnt([(2.80, 1.968), (2.795, 1.74), (2.81, 1.520)])
    for x in (3.62, 3.46, 3.27, 3.07, 2.90):
        burnt([(3.27 + (x - 3.27) * 0.12, 1.925), (3.27 + (x - 3.27) * 0.45, 1.74), (x, 1.535)])
    # The road, where it might go. Two ideas.
    burnt([(3.44, 1.225), (3.20, 1.130), (2.92, 1.150), (2.60, 1.270), (2.34, 1.290)])
    burnt([(3.45, 1.255), (3.18, 1.330), (2.90, 1.420), (2.66, 1.450)])
    for x, y, w in ((1.60, 1.40, 0.070), (1.47, 1.385, 0.050)):
        p.stroke([(x, y), (x - 0.02, y - 0.13)], w, WHITE, (0.1, 0.5), 0.9)
    p.stroke([(1.35, 1.41), (1.33, 1.32)], 0.040, CHARCOAL, (0.1, 0.5), 0.9)
    # Runs, where the brush was too full.
    for x, y, drop in ((7.87, 1.545, 0.09), (5.74, 1.545, 0.07), (3.60, 1.205, 0.12), (4.30, 0.600, 0.10)):
        p.stroke([(x, y), (x + 0.002, y - drop)], 0.011, WHITE, (0.1, 0.1), 0.1)


# --- The wet clay --------------------------------------------------------

PATCH = (3.04, 0.83)


def capsule(x, y, a, b, r):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = np.clip(((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(x - a[0] - t * dx, y - a[1] - t * dy) - r


def hand(x, y, at, length, angle, mirror):
    """Signed distance to a flat hand, fingers up; `length` is wrist to fingertip."""
    c, s = np.cos(angle), np.sin(angle)
    u = ((x - at[0]) * c + (y - at[1]) * s) / length * mirror
    w = (-(x - at[0]) * s + (y - at[1]) * c) / length
    palm = np.hypot(np.maximum(np.abs(u) - 0.14, 0), np.maximum(np.abs(w - 0.02) - 0.13, 0)) - 0.09
    d = palm
    for a, b, r in (
        ((-0.180, 0.18), (-0.255, 0.44), 0.044),
        ((-0.065, 0.22), (-0.088, 0.545), 0.050),
        ((0.055, 0.22), (0.068, 0.565), 0.051),
        ((0.165, 0.18), (0.212, 0.495), 0.047),
        ((0.170, -0.06), (0.390, 0.150), 0.056),
    ):
        finger = capsule(u, w, a, b, r)
        k = 0.05  # webs between the fingers
        blend_by = np.clip(0.5 + 0.5 * (d - finger) / k, 0, 1)
        d = d * (1 - blend_by) + finger * blend_by - k * blend_by * (1 - blend_by)
    return d * length


def wet_patch(p, prints):
    """Fresh clay at a child's shoulder height, wiped on with the flat of a hand.

    It is a pile of short strokes. Each is four fingers wide, thins as it
    goes, and stops where that finger stopped, so its edge says who made it.
    """
    cut = p.window(np.array([PATCH]), 0.55)
    x, y = p.x[cut], p.y[cut]
    rng = np.random.default_rng(600)
    mask, height, tone, thin = (np.zeros(x.shape) for _ in range(4))
    rows = [
        (0.0, 0.0, 0.30),
        (0.05, 0.150, 0.17),
        (-0.04, -0.150, 0.18),
        (-0.05, 0.080, 0.27),
        (0.06, -0.075, 0.27),
        (0.02, 0.020, 0.24),
    ]
    for ax, ay, reach in rows:
        angle, bow, way = rng.uniform(-0.16, 0.16), rng.uniform(-0.5, 0.5), rng.choice([-1, 1])
        c, s = np.cos(angle), np.sin(angle)
        u = ((x - PATCH[0] - ax) * c + (y - PATCH[1] - ay) * s) * way
        w = -(x - PATCH[0] - ax) * s + (y - PATCH[1] - ay) * c + bow * (u**2 - reach**2 / 3)
        shade = rng.uniform(-0.25, 0.25)
        for finger in range(4):
            start = -reach * rng.uniform(0.72, 1.02)
            stop = reach * (0.84, 1.08, 1.0, 0.72)[finger] * rng.uniform(0.94, 1.08)
            across = w - (finger - 1.5) * 0.0255 + 0.003 * noise2(u, w * 0, 7, 1, 610 + finger, px=99)
            beyond = np.maximum(np.maximum(start - u, u - stop), 0)
            d = np.hypot(across, beyond) + 0.0012 * noise2(x, y, 60, 60, 620, px=99)
            t = np.clip((u - start) / (stop - start), 0, 1)
            wide = 0.0148 - 0.0040 * smoothstep(0.6, 1.0, t)
            laid = 1 - smoothstep(wide - 0.003, wide, d)
            # It drags at the end, and the wall shows through.
            drag = noise2(across + 3, u, 210, 7, 630 + finger, px=99)
            laid = laid * (1 - 0.9 * smoothstep(0.70, 1.05, t + 0.16 * drag))
            groove = 0.0046 * (1 - 0.6 * t) - 0.0016 * (across / 0.0148) ** 2 + 0.0004 * drag
            height = height * (1 - laid) + groove * laid
            tone = tone * (1 - laid) + (shade + 0.12 * drag) * laid
            thin = thin * (1 - laid) + smoothstep(0.55, 1.0, t) * laid
            mask = np.maximum(mask, laid)
    color = blend(WET_CLAY, WET_CLAY * 1.32, np.clip(0.42 + tone + 0.35 * fbm2(x, y, 4, 4, 603, 3, px=99), 0, 1))
    color = blend(color, WALL_DARK * 1.05, 0.55 * thin)  # the thin ends are already drying
    rough = 0.34 + 0.07 * noise2(x, y, 14, 14, 604, px=99) + 0.35 * thin
    if prints:
        for at, length, angle, mirror in (((2.965, 0.815), 0.158, 0.14, 1), ((3.165, 0.775), 0.094, -0.20, -1)):
            d = hand(x, y, at, length, angle, mirror) + 0.0016 * noise2(x, y, 90, 90, 640, px=99)
            # Fingertips and the heel of the hand go in; the hollow of the palm barely touches.
            hollow = np.exp(-(((x - at[0]) ** 2 + (y - at[1] - 0.02 * length) ** 2) / (0.13 * length) ** 2))
            deep = smoothstep(0.005, -0.008, d) * (1 - 0.45 * hollow)
            # Clay squeezed out, mostly below and to one side, as the hand slid off.
            squeezed = np.clip(0.45 - 2.6 * (y - at[1]) / length + 0.4 * noise2(x, y, 45, 45, 641, px=99), 0.05, 1)
            rim = np.exp(-(((d - 0.006) / 0.006) ** 2)) * squeezed
            height = height * (1 - deep) - 0.0030 * deep + 0.0014 * rim
            color = blend(color, WET_CLAY * 0.36, 0.92 * deep)
            color = blend(color, WET_CLAY * 1.25, 0.30 * rim)
            rough = rough + 0.10 * deep
    # A damp halo where water has crept into the dry wall.
    out = np.hypot((x - PATCH[0]) / 0.33, (y - PATCH[1]) / 0.24)
    halo = (1 - smoothstep(0.75, 1.35, out + 0.2 * fbm2(x, y, 4, 4, 608, 2, px=99))) * (1 - mask)
    p.color[cut] = blend(p.color[cut], p.color[cut] * 0.76, 0.7 * halo)
    p.color[cut] = blend(p.color[cut], color, mask)
    p.rough[cut] = p.rough[cut] * (1 - mask) + rough * mask
    p.height[cut] = p.height[cut] * (1 - 0.8 * mask) + height * mask


def paint_wall(texel):
    p = Painting(texel)
    # She rubbed it smooth first, and went on past where she has painted.
    fresh = smoothstep(0.9, 1.7, p.x + 0.25 * fbm2(p.x, p.y, 1, 2, 380, 3, px=WIDE)) * smoothstep(0.52, 0.60, p.y)
    p.height *= 1 - 0.55 * fresh
    p.color = blend(
        p.color,
        blend(WALL_LIGHT, WALL_DARK, np.clip(0.22 + 0.25 * fbm2(p.x, p.y, 1, 3, 381, 4, px=WIDE), 0, 1)),
        0.40 * fresh,
    )
    for mark in (
        creek_that_became_a_road,
        house_with_a_visitor,
        week,
        yam_mounds,
        two_in_a_canoe,
        night,
        four_of_us,
        what_swims,
        shy_leaf,
        pot_with_ears,
        rules,
        not_yet,
    ):
        mark(p)
    return p


def pack(p, size):
    """Stacks the left and right four metres and repeats their edges."""
    maps = finish(p.height, p.color, p.rough, p.texel, cavity=0.3)
    half, tall = p.x.shape[1] // 2, size // 2 - 2 * PAD * size // SIZE
    pad = PAD * size // SIZE
    out = {}
    for key, value in maps.items():
        rows = [
            np.pad(value[:tall, side], ((pad, pad), (pad, pad), (0, 0)), mode="edge")
            for side in (np.s_[:half], np.s_[half:])
        ]
        out[key] = np.concatenate(rows)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=SIZE)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    start = time.perf_counter()
    painted = paint_wall((options.size - 2 * PAD * options.size // SIZE) / 4.0)
    before = {key: getattr(painted, key).copy() for key in ("height", "color", "rough")}
    for state, prints in (("half", False), ("handprints", True)):
        for key, value in before.items():
            setattr(painted, key, value.copy())
        wet_patch(painted, prints)
        save_sheet(f"painted_{state}", pack(painted, options.size), out)
    print(json.dumps({"painted_wall": round(time.perf_counter() - start, 1)}))


if __name__ == "__main__":
    main()
