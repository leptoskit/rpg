"""Make texture data from the Cycles passes, excluding the combined light."""

import math

import numpy as np
import OpenImageIO as oiio
from texture_mips import to_srgb
from woodland.views import SIZE, TREES


def passes(path):
    image = oiio.ImageInput.open(str(path))
    if not image:
        raise ValueError(oiio.geterror())
    planes = {}
    try:
        i = 0
        while image.seek_subimage(i, 0):
            name = image.spec().channelnames[0].split(".")[1]
            planes[name] = image.read_image(i, 0, 0, image.spec().nchannels, oiio.FLOAT)
            i += 1
    finally:
        image.close()
    return planes


def png(path, values):
    out = oiio.ImageOutput.create(str(path))
    h, w, c = values.shape
    spec = oiio.ImageSpec(w, h, c, oiio.UINT8)
    spec.attribute("oiio:UnassociatedAlpha", 1)
    if not out.open(str(path), spec) or not out.write_image(np.rint(np.clip(values, 0, 1) * 255).astype(np.uint8)):
        raise RuntimeError(out.geterror())
    out.close()


def material(path, angle):
    planes = passes(path)
    cover = planes["Combined"][..., 3:]
    weight = cover.clip(1e-5)
    rgb = planes["Diffuse Color"] / weight
    occlusion = planes["Ambient Occlusion"][..., :1] / weight
    # The first tangent runs right across the tree. The second points up.
    # A normal on the front of the card points towards the ortho camera.
    x, y, z = np.moveaxis(planes["Normal"], -1, 0)
    c, s = math.cos(angle), math.sin(angle)
    n = np.stack([c * x + s * y, z, (s * x - c * y).clip(1e-5)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    visible = cover > 0.02
    occlusion = np.where(visible, occlusion, 1)
    colour = np.concatenate([to_srgb(rgb.clip(0, 1)), cover], axis=-1)
    arm = np.concatenate([occlusion, np.full_like(cover, 0.36), np.zeros_like(cover)], axis=-1)
    return colour, 0.5 + 0.5 * n, arm


def build(folder):
    sheets = [np.zeros((SIZE, SIZE, c), np.float32) for c in [4, 3, 3]]
    for tree in TREES:
        for i in range(tree.count):
            x, y = tree.cell(i)
            source = folder / f"{tree.source}_{i}.exr"
            maps = material(source, i * math.tau / 8)
            for sheet, values in zip(sheets, maps, strict=True):
                sheet[y : y + tree.height_px, x : x + tree.width_px] = values
    for role, sheet in zip(["colour", "normal", "arm"], sheets, strict=True):
        png(folder / f"woodland_{role}.png", sheet)
    print("Tree atlas", SIZE, "coverage", round(float((sheets[0][..., 3] >= 0.5).mean()), 4))
