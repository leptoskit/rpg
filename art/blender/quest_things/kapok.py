"""A dry silk-cotton fruit, split along its length by a kick, and its floss."""

import math

import numpy as np
import pigment
import strands_atlas
from place.geometry import Batch

LONG = 0.176
WALL = 0.0024
SEAMS = 5
# Rows of the pod's map, as shares, that hold the packed wool under the tufts.
FELT = (0.735, 0.87)


def radius(t):
    return 0.002 + 0.024 * np.sin(np.pi * t) ** 0.78 * (1.13 - 0.24 * t)


def hull():
    # Sparse points in the same glTF axes as the visual. The stem never
    # props up the rolling pod.
    return [
        [LONG * t - 0.09, radius(t) * math.sin(a), radius(t) * math.cos(a)]
        for t in (0, 0.195, 0.47, 0.75, 1)
        for a in np.arange(8) * math.tau / 8
    ]


def twist(t):
    return 0.14 * np.sin(3.9 * t)


def seam(t, a):
    """Angle to the nearest of the five seams, in radians."""
    step = math.tau / SEAMS
    return (a - 0.35 - twist(t) + step / 2) % step - step / 2


def maps(out):
    """Skin, lining, torn edge, stem and seed. U runs from the tip to the stem."""
    n = 1024
    y, x = (np.indices((n, n), dtype=np.float32) + 0.5) / n
    noise = pigment.variation((n, n), 411)
    grain = noise(150, 2.4) + 0.7 * noise(64, 1.5) + 0.5 * noise(260, 6)
    fine = noise(24, 1.1)
    blot = noise(74, 38) + 0.6 * noise(27, 15) + 0.35 * noise(9, 6)
    pore = noise(5, 2.2)
    # Dry skin, wrinkled along the fruit. The seams stand proud and wear pale.
    d = seam(x, y / 0.60 * math.tau) / 0.075
    keel = np.exp(-(d**2))
    gutter = np.exp(-(((abs(d) - 1.7) / 0.7) ** 2))
    dark = np.clip(0.46 + 0.17 * blot + 0.13 * noise(16, 5) + 0.10 * noise(5, 3), 0, 1)
    speck = np.clip(noise(3.5, 2.5) - 1.75, 0, 1)
    wear = np.clip(keel * (0.62 + 0.25 * noise(40, 9)) + 0.24 * np.clip(noise(90, 30) - 0.7, 0, 1), 0, 1)
    skin = np.array([0.640, 0.440, 0.262]) * (1 - dark[..., None]) + np.array([0.400, 0.262, 0.155]) * dark[..., None]
    scuff = 0.6 * noise(11, 7) + 0.5 * noise(4, 3) + 0.4 * noise(3, 17)
    skin += (0.015 * grain + 0.012 * fine + 0.026 * scuff)[..., None] * [1.0, 0.76, 0.52]
    skin += wear[..., None] * [0.22, 0.175, 0.115] - gutter[..., None] * [0.17, 0.125, 0.085]
    crack = np.clip(noise(120, 1.8) + 0.5 * noise(33, 1.4) - 1.75, 0, 1)
    skin *= 1 - 0.55 * crack[..., None] - 0.45 * speck[..., None]
    dust = np.clip(0.5 * noise(48, 40) + 0.4 * pore - 0.62, 0, 1)
    skin += dust[..., None] * (np.array([0.60, 0.40, 0.27]) - skin) * 0.6
    height = (
        0.40 * grain + 0.20 * fine + 0.25 * pore + 0.42 * scuff + 3.4 * keel - 2.0 * gutter - 2.4 * crack + 0.6 * blot
    )
    rough = 0.70 + 0.045 * blot + 0.05 * scuff - 0.10 * keel + 0.22 * dust + 0.02 * fine
    # The lining is papery fibre that runs the length of the fruit.
    fibre = 0.8 * noise(190, 1.6) + 0.6 * noise(85, 2.6) + 0.5 * noise(30, 1.1)
    pale = np.array([0.80, 0.700, 0.545]) + (0.042 * fibre + 0.030 * blot)[..., None] * [0.9, 1, 1.05]
    ends = np.clip(abs(x - 0.5) * 2 - 0.62, 0, 1)[..., None]
    pale = pale * (1 - 0.7 * ends) + ends * 0.7 * np.array([0.60, 0.455, 0.30])
    split = np.clip(noise(140, 1.7) - 1.35, 0, 1)
    pale *= 1 - 0.45 * split[..., None]
    inner = (y > 0.61) & (y < 0.735)
    torn = (y >= 0.87) & (y < 0.94)
    ragged = noise(9, 3) + 0.6 * noise(3, 1.4)
    edge = np.array([0.70, 0.56, 0.385]) + (0.055 * fibre + 0.06 * ragged)[..., None]
    swatch = y >= 0.94
    seeds = swatch & (x > 0.55)
    seed = np.array([0.150, 0.118, 0.092]) + (0.022 * pore + 0.02 * blot)[..., None]
    stem = np.array([0.42, 0.29, 0.185]) + (0.05 * noise(3, 20) + 0.04 * blot)[..., None]
    for where, rgb, h, r in (
        (inner, pale, 0.30 * fibre - 1.1 * split, 0.72 + 0.03 * blot),
        (torn, edge, 0.9 * ragged + 0.6 * fibre, 0.86 + 0.02 * ragged),
        (swatch & ~seeds, stem, 0.9 * noise(3, 20), 0.74 + 0.03 * blot),
        (seeds, seed, 0.35 * pore, 0.34 + 0.05 * blot),
    ):
        skin[where], height[where], rough[where] = rgb[where], h[where], r[where]
    y0, y1 = (int(v * n) for v in FELT)
    skin[y0:y1], height[y0:y1], rough[y0:y1] = strands_atlas.felt(n, y1 - y0)
    skin[..., 1] = np.minimum(skin[..., 1], skin[..., 0])
    skin[..., 2] = np.minimum(skin[..., 2], skin[..., 1])
    pigment.maps(out, "pod", skin.clip(0.03, 0.97), height, rough.clip(0.2, 0.96))


