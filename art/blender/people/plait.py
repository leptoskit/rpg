"""Project a six-pair repeat of real Blender hair curves into the game fibre atlas."""

from functools import cache

import bpy
import numpy as np
from sculpt import smooth
from strands import norm

PITCH = 0.015
PAIRS = 6
WIDTH = 2 * 768
HEIGHT = 384
ANGLE = 2 * np.pi * 0.6
# White hair in linear light, a little warm: the sky adds its own blue.
SILVER = np.array([0.83, 0.77, 0.71])
# A bundle is this many locks side by side round its middle, and they wind
# round it this many times in the repeat.
LOCKS, WIND = 12, 6


def weave(rng):
    """Three interlaced bundles. Each curl closes over the 90 mm repeat."""
    t = np.linspace(0, 1, WIDTH + 1)[None]
    turn = PAIRS * t
    phase = turn + 0.077 * np.sin(4 * np.pi * t) + 0.019 * np.sin(2 * np.pi * turn)
    n = 360
    count = 3 * n
    a = 2 * np.pi / 3 * (phase + 0.125 + np.repeat(np.arange(3), n)[:, None])
    # A lock crosses above one neighbour and returns below the other.
    side = 0.00436 * np.sin(a)
    high = 0.00334 * np.sin(2 * a)

    def spin(lo, hi):
        return (
            2 * np.pi * (t * rng.integers(lo, hi, (count, 1)) + rng.random((count, 1)))
        )

    orbit = -spin(4, 8)
    radius = 0.00446 * rng.random((count, 1)) ** 0.43
    curl = spin(38, 89) + 0.34 * np.sin(spin(6, 18))
    size = rng.uniform(0.000042, 0.00014, (count, 1))
    loose = np.arange(count) % 5 == 0
    # Some fibres lift off a bundle for part of a turn and sink back in.
    lift = np.maximum(0, np.cos(spin(5, 10))) ** 4
    size = size + 0.00043 * lift * loose[:, None]
    radius[loose] = rng.uniform(0.00385, 0.0045, (loose.sum(), 1))
    # A loose hair rises in a longer arc over the tight kink of its curl.
    radius = radius + 0.00235 * lift * loose[:, None]
    side += radius * np.cos(orbit) + size * np.sin(curl)
    high += 0.84 * radius * np.sin(orbit) + size * np.cos(curl)
    along = np.broadcast_to(turn * PITCH, side.shape)
    points = np.stack([along, side, high], axis=2).astype("f")
    thickness = rng.uniform(0.000028, 0.000057, (count, 1)) * (
        1 + 0.10 * np.cos(spin(8, 17))
    )
    curves = bpy.data.hair_curves.new("Plait study")
    curves.add_curves([WIDTH + 1] * count)
    curves.attributes["position"].data.foreach_set("vector", points.ravel())
    radii = curves.attributes.new("radius", "FLOAT", "POINT")
    radii.data.foreach_set("value", thickness.astype("f").ravel())
    # Where each fibre is on its way round its bundle, for the locks.
    around = curves.attributes.new("orbit", "FLOAT", "POINT")
    around.data.foreach_set("value", orbit.astype("f").ravel())
    return curves


def greying(white, fibre, orbit, count):
    """Where the plait shows a hair that has lost its pigment.

    `white` is the share of them, or one share for each of the three bundles:
    a plait with one white bundle shows it as every other lump along a side.
    `fibre` is the hair seen at each place, and `orbit` how far round its
    bundle that hair is there.

    White hairs keep together. A lock winds round its bundle, and most of it
    is white or most of it dark, so it comes to the top as a pale thread a
    millimetre or two wide. The same share spread hair by hair is only a
    paler brown: at any distance it is the mean of the two colours.

    A lock is a place in the bundle, not a set of hairs. The fibres wind at
    different rates, so one that crosses from a lock to the next changes
    colour there. At eight texels to the millimetre no single hair can be
    followed that far.
    """
    bundle = fibre // (count // 3)
    share = np.broadcast_to(np.asarray(white, float), 3)[bundle]
    rng = np.random.default_rng(round(float(np.mean(white)) * 1000) + 71)
    along = np.arange(fibre.shape[1]) / fibre.shape[1]
    lock = ((-orbit / (2 * np.pi) - WIND * along) % 1 * LOCKS).astype(int) % LOCKS
    # As many locks under any share as that share of them.
    together = np.stack(
        [(rng.permutation(LOCKS) + rng.random(LOCKS)) / LOCKS for _ in range(3)]
    )
    return 0.7 * together[bundle, lock] + 0.3 * rng.random(count)[fibre] < share


