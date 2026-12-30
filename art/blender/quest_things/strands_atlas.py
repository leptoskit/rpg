"""Paint wool and moss from the strand up.

Strands lie in layers. Each layer shades the one beneath before it covers it,
so the depth in a tuft comes from the fibres themselves. The silk is blended,
never cut out: its edge is single hairs, each thinner than a pixel.
"""

import numpy as np
import pigment

SIZE = 1024
OVER = 2
# Cells in the finished atlas as (x, y, width, height), about 8 texels to the
# millimetre both ways. V runs up from row 0.
TUFTS = [(256 * i, y, 256, 256) for y in (0, 256) for i in range(4)]
TRAILS = [(512 * i, y, 512, 128) for y in (512, 640) for i in range(2)]
VEILS = [(256 * i, 768, 256, 256) for i in range(2)]
SPRAYS = [(x, y, 256, 128) for y in (768, 896) for x in (512, 768)]


def blur(a, radius):
    """Three box passes, close to a Gaussian. Edges repeat."""
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (radius + 1, radius)
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
            n = a.shape[axis]
            hi = np.take(c, np.arange(2 * radius + 1, 2 * radius + 1 + n), axis=axis)
            lo = np.take(c, np.arange(n), axis=axis)
            a = ((hi - lo) / (2 * radius + 1)).astype(np.float32)
    return a