def section(t, a, lift=0.0):
    """The outer skin at a share of the length and an angle, in metres."""
    keel = np.exp(-((seam(t, a) / 0.13) ** 2))
    r = radius(t) * (1 + 0.085 * keel * np.sin(np.pi * t) ** 0.5 + 0.012 * np.sin(3 * a + 5 * t)) - lift
    r = np.maximum(r, 0.0006)
    bow = 0.0022 * np.sin(4 * t)
    return np.stack(np.broadcast_arrays(t * LONG - 0.090, bow + r * np.cos(a), r * np.sin(a)), axis=-1)


# Roll towards the finder, turn, and move each half. X runs along the fruit.
HALVES = {
    -1: {"roll": -0.16, "yaw": 0.12, "move": (0.004, -0.036), "from": math.pi},
    1: {"roll": -0.52, "yaw": 0.00, "move": (-0.010, 0.028), "from": 0.0},
}


def pose(side, p):
    """From a half that opens upward to where it came to rest on the ground."""
    h = HALVES[side]
    c, s = math.cos(-h["roll"]), math.sin(-h["roll"])
    p = np.asarray(p) @ np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
    c, s = math.cos(h["yaw"]), math.sin(h["yaw"])
    return p @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])


def drop(side):
    a, t = np.meshgrid(np.linspace(math.pi, math.tau, 40), np.linspace(0, 1, 40))
    return -0.0296 - pose(side, section(t, a))[..., 2].min()


def place(side, p):
    return pose(side, p) + [*HALVES[side]["move"], drop(side)]


def stalk(b, points, lod):
    b.tube(points, [0.0021, 0.0021, 0.0023, 0.0033], [1, 1, 1], (9, 6, 4)[lod], rough=0.08)
    k = len(points) * ((9, 6, 4)[lod] + 1) + 2
    uv = np.array(b.uv[-k:])
    uv = (uv - uv.min(axis=0)) / np.ptp(uv, axis=0).clip(1e-9)
    b.uv[-k:] = uv * [0.44, 0.036] + [0.03, 0.952]


