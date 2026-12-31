"""Seat the two overlapping ends of Dad's wrapper over the fixed thighs."""

import cloth
import numpy as np
from sculpt import smooth
from skin_from_target import sample


def drape(person, pose, placed, shape, length=0.85):
    """Arrange the visible length below the tied fold and press the palms last.

    Dad's is 85 cm. A shorter cut follows the same fall and ends higher on the shin.
    """
    v, u = np.mgrid[0 : 1 : complex(shape[0]), 0 : 1 : complex(shape[1])]
    h, w = placed.shape[:2]
    grid = sample(placed, np.stack((u * (w - 1), v * (h - 1)), 2)).astype(float)
    flat = np.stack((u * 1.54, v * length), 2)
    x, y, z = grid.transpose(2, 0, 1)
    # Clearance as the calves pivot back on rising.
    x += (
        np.sign(x)
        * smooth(0.04, 0.12, abs(x))
        * smooth(0.4, 0.16, z)
        * smooth(-0.13, -0.30, y)
        * 0.026
    )
    for top in (False, True):
        # Express the fold pitch in the 74 intervals of the master cut.
        j = (1 - u if top else u) * 74
        overlap = smooth(22, 12, j) * smooth(0, 0.20, v)
        s = v * length
        across = (1 if top else -1) * (
            0.111
            - 0.0180 * j
            - 0.061 * np.sin(3.9 * v - 0.46) * smooth(0.1, 0.54, s)
            + 0.007 * np.cos(0.85 * j + 3 * v)
        )
        rise = smooth(0.04, 0.22, s)
        side = smooth(0.14, 0.20, abs(across))
        # Each warp turns over the knee and hangs from there. The outer
        # one starts farther around the hip and ends in a diagonal edge.
        along = (
            s
            - 0.028
            - 0.075 * side
            - 0.013 * np.cos(j * 0.40)
            - (0.135 if top else 0.071) * smooth(15, -1, j)
        )
        stations = [0, 0.07, 0.16, 0.28, 0.345, 0.39, 0.43, 0.50, 0.64, 0.85]
        front = np.interp(
            along,
            stations,
            [
                -0.126,
                -0.181,
                -0.27,
                -0.385,
                -0.447,
                -0.477,
                -0.485,
                -0.477,
                -0.446,
                -0.420,
            ],
        )
        height = np.interp(
            along,
            stations,
            [0.616, 0.57, 0.557, 0.537, 0.529, 0.498, 0.461, 0.393, 0.258, 0.15],
        )
        fold = 0.014 * np.sin(j * 1.18 + v * 5) + 0.009 * np.sin(j * 0.87 - v * 3)
        bend = smooth(0.285, 0.441, along)
        height += ((0.006 if top else -0.003) + fold) * (1 - bend)
        front -= ((0.008 if top else -0.004) + fold) * bend
        front += side * 0.066 * rise
        height -= side * 0.04 * rise
        height += 0.009 * smooth(0.33, 0.41, -front) * smooth(0.49, 0.43, -front)
        height -= (
            0.054
            * smooth(0.094, 0.022, abs(across))
            * np.exp(-(((front + 0.33) / 0.046) ** 2))
        )
        guide = np.stack((across, front, height), 2)
        grid += overlap[:, :, None] * (guide - grid)
    y += smooth(0.39, 0.225, z) * smooth(-0.32, -0.22, y) * 0.031
    z -= 0.013 * smooth(0.082, 0.02, abs(x)) * np.exp(-(((y + 0.333) / 0.052) ** 2))

    def slack(x, y):
        return 0.007 * float(smooth(0.073, 0.03, abs(x)))

    pressed = cloth.settle_pose(
        person, pose, ["hand_l", "hand_r"], points=grid, flat=flat, ease=slack
    )
    return smooth_sides(pressed, flat)


def smooth_sides(grid, flat):
    """Take the points off the two flanks, keeping the front overlap."""
    from thread_length import constrain

    x, _, z = grid.transpose(2, 0, 1)
    flank = smooth(0.122, 0.17, abs(x)) * smooth(0.536, 0.432, z)
    for _ in range(4):
        mid = grid[1:-1, 1:-1]
        mean = (
            grid[1:-1, :-2] + grid[1:-1, 2:] + grid[:-2, 1:-1] + grid[2:, 1:-1]
        ) * 0.25
        mid += 0.56 * flank[1:-1, 1:-1, None] * (mean - mid)
    constrain(grid, flat)
    return grid
