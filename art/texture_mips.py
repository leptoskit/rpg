"""Build GPU mip pyramids in linear light. Use Blender's NumPy and OpenImageIO."""

import math
import struct
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import OpenImageIO as oiio

oiio.attribute("threads", 4)


def pixels(path):
    # Height and mask values are independent of RGB, even at alpha zero.
    config = oiio.ImageSpec()
    config.attribute("oiio:UnassociatedAlpha", 1)
    image = oiio.ImageInput.open(str(path), config)
    if image is None:
        raise ValueError(oiio.geterror())
    try:
        raw = image.read_image(format=oiio.FLOAT)
        if raw is None:
            raise ValueError(image.geterror())
    finally:
        image.close()
    rgba = np.ones((*raw.shape[:2], 4), np.float32)
    if raw.shape[2] < 3:
        rgba[..., :3] = raw[..., :1]
        if raw.shape[2] == 2:
            rgba[..., 3] = raw[..., 1]
    else:
        rgba[..., : raw.shape[2]] = raw
    return rgba


def average(image):
    for axis in (0, 1):
        size = image.shape[axis]
        if size == 1:
            continue
        rows = np.moveaxis(image, axis, 0)
        if size % 2:
            # An odd reduction spans three texels. The contributions to
            # the left and right add to the width of the footprint minus one.
            weight = np.arange(size // 2, dtype=np.float32)[:, None, None]
            half = (rows[:-2:2] * (size // 2 - weight) + rows[1::2] * (size // 2) + rows[2::2] * (1 + weight)) / size
        else:
            half = (rows[::2] + rows[1::2]) * 0.5
        image = np.moveaxis(half, 0, axis)
    return image


def preserve_coverage(alpha, cutoff, coverage):
    # Choose the closest achievable count, including after UNORM8 rounding.
    # Equal alpha values and the last few tiny levels limit the precision.
    boundary = (math.ceil(cutoff * 255) - 0.5) / 255
    lo, hi = 0.0, 1.0
    while hi < 65536 and np.count_nonzero(alpha * hi >= boundary) < coverage * alpha.size:
        hi *= 2
    best = abs(np.count_nonzero(alpha >= boundary) / alpha.size - coverage), 1.0
    for _ in range(18):
        scale = (lo + hi) * 0.5
        error = np.count_nonzero(alpha * scale >= boundary) / alpha.size - coverage
        if best[0] == 0:
            break
        if abs(error) < best[0]:
            best = abs(error), scale
        if error < 0:
            lo = scale
        else:
            hi = scale
    return np.minimum(alpha * best[1], 1)


def ridges(alpha, strength):
    """Raise each texel by its height above its neighbours.

    Filtering turns a tangle of thin fibres into an even haze, and the alpha
    test then cuts that haze into plates. The ridges in it are the fibres.
    """
    near = np.pad(alpha, 2, mode="edge")
    for axis in (0, 1):
        near = np.apply_along_axis(np.convolve, axis, near, np.full(5, 0.2), "valid")
    return (alpha + strength * (alpha - near)).clip(0, 1)


def from_srgb(rgb):
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def to_srgb(rgb):
    return np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)


def bleed(rgb, covered):
    """Extend masked texels into the bilinear footprint without changing coverage."""
    for axis in (0, 1):
        rows = np.moveaxis(rgb, axis, 0)
        valid = np.moveaxis(covered, axis, 0)
        for direction in (1, -1):
            pixels, mask = rows[::direction], valid[::direction]
            np.copyto(pixels[1:], pixels[:-1], where=(mask[:-1] & ~mask[1:])[..., None])
        covered = covered.copy()
        grown = np.moveaxis(covered, axis, 0)
        grown[1:] |= valid[:-1]
        grown[:-1] |= valid[1:]


def levels(rgba, role, cutoff=None, *, tiles=None, ridge=0.0, pad_mask=False):
    image = rgba.copy()
    rgb = image[..., :3]
    if role == "colour":
        rgb[:] = from_srgb(rgb)
        if cutoff is not None:
            rgb *= image[..., 3:]
    elif role == "normal":
        rgb[:] = 2 * rgb - 1
    elif role != "data":
        raise ValueError(f"Unknown texture role {role}")
    mask = cutoff is not None and 0 < cutoff <= 1
    coverage = (image[..., 3] >= cutoff).mean() if mask else None
    # An atlas can mix cards with different vertex opacity. Match each
    # square at its effective threshold. Leave the rest of the map alone.
    regions = []
    for x, y, size, threshold in (tiles or {}).values():
        if any(v < 0 or int(v) != v for v in (x, y, size)):
            raise ValueError("Alpha tile coordinates must be whole pixels")
        x, y, size = int(x), int(y), int(size)
        area = image[y : y + size, x : x + size, 3]
        if not mask or size < 1 or area.shape != (size, size) or not 0 < threshold <= 1:
            raise ValueError("Invalid alpha tile")
        regions.append((x, y, size, threshold, (area >= threshold).mean()))
    for level in range(max(image.shape[:2]).bit_length()):
        if level:
            image = average(image)
        out = image.copy()
        rgb = out[..., :3]
        if role == "normal":
            normal = image[..., :3]
            length = np.linalg.norm(normal, axis=2, keepdims=True)
            normal[:] = np.where(length < 1e-7, np.array([0, 0, 1], np.float32), normal / length.clip(1e-7))
            rgb[:] = normal * 0.5 + 0.5
        elif role == "colour":
            if cutoff is not None:
                rgb /= out[..., 3:].clip(1e-8)
            rgb[:] = to_srgb(rgb)
            if level and regions:
                step = 1 << level
                for x, y, size, threshold, fraction in regions:
                    if x % step or y % step or size % step:
                        continue  # A texel would include a neighbouring tile.
                    tile = out[y // step : (y + size) // step, x // step : (x + size) // step, 3]
                    if ridge and tile.shape[0] > 12:
                        tile[:] = ridges(tile, ridge)
                    tile[:] = preserve_coverage(tile, threshold, fraction)
                    # At three BC7 blocks across or less, compression can move
                    # whole rows back over the cutoff. Separate the two sides.
                    if tile.shape[0] <= 12:
                        keep = tile >= threshold
                        margin = 0.28 if tile.shape[0] <= 6 else 0.12
                        tile[keep] = np.maximum(tile[keep], threshold + margin)
                        tile[~keep] = np.minimum(tile[~keep], threshold - margin)
            elif level and mask:
                out[..., 3] = preserve_coverage(out[..., 3], cutoff, coverage)
            if pad_mask and mask:
                bleed(rgb, out[..., 3] >= cutoff)
        yield np.rint(out.clip(0, 1) * 255).astype(np.uint8)


def encode(
    source, dest, role, target="bc7", quality=1, cutoff=None, *, tiles=None, ridge=0.0, max_side=None, pad_mask=False
):
    if max_side is not None and (type(max_side) is not int or max_side < 1):
        raise ValueError("Expected a positive pixel limit")
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        basis = Path(folder) / "basis.ktx2"
        files = []
        for level, data in enumerate(levels(pixels(source), role, cutoff, tiles=tiles, ridge=ridge, pad_mask=pad_mask)):
            # Drop full levels only after the role-specific filtering, so
            # adjacent models see the same linear colours and unit normals.
            if max_side is not None and max(data.shape[:2]) > max_side:
                continue
            if not files:
                height, width = data.shape[:2]
            path = Path(folder) / f"{level}.raw"
            path.write_bytes(data.tobytes())
            files.append(path)
        fmt = "R8G8B8A8_SRGB" if role == "colour" else "R8G8B8A8_UNORM"
        subprocess.run(
            [
                "ktx",
                "create",
                "--raw",
                "--width",
                str(width),
                "--height",
                str(height),
                "--levels",
                str(len(files)),
                "--format",
                fmt,
                "--encode",
                "uastc",
                "--threads",
                "4",
                "--uastc-quality",
                str(quality),
                *(["--normal-mode"] if target == "bc5" else []),
                *files,
                basis,
            ],
            check=True,
            timeout=180,
        )
        subprocess.run(["ktx", "transcode", "--target", target, basis, dest], check=True, timeout=90)
        subprocess.run(["ktx", "validate", dest], check=True, timeout=30)
        with dest.open("rb") as f:
            header = f.read(48)
        vk = struct.unpack_from("<I", header, 12)[0]
        expected = {"bc7": 145, "bc5": 141, "astc": 157}[target] + int(role == "colour")
        if vk != expected or struct.unpack_from("<I", header, 40)[0] != len(files):
            raise ValueError(f"Wrong KTX2 format or level count on {dest.name} ({vk}, expected {expected})")


def check():
    checker = np.ones((32, 32, 4), np.float32)
    y, x = np.indices(checker.shape[:2])
    checker[..., :3] = ((x + y) % 2)[..., None]
    grey = list(levels(checker, "colour"))[-1][0, 0, 0]
    if grey != 188:
        raise ValueError(f"Linear grey should round to 188, got {grey}")
    red_green = np.array([[[1, 0, 0, 0], [0, 1, 0, 1]]], np.float32)
    ordinary = list(levels(red_green, "colour"))[-1][0, 0]
    cutout = list(levels(red_green, "colour", 0.5))[-1][0, 0]
    if tuple(ordinary) != (188, 188, 0, 128) or tuple(cutout[:3]) != (0, 255, 0):
        raise ValueError("Height and transparency require different colour filters")
    stripe = np.repeat(np.repeat(red_green, 8, axis=1), 8, axis=0)
    for original, padded in zip(
        levels(stripe, "colour", 0.5), levels(stripe, "colour", 0.5, pad_mask=True), strict=True
    ):
        if not np.array_equal(original[..., 3], padded[..., 3]):
            raise ValueError("Mask padding changed the silhouette")
        middle = padded.shape[1] // 2
        if middle and not np.all(padded[:, middle - 1, :3] == [0, 255, 0]):
            raise ValueError("Missing leaf colour outside the mask")
    normals = checker.copy()
    normals[..., 1] = 0.5
    normals[..., 2] = 0.93
    worst = max(
        abs(np.linalg.norm(level[..., :3] / 127.5 - 1, axis=-1) - 1).max() for level in levels(normals, "normal")
    )
    if worst > 0.007:
        raise ValueError(f"Normal length error {worst}")
    y, x = np.indices((256, 256))
    leaf = np.ones((256, 256, 4), np.float32)
    leaf[..., 3] = (abs(y - 113 - 0.14 * x) < 18 + 16 * np.sin(x / 82)) & (x > 10) & (x < 244)
    cutoff = 0.63
    cover = [(m[..., 3] / 255 >= cutoff).mean() for m in levels(leaf, "colour", cutoff) if m.shape[0] >= 16]
    if max(abs(c / cover[0] - 1) for c in cover) > 0.05:
        raise ValueError(f"Cutout cover {cover}")
    # Identical fibres at different opacities need different corrections.
    # The rest of the atlas must retain its ordinary filtered alpha.
    x, y = np.indices((96, 96))
    hook = np.ones((96, 96, 4), np.float32)
    hook[..., 3] = (abs(np.hypot(x - 48, y - 53) - 28) < 6) & (x < 72)
    atlas = np.tile(hook, (1, 3, 1))
    tiles = {"tips": (0, 0, 96, 0.428), "crown": (96, 0, 96, 0.214)}
    for mip, plain in zip(levels(atlas, "colour", 0.124, tiles=tiles), levels(atlas, "colour", 0)):
        n = mip.shape[0]
        if n < 3:
            break
        if not np.array_equal(mip[:, 2 * n :], plain[:, 2 * n :]):
            raise ValueError("Alpha correction escaped its tiles")
        for column, threshold in enumerate((0.428, 0.214)):
            alpha = mip[:, column * n : (column + 1) * n, 3] / 255
            if abs((alpha >= threshold).mean() - hook[..., 3].mean()) > max(0.015, 0.5 / alpha.size):
                raise ValueError(f"Lost alpha coverage in tile {column} at {n} px")
            if n <= 6 and abs(alpha - threshold).min() < 0.20:
                raise ValueError(f"Fragile alpha in tile {column} at {n} px")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for kind, data, target in (("colour", checker, "bc7"), ("normal", normals, "bc5"), ("data", checker, "bc7")):
            image = oiio.ImageBuf(np.ascontiguousarray(data))
            if not image.write(str(folder / "check.png"), oiio.UINT8):
                raise ValueError(image.geterror())
            encode(folder / "check.png", folder / "check.ktx2", kind, target)
        # A cap between two levels must select the smaller complete mip.
        capped = folder / "capped.ktx2"
        encode(folder / "check.png", capped, "data", max_side=20)
        header = capped.read_bytes()[:48]
        if struct.unpack_from("<II", header, 20) != (16, 16) or struct.unpack_from("<I", header, 40)[0] != 5:
            raise ValueError("Expected the five levels from 16 px down to one")
    print(
        f"Linear checker {grey}, KTX2 sRGB BC7 and linear BC5/BC7 verified, cover {min(cover):.2%}..{max(cover):.2%}, max normal error {worst:.5f}"
    )
