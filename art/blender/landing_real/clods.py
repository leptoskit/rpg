"""Prepare the exposed, churned part of the Landing's tidal shelf."""

import shutil
from pathlib import Path

import numpy as np
import OpenImageIO as oiio
from handover import BANK_SCAN
from place import materials


def prepare(out, relief):
    """Keep the grain of the selected scan while bringing the clay back to its dry colour."""
    stamp = out / "crumb.ready"
    sources = {
        k: materials.scan_path(out, BANK_SCAN if k in ("arm", "diff") else relief, k)
        for k in ("arm", "diff", "disp", "nor_gl")
    }
    if (
        stamp.is_file()
        and stamp.read_text() == relief
        and all(f.stat().st_mtime <= stamp.stat().st_mtime for f in (Path(__file__), *sources.values()))
        and all(materials.path(out, materials.CRUMB, k).is_file() for k in sources)
    ):
        return
    stamp.unlink(missing_ok=True)

    def read(kind):
        return oiio.ImageBuf(str(sources[kind])).get_pixels(oiio.FLOAT)[:, :, :3]

    def write(kind, pixels):
        image = oiio.ImageBuf(np.ascontiguousarray(pixels.clip(0, 1), np.float32))
        if not image.write(str(materials.path(out, materials.CRUMB, kind)), oiio.UINT8):
            raise RuntimeError(image.geterror())

    def smooth(field, strides):
        for axis in (0, 1):
            for step in strides:
                field = 0.5 * field + 0.25 * (np.roll(field, step, axis) + np.roll(field, -step, axis))
        return field

    earth = read("diff").mean(2)
    local = smooth(earth, (1, 2, 4, 8, 16))
    # Suppress pale strands without crushing the dark pores between grains.
    straw = np.clip((earth - local - 0.044) * 15, 0, 1)
    earth -= straw * (earth - local)
    shutil.copyfile(sources["arm"], materials.path(out, materials.CRUMB, "arm"))
    height = read("disp")[:, :, 0]
    normals = read("nor_gl")
    if relief == BANK_SCAN:
        height += straw * (smooth(height, (1, 2, 4, 8)) - height)
        normals[:, :, :2] += straw[..., None] * (0.5 - normals[:, :, :2])
    else:
        # Take the middle frequencies of the second scan. Subtract broad
        # shelves on the torus before raising its 5–15 mm clumps.
        height = 0.5 + (height - smooth(height, (1, 2, 4, 8, 16, 32, 64))) * 1.65
        for axis in (0, 1):
            normals[:, :, axis] -= smooth(normals[:, :, axis], (1, 2, 4, 8, 16, 32)) - 0.5
    # In the exposed clay the pores retain moisture after the tops dry.
    # A 4–16 texel radius at this pitch isolates millimetre-scale pits.
    pores = np.maximum(0, smooth(height, (1, 2, 4, 8, 16)) - height)
    earth = 0.66 + 1.57 * (earth - earth.mean()) - np.minimum(0.38, pores * 2.34)
    write("diff", earth[..., None] * np.array([1.075, 0.875, 0.69], np.float32))
    write("disp", height[:, :, None])
    normals[:, :, :2] = 0.5 + (normals[:, :, :2] - 0.5) * 1.73
    normals[:, :, 2] = 0.5 + np.sqrt(np.maximum(0, 0.25 - np.sum((normals[:, :, :2] - 0.5) ** 2, axis=2)))
    write("nor_gl", normals)
    stamp.write_text(relief)