def project(curves, rng, white=None, dark=(1.0, 0.86, 0.74)):
    """Radial cylinder intersections, retaining the nearest fibre and its normal."""
    xyz = np.empty((len(curves.points), 3), "f")
    curves.attributes["position"].data.foreach_get("vector", xyz.ravel())
    radius = np.empty(len(xyz), "f")
    curves.attributes["radius"].data.foreach_get("value", radius)
    xyz = xyz.reshape(-1, WIDTH + 1, 3)
    if not np.allclose(xyz[:, 0, 1:], xyz[:, -1, 1:], atol=1e-8):
        raise ValueError("Open curl at the plait tile boundary")
    radius = radius.reshape(-1, WIDTH + 1)[:, :-1]
    _, y, z = xyz[:, :-1].transpose(2, 0, 1)
    z = z + 0.0014
    reach = np.maximum(np.hypot(y, z), 0.0001)
    # Unwrap the braids cylindrically. At each longitudinal sample,
    # intersect radial rays with the tilted hair cylinders. The greatest
    # distance along a ray is both the visible hair and the cap depth.
    dy, dz = (
        np.roll(xyz[:, :-1, 1:], -1, axis=1) - np.roll(xyz[:, :-1, 1:], 1, axis=1)
    ).transpose(2, 0, 1) / (2 * PITCH * PAIRS / WIDTH)
    cross = (dy * z - dz * y) / reach
    high = (dy * y + dz * z) / reach
    unit = ANGLE * 0.007 / HEIGHT
    projected = radius * np.sqrt(1 + cross**2) * HEIGHT / (ANGLE * reach)
    row = np.arctan2(y, z) * HEIGHT / ANGLE + HEIGHT / 2
    centre = np.rint(row).astype(int)
    depth = np.zeros((HEIGHT, WIDTH))
    hit = np.zeros((HEIGHT, WIDTH), int)
    for delta in range(-2, 3):
        j = centre + delta
        dist = (j - row) / projected
        take = (abs(dist) < 1) & (j >= 0) & (j < HEIGHT) & (reach > 0.0015)
        ray, col = np.nonzero(take)
        texel = j[ray, col], col
        top = reach[ray, col] + radius[ray, col] * np.sqrt(1 - dist[ray, col] ** 2)
        np.maximum.at(depth, texel, top)
        front = top == depth[texel]
        hit[texel[0][front], col[front]] = ray[front]
    index = hit, np.arange(WIDTH)
    ny = np.clip((np.arange(HEIGHT)[:, None] - row[index]) / projected[index], -1, 1)
    nz = np.sqrt(1 - ny**2)
    nx = -(cross[index] * ny + high[index] * nz)
    normal = norm(np.stack([nx, ny, nz], axis=2))
    coverage = depth > 0

    # Recesses miss part of the sky. Keep the light on the exposed curls.
    horizon = np.zeros_like(depth)
    for d in (2, 6, 15):
        for axis in (0, 1):
            for sign in (-1, 1):
                higher = np.roll(depth, d * sign, axis) - depth
                horizon += np.clip(higher / (d * unit), 0, 1) / 12
    pigment = rng.uniform(0.055, 0.151, len(xyz))[hit]
    # The high side of a crossing sees more sky than the fibres below it.
    crest = smooth(0.0061, 0.0086, depth)
    shade = np.maximum(0.059, 0.74 - 1.89 * horizon + 1.34 * crest)

    rgb = (pigment * shade)[:, :, None] * [0.985, 0.968, 0.98]
    # The exposed tops catch cooler light. Retain the dark recesses.
    rgb *= 1 + crest[:, :, None] * [0.26, 0.27, 0.285]
    if white is not None:
        # Light passes from one pale hair to the next, which fills the
        # hollows between them. A dark hair beside them stays dark.
        orbit = np.empty(len(curves.points), "f")
        curves.attributes["orbit"].data.foreach_get("value", orbit)
        orbit = orbit.reshape(-1, WIDTH + 1)[hit, np.arange(WIDTH)]
        pale = greying(white, hit, orbit, len(xyz))
        silver = (pigment / 0.151 * (0.30 + 0.70 * shade.clip(0, 1) ** 0.5))[:, :, None]
        rgb = np.where(pale[:, :, None], silver * SILVER, rgb * dark)
    roughness = np.clip(
        0.38 + 0.30 * horizon - 0.155 * crest + rng.normal(0, 0.053, depth.shape),
        0.23,
        0.88,
    )

    # Box-filter in length and duplicate the edge texels into the gutter.
    def sample(field):
        pair = (field[:, ::2] + field[:, 1::2]) * 0.5
        return np.repeat(pair, 2, axis=0)[:, (np.arange(1024) - 128) % 768]

    normal = norm(sample(normal))
    alpha = sample(coverage.astype(float))
    return (
        sample(rgb),
        0.5 + 0.5 * normal,
        sample(roughness),
        alpha,
        escaped(xyz[::5]),
        depth,
    )


