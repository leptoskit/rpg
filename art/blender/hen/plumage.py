"""Pigment, coverage and relief for both hens, on coat and quill atlases."""

import feather_bake
import numpy as np
from place.earth import png

# x, y, width, height from the upper left, in pixels.
TILES = {
    "body": (0, 0, 512, 512),
    "hackle": (512, 0, 256, 512),
    "wing": (768, 0, 256, 512),
    "comb": (0, 0, 256, 288),
    "down": (0, 288, 256, 224),
    "flight": (256, 0, 256, 512),
    "tail": (0, 512, 512, 512),
    "scale": (512, 512, 256, 176),
    "dust": (512, 688, 256, 80),
    "skin": (768, 512, 256, 256),
    "horn": (512, 768, 256, 256),
    "eye": (768, 768, 256, 256),
}


CUTOUTS = {"comb", "flight", "down"}


def uv(tile, u, v):
    x, y, w, h = TILES[tile]
    size = 512 if tile in CUTOUTS else 1024
    # A vane viewed edge-on reads across many texels. Keep the tail's
    # outer row clear of the ivory beak tile in the coarser mips.
    pad = 64 if tile == "tail" else 5
    return ((x + pad + (w - 2 * pad) * u) / size, 1 - (y + pad + (h - 2 * pad) * v) / size)


def mix(a, b, f):
    return a + (np.asarray(b) - a) * np.clip(f, 0, 1)[..., None]


