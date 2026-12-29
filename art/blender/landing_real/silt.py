"""Windrows of fine sediment left by the ebb, over the scanned brown mud."""

from pathlib import Path

import numpy as np
import OpenImageIO as oiio
from place import materials


def prepare(out):
    files = {k: materials.scan_path(out, materials.MUD, k) for k in ("diff", "disp", "nor_gl")}
    stamp = out / "silt.ready"
    if (
        stamp.is_file()
        and all(p.stat().st_mtime <= stamp.stat().st_mtime for p in (Path(__file__), *files.values()))
        and all(materials.path(out, materials.SILT, k).is_file() for k in files)
    ):
        return
    stamp.unlink(missing_ok=True)

    def read(kind):
        return oiio.ImageBuf(str(files[kind])).get_pixels(oiio.FLOAT)[:, :, :3]

    def write(kind, pixels):
        image = oiio.ImageBuf(np.ascontiguousarray(pixels.clip(0, 1), np.float32))
        if not image.write(str(materials.path(out, materials.SILT, kind)), oiio.UINT8):
            raise RuntimeError(image.geterror())

    # Filter across the repeat seam. The faster flow along the bank draws
    # fine grains out into long folds with short, broken lee slopes.
    height = read("disp")[:, :, 0]
    bed = height - height.mean()
    for axis, steps in [(0, (1, 2, 4, 8)), (1, (1, 2, 4, 8, 16, 32, 64))]:
        for step in steps:
            bed = 0.5 * bed + 0.25 * (np.roll(bed, step, axis) + np.roll(bed, -step, axis))
    t = np.arange(len(height), dtype=np.float32) * (2 * np.pi / len(height))
    x, y = t[None, :], t[:, None]
    phase = 21 * y - 7 * x + 1.8 * np.sin(3 * x + 2 * y) + 8 * bed
    wave = np.sin(phase + 0.54 * np.sin(phase)) * np.clip(0.52 + 2.1 * bed, 0, 1)
    drift = 0.5 + 0.41 * bed + 0.15 * (height - height.mean()) + 0.21 * wave
    write("disp", drift[:, :, None])
    rgb = read("diff")
    grain = rgb.mean(2)
    grain = 0.536 + 0.84 * (grain - grain.mean()) + 0.104 * bed + 0.027 * wave
    write("diff", grain[..., None] * np.array([1.04, 0.834, 0.65], np.float32))
    del rgb, grain
    normal = read("nor_gl")
    dy, dx = np.gradient(drift)
    # Retain the scan's fine isotropic facets above the broader drift.
    normal[:, :, 0] = 0.5 + 0.89 * (normal[:, :, 0] - 0.5) - 3.9 * dx
    normal[:, :, 1] = 0.5 + 0.89 * (normal[:, :, 1] - 0.5) + 3.9 * dy
    normal[:, :, 2] = 0.5 + np.sqrt(np.maximum(0, 0.25 - np.sum((normal[:, :, :2] - 0.5) ** 2, axis=2)))
    write("nor_gl", normal)
    stamp.touch()
