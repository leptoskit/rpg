"""The silk in a split pod, painted into the pod's own map.

Tufts are laid one over another here, once, instead of in the engine, where every
clear layer is lit again. Only hairs that stand off the outline are cards.
"""

import functools
import math

import numpy as np
import pigment
import strands_atlas

SIZE = 1024
LONG = 0.176
WALL = 0.0024
# Rows of the pod's map, in texels: skin, the inside of each half, torn edge, then stem and seeds.
SKIN = (0, 512)
BOWL = {-1: (516, 724), 1: (728, 936)}
EDGE = (940, 980)
SWATCH = (984, 1024)
OVER = 2


def radius(t):
    return 0.002 + 0.024 * np.sin(np.pi * t) ** 0.78 * (1.13 - 0.24 * t)


# Every clump: centre along and across, half sizes, height above the rim, lay of its fibres.
CLUMPS = {
    -1: (
        (-0.046, 0.000, 0.030, 0.016, -0.0010, 0.15),
        (-0.020, 0.001, 0.027, 0.022, 0.0062, 0.75),
        (0.010, 0.002, 0.026, 0.024, 0.0105, 1.35),
        (0.034, 0.000, 0.028, 0.020, 0.0070, -0.35),
        (0.056, -0.002, 0.020, 0.013, 0.0015, 0.20),
    ),
    1: (
        (-0.030, -0.006, 0.030, 0.015, -0.0050, 0.20),
        (0.000, -0.005, 0.030, 0.019, 0.0040, 0.45),
        (0.026, -0.004, 0.024, 0.018, 0.0025, -0.50),
        (0.048, -0.003, 0.018, 0.012, -0.0045, 0.10),
    ),
}
SEEDS = (
    (-0.052, -0.004, -1, 0.0027),
    (0.037, -0.013, -1, 0.0030),
    (-0.014, -0.013, -1, 0.0026),
    (-0.002, -0.016, -1, 0.0030),
    (-0.040, -0.008, 1, 0.0027),
    (0.043, -0.009, 1, 0.0026),
)


def mound(clumps, x, y, floor):
    """Overlapping soft domes, joined without a crease."""
    total = np.zeros(np.broadcast(x, y).shape)
    for cx, cy, rx, ry, top, lay in clumps:
        c, s = math.cos(lay * 0.4), math.sin(lay * 0.4)
        u, v = x - cx, y - cy
        d = ((u * c + v * s) / rx) ** 2 + ((v * c - u * s) / ry) ** 2
        ripple = 0.0011 * np.sin(210 * (u * s + v * c) + 9 * lay) + 0.0008 * np.sin(330 * (u * c - v * s))
        z = top - floor + ripple
        total = total + np.exp((z * np.exp(-0.72 * d) - 0.010 * np.clip(d - 1.1, 0, 4)) / 0.0045)
    return floor + 0.0045 * np.log(total)


def surface(side, x, y):
    return mound(CLUMPS[side], x, y, -0.020)


HOLLOW = np.array([0.50, 0.395, 0.28])
# What the deepest tufts lose to the ones piled on them. Blue goes first.
BURIED = np.array([0.30, 0.40, 0.52])


def shade_by(value):
    return HOLLOW + (1 - HOLLOW) * np.clip(value, 0, 1)[..., None]


