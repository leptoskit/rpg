"""Compact the scanned dirt and press drying fissures into the same height field."""

import numpy as np
import OpenImageIO as oiio

oiio.attribute("threads", 4)


def cracks(height):
    # Perturb the edges with the original grain. Distances wrap at both ends.
    rng = np.random.default_rng(701)
    n = 14
    offsets = rng.uniform(0.08, 0.92, (n, n, 2)).astype(np.float32)
    size = 1024
    u = (np.arange(size, dtype=np.float32) + 0.5) * n / size
    x, y = np.meshgrid(u, u)
    grain = height[::4, ::4] - height.mean()
    x += grain * 0.31
    y += np.roll(grain, 27, axis=1) * 0.36
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    first, second = np.full_like(x, 10), np.full_like(x, 10)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            a, b = i + di, j + dj
            q = offsets[b % n, a % n]
            d = np.hypot(x - a - q[:, :, 0], y - b - q[:, :, 1])
            second = np.minimum(second, np.maximum(first, d))
            first = np.minimum(first, d)
    # Keep unbroken islands of packed earth where the scan holds moisture.
    field = grain.copy()
    for axis in (0, 1):
        for stride in (1, 2, 4, 8):
            field = (np.roll(field, stride, axis) + 2 * field + np.roll(field, -stride, axis)) * 0.25
    width = np.clip(0.023 + field * 0.13 + grain * 0.029, 0.005, 0.046)
    crack = np.clip(1 - (second - first) / width, 0, 1)
    edge = crack * np.clip(0.24 + grain * 1.4 + field * 6.8, 0, 1)
    # Interpolate on the torus so the two sides of a repeat agree.
    for axis in (0, 1):
        fraction = np.linspace(0, 1, 4, endpoint=False, dtype=np.float32)
        edge = np.moveaxis(edge, axis, -1)
        edge = edge[..., None] + (np.roll(edge, -1, axis=-1) - edge)[..., None] * fraction
        edge = np.moveaxis(edge.reshape(len(edge), -1), -1, axis)
    return edge.astype(np.float32)


def compact(out, source, tint=None):
    def read(kind):
        return oiio.ImageBuf(str(source(kind))).get_pixels(oiio.FLOAT)

    def save(kind, pixels):
        data = oiio.ImageBuf(np.ascontiguousarray(pixels.clip(0, 1), np.float32))
        if not data.write(str(out / f"compacted_{kind}.png"), oiio.UINT8):
            raise RuntimeError(data.geterror())

    def smooth(field):
        # A few millimetres across. Filter conspicuous bright gravel while
        # retaining the scan's low ridges, colour variation and dark pores.
        for axis in (0, 1):
            for stride in (1, 2, 4, 8, 16, 32, 32):
                field = (np.roll(field, stride, axis) + 2 * field + np.roll(field, -stride, axis)) * 0.25
        return field

    height = read("disp")[:, :, 0]
    cut = cracks(height)
    bed = 0.77 * smooth(height) + 0.23 * height - 0.125 * cut
    # A thin lifted lip where the drying clay pulls apart.
    bed += 0.058 * np.maximum(np.roll(cut, 3, 0) - cut, 0)
    save("disp", bed[:, :, None])
    rgb = read("diff")[:, :, :3]
    compressed = np.empty_like(rgb)
    for k in range(3):
        channel = rgb[:, :, k]
        mean = smooth(channel)
        compressed[:, :, k] = np.minimum(mean, channel.mean() + 0.038) + np.clip(0.44 * (channel - mean), -0.081, 0.018)
    luminance = compressed.mean(2)
    for k, gain in enumerate((0.94, 1.055, 1.133)):
        compressed[:, :, k] = (0.74 * compressed[:, :, k] + 0.26 * luminance) * gain * (1 - 0.52 * cut)
    if tint is not None:
        compressed *= np.asarray(tint) / compressed.mean((0, 1))
    save("diff", compressed)
    del rgb, compressed
    normals = read("nor_gl")[:, :, :3]
    dy, dx = np.gradient(bed)
    normals[:, :, 0] = 0.5 + 0.18 * (normals[:, :, 0] - 0.5) - dx * 2.5
    normals[:, :, 1] = 0.5 + 0.18 * (normals[:, :, 1] - 0.5) + dy * 2.5
    normals[:, :, 2] = 1
    normals = normals * 2 - 1
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    save("nor_gl", 0.5 + 0.5 * normals)
