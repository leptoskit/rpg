"""The silk-cotton at the Spring: plank roots that rise into one straight grey bole.

It is one skin from the buried edge of every root to the tip of every limb, made with `place/limbs.py`. A root
is a plate a hand thick, and its edge comes down from the bole in a long curve. The rings of the skin go round
the roots, so the bark runs up a plate, into the bole and out along a limb without a join.
"""

import math

import layout
import numpy as np
from kit import fbm, smoothstep
from place.geometry import unit
from place.habit import DETAIL, UP, girth, lumps, nearest, scars, spline
from place.limbs import STRIP, TILE, Branch, Side, Skin

TOP = 5.4  # Height at which the last root has gone into the bole.
# Columns of the skin for each root: three up each face, its edge, and two in the hollow before the next root.
# For each: how far out along the root it stands, as a part of the root's reach, and how thick the plate is there.
FACE = ((0.0, 0.24), (0.36, 0.12), (0.93, 0.075))
PER = 2 * len(FACE) + 3
EDGE = len(FACE)  # The column of a root's edge, within its own columns.
ROWS = (24, 13, 8, 5)
GREY = np.array([0.72, 0.71, 0.63])
MOSS = np.array([0.36, 0.47, 0.20])
SPLASH = np.array([0.78, 0.56, 0.40])  # Rain throws red earth up the roots beside the path.
LEAN = np.array([0.012, -0.008, 0.0])  # The bole leans this far for each metre it rises.


def roots():
    """Each root, anticlockwise: its angle, its reach, how high up the bole it starts, and how it wanders."""
    table = sorted((math.radians(90 - heading) % math.tau, reach) for heading, reach in layout.ROOTS)
    out = []
    for k, (angle, reach) in enumerate(table):
        rng = np.random.default_rng([k, 61])
        out.append((angle, reach, 1.3 + 0.75 * reach, rng.uniform(-0.16, 0.16), rng.uniform(0, math.tau)))
    return out


def skeleton(base):
    """The bole and its two low limbs, in the place's own coordinates."""
    r = layout.SILK_COTTON_RADIUS
    heights = (-0.7, 0, 2.5, TOP, 8, 11, 14.5, 18, 21.5)
    points = [base + (UP + LEAN) * h + unit(0.7 * h) * 0.05 * smoothstep(TOP, 12, h) for h in heights]
    bole = Branch(spline(points, 0.12), r, tint=GREY)
    limbs = []
    for height, heading, reach, width in ((10.4, 75, 7.0, 0.21), (12.2, 250, 6.0, 0.18)):
        s = nearest(bole, base + UP * height)
        start = bole.at(s)
        way = unit(math.radians(90 - heading))
        # A silk-cotton's limbs leave the bole nearly level, then turn up.
        path = spline(
            [
                start,
                start + way * 1.2 + UP * 0.25,
                start + way * reach * 0.55 + UP * 0.8 + unit(math.radians(180 - heading)) * 0.3,
                start + way * reach + UP * 2.6,
            ],
            0.12,
        )
        limb = Branch(path, np.interp(np.linspace(0, 1, len(path)), [0, 1], [width, 0.03]), tint=GREY)
        bole.kids.append(Side(s, limb))
        limbs.append(limb)
    girth(bole, r, 0.2)
    return bole, limbs


def column(root, after, before, c, h, r):
    """Where one column of a root's skin stands at height `h`, as an angle about the bole and a distance from it."""
    angle, reach, starts, wander, phase = root
    s = float(np.clip(h / starts, 0, 1))
    # The edge of the plate: in to the bole where it starts, out in a hollow curve as it comes down, and along
    # the ground as a low ridge for the last quarter of its reach.
    out = reach * (0.74 * (1 - s) ** 2.9 + 0.26 * math.exp(-22 * s)) * (1 + 0.07 * math.sin(5.3 * s + phase))
    out *= 1 + 0.3 * max(0.0, -h)
    if c > 2 * EDGE:
        # The hollow between this root and the next.
        at, far = angle + after * (0.5 + (c - 2 * EDGE - 1.5) * 0.3), r
    else:
        k = c if c <= EDGE else 2 * EDGE - c
        part, thick = (1.0, 0.0) if k == EDGE else FACE[k]
        along = r + part * out
        side = 0.5 * thick * (1 - 0.35 * s) * (-1 if c < EDGE else 1)
        # A plate is never straight. It leans to one side as it runs out, and snakes.
        side += wander * part * out + 0.07 * math.sin(2.4 * part * out + phase) * smoothstep(0.0, 0.5, part * out)
        at, far = angle + math.atan2(side, along), math.hypot(along, side)
    # Where the root has gone into the bole, its columns stand evenly round it.
    even = angle + (c - EDGE) * after / PER if c >= EDGE else angle - (EDGE - c) * before / PER
    merge = smoothstep(0.55, 1.0, h / starts)
    return at + (even - at) * merge, far + (r - far) * merge