@cache
def bake(white=None, dark=(1.0, 0.86, 0.74)):
    """The plait as it is, or with this share of its fibres gone white.

    The share may be one for each bundle. `dark` then tints the fibres that
    keep their pigment.
    """
    rng = np.random.default_rng(253)
    curves = weave(rng)
    try:
        return project(curves, rng, white, dark)
    finally:
        bpy.data.hair_curves.remove(curves)


def escaped(fibres):
    """Cut single arches and pairs from the same escaping curves, viewed sideways."""
    from coils import raster

    alpha = np.zeros((128, 768))
    for k, index in enumerate((7, 63, 115, 186)):
        path = fibres[index]
        peak = np.argmax(path[180:-180, 2]) + 180
        # Keep both ends below the surface so there are no floating tips.
        arc = path[peak - 136 : peak + 137, 2]
        arc = arc - np.linspace(arc[0], arc[-1], len(arc))
        # Keep the entire escaping arc. Short kinks at its surface
        # interrupt the outline, but its feet meet the braid.
        arc *= np.sin(np.linspace(0, np.pi, len(arc)))
        h = np.maximum(0, arc) / max(arc.max(), 1e-7)
        # Viewed obliquely the far side doubles back before entering the plait.
        lateral = path[peak - 136 : peak + 137, 1]
        bend = lateral - np.linspace(lateral[0], lateral[-1], len(h))
        t = np.linspace(0.05, 0.95, len(h)) + 0.25 * bend / max(abs(bend).max(), 1e-7)
        h = np.sqrt(h)
        pair = [np.stack((t, 0.022 + 0.88 * h), axis=-1)]
        if k % 2:
            pair.append(
                np.stack((t + 0.012 * np.sin(9 * t), 0.028 + 0.74 * h), axis=-1)
            )
        alpha[:, 192 * k : 192 * (k + 1)] = raster(np.array(pair) * [1, 0.66], 192)[
            :128
        ]
    dy, dx = np.gradient(alpha)
    return np.dstack(
        (
            np.full_like(alpha, 0.064),
            np.full_like(alpha, 0.059),
            np.full_like(alpha, 0.057),
            alpha,
        )
    ), 0.5 + 0.5 * norm(np.stack((-dx, -dy, np.ones_like(dx)), 2))


def lobes(p, r, up, across, turn, sides, start=0.017):
    """Sample the same radial projection as the fibre material, in the same phase.

    The plait grows from nothing over `start` of its length. With None it is
    whole from its first point, as one that begins under other hair.
    """
    surface = bake()[-1]
    angle = np.linspace(-np.pi / 2, np.pi / 2, sides + 1)
    u = turn[:, None] * WIDTH / PAIRS
    v = HEIGHT * (0.5 + angle / ANGLE)
    # Pool a small neighbourhood to keep single escaped hairs out of
    # the solid surface, while retaining the shape of each crossing.
    ix = (
        np.rint(u).astype(int)[:, :, None, None]
        + np.arange(-12, 13)[None, None, :, None]
    )
    iy = np.rint(v).astype(int)[None, :, None, None] + np.arange(-10, 11)
    section = surface[iy, ix % WIDTH]
    radius = np.quantile(section, 0.73, axis=(2, 3)) / 0.00885
    radius[1:-1] = 0.14 * radius[:-2] + 0.72 * radius[1:-1] + 0.14 * radius[2:]
    radius = 0.91 * radius + 0.09
    normal = (
        up[:, None] * np.cos(angle)[:, None] + across[:, None] * np.sin(angle)[:, None]
    )
    length = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
    growth = np.ones(len(p)) if start is None else smooth(0, start, length)
    reach = r * radius * np.sqrt(0.014 + 0.986 * (1 - (1 - growth) ** 2))[:, None]
    point = p[:, None] + normal * reach[:, :, None]
    point -= (
        up[:, None]
        * ((1 - growth)[:, None] * (0.25 * np.cos(angle) * reach + 0.0020))[:, :, None]
    )
    along, cross = np.gradient(point, axis=(0, 1))
    normal = norm(norm(np.cross(along, cross)) + 0.54 * normal)
    return point, normal
