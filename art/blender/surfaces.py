"""The village's shared surfaces: every earth house is dressed from two of these sheets.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/surfaces.py -- OUT_DIR [--size 2048]

Each sheet is a stack of strips that run the full width and repeat along it
every four metres. A strip has a fixed top and bottom, so a wall can carry its
courses, its burnished foot and its splashes at the right height, and one
material can hold several surfaces.

    earth: clay plaster, burnished earth, packed ground
    palm:  two depths of leaf thatch, cut ends, a cut-out fringe, timber, rope,
           and the trim:
           the carved door, a strip-woven cloth and a mat
    craft: painted by craft.py, for the Shed, the Landing and what is made there

Leaves, ends, rope, mat and the carved door are modelled and baked in Cycles:
thousands of folded leaflets, laid in rows. The clay, the poles and the cloth
are painted as height fields in metres, and their normals and small-scale
occlusion come from that height. No light is painted into either.
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
from kit import smoothstep, srgb

PERIOD = 4.0  # metres before a strip repeats
SIZE = 2048

WALL = srgb("b8694a")
WALL_LIGHT = srgb("cb8260")
WALL_DARK = srgb("9a5238")
BURNISHED = srgb("94492f")
DUST = srgb("c98f66")
DAMP = srgb("7a3b2a")
THATCH_NEW = [srgb(c) for c in ("c9a35c", "d6b26c", "bb9450", "cfa965", "b0884a")]
THATCH_OLD = [srgb(c) for c in ("9a8258", "a8915f", "8c7a5e", "b0996a")]
TIMBER = srgb("5e4534")
TIMBER_LIGHT = srgb("80634a")
TIMBER_DARK = srgb("40302a")
COTTON = srgb("e4d8be")
INDIGO = srgb("4a6288")
INDIGO_DEEP = srgb("26304f")

# A wet surface is the same texture with these factors: multiply the base
# colour, multiply the roughness. Dust loses more than plaster, thatch least.
WET = {
    "earth": {"base_color": [0.52, 0.42, 0.40], "roughness": 0.45},
    "palm": {"base_color": [0.62, 0.58, 0.54], "roughness": 0.62},
    "painted": {"base_color": [0.66, 0.58, 0.55], "roughness": 0.55},
    "craft": {"base_color": [0.58, 0.56, 0.55], "roughness": 0.50},
}


@dataclass(frozen=True)
class Strip:
    """A band of a sheet, in texels at 2048, and the metres it covers."""

    sheet: str
    bottom: int
    top: int
    left: int = 0
    right: int = SIZE

    @property
    def metres(self):
        return (self.top - self.bottom) / SIZE * PERIOD

    def v(self, t):
        """Texture V at fraction `t` up the strip, held off the neighbours."""
        inset = 2.0
        return (self.bottom + inset + (self.top - self.bottom - 2 * inset) * np.asarray(t, float)) / SIZE

    def u(self, t):
        """Texture U at fraction `t` across a piece that does not repeat."""
        inset = 2.0
        return (self.left + inset + (self.right - self.left - 2 * inset) * np.asarray(t, float)) / SIZE


STRIPS = {
    "wall": Strip("earth", 0, 1280),
    "burnished": Strip("earth", 1280, 1536),
    "ground": Strip("earth", 1536, 2048),
    "thatch_a": Strip("palm", 0, 512),
    "thatch_b": Strip("palm", 512, 1024),
    "cut": Strip("palm", 1024, 1200),
    "timber": Strip("palm", 1200, 1392),
    "rope": Strip("palm", 1392, 1456),
    "fringe": Strip("palm", 1456, 1584),
    "door": Strip("palm", 1584, 2048, 0, 1000),
    "cloth": Strip("palm", 1584, 1816, 1000, 2048),
    "mat": Strip("palm", 1816, 2048, 1000, 2048),
    # The third sheet, for things people make and the creek. craft.py paints it.
    "hull": Strip("craft", 0, 512),
    "mud": Strip("craft", 512, 1024),
    "carved": Strip("craft", 1024, 1408),
    "net": Strip("craft", 1408, 1728),
    "trap": Strip("craft", 1728, 1920),
    "foot": Strip("craft", 1920, 2048, 0, 256),
    "small_foot": Strip("craft", 1920, 2048, 256, 448),
    "chips": Strip("craft", 1920, 2048, 448, 960),
    "fresh": Strip("craft", 1920, 2048, 960, 1408),
    "full_foot": Strip("craft", 1920, 2048, 1408, 1664),
    "full_small_foot": Strip("craft", 1920, 2048, 1664, 1856),
    "burrow": Strip("craft", 1920, 2048, 1856, 2048),
}


# --- Tools ---------------------------------------------------------------


def noise2(x, y, fx, fy, seed, px=PERIOD, py=None):
    """Value noise in [-1, 1] that repeats every `px` metres, and `py` if given."""
    qx, qy = x * fx, y * fy
    ix, iy = np.floor(qx).astype(np.int64), np.floor(qy).astype(np.int64)
    tx, ty = qx - ix, qy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    nx = max(1, round(px * fx))
    ny = max(1, round(py * fy)) if py else None
    zero = np.zeros_like(ix)

    def corner(dx, dy):
        cy = iy + dy
        return kit._hash((ix + dx) % nx, cy % ny if ny else cy, zero, seed)

    low = corner(0, 0) * (1 - tx) + corner(1, 0) * tx
    high = corner(0, 1) * (1 - tx) + corner(1, 1) * tx
    return (low * (1 - ty) + high * ty) * 2 - 1


def fbm2(x, y, fx, fy, seed, octaves=4, px=PERIOD, py=None, gain=0.5):
    total, amplitude, norm = 0.0, 1.0, 0.0
    for octave in range(octaves):
        scale = 2**octave
        total = total + amplitude * noise2(x, y, fx * scale, fy * scale, seed + octave * 19, px, py)
        norm += amplitude
        amplitude *= gain
    return total / norm


def cracks2(x, y, scale, seed, px=PERIOD):
    """Distance to the nearest crack, in cells, repeating every `px` metres."""
    qx, qy = x * scale, y * scale
    ix, iy = np.floor(qx).astype(np.int64), np.floor(qy).astype(np.int64)
    n = max(1, round(px * scale))
    first, second = np.full(x.shape, 9.0), np.full(x.shape, 9.0)
    zero = np.zeros_like(ix)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            wrapped = (ix + dx) % n
            a = ix + dx + kit._hash(wrapped, iy + dy, zero, seed)
            b = iy + dy + kit._hash(wrapped, iy + dy, zero, seed + 1)
            d = np.hypot(a - qx, b - qy)
            second = np.where(d < first, first, np.minimum(second, d))
            first = np.minimum(first, d)
    return second - first


def blend(a, b, t):
    t = np.asarray(t)[..., None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def axes(width, height, texel):
    """Metres right and up for every texel, bottom row first."""
    x = (np.arange(round(width * texel)) + 0.5) / texel
    y = (np.arange(round(height * texel)) + 0.5) / texel
    return np.meshgrid(x, y)


def blur(field, sigma, wrap_y=False):
    """Gaussian blur in texels; always wraps across, and up only if asked."""
    pad = 0 if wrap_y else int(3 * sigma) + 1
    source = np.pad(field, ((pad, pad), (0, 0)), mode="edge") if pad else field
    fy = np.fft.fftfreq(source.shape[0])[:, None]
    fx = np.fft.rfftfreq(source.shape[1])[None, :]
    kernel = np.exp(-2 * (np.pi * sigma) ** 2 * (fx**2 + fy**2))
    out = np.fft.irfft2(np.fft.rfft2(source) * kernel, s=source.shape)
    return out[pad:-pad] if pad else out


def finish(height, color, rough, texel, wrap_y=False, strength=1.0, cavity=0.35, depth=1.0):
    """Turns a painted height field into the three glTF maps, as floats."""
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * 0.5 * texel
    if wrap_y:
        dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * 0.5 * texel
    else:
        dy = np.gradient(height, axis=0) * texel
    normal = np.stack([-dx * strength, -dy * strength, np.ones_like(dx)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    # A point below its surroundings is shaded by them.
    ao = np.ones_like(height)
    for metres in (0.006, 0.02, 0.05):
        below = blur(height, metres * texel, wrap_y) - height
        ao *= 1 - np.clip(below / metres * depth, 0, 0.55)
    color = np.clip(color * (1 - cavity * (1 - ao))[..., None], 0, 1)
    orm = np.stack([ao, np.clip(rough, 0.05, 1), np.zeros_like(ao)], -1)
    return {"color": color, "normal": normal * 0.5 + 0.5, "orm": orm}


# --- Earth ---------------------------------------------------------------

COURSES = (0.0, 0.50, 0.95, 1.49, 1.93, 2.36, 2.90)  # no two neighbours alike


def hand_smears(x, y, seed, count, texel, reach=(0.25, 0.6), wrap=PERIOD):
    """Overlapping sweeps of a palm: long shallow arcs with finger ridges.

    Returns height in metres and a tone in [-1, 1]. Later sweeps cover earlier
    ones, as they do on a wall.
    """
    rng = np.random.default_rng(seed)
    height, tone = np.zeros(x.shape), np.zeros(x.shape)
    rows, columns = x.shape
    for _ in range(count):
        cx, cy = rng.uniform(0, columns / texel), rng.uniform(-0.1, rows / texel + 0.1)
        length, width = rng.uniform(*reach), rng.uniform(0.045, 0.085)
        bend, angle = rng.uniform(-0.5, 0.5), rng.normal(0.12, 0.45)
        pad = int((length + width) * texel) + 2
        i = np.arange(int(cx * texel) - pad, int(cx * texel) + pad)
        j = np.arange(max(0, int(cy * texel) - pad), min(rows, int(cy * texel) + pad))
        if len(j) == 0:
            continue
        gx, gy = np.meshgrid((i + 0.5) / texel - cx, (j + 0.5) / texel - cy)
        along = gx * np.cos(angle) + gy * np.sin(angle)
        across = -gx * np.sin(angle) + gy * np.cos(angle) - bend * (along**2 - length**2 / 4)
        inside = (np.abs(along) < length) & (np.abs(across) < width)
        if not inside.any():
            continue
        fade = smoothstep(1, 0.55, np.abs(along) / length) * smoothstep(1, 0.8, np.abs(across) / width)
        fingers = np.cos(across / width * np.pi * 3.5 + rng.uniform(0, 6))
        cut = np.ix_(j, i % columns)
        body = 0.0010 * fingers - 0.0016 * (across / width) ** 2 + rng.normal(0, 0.0008)
        height[cut] = height[cut] * (1 - fade) + body * fade
        tone[cut] = tone[cut] * (1 - fade) + rng.uniform(-1, 1) * fade
    return height, tone


def chopped_straw(shape, texel, seed, count):
    """Short pale bits of straw in the clay, most of them buried."""
    rng = np.random.default_rng(seed)
    field = np.zeros(shape)
    for _ in range(count):
        cx, cy = rng.uniform(0, shape[1]), rng.uniform(0, shape[0])
        angle, length = rng.normal(0, 0.7), rng.uniform(0.008, 0.028) * texel
        steps = np.linspace(-0.5, 0.5, max(2, int(length * 1.5))) * length
        j = np.clip((cy + steps * np.sin(angle)).astype(int), 0, shape[0] - 1)
        i = (cx + steps * np.cos(angle)).astype(int) % shape[1]
        field[j, i] = rng.uniform(0.3, 1.0)
    return field


def plaster(x, y, texel, seed=100):
    """A wall 2.5 m high and any length: height, colour, roughness."""
    broad = fbm2(x, y, 0.5, 0.9, seed, 3)
    middle = fbm2(x, y, 3, 4, seed + 1, 3)
    fine = fbm2(x, y, 24, 26, seed + 2, 3)
    smear, tone = hand_smears(x, y, seed + 3, int(150 * x[0, -1] / 4), texel)

    # Courses: each bulges a little, and is its own batch of clay.
    level = y + 0.075 * fbm2(x, y * 0, 0.75, 1, seed + 4, 4) + 0.010 * middle
    which = np.clip(np.searchsorted(COURSES, level) - 1, 0, len(COURSES) - 2)
    low, high = np.take(COURSES, which), np.take(COURSES, which + 1)
    t = (level - low) / (high - low)
    batch = np.take([0.0, 0.25, -0.35, 0.3, -0.15, 0.1], which)
    edge = np.minimum(level - low, high - level)
    edge = np.where(which == 0, high - level, edge)
    # A joint is a soft dip, pressed shut in places and open in others.
    gape = smoothstep(-0.35, 0.55, fbm2(x, y, 2, 0.7, seed + 5, 2))
    joint = (1 - smoothstep(0.0, 0.034, edge)) * (0.25 + 0.75 * gape)
    height = 0.009 * np.sqrt(np.clip(1 - (2 * t - 1) ** 2, 0, 1)) + 0.005 * broad + 0.0024 * middle
    height += smear + 0.0006 * fine - 0.005 * joint

    # Drying cracks, only here and there.
    wander = 0.06 * noise2(x, y, 4, 4, seed + 6)
    crack = cracks2(x + wander, y - wander, 2.5, seed + 7)
    where = smoothstep(0.22, 0.45, fbm2(x, y, 0.75, 0.9, seed + 8, 2))
    crack = (1 - smoothstep(0.002, 0.013, crack)) * where
    height -= 0.0035 * crack

    color = blend(WALL, WALL_LIGHT, np.clip(0.30 + 0.45 * broad + 0.16 * tone + 0.5 * batch, 0, 1))
    color = blend(color, WALL_DARK, np.clip(0.05 - 0.35 * middle - 0.4 * batch - 0.10 * tone, 0, 0.5))
    chaff = chopped_straw(x.shape, texel, seed + 9, int(420 * x[0, -1] / 4))
    color = blend(color, srgb("d3a06f"), 0.55 * chaff)
    height += 0.0008 * chaff
    color = blend(color, WALL_DARK * 0.7, np.clip(0.30 * joint + 0.45 * crack, 0, 1))
    rough = 0.86 + 0.05 * fine + 0.04 * tone

    # The lowest course is rubbed with a stone until it shines.
    top = COURSES[1] - 0.005
    rubbed = 1 - smoothstep(-0.012, 0.012, level - top)
    streak = fbm2(x, y, 3, 30, seed + 10, 3)
    skin = blend(BURNISHED, BURNISHED * 1.18, np.clip(0.4 + 0.6 * streak + 0.3 * broad, 0, 1))
    color = blend(color, skin, rubbed * 0.88)
    height = height * (1 - 0.65 * rubbed) + 0.0004 * streak * rubbed + 0.003 * rubbed
    rough = rough * (1 - rubbed) + (0.54 + 0.05 * streak) * rubbed

    # Feet: dust and splashes climb the last hand's breadth.
    climb = 0.12 + 0.07 * fbm2(x, y * 0.3, 2, 1, seed + 11, 3)
    foot = 1 - smoothstep(climb * 0.3, climb * 1.5, y)
    splash = smoothstep(0.35, 0.8, fbm2(x, y, 40, 40, seed + 12, 2)) * (1 - smoothstep(0.1, 0.36, y))
    color = blend(color, DUST * 0.86, np.clip(0.9 * foot + 0.45 * splash, 0, 0.92))
    rough = rough + (0.93 - rough) * np.clip(foot + splash, 0, 1)
    # Smoke under the eave.
    soot = smoothstep(2.0, 2.6, y + 0.18 * fbm2(x, y, 1.5, 1.5, seed + 13, 3))
    color = blend(color, WALL_DARK * 0.62, 0.45 * soot)
    return height, color, rough


def burnished(x, y, texel, seed=140):
    """Benches, sills, door frames, kerbs: the wall's own clay, rubbed and used.

    From the bottom: dust, a line of damp, hand-smoothed clay with chips, and
    at the top the part that people sit and step on.
    """
    broad = fbm2(x, y, 1, 1.5, seed, 3)
    middle = fbm2(x, y, 5, 6, seed + 4, 3)
    fine = fbm2(x, y, 28, 30, seed + 5, 3)
    smear, tone = hand_smears(x, y, seed + 6, 90, texel, reach=(0.12, 0.34))
    height = 0.0030 * broad + 0.0022 * middle + 0.0005 * fine + 0.9 * smear
    color = blend(BURNISHED, WALL, np.clip(0.30 + 0.55 * broad + 0.22 * tone + 0.25 * middle, 0, 0.85))
    color = blend(color, DAMP, np.clip(-0.05 - 0.6 * middle - 0.15 * tone, 0, 0.45))
    rough = 0.74 + 0.05 * fine + 0.05 * tone

    # Use polishes it, and leaves it paler, in patches a body wide.
    worn = smoothstep(0.0, 0.5, fbm2(x, y * 0.5, 1.5, 2, seed + 2, 3) + 0.9 * (y - 0.27))
    color = blend(color, WALL_LIGHT, 0.38 * worn)
    rough = rough - 0.20 * worn
    height = height * (1 - 0.45 * worn)

    # Chips knocked out down to the raw, strawy clay. Edges take most of them.
    exposed = 0.09 * np.exp(-(((y - 0.21) / 0.07) ** 2))
    knock = fbm2(x, y, 14, 15, seed + 7, 4) + exposed
    chip = smoothstep(0.47, 0.55, knock)
    height -= 0.0040 * chip * (0.7 + 0.6 * fine)
    raw = blend(DUST * 0.92, WALL_DARK, np.clip(0.35 + 0.8 * fine, 0, 1))
    color = blend(color, raw, 0.62 * chip)
    color = blend(color, WALL_DARK * 0.8, 0.30 * np.exp(-(((knock - 0.46) / 0.02) ** 2)))
    rough = rough + (0.92 - rough) * chip
    chaff = chopped_straw(x.shape, texel, seed + 8, 110)
    color = blend(color, srgb("d3a06f"), 0.5 * chaff)
    height += 0.0007 * chaff

    # Damp climbs from the ground and leaves a pale tide line where it stops.
    climb = 0.095 + 0.050 * fbm2(x, y * 0, 2.5, 1, seed + 9, 4)
    damp = 1 - smoothstep(-0.012, 0.010, y - climb)
    color = blend(color, DAMP * 0.80, 0.72 * damp)
    color = blend(color, DUST, 0.24 * np.exp(-(((y - climb - 0.012) / 0.009) ** 2)))
    rough = rough - 0.10 * damp
    foot = 1 - smoothstep(0.012, 0.055, y + 0.03 * fbm2(x, y * 0, 4, 1, seed + 3, 3))
    return height, blend(color, DUST * 0.86, 0.85 * foot), rough + (0.92 - rough) * foot


def ground(x, y, texel, seed=160):
    """Swept and trodden clay. Repeats upwards too."""
    metres = STRIPS["ground"].metres
    broad = fbm2(x, y, 1, 1, seed, 3, py=metres)
    middle = fbm2(x, y, 6, 6, seed + 1, 3, py=metres)
    # The broom: fine curved lines, in patches that change direction.
    arc = np.sin(2 * np.pi * (y * 22 + 1.6 * np.sin(x * np.pi) + 2.5 * noise2(x, y, 2, 2, seed + 2, py=metres)))
    arc = arc * (0.3 + 0.7 * noise2(x, y, 5, 24, seed + 5, py=metres))
    swept = smoothstep(-0.05, 0.6, noise2(x, y, 1, 1, seed + 3, py=metres))
    height = 0.004 * broad + 0.0022 * middle + 0.0006 * arc * swept
    color = blend(DUST, srgb("d8a57e"), np.clip(0.35 + 0.55 * broad + 0.07 * arc * swept, 0, 1))
    color = blend(color, srgb("ad7350"), np.clip(-0.1 - 0.6 * middle, 0, 0.6))
    grit = smoothstep(0.80, 0.92, noise2(x, y, 60, 60, seed + 4, py=metres))
    height += 0.0025 * grit
    return height, blend(color, srgb("a58a72"), 0.5 * grit), 0.9 - 0.10 * smoothstep(0, 0.5, broad)


# --- Palm ----------------------------------------------------------------


class Bundle:
    """Real leaves and strands, modelled to be baked on to a flat piece of the sheet.

    x and y are metres across the strip and up it, and z stands off the sheet.
    Strips repeat, so whatever crosses an edge is laid again on the other side.
    """

    def __init__(self, width, height, wrap_y):
        self.width, self.height, self.wrap_y = width, height, wrap_y
        self.data = kit.MeshData()

    def sheet(self, points, color, rough=0.8):
        """Adds a (rows, columns, 3) sheet of quads with a colour per vertex."""
        rows, columns = points.shape[:2]
        index = np.arange(rows * columns).reshape(rows, columns)
        quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
        low, high = points[..., :2].min((0, 1)), points[..., :2].max((0, 1))
        short = high[0] - low[0] < self.width / 2  # a rope already runs the whole way
        for dx in (-self.width, 0, self.width) if self.width == PERIOD and short else (0,):
            for dy in (-self.height, 0, self.height) if self.wrap_y else (0,):
                if (
                    high[0] + dx < -0.2
                    or low[0] + dx > self.width + 0.2
                    or high[1] + dy < -0.1
                    or low[1] + dy > self.height + 0.1
                ):
                    continue
                self.data.faces.append(quads + self.data.count)
                self.data.corner_uvs.append(np.zeros((len(quads), 4, 2)))
                self.data.positions.append((points + (dx, dy, 0)).reshape(-1, 3))
                self.data.colors.append(np.broadcast_to(color, points.shape).reshape(-1, 3))
                self.data.roughness.append(np.broadcast_to(rough, points.shape[:2]).ravel())
                self.data.count += rows * columns

    def leaf(self, x, y, length, half, yaw, lift, base, hue, rng, curl=0.012):
        """One leaflet, hanging from (x, y), folded along its rib, lifting to its tip."""
        s = np.linspace(0, 1, 11)[:, None]
        a = np.array([-1, -0.62, -0.14, 0, 0.14, 0.62, 1])[None, :]
        split = rng.random() < 0.25
        taper = np.clip((1 - s) / rng.uniform(0.22, 0.42), 0, 1) ** 0.8
        taper = np.maximum(taper, 0.45 * split) * (0.86 + 0.14 * np.sin(s * 3))
        sway = yaw * length * s + rng.normal(0, 0.006) * np.sin(s * np.pi * rng.uniform(1, 2))
        fold = rng.uniform(0.20, 0.55)
        twist = rng.normal(0, 0.28) * s**2
        points = np.zeros((11, 7, 3))
        points[..., 0] = x + sway + a * half * taper
        points[..., 1] = y - s * length + 0.010 * split * np.abs(np.sin(a * 7)) * (s > 0.99)
        points[..., 2] = (
            base + lift * s - fold * half * np.abs(a) * taper + twist * a * half + curl * rng.uniform(-0.3, 1) * s**4
        )
        vein = np.array([0.90, 1.05, 0.94, 1.20, 0.94, 1.03, 0.88])[None, :]
        weather = (
            1.02 - 0.14 * smoothstep(0.75, 1.0, s) - 0.10 * smoothstep(0.55, 0.0, s) + 0.03 * np.sin(s * 9 + x * 40)
        )
        self.sheet(points[::-1], (vein * weather)[::-1, :, None] * hue, 0.74 + 0.08 * np.abs(a) + 0 * s)

    def tube(self, path, radius, hue, sides=8):
        """A round strand along a path that lies more or less in the sheet."""
        path = np.asarray(path)
        tangent = np.gradient(path, axis=0)
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        side = np.cross((0, 0, 1.0), tangent)
        side /= np.linalg.norm(side, axis=1, keepdims=True)
        up = np.cross(tangent, side)
        a = np.linspace(0, 2 * np.pi, sides + 1)
        points = path[None] + (np.cos(a)[:, None, None] * side + np.sin(a)[:, None, None] * up) * radius
        self.sheet(points[::-1], hue)

    def backing(self, hue, z=-0.006, rough=0.95):
        x, y = np.meshgrid([-0.3, self.width + 0.3], [-0.3, self.height + 0.3])
        points = np.stack([x, y, np.full(x.shape, z)], -1)
        self.data.faces.append(np.array([[0, 1, 3, 2]]) + self.data.count)
        self.data.corner_uvs.append(np.zeros((1, 4, 2)))
        self.data.positions.append(points.reshape(-1, 3))
        self.data.colors.append(np.tile(hue, (4, 1)))
        self.data.roughness.append(np.full(4, rough))
        self.data.count += 4


def leaf_hue(rng, age):
    choices = THATCH_OLD if rng.random() < age else THATCH_NEW
    return choices[rng.integers(len(choices))] * rng.uniform(0.84, 1.12)


def thatch(seed, age):
    """Rows of stitched leaf mats, one metre of slope. Repeats both ways."""
    bundle = Bundle(PERIOD, 1.0, True)
    bundle.backing(THATCH_OLD[2] * 0.5)
    rng = np.random.default_rng(seed)
    exposure = np.array([0.17, 0.22, 0.19, 0.24, 0.18])
    for start in np.concatenate([[0], np.cumsum(exposure)[:-1]]):
        # A row is made of mats about a metre long, and their joins show.
        joins = np.sort((np.arange(4) + rng.uniform(-0.28, 0.28, 4)) * PERIOD / 4 + 0.4)
        ages, drops = rng.uniform(0, 1, 4) ** 1.6 * 1.6 * age, rng.normal(0, 0.012, 4)
        x = 0.0
        while x < PERIOD:
            mat = int(np.searchsorted(joins, x) % 4)
            tip = start + drops[mat] + rng.normal(0, 0.015)
            length, half = rng.uniform(0.36, 0.46), rng.uniform(0.012, 0.023)
            lift, base = 0.040, rng.uniform(0, 0.009)
            bundle.leaf(x, tip + length, length, half, rng.normal(0, 0.055), lift, base, leaf_hue(rng, ages[mat]), rng)
            x += rng.uniform(0.007, 0.015)
    return bundle


def cut_ends(seed=230):
    """The eave's thick lip: the butts of tied bundles, packed tight and cut by hand."""
    bundle = Bundle(PERIOD, STRIPS["cut"].metres, False)
    bundle.backing(THATCH_OLD[2] * 0.22)
    rng = np.random.default_rng(seed)
    a = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
    round_top = np.sqrt(1 - 0.9 * a**2)
    for level in np.arange(-0.03, bundle.height + 0.04, 0.026):
        # A bundle is about a hand wide. Each was cut, and has aged, its own way.
        x, end = 0.0, 0.0
        while x < PERIOD:
            if x >= end:
                end = x + rng.uniform(0.07, 0.15)
                age, sink, drop, lean = (
                    rng.random(),
                    rng.uniform(-0.007, 0.004),
                    rng.normal(0, 0.012),
                    rng.normal(0, 0.10),
                )
            half, length = rng.uniform(0.0028, 0.0060), rng.uniform(0.045, 0.080)
            tip = level + drop + rng.normal(0, 0.007)
            t = np.array([0.0, 0.88, 1.0, 1.0])[:, None]  # up the strand, over its cut end, and into the dark
            points = np.zeros((4, 5, 3))
            points[..., 0] = x + (a * half)[None] + lean * length * t
            points[..., 1] = tip + length * (1 - t)
            points[..., 2] = sink + 0.016 * t + half * round_top[None] + rng.uniform(-0.002, 0.003)
            points[3, :, 2] = -0.004
            shade = np.array([0.45, 0.85, 1.12, 0.35])[:, None, None]
            hue = leaf_hue(rng, 0.25 + 0.6 * age) * (0.62 + 0.20 * rng.random())
            bundle.sheet(points[::-1], (shade * hue)[::-1], 0.86)
            x += half * rng.uniform(1.3, 1.9)
    return bundle


