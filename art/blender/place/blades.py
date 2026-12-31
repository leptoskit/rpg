"""One opaque sheet for split palm and living leaves. Silhouettes stay in the mesh."""

from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio

from . import materials


def pigment(path, *, straw_only=False):
    rng = np.random.default_rng(685)
    # The left half carries 16 parallel runs of raffia. Split fibres
    # wander across the width but follow the blade all the way to its tip.
    y, x = np.mgrid[:2048, :1024].astype(np.float32)
    y = 1 - (y + 0.5) / 2048
    x += 0.5
    grain = x + 1.4 * np.sin(16 * y + 0.021 * x) + 0.63 * np.sin(48 * y + x * 0.047)
    straw = np.full_like(x, 0.91)
    for pitch, contrast in [(1.3, 0.14), (3.5, 0.106), (9.6, 0.089)]:
        field = rng.standard_normal(1024)
        straw += contrast * np.interp(grain / pitch, np.arange(len(field)), field)
    straw += 0.06 * np.sin(39 * y + 0.025 * grain) + rng.normal(0, 0.042, x.shape)
    # Mildew collects at the tips and in the longitudinal crease.
    straw -= 0.17 * (np.abs(grain % 64 - 32) < 1.7) + 0.25 * y**8
    dry = straw[..., None] * [1.06, 0.979, 0.88]

    if straw_only:
        # The Square needs just the split palm. Keep the full fibre width
        # and average along the grain for the shorter pieces on the Shed.
        write(path, dry.reshape(512, 4, 1024, 3).mean(axis=1))
        return

    # Four blades across. Remap the width of each cross section onto a
    # curved midrib, with branching veins staggered on either side. The last
    # two are leathery, like a mangrove's: a clean midrib and no side veins.
    u = (x % 256 - 128) / 112
    rib = np.abs(u + 0.019 * np.sin(7 * y + x // 256))
    a = np.pi * (12 * y - 1.9 * rib - 1.15 * rib**3 + 0.86 * np.sin(5 * y) + 0.12 * np.sign(u))
    ribbed = np.where(x < 512, 1, 0.12)
    leaf = 0.885 + ribbed * (0.078 * np.cos(a) ** 14 + 0.045 * np.sin(a * 4.1))
    leaf += 0.06 * np.sin(27 * y + 2.73 * u) + 0.064 * np.cos(5 * u + 10 * y)
    leaf += rng.normal(0, 0.031, x.shape)
    leaf -= 0.095 * rib**3
    live = leaf[..., None] * [0.945, 1.0, 0.94]
    live += np.exp(-((rib / (0.045 - 0.029 * y)) ** 2))[..., None] * [0.56, 0.31, 0.09]
    for _ in range(370):
        i, j = rng.integers([11, 11], [2037, 1013])
        r = rng.uniform(0.9, 7.4)
        d = np.hypot(*np.ogrid[-10:11, -10:11]) / r
        live[i - 10 : i + 11, j - 10 : j + 11] *= 1 - np.exp(-(d[..., None] ** 4)) * [0.22, 0.59, 0.4]
    write(path, np.concatenate((dry, live), axis=1))


def write(path, pixels):
    image = oiio.ImageBuf(np.ascontiguousarray(pixels.clip(0, 1), np.float32))
    if not image.write(str(path), oiio.UINT8):
        raise RuntimeError(image.geterror())


def material(out, name, rough, *, straw_only=False):
    path = out / ("split_fibre.png" if straw_only else "leaf_grain.png")
    if not path.exists() or path.stat().st_mtime < Path(__file__).stat().st_mtime:
        pigment(path, straw_only=straw_only)
    mat = materials.material(name, rough=rough)
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    base = materials.mix(tree, tex.outputs[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    for node in tree.nodes:
        if node.type in {"BSDF_PRINCIPLED", "BSDF_TRANSLUCENT"}:
            tree.links.new(base, node.inputs[0])
    return mat


def dried_palm(out, *, straw_only=False):
    """Use the left half of the atlas, with the same finish on every thatched roof."""
    return material(out, "dried palm", 0.86, straw_only=straw_only)


def weathered(batch):
    """Salt and sun bleach the exposed fibres, leaving darker ribs."""
    # Desaturate towards the fibre's own brightness. Keep the variation
    # along a strip, including after the texture has lost its finest grain.
    colour = np.asarray(batch.c)
    fade = colour @ [0.32, 0.57, 0.11]
    length = np.asarray(batch.uv)[:, 1]
    tint = 0.54 * colour + fade[:, None] * [0.45, 0.48, 0.42]
    batch.c = np.clip(tint * (0.63 + 0.32 * length[:, None]), 0, 1)
    return batch


def straw_uv(rows, index, span=1):
    left = index % 16
    return np.stack(
        np.meshgrid(
            np.linspace(left + 0.035, left + span - 0.035, len(rows[0])) / 32, np.linspace(0.01, 0.99, len(rows))
        ),
        axis=-1,
    )


def veins(blade, index, columns):
    return np.stack(
        np.meshgrid(0.5 + (index % 2 + 0.5 + np.asarray(columns) * 0.4375) / 8, np.linspace(0.01, 0.99, len(blade))),
        axis=-1,
    )
