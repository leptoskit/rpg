"""Bark for the Spring's trees, cut from the Landing's scans into the limb code's strips.

Under a roof of leaves no trunk is clean. The silk-cotton's sheet is a warm grey with crusts of lichen on it, and
the dark sheet is brown bark with moss in every crack, for the trees that stand with their feet in the damp.
Every crust and every drift of moss wraps round the sheet, so a trunk can wear it at any girth with no seam.
"""

from functools import partial

import bpy
import numpy as np
from kit import smoothstep
from place import bark, materials

SILK, MOSSY = "silk_bark", "mossy_bark"
LUMA = bark.LUMA
# Crusts of lichen, as linear reflectance, and how often each is met: sage, cream, ash, pale green, and the
# rusty alga that grows on bark in wet forest.
LICHEN = np.array([[0.29, 0.31, 0.25], [0.37, 0.35, 0.28], [0.32, 0.33, 0.30], [0.22, 0.27, 0.17], [0.25, 0.14, 0.07]])
OFTEN = np.array([0.36, 0.24, 0.20, 0.14, 0.06])
MOSS = np.array([0.034, 0.054, 0.016])
GRID = 1024  # Patches are drawn at half the sheet's size.


def waves(rng, count, low, high):
    """A field over the sheet that repeats at its edges: a sum of waves, each a whole number of turns across."""
    y, x = (np.mgrid[0:GRID, 0:GRID] + 0.5) / GRID
    total = np.zeros((GRID, GRID))
    for _ in range(count):
        fx, fy = rng.integers(low, high + 1, 2) * rng.choice([-1, 1], 2)
        total += np.sin(2 * np.pi * (fx * x + fy * y) + rng.uniform(0, 2 * np.pi))
    return total / np.sqrt(count / 2)


def crusts(rng, count, small, large):
    """Round patches with ragged edges: how much of each texel one covers, which one, and how near its rim."""
    y, x = (np.mgrid[0:GRID, 0:GRID] + 0.5) / GRID
    ragged = 0.16 * waves(rng, 12, 3, 12) + 0.09 * waves(rng, 12, 14, 50)
    cover, which, rim = np.zeros((GRID, GRID)), np.zeros((GRID, GRID), int), np.zeros((GRID, GRID))
    for k in range(count):
        cx, cy = rng.random(2)
        # Many small crusts and a few large ones.
        r = small + (large - small) * rng.random() ** 2.2
        dx, dy = (x - cx + 0.5) % 1 - 0.5, (y - cy + 0.5) % 1 - 0.5
        d = np.hypot(dx * rng.uniform(0.8, 1.25), dy) / r + ragged
        inside = smoothstep(1.0, 0.86, d)
        won = inside > cover
        which, rim = np.where(won, k, which), np.where(won, d, rim)
        cover = np.maximum(cover, inside)
    return cover, which, rim


def double(field):
    """A field at the sheet's own size, with the steps smoothed away."""
    big = np.repeat(np.repeat(field, 2, 0), 2, 1)
    return (big + np.roll(big, 1, 0) + np.roll(big, 1, 1) + np.roll(big, (1, 1), (0, 1))) / 4


def weather(rgb, seed, hue, bright, lichen, moss, palest):
    """Bark of one `hue` and brightness, with `lichen` crusts on it. `moss` is how much of it is green, from 0 to
    1, and nothing on it reflects more than `palest`: in a patch of sun, a paler crust reads as paint."""
    rng = np.random.default_rng(seed)
    rgb = rgb**2.2
    light = rgb @ LUMA
    over = (light / np.median(light))[..., None]
    rgb = (0.3 * rgb + 0.7 * light[..., None] * hue) * over**0.25
    rgb *= bright / (rgb @ LUMA).mean()
    # Moss lies in drifts, and gets its hold in the cracks. So its edge follows the bark's own plates.
    field = double(0.5 + 0.5 * waves(rng, 14, 1, 5)) + 0.6 * (1 - over[..., 0]).clip(-0.6, 0.7)
    least = 1.1 - 1.2 * moss
    green = smoothstep(least - 0.13, least + 0.13, field)
    yellow = double(0.5 + 0.5 * waves(rng, 8, 2, 7))[..., None].clip(0, 1)
    grain = double(rng.uniform(0.8, 1.2, (GRID, GRID)))[..., None]
    velvet = MOSS * (1 + yellow * [0.5, 0.3, 0.05]) * (0.6 + 0.6 * over) * grain
    rgb += (velvet - rgb) * (0.92 * green)[..., None]
    cover, which, rim = crusts(rng, *lichen)
    kind = rng.choice(len(LICHEN), int(which.max()) + 1, p=OFTEN)
    tone = rng.uniform(0.75, 1.1, len(kind))
    # A crust is paler at its growing rim. It keeps the relief of the bark under it, and stays out of deep cracks.
    pale = LICHEN[kind[which]] * (tone[which] * (0.86 + 0.24 * smoothstep(0.45, 0.95, rim)))[..., None]
    pale = np.repeat(np.repeat(pale, 2, 0), 2, 1) * over**0.8
    cover = 0.9 * double(cover) * smoothstep(0.45, 0.8, over[..., 0])
    rgb += (pale - rgb) * cover[..., None]
    return rgb.clip(0, palest) ** (1 / 2.2)


def prepare(out):
    """Cut both sheets into `out`, unless they are there already."""
    recipes = (
        (SILK, materials.FLAKES, 61, [1.10, 1.0, 0.82], 0.125, (80, 0.011, 0.062), 0.12, 0.33),
        (MOSSY, materials.PLATES, 62, [1.16, 0.96, 0.72], 0.075, (34, 0.009, 0.040), 0.30, 0.33),
    )
    for name, scan, seed, hue, bright, lichen, moss, palest in recipes:
        if all((out / f"{name}_{kind}.png").exists() for kind in ("diff", "nor_gl", "arm")):
            continue
        tone = partial(weather, seed=seed, hue=np.array(hue), bright=bright, lichen=lichen, moss=moss, palest=palest)
        bark.strips(out, lambda kind, scan=scan: materials.scan_path(out, scan, kind), name, tone)
        print("BARK", name, flush=True)


def material(name, out, sheet):
    """A trunk's surface: one of the sheets under each point's tint."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = materials.material(name, rough=0.8)
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    sockets = []
    for kind in ("diff", "nor_gl", "arm"):
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(out / f"{sheet}_{kind}.png"), check_existing=True)
        if kind != "diff":
            tex.image.colorspace_settings.name = "Non-Color"
        sockets.append(tex.outputs[0])
    base = materials.mix(tree, sockets[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(base, shader.inputs["Base Color"])
    bump = tree.nodes.new("ShaderNodeNormalMap")
    bump.inputs["Strength"].default_value = 0.85
    tree.links.new(sockets[1], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    tree.links.new(materials.channels(tree, sockets[2])[1], shader.inputs["Roughness"])
    return mat
