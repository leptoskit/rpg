"""The spring outlet. Local Z is measured from still water."""

import functools
import json
from pathlib import Path

import numpy as np
import pigment
import strands_atlas
import texture_mips
from place import sources
from place.geometry import Batch

# x, y, half-width, half-length, height, yaw. Offset the third hop away from the bank.
STEPS = (
    (0, 0, 0.327, 0.237, 0.135, 0.33),
    (-0.07, 1.09, 0.271, 0.214, 0.103, -0.28),
    (0.104, 2.156, 0.302, 0.226, 0.123, -0.17),
    (0.157, 3.238, 0.267, 0.206, 0.096, 0.63),
)
# Multipliers on linear base colour and perceptual roughness.
WATER = {"dry": (1, 1), "wet": (0.64, 0.52), "soaked": (0.46, 0.23)}


def scan(cache):
    record = json.loads(sources.MANIFEST.with_name("shore-scans.json").read_text())
    channels = []
    for entry in sources.reviewed(record):
        name = Path(entry["url"])
        file = cache / "scans" / name.stem / name.name
        sources.fetch(file, entry)
        channels.append(texture_mips.pixels(file)[::-1])
    return channels[0][:, :, :3], channels[1][:, :, 0]


# Share of the way from the foot to the crown, and what it is there: distance
# from the middle, and how far out the texel lies. The sunken foot gets few.
FOOT = (0, 0.22, 0.39, 0.48, 0.61, 1)
REACH = (0.91, 1.01, 0.98, 0.907, 0.74, 0)
OUT = (0.2470, 0.2380, 0.1820, 0.1440, 0.1040, 0)
# Colour and normal are 2K, because a stone fills the picture when he crosses.
SIZE = 2048
# The free square between the four stones holds two rows of moss tips.
TIPS = (876, 876, 296, 296)


def surface(i, v, a, pits):
    """Where a point of stone `i` lies, in metres, before the stone is set down."""
    _, _, w, d, h, yaw = STEPS[i]
    r = np.interp(v, FOOT, REACH)
    z = np.interp(v, [0, 0.24, 0.39, 0.5, 0.59, 1], [-0.14, 0, h * 0.69, h * 0.92, h * 0.974, h])
    rim = 1 + 0.07 * np.cos(3 * a + i * 4) + 0.039 * np.sin(5 * a - i) + 0.045 * np.cos(2 * a + 0.3 * i)

    def axis(q):
        return np.sign(q) * abs(q) ** 0.77

    u = r * w * rim * axis(np.cos(a))
    t = r * d * rim * axis(np.sin(a))
    dx = np.cos(yaw) * u - np.sin(yaw) * t
    dy = np.sin(yaw) * u + np.cos(yaw) * t
    return dx, dy, z + pits * (0.014 + 0.081 * r**5) + 0.004 * np.sin(35 * dx + 21 * dy)


def shade(i, v, a, z, broken):
    """How well moss does here: in gaps and clumps above the water, away from the sun, never on top."""
    away = np.clip(0.52 - 0.62 * np.cos(a - 0.9) + 0.42 * np.sin(3 * a + 2.1 * i), 0, 1)
    top = 0.036 + 0.030 * away + 0.014 * broken
    belt = np.clip((z + 0.003) * 90, 0, 1) * np.clip((top - z) * 55, 0, 1) * np.clip((0.43 - v) * 22, 0, 1)
    return belt * np.clip(1.7 * away + 0.75 * broken - 0.55, 0, 1)


@functools.cache
def brokenness():
    noise = pigment.variation((SIZE, SIZE), 31)
    return 0.75 * noise(76) + 0.50 * noise(32) + 0.30 * noise(12) + 0.12 * noise(6)


# From the dead brown base of a cushion to the lit tips of its shoots.
GREENS = np.array([[0.125, 0.112, 0.060], [0.205, 0.215, 0.078], [0.345, 0.365, 0.105], [0.560, 0.565, 0.190]])


def greens(tone):
    x = tone.clip(0, 1) * (len(GREENS) - 1)
    return np.stack([np.interp(x, range(len(GREENS)), GREENS[:, k]) for k in range(3)], axis=-1)


