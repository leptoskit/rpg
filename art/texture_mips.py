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


def from_srgb(rgb):
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def to_srgb(rgb):
    return np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)


def levels(rgba, role, cutoff=None):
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
            if level and mask:
                out[..., 3] = preserve_coverage(out[..., 3], cutoff, coverage)
        yield np.rint(out.clip(0, 1) * 255).astype(np.uint8)


def encode(source, dest, role, target="bc7", quality=1, cutoff=None):
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        basis = Path(folder) / "basis.ktx2"
        files = []
        for level, data in enumerate(levels(pixels(source), role, cutoff)):
            if not level:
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
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for kind, data, target in (("colour", checker, "bc7"), ("normal", normals, "bc5"), ("data", checker, "bc7")):
            image = oiio.ImageBuf(np.ascontiguousarray(data))
            if not image.write(str(folder / "check.png"), oiio.UINT8):
                raise ValueError(image.geterror())
            encode(folder / "check.png", folder / "check.ktx2", kind, target)
    print(
        f"Linear checker {grey}, KTX2 sRGB BC7 and linear BC5/BC7 verified, cover {min(cover):.2%}..{max(cover):.2%}, max normal error {worst:.5f}"
    )