class Sheet:
    def __init__(self, w, h, base=0.0):
        self.w, self.h = w * OVER, h * OVER
        shape = (self.h, self.w)
        self.alpha = np.full(shape, float(base > 0), np.float32)
        self.tone = np.full(shape, base, np.float32)
        self.open = np.full(shape, 0.42 if base else 1.0, np.float32)
        self.height = np.zeros(shape, np.float32)

    def lay(self, path, width, tone, height, shade=0.5, spread=5, ink=1.0):
        """`path` is (strands, points, 2) in final texels, closely spaced. `ink` is how solid each one is."""
        p = path * OVER
        d = np.gradient(p, axis=1)
        d /= np.linalg.norm(d, axis=2, keepdims=True).clip(1e-6)
        side = np.stack((-d[..., 1], d[..., 0]), axis=-1)
        w = np.broadcast_to(width * OVER, p.shape[:2])
        cover = np.zeros(self.h * self.w, np.float32)
        light = np.zeros_like(cover)
        rise = np.zeros_like(cover)
        ink = np.broadcast_to(ink, p.shape[:2])
        reach = int(np.ceil(w.max() + 0.5))
        for k in np.arange(-reach, reach + 0.1, 0.8):
            a = np.clip(w + 0.5 - abs(k), 0, 1)
            q = np.rint(p + side * k).astype(np.int32)
            ok = (a > 0) & (q[..., 0] >= 0) & (q[..., 0] < self.w) & (q[..., 1] >= 0) & (q[..., 1] < self.h)
            i = (q[..., 1] * self.w + q[..., 0])[ok]
            np.maximum.at(cover, i, (a * ink)[ok].astype(np.float32))
            np.maximum.at(light, i, np.broadcast_to(tone, a.shape)[ok].astype(np.float32))
            round_ = 1 - (k / (w + 0.6)) ** 2
            np.maximum.at(rise, i, (height + 0.8 * round_)[ok].astype(np.float32))
        cover, light, rise = (x.reshape(self.h, self.w) for x in (cover, light, rise))
        self.open *= 1 - shade * blur(cover, spread * OVER)
        self.tone += (light - self.tone) * cover
        self.open += (1 - self.open) * cover
        self.height += (rise - self.height) * cover
        self.alpha += (1 - self.alpha) * cover

    def reduce(self):
        def half(a):
            return a.reshape(self.h // OVER, OVER, self.w // OVER, OVER).mean(axis=(1, 3))

        # Strands were laid over nothing, so their tone is still weighted by cover.
        a = half(self.alpha)
        safe = a.clip(1e-4)
        return a, half(self.tone) / safe, half(self.open * self.alpha) / safe, half(self.height)


def flow(rng, field, start, turn, length, points, off=0.0):
    """Walk every strand through a direction field, together."""
    p = np.empty((len(start), points, 2), np.float32)
    p[:, 0] = start
    step = (length / (points - 1))[:, None]
    h, w = field.shape
    for i in range(1, points):
        q = p[:, i - 1]
        x, y = q[:, 0].clip(0, w - 1).astype(int), q[:, 1].clip(0, h - 1).astype(int)
        a = field[y, x] + off + turn * (i / points - 0.4)
        p[:, i] = q + step * np.stack((np.cos(a), np.sin(a)), axis=1)
    return p


def tangle(rng, w, h, count, *, spread, length, stray=0.5, curl=1.3, ink=(0.35, 0.85), base=0.0, layers=9):
    """Fibres that mostly run together, cross at will, and thin out to nothing at the edge."""
    noise = pigment.variation((h, w), int(rng.integers(1 << 30)))
    sheet = Sheet(w, h, base=base)
    lay = rng.uniform(0, np.pi) + 0.9 * noise(95) + 0.55 * noise(38) + 0.25 * noise(17)
    lump = 0.6 * noise(46) + 0.5 * noise(20)
    for layer in range(layers):
        n = count // layers
        middle = np.array([w, h]) / 2
        if base:
            start = rng.uniform([-20, -6], [w + 20, h + 6], (n, 2))
        else:
            start = middle + rng.normal(0, 1, (n, 2)) * spread * np.array([w, h])
        long = rng.uniform(*length, n)
        points = int(2.4 * length[1])
        off = rng.normal(0, stray, n)
        q = start.astype(int).clip(0, [w - 1, h - 1])
        g = lay[q[:, 1], q[:, 0]] + off
        # Walk from one end, so that the middle of the fibre lies where it was put.
        root = start - 0.5 * long[:, None] * np.stack((np.cos(g), np.sin(g)), axis=1)
        path = flow(rng, lay, root, rng.normal(0, curl, n), long, points, off)
        t = np.linspace(0, 1, points)[None, :]
        inside = np.minimum(np.minimum(path[..., 0], w - path[..., 0]), np.minimum(path[..., 1], h - path[..., 1]))
        solid = rng.uniform(*ink, (n, 1)) * np.clip(6 * np.minimum(t, 1 - t), 0.15, 1)
        if not base:
            solid = solid * np.clip((inside - 2) / 10, 0, 1)
        tone = 0.86 + 0.07 * lump[q[:, 1], q[:, 0]][:, None] + rng.normal(0, 0.045, (n, 1)) + 0.05 * layer / layers
        sheet.lay(path, rng.uniform(0.18, 0.42, (n, 1)), tone, 0.8 * layer, shade=0.34, spread=3, ink=solid)
    return sheet


def trail(rng, w, h, count):
    """Wool drawn out until it is nearly gone: a loose heart, and long fine ends."""
    sheet = Sheet(w, h)
    noise = pigment.variation((h, w), int(rng.integers(1 << 30)))
    bend = 0.62 * noise(120, 70) + 0.40 * noise(48, 40)
    for layer in range(6):
        n = count // 6
        start = np.stack((w * rng.beta(1.6, 2.4, n), h / 2 + rng.normal(0, 0.12, n) * h), axis=1)
        long = rng.uniform(0.12, 0.52, n) * w
        points = int(1.3 * w)
        off = rng.normal(0, 0.24, n)
        root = start - np.stack((0.5 * long, np.zeros(n)), axis=1)
        path = flow(rng, bend, root, rng.normal(0, 0.7, n), long, points, off)
        t = np.linspace(0, 1, points)[None, :]
        x, y = path[..., 0], path[..., 1]
        inside = np.minimum(np.minimum(x, w - x), np.minimum(y, h - y))
        solid = (
            rng.uniform(0.25, 0.75, (n, 1))
            * np.clip(5 * np.minimum(t, 1 - t), 0.10, 1)
            * np.clip((inside - 2) / 12, 0, 1)
        )
        tone = 0.90 + rng.normal(0, 0.05, (n, 1))
        sheet.lay(path, rng.uniform(0.16, 0.36, (n, 1)), tone, 0.8 * layer, shade=0.30, spread=3, ink=solid)
    return sheet


def spray(rng, w, h, count):
    """A few long hairs that leave one root and part company."""
    sheet = Sheet(w, h)
    points = int(2.6 * w)
    t = np.linspace(0, 1, points)[None, :]
    turn = (
        rng.normal(0, 0.9, (count, 1)) * t**1.4
        + 0.30 * np.sin(rng.uniform(3, 9, (count, 1)) * t + rng.uniform(0, 6.3, (count, 1))) * t
    )
    g = rng.normal(0, 0.30, (count, 1)) + turn
    step = w * rng.uniform(0.40, 0.98, (count, 1)) / points
    x = 1.5 + np.cumsum(np.cos(g) * step, axis=1)
    y = h * rng.normal(0.5, 0.06, (count, 1)) + np.cumsum(np.sin(g) * step, axis=1)
    inside = np.minimum(np.minimum(y, h - y), w - x)
    solid = rng.uniform(0.55, 0.95, (count, 1)) * (1 - 0.65 * t) * np.clip((inside - 2) / 8, 0, 1)
    sheet.lay(
        np.stack((x, y), axis=-1), np.full((count, 1), 0.26), np.full((count, 1), 0.97), t, shade=0, spread=2, ink=solid
    )
    return sheet


def silk(tone, clear):
    """Light that enters a deep gap meets fibre many times and comes out warmer."""
    gap = clear.clip(0, 1)[..., None]
    return tone[..., None] * (np.array([1.0, 0.912, 0.750]) * gap + np.array([0.84, 0.66, 0.44]) * (1 - gap))


def felt(w, h):
    """What lies under the tufts: the same wool, packed until nothing shows through."""
    rng = np.random.default_rng(77)
    sheet = tangle(rng, w, h, 5200, spread=1, length=(30, 120), stray=0.42, ink=(0.5, 1.0), base=0.62, layers=10)
    _, tone, clear, height = sheet.reduce()
    return silk(0.30 + 0.66 * tone, 0.15 + 0.85 * clear), 0.35 * height, 0.80 - 0.02 * height


def paint(out):
    rng = np.random.default_rng(1709)
    alpha, tone, height = (np.zeros((SIZE, SIZE), np.float32) for _ in range(3))
    clear = np.ones((SIZE, SIZE), np.float32)

    def put(cell, sheet):
        x, y, w, h = cell
        for full, part in zip((alpha, tone, clear, height), sheet.reduce(), strict=True):
            full[y : y + h, x : x + w] = part

    for i, cell in enumerate(TUFTS):
        put(
            cell,
            tangle(
                rng,
                *cell[2:],
                (1900, 1500, 1150, 850)[i % 4],
                spread=(0.125, 0.135, 0.14, 0.15)[i % 4],
                length=(50, 150),
            ),
        )
    for cell in VEILS:
        put(cell, tangle(rng, *cell[2:], 230, spread=0.17, length=(70, 190), stray=0.9, curl=1.8, ink=(0.3, 0.75)))
    for cell in TRAILS:
        put(cell, trail(rng, *cell[2:], 330))
    for cell in SPRAYS:
        put(cell, spray(rng, *cell[2:], int(rng.integers(6, 11))))
    # Where there is no fibre the colour is still silk, so distance never greys an edge.
    bare = np.clip(alpha * 12, 0, 1)
    tone = tone * bare + 0.90 * (1 - bare)
    clear = clear * bare + 0.85 * (1 - bare)
    y, x = np.gradient(height * 0.30 * bare)
    n = np.stack((-x, -y, np.ones_like(x)), axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    arm = np.stack((0.40 + 0.60 * clear, np.full_like(clear, 0.74), np.zeros_like(clear)), axis=-1)
    pigment.save(out / "floss_colour.png", np.dstack((silk(tone, clear).clip(0, 0.97), alpha)), straight=True)
    pigment.save(out / "floss_normal.png", n * 0.5 + 0.5)
    pigment.save(out / "floss_surface.png", arm)