def cushion(i, grow):
    """Thousands of short shoots in layers. Where they stop is where the moss stops."""
    n = len(grow)
    rng = np.random.default_rng(400 + i)
    noise = pigment.variation((n, n), 40 + i)
    y, x = np.indices((n, n), dtype=np.float32)
    clump = 0.6 * noise(34) + 0.5 * noise(16) + 0.25 * noise(8)
    # They hang outward, which on the side of a stone is down.
    field = np.arctan2(y - n / 2, x - n / 2) + 0.55 * noise(38) + 0.35 * noise(14)
    sheet = strands_atlas.Sheet(n, n)
    points = 36
    t = np.linspace(0, 1, points)[None, :]
    for layer in range(7):
        spot = rng.integers(0, n * n, 62000)
        spot = spot[grow.ravel()[spot] > rng.uniform(0.10 + 0.07 * layer, 0.42 + 0.09 * layer, len(spot))]
        start = np.stack((x.ravel()[spot], y.ravel()[spot]), axis=1) + rng.normal(0, 0.5, (len(spot), 2))
        path = strands_atlas.flow(
            rng, field, start, rng.normal(0, 0.8, len(spot)), rng.uniform(5, 15, len(spot)), points
        )
        lit = 0.30 + 0.045 * layer + 0.17 * clump.ravel()[spot] + rng.normal(0, 0.10, len(spot))
        tone = lit[:, None] * (0.62 + 0.62 * t)
        sheet.lay(path, 0.95 * (1 - 0.72 * t), tone, 1.6 * layer + 1.4 * t, shade=0.42, spread=2)
    alpha, tone, light, high = sheet.reduce()
    return alpha, greens(tone * (0.35 + 0.65 * light)), high * alpha


