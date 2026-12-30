"""Pigment, coverage and relief for the brown hen, on coat and quill atlases."""

import numpy as np
from place.earth import png

# x, y, width, height from the upper left, in pixels.
TILES = {
    "body": (0, 0, 512, 512),
    "hackle": (512, 0, 256, 512),
    "wing": (768, 0, 256, 512),
    "tail": (0, 512, 256, 512),
    "flight": (256, 512, 256, 512),
    "scale": (512, 512, 256, 256),
    "skin": (768, 512, 256, 256),
    "horn": (512, 768, 256, 256),
    "eye": (768, 768, 256, 256),
}


def uv(tile, u, v):
    x, y, w, h = TILES[tile]
    if tile in ("tail", "flight"):
        return ((x + 5 + (w - 10) * u) / 512, 1 - (5 + (h - 10) * v) / 512)
    return ((x + 5 + (w - 10) * u) / 1024, 1 - (y + 5 + (h - 10) * v) / 1024)


def mix(a, b, f):
    return a + (np.asarray(b) - a) * np.clip(f, 0, 1)[..., None]


def coverts(u, v, kind):
    # The end of the previous row covers the root of the next. Alternate
    # rows sit half a feather apart. Barb angles follow each curved shaft.
    count, rows, base, edge = {
        "body": (48, 23, [59, 35, 22], [128, 77, 44]),
        "hackle": (22, 5, [34, 21, 14], [160, 92, 35]),
        "wing": (19, 12, [56, 29, 14], [133, 73, 35]),
    }[kind]
    x = u * count + 0.17 * np.sin(16 * v + 8 * np.pi * u) + 0.10 * np.cos(28 * np.pi * u - 8 * v)
    y = v * rows + 0.21 * np.sin(12 * np.pi * u + 5 * v) + 0.11 * np.sin(24 * np.pi * u - 11 * v)
    rgb = np.zeros((*u.shape, 3))
    relief = np.zeros_like(u)
    for overlap in (0, 1):
        row = np.floor(y) - overlap
        cross = x + 0.5 * row
        col = np.floor(cross)
        seed = np.sin(53 * col + row * 132.6) + 0.46 * np.sin(col * 16.2 - row * 2.43)
        t = y - row
        d = np.abs((cross - col - 0.5) * 1.65 + 0.09 * seed * (t - 0.5))
        end = 1.64 + 0.17 * seed - (0.71 if kind == "hackle" else 0.47) * d**2
        shaft = np.exp(-((d / 0.044) ** 2))
        fringe = np.maximum(d, (t - end + 0.49) * 1.7)
        bars = np.sin(82 * t - 42 * d + 4 * seed) + 0.51 * np.sin(129 * t - 48 * d + seed)
        if kind == "hackle":
            line = np.clip((fringe - 0.58 + 0.09 * t) * 3, 0, 1)
        else:
            line = np.exp(-(((fringe - 0.72) / 0.126) ** 2)) * 0.33 + 0.12 * t
        colour = mix(base, edge, line + 0.27 * shaft)
        pigment = 1 + 0.25 * seed + 0.12 * bars
        mask = (t < end) | (overlap == 0)
        rgb[mask] = (colour * pigment[..., None])[mask]
        relief[mask] = (1.7 * (1 - d * d) + 0.8 * t + 0.37 * shaft + 0.08 * bars)[mask]
    return rgb, relief


