"""Crossed cards cut from side projections of the portrait's coils."""

import numpy as np
from sculpt import smooth
from strands import norm, ringlets, scatter

# The two inner layers fill the volume under the tips. Farther away,
# a few cards still break the outline before the last level loses them.
DEPTHS = ((0.60, 0.70), (0.60, 0.70), (0.75,), (0.82,))
SHELL = (1000, 520, 352, 140)
PAIRS = (2250, 1125, 88)
TILE = 96
GROUND = 0.38


def underlayer(lengths, mask, distance, density):
    """Bring the supporting layers down to the skin before their colour fades."""
    taper = smooth(0.003, 0.021, distance) * smooth(0.24, 0.91, mask)
    return lengths * taper, density * smooth(0.30, 0.96, mask)


def shade(rgb, height, visibility):
    """A warm rim along the upper bend over a nearly black root."""
    # The ground has a warm, lit ridge and a shadow on its recessed side.
    rgb[:768] *= (visibility * (0.64 + 1.82 * height**1.35))[:, :, None]
    rgb[:768] *= [1.08, 0.96, 0.90]
    t = (np.arange(2 * TILE) % TILE) / TILE
    light = smooth(0.16, 0.84, t)
    rgb[768:960] *= (0.53 + light[:, None] * [0.94, 0.72, 0.60])[:, None, :]


def project(alpha, raster):
    """Bake open hooks, with a different spring axis and phase for every hair."""
    from boy import PORTRAIT_COILS

    rng = np.random.default_rng(945)
    for i in range(16):
        paths = []
        count = 2 + (i % 4 == 0)
        for j in range(count):
            _, _, _, radius, pitch, _ = PORTRAIT_COILS[(i + j) % 2]
            # Take part of one turn. Look obliquely along the spring axis
            # so the projected hook encloses a little clear space.
            growth = np.array([[rng.uniform(-0.17, 0.17), 1.0, 0.26]])
            strand = ringlets(
                rng,
                np.zeros((1, 3)),
                np.array([[0, 0, 1]]),
                growth,
                np.array([pitch]),
                radius,
                pitch,
                1,
                44,
            )[0][8:41, [0, 2]]
            # Turn the start of the hook down towards the scalp.
            x, y = strand[0] - strand.mean(0)
            strand = strand @ np.array([[y, -x], [-x, -y]])
            strand -= strand.min(0)
            h = rng.uniform(0.51, 0.64)
            width = rng.uniform(0.43, 0.51)
            strand *= [width, h] / strand.max(0)
            u = 0.055 if j == 0 else 0.945 - width if j == 1 else 0.25
            tip = (
                rng.uniform(0.81, 0.928)
                if j == 0
                else rng.uniform(0.65, 0.83)
                if j == 1
                else 0.59
            )
            strand += [u, tip - h]
            start = [strand[0, 0] + rng.uniform(-0.045, 0.045), 0.055]
            stem = np.linspace(start, strand[0], 12, endpoint=False)
            paths.append(np.vstack([stem, strand]))
        line = raster(np.array(paths), TILE)
        # A lock is about 0.4 mm across on a 5 mm card. Widen the
        # centreline symmetrically, preserving the holes between hooks.
        bundle = np.maximum.reduce(
            [
                np.roll(line, (x, y), axis=(0, 1))
                for y in range(-3, 4)
                for x in range(-3, 4)
                if x * x + y * y <= 9
            ]
        )
        y, x = divmod(i, 8)
        y = 768 + y * TILE
        x *= 128
        alpha[y : y + TILE, x : x + TILE] = bundle


def cards(append, p, n, faces, mask, distance, level):
    """Place crossed pairs on the outer ground, thinning over the last 12 mm."""
    rng = np.random.default_rng(446)
    count = PAIRS[level]
    # One sample per small cell avoids clumps of identical roots. The
    # taper belongs to the same masks that drive the baked undercoat.
    field = smooth(0.12, 0.92, mask) * smooth(0, 0.012, distance)
    roots, normals, edge = scatter(
        rng, (p, n, faces, None), 0.21 + 0.79 * field, 6 * count, field=field
    )
    cell = np.floor(roots / (0.0029, 0.004, 0.008)[level])
    _, first = np.unique(cell, axis=0, return_index=True)
    ids = np.sort(first)[:count]
    if len(ids) != count:
        raise ValueError("Too little scalp for the requested tuft spacing")
    root, normal, edge = roots[ids], normals[ids], edge[ids]
    tangent = norm(np.cross(normal, rng.normal(size=root.shape)))
    lean = np.tan(np.deg2rad(rng.uniform(-25, 25, (count, 1))))
    up = norm(normal + lean * tangent)
    a = norm(np.cross(up, rng.normal(size=root.shape)))
    across = np.vstack((a, np.cross(up, a)))
    height = 0.002 + edge * rng.uniform(0.002, 0.004, count)
    # Taller cards have broader turns. Keep a few loose 4 mm hooks
    # among the tighter 2 mm ones, even far inside the hairline.
    width = (height + 0.00095) * rng.uniform(0.87, 1.22, count)
    size = (1, 1.18, 1.36)[level]
    base = np.tile(root - normal * 0.00039, (2, 1))
    rise = size * np.tile(up * height[:, None], (2, 1))
    side = size * 0.5 * across * np.tile(width, 2)[:, None]
    points = np.stack(
        [base - side, base + side, base + rise + side, base + rise - side], 1
    )
    # A shared smooth normal keeps the two planes from flashing alternately
    # as the camera passes. The atlas supplies the smaller roll of each curl.
    light = norm(np.tile(normal, (2, 1)) + 0.10 * norm(np.cross(across, rise)))
    index = rng.integers(0, 16, count * 2)
    tile = np.column_stack((index % 8 * 128, 768 + index // 8 * TILE))
    uv = (tile[:, None] + TILE * np.array([[0, 0], [1, 0], [1, 1], [0, 1]])) / 1024
    shade = np.tile([0.42, 0.42, 0.85, 0.85], count * 2)
    coverage = np.repeat(np.tile(0.50 + 0.50 * edge, 2), 4)
    append(
        points.reshape(-1, 3),
        np.arange(count * 8).reshape(-1, 4),
        uv,
        3,
        np.repeat(light, 4, axis=0),
        np.tile([0.30, 0.30, 0.91, 0.91], count * 2),
        np.column_stack((shade, shade, shade, coverage)),
    )