def stone_maps(out, base, disp):
    n = SIZE
    noise = pigment.variation((n, n), 893)
    pores = noise(3.4)
    chips = noise(16) + 0.47 * pores
    grain = base.mean(axis=2)
    stain = noise(140) + 0.6 * noise(54) + 0.3 * noise(22)
    pits = np.clip(noise(6.8) + 0.5 * noise(3.6) - 1.95, 0, 1)
    # The scan's height is smooth. Its grain is in the photograph: what is dark lies low.
    detail = grain - strands_atlas.blur(grain, 9)
    earth = (grain * 0.86 + 0.030 + 0.012 * pores + 0.026 * chips + 0.034 * stain)[:, :, None]
    base = 0.30 * base * [1.0, 0.93, 0.84] + 0.70 * earth * [1.05, 0.925, 0.785]
    base *= 1 - 0.45 * pits[..., None]
    relief = 34 * disp + 9 * detail + 0.30 * noise(16) + 0.05 * pores - 3.6 * pits
    rough = 0.80 + 0.04 * chips
    broken = brokenness()
    y, x = np.indices((n, n)) + 0.5
    for i in range(len(STEPS)):
        cx, cy = 512 + 1024 * (i % 2), 512 + 1024 * (i // 2)
        box = np.s_[cy - 512 : cy + 512, cx - 512 : cx + 512]
        dx, dy = (x[box] - cx) / n, (y[box] - cy) / n
        v = np.interp(np.hypot(dx, dy), OUT[::-1], FOOT[::-1])
        a = np.arctan2(dy, dx)
        _, _, z = surface(i, v, a, disp[box] - 0.5)
        # Water climbs a little into the pores, then the stone is dry.
        line = z + 0.010 * broken[box]
        wet = np.clip((0.034 - line) * 42, 0, 1)
        damp = np.clip((0.066 - line) * 22, 0, 1)
        grow = shade(i, v, a, z, broken[box])
        cover, green, high = cushion(i, grow)
        # A thin olive film goes ahead of the shoots.
        film = (0.75 * strands_atlas.blur(cover, 10) + 0.35 * grow * (0.6 + 0.4 * pores[box])).clip(0, 1)
        rock = base[box] * (1 - 0.32 * damp[..., None]) * (1 - 0.46 * wet[..., None])
        rock *= 1 - film[..., None] * [0.44, 0.36, 0.62]
        green *= 1 - 0.30 * wet[..., None]
        base[box] = rock * (1 - cover[..., None]) + green * cover[..., None]
        relief[box] += 0.9 * high
        rough[box] = (rough[box] - 0.18 * damp - 0.40 * wet) * (1 - cover) + (0.90 - 0.20 * wet) * cover
    alpha = np.ones((n, n))
    x0, y0, w, h = TIPS
    box = np.s_[y0 : y0 + h, x0 : x0 + w]
    alpha[box], base[box], relief[box] = tips(w, h)
    rough[box] = 0.90
    pigment.maps(
        out, "schist", np.dstack((base.clip(0.02, 0.97), alpha)), relief, rough.clip(0.14, 0.96), straight=True
    )


def tips(w, h):
    """Two rows of shoots, tallest at the back, dead brown at the root."""
    rng = np.random.default_rng(12)
    rows = []
    for _ in range(2):
        tall = h // 2
        sheet = strands_atlas.Sheet(w, tall)
        points = 300
        t = np.linspace(0, 1, points)[None, :]
        for layer in range(6):
            count = 62
            x = rng.uniform(6, w - 6, count)
            hill = 0.62 + 0.38 * np.sin(x / 18 + 2 * np.sin(x / 46))
            rise = rng.uniform(0.35, 1.0, count) * hill * (tall - 28)
            lean = rng.normal(0, 0.30, count) * rise
            px = x[:, None] + lean[:, None] * t**1.7 + 1.8 * np.sin(9 * t + x[:, None])
            path = np.stack((px, 3 + rise[:, None] * t), axis=2)
            tone = (0.46 + 0.02 * layer + rng.normal(0, 0.10, count))[:, None] * (0.45 + 0.50 * t)
            sheet.lay(path, 3.6 * (1 - t) ** 0.6 + 0.4, tone, 2 * (layer + t), shade=0.4, spread=4)
        rows.append(sheet.reduce())
    alpha, tone, light, high = (np.vstack(q) for q in zip(*rows, strict=True))
    # Nearly flat: a steep edge would catch a sun that the stone itself does not see.
    return alpha, greens(tone * (0.4 + 0.6 * light)), 0.12 * high


class Stones(Batch):
    """The moss cards come last, and take their light from the stone under them."""

    def __init__(self):
        super().__init__(weld=True)
        self.under = []

    def make(self, name, material, origin=None):
        obj = super().make(name, material, origin)
        if self.under:
            k = len(self.under)
            n = np.empty(3 * len(obj.data.vertices), np.float32)
            obj.data.vertices.foreach_get("normal", n)
            n = n.reshape(-1, 3)
            n[-k:] = self.under
            obj.data.normals_split_custom_set_from_vertices(n)
        return obj


def rocks(level, displacement):
    b = Stones()
    sides = (40, 24, 12)[level]
    for i, (x, y, *_) in enumerate(STEPS):
        a = np.linspace(0, 2 * np.pi, sides + 1)[None, :]
        rows = (
            (0, 0.12, 0.22, 0.28, 0.335, 0.39, 0.44, 0.49, 0.56, 0.68, 0.84, 1),
            (0, 0.22, 0.31, 0.39, 0.48, 0.58, 0.78, 1),
            (0, 0.24, 0.42, 0.58, 1),
        )
        v = np.array(rows[level])[:, None]
        far = np.interp(v, FOOT, OUT)
        uv = np.stack((0.25 + 0.5 * (i % 2) + far * np.cos(a), 0.25 + 0.5 * (i // 2) + far * np.sin(a)), axis=2)
        # Use the scan at the same texel as the pigment. Smooth the middle
        # where repeated landings have worn down the high points.
        col, row = (uv * len(displacement)).astype(int).transpose(2, 0, 1)
        dx, dy, z = surface(i, v, a, displacement[row, col] - 0.5)
        b.grid(np.stack((x + dx, y + dy, z), axis=2), np.ones(3), uv)
    for i in range(len(STEPS)):
        fuzz(b, i, displacement, (190, 40, 0)[level])
    return b


def fuzz(b, i, displacement, count):
    """Shoots that stand off the belt, so its edge is soft against the water."""
    rng = np.random.default_rng(70 + i)
    x, y = STEPS[i][:2]
    a = rng.uniform(0, 2 * np.pi, count * 6)
    v = rng.uniform(0.22, 0.46, count * 6)
    far = np.interp(v, FOOT, OUT)
    px = ((0.25 + 0.5 * (i % 2) + far * np.cos(a)) * len(displacement)).astype(int)
    py = ((0.25 + 0.5 * (i // 2) + far * np.sin(a)) * len(displacement)).astype(int)
    pits = displacement[py, px] - 0.5
    p = np.stack(surface(i, v, a, pits), axis=1)
    e = 0.02
    da = np.stack(surface(i, v, a + e, pits), axis=1) - p
    dv = np.stack(surface(i, v + e, a, pits), axis=1) - p
    da /= np.linalg.norm(da, axis=1, keepdims=True).clip(1e-9)
    n = np.cross(da, dv)
    n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)
    # The same field that the map was painted from, read at this texel.
    grow = shade(i, v, a, p[:, 2], brokenness()[py, px])
    keep = np.flatnonzero(grow > rng.uniform(0.25, 0.70, len(a)))[:count]
    x0, y0, w, h = TIPS
    for k in keep:
        wide, tall = rng.uniform(0.013, 0.024), rng.uniform(0.006, 0.014)
        up = n[k] * rng.uniform(0.3, 0.7) + [0, 0, rng.uniform(0.5, 1.0)] + rng.normal(0, 0.15, 3)
        up /= np.linalg.norm(up)
        root = p[k] - n[k] * 0.002 + [x, y, 0]
        side = da[k] * wide / 2 + n[k] * rng.normal(0, 0.12) * wide
        card = np.array([[root - side, root + side], [root - side + up * tall, root + side + up * tall]])
        u = x0 + rng.uniform(4, w - 104)
        row = y0 + rng.integers(2) * (h // 2)
        # Clear texels above each row keep the roots of the next one out of its tips.
        low, high = row + 4, row + h // 2 - 18
        uv = np.array([[[u, low], [u + 100, low]], [[u, high], [u + 100, high]]]) / SIZE
        b.grid(card, np.array([1.0, 0.97, 0.90]) * rng.uniform(0.45, 1.0), uv)
        light = n[k] + [0, 0, 0.35]
        b.under.extend([light / np.linalg.norm(light)] * 4)