def shell(lod, split=False):
    b = Batch(weld=True)
    rows = ((25, 15, 8) if split else (36, 20, 9))[lod]
    t = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, rows)) * 1.0)[:, None]
    t = 0.45 * t + 0.55 * np.linspace(0, 1, rows)[:, None]
    end = np.array([LONG - 0.090, 0.0022 * math.sin(4), 0])
    stem = np.array(
        [end - [0.004, 0, 0], end + [0.006, 0, 0.0004], end + [0.011, 0.0006, 0.0010], end + [0.0145, 0.001, 0.0018]]
    )
    if not split:
        a = np.linspace(0, math.tau, (31, 19, 9)[lod])[None, :]
        b.grid(section(t, a), [1, 1, 1], np.stack(np.broadcast_arrays(t, a / math.tau * 0.60), axis=2))
        stalk(b, stem, lod)
        return b
    for side in (-1, 1):
        base = HALVES[side]["from"]

        def skin_angle(a, base=base):
            # Each half shows the other side of the same whole fruit.
            return (a + base) % math.tau

        cols = (10, 7, 4)[lod]
        jag = 0.030 * np.sin(23 * t + side) + 0.022 * np.sin(57 * t + 2 * side) + 0.016 * np.sin(131 * t)
        near, far = math.pi + 0.04 + jag, math.tau - 0.04 + jag[::-1] * 0.9
        q = np.linspace(0, 1, cols)[None, :]
        a = near + (far - near) * q
        real = skin_angle(a)
        keel = np.exp(-((seam(t, real) / 0.13) ** 2)) * np.sin(np.pi * t) ** 0.5
        p = section(t, a)
        v = (skin_angle(near) + (far - near) * q) / math.tau * 0.60
        b.grid(place(side, p), np.ones(3), np.stack(np.broadcast_arrays(t, v % 0.6001), axis=2))
        thick = WALL * np.minimum(1, 14 * np.minimum(t, 1 - t) + 0.12)
        cols = (7, 5, 3)[lod]
        q = np.linspace(0, 1, cols)[None, :]
        lining = section(t, near + (far - near) * q, thick)
        # Shade gathers in the bowl; the wall near the rim sees the sky.
        deep = np.clip(1 + lining[..., 2:] / 0.026, 0, 1)
        b.grid(
            place(side, lining)[:, ::-1],
            0.62 + 0.38 * deep[:, ::-1] ** 0.7,
            np.stack(np.broadcast_arrays(t, 0.618 + 0.110 * q[:, ::-1]), axis=2),
        )
        for k in (0, -1):
            out, back = p[:, k], lining[:, k]
            crest = (out + back) / 2 + [0, 0, 0.0009]
            strip = np.stack([out, crest, back], axis=1)
            if k == 0:
                strip = strip[:, ::-1]
            band = np.stack(np.broadcast_arrays(t, 0.882 + 0.046 * np.linspace(0, 1, 3)[None, :]), axis=2)
            b.grid(place(side, strip), np.ones(3), band)
        del keel
        if side < 0 or lod == 0:
            stalk(b, place(side, stem), lod)
    for x, y, side, size in SEEDS[:: (1, 1, 2)[lod]]:
        z = surface(side, np.array([x]), np.array([y]))[0] + size * 0.95
        seed(b, place(side, np.array([[x, y, z]]))[0], size, lod)
    return b


def seed(b, centre, size, lod):
    u = np.linspace(0, math.tau, (12, 7, 5)[lod])[None, :]
    v = np.linspace(0, math.pi, (7, 5, 4)[lod])[:, None]
    p = np.stack(np.broadcast_arrays(np.sin(v) * np.cos(u), np.sin(v) * np.sin(u), 0.9 * np.cos(v)), axis=2)
    uv = np.stack(np.broadcast_arrays(0.6 + 0.35 * u / math.tau, 0.95 + 0.035 * v / math.pi), axis=2)
    b.grid((centre + p * size)[::-1], np.ones(3), uv[::-1])


