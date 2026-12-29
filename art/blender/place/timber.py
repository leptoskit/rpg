"""End grain and bark for the three pieces of working timber."""

from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio
from place import materials


def cut(seed, *, chopped=False):
    """A square half metre across. Growth rings bend around the pith and a small knot."""
    rng = np.random.default_rng(seed)
    y, x = (np.mgrid[:1024, :1024].astype(np.float32) - 511.5) / 512
    x -= 0.057
    y += 0.088
    radius = np.hypot(x, y)
    a = np.arctan2(y, x)
    wave = np.sin(3 * a + 7 * radius) + 0.46 * np.sin(7 * a - 8 * radius)
    knot = np.hypot(x - 0.35, y + 0.17)
    radius *= 1 + 0.037 * wave + 0.013 * np.sin(11 * a)
    radius += 0.034 * np.exp(-((knot / 0.117) ** 2))
    ray = np.cos(303 * a + radius * 5) * np.cos(111 * a + radius * 3)
    pores = rng.normal(0, 1, radius.shape)
    bands = radius * 21 + 0.31 * np.sin(29 * radius) + 0.027 * pores
    bands = np.maximum(0, np.cos(2 * np.pi * bands)) ** 7
    checks = np.zeros_like(radius)
    for angle, stop, width in ((2.98, 0.21, 0.012), (-1.26, 0.42, 0.007), (0.69, 0.55, 0.007)):
        across = np.sin(a - angle) * radius + 0.003 * np.sin(49 * radius) + 0.001 * pores
        crack = np.clip((np.cos(a - angle) * radius - stop) * 3, 0, 1)
        checks += crack * np.exp(-((across / (0.001 + width * crack)) ** 2))
    tool = np.sin(140 * (x + 0.26 * y) + 0.37 * np.sin(y * 11))
    grain = 0.75 + 0.049 * wave + 0.042 * ray + 0.028 * tool + 0.043 * pores - 0.151 * bands
    grain -= 0.45 * checks + 0.21 * np.exp(-((knot / 0.05) ** 2))
    relief = 0.34 * grain - 1.9 * checks + 0.27 * tool
    if chopped:
        # Crossing blade strikes. The compressed lip catches the light on one side.
        for _ in range(31):
            angle = rng.choice([0.41, 1.8, 2.22]) + rng.normal(0, 0.19)
            u, v = x - rng.normal(0, 0.21), y - rng.normal(0, 0.21)
            along = (u * np.cos(angle) + v * np.sin(angle)) / rng.uniform(0.08, 0.31)
            across = (v * np.cos(angle) - u * np.sin(angle) + 0.004 * along**2) / rng.uniform(0.003, 0.009)
            groove = np.maximum(0, 1 - along**2) * (np.exp(-(across**2)) - 0.45 * np.exp(-((across - 1.6) ** 2)))
            grain -= 0.24 * groove
            relief -= 1.47 * groove
    dy, dx = np.gradient(relief)
    normals = np.stack((-dx, dy, np.ones_like(dx)), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    return grain[..., None] * [1, 0.78, 0.54], normals * 0.5 + 0.5


def working_wood(out):
    # Keep one draw per object. Pack the two cuts alongside the scan.
    mat = materials.material("working timber", out, materials.BARK)
    maps = [n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    ends = None
    for i, kind in enumerate(("colour", "normal")):
        path = out / f"timber_{kind}.png"
        source = Path(maps[i].image.filepath)
        if not path.exists() or path.stat().st_mtime < max(source.stat().st_mtime, Path(__file__).stat().st_mtime):
            if ends is None:
                ends = [cut(419), cut(123, chopped=True)]
            pixels = oiio.ImageBuf(str(source)).get_pixels(oiio.FLOAT)[:, :, :3]
            pixels[:, 1024:] = np.concatenate([end[i] for end in ends])
            image = oiio.ImageBuf(np.ascontiguousarray(pixels.clip(0, 1), np.float32))
            if not image.write(str(path), oiio.UINT8):
                raise RuntimeError(image.geterror())
        maps[i].image = bpy.data.images.load(str(path), check_existing=True)
        if i:
            maps[i].image.colorspace_settings.name = "Non-Color"
    return mat
