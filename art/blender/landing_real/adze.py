"""Cut the scanned timber across the grain with short, overlapping strokes."""

import numpy as np
import OpenImageIO as oiio


def carve(out, source):
    # The hull UVs wrap one metre onto the scan. V runs along the trunk.
    rng = np.random.default_rng(7518)
    n = 2048
    depth = np.zeros((n, n), np.float32)
    stain = np.ones_like(depth)
    for i in range(26):
        for j in range(22):
            x0, y0 = ((i + rng.uniform(-0.38, 0.38)) * n / 26, (j + rng.uniform(-0.48, 0.48)) * n / 22)
            width, reach = rng.uniform(33, 67), rng.uniform(61, 129)
            a = rng.uniform(-0.43, 0.43)
            px = np.arange(int(x0 - reach - 18), int(x0 + reach + 18))
            py = np.arange(int(y0 - width - 57), int(y0 + width + 57))
            x, y = px[None, :] - x0, py[:, None] - y0
            u = (x * np.cos(a) + y * np.sin(a)) / reach
            v = (-x * np.sin(a) + y * np.cos(a)) / width
            # A rounded leading edge, two almost straight sides and a ridge
            # where the cutter exits. The next cut can pare that ridge away.
            bowl = np.clip(1 - u * u - v**4, 0, 1)
            stroke = bowl**0.73 * rng.uniform(0.85, 3.9)
            ix = np.ix_(py % n, px % n)
            old = depth[ix]
            depth[ix] = np.maximum(stroke, old)
            stain[ix] = np.where(stroke > old, rng.uniform(0.915, 1.073) - 0.022 * u, stain[ix])

    def read(kind):
        return oiio.ImageBuf(str(source(kind))).get_pixels(oiio.FLOAT)[:, :, :3]

    def save(kind, data):
        image = oiio.ImageBuf(np.ascontiguousarray(data.clip(0, 1), np.float32))
        if not image.write(str(out / f"adze_{kind}.png"), oiio.UINT8):
            raise RuntimeError(image.geterror())

    rgb = read("diff")
    # Reduce the long highlights of the old weathered boards.
    save("diff", (0.58 * rgb + 0.42 * rgb.mean((0, 1))) * stain[..., None])
    normal = read("nor_gl") * 2 - 1
    normal[:, :, :2] *= 0.56
    for axis, sign in [(1, 1), (0, -1)]:
        slope = (np.roll(depth, -1, axis) - np.roll(depth, 1, axis)) * 0.5
        normal[:, :, 1 - axis] += sign * slope
    normal /= np.linalg.norm(normal, axis=2, keepdims=True).clip(1e-6)
    save("nor_gl", 0.5 + 0.5 * normal)
    arm = read("arm")
    arm[:, :, 1] = 0.38 + 0.54 * arm[:, :, 1] - 0.032 * depth
    save("arm", arm)