def bake(folder):
    detail = feather_bake.barbs(folder)
    pigment, relief = feather_bake.project()
    rng = np.random.default_rng(715)
    coat = np.ones((1024, 1024, 3), np.float32)
    quills = np.ones((512, 512, 4), np.float32)
    atlases = [(rgb, np.zeros_like(rgb[:, :, :3]), np.zeros_like(rgb[:, :, :3])) for rgb in (coat, quills)]
    for key, (x, y, w, h) in TILES.items():
        colour, normal, orm = atlases[key in CUTOUTS]
        row, col = np.mgrid[:h, :w]
        u, v = (col + 0.5) / w, (row + 0.5) / h
        noise = rng.normal(0, 1, u.shape)
        rough = 0.71
        alpha = np.ones_like(u)
        scan = detail[row % 256, col % 256]
        baked = None
        if key in ("body", "hackle", "wing"):
            x0 = 0 if key == "hackle" else x
            rgb = pigment[:h, x0 : x0 + w]
            baked = relief[:h, x0 : x0 + w]
            height = scan * 0.44 + noise * 0.12
            rough = 0.8
        elif key == "down":
            d = 2 * u - 1
            along = v - 0.51 * abs(d) + 0.15 * d * d + 0.014 * np.sin(18 * d + v * 7)
            fringe = (
                0.46 * np.sin(62 * along + 2 * np.sin(21 * d)) + 0.28 * np.cos(142 * along) + 0.17 * np.cos(331 * along)
            )
            width = 0.98 - (2 * v - 1.14) ** 2 * 0.57
            alpha = np.clip(5 * (np.minimum(width - abs(d), 1 - v - 0.23 * d * d) + fringe * v * 0.81 - 0.12), 0, 1)
            rgb = mix([46, 29, 17], [106, 73, 47], 0.28 + 0.42 * v + fringe * 0.55)
            height = fringe * 0.31 + scan * 0.18
            rough = 0.9
        elif key in ("tail", "flight"):
            # Split barbs are broad enough to survive the first few mips.
            tail = key == "tail"
            d = abs(2 * u - 1 + 0.076 * np.sin(5 * v))
            shaft = np.exp(-((d / 0.022) ** 2))
            barbs = v - 0.24 * d + 0.085 * d * d
            ribs = np.sin(572 * barbs) + 0.56 * np.sin(307 * barbs)
            cracks = np.clip((np.cos(barbs * 132 + 3 * np.sin(barbs * 37)) - 0.89) * 10, 0, 1)
            margin = 0.92 - 0.34 * (2 * v - 1.1) ** 4 - 0.08 * cracks - 0.026 * ribs
            alpha = np.clip(18 * np.minimum(margin - d, 0.98 - v - 0.09 * d * d - 0.006 * ribs) + 0.5, 0, 1)
            rgb = mix(
                [23, 17, 14] if tail else [69, 42, 27],
                [61, 41, 29] if tail else [155, 102, 64],
                0.43 * shaft + 0.15 * d + 0.44 * np.exp(-(((margin - d - 0.045) / 0.047) ** 2)),
            )
            fibres = np.sin(269 * barbs + 1.7 * np.sin(17 * d)) + 0.6 * np.sin(82 * barbs - 13 * d)
            specks = np.maximum(0, np.sin(74 * barbs + 7 * d) - 0.15) * np.exp(-(((d - 0.72) / 0.19) ** 2))
            rgb *= (0.91 + 0.09 * ribs + 0.084 * fibres + 0.31 * specks + 0.14 * np.sin(v * 9 + d * 2))[..., None]
            height = scan * 0.24 + 0.9 * shaft + 0.19 * ribs + 0.2 * (1 - d)
            rough = 0.82
        elif key in ("scale", "dust"):
            # Scutes across the front, smaller pebbly scales behind.
            front = np.maximum(0, np.cos(2 * np.pi * (u - 0.5)))
            across = u * 17 + 1.5 * np.sin(2 * np.pi * u) + 0.13 * np.sin(18 * v + u * 6)
            along = v * (12 if key == "dust" else 24) + 0.17 * np.sin(u * 24 + v * 9)
            col = (across + 0.5 * np.floor(along) + 0.05 * np.sin(31 * v)) % 1 - 0.5
            row = (along + 1.3 * col**2 + 0.08 * np.sin(51 * u)) % 1
            rim = np.maximum(np.exp(-((row / 0.15) ** 2)), np.exp(-(((0.5 - abs(col)) / 0.067) ** 2)))
            rgb = mix([130, 97, 39], [78, 49, 15], rim * (0.6 + 0.35 * front))
            if key == "dust":
                dust = 0.43 + 0.12 * np.sin(20 * u + 14 * v) + 0.13 * noise
                rgb = rgb * (1 - dust[..., None]) + np.array([112, 72, 43]) * dust[..., None]
            height = 0.55 * (1 - rim) + 0.15 * noise + 0.21 * row
            rough = 0.81 if key == "dust" else 0.62
        else:
            height = noise * {"comb": 0.35, "skin": 0.46, "horn": 0.07, "eye": 0.0}[key]
            rgb = np.full((*u.shape, 3), 245.0)
            rough = {"comb": 0.65, "skin": 0.61, "horn": 0.38, "eye": 0.18}[key]
        if key in ("skin", "comb"):
            wrinkle = np.sin(87 * u + 3 * np.sin(9 * v) + 2 * np.sin(28 * u + 17 * v))
            height += 0.7 * wrinkle
            rgb *= (0.84 + 0.13 * wrinkle + 0.08 * noise)[..., None]
        rgb = rgb * (1 + noise[..., None] * (0.005 if key == "eye" else 0.041))
        if np.any(np.diff(rgb, axis=2) > 0):
            raise ValueError(f"Cool pigment in {key}")
        dy, dx = np.gradient(height)
        n = np.stack([-dx, dy, np.ones_like(dx)], axis=2)
        if baked is not None:
            n[:, :, :2] += baked[:, :, :2] * 0.74
        region = np.s_[y : y + h, x : x + w]
        normal[region] = 0.5 + 0.5 * n / np.linalg.norm(n, axis=-1, keepdims=True)
        colour[region][:, :, :3] = rgb / 255
        if key in CUTOUTS:
            colour[region][:, :, 3] = alpha
        orm[region][:, :, 0] = 1
        orm[region][:, :, 1] = rough
    for atlas, images in zip(("coat", "quills"), atlases, strict=True):
        for channel, data in zip(("color", "normal", "orm"), images, strict=True):
            png(folder / f"{atlas}_{channel}.png", data)
        silver = images[0].copy()
        for key in ("flight", "down") if atlas == "quills" else ("body", "wing", "hackle", "tail"):
            x, y, w, h = TILES[key]
            patch = silver[y : y + h, x : x + w, :3]
            tone = patch @ [0.5, 0.38, 0.12]
            # A dark shaft with a broad pale margin, charcoal rectrices.
            grey = np.clip((tone - 0.09) * (1.25 if key == "tail" else 2.42) + 0.11, 0.04, 0.84)
            patch[:] = grey[..., None] * [1, 0.98, 0.955]
        png(folder / f"grey_{atlas}_color.png", silver)
