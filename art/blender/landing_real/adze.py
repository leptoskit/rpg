"""Cut the scanned timber across the grain with short, overlapping strokes."""

import numpy as np
import OpenImageIO as oiio


def carve(out, source):
    # One side of each rail covers half the scan. V runs along the trunk.
    rng = np.random.default_rng(7518)
    n = 2048
    depth = np.zeros((n, n), np.float32)
    stain = np.ones_like(depth)
    for i in range(34):
        for j in range(22):
            x0, y0 = ((i + rng.uniform(-0.38, 0.38)) * n / 34, (j + rng.uniform(-0.48, 0.48)) * n / 22)
            width, reach = rng.uniform(33, 67), rng.uniform(39, 88)
            a = rng.uniform(-0.43, 0.43)
            px = np.arange(int(x0 - reach - 18), int(x0 + reach + 18))
            py = np.arange(int(y0 - width - 57), int(y0 + width + 57))
            x, y = px[None, :] - x0, py[:, None] - y0
            u = (x * np.cos(a) + y * np.sin(a)) / reach
            v = (-x * np.sin(a) + y * np.cos(a)) / width
            # A rounded leading edge, two almost straight sides and a ridge
            # where the cutter exits. The next cut can pare that ridge away.
            bowl = np.clip(1 - u * u - v**4, 0, 1)
            stroke = bowl**0.73 * rng.uniform(1.9, 5.7)
            ix = np.ix_(py % n, px % n)
            old = depth[ix]
            depth[ix] = np.maximum(stroke, old)
            stain[ix] = np.where(stroke > old, rng.uniform(0.85, 1.14) - 0.054 * u, stain[ix])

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
    rail = np.clip(1 - (abs(u - 0.5) - 0.011) * 63 + (stain - 1) * 1.63, 0, 1)
    interior = np.clip((u - 0.5) * 31, 0, 1)
    cuts = (0.52 + 0.48 * interior) * (1 - rail * 0.96)
    grain = rgb.mean(-1)
    pores = np.minimum(grain - grain.mean(), 0)
    tone = (0.36 * rgb + 0.64 * rgb.mean((0, 1))) * (1 + (stain - 1) * cuts)[..., None]
    tone *= np.array([1.09, 1.0, 0.88])
    exposed = (0.5 + grain * 0.56 + pores * 0.29)[..., None] * np.array([1.0, 0.77, 0.53])
    save("diff", tone + (exposed - tone) * rail[..., None])
    depth *= cuts
    normal = read("nor_gl") * 2 - 1
    normal[:, :, :2] *= 0.48
    for axis, sign in [(1, 1), (0, -1)]:
        slope = (np.roll(depth, -1, axis) - np.roll(depth, 1, axis)) * 0.5
        normal[:, :, 1 - axis] += sign * slope * (1.35 if axis == 1 else 1.74)
    normal /= np.linalg.norm(normal, axis=2, keepdims=True).clip(1e-6)
    save("nor_gl", 0.5 + 0.5 * normal)
    arm = read("arm")
    arm[:, :, 1] = 0.43 + 0.51 * arm[:, :, 1] - 0.031 * depth - 0.23 * rail
    save("arm", arm)