def fringe(seed=240):
    """Leaf tips against nothing: the ragged edge of the eave, cut out by alpha."""
    bundle = Bundle(PERIOD, STRIPS["fringe"].metres, False)
    bundle.backing(THATCH_OLD[0] * 0.8, rough=0.0)
    rng = np.random.default_rng(seed)
    top = bundle.height + 0.12
    for layer, gap in enumerate((0.020, 0.015)):
        x = 0.0
        while x < PERIOD:
            drop = bundle.height * (0.22 + 0.36 * rng.random() + 0.38 * rng.random() ** 4)
            clump = 0.03 * np.sin(x * 2 * np.pi * 1.5) + 0.02 * np.sin(x * 2 * np.pi * 4 + 1)
            half, hue = rng.uniform(0.009, 0.018), leaf_hue(rng, 0.35)
            length = drop + clump + 0.12
            bundle.leaf(x, top, length, half, rng.normal(0, 0.10), 0.012, 0.012 * layer, hue, rng, 0.006)
            x += rng.uniform(0.6, 1.4) * gap
    return bundle


def rope():
    """Three strands of twisted leaf."""
    height = STRIPS["rope"].metres
    bundle = Bundle(PERIOD, height, False)
    bundle.backing(THATCH_OLD[2] * 0.4)
    x = np.linspace(-0.1, PERIOD + 0.1, 1100)
    for strand in range(3):
        a = x * 2 * np.pi * 6 + strand * 2 * np.pi / 3
        path = np.stack([x, height / 2 + 0.030 * np.cos(a), 0.030 + 0.030 * np.sin(a)], 1)
        bundle.tube(path, 0.031, THATCH_NEW[strand] * (0.95 + 0.1 * strand), 10)
    return bundle


