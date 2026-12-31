"""Solid clumps of curl, for hair whose coils are finer than a pixel.

From across a yard a head of tight coils is not fibres. It is rounded clumps
about a centimetre across, pale on top, with shade between them. A card of
fine coils turns to speckle at that distance. So each clump here is a solid,
lumpy dome with a picture of coils laid over it, and cards are kept for the
loose hairs beyond the outline.
"""

import numpy as np
from strands import norm

# From the top of a dome down to each of its two rings, in radians.
RINGS = np.array([0.95, 1.70])


def domes(rng, seat, axis, radius, height, sides=7):
    """Lumpy caps that stand on their seats, open underneath.

    Returns points and normals as (clumps, 1 + 2 * sides, 3) and the triangles
    of one cap. Then, for each point, how far down the cap it lies, from 0 on
    top to 1 at the foot, and its place on the cap unrolled flat, in metres.
    """
    count = len(seat)
    u = norm(np.cross(axis, rng.normal(size=(count, 3))))
    v = np.cross(axis, u)
    # The lower ring starts half a step round from the upper one.
    turn = 2 * np.pi * (np.arange(sides) / sides + rng.random((count, 1, 1)))
    turn = turn + np.pi / sides * np.arange(2)[:, None]
    lump = 1 + rng.normal(0, 0.18, (count, 2, sides)).clip(-0.36, 0.36)
    out = radius[:, None, None] * np.sin(RINGS)[:, None] * lump
    up = np.cos(RINGS)[:, None] + rng.normal(0, 0.07, (count, 2, sides))
    up = height[:, None, None] * up
    # No clump is round. Each is longer one way than the other.
    long = rng.uniform(1.0, 1.35, (count, 1, 1, 1))
    spoke = (
        np.cos(turn)[..., None] * u[:, None, None] * long
        + np.sin(turn)[..., None] * v[:, None, None] / long
    )
    centre, along = seat[:, None, None], axis[:, None, None]
    ring = centre + out[..., None] * spoke + up[..., None] * along
    lean = rng.normal(0, 0.16, (count, 2)) * radius[:, None]
    top = seat + height[:, None] * axis + lean[:, :1] * u + lean[:, 1:] * v
    points = np.concatenate((top[:, None], ring.reshape(count, -1, 3)), axis=1)
    # A flattened ball faces further up than the line from its centre does.
    slope = (out / radius[:, None, None] ** 2)[..., None] * spoke
    slope = slope + (up / height[:, None, None] ** 2)[..., None] * along
    normals = np.concatenate((axis[:, None], norm(slope).reshape(count, -1, 3)), axis=1)
    k = np.arange(sides)
    after = (k + 1) % sides
    upper, lower = 1 + k, 1 + sides + k
    faces = np.concatenate(
        (
            np.column_stack((0 * k, upper, 1 + after)),
            np.column_stack((upper, lower, 1 + after)),
            np.column_stack((1 + after, lower, 1 + sides + after)),
        )
    )
    down = np.tile(np.repeat([0.0, 0.5, 1.0], [1, sides, sides]), (count, 1))
    arc = (radius[:, None, None] * RINGS[:, None] * lump)[..., None]
    wide = long[..., 0]
    flat = arc * np.stack((np.cos(turn) * wide, np.sin(turn) / wide), axis=-1)
    flat = np.concatenate((np.zeros((count, 1, 2)), flat.reshape(count, -1, 2)), 1)
    return points, normals, faces, down, flat
