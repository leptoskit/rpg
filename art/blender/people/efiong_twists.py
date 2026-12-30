"""Efiong's loose twists. Gather short coils along bent, crossed strips."""

import numpy as np
import tufts
from sculpt import smooth
from strands import norm, ringlets, scatter

DEPTHS = ((0.43, 0.76), (0.54, 0.88), (1.33,), (1.49,))
SHELL = (750, 520, 352, 140)
PIGMENT = (0.166, 0.150, 0.139)
GROUND = 0.29
# Keep minified, nearly edge-on tufts from reading as straight lines.
HOOK_CUTOFF = 0.49
TILE = tufts.TILE
BROW = (0.124, 0.089, 0.068)
underlayer = tufts.underlayer
core = tufts.core


def alpha_tiles():
    return {
        key: [x, y, size, HOOK_CUTOFF]
        for key, (x, y, size, _) in tufts.alpha_tiles().items()
    }


def project(alpha, raster):
    """A tuft contains loose ringlets around a denser knot of short ones."""
    from boy import PORTRAIT_COILS

    rng = np.random.default_rng(4667)
    for i in range(16):
        axis = np.broadcast_to([0, 1, 0], (14, 3)) + rng.normal(0, 0.62, (14, 3))
        _, _, _, radius, pitch, _ = PORTRAIT_COILS[i % 2]
        paths = ringlets(
            rng,
            np.zeros_like(axis),
            axis,
            axis,
            np.full(14, pitch * 1.59),
            radius,
            pitch,
            2,
            54,
        )[:, :, :2]
        # Project each turn around its own centre. Some hooks stand just
        # clear of the bundle. Only a few continue to the free end.
        paths -= paths.mean(1, keepdims=True)
        span = np.ptp(paths, axis=1).max(1)
        paths *= (rng.uniform(0.19, 0.46, len(paths)) / span)[:, None, None]
        paths += rng.normal(0, 0.146, (len(paths), 1, 2))
        paths = paths[np.abs(paths).max((1, 2)) < 0.465]
        if i >= 8:
            paths = paths[::2]
        line = raster(0.50 + paths, TILE)

        y, x = 768 + i // 8 * TILE, i % 8 * 128
        alpha[y : y + TILE, x : x + TILE] = line


def shade(rgb, height, visibility):
    tufts.shade(rgb, height, visibility)
    # Bright turns across the dense centre. Reserve the second row for
    # the thinner ringlets that catch the light outside each twist.
    rgb[768 : 768 + TILE] *= 0.87
    rgb[768 + TILE : 960] *= [1.32, 1.29, 1.23]


def roots(surface, mask, eye, count):
    # Start the hanging forelock at the front edge. Choose the next root
    # out in the largest gap so partings don't follow mesh or texture rows.
    rng = np.random.default_rng(1607)
    p, n = scatter(rng, surface, mask**4, 5400)
    start = np.argmin(np.linalg.norm(p - eye - [0.000, 0.002, 0.068], axis=1))
    keep = [start]
    distance = np.full(len(p), np.inf)
    while len(keep) < count:
        distance = np.minimum(distance, np.linalg.norm(p - p[keep[-1]], axis=1))
        keep.append(np.argmax(distance * rng.uniform(0.74, 1, len(p))))
    return p[keep], n[keep]


