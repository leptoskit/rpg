"""The silk-cotton at the Spring: plank roots that rise into one straight grey bole.

It is one skin from the buried edge of every root to the tip of every limb, made with `place/limbs.py`. A root
is a plate a hand thick, and its edge comes down from the bole in a long curve. The rings of the skin go round
the roots, so the bark runs up a plate, into the bole and out along a limb without a join.
"""

import math

import layout
import numpy as np
from kit import fbm, smoothstep
from place.geometry import Batch, unit
from place.habit import DETAIL, UP, girth, lumps, nearest, scars, spline
from place.limbs import STRIP, TILE, Branch, Side, Skin

TOP = 5.4  # Height at which the last root has gone into the bole.
# Columns of the skin up each face of a root, for each level of detail: how far out along the root each stands,
# as a part of the root's reach, and how thick the plate is there. A root has these up both faces, one column
# for its edge, and two in the hollow before the next root.
FACES = (
    ((0.0, 0.20), (0.14, 0.14), (0.28, 0.105), (0.42, 0.085), (0.56, 0.07), (0.70, 0.06), (0.84, 0.052), (0.96, 0.045)),
    ((0.0, 0.24), (0.3, 0.13), (0.62, 0.08), (0.93, 0.06)),
    ((0.0, 0.24), (0.36, 0.12), (0.93, 0.075)),
    ((0.0, 0.24), (0.36, 0.12), (0.93, 0.075)),
)
ROWS = (26, 14, 8, 5)
# Tints over the sheet of bark, which holds the lichen. The bark is warm, and never the grey of a wall.
WARM = np.array([0.80, 0.75, 0.72])
MOSS = np.array([0.42, 0.74, 0.30])
WET = np.array([0.40, 0.38, 0.36])
SPLASH = np.array([0.78, 0.56, 0.40])  # Rain throws red earth up the roots beside the path.
LEAN = np.array([0.012, -0.008, 0.0])  # The bole leans this far for each metre it rises.
# The way to the north, as an angle in the place's own frame. Moss keeps to the side the afternoon sun misses.
NORTH = math.atan2(layout.MAP.forward[1], layout.MAP.right[1])
# How far a root runs on over the ground past the end of its plate, by its angle in whole degrees. The others
# go a step or two. These two cross the path, and he steps over them.
RUNS = {round(90 - heading) % 360: long for heading, long in ((108, 3.4), (135, 3.0), (288, 2.6))}


def roots():
    """Each root, anticlockwise: its angle, its reach, how high up the bole it starts, how it leans and snakes."""
    table = sorted((math.radians(90 - heading) % math.tau, reach) for heading, reach in layout.ROOTS)
    out = []
    for k, (angle, reach) in enumerate(table):
        rng = np.random.default_rng([k, 61])
        lean, phase = rng.uniform(-0.16, 0.16), rng.uniform(0, math.tau)
        # How far it swings to each side, and the length of one whole swing.
        swing, wave = rng.uniform(0.14, 0.22) * min(1.0, reach / 1.6), rng.uniform(1.2, 1.7)
        out.append((angle, reach, 1.3 + 0.75 * reach, lean, phase, swing, wave))
    return out


def skeleton(base):
    """The bole and its two low limbs, in the place's own coordinates."""
    r = layout.SILK_COTTON_RADIUS
    heights = (-0.7, 0, 2.5, TOP, 8, 11, 14.5, 18, 21.5)
    points = [base + (UP + LEAN) * h + unit(0.7 * h) * 0.05 * smoothstep(TOP, 12, h) for h in heights]
    bole = Branch(spline(points, 0.12), r, tint=WARM)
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
        limb = Branch(path, np.interp(np.linspace(0, 1, len(path)), [0, 1], [width, 0.03]), tint=WARM)
        bole.kids.append(Side(s, limb))
        limbs.append(limb)
    girth(bole, r, 0.2)
    return bole, limbs


def column(root, after, before, c, h, r, face):
    """Where one column of a root's skin stands at height `h`, as an angle about the bole and a distance from it."""
    angle, reach, starts, lean, phase, swing, wave = root
    edge, per = len(face), 2 * len(face) + 3
    s = float(np.clip(h / starts, 0, 1))
    # The edge of the plate: in to the bole where it starts, out in a hollow curve as it comes down, and along
    # the ground as a low ridge for the last quarter of its reach.
    out = reach * (0.72 * (1 - s) ** 3.3 + 0.28 * math.exp(-16 * s)) * (1 + 0.07 * math.sin(5.3 * s + phase))
    out *= 1 + 0.3 * max(0.0, -h)
    if c > 2 * edge:
        # The hollow between this root and the next.
        at, far = angle + after * (0.5 + (c - 2 * edge - 1.5) * 0.3), r
    else:
        k = c if c <= edge else 2 * edge - c
        part, thick = (1.0, 0.0) if k == edge else face[k]
        along = part * out
        side = 0.5 * thick * (1 - 0.35 * s) * (-1 if c < edge else 1)
        # A plate is never straight. It leans to one side as it runs out, and it snakes: most along the ground,
        # and less the higher it stands. The swing depends on the distance from the bole alone, so the plate is
        # one bent sheet from its foot to its edge.
        turn = math.tau * along / wave + phase
        snake = swing * smoothstep(0.1, 1.3, along) * (math.sin(turn) + 0.25 * math.sin(2.3 * turn + 1.7 * phase))
        side += lean * along + snake * (1 - 0.55 * smoothstep(0.0, 0.8, s))
        at, far = angle + math.atan2(side, r + along), math.hypot(r + along, side)
    # Where the root has gone into the bole, its columns stand evenly round it.
    even = angle + (c - edge) * after / per if c >= edge else angle - (edge - c) * before / per
    merge = smoothstep(0.55, 1.0, h / starts)
    return at + (even - at) * merge, far + (r - far) * merge