# Every clump: centre along and across, half sizes, height above the rim, lay of its fibres.
CLUMPS = {
    -1: (
        (-0.046, 0.000, 0.030, 0.016, -0.0010, 0.15),
        (-0.020, 0.001, 0.027, 0.022, 0.0062, 0.75),
        (0.010, 0.004, 0.025, 0.024, 0.0135, 1.35),
        (0.034, 0.000, 0.028, 0.020, 0.0080, -0.35),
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
        total = total + np.exp((z * np.exp(-0.72 * d) - 0.010 * np.clip(d - 1.1, 0, 4)) / 0.0032)
    return floor + 0.0032 * np.log(total)


def surface(side, x, y):
    return mound(CLUMPS[side], x, y, -0.020)


class Groom(Batch):
    """Fibre cards which borrow the light of the clump they lie on."""

    def __init__(self):
        super().__init__()
        self.n = []
        self.move = np.asarray
        self.wall = None

    def patch(self, p, normal, tint, uv):
        p, normal = np.array(p, float), np.broadcast_to(normal, np.shape(p))
        if self.wall is not None:
            # Silk that crosses the lip lies over it. It never cuts the shell.
            past = abs(p[..., 1]) - self.wall(p[..., 0])
            over = past > -0.0012
            p[..., 2] = np.where(over, np.maximum(p[..., 2], 0.0016 - 0.75 * past.clip(0)), p[..., 2])
        # A face must turn the way its light does, or it is lit from behind.
        turn = np.cross(np.diff(p, axis=1)[:-1], np.diff(p, axis=0)[:, :-1])
        if (turn * normal[:-1, :-1]).sum() < 0:
            tint = np.broadcast_to(tint, p.shape)[:, ::-1]
            p, normal, uv = p[:, ::-1], normal[:, ::-1], np.asarray(uv)[:, ::-1]
        zero = self.move(np.zeros((1, 3)))
        self.grid(self.move(p), tint, uv)
        self.n.extend((self.move(normal.reshape(-1, 3)) - zero).tolist())

    def make(self, name, material, origin=None):
        obj = super().make(name, material, origin)
        n = np.array(self.n)
        n /= np.linalg.norm(n, axis=1, keepdims=True).clip(1e-9)
        obj.data.normals_split_custom_set_from_vertices(n)
        return obj

    def ribbon(self, path, normal, width, cell, tint, flip=False):
        """A strip of fibre along `path`. `normal` is the clump's own at each point."""
        path, normal = np.asarray(path), np.asarray(normal)
        along = np.gradient(path, axis=0)
        across = np.cross(normal, along)
        across /= np.linalg.norm(across, axis=1, keepdims=True).clip(1e-9)
        half = np.broadcast_to(width, len(path))[:, None] / 2
        p = np.stack([path - across * half, path + across * half], axis=1)
        x, y, w, h = cell
        u = np.linspace(x + 0.5, x + w - 0.5, len(path))[:, None]
        v = np.array([y + 0.5, y + h - 0.5])[None, :: -1 if flip else 1]
        self.patch(p, normal[:, None], tint, np.stack(np.broadcast_arrays(u, v), axis=2) / strands_atlas.SIZE)

    def pat(self, bed, x, y, size, turn, cell, tint, *, lift=0.0008, puff=0.002, tilt=0.0, n=4):
        """A soft tuft laid on `bed`: swollen in the middle, and lifted at one side by `tilt`."""
        q = np.linspace(-0.5, 0.5, n)
        u, v = np.meshgrid(q, q)
        c, s = math.cos(turn), math.sin(turn)
        px, py = x + (u * c - v * s) * size, y + (u * s + v * c) * size
        dome = (1 - 4 * u * u) * (1 - 4 * v * v)
        z = bed(px, py) + lift + puff * dome + tilt * (u + 0.5) * size
        normal = slope(bed, px, py) + 0.45 * np.stack((u * c - v * s, u * s + v * c, np.zeros_like(u)), axis=-1)
        x0, y0, w, h = cell
        uv = np.stack((x0 + 0.5 + (u + 0.5) * (w - 1), y0 + 0.5 + (v + 0.5) * (h - 1)), axis=2) / strands_atlas.SIZE
        self.patch(np.stack((px, py, z), axis=2), normal, tint(px, py) if callable(tint) else tint, uv)


def slope(height, x, y, e=0.0012):
    gx = (height(x + e, y) - height(x - e, y)) / (2 * e)
    gy = (height(x, y + e) - height(x, y - e)) / (2 * e)
    n = np.stack([-gx, -gy, np.ones_like(gx)], axis=-1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


HOLLOW = np.array([0.50, 0.395, 0.28])
# What the deepest tufts lose to the ones piled on them. Blue goes first.
BURIED = np.array([0.30, 0.40, 0.52])


def shade_by(value):
    return HOLLOW + (1 - HOLLOW) * np.clip(value, 0, 1)[..., None]


def pick(rng, items):
    return items[rng.integers(len(items))]


def spring(b, rng, clumps, bed, count, length, reach):
    """Hairs that leave the mass and sag: the first thing low sun finds."""
    for k in range(count):
        cx, cy, rx, ry, _, _ = clumps[k % len(clumps)]
        a = rng.uniform(0, math.tau)
        r = rng.uniform(*reach)
        x, y = cx + r * rx * math.cos(a), cy + r * ry * math.sin(a)
        n = slope(bed, np.array([x]), np.array([y]))[0]
        heading = a + rng.normal(0, 0.8)
        way = n * rng.uniform(0.3, 1.0) + [math.cos(heading) * 0.9, math.sin(heading) * 0.9, 0]
        way /= np.linalg.norm(way)
        long = rng.uniform(*length)
        s = np.linspace(0, 1, 4)[:, None]
        path = [x, y, float(bed(np.array([x]), np.array([y]))[0]) - 0.0010] + way * long * s
        path = path - np.array([0, 0, 1]) * long * rng.uniform(0.2, 0.6) * s**2
        light = n * 0.6 + way * 0.25 + [0, 0, 0.35]
        light = np.broadcast_to(light / np.linalg.norm(light), path.shape)
        b.ribbon(path, light, long * 0.5, pick(rng, strands_atlas.SPRAYS), np.ones(3), rng.random() < 0.5)


def floss(lod):
    """Wool in both halves: a packed bed for the pod's own draw, and the soft tufts over it."""
    under, b = Groom(), Groom()
    for side in (-1, 1):
        rng = np.random.default_rng(50 + side)
        clumps = CLUMPS[side]

        def wall(x):
            t = (np.asarray(x) + 0.090) / LONG
            return np.where((t > 0.02) & (t < 0.98), radius(t.clip(0, 1)) - WALL, 0.0004)

        def bed(x, y, side=side, wall=wall):
            # The ends of the bowl show bare wall. Past the lip there is only the lip.
            x, y = np.asarray(x, float), np.asarray(y, float)
            bowl = -np.sqrt(np.maximum(wall(x) ** 2 - y**2, 0))
            return np.where(abs(y) < wall(x), np.maximum(surface(side, x, y), bowl), 0.0)

        def light(x, y, side=side):
            z = surface(side, x, y)
            around = sum(
                surface(side, x + 0.009 * math.cos(a), y + 0.009 * math.sin(a)) for a in np.arange(6) * math.tau / 6
            )
            return shade_by(0.52 + (z + 0.002) * 26 + (z - around / 6) * 420)

        under.move = b.move = lambda p, side=side: place(side, p)
        m, n = ((19, 9), (11, 6), (7, 4))[lod]

        # The wool ends where it meets the wall, so no skirt of it shows.
        def edges(x, side=side, wall=wall):
            across = np.linspace(-0.97, 0.97, 241)[None, :] * wall(x)
            proud = surface(side, x, across) > -np.sqrt(np.maximum(wall(x) ** 2 - across**2, 0)) + 0.0002
            row = np.arange(len(x))
            return (
                proud.sum(axis=1) > 6,
                across[row, proud.argmax(axis=1)],
                across[row, 240 - proud[:, ::-1].argmax(axis=1)],
            )

        x = np.linspace(-0.080, 0.080, 321)[:, None]
        filled = x[edges(x)[0]]
        x = np.linspace(filled.min(), filled.max(), m)[:, None]
        _, low, high = edges(x)
        y = low[:, None] + (high - low)[:, None] * np.linspace(0, 1, n)[None, :]
        x = np.broadcast_to(x, y.shape)
        z = np.maximum(surface(side, x, y), -np.sqrt(np.maximum(wall(x) ** 2 - y**2, 0)) - 0.0006)
        v = FELT[0] + 0.004 + (FELT[1] - FELT[0] - 0.008) * (0.5 + side * y / 0.054)
        under.patch(
            np.stack([x, y, z], axis=2),
            slope(bed, x, y),
            light(x, y) * (1 - (1.0, 0.8, 0.2)[lod] * BURIED),
            np.stack([0.5 + x / 0.170, v], axis=2),
        )
        b.wall = wall
        share = np.array([c[2] * c[3] for c in clumps])
        # Low tufts first, then the ones that stand up: later cards blend over earlier ones.
        for k in range((52, 16, 13)[lod]):
            cx, cy, rx, ry, _, _ = clumps[rng.choice(len(clumps), p=share / share.sum())]
            a, r = rng.uniform(0, math.tau), math.sqrt(rng.uniform(0, 0.9))
            x0, y0 = cx + r * rx * math.cos(a), cy + r * ry * math.sin(a)
            size = rng.uniform(0.020, 0.034) * (1.0, 1.15, 1.5)[lod]
            room = max(float(wall(x0)) - 0.32 * size, 0.0)
            y0 = float(np.clip(y0, -room, room))
            if lod == 0 and any(at == side and math.hypot(x0 - sx, y0 - sy) < 0.34 * size for sx, sy, at, _ in SEEDS):
                continue
            late = k / (52, 16, 13)[lod]
            b.pat(
                bed,
                x0,
                y0,
                size,
                rng.uniform(0, math.tau),
                pick(rng, strands_atlas.TUFTS if k % 5 else strands_atlas.VEILS),
                lambda x, y, low=1 - late, light=light: light(x, y) * (1 - 0.7 * low * BURIED),
                lift=0.0004 + 0.0016 * late,
                puff=rng.uniform(0.001, 0.0045),
                tilt=rng.uniform(0, 0.30) * late,
                n=(4, 3, 2)[lod],
            )
        for k in range((5, 2, 0)[lod]):
            cx, cy, rx, ry, _, lay = clumps[k % len(clumps)]
            long = rng.uniform(0.034, 0.056)
            g = lay + rng.normal(0, 0.5) + rng.normal(0, 0.8) * np.linspace(-0.3, 1, 6)
            x = cx - 0.45 * long * math.cos(lay) + np.r_[0, np.cumsum(np.cos(g[1:]))] * long / 5
            y = (
                cy
                + rng.normal(0, 0.35) * ry
                - 0.45 * long * math.sin(lay)
                + np.r_[0, np.cumsum(np.sin(g[1:]))] * long / 5
            )
            path = np.stack([x, y, bed(x, y) + 0.0022 + 0.0030 * np.sin(np.pi * np.linspace(0.1, 0.9, 6))], axis=1)
            b.ribbon(
                path,
                slope(bed, x, y),
                0.25 * long,
                pick(rng, strands_atlas.TRAILS),
                light(x, y)[:, None],
                rng.random() < 0.5,
            )
        spring(b, rng, clumps, bed, (30, 9, 0)[lod], (0.014, 0.030), (0.35, 1.12))
        if side > 0 and lod < 2:
            # A tuft the wind pulled out, caught on the torn lip.
            at = 0.048
            lip = float(wall(at))
            for k in range((5, 2)[lod]):
                b.pat(
                    bed,
                    at + rng.normal(0, 0.006),
                    lip + rng.normal(0, 0.003),
                    rng.uniform(0.010, 0.018),
                    rng.uniform(0, math.tau),
                    strands_atlas.TUFTS[(3, 2, 7, 6, 3)[k]],
                    np.full(3, rng.uniform(0.88, 1)),
                    lift=0.0006 + 0.0005 * k,
                    puff=0.002,
                    tilt=0.04 * k,
                )
            spring(b, rng, ((at, lip, 0.010, 0.004, 0, 0),), bed, (8, 3)[lod], (0.012, 0.024), (0.2, 1.0))
    return under, b


# Loose silk on the ground: where, which way it trails, length, and how full it is.
LOOSE = (
    (0.012, 0.050, 0.35, 0.036, 0.7),
    (0.060, 0.088, 1.1, 0.026, 0.4),
    (0.082, 0.038, -0.3, 0.020, 0.3),
    (0.104, 0.112, 0.7, 0.044, 1.0),
    (0.176, 0.124, 0.1, 0.024, 0.4),
    (0.150, 0.176, 0.9, 0.032, 0.6),
)


def tufts(lod):
    """Pulled wisps that lie where the wind dropped them."""
    b = Groom()
    for i, (px, py, lay, long, full) in enumerate(LOOSE):
        rng = np.random.default_rng(900 + i)
        b.move = lambda p, px=px, py=py: np.asarray(p) + [px, py, 0]
        top = 0.0070 * full**0.5
        c, s = math.cos(lay), math.sin(lay)

        def bed(x, y, c=c, s=s, long=long, top=top):
            u, v = np.asarray(x) * c + np.asarray(y) * s, np.asarray(y) * c - np.asarray(x) * s
            return 0.0006 + top * np.exp(-((u / (0.34 * long)) ** 2) - (v / (0.20 * long)) ** 2)

        # It thins from its heart to the tail that was pulled away.
        count = (6, 4, 2)[lod]
        for k in range(count):
            f = k / count
            size = long * (0.56 - 0.24 * f) * rng.uniform(0.85, 1.15)
            far = long * (f - 0.25) * 0.75
            b.pat(
                bed,
                far * c + rng.normal(0, 0.06) * long,
                far * s + rng.normal(0, 0.06) * long,
                size,
                rng.uniform(0, 6.3),
                strands_atlas.TUFTS[(2, 7, 3, 6)[(i + k) % 4]] if k % 3 != 2 else strands_atlas.VEILS[i % 2],
                shade_by(np.array(rng.uniform(0.70, 1.0))),
                lift=0.0002 + 0.0005 * k,
                puff=0.25 * top,
                tilt=rng.uniform(0, 0.10),
                n=(4, 3, 2)[lod],
            )
        for k in range((5, 2, 0)[lod]):
            g = lay + rng.normal(0, 0.25) + rng.normal(0, 0.8) * np.linspace(0, 1, 5)
            size = long * rng.uniform(0.9, 1.6)
            x = rng.normal(0, 0.10) * long + np.r_[0, np.cumsum(np.cos(g[1:]))] * size / 4
            y = rng.normal(0, 0.10) * long + np.r_[0, np.cumsum(np.sin(g[1:]))] * size / 4
            path = np.stack([x, y, 0.6 * bed(x, y) + 0.0008], axis=1)
            b.ribbon(
                path,
                np.broadcast_to([0, 0, 1.0], (5, 3)),
                0.25 * size,
                pick(rng, strands_atlas.TRAILS),
                np.ones(3),
                k % 2 > 0,
            )
        spring(
            b, rng, ((0, 0, 0.30 * long, 0.18 * long, 0, 0),), bed, (7, 2, 0)[lod], (0.4 * long, 0.7 * long), (0.2, 1.1)
        )
    return b