def mat(seed=300):
    """Half a woven door mat: flat raffia, over two and under two."""
    strip = STRIPS["mat"]
    wide, tall = (strip.right - strip.left) / SIZE * PERIOD, strip.metres
    bundle = Bundle(wide, tall, False)
    bundle.backing(THATCH_OLD[2] * 0.4)
    rng = np.random.default_rng(seed)
    cell = 0.0185
    across, along = np.arange(-1, tall / cell + 1), np.arange(-1, wide / cell + 1)

    def ribbon(fixed, count, upright):
        run = np.arange(-1.5, count + 1.5, 0.25)
        over = np.sin((run + (fixed if upright else -fixed + 1)) * np.pi / 2 + np.pi / 4)
        dark = not upright and int(np.floor(fixed * cell / 0.29)) in (1, 4)
        hue = (TIMBER * 1.2 if dark else leaf_hue(rng, 0.3)) * rng.uniform(0.9, 1.08)
        edge = np.array([-0.46, -0.2, 0.2, 0.46])[:, None] * cell
        z = np.broadcast_to(
            0.004 + 0.0028 * np.clip(over * 1.6, -1, 1) - 0.0010 * (np.abs(edge) > 0.3 * cell), (4, len(run))
        )
        middle = (fixed + 0.5) * cell + rng.normal(0, 0.0006)
        run = np.broadcast_to((run + 0.5) * cell, (4, len(run)))
        tone = (1 - 0.16 * (np.abs(edge) > 0.3 * cell)) * np.ones(run.shape)
        if upright:
            points = np.stack([run, middle + edge * np.ones(run.shape), z], -1)
        else:
            points = np.stack([middle + edge[::-1] * np.ones(run.shape), run, z], -1)
        bundle.sheet(points, tone[..., None] * hue)

    for j in across:
        ribbon(j, len(along), True)
    for i in along:
        ribbon(i, len(across), False)
    return bundle