def slope(height, x, y, e=0.0012):
    gx = (height(x + e, y) - height(x - e, y)) / (2 * e)
    gy = (height(x, y + e) - height(x, y - e)) / (2 * e)
    n = np.stack([-gx, -gy, np.ones_like(gx)], axis=-1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def wall(x):
    """Half the width of the bowl, inside its shell."""
    t = (np.asarray(x) + 0.090) / LONG
    return np.where((t > 0.02) & (t < 0.98), np.maximum(radius(t.clip(0, 1)) - WALL, 0.0004), 0.0004)


def light(side, x, y, floor=-1.0):
    """What reaches the wool: more on a crest than in a fold."""
    z = np.maximum(surface(side, x, y), floor)
    ring = sum(surface(side, x + 0.009 * math.cos(a), y + 0.009 * math.sin(a)) for a in np.arange(6) * math.tau / 6)
    return shade_by(0.60 + (z + 0.002) * 24 + (z - ring / 6) * 250)


def across(q):
    """Row of the strip, as a share, for a share of the way from the middle to the wall."""
    q = np.clip(q, -1, 1)
    # More texels for the steep sides.
    return 0.5 + 0.20 * q + 0.60 / math.pi * np.arcsin(q)


class Bowl:
    """The inside of one half, seen from straight above, at twice its final size."""

    def __init__(self, side, pale, dents):
        h, w = OVER * len(pale), OVER * SIZE
        q = np.linspace(-1, 1, 801)
        q = np.interp((np.arange(h) + 0.5) / h, across(q), q)
        self.x, q = np.meshgrid((np.arange(w) + 0.5) / w * LONG - 0.090, q)
        self.y = q * wall(self.x)
        floor = -np.sqrt(np.maximum(wall(self.x) ** 2 - self.y**2, 0))
        self.light = light(side, self.x, self.y, floor).astype(np.float32)
        deep = np.clip(1 + floor / 0.026, 0, 1)
        self.colour = np.kron(pale, np.ones((OVER, OVER, 1))) * (0.62 + 0.38 * deep**0.7)[..., None]
        self.fibre = np.kron(dents, np.ones((OVER, OVER)))
        # Where the heap stands clear of the wall there is wool, whether or not a tuft lands there.
        noise = pigment.variation((h, w), 500 + side)
        rise = (surface(side, self.x, self.y) - floor) / 0.004
        rise = rise + 0.35 * noise(34) + 0.25 * noise(9)
        self.pack = np.clip(rise - 0.5, 0, 1)
        # It thins out where the heap meets the wall.
        self.thin = np.clip(1.1 + 0.8 * rise, 0, 1).astype(np.float32)
        dark = strands_atlas.silk(0.60 + 0.04 * noise(5), np.full((h, w), 0.25)) * self.light
        self.colour += (dark - self.colour) * self.pack[..., None]
        self.bulk = np.zeros((h, w), np.float32)

    def lay(self, cell, x, y, long, wide, turn, low, thick):
        """Blend one cell of the strand atlas over what is there, and shade what it covers."""
        reach = 0.5 * math.hypot(long, wide)
        near = (abs(self.x[0] - x) < reach).nonzero()[0]
        rows = (abs(self.y - y).min(axis=1) < reach).nonzero()[0]
        box = np.s_[rows[0] : rows[-1] + 1, near[0] : near[-1] + 1]
        dx, dy = self.x[box] - x, self.y[box] - y
        c, s = math.cos(turn), math.sin(turn)
        u, v = (dx * c + dy * s) / long + 0.5, (dy * c - dx * s) / wide + 0.5
        x0, y0, w, h = cell
        i, j = u.clip(0, 1) * (w - 2) + x0, v.clip(0, 1) * (h - 2) + y0
        a, b = i.astype(int), j.astype(int)
        i, j = (i - a)[..., None], (j - b)[..., None]
        ink = strands()
        got = (ink[b, a] * (1 - i) + ink[b, a + 1] * i) * (1 - j) + (
            ink[b + 1, a] * (1 - i) + ink[b + 1, a + 1] * i
        ) * j
        # The atlas holds colour already weighted by its cover.
        held = ((u > 0) & (u < 1) & (v > 0) & (v < 1)) * self.thin[box]
        cover = got[..., 0] * held
        shade = strands_atlas.blur(cover, 5)
        tint = self.light[box] * (1 - 0.7 * low * BURIED)
        under = self.colour[box] * (1 - 0.30 * shade)[..., None]
        self.colour[box] = under * (1 - cover)[..., None] + got[..., 1:4] * tint * held[..., None]
        self.fibre[box] = self.fibre[box] * (1 - cover) + got[..., 4] * held
        self.bulk[box] += thick * shade


@functools.cache
def strands():
    alpha, tone, clear, height = strands_atlas.fields()
    return np.dstack((alpha, strands_atlas.silk(tone, clear) * alpha[..., None], height * alpha)).astype(np.float32)


def heap(side, pale, dents):
    """Low tufts first, then smaller ones that stand up, then a few loose hairs."""
    rng = np.random.default_rng(50 + side)
    b = Bowl(side, pale, dents)
    clumps = CLUMPS[side]
    share = np.array([c[2] * c[3] for c in clumps])
    count = 130
    for k in range(count):
        late = k / count
        cx, cy, rx, ry, _, lay = clumps[rng.choice(len(clumps), p=share / share.sum())]
        a, r = rng.uniform(0, math.tau), math.sqrt(rng.uniform(0, 1))
        x, y = cx + r * rx * math.cos(a), cy + r * ry * math.sin(a)
        size = rng.uniform(0.021, 0.034) * (1.10 - 0.42 * late)
        room = max(float(wall(x)) - 0.34 * size, 0.0)
        y = float(np.clip(y, -room, room))
        thick = 0.0010 + 0.0008 * late
        if k % 7 == 3:
            cell = strands_atlas.TRAILS[k % 4]
            b.lay(cell, x, y, 1.9 * size, 0.48 * size, lay + rng.normal(0, 0.6), 1 - late, thick)
        else:
            cells = strands_atlas.TUFTS if k % 6 else strands_atlas.VEILS
            b.lay(cells[rng.integers(len(cells))], x, y, size, size, rng.uniform(0, math.tau), 1 - late, thick)
    for x, y, at, size in SEEDS:
        if at == side:
            # Each seed sits in a small dark nest.
            near = np.exp(-((np.hypot(b.x - x, b.y - y) / (1.2 * size)) ** 4))
            b.colour *= 1 - near[..., None] * [0.30, 0.38, 0.46]
    return b


def bowls(pale, dents):
    """Colour, relief in texels, and roughness of both halves. Then the heap that the mesh follows."""
    painted, heaps = {}, []
    for side in (-1, 1):
        rows = slice(*BOWL[side])
        b = heap(side, pale[rows], dents[rows])
        n = rows.stop - rows.start

        def half(a, n=n):
            return a.reshape(n, OVER, SIZE, OVER, *a.shape[2:]).mean(axis=(1, 3))

        # The mesh takes the broad lumps and the normals take the rest, softly: silk has no hard side.
        soft = strands_atlas.blur(b.bulk, 40)
        soft = 0.0030 * b.pack * np.clip(soft / np.percentile(soft, 98), 0, 1) ** 1.5
        rest = strands_atlas.blur(b.bulk, 4) - strands_atlas.blur(b.bulk, 30)
        warm = b.colour * (1 + b.pack[..., None] * [0.14, 0.10, 0.03])
        painted[side] = half(warm), half(0.09 * b.fibre + 0.10 * rest * SIZE / LONG), half(0.74 + 0.20 * b.pack)
        heaps.append(strands_atlas.blur(soft, 12)[4::8, 4::8])
    return painted, np.array(heaps, np.float32)


def heaped(heaps):
    """Height of the wool over the rim, tufts included, as a function of side, x and y."""

    def top(side, x, y):
        grid = heaps[(side + 1) // 2]
        x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
        j = ((x + 0.090) / LONG * grid.shape[1] - 0.5).clip(0, grid.shape[1] - 1.001)
        i = (across(y / wall(x)) * grid.shape[0] - 0.5).clip(0, grid.shape[0] - 1.001)
        a, b = i.astype(int), j.astype(int)
        i, j = i - a, j - b
        high = (grid[a, b] * (1 - j) + grid[a, b + 1] * j) * (1 - i) + (
            grid[a + 1, b] * (1 - j) + grid[a + 1, b + 1] * j
        ) * i
        return surface(side, x, y) + high

    return top