def bake(folder):
    rng = np.random.default_rng(715)
    colour = np.ones((1024, 1024, 4), np.float32)
    normal = np.zeros((1024, 1024, 3), np.float32)
    orm = np.zeros_like(normal)
    orm[:, :, 0] = 1
    for key, (x, y, w, h) in TILES.items():
        row, col = np.mgrid[:h, :w]
        u, v = (col + 0.5) / w, (row + 0.5) / h
        noise = rng.normal(0, 1, u.shape)
        rough = 0.71
        alpha = np.ones_like(u)
        if key in ("body", "hackle", "wing"):
            u = u + 0.005 * np.cos(36 * v + np.sin(46 * u) * 3) + 0.0014 * noise
            v = v + 0.005 * np.sin(u * 103 + v * 19)
            rgb, height = coverts(u, v, key)
            if key == "body":
                neck, hackle = coverts(u, v * 1.8, "hackle")
                weight = np.clip((0.50 - v + 0.04 * np.sin(33 * u)) * 7.1, 0, 1)
                rgb = mix(rgb, neck, weight)
                height = height * (1 - weight) + hackle * weight
            height *= 0.6
        elif key in ("tail", "flight"):
            # Split barbs are broad enough to survive the first few mips.
            tail = key == "tail"
            d = abs(2 * u - 1 + 0.076 * np.sin(5 * v))
            shaft = np.exp(-((d / 0.022) ** 2))
            barbs = v - 0.24 * d + 0.085 * d * d
            ribs = np.sin(572 * barbs) + 0.56 * np.sin(307 * barbs)
            cracks = np.clip((np.cos(barbs * 132 + 3 * np.sin(barbs * 37)) - 0.89) * 10, 0, 1)
            margin = 0.92 - 0.34 * (2 * v - 1.1) ** 4 - 0.16 * cracks - 0.026 * ribs
            alpha = np.clip(18 * np.minimum(margin - d, 0.98 - v - 0.15 * d * d - 0.006 * ribs) + 0.5, 0, 1)
            rgb = mix(
                [33, 24, 19] if tail else [94, 53, 29],
                [118, 73, 39] if tail else [202, 135, 74],
                0.43 * shaft + 0.15 * d + 0.44 * np.exp(-(((margin - d - 0.045) / 0.047) ** 2)),
            )
            fibres = np.sin(269 * barbs + 1.7 * np.sin(17 * d)) + 0.6 * np.sin(82 * barbs - 13 * d)
            specks = np.maximum(0, np.sin(74 * barbs + 7 * d) - 0.15) * np.exp(-(((d - 0.72) / 0.19) ** 2))
            rgb *= (0.91 + 0.09 * ribs + 0.084 * fibres + 0.31 * specks + 0.14 * np.sin(v * 9 + d * 2))[..., None]
            height = 0.9 * shaft + 0.19 * ribs + 0.2 * (1 - d)
            rough = 0.82
        elif key == "scale":
            ridges = (v * 23 + 0.09 * np.sin(u * 12)) % 1
            chips = np.exp(-((ridges / 0.14) ** 2))
            rgb = mix([141, 88, 34], [79, 42, 15], chips)
            height = 0.47 * (1 - chips) + noise * 0.25
            rough = 0.49
        else:
            height = noise * {"skin": 0.46, "horn": 0.07, "eye": 0.0}[key]
            rgb = np.full((*u.shape, 3), 245.0)
            rough = {"skin": 0.61, "horn": 0.38, "eye": 0.18}[key]
        rgb = rgb * (1 + noise[..., None] * (0.005 if key == "eye" else 0.041))
        if np.any(np.diff(rgb, axis=2) > 0):
            raise ValueError(f"Cool pigment in {key}")
        dy, dx = np.gradient(height)
        n = np.stack([-dx, dy, np.ones_like(dx)], axis=2)
        region = np.s_[y : y + h, x : x + w]
        normal[region] = 0.5 + 0.5 * n / np.linalg.norm(n, axis=-1, keepdims=True)
        colour[region][:, :, :3] = rgb / 255
        colour[region][:, :, 3] = alpha
        orm[region][:, :, 1] = rough
    for name, values in (("color", colour), ("normal", normal), ("orm", orm)):
        # Keep alpha coverage filtering away from the opaque body.
        png(folder / f"quills_{name}.png", values[512:, :512])
        values[512:, :512] = values[512, 520]
        png(folder / f"coat_{name}.png", values[:, :, :3])
