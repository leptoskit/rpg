"""A half-turn of timber. Nine family marks below a strip of chip carving."""

import bpy
import craft
import numpy as np
import OpenImageIO as oiio
from kit import smoothstep
from place.earth import png

WIDTH, HEIGHT = 256, 1024
ROWS = 80
DIVIDE = ROWS * craft.MARKS


def marks():
    a, b = np.meshgrid(
        (np.arange(DIVIDE) + 0.5) * craft.REGISTER / ROWS,
        (np.arange(WIDTH) + 0.5) * 0.49 / WIDTH - 0.245 + craft.STRIPS["carved"].metres / 2,
    )
    knife = craft.Carver(a, b, np.zeros_like(a), np.ones((*a.shape, 3)), np.full_like(a, 0.72))
    for k in range(craft.MARKS):
        craft.mark(knife, k, k * craft.REGISTER, 0)
    # Broaden the incision into a bevel, keeping the edges of adjoining
    # strokes separate. A ring runs right round the bottom of each mark.
    depth = -knife.height.T
    for _ in range(3):
        depth = np.maximum.reduce([depth, *(np.roll(depth, d, axis=i) - 0.0035 for i in (0, 1) for d in (-1, 1))])
    return np.maximum(depth, np.maximum(0, 0.009 - 0.003 * np.abs((np.arange(DIVIDE)[:, None] % ROWS) - 6)))


def chips():
    y, x = np.mgrid[: HEIGHT - DIVIDE, :WIDTH]
    # V cuts, with a pair of facets along each edge of the lozenges.
    fold = abs((x + 0.5) % 64 - 32)
    saw = abs(y - 22 - 0.66 * fold)
    cut = np.maximum(0, 0.012 - 0.0029 * abs(saw - 7))
    for mid, offset in [(77, 0), (150, 41), (243, 6)]:
        u = abs((x + offset) % 128 - 64)
        outer = abs(y - mid) + 0.44 * u
        cut = np.maximum(cut, 0.013 - 0.0029 * abs(outer - 27))
        cut = np.maximum(cut, 0.010 - 0.0027 * abs(outer - 17))
        cut = np.maximum(cut, 0.012 - 0.0015 * outer)
    for ring in (6, 111, 187, 196, 283, 298):
        cut = np.maximum(cut, 0.009 - 0.0023 * abs(y - ring))
    return cut


def timber(out, sapwood):
    """Carry the same dry grain through the cut, without baking its shadow."""
    depth = np.vstack([marks(), chips()])
    dy, dx = np.gradient(depth)
    slope = np.hypot(dx, dy)
    wear = smoothstep(0.00045, 0.0021, slope) * smoothstep(0.009, 0, depth)
    recess = smoothstep(0.002, 0.012, depth)
    wood = oiio.ImageBuf(str(out / "sapwood.png")).get_pixels(oiio.FLOAT)[::-1, 206 : 206 + WIDTH, :3]
    pigment = wood * (0.98 - 0.39 * recess + 0.31 * wear)[..., None]
    grain = np.mean(wood, axis=2)
    gy, gx = np.gradient(grain)
    normal = np.dstack((dx / 0.0025 - gx, dy / 0.005 - gy, np.ones_like(dx)))
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    rough = (0.81 - 0.12 * wear + 0.06 * recess).reshape(HEIGHT // 4, 4, WIDTH // 4, 4).mean((1, 3))
    surface = np.dstack((np.ones_like(rough), rough, np.zeros_like(rough)))
    material = sapwood.copy()
    material.name = "chip carving"
    textures = [n for n in material.node_tree.nodes if n.type == "TEX_IMAGE"]
    for node, name, pixels in zip(
        textures, ("colour", "normal", "surface"), (pigment, normal * 0.5 + 0.5, surface), strict=True
    ):
        path = out / f"carving_{name}.png"
        png(path, pixels[::-1])
        node.image = bpy.data.images.load(str(path))
        if name != "colour":
            node.image.colorspace_settings.name = "Non-Color"
    return material
