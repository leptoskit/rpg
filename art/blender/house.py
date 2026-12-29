"""A round earthen house with a bundled thatch roof.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/house.py -- OUT_DIR [--size 2048] [--samples 64] [--reuse] [--blend]

Writes house.glb (LOD0), house_lod1.glb, the three textures and house.json.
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
from kit import Patch, cracks, fbm, mix, noise, smoothstep, srgb
from shapes import curve, stack

# --- Look ----------------------------------------------------------------

EARTH = srgb("bd8052")
EARTH_LIGHT = srgb("d9a577")
EARTH_DARK = srgb("8a5535")
CLAY_RED = srgb("8f3d26")
KAOLIN = srgb("efe3cb")
SOOT = srgb("33241f")
STRAW = [srgb(c) for c in ("e0b273", "cb985c", "efd3a0", "ab7d4e", "c29d74")]
WOOD = srgb("7a5538")
WOOD_DARK = srgb("4a3022")

WALL_HEIGHT = 2.75
FRONT = -math.pi / 2

# Radius and height along the roof, from the drooping eave to the tip.
ROOF = np.array(
    [
        (2.80, 2.12),
        (2.45, 2.31),
        (2.08, 2.60),
        (1.70, 3.00),
        (1.34, 3.52),
        (1.00, 4.10),
        (0.68, 4.68),
        (0.38, 5.20),
        (0.15, 5.52),
    ]
)

# --- Layout of the 2048 texture, in texels -------------------------------


def rect(left, bottom, right, top, inset=4):
    return tuple(x / 2048 for x in (left + inset, bottom + inset, right - inset, top - inset))


RECTS = {
    "wall_right": rect(0, 0, 2048, 560),
    "wall_left": rect(0, 560, 2048, 1120),
    "plinth": rect(0, 1120, 1320, 1310),
    "portal": rect(0, 1310, 1320, 1428),
    "bundle": [rect(330 * i, 1428, 330 * (i + 1), 2048) for i in range(4)],
    "door": rect(1320, 1120, 1660, 1720),
    "post": [rect(1660 + 194 * i, 1120, 1854 + 194 * i, 1720) for i in range(2)],
    "soffit": rect(1320, 1720, 1560, 2048),
    "window_disc": rect(1560, 1888, 1720, 2048),
    "window_ring": rect(1560, 1804, 1884, 1888),
    "stick": rect(1560, 1720, 1884, 1804),
    "rope": rect(1720, 1984, 2048, 2048),
    "bench": rect(1720, 1888, 2048, 1984),
    "finial": rect(1884, 1720, 2048, 1888),
}

# --- Shape helpers -------------------------------------------------------


def warp(p):
    """Leans and swells the whole building, so nothing is quite plumb."""
    q = np.array(p, dtype=float)
    lift = np.clip((q[:, 2] - 2.2) / 3.4, 0, 1.2)
    q[:, 0] += 0.30 * lift**1.8 + 0.035 * noise(p, 0.55, 3)
    q[:, 1] += 0.06 * lift**2 + 0.035 * noise(p, 0.55, 4)
    q[:, 2] += 0.045 * noise(p * (1, 1, 0.2), 0.6, 5) * smoothstep(0.1, 1.6, p[:, 2])
    return q


def wall_radius(z):
    t = np.clip(np.asarray(z) / WALL_HEIGHT, 0, 1)
    return 1.98 - 0.42 * t**0.55 + 0.13 * np.sin(np.pi * t) ** 2


def on_wall(x, z, depth, angle=FRONT):
    """A point `x` metres along the wall from `angle`, `depth` off its face."""
    r = wall_radius(z)
    theta = angle + x / r
    return stack((r + depth) * np.cos(theta), (r + depth) * np.sin(theta), z)


def roof_point(length, theta, height):
    """A point `length` along the roof slope (0 to 1), `height` off its face."""
    profile = curve(ROOF, length)
    ahead, behind = curve(ROOF, length + 0.01), curve(ROOF, length - 0.01)
    tangent = ahead - behind
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    r = profile[:, 0] + tangent[:, 1] * height
    z = profile[:, 1] - tangent[:, 0] * height
    return stack(r * np.cos(theta), r * np.sin(theta), z)


def tube(path, radius, turn=0.0):
    """A closed tube along `path(v)`, with radius `radius(v, angle)`."""

    def shape(u, v):
        centre = path(v)
        tangent = path(np.minimum(v + 0.01, 1)) - path(np.maximum(v - 0.01, 0))
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        side = np.cross(tangent, (0.123, -0.984, 0.127))
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        up = np.cross(tangent, side)
        a = u * 2 * np.pi + turn
        r = np.asarray(radius(v, a))[:, None]
        return centre + (side * np.cos(a)[:, None] + up * np.sin(a)[:, None]) * r

    return shape


# --- Paint ---------------------------------------------------------------


def plaster(p, rough=0.93):
    """Hand-laid earth: courses, smears, straw flecks and drying cracks."""
    broad = fbm(p, 0.9, 3, 11)
    fine = fbm(p, 7, 4, 12)
    smear = fbm(p * (1, 1, 3.2), 3.2, 3, 13)
    crack = cracks(p + 0.12 * np.stack([noise(p, 4, s) for s in (1, 2, 3)], 1), 1.7, 14)
    mask = smoothstep(0.05, 0.4, fbm(p, 1.1, 2, 15))
    crack = (1 - smoothstep(0.0, 0.035, crack)) * mask
    height = 0.010 * broad + 0.009 * smear + 0.0035 * fine - 0.008 * crack
    color = mix(EARTH, EARTH_LIGHT, np.clip(0.42 + 0.7 * broad + 0.35 * smear, 0, 1))
    color = mix(color, EARTH_DARK, np.clip(-0.9 * smear - 0.5 * fine, 0, 0.55))
    fleck = smoothstep(0.62, 0.72, noise(p * (1, 1, 2.6), 26, 16))
    color = mix(color, srgb("e2c48c"), fleck * 0.6)
    color = mix(color, SOOT, crack * 0.6)
    return height, color, rough - 0.05 * fine


def stain_low(p, color):
    """Splashed, damp earth near the ground."""
    edge = 0.34 + 0.14 * fbm(p * (1, 1, 0.3), 1.8, 3, 21)
    return mix(color, EARTH_DARK * 0.72, 0.6 * (1 - smoothstep(edge - 0.2, edge + 0.12, p[:, 2])))


def wash(color, height, paint, mask, p, seed):
    """Lays a coat of paint through `mask`, worn where the wall stands proud."""
    wear = smoothstep(-0.55, -0.15, fbm(p, 6, 4, seed)) * (0.88 + 0.12 * noise(p, 40, seed))
    return mix(color, paint, mask * wear), height + 0.0025 * mask * wear


def wall_paint(half):
    def paint(u, v, p):
        z = v * WALL_HEIGHT
        theta = half + u * np.pi
        height, color, rough = plaster(p)
        height = height + 0.006 * np.sin(z * 2 * np.pi / 0.36 + 2.2 * fbm(p, 0.8, 2, 31))
        color = stain_low(p, color)
        # The painter's hand: every edge wanders a little.
        z = z + 0.018 * fbm(p, 2.4, 3, 32)
        turns = theta / (2 * np.pi)

        skirt = 1 - smoothstep(-0.008, 0.008, z - 0.62 - 0.03 * np.sin(turns * 2 * np.pi * 22))
        color, height = wash(color, height, CLAY_RED, skirt, p, 33)
        across = (np.mod(turns * 88, 1) - 0.5) * (2 * np.pi * 1.75 / 88)
        dots = 1 - smoothstep(0.021, 0.027, np.hypot(across, z - 0.735))
        color, height = wash(color, height, KAOLIN, dots, p, 34)

        # The band: two rows of triangles that meet as diamonds.
        low, high = 1.00, 1.32
        band = smoothstep(low - 0.006, low + 0.006, z) * (1 - smoothstep(high - 0.006, high + 0.006, z))
        color, height = wash(color, height, KAOLIN, band, p, 35)
        t = (z - low) / (high - low)
        tri = np.abs(np.mod(turns * 30, 1) - 0.5) * 2
        inside = np.abs(t - 0.5) * 2
        red = smoothstep(-0.04, 0.04, 0.86 - inside - tri) * band
        color, height = wash(color, height, CLAY_RED, red, p, 36)
        heart = smoothstep(-0.04, 0.04, 0.36 - inside - tri) * band
        color, height = wash(color, height, KAOLIN, heart, p, 37)
        black = smoothstep(-0.04, 0.04, tri - 0.42 - (1 - inside) * 0.95) * band
        color, height = wash(color, height, SOOT, black, p, 38)
        for line in (low - 0.035, high + 0.035):
            stroke = 1 - smoothstep(0.012, 0.018, np.abs(z - line))
            color, height = wash(color, height, SOOT, stroke, p, 39)

        # Soot and rain under the eave.
        color = mix(color, SOOT, 0.35 * smoothstep(2.1, 2.5, p[:, 2] + 0.2 * fbm(p, 1.6, 3, 40)))
        return height, color, rough

    return paint


def earth_paint(red=0.0):
    def paint(_u, _v, p):
        height, color, rough = plaster(p)
        color = stain_low(p + (0, 0, 0.12), color)
        if red:
            color, height = wash(color, height, CLAY_RED, np.full(len(p), red), p, 41)
        return height, color, rough

    return paint


def portal_paint(u, v, p):
    """The clay surround: a red roll with white strokes across it."""
    height, color, rough = plaster(p)
    color = stain_low(p, color)
    face = smoothstep(0.24, 0.27, v) * (1 - smoothstep(0.76, 0.79, v))
    color, height = wash(color, height, CLAY_RED, face, p, 42)
    wobble = 0.05 * noise(p, 5, 43)
    stroke = np.abs(np.mod(u * 27 + wobble, 1) - 0.5)
    stroke = smoothstep(0.30, 0.34, stroke) * smoothstep(0.34, 0.37, v) * (1 - smoothstep(0.63, 0.66, v))
    color, height = wash(color, height, KAOLIN, stroke, p, 44)
    return height, color, rough


def wood(along, across, seed=0, tone=0.5):
    """Grain that runs with `along` (metres), with knots."""
    q = stack(across * 1.0, along * 0.09, np.full_like(along, seed * 3.7))
    grain = fbm(q, 34, 4, 51 + seed)
    broad = fbm(q, 7, 3, 52 + seed)
    height = 0.004 * grain + 0.006 * broad
    color = mix(WOOD, WOOD_DARK, np.clip(tone - 0.9 * grain - 0.5 * broad, 0, 1))
    color = mix(color, srgb("a98a68"), 0.45 * smoothstep(0.1, 0.6, broad + 0.4 * grain))
    return height, color, 0.78 - 0.12 * grain


def door_paint(u, v, p):
    x, z = (u - 0.5) * 0.98, v * 1.72
    planks = 5
    plank = u * planks + 0.06 * noise(stack(z, 0 * z, 0 * z), 1.3, 61)
    number = np.floor(plank)
    edge = 0.5 - np.abs(plank - number - 0.5)
    height, color, rough = wood(z + number * 5.1, x + number * 0.7, 1, 0.55)
    tone = _pick(number, 62)
    color = color * (0.78 + 0.45 * tone)[:, None]
    gap = 1 - smoothstep(0.01, 0.07, edge)
    height = height + 0.016 * smoothstep(0.0, 0.16, edge) + 0.006 * (tone - 0.5)
    color = mix(color, SOOT * 0.4, gap * 0.9)
    for level in (0.42, 1.18):
        bar = 1 - smoothstep(0.062, 0.078, np.abs(z - level - 0.02 * x))
        h2, c2, _ = wood(x + level * 9, z, 2, 0.35)
        height = np.where(bar > 0.02, np.maximum(height, 0.034 * bar + h2), height)
        color = mix(color, c2 * 1.15, bar)
        peg_x = (np.mod(plank, 1) - 0.5) * 0.98 / planks
        peg = 1 - smoothstep(0.013, 0.019, np.hypot(peg_x, z - level - 0.02 * x))
        height = height + 0.010 * peg
        color = mix(color, SOOT, peg * 0.7)
    # A carved diamond between the bars.
    diamond = np.abs(x) / 0.27 + np.abs(z - 0.80) / 0.27
    groove = 1 - smoothstep(0.05, 0.09, np.abs(np.mod(diamond * 3, 1) - 0.5) * (diamond < 1) + (diamond >= 1))
    height = height - 0.009 * groove
    color = mix(color, KAOLIN * 0.8, groove * 0.55)
    return height, color, rough


def _pick(number, seed):
    return noise(stack(number * 7.31, number * 3.1, 0 * number), 1.0, seed) * 0.5 + 0.5


def window_paint(u, v, p):
    """A dark hole with three sticks across it."""
    a = u * 2 * np.pi
    x, z = v * np.cos(a), v * np.sin(a)
    height = np.full(len(u), -0.03)
    color = np.tile(SOOT * 0.25, (len(u), 1))
    for k in (-0.5, 0.0, 0.5):
        d = np.abs(x - k - 0.04 * np.sin(z * 4 + k * 9))
        bar = smoothstep(0.13, 0.09, d)
        h2, c2, _ = wood(z * 0.2 + k, x * 0.2, 3, 0.4)
        height = np.where(d < 0.13, 0.03 * np.sqrt(np.clip(1 - (d / 0.13) ** 2, 0, 1)) + h2 - 0.01, height)
        color = mix(color, c2, bar)
    return height, color, np.full(len(u), 0.85)


def ring_paint(_u, v, p):
    height, color, rough = plaster(p)
    face = smoothstep(0.3, 0.35, v) * (1 - smoothstep(0.75, 0.8, v))
    color, height = wash(color, height, KAOLIN, face, p, 45)
    return height, color, rough


def stick_paint(seed, tone=0.45):
    def paint(u, v, p):
        height, color, rough = wood(v * 2.0, np.abs(u - 0.5) * 0.5, seed, tone)
        return height + 0.008 * fbm(p, 5, 3, 70 + seed), color, rough

    return paint


def rope_paint(u, v, p):
    """Twisted straw rope."""
    phase = np.mod(u * 46 + v * 2.0, 1)
    strand = np.sin(phase * np.pi)
    color = mix(STRAW[3] * 0.45, STRAW[0], np.clip(strand + 0.15 * noise(p, 60, 81), 0, 1))
    return 0.016 * strand, color, np.full(len(u), 0.9)


def soffit_paint(u, v, _p):
    """The dark underside: battens over thatch."""
    straw = fbm(stack(u * 40, v * 2.5, 0 * u), 1.6, 4, 91)
    color = mix(STRAW[3] * 0.35, STRAW[1] * 0.6, np.clip(0.5 + straw, 0, 1))
    batten = np.abs(np.mod(v * 5, 1) - 0.5)
    batten = 1 - smoothstep(0.08, 0.12, batten)
    color = mix(color, WOOD_DARK, batten)
    return 0.012 * straw + 0.02 * batten, color, np.full(len(u), 0.95)


def finial_paint(_u, v, p):
    height, color, rough = plaster(p, 0.8)
    color = mix(color, CLAY_RED, np.full(len(p), 0.55))
    ring = 1 - smoothstep(0.03, 0.045, np.abs(v - 0.42))
    color, height = wash(color, height, KAOLIN, ring, p, 46)
    return height * 0.6, color, rough


# --- Parts ---------------------------------------------------------------


def wall_patch(half, name):
    def shape(u, v):
        z = v * WALL_HEIGHT
        theta = half + u * np.pi
        r = wall_radius(z)
        return stack(r * np.cos(theta), r * np.sin(theta), z)

    return Patch(shape, wall_paint(half), RECTS[name])


def plinth_patch(quarter):
    """A quarter of the raised floor. All four share one part of the texture."""
    profile = [(2.72, -0.06), (2.70, 0.10), (2.60, 0.20), (2.42, 0.235), (1.70, 0.25)]

    def shape(u, v):
        ring = curve(profile, v)
        theta = (quarter + u) * np.pi / 2 + FRONT - np.pi / 4
        return stack(ring[:, 0] * np.cos(theta), ring[:, 0] * np.sin(theta), ring[:, 1])

    return Patch(shape, earth_paint(), RECTS["plinth"])


def door_outline(u):
    """The middle line of the portal: up, over in a soft arch, and down."""
    half, spring, rise = 0.50, 1.12, 0.62
    s = u * 2 - 1
    straight = 0.52
    side = np.sign(s)
    leg = np.clip(np.abs(s) - straight, 0, None) / (1 - straight)
    angle = np.clip(np.abs(s) / straight, 0, 1) * np.pi / 2
    x = np.where(leg > 0, half + 0.05 * leg, half * np.sin(angle) ** 0.85)
    z = np.where(leg > 0, 0.22 + (spring - 0.22) * (1 - leg), spring + rise * np.cos(angle) ** 0.9)
    return -side * x, z


def portal_patch():
    # Across the roll: from the door's face, over the rounded nose, to the wall.
    section = [(-0.10, -0.05), (-0.115, 0.15), (-0.06, 0.245), (0.05, 0.26), (0.14, 0.20), (0.21, -0.04)]

    def shape(u, v):
        x, z = door_outline(u)
        x1, z1 = door_outline(np.clip(u + 0.004, 0, 1))
        x0, z0 = door_outline(np.clip(u - 0.004, 0, 1))
        length = np.hypot(x1 - x0, z1 - z0)
        out_x, out_z = (z1 - z0) / length, -(x1 - x0) / length
        ring = curve(section, v)
        swell = 1 + 0.12 * np.cos(u * 2 * np.pi)
        across = -ring[:, 0] * swell
        return on_wall(x - out_x * across, np.maximum(z - out_z * across, 0.15), ring[:, 1])

    return Patch(shape, portal_paint, RECTS["portal"], flip=True)


def door_patch():
    def shape(u, v):
        x = (u - 0.5) * 0.98
        z = 0.16 + v * 1.62
        # The square corners above the arch sink into the wall.
        outside = np.hypot(x / 0.55, np.maximum(z - 1.12, 0) / 0.68) - 1
        return on_wall(x, z, 0.05 - 0.3 * smoothstep(0, 0.12, outside))

    return Patch(shape, door_paint, RECTS["door"])


def window_patches(angle, z0=1.66, radius=0.19):
    def disc(u, v):
        a = u * 2 * np.pi
        return on_wall(radius * v * np.cos(a), z0 + radius * v * np.sin(a), np.full(len(u), 0.03), angle)

    section = [(-0.02, 0.0), (-0.02, 0.10), (0.05, 0.145), (0.13, 0.09), (0.18, -0.03)]

    def ring(u, v):
        a = u * 2 * np.pi
        profile = curve(section, v)
        r = radius + profile[:, 0]
        return on_wall(r * np.cos(a), z0 + r * np.sin(a) * 1.05, profile[:, 1], angle)

    # The angle runs anticlockwise seen from outside, so "outwards" is -v.
    return (
        Patch(disc, window_paint, RECTS["window_disc"], closed=True, pole0=True, flip=True),
        Patch(ring, ring_paint, RECTS["window_ring"], closed=True, flip=True),
    )


def bench_patch():
    """An earthen seat that grows out of the wall."""

    def shape(u, v):
        end = 1 - np.abs(u * 2 - 1) ** 5
        section = curve([(0.54, 0.02), (0.55, 0.24), (0.50, 0.37), (0.36, 0.41), (-0.04, 0.40)], v)
        angle = math.radians(-90 + 62) + (u - 0.5) * 0.98
        z = 0.2 + section[:, 1] * (0.12 + 0.88 * end**0.4)
        r = wall_radius(z) + section[:, 0] * end**0.5 - 0.03
        return stack(r * np.cos(angle), r * np.sin(angle), z)

    return Patch(shape, earth_paint(0.35), RECTS["bench"])


def step_patch():
    def shape(u, v):
        a = u * 2 * np.pi
        section = curve([(1.0, -0.05), (0.97, 0.08), (0.86, 0.125), (0.0, 0.135)], v)
        reach = (np.abs(np.cos(a)) ** 3.2 + np.abs(np.sin(a)) ** 3.2) ** (-1 / 3.2)
        return stack(
            0.60 * section[:, 0] * reach * np.cos(a), -2.76 + 0.34 * section[:, 0] * reach * np.sin(a), section[:, 1]
        )

    return Patch(shape, earth_paint(), RECTS["bench"], closed=True, pole1=True)


def post_patch(angle, variant, seed):
    rng = np.random.default_rng(seed)
    bend = rng.normal(0, 0.045, (4, 2))
    foot, head = 2.36, 2.38
    points = []
    for k, z in enumerate((0.16, 0.85, 1.55, 2.28)):
        r = foot + (head - foot) * k / 3
        points.append((r * np.cos(angle) + bend[k, 0], r * np.sin(angle) + bend[k, 1], z))

    def radius(v, a):
        flare = 0.085 + 0.03 * (1 - v) ** 4 + 0.012 * np.sin(v * 9 + seed)
        return flare * (1 + 0.10 * np.sin(2 * a + seed) + 0.06 * np.sin(3 * a + v * 5))

    return Patch(tube(lambda v: curve(points, v), radius), stick_paint(variant), RECTS["post"][variant], closed=True)


def beam_patch():
    """The ring of bent poles the rafters rest on."""

    def path(v):
        a = v * 2 * np.pi
        r = 2.36 + 0.03 * np.sin(5 * a)
        return stack(r * np.cos(a), r * np.sin(a), 2.26 + 0.02 * np.sin(4 * a + 1))

    return Patch(
        tube(path, lambda v, a: 0.055 + 0.006 * np.sin(v * 40)), stick_paint(4, 0.6), RECTS["stick"], closed=True
    )


def rafter_patch(angle, seed):
    rng = np.random.default_rng(seed + 500)
    out = 2.80 + rng.uniform(0, 0.14)
    drop = rng.uniform(-0.03, 0.03)
    inner, outer = (1.45, 2.90 + drop), (out, 2.06 + drop)

    def path(v):
        r = outer[0] + (inner[0] - outer[0]) * v
        z = outer[1] + (inner[1] - outer[1]) * v - 0.05 * np.sin(v * np.pi)
        return stack(r * np.cos(angle), r * np.sin(angle), z)

    def shape(u, v):
        # The first ring closes the sawn end.
        end = v < 0.015
        p = tube(path, lambda v, a: 0.042 + 0 * v)(u, np.maximum(v - 0.02, 0))
        centre = path(np.zeros_like(v))
        return np.where(end[:, None], centre, p)

    return Patch(shape, stick_paint(5, 0.5), RECTS["stick"], closed=True, pole0=True)


def soffit_patch(sector, sectors):
    def shape(u, v):
        theta = (sector + u) / sectors * 2 * np.pi
        r = 2.74 + (1.40 - 2.74) * v
        z = 2.16 + (3.10 - 2.16) * v**1.1
        return stack(r * np.cos(theta), r * np.sin(theta), z)

    return Patch(shape, soffit_paint, RECTS["soffit"], flip=True)


def core_patch(sector, sectors):
    """What shows between two bundles: more thatch, in shadow."""

    def shape(u, v):
        theta = (sector + u) / sectors * 2 * np.pi
        return roof_point(0.02 + v * 0.93, theta, np.full(len(u), -0.03))

    return Patch(shape, soffit_paint, RECTS["soffit"])


def rope_patch(length, thickness, height):
    def path(v):
        a = v * 2 * np.pi
        return roof_point(np.full(len(v), length) + 0.004 * np.sin(3 * a), a, np.full(len(v), height))

    def shape(u, v):
        return tube(path, lambda w, a: np.full(len(w), thickness))(v, u)

    return Patch(shape, rope_paint, RECTS["rope"], flip=True)


def finial_patch():
    """An upturned pot that keeps the rain out of the tip."""
    profile = [
        (0.24, 5.36),
        (0.275, 5.42),
        (0.24, 5.49),
        (0.26, 5.62),
        (0.20, 5.76),
        (0.09, 5.83),
        (0.07, 5.90),
        (0.10, 5.98),
        (0.0, 6.03),
    ]

    def shape(u, v):
        ring = curve(profile, v)
        a = u * 2 * np.pi
        return stack(np.maximum(ring[:, 0], 0) * np.cos(a), np.maximum(ring[:, 0], 0) * np.sin(a), ring[:, 1])

    return Patch(shape, finial_paint, RECTS["finial"], closed=True, pole1=True)


# --- Thatch --------------------------------------------------------------

# A bundle lies along +Y with its cut end at y = 0, one unit wide and long.
BUNDLE_WIDTH, BUNDLE_LENGTH, BUNDLE_THICK = 0.56, 1.30, 0.24


def bundle_height(a, b):
    """The rounded back of a bundle; `a` in [-1, 1] across, `b` along."""
    back = np.sqrt(np.clip(1 - np.abs(a) ** 2.6, 0, 1))
    return back * (1 - 0.72 * smoothstep(0.1, 1.0, b))


def ragged_end(a, variant):
    return 0.016 * np.sin(a * 5 + variant * 2.1) + 0.012 * np.sin(a * 11 + variant)


def bundle_patch(variant):
    def shape(u, v):
        a = -np.cos(u * np.pi)  # even steps round the back, not across it
        # The first strip of v is the cut end, seen from below.
        face = np.clip(v / 0.10, 0, 1)
        b = np.clip((v - 0.10) / 0.90, 0, 1)
        ragged = ragged_end(a, variant)
        y = np.where(v < 0.10, 0.045 * (1 - face), b) + ragged * (1 - b)
        return stack(a, y, bundle_height(a, b) * np.where(v < 0.10, face, 1))

    return Patch(shape, None, RECTS["bundle"][variant])


def add_bundle(mesh, variant, level, place, tint=(1, 1, 1)):
    """Adds a bundle as two pieces that share no vertices: the cut end and the back.

    Smoothing across that edge would give the placed copies different normals
    from the one that was baked, and the ends would go black.
    """
    patch = bundle_patch(variant)
    us = [0, 0.5, 1.0] if level else [0, 0.15, 0.37, 0.63, 0.85, 1.0]
    kit.add_low(mesh, patch, us, [0, 0.0999], place, np.multiply(tint, 1.05))
    kit.add_low(mesh, patch, us, [0.1, 1.0] if level else [0.1, 0.36, 1.0], place, tint)


def bake_spot(variant):
    """Where a bundle sits, at real size, while its texture is baked."""

    def place(p):
        return stack(20 + variant * 1.5 + p[:, 0] * BUNDLE_WIDTH / 2, p[:, 1] * BUNDLE_LENGTH, p[:, 2] * BUNDLE_THICK)

    return place


def strands(mesh, variant, count=640):
    """The straw itself: hundreds of thin tubes with hollow cut ends."""
    rng = np.random.default_rng(900 + variant)
    sides, spans = 5, 10
    place = bake_spot(variant)
    for k in range(count):
        depth = rng.random() ** (1.6 if k % 3 else 0.8)
        a0 = rng.uniform(-1.0, 1.0)
        yaw = rng.normal(0, 0.09)
        start = rng.normal(0.0, 0.022) + 0.02 * depth
        end = rng.uniform(0.8, 1.12)
        thick = rng.uniform(0.0055, 0.0105)
        b = np.linspace(0, 1, spans + 1)
        y = start + (end - start) * b
        a = np.clip(a0 + yaw * b + 0.035 * np.sin(b * rng.uniform(3, 9) + rng.uniform(0, 6)), -1.0, 1.0)
        ragged = ragged_end(a, variant)
        top = bundle_height(a * 0.985, np.clip(y, 0, 1)) - depth * 0.96 * bundle_height(a * 0.985, np.zeros_like(b))
        centre = place(stack(a, y + ragged * (1 - np.clip(y, 0, 1)), top))
        centre[:, 2] += 0.006 * np.sin(b * 7 + k) + rng.normal(0, 0.003)
        ring = np.arange(sides + 1) / sides * 2 * np.pi
        offset = stack(np.cos(ring), 0 * ring, np.sin(ring)) * thick
        points = (centre[:, None, :] + offset[None, :, :]).reshape(-1, 3)
        hue = STRAW[rng.integers(len(STRAW))] * rng.uniform(0.72, 1.12)
        shade = 1 - 0.55 * depth
        fade = np.repeat(0.78 + 0.22 * smoothstep(0.0, 0.25, y), sides + 1)
        color = hue * shade * fade[:, None]
        tube_patch = Patch(None, None, (0, 0, 1, 1), closed=True, flip=True)
        mesh.grid(points, ring / (2 * np.pi), b, tube_patch, color)
        # The hollow end: a pale rim and a dark middle.
        rims = np.concatenate([centre[:1] + offset * f + (0, 0.004 * (1 - f), 0) for f in (0.0, 0.55, 1.0)])
        tone = np.repeat([0.5, 1.1, 1.7], sides + 1)[:, None] * hue * (1 - 0.35 * depth)
        cap = Patch(None, None, (0, 0, 1, 1), closed=True, pole0=True, flip=True)
        mesh.grid(rims, ring / (2 * np.pi), np.linspace(0, 1, 3), cap, tone)
    # A dark bed behind the straw, so gaps are never see-through.
    us, vs = np.linspace(0, 1, 40), np.linspace(0, 1, 40)
    u, v = np.meshgrid(us, vs)
    bed = bundle_patch(variant)
    points = place(bed.shape(u.ravel(), v.ravel()) * (0.97, 1, 0.8) + (0, 0.07, 0))
    mesh.grid(points, us, vs, bed, STRAW[3] * 0.18)


# Each tier: where it starts along the slope, its length, and how far it lifts.
TIERS = [(-0.01, 0.30, 0.07), (0.16, 0.28, 0.08), (0.33, 0.28, 0.08), (0.50, 0.28, 0.07), (0.67, 0.32, 0.05)]


def thatch(mesh, level):
    rng = np.random.default_rng(7)
    for tier, (start, length, lift) in enumerate(TIERS):
        radius = curve(ROOF, np.array([max(start, 0.0)]))[0, 0]
        count = max(9, round(2 * np.pi * radius / 0.43))
        if level:
            count = max(7, round(count * 0.7))
        for k in range(count):
            theta0 = (k + 0.5 * (tier % 2) + rng.normal(0, 0.10)) / count * 2 * np.pi
            half = 2 * np.pi / count * 0.62 * rng.uniform(0.9, 1.12)
            skew = rng.normal(0, 0.10) * half
            begin = start + rng.normal(0, 0.014) + 0.012 * np.sin(3 * theta0 + tier * 2)
            reach = length * rng.uniform(0.92, 1.10)
            up = lift * rng.uniform(0.8, 1.35) + 0.02 * (k % 2)
            thick = BUNDLE_THICK * rng.uniform(0.85, 1.2)

            def place(p):
                b = p[:, 1]
                s = begin + b * reach
                height = up * (1 - 0.95 * np.clip(b, 0, 1)) + p[:, 2] * thick - 0.02
                # Butt ends droop a little under their own weight.
                return warp(
                    roof_point(s, theta0 + p[:, 0] * half + skew * b, height)
                    - np.array([0, 0, 0.05]) * np.clip(1 - 3 * b, 0, 1)[:, None]
                )

            tint = rng.uniform(0.82, 1.08) * np.array([1.0, rng.uniform(0.95, 1.0), rng.uniform(0.86, 1.0)])
            tint = tint * (0.90 + 0.10 * tier / len(TIERS))
            add_bundle(mesh, int(rng.integers(4)), level, place, np.minimum(tint, 1))


def loose_straws(mesh, count=170):
    """Single straws that break the edge of each tier."""
    rng = np.random.default_rng(11)
    left, bottom, right, top = RECTS["bundle"][2]
    middle = left + (right - left) * 0.5
    blade = Patch(None, None, (middle, bottom + (top - bottom) * 0.3, middle + 0.006, bottom + (top - bottom) * 0.8))
    for _ in range(count):
        tier = rng.choice(len(TIERS), p=[0.40, 0.22, 0.17, 0.12, 0.09])
        start, _, lift = TIERS[tier]
        theta = rng.uniform(0, 2 * np.pi)
        length, spread = rng.uniform(0.035, 0.075), rng.normal(0, 0.05)
        height = lift + rng.uniform(0.02, 0.20)
        s = start + np.array([0.06, 0.06, 0.0, -length + 0.02])
        angle = theta + np.array([-0.007, 0.007, spread * 0.4, spread])
        p = roof_point(s, angle, height + np.array([0, 0, 0.01, rng.normal(0, 0.05)]))
        p[3, 2] -= rng.uniform(0.02, 0.10)
        points = warp(p[[0, 1, 3, 3]])
        tint = np.array([1.0, 0.93, 0.82]) * rng.uniform(0.75, 1.0)
        for side in (False, True):
            face = Patch(None, None, blade.rect, pole1=True, flip=side)
            mesh.grid(points, [0, 1], [0, 1], face, tint)


# --- Assembly ------------------------------------------------------------

POST_ANGLES = [-90 - 43, -90 + 43, -90 - 92, -90 + 92, -90 - 137, -90 + 137]
WINDOW_ANGLES = [math.radians(-90 - 60), math.radians(-90 + 68), math.radians(-90 + 180)]


def even(count):
    return list(np.linspace(0, 1, count))


def fixed_parts():
    """Everything but the thatch: (patch, LOD0 grid, LOD1 grid, bake grid, share).

    `share` marks copies that reuse another part's texture, so are not baked.
    """
    z_low = [0, 0.09, 0.3, 0.55, 0.8, 1.0]
    parts = [
        (wall_patch(-np.pi / 2, "wall_right"), (22, z_low), (10, [0, 0.12, 0.5, 1]), (2000, 540), False),
        (wall_patch(np.pi / 2, "wall_left"), (22, z_low), (10, [0, 0.12, 0.5, 1]), (2000, 540), False),
        (portal_patch(), (22, even(6)), (10, [0, 0.3, 0.65, 1]), (1300, 110), False),
        (door_patch(), (6, [0, 0.55, 0.7, 0.82, 0.92, 1]), (2, [0, 0.6, 0.85, 1]), (440, 760), False),
        (bench_patch(), (12, even(5)), (6, [0, 0.6, 1]), (420, 120), False),
        (step_patch(), (18, even(4)), (8, [0, 0.6, 1]), None, True),
        (beam_patch(), (5, 26), (3, 12), None, True),
        (rope_patch(0.80, 0.05, 0.10), (14, 5), (8, 3), (900, 60), False),
        (rope_patch(0.90, 0.045, 0.07), (12, 5), (6, 3), None, True),
        (
            finial_patch(),
            (12, [0, 0.12, 0.25, 0.4, 0.55, 0.68, 0.78, 0.88, 1]),
            (6, [0, 0.4, 0.7, 1]),
            (200, 200),
            False,
        ),
    ]
    for quarter in range(4):
        parts.append((plinth_patch(quarter), (10, even(5)), (5, [0, 0.45, 1]), (1300, 180), quarter > 0))
    for k, angle in enumerate(WINDOW_ANGLES):
        disc, ring = window_patches(angle)
        parts.append((disc, (12, 1), (6, 1), (300, 80), k > 0))
        parts.append((ring, (12, 4), (6, [0, 0.5, 1]), (400, 100), k > 0))
    for k, degrees in enumerate(POST_ANGLES):
        parts.append((post_patch(math.radians(degrees), k % 2, k), (7, 5), (4, 2), (200, 640), k > 1))
    for k in range(20):
        parts.append(
            (rafter_patch((k + 0.5) / 20 * 2 * np.pi, k), (5, [0, 0.02, 1]), (3, [0, 0.02, 1]), (120, 340), k > 0)
        )
    for sector in range(12):
        parts.append((soffit_patch(sector, 12), (3, 1), (1, 1), (260, 340), sector > 0))
        parts.append((core_patch(sector, 12), (2, 3), (1, 2), None, True))
    return parts


def game_mesh(level):
    mesh = kit.MeshData()
    for patch, lod0, lod1, _, _ in fixed_parts():
        kit.add_low(mesh, patch, *(lod1 if level else lod0), place=warp)
    thatch(mesh, level)
    if level == 0:
        loose_straws(mesh)
    obj = mesh.build(f"house_lod{level}", sharp_angle=70)
    kit.shade_vertices(obj, [obj], strength=0.75, darkest=0.6, floor=0.0)
    return obj


def bake_meshes(size):
    detail = size / 2048  # about one vertex per texel
    low, high = kit.MeshData(), kit.MeshData()
    for patch, lod0, _, dense, shared in fixed_parts():
        if not shared:
            kit.add_low(low, patch, *lod0, place=warp)
            kit.add_high(high, patch, *(max(8, round(n * detail)) for n in dense), place=warp)
    for variant in range(4):
        add_bundle(low, variant, 0, bake_spot(variant))
        strands(high, variant)
    return low.build("bake_low", sharp_angle=70), high.build("bake_high")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=2048)
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--reuse", action="store_true", help="keep the textures already in OUT_DIR")
    parser.add_argument("--blend", action="store_true", help="also save the scene")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)

    clock = time.perf_counter()
    times = {}

    def lap(name):
        nonlocal clock
        now = time.perf_counter()
        times[name] = round(now - clock, 2)
        clock = now

    kit.reset()
    report = {"texture": options.size}
    if options.reuse:
        images = kit.load_maps("house", out)
    else:
        low, high = bake_meshes(options.size)
        report["bake_source_triangles"] = kit.triangles(high)
        lap("bake_meshes")
        maps = kit.bake(low, high, options.size, cage=0.07, ao_samples=options.samples)
        lap("bake")
        for obj in (low, high):
            bpy.data.objects.remove(obj)
        images = kit.save_maps("house", maps, out, ao_in_color=0.45)
    material = kit.pbr_material("house", images)
    lap("textures")
    for level, name in enumerate(("house", "house_lod1")):
        obj = game_mesh(level)
        obj.data.materials.append(material)
        report[name] = {
            "triangles": kit.triangles(obj),
            "bytes": kit.export(obj, os.path.join(out, name + ".glb")),
        }
        obj.hide_render = level > 0
        obj.name = name
    lap("game_meshes")
    if options.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "house.blend"))
    report["seconds"] = times
    with open(os.path.join(out, "house.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report))


main()
