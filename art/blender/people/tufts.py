"""Crossed cards cut from side projections of the portrait's coils."""

import numpy as np
from sculpt import smooth
from strands import norm, ringlets, scatter

# Keep the whole silhouette budget in one layer at a distance. Only
# the nearest two levels have enough faces for a separate inner layer.
DEPTHS = ((0.68, 0.70), (0.68, 0.70), (0.78,), (0.84,))
SHELL = (1000, 520, 352, 140)
PAIRS = (2250, 1125, 88)
TILE = 96
GROUND = 0.47
HOOK_CUTOFF = 0.214


def alpha_tiles():
    """Hook squares in the PNG, top-down. Short cards have half the opacity."""
    return {
        str(i): [
            float(i % 8 * 128),
            float(256 - (1 + i // 8) * TILE),
            float(TILE),
            HOOK_CUTOFF * (2 if i < 8 else 1),
        ]
        for i in range(16)
    }


def underlayer(lengths, mask, distance, density, level):
    """Bring the supporting layers down to the skin before their colour fades."""
    taper = smooth(0.003, 0.021, distance) * smooth(0.24, 0.91, mask)
    if level >= 2:
        # Carry the dense backing in the outer layer's vertex alpha.
        # Keep the transition down on the scalp, below the silhouette.
        density *= 1 + 1.17 * smooth(0.005, 0.015, distance)
    return lengths * taper, density * smooth(0.30, 0.96, mask)


def core(x, y, z, height, density, distance):
    """Keep the sky out of the crown without a solid line above the brow."""
    # The painted roots extend down the forehead. Limit their reach by
    # measuring back from the eyes as well as in from the bare skin.
    distance = np.minimum(distance, y + 0.004)
    ripple = 0.0048 * np.sin(421 * x + 603 * y - 187 * z)
    ripple += 0.0027 * np.cos(689 * x - 197 * y + 359 * z)
    inside = smooth(0.020, 0.036, distance + ripple)
    loft = height * smooth(0.020, 0.039, distance)
    return loft, 1.72 * density * inside**2


def shade(rgb, height, visibility):
    """A warm rim along the upper bend over a nearly black root."""
    # The ground has a warm, lit ridge and a shadow on its recessed side.
    rgb[:768] *= (visibility * (0.64 + 1.82 * height**1.35))[:, :, None]
    rgb[:768] *= [1.08, 0.96, 0.90]
    t = (np.arange(2 * TILE) % TILE) / TILE
    light = smooth(0.16, 0.84, t)
    rgb[768:960] *= (0.68 + light[:, None] * [0.75, 0.74, 0.73])[:, None, :]


def project(alpha, raster, *, single=False):
    """Bake open hooks, with a different spring axis and phase for every hair."""
    from boy import PORTRAIT_COILS

    rng = np.random.default_rng(945)
    for i in range(16):
        paths = []
        for j in range(1 if single else 2):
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
            h = rng.uniform(0.55, 0.68)
            width = rng.uniform(0.47, 0.56)
            strand *= [width, h] / strand.max(0)
            u = (1 - width) / 2 if single else 0.055 if j == 0 else 0.945 - width
            tip = rng.uniform(0.81, 0.928) if j == 0 else rng.uniform(0.736, 0.83)
            strand += [u, tip - h]
            start = [strand[0, 0] + rng.uniform(-0.045, 0.045), 0.055]
            stem = np.linspace(start, strand[0], 12, endpoint=False)
            paths.append(np.vstack([stem, strand]))
        line = raster(np.array(paths), TILE)
        # A lock is about 0.5 mm across on a 6 mm card. Widen the
        # centreline symmetrically, preserving the holes between hooks.
        bundle = np.maximum.reduce(
            [
                np.roll(line, (x, y), axis=(0, 1))
                for y in range(-3, 4)
                for x in range(-3, 4)
                if x * x + y * y <= (4 if single else 10)
            ]
        )
        y, x = divmod(i, 8)
        y = 768 + y * TILE
        x *= 128
        alpha[y : y + TILE, x : x + TILE] = bundle


def clump(points, normals):
    """Rounded locks in rest space. Half a wave spans about 8–15 mm."""
    waves = np.array(
        [[289, -121, 91], [77, 254, 167], [-99, 116, 319], [207, 196, -167]]
    )
    phase = points @ waves.T
    crest = np.sin(phase).mean(axis=1)
    # Tilt the fibres away from the top of each lock, with no change
    # in the component perpendicular to the skin before normalisation.
    gradient = np.cos(phase) @ waves * (0.0024 / len(waves))
    tangent = gradient - (gradient * normals).sum(1)[:, None] * normals
    return crest, norm(normals - tangent)


def cards(
    append,
    p,
    n,
    faces,
    mask,
    distance,
    level,
    *,
    count=None,
    skin=None,
    silver=False,
    eye_centre=None,
):
    """Place crossed pairs on the outer ground, thinning over the last 12 mm."""
    rng = np.random.default_rng(446)
    if count is None:
        count = PAIRS[level]
    # One sample per small cell avoids clumps of identical roots. The
    # taper belongs to the same masks that drive the baked undercoat.
    field = smooth(0.12, 0.92, mask) * smooth(0, 0.012, distance)
    samples = field if skin is None else np.column_stack((field, skin))
    roots, normals, sample = scatter(
        rng, (p, n, faces, None), 0.21 + 0.79 * field, 6 * count, field=samples
    )
    edge = sample if skin is None else sample[:, 0]
    cell = np.floor(roots / (0.0029, 0.004, 0.008)[level])
    _, first = np.unique(cell, axis=0, return_index=True)
    ids = np.sort(first)[:count]
    if len(ids) != count:
        raise ValueError("Too little scalp for the requested tuft spacing")
    root, normal, edge = roots[ids], normals[ids], edge[ids]
    if silver:
        crest, normal = clump(root, normal)
    tangent = norm(np.cross(normal, rng.normal(size=root.shape)))
    lean = np.tan(np.deg2rad(rng.uniform(-25, 25, (count, 1))))
    up = norm(normal + lean * tangent)
    a = norm(np.cross(up, rng.normal(size=root.shape)))
    across = np.vstack((a, np.cross(up, a)))
    # Shorter locks above the ears stay close to the tapering ground.
    height = 0.002 + edge * rng.uniform(0.0017, 0.0026, count)
    height *= 1 - 0.22 * smooth(0.71, 0.97, abs(normal[:, 0]))
    bind = None
    if skin is not None:
        # Follow the same barycentric root on the face through every shape.
        # Both planes of each pair must move as a unit, including their tips.
        bind = np.repeat(np.tile(sample[ids, 1:], (2, 1)), 4, axis=0)
        height *= 0.72
    # Taller cards have broader turns. Keep a few loose 4 mm hooks
    # among the tighter 2 mm ones, even far inside the hairline.
    width = (height + 0.00105 + edge * 0.0022) * rng.uniform(0.87, 1.22, count)
    if silver:
        # A single open turn on each plane, longest on the hanging whiskers.
        width = rng.uniform(0.004, 0.0076, count)
        height = rng.uniform(0.005, 0.0115, count) * (0.85 + 0.34 * crest)
        x, y, z = (root if eye_centre is None else root - eye_centre).T
        if skin is None:
            pepper = 0.18 + 0.34 * smooth(0.043, 0.156, y)
            height *= 0.64 + 0.36 * edge
        else:
            chin = smooth(-0.053, -0.09, z) * smooth(0.054, 0.023, abs(x))
            pepper = 0.39 - 0.35 * chin
            lip = smooth(0.032, 0.022, abs(x)) * smooth(-0.061, -0.049, z)
            height *= 0.58 + 0.18 * chin + 0.34 * lip
            fall = 0.44 + 0.51 * chin + 0.72 * lip
            up = norm(up - np.array([0, 0, 1]) * fall[:, None])
            a = norm(np.cross(up, across[count:]))
            across = np.vstack((a, np.cross(up, a)))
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
    # Give the short hooks their own row so they can keep their coverage
    # at a different alpha threshold from the crown in every mip.
    short = np.tile(edge < 0.56, 2)
    index = rng.integers(0, 8, count * 2) + 8 * ~short
    tile = np.column_stack((index % 8 * 128, 768 + index // 8 * TILE))
    uv = (tile[:, None] + TILE * np.array([[0, 0], [1, 0], [1, 1], [0, 1]])) / 1024
    shade = np.tile([0.42, 0.42, 0.85, 0.85], count * 2)
    visibility = np.tile([0.30, 0.30, 0.91, 0.91], count * 2)
    if silver:
        # A subpixel card can cover a sample far from the pixel centre.
        # Extrapolating a light tip there produces a white flash. Keep
        # the gradient in the filtered hook texture for silver hair.
        grey = np.where(rng.random(count) < pepper, 0.25, 0.79)
        shade = np.repeat(np.tile(grey * (0.94 + 0.06 * crest), 2), 4)
        visibility.fill(0.67)
    coverage = np.repeat(np.where(short, 0.5, 1.0), 4)
    append(
        points.reshape(-1, 3),
        np.arange(count * 8).reshape(-1, 4),
        uv,
        3,
        np.repeat(light, 4, axis=0),
        visibility,
        np.column_stack((shade, shade, shade, coverage)),
        bind,
    )