def flare(skin, bole, land, level):
    """The roots and the foot of the bole, from under the earth up to the first plain ring."""
    table, face = roots(), FACES[level]
    per = 2 * len(face) + 3
    foot = nearest(bole, bole.path[0] + UP * (0.7 + TOP))
    top, r = bole.at(foot), bole.width(foot)
    base = top - UP * TOP
    floor = float(land(base[:2])[0])
    n = per * len(table)
    step = round(math.tau * r / STRIP) / n
    heights = np.r_[-0.6, -0.22, TOP * np.linspace(0, 1, ROWS[level] - 1) ** 1.7]
    # Which columns are the top of a root: its edge, and the last column up each face.
    crest = np.tile(np.isin(np.arange(per), (len(face) - 1, len(face), len(face) + 1)), len(table))
    ring = previous = None
    for h in heights:
        radius = r * (1 + 0.1 * math.exp(-max(h, 0.0) / 1.4))
        polar = []
        for k, root in enumerate(table):
            after = (table[(k + 1) % len(table)][0] - root[0]) % math.tau
            before = (root[0] - table[k - 1][0]) % math.tau
            polar += [column(root, after, before, c, h, radius, face) for c in range(per)]
        angle, far = np.array(polar).T
        centre = top + (h - TOP) * (UP + LEAN)
        points = centre + np.column_stack([far * np.cos(angle), far * np.sin(angle), np.full(n, h)])
        # A root follows the ground it runs over, down the bank and into the water.
        points[:, 2] += (land(points[:, :2]) - floor) * smoothstep(1.8, 0.0, h)
        points += (points - centre) * [1, 1, 0] * skin.lumps(points)[:, None] * 0.25 * smoothstep(0.3, 2.0, h)
        t = 1 - max(h, 0.0) / TOP
        u = grain(points, n, step, smoothstep(0.0, 0.3, t), per, len(face))
        v = np.zeros(n)
        if ring:
            rise = np.linalg.norm(points - previous, axis=1) / TILE
            v = ring.v + 0.25 * rise + 0.75 * rise.mean()
        new = skin.ring(points, shade(points, angle, far - radius, crest, h, floor), u, v)
        if ring:
            skin.bridge(ring, new)
        ring, previous = new, points
    return ring, foot


def grain(points, n, step, spread, per, edge):
    """Bark runs from each root's edge down both faces at its own size. The slack folds into the hollows."""
    wide = np.maximum(step, np.linalg.norm(np.roll(points, -1, 0) - points, axis=1) / STRIP)
    wide = step + (wide - step) * spread
    u = np.empty((n, 2))
    for first in range(0, n, per):
        top = first + edge
        up = down = top * step
        for e in range(top, first + per - 1):
            u[e], up = (up, up + wide[e]), up + wide[e]
        for e in range(top - 1, first - 2, -1):
            # The first root borrows the last edge of the ring, one turn earlier.
            turn = n * step if e < 0 else 0
            u[e], down = (down - wide[e] + turn, down + turn), down - wide[e]
    return u


def shade(points, angle, out, crest, h, floor):
    """Warm bark: green on the tops of the roots and on the north side, dark and wet at the water, and red where
    rain splashes the path's earth on to it."""
    p = points * [1, 1, 0.5]
    drifts = 0.45 + 0.55 * smoothstep(-0.25, 0.45, fbm(p, 1.6, 3, seed=71))
    # Dirt and rot gather in the hollows between the roots, and the rain never washes them.
    hollow = smoothstep(0.3, 0.0, out) * smoothstep(3.5, 0.5, h)
    tint = WARM * (0.84 + 0.24 * fbm(points, 0.9, 3, seed=72))[:, None]
    tint = tint * (1 - 0.45 * hollow)[:, None]
    north = smoothstep(0.1, 0.8, np.cos(angle - NORTH)) * smoothstep(5.0, 1.0, h)
    tops = crest * smoothstep(0.25, 0.7, out) * smoothstep(3.2, 0.3, h)
    low = smoothstep(2.6, 0.2, h) * (0.35 + 0.65 * hollow)
    moss = np.clip(np.maximum.reduce([0.9 * tops, 0.75 * north, 0.6 * low]) * drifts, 0, 1)
    tint = tint + (MOSS - tint) * moss[:, None]
    # The feet that stand in the pool or beside it are soaked, and a hand of every root is dark with the damp
    # of the ground.
    above = points[:, 2] - floor
    shore = smoothstep(-0.9, -0.1, layout.depth(points[:, :2]))
    wet = np.maximum(0.85 * shore * smoothstep(0.55, 0.1, above), 0.5 * smoothstep(0.16, 0.02, above))
    tint = tint + (tint * WET - tint) * wet[:, None]
    splash = smoothstep(0.45, 0.05, above + 0.08 * np.sin(points[:, 0] * 7)) * (points[:, 0] > layout.SILK_COTTON[0])
    return tint + (WARM * SPLASH - tint) * (0.5 * splash * (1 - shore))[:, None]


