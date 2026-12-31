"""Two open-front houses along the rise beyond the Square."""

import math

import numpy as np
from kit import srgb
from place.geometry import Batch, unit
from place.materials import WOOD, material
from place.plants import UP


def build(out, level, grey=None):
    from noon import along

    houses(
        out,
        level,
        [
            ((*along(d, col), -0.04), scale, turn)
            for d, col, scale, turn in [(75, 1146, 1, 0.12), (91, 1430, 0.89, -0.13)]
        ],
        grey,
    )


def houses(out, level, placements, grey=None, *, small=False):
    """`small` is for houses drawn smaller than life, to stand in for ones further off: their sills shrink
    with them, and their roofs are old ones, weathered grey."""
    rng = np.random.default_rng(48)
    clay, timber, palm = Batch(), Batch(), Batch()
    for point, scale, turn in placements:
        base = np.array(point)
        axis = unit(turn) * scale
        across = unit(turn + math.pi / 2) * scale

        def pos(x, y, h, base=base, axis=axis, across=across, scale=scale):
            return base + x * axis + y * across + h * scale * UP

        for sign in (-1, 1):
            for i in range(8):
                x = -6.3 + i * 1.8
                p = pos(x, 3.08 * sign, 0)
                timber.tube([p - 0.1 * UP, p + 3 * scale * UP], 0.11 * scale, [0.78, 0.6, 0.45], 7)
                if i == 7:
                    continue
                for side in (-1, 1):
                    for h in range(2 if i in (1, 5) else 5):
                        if i in (1, 5) and sign == -1:
                            continue
                        color = srgb("805440") * rng.uniform(0.76, 1.09) * (0.73 + 0.067 * h)
                        a = pos(x, sign * 2.23 + side * 0.2, h * 0.5 - 0.014)
                        b = a + axis * 1.8
                        clay.grid([[a, b], [a + UP * 0.531 * scale, b + UP * 0.528 * scale]], color)
                if i not in (1, 5):
                    sill = 0.31 * (scale if small else 1)
                    clay.tube([pos(x, sign * 2.84, 0.24), pos(x + 1.79, sign * 2.84, 0.24)], sill, srgb("724735"), 7)
            for x in [-6.3, 6.3]:
                clay.grid(
                    [[pos(x, -2.41, -0.03), pos(x, 2.41, -0.03)], [pos(x, -2.3, 2.7), pos(x, 2.3, 2.7)]], srgb("805440")
                )
            for end in (False, True):

                def patch(u, v, end=end, sign=sign, pos=pos):
                    if end:
                        return pos(sign * (1.56 + 5.49 * v), u * 3.8 * v, 5.72 - 3.3 * v)
                    return pos(u * (1.56 + 5.49 * v), sign * 3.8 * v, 5.72 - 3.3 * v - 0.084 * math.cos(u * 4))

                rows = [[patch(u, v) for u in np.linspace(-1, 1, 18)] for v in np.linspace(0, 1, 9)]
                palm.grid(rows, srgb("563924"))
                for j in range([14, 10, 7, 5][level]):
                    n = [14, 10, 7, 5][level]
                    v = j / n
                    width = 3.8 * v if end else 3.45 + 3.6 * v
                    pieces = round(1 + width * [20, 12, 7, 4][level])
                    for i in range(pieces):
                        a, b = (np.array([i, i + 1.28]) / pieces) * 2 - 1
                        t = v + 1 / n + rng.uniform(0.004, 0.061)
                        p = patch(a, v) + UP * 0.06
                        q = patch(b, v) + UP * 0.06
                        palm.grid(
                            [[p, q], [patch(a, t) + UP * 0.12, patch(b, t) + UP * 0.12]],
                            srgb(rng.choice(["533321", "482f23", "513d32", "473122"])) * rng.uniform(0.74, 1.3),
                        )
        timber.tube([pos(-1.65, 0, 5.86), pos(1.65, 0, 5.86)], 0.094, 0.66, 8)
    if small:
        # Sun and rain take the red out of cut palm within a season.
        colour = np.asarray(palm.c)
        palm.c = list(0.54 * colour + (colour @ [0.32, 0.57, 0.11])[:, None] * [0.45, 0.48, 0.42])
    clay.make("compound_walls", grey or material("earth courses", rough=0.82))
    timber.make("compound_veranda", grey or material("veranda", out, WOOD))
    palm.make("compound_thatch", grey or material("palm stacks", rough=0.81))
