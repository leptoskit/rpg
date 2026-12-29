"""Cut the scanned timber across the grain with short, overlapping strokes."""

import numpy as np
import OpenImageIO as oiio


def carve(out, source):
    # One side of each rail covers half the scan. V runs along the trunk.
    rng = np.random.default_rng(7518)
    n = 2048
    depth = np.zeros((n, n), np.float32)
    stain = np.ones_like(depth)
    # Work from the rail into the hollow in overlapping runs. The cutter
    # changes pitch as the carver reaches across the bottom of the hull.
    for j in range(27):
        pitch = rng.uniform(-0.26, 0.23)
        run = (j + rng.uniform(-0.23, 0.23)) * n / 27
        x0 = rng.uniform(0, 68)
        while x0 < n:
            reach = rng.uniform(43, 90)
            x0 += reach * rng.uniform(0.79, 1.64)
            y0 = run + rng.uniform(-22, 22) + 32 * np.sin(x0 * 2 * np.pi / n + j * 0.37)
            width = rng.uniform(33, 58)
            a = pitch + rng.uniform(-0.14, 0.19)
            px = np.arange(int(x0 - reach - 32), int(x0 + reach + 32))
            py = np.arange(int(y0 - width - 42), int(y0 + width + 42))
            x, y = px[None, :] - x0, py[:, None] - y0
            u = (x * np.cos(a) + y * np.sin(a)) / reach
            v = (-x * np.sin(a) + y * np.cos(a)) / width
            # A rounded leading edge, two almost straight sides and a ridge
            # where the cutter exits. The next cut can pare that ridge away.
            u += 0.025 * np.sin(0.37 * y) + 0.039 * np.sin(0.11 * y)
            bowl = np.clip(1 - u**4 - v**6, 0, 1)
            stroke = bowl**0.67 * (1.02 + 0.51 * u) * rng.uniform(1.3, 3.6)
            ix = np.ix_(py % n, px % n)
            old = depth[ix]
            depth[ix] = np.where(stroke > 0.52, stroke, old)
            stain[ix] = np.where(stroke > 0.52, rng.uniform(0.93, 1.07) - 0.041 * u, stain[ix])

    def read(kind):
        return oiio.ImageBuf(str(source(kind))).get_pixels(oiio.FLOAT)[:, :, :3]

    def save(kind, data):
        image = oiio.ImageBuf(np.ascontiguousarray(data.clip(0, 1), np.float32))
        if not image.write(str(out / f"adze_{kind}.png"), oiio.UINT8):
            raise RuntimeError(image.geterror())

    rgb = read("diff")
    # The middle strip is burnished by hands and paddles. Inside, the
    # adze has removed the char. Outside, traces of char remain.
    u = (np.arange(n, dtype=np.float32) + 0.5) / n
    grain = rgb.mean(-1)

    # Eroded flecks cut across the dark outer face. The same grain varies
    # the width of the worn edge instead of drawing a uniform stripe.
    def soften(f, steps):
        for step in steps:
            for axis in (0, 1):
                f = 0.5 * f + 0.25 * (np.roll(f, step, axis) + np.roll(f, -step, axis))
        return f

    weather = rng.normal(0, 1, (n, n)).astype(np.float32)
    scuff = 0.15 * weather + 0.96 * soften(weather, (1, 2)) + 4.3 * soften(weather, (1, 2, 4, 8, 16))
    scuff += (grain - soften(grain, (1, 2, 4, 8))) * 3.2
    rail = np.clip(1 - (abs(u - 0.5) - 0.01) * 87 + scuff * 0.71, 0, 1)
    interior = np.clip((u - 0.5) * 31, 0, 1)
    cuts = (0.16 + 0.84 * interior) * (1 - rail * 0.96)
    # Remove the broad sawn boards from the scan, keeping its fibres and pores.
    fibres = grain - soften(grain, (1, 2, 4, 8, 16))
    chips = np.clip((scuff + 0.16 * np.sin(57 * u) - 0.28) * 4.8, 0, 1)
    base = (0.496 - 0.029 * interior + 0.36 * fibres + 0.115 * scuff) * (1 + 1.95 * (stain - 1) * cuts)
    base += chips * (0.173 - 0.14 * interior)
    tone = base[..., None] * np.array([1.0, 0.946, 0.83])
    exposed = (0.67 + fibres + 0.18 * scuff - chips * 0.23)[..., None] * np.array([1.0, 0.82, 0.64])
    wood = tone + (exposed - tone) * rail[..., None]
    depth *= cuts
    depth += 0.22 * chips + 0.29 * fibres
    # Reserve the first 6% of the atlas for the two cut ends. The fibres
    # separate from the pith outwards as the trunk dries.
    band = int(n * 0.06)
    x, y = u[None, :band] - 0.029, u[:, None] - 0.47
    radius = np.hypot(x, y) + 0.0013 * scuff[:, :band]
    rings = np.sin(radius * 1460 + 1.3 * np.sin(y * 239))
    splits = np.zeros_like(radius)
    for slope in (-0.15, -0.063, 0.28, 1.7):
        line = x - y * slope + 0.0006 * np.sin(y * 199 + slope * 78)
        splits += np.clip(1 - abs(line) * 1270, 0, 1)
    end = 0.43 + 0.049 * rings + 0.21 * scuff[:, :band] - 0.29 * splits
    wood[:, :band] = end[..., None] * [1.0, 0.82, 0.66]
    depth[:, :band] = 0.16 * rings + 1.53 * splits
    save("diff", wood)
    normal = read("nor_gl") * 2 - 1
    normal[:, :, :2] *= 0.29
    for axis, sign in [(1, 1), (0, -1)]:
        slope = (np.roll(depth, -1, axis) - np.roll(depth, 1, axis)) * 0.5
        normal[:, :, 1 - axis] += sign * slope * (1.35 if axis == 1 else 1.74)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True).clip(1e-6)
    save("nor_gl", 0.5 + 0.5 * normal)
    arm = read("arm")
    arm[:, :, 1] = np.clip(0.72 + 0.21 * arm[:, :, 1] - 0.021 * depth - 0.12 * rail, 0.70, 0.96)
    save("arm", arm)