def as_bundle(strip, height, color, rough, step=1):
    """A painted height field turned into a dense surface, to be baked like the rest."""
    wide = (strip.right - strip.left) / SIZE * PERIOD
    bundle = Bundle(wide if wide < PERIOD else wide + 1e-6, strip.metres, False)
    rows, columns = height.shape
    x, y = np.meshgrid(np.linspace(0, wide, columns), np.linspace(0, strip.metres, rows))
    bundle.sheet(np.stack([x, y, height], -1)[::step, ::step], color[::step, ::step], rough[::step, ::step])
    return bundle


def wood(along, across, seed, tone=0.35, py=None):
    grain = fbm2(along, across, 1.5, 60, seed, 4, py=py)
    broad = fbm2(along, across, 1, 6, seed + 1, 3, py=py)
    height = 0.0010 * grain + 0.0022 * broad
    color = blend(TIMBER, TIMBER_DARK, np.clip(tone - 0.8 * grain, 0, 1))
    color = blend(color, TIMBER_LIGHT, np.clip(0.55 * broad + 0.25 * grain + 0.12, 0, 0.8))
    return height, color, 0.72 - 0.08 * grain


def timber(x, y, _texel):
    """A mangrove pole unrolled: half a metre round, and it repeats."""
    metres = STRIPS["timber"].metres
    height, color, rough = wood(x, y, 250, py=metres)
    color = color * 1.25  # poles stand in the eave's shade, which takes this away again
    # Pale scars where branches were cut off.
    rng = np.random.default_rng(251)
    for _ in range(9):
        cx, cy, r = rng.uniform(0, PERIOD), rng.uniform(0, metres), rng.uniform(0.012, 0.024)
        dx = (x - cx + PERIOD / 2) % PERIOD - PERIOD / 2
        dy = (y - cy + metres / 2) % metres - metres / 2
        d = np.hypot(dx * 0.7, dy) / r
        scar = 1 - smoothstep(0.7, 1.0, d)
        height += 0.004 * np.exp(-((d - 1) ** 2) * 5) - 0.002 * scar
        color = blend(color, TIMBER_LIGHT * 1.2, 0.7 * scar)
    return height, color, rough