def flare(skin, bole, land, level):
    """The roots and the foot of the bole, from under the earth up to the first plain ring."""
    table = roots()
    foot = nearest(bole, bole.path[0] + UP * (0.7 + TOP))
    top, r = bole.at(foot), bole.width(foot)
    base = top - UP * TOP
    floor = float(land(base[:2])[0])
    n = PER * len(table)
    step = round(math.tau * r / STRIP) / n
    heights = np.r_[-0.6, -0.22, TOP * np.linspace(0, 1, ROWS[level] - 1) ** 1.7]
    ring = previous = None
    for h in heights:
        radius = r * (1 + 0.1 * math.exp(-max(h, 0.0) / 1.4))
        polar = []
        for k, root in enumerate(table):
            after = (table[(k + 1) % len(table)][0] - root[0]) % math.tau
            before = (root[0] - table[k - 1][0]) % math.tau
            polar += [column(root, after, before, c, h, radius) for c in range(PER)]
        angle, far = np.array(polar).T
        centre = top + (h - TOP) * (UP + LEAN)
        points = centre + np.column_stack([far * np.cos(angle), far * np.sin(angle), np.full(n, h)])
        # A root follows the ground it runs over, down the bank and into the water.
        points[:, 2] += (land(points[:, :2]) - floor) * smoothstep(1.8, 0.0, h)
        points += (points - centre) * [1, 1, 0] * skin.lumps(points)[:, None] * 0.25 * smoothstep(0.3, 2.0, h)
        t = 1 - max(h, 0.0) / TOP
        u = grain(points, n, step, smoothstep(0.0, 0.3, t))
        v = np.zeros(n)
        if ring:
            rise = np.linalg.norm(points - previous, axis=1) / TILE
            v = ring.v + 0.25 * rise + 0.75 * rise.mean()
        new = skin.ring(points, shade(points, far - radius, h, floor), u, v)
        if ring:
            skin.bridge(ring, new)
        ring, previous = new, points
    return ring, foot


def grain(points, n, step, spread):
    """Bark runs from each root's edge down both faces at its own size. The slack folds into the hollows."""
    wide = np.maximum(step, np.linalg.norm(np.roll(points, -1, 0) - points, axis=1) / STRIP)
    wide = step + (wide - step) * spread
    u = np.empty((n, 2))
    for first in range(0, n, PER):
        edge = first + EDGE
        up = down = edge * step
        for e in range(edge, first + PER - 1):
            u[e], up = (up, up + wide[e]), up + wide[e]
        for e in range(edge - 1, first - 2, -1):
            # The first root borrows the last edge of the ring, one turn earlier.
            turn = n * step if e < 0 else 0
            u[e], down = (down - wide[e] + turn, down + turn), down - wide[e]
    return u


def shade(points, out, h, floor):
    """Grey bark, green where it stays damp, and red where rain splashes the path's earth on to it."""
    p = points * [1, 1, 0.5]
    damp = smoothstep(2.6, 0.2, h) * (0.45 + 0.55 * smoothstep(-0.2, 0.5, fbm(p, 1.6, 3, seed=71)))
    # Dirt and rot gather in the hollows between the roots, and the rain never washes them.
    hollow = smoothstep(0.3, 0.0, out) * smoothstep(3.5, 0.5, h)
    tint = GREY * (0.86 + 0.2 * fbm(points, 0.9, 3, seed=72))[:, None]
    tint = tint * (1 - 0.5 * hollow)[:, None]
    tint = tint + (MOSS - tint) * (0.75 * damp * (0.4 + 0.6 * hollow))[:, None]
    low = points[:, 2] - floor + 0.08 * np.sin(points[:, 0] * 7)
    splash = smoothstep(0.45, 0.05, low) * (points[:, 0] > layout.SILK_COTTON[0])
    return tint + (GREY * SPLASH - tint) * (0.6 * splash)[:, None]


def build(land, level, material):
    """The whole tree as one mesh. `land` gives the ground's height under any point."""
    base = np.array([*layout.SILK_COTTON, 0.0])
    base[2] = float(land(base[:2])[0])
    bole, limbs = skeleton(base)
    if level < 2:
        scars(bole, [(nearest(bole, base + UP * 7.6), 2.4, 0.13, 0.05, "scar")], GREY)
        scars(limbs[0], [(2.9, 1.1, 0.06, 0.2, "broken")], GREY)
    skin = Skin(DETAIL[level], lumps)
    ring, s = flare(skin, bole, land, level)
    skin.grow(bole, ring, s)
    return skin.make("silk_cotton", material)
