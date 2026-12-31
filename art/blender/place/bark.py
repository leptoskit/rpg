"""Cut a scanned bark into upright strips whose edges all match.

A limb goes round on a whole number of strips. Any strip can stand beside any other, so the
skin in limbs.py can close at any girth with no visible join.
"""

import numpy as np
import OpenImageIO as oiio

from .limbs import STRIPS

SIZE = 2048
BRIGHT = 0.164  # Mean albedo of the mangroves' sheet. Trees across the creek keep the brightness they had.
PALEST, SHOULDER = 0.45, 0.28  # No lichen reflects more than the first. Above the second it eases towards it.
LUMA = np.array([0.2126, 0.7152, 0.0722])
RINGED = 0.12  # Mean albedo of the palms' sheet.
EDGE = 88  # Texels either side of a join that belong to the shared edge.


def half(a):
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


def calmest(height, rgb):
    """The column where the bark changes least across the join."""
    light = rgb.mean(-1)
    busy = sum(np.abs(np.roll(f, -1, 1) - f).mean(0) / np.abs(np.roll(f, -1, 1) - f).mean() for f in (height, light))
    # A shared edge repeats round the trunk. Avoid a dark or a pale one as well.
    drift = np.abs(light.mean(0) - light.mean()) / light.std()
    window = np.ones(2 * EDGE + 1) / (2 * EDGE + 1)
    cost = busy + 2 * drift
    return int(np.argmin(np.convolve(np.r_[cost[-EDGE:], cost, cost[:EDGE]], window, "valid")))


def strips(out, source, name, tone):
    """Write `name`_{diff,nor_gl,arm}.png from the scan whose maps `source(kind)` finds.

    `tone` weathers the colour before it is cut.
    """

    def read(kind):
        return oiio.ImageBuf(str(source(kind))).get_pixels(oiio.FLOAT)[:, :, :3]

    maps = {k: half(read(k)) for k in ("diff", "nor_gl", "arm")}
    maps["diff"] = tone(maps["diff"])
    height = half(read("disp"))[:, :, 0]
    height = (height - np.percentile(height, 1)) / np.ptp(np.percentile(height, [1, 99]))
    maps["nor_gl"] = maps["nor_gl"] * 2 - 1
    middle = calmest(height, maps["diff"])
    height = np.roll(height, -middle, 1)
    wide = SIZE // STRIPS
    x = (np.arange(SIZE) + wide / 2) % wide - wide / 2 + 0.5
    column = np.rint(x - 0.5).astype(int) % SIZE  # Where the shared edge comes from.
    # Whole plates win or lose, so the change follows cracks in the bark.
    near = np.clip(1.35 - np.abs(x) / EDGE, -1, 1.35)
    pick = np.clip((near[None] * 2.2 + (height[:, column] - height) * 0.9 - 0.75) / 0.35, 0, 1)
    pick[:, np.abs(x) < 4] = 1
    pick[:, np.abs(x) > EDGE * 1.35] = 0
    pick = (pick * pick * (3 - 2 * pick))[:, :, None]
    for kind, data in maps.items():
        data = np.roll(data, -middle, 1)
        data = data * (1 - pick) + data[:, column] * pick
        if kind == "nor_gl":
            data = data / np.linalg.norm(data, axis=-1, keepdims=True).clip(1e-6) * 0.5 + 0.5
        image = oiio.ImageBuf(np.ascontiguousarray(data.clip(0, 1), np.float32))
        if not image.write(str(out / f"{name}_{kind}.png"), oiio.UINT8):
            raise RuntimeError(image.geterror())


def plates(out, source):
    """The bush mango's. In photographs of the species the palest plates are tan and 1.8 times
    as bright as the bark between them. In the scan they are pink and 2.2 times as bright."""

    def tone(rgb):
        rgb = rgb**2.2
        light = rgb @ LUMA
        over = np.maximum(1, light / np.median(light))[..., None]
        pale = np.clip(over - 1, 0, 1)
        rgb = rgb * over**-0.26 * (1 - pale * [0, 0.01, 0.09])
        return np.minimum.accumulate(rgb, -1) ** (1 / 2.2)  # Bark is never green or blue.

    strips(out, source, "mango_bark", tone)


def flakes(out, source):
    """The mangroves'. Fresh orange flakes turn to pale lichen. In photographs of Rhizophora the lichen is
    1.9 times as bright as the bark and the dark crust a third to a half. The scan is flatter than that."""

    def tone(rgb):
        rgb = rgb**2.2
        light = rgb @ LUMA
        over = (light / np.median(light))[..., None]
        pale = over > 1
        grey = np.where(pale, light[..., None] * [1.06, 1.0, 0.90], light[..., None] * [1.16, 0.98, 0.78])
        rgb = (0.25 * rgb + 0.75 * grey) * over ** np.where(pale, 0.55, 1.1)
        rgb *= BRIGHT / (rgb @ LUMA).mean()
        # In full sun a patch brighter than lichen can be reads as paint.
        light = (rgb @ LUMA)[..., None]
        room = PALEST - SHOULDER
        eased = SHOULDER + room * (1 - np.exp(-(light - SHOULDER).clip(0) / room))
        rgb *= np.where(light > SHOULDER, eased / light.clip(1e-6), 1)
        return np.minimum.accumulate(rgb, -1) ** (1 / 2.2)

    strips(out, source, "mangrove_bark", tone)


def rings(out, source):
    """The oil palms'. The scan is a palm in a dry garden, with yellow lichen. A trunk in wet forest is
    greyer, and what grows on it is grey as well."""

    def tone(rgb):
        rgb = rgb**2.2
        light = (rgb @ LUMA)[..., None]
        rgb = 0.4 * rgb + 0.6 * light * [1.07, 1.0, 0.91]
        rgb *= RINGED / (rgb @ LUMA).mean()
        return np.minimum.accumulate(rgb, -1) ** (1 / 2.2)

    strips(out, source, "palm_trunk", tone)