# --- Trim ----------------------------------------------------------------


def curve_points(points, steps=40):
    """A smooth line through hand-placed points (Catmull-Rom)."""
    p = np.asarray(points, float)
    if len(p) == 2:
        return p[0] + (p[1] - p[0]) * np.linspace(0, 1, steps)[:, None]
    p = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    out = []
    for a, b, c, d in zip(p[:-3], p[1:-2], p[2:-1], p[3:]):
        t = np.linspace(0, 1, max(4, steps // (len(p) - 3)), endpoint=False)[:, None]
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return np.concatenate([*out, p[-2:-1]])


def line_field(x, y, points):
    """For each point: distance to the line, side (signed), and place along it."""
    best = np.full(x.shape, 1e9)
    side, along = np.zeros(x.shape), np.zeros(x.shape)
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    total, start = max(steps.sum(), 1e-9), 0.0
    for (ax, ay), (bx, by), step in zip(points[:-1], points[1:], steps):
        if step < 1e-9:
            continue
        ux, uy = (bx - ax) / step, (by - ay) / step
        s = np.clip((x - ax) * ux + (y - ay) * uy, 0, step)
        dx, dy = x - ax - s * ux, y - ay - s * uy
        d = np.hypot(dx, dy)
        near = d < best
        best = np.where(near, d, best)
        side = np.where(near, np.sign(ux * dy - uy * dx) * d, side)
        along = np.where(near, start + s, along)
        start += step
    return best, side, along / total


def door(texel):
    """Dad's door: one thick plank. A canoe, the water it parts, and what is under it.

    The plank lies on its side: its foot is at the left of the sheet.
    """
    strip = STRIPS["door"]
    tall, wide = (strip.right - strip.left) / 512, strip.metres
    along, across = axes(tall, wide, texel)
    height, color, rough = wood(along, across, 270, 0.16)
    color = color * 1.30  # an oiled plank of better wood than the posts
    z, x = along, wide / 2 - across  # as you face the door: up, and right

    def carve(points, width, deep):
        nonlocal height, color
        d, _, _ = line_field(x, z, curve_points(points, 36))
        cut = 1 - smoothstep(width * 0.45, width, d)
        height = height - deep * cut
        color = blend(color, TIMBER_DARK * 0.85, 0.75 * cut)
        lip = np.exp(-(((d - width * 1.25) / (width * 0.35)) ** 2))
        color = blend(color, TIMBER_LIGHT * 1.12, 0.35 * lip)

    # Three registers of different height, divided by raised bands.
    for level, half in ((0.15, 0.030), (0.49, 0.022), (1.43, 0.034), (1.84, 0.030)):
        wobble = 0.006 * np.sin(x * 9 + level * 7)
        band = 1 - smoothstep(half, half + 0.008, np.abs(z - level - wobble))
        height += 0.007 * band
        color = blend(color, TIMBER_LIGHT, 0.35 * band)
    # The canoe as a bird sees it, standing on its stern. From the side, its
    # curve reads as a smile. The hull is hollowed out and crossed by thwarts.
    up = np.clip((z - 0.56) / 0.80, 0, 1)
    half = 0.135 * np.sin(np.pi * up) ** 0.62 * (1 - 0.12 * up)
    middle = 0.012 + 0.018 * np.sin(up * 3.0)
    hollow = 1 - smoothstep(-0.012, 0.004, np.abs(x - middle) - half)
    hollow *= (z > 0.56) & (z < 1.36)
    for seat in (0.80, 1.01, 1.19):
        hollow = hollow * smoothstep(0.012, 0.020, np.abs(z - seat - 0.03 * (x - middle)))
    height -= 0.012 * hollow
    color = blend(color, TIMBER_DARK * 0.85, 0.70 * hollow)
    color = blend(
        color,
        TIMBER_LIGHT * 1.12,
        0.5 * np.exp(-(((np.abs(x - middle) - half - 0.014) / 0.008) ** 2)) * (z > 0.55) * (z < 1.37),
    )
    # The water runs past it in combed lines that part and close again.
    for way in (-1, 1):
        for k in range(4):
            heights = np.linspace(0.535, 1.385, 7)
            swell = np.sin(np.pi * np.clip((heights - 0.53) / 0.86, 0, 1)) ** 0.8 * (0.150 - 0.020 * k)
            points = [(0.012 + way * (0.055 + k * 0.088 + w), h) for w, h in zip(swell, heights)]
            carve([q for q in points if abs(q[0]) < 0.47], 0.015, 0.007)
    # What swims under it: two fish, one after the other.
    for fx, size in ((-0.17, 1.0), (0.24, 0.62)):
        body = [(-0.15, 0.0), (-0.04, 0.055), (0.09, 0.0), (0.16, -0.045)]
        for flip in (-1, 1):
            carve([(fx + px * size, 0.315 + py * size * flip) for px, py in body], 0.017 * size + 0.004, 0.009)
    # Four adze dabs climb away at the top: two large, one small, one very small.
    for px, pz, size in ((-0.27, 1.52, 0.120), (-0.09, 1.555, 0.115), (0.09, 1.59, 0.075), (0.21, 1.625, 0.048)):
        carve([(px, pz), (px + 0.014, pz + size)], size * 0.36, 0.010)
    # Hands have polished the edge that swings.
    worn = smoothstep(0.30, 0.45, x) * np.exp(-(((z - 0.95) / 0.35) ** 2))
    color = blend(color, TIMBER_LIGHT * 1.1, 0.5 * worn)
    color = blend(color, DUST * 0.7, 0.75 * (1 - smoothstep(0.0, 0.14, z)))
    return height, color, rough - 0.22 * worn


def cloth(texel):
    """Half a door curtain of narrow strips, washed indigo and cream."""
    strip = STRIPS["cloth"]
    along, across = axes((strip.right - strip.left) / 512, strip.metres, texel)
    edges = np.array([0.0, 0.105, 0.205, 0.31, 0.415, 0.52])
    which = np.clip(np.searchsorted(edges, across) - 1, 0, 4)
    seam = np.min(np.abs(across[..., None] - edges[1:-1]), -1)
    weave = np.sin(along * 2 * np.pi * 95) * np.sin(across * 2 * np.pi * 95)
    fade = fbm2(along, across, 2, 5, 290, 3)
    pale = blend(COTTON * 0.93, COTTON * 0.78, np.clip(0.4 + fade, 0, 1))
    blue = blend(INDIGO, INDIGO_DEEP, np.clip(0.25 - 0.5 * fade, 0, 0.6))
    color = np.where(np.isin(which, (0, 2, 3))[..., None], blue, pale)
    # One thin cream line inside the widest blue, off centre.
    color = blend(color, pale, 1 - smoothstep(0.006, 0.009, np.abs(across - 0.352)))
    color = blend(color, color * 0.55, 1 - smoothstep(0.0015, 0.004, seam))
    color = blend(color, DUST * 0.8, 0.5 * (1 - smoothstep(0.0, 0.16, along)))
    height = 0.0005 * weave - 0.002 * (1 - smoothstep(0.001, 0.005, seam)) + 0.002 * fade
    return height, color, np.full(along.shape, 0.92)


# --- Sheets --------------------------------------------------------------


BAKED = {
    "thatch_a": lambda texel: thatch(210, 0.30),
    "thatch_b": lambda texel: thatch(220, 0.62),
    "cut": lambda texel: cut_ends(),
    "fringe": lambda texel: fringe(),
    "rope": lambda texel: rope(),
    "mat": lambda texel: mat(),
    "door": lambda texel: as_bundle(STRIPS["door"], *door(texel)),
}
PAINTED = ("wall", "burnished", "ground", "timber", "cloth")


def bake_strips(names, sheets, size, samples):
    """Models each named strip beside the others and bakes them all in one go."""
    texel = size / PERIOD
    low, high = kit.MeshData(), kit.MeshData()
    aside = 0.0
    for name in names:
        strip, bundle = STRIPS[name], BAKED[name](texel)
        wide = (strip.right - strip.left) / SIZE * PERIOD
        x, y = np.meshgrid([0, wide], [0, strip.metres])
        low.faces.append(np.array([[0, 1, 3, 2]]) + low.count)
        corners = [
            (strip.left, strip.bottom),
            (strip.right, strip.bottom),
            (strip.right, strip.top),
            (strip.left, strip.top),
        ]
        low.corner_uvs.append(np.array([corners], float) / SIZE)
        low.positions.append(np.stack([x + aside, y, np.zeros((2, 2))], -1).reshape(-1, 3))
        low.colors.append(np.ones((4, 3)))
        low.roughness.append(np.ones(4))
        low.count += 4
        high.faces += [f + high.count for f in bundle.data.faces]
        high.positions += [p + (aside, 0, 0) for p in bundle.data.positions]
        high.corner_uvs += bundle.data.corner_uvs
        high.colors += bundle.data.colors
        high.roughness += bundle.data.roughness
        high.count += bundle.data.count
        aside += PERIOD + 2.0
    low, high = low.build("strips"), high.build("strands")
    maps = kit.bake(low, high, size, cage=0.12, ao_samples=samples, ao_distance=0.10)
    for obj in (low, high):
        bpy.data.objects.remove(obj)
    for name in names:
        strip = STRIPS[name]
        rows = slice(strip.bottom * size // SIZE, strip.top * size // SIZE)
        columns = slice(strip.left * size // SIZE, strip.right * size // SIZE)
        ao = maps["ao"][rows, columns, :1]
        sheet = sheets[strip.sheet]
        sheet["color"][rows, columns] = np.clip(maps["color"][rows, columns] * (1 - 0.50 * (1 - ao)), 0, 1)
        # The bake is full strength, and at a distance that sparkles.
        normal = (maps["normal"][rows, columns] * 2 - 1) * (0.60, 0.60, 1)
        sheet["normal"][rows, columns] = normal / np.linalg.norm(normal, axis=-1, keepdims=True) * 0.5 + 0.5
        rough = maps["rough"][rows, columns, 1:2]
        if name == "fringe":
            # Nothing behind the leaves had any roughness, so it tells them apart.
            leaf = smoothstep(0.15, 0.60, rough)
            sheet["alpha"][rows, columns] = leaf
            # Leaf colour goes on past the cut, or distant tips would go dark.
            color = sheet["color"][rows, columns]
            color[:] = color * leaf + color[leaf[..., 0] > 0.9].mean(0) * (1 - leaf)
            rough, ao = np.full(rough.shape, 0.80), np.maximum(ao, 0.7)
        sheet["orm"][rows, columns] = np.concatenate([0.35 + 0.65 * ao, rough, 0 * ao], -1)


def make_sheets(size, only=None, old=None, samples=48):
    """Paints and bakes the strips, and returns both sheets' maps by name.

    `only` names the strips to make again; the rest are kept from `old`.
    """
    texel = size / PERIOD
    sheets = old or {
        name: {key: np.zeros((size, size, 3), np.float32) for key in ("color", "normal", "orm")}
        for name in ("earth", "palm")
    }
    sheets["palm"].setdefault("alpha", np.ones((size, size, 1), np.float32))

    def tiling(name, paint):
        return lambda: paint(*axes(PERIOD, STRIPS[name].metres, texel), texel)

    jobs = {
        "wall": (tiling("wall", plaster), {}),
        "burnished": (tiling("burnished", burnished), {}),
        "ground": (tiling("ground", ground), {"wrap_y": True}),
        "timber": (tiling("timber", timber), {"wrap_y": True}),
        "cloth": (lambda: cloth(texel), {}),
    }

    def paint(name):
        make, look = jobs[name]
        strip, maps = STRIPS[name], finish(*make(), texel, **look)
        rows = slice(strip.bottom * size // SIZE, strip.top * size // SIZE)
        columns = slice(strip.left * size // SIZE, strip.right * size // SIZE)
        for key, value in maps.items():
            block = sheets[strip.sheet][key][rows, columns]
            block[:] = value[: block.shape[0], : block.shape[1]]

    wanted = only or STRIPS
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(paint, [n for n in PAINTED if n in wanted]))
    baked = [n for n in BAKED if n in wanted]
    if baked:
        kit.reset()
        bake_strips(baked, sheets, size, samples)
    return sheets


def load_sheets(folder):
    """Reads saved sheets back as linear floats."""
    sheets = {}
    for name in ("earth", "palm"):
        sheets[name] = {}
        for key, image in kit.load_maps(name, folder).items():
            image.colorspace_settings.name = "Non-Color"
            pixels = np.empty(image.size[0] * image.size[1] * 4, np.float32)
            image.pixels.foreach_get(pixels)
            pixels = pixels.reshape(image.size[1], image.size[0], 4)
            value = pixels[:, :, :3].copy()
            if key == "color" and name == "palm":
                sheets[name]["alpha"] = pixels[:, :, 3:].copy()
            if key == "color":
                value = np.where(value <= 0.04045, value / 12.92, ((value + 0.055) / 1.055) ** 2.4)
            sheets[name][key] = value
    return sheets


def save_sheet(name, maps, folder):
    alpha = maps.get("alpha")
    for key in ("color", "normal", "orm"):
        cut = alpha[..., 0] if alpha is not None and key == "color" else None
        kit._save(f"{name}_{key}", maps[key].astype(np.float32), folder, key == "color", cut)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--size", type=int, default=SIZE)
    parser.add_argument("--samples", type=int, default=48, help="occlusion samples in the bake")
    parser.add_argument("--only", nargs="+", choices=sorted(STRIPS), help="repaint these strips, keep the rest")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    start = time.perf_counter()
    for name, maps in make_sheets(
        options.size, options.only, load_sheets(out) if options.only else None, options.samples
    ).items():
        save_sheet(name, maps, out)
    report = {
        "seconds": round(time.perf_counter() - start, 1),
        "size": options.size,
        "texels_per_metre": options.size / PERIOD,
        "strips": {
            name: {"sheet": s.sheet, "texels": [s.left, s.bottom, s.right, s.top], "metres": round(s.metres, 3)}
            for name, s in STRIPS.items()
            if s.sheet in ("earth", "palm")
        },
        "wet": WET,
    }
    with open(os.path.join(out, "surfaces.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps({"surfaces": report["seconds"]}))


if __name__ == "__main__":
    main()