def grow(append, surface, crown, landmarks, level):
    eye = landmarks[36:48].mean(0)
    count, segments = [(416, 7), (285, 6), (107, 4), (38, 3)][level]
    p, n = roots(surface, crown, eye, count)
    rng = np.random.default_rng(7126)
    x, y, z = (p - eye).T
    high = smooth(0.003, 0.083, z)
    direction = norm(n + rng.normal(0, 0.39, p.shape) + [0, -0.12, -0.32])
    direction = norm(
        direction + n * np.maximum(0, 0.60 - (direction * n).sum(1))[:, None]
    )
    across = norm(np.cross(direction, rng.normal(size=p.shape)))
    other = np.cross(direction, across)
    length = (0.010 + high * 0.024) * rng.uniform(0.70, 1.05, count)
    # Taper above the ears and leave room around the single forehead curl.
    length *= 0.58 + 0.42 * smooth(0.002, 0.017, y + 0.24 * abs(x))
    length *= 1 + 0.17 * smooth(0.049, 0.021, abs(x)) * smooth(0.071, 0.017, y)
    # A few side locks grow past the denser cap and turn down at the ears.
    fringe = (
        smooth(0.053, 0.066, abs(x)) * smooth(0.016, 0.037, z) * smooth(0.076, 0.052, z)
    )
    length += 0.008 * fringe
    length[0] = 0.031
    t = np.linspace(0, 1, segments + 1)[None, :, None]
    phase = t * rng.uniform(7, 12, (count, 1, 1))
    bend = rng.normal(0, 0.18, p.shape) + [0, 0, -0.19]
    bend -= np.maximum(0, (bend * direction).sum(1))[:, None] * direction
    bend[:, 2] -= 0.34 * fringe
    mid = p[:, None] + (t * length[:, None, None] - 0.001) * direction[:, None]
    mid += t**2 * length[:, None, None] * bend[:, None]
    mid += (
        0.00150 * t * (np.sin(phase) * across[:, None] + np.cos(phase) * other[:, None])
    )
    mid[0] = (
        p[0]
        + np.concatenate(
            [0.0022 * np.sin(10 * t), -0.014 * np.sin(2.25 * t), -length[0] * t**1.35],
            2,
        )[0]
    )
    # At the tips gravity and the last turn of the coil carry the fibres
    # sideways. Keep a few longer locks around a dense, low crown.
    curl = smooth(0.64, 1, t)
    lean = norm(across + 0.72 * other + [0.0, 0.0, -0.68])
    mid[1:] += curl * (0.0043 * lean[1:, None] - 0.0026 * direction[1:, None])
    # Stagger short curl groups along the backbone of each twist. Each
    # pair has its own turn, so no straight strip runs the length of a lock.
    spine = mid[:, 1:].reshape(-1, 3)
    up = norm(np.diff(mid, axis=1).reshape(-1, 3))
    turn = norm(np.cross(up, rng.normal(size=up.shape)))
    axis = np.vstack([turn, np.cross(up, turn)])
    width = rng.uniform(0.0062, 0.0085, (count, 1, 1)) * (1, 1.12, 1.45, 1.92)[level]
    width[0] *= 0.66
    width = (
        width
        * (1.14 - 0.32 * t[:, 1:] ** 3)
        * rng.uniform(0.85, 1.16, (count, segments, 1))
    )
    half = np.tile(width.reshape(-1, 1), (2, 1))
    half[len(spine) :] *= 1.18
    centre = np.tile(spine, (2, 1))
    across = axis * half
    rise = np.tile(up, (2, 1)) * np.maximum(half, 0.0079)
    points = np.stack(
        [
            centre - rise - across,
            centre - rise + across,
            centre + rise + across,
            centre + rise - across,
        ],
        1,
    )
    outward = np.tile(np.repeat(n, segments, axis=0), (2, 1))
    # The engine reverses the normal on the back of a two-sided tuft.
    # Orient its normals to the winding, then curve them round the tips.
    face = norm(np.cross(axis, rise))
    sign = np.where((face * outward).sum(1) < 0, -1, 1)[:, None]
    normals = norm(
        0.52 * face[:, None]
        + sign[:, None] * (outward[:, None] + 0.69 * norm(points - centre[:, None]))
    )
    tiles = rng.integers(0, 8, len(points))
    tiles[len(spine) :] += 8
    tile = np.column_stack((tiles % 8 * 128, 768 + tiles // 8 * TILE))
    uv = (tile[:, None] + TILE * np.array([[0, 0], [1, 0], [1, 1], [0, 1]])) / 1024
    light = np.tile(t[:, 1:, 0], (2 * count, 1)).reshape(-1, 1)
    value = (0.51 + 0.44 * light) * rng.uniform(0.72, 1.06, (len(points), 1))
    shade = np.repeat(value, 4)
    append(
        points.reshape(-1, 3),
        np.arange(points.size // 3).reshape(-1, 4),
        uv,
        3,
        normals.reshape(-1, 3),
        np.repeat(0.26 + 0.68 * light, 4),
        np.column_stack([shade, shade, shade, np.ones_like(shade)]),
    )