EARTHY = np.array([0.42, 0.36, 0.32])  # A root that runs over the ground, stained by it.
# A running root in section: across it and up, as parts of half its width and of its height. Its sides are in
# the earth, so it is a ridge and never a hose that lies on the ground.
ARCH = np.array([[-1.0, -0.3], [-0.7, 0.55], [0.0, 1.0], [0.7, 0.55], [1.0, -0.3]])


def runners(land):
    """The roots that run on over the ground from the end of each plate. Each is a low ridge: it stands highest
    where it leaves the plate, goes under the earth and comes up again, and goes down for good. Two cross the
    path."""
    batch = Batch()
    x, y = layout.SILK_COTTON
    for k, (angle, reach, _, lean, phase, swing, wave) in enumerate(roots()):
        rng = np.random.default_rng([k, 67])
        far = layout.SILK_COTTON_RADIUS + reach
        long = RUNS.get(round(math.degrees(angle)) % 360, rng.uniform(0.8, 1.6) * min(1.0, reach / 1.4))
        for fork in range(2 if long > 1.2 else 1):
            d = np.linspace(-0.3, long * (1 if fork == 0 else rng.uniform(0.45, 0.7)), 44)
            turn = math.tau * (far + d) / wave + phase
            side = lean * (far + d) + swing * (np.sin(turn) + 0.25 * np.sin(2.3 * turn + 1.7 * phase))
            # A second root leaves the first in a slow curve.
            side = side + fork * rng.choice([-1, 1]) * 0.35 * d * smoothstep(0.0, long, d)
            line = np.array([x, y]) + np.outer(far + d, unit(angle)[:2]) + np.outer(side, unit(angle + math.pi / 2)[:2])
            way = np.gradient(line, axis=0)
            way /= np.linalg.norm(way, axis=1, keepdims=True)
            right = np.column_stack([way[:, 1], -way[:, 0]])
            half = (0.095 - 0.025 * fork) * (1 - 0.65 * smoothstep(0.0, d[-1], d)) * rng.uniform(0.85, 1.15)
            # It swells where it has been trodden and where it once forked.
            half = half * (1 + 0.3 * np.sin(2.9 * d + 5 * phase) * np.sin(1.3 * d + k) + 0.12 * np.sin(9 * d + k))
            shows = np.maximum(smoothstep(0.5, 0.0, d), 0.25 + 0.75 * np.sin(1.3 * d + phase + fork) ** 2)
            high = 0.95 * half * shows * smoothstep(d[-1], d[-1] - 0.5, d)
            across = line[:, None, :] + right[:, None, :] * (ARCH[:, 0] * half[:, None])[:, :, None]
            # Where it has no height it is a finger under the earth, and not a skin that lies in it.
            z = land(across.reshape(-1, 2)).reshape(len(d), len(ARCH)) + ARCH[:, 1] * high[:, None] - 0.012
            shore = smoothstep(-0.9, -0.1, layout.depth(line))
            # It is the colour of the earth it lies in, darker at its sides and paler where feet have polished
            # its back.
            worn = smoothstep(1.2, 0.3, layout.to_line(line, layout.PATH))
            tone = EARTHY * rng.uniform(0.8, 1.0) * ((1 + 0.5 * worn) * (1 - 0.5 * shore))[:, None, None]
            tint = tone * np.array([0.6, 0.85, 1.0, 0.85, 0.6])[None, :, None]
            u, v = np.meshgrid(ARCH[:, 0] * half.mean() / TILE + 0.37 * k, d / TILE)
            batch.grid(np.dstack([across, z]), tint, np.dstack([u, v]))
    return batch


def build(land, level, material):
    """The whole tree as one mesh, and its running roots as another. `land` gives the ground's height."""
    base = np.array([*layout.SILK_COTTON, 0.0])
    base[2] = float(land(base[:2])[0])
    bole, limbs = skeleton(base)
    if level < 2:
        scars(bole, [(nearest(bole, base + UP * 7.6), 2.4, 0.13, 0.05, "scar")], WARM)
        scars(limbs[0], [(2.9, 1.1, 0.06, 0.2, "broken")], WARM)
    skin = Skin(DETAIL[level], lumps)
    ring, s = flare(skin, bole, land, level)
    skin.grow(bole, ring, s)
    if level < 3:
        runners(land).make("silk_cotton_roots", material)
    return skin.make("silk_cotton", material)
