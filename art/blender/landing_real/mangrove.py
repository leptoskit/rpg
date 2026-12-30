"""Red mangroves, Rhizophora racemosa, on the dry shoulder of the Landing.

The habit follows trees on Gulf of Guinea creeks: smooth grey-brown bark, a trunk that
divides into a few thick prop roots, each arching out and forking low, crooked limbs, and
leathery elliptical leaves in tufts at the twig ends.

One skin covers the tree. It starts from a ring at the waist and grows up into the limbs and
down into the roots, so a root leaves the trunk with the same collar as a limb.
"""

import math
from dataclasses import dataclass

import numpy as np
from kit import smoothstep
from place.geometry import Batch, unit
from place.habit import DETAIL, UP, girth, lumps, nearest, scars, spline
from place.limbs import STRIP, Branch, Side, Skin, normal

BARK = np.array([0.86, 0.80, 0.72])
YOUNG = np.array([0.62, 0.52, 0.40])
LEVEL = 0.19  # The clay stands this high in the tree's own space.


@dataclass(frozen=True)
class Habit:
    """What sets one tree apart from the next."""

    seed: int
    lean: float
    waist: float
    trunk: float
    # Height on the trunk, azimuth, reach and girth. Two at one height leave from opposite sides.
    roots: tuple
    drops: int = 0  # Seedlings that hang from the tufts.
    step: float = 0.27  # Between one pair of shoots and the next along a limb.


OLD = Habit(
    700,
    0.32,
    1.62,
    0.27,
    (
        (1.20, 0.45, 1.72, 0.108),
        (1.20, 3.50, 1.50, 0.102),
        (0.84, 4.95, 1.80, 0.108),
        (0.84, 1.85, 1.36, 0.096),
        (0.55, 2.85, 1.02, 0.090),
        (0.55, 5.95, 1.10, 0.092),
    ),
    7,
    0.185,
)
LOW = Habit(
    695,
    0.47,
    1.42,
    0.245,
    (
        (1.10, 1.05, 1.00, 0.090),
        (1.10, 4.05, 0.84, 0.082),
        (0.72, 5.50, 0.98, 0.088),
        (0.72, 2.45, 0.74, 0.078),
        (0.38, 0.10, 0.66, 0.074),
        (0.38, 3.35, 0.58, 0.070),
    ),
)
TALL = Habit(
    694,
    0.47,
    1.48,
    0.25,
    (
        (1.18, 4.40, 1.04, 0.092),
        (1.18, 1.35, 0.86, 0.084),
        (0.76, 2.80, 0.98, 0.088),
        (0.76, 5.95, 0.72, 0.078),
        (0.43, 3.70, 0.62, 0.074),
        (0.43, 0.65, 0.70, 0.072),
    ),
)
# Which branch tips each limb carries, from the lowest node up. The last tip is the leader's.
NODES = (((3, 0), (7, None)), ((6, 9),), ((4, 1),), ((8, None),), ((5, None),))
RISE = (0, 0.33, 0.61, 0.82, 1)  # Where the nodes stand between the waist and the top.
LEADER = 2


def bent(habit, p):
    """Every tree here leans to the light over the creek, from the knee up."""
    p = np.asarray(p, float)
    return p + max(p[2] - 0.81, 0) * np.array([0.14, habit.lean, -0.073])


def crown_points(habit):
    """Branch tips and elbows. The Landing was composed around these."""
    rng = np.random.default_rng(habit.seed + 181)
    stem = np.array([[-0.04, 0, 1.73], [0.15, 0.12, 2.4], [0.13, 0.04, 3.6]])
    tips, elbows = [], []
    for i in range(10):
        base = stem[i % 3]
        tip = base + unit(i * 2.4) * rng.uniform(1.15, 2.7) + UP * rng.uniform(0.62, 1.64)
        mid = base * 0.48 + tip * 0.52 + unit(i * 2.4 + 1.5) * 0.32 + UP * 0.12
        tips.append(bent(habit, tip))
        elbows.append(bent(habit, mid))
    return [bent(habit, p) for p in stem], tips, elbows


def crooked(points, i, step=0.07):
    """A limb turned a little at every pair of leaves it ever dropped."""
    path = spline(points, step)
    s = np.linspace(0, 1, len(path))[:, None]
    out = normal((path[-1] - path[0]) * [1, 1, 0.2])
    sway = normal(np.cross(out, UP))
    kink = np.abs((s * 6.3 + i * 0.43) % 2 - 1) - 0.5
    hold = smoothstep(0.14, 0.38, s) * (1 - 0.6 * smoothstep(0.8, 1, s))
    return path + (sway * kink * 0.12 + UP * np.roll(kink, 4, 0) * 0.07) * hold


def taper(branch, base, tip):
    """Shed girth at each fork, then run out to a twig instead of ending like a horn."""
    girth(branch, base, tip)
    branch.radius = np.minimum(branch.radius, tip + 0.075 * (branch.length - branch.along) ** 0.9)


def leave(body, s, goal, spread):
    """Set off well clear of the parent: `spread` radians from the way it grows."""
    d = body.direction(s)
    out = goal - body.at(s)
    out = normal(out - (out @ d) * d)
    return math.sin(spread) * out + math.cos(spread) * d


def scaffold(habit):
    """The trunk above the waist, with every limb on it."""
    stem, tips, elbows = crown_points(habit)
    rise = [bent(habit, UP * habit.waist), stem[0] + UP * 0.30, stem[1], stem[2] * 0.7 + stem[1] * 0.3]
    trunk = Branch(crooked([*rise, elbows[LEADER], tips[LEADER]], 2), habit.trunk, tint=BARK)
    bodies = [trunk]
    top = nearest(trunk, stem[2]) + 0.22
    for at, node in zip(0.42 + (top - 0.42) * np.array(RISE), NODES):
        for i, j in node:
            start = trunk.at(at)
            limb = Branch(
                crooked([start, start + leave(trunk, at, elbows[i], 1.2) * 0.5, elbows[i], tips[i]], i), 0.09, tint=BARK
            )
            if j is not None:
                s = max(1.05, 0.46 * limb.length)
                fork = limb.at(s)
                bend = fork + (tips[j] - fork) * 0.52 + unit(j * 2.4 + 1.5) * 0.16
                kid = Branch(
                    crooked([fork, fork + leave(limb, s, bend, 1.0) * 0.30, bend, tips[j]], j), 0.08, tint=BARK
                )
                taper(kid, 0.072, 0.009)
                limb.kids.append(Side(s, kid))
                bodies.append(kid)
            taper(limb, 0.112 if j is not None else 0.086, 0.009)
            trunk.kids.append(Side(at, limb))
            bodies.append(limb)
    taper(trunk, habit.trunk, 0.009)
    return trunk, bodies


def stem(habit):
    """The middle of the trunk, from the clay to the tip of the leader."""
    return np.vstack([props(habit, 3).path[::-1], scaffold(habit)[0].path])


def arch(a, b, c, d, step=0.06):
    t = np.linspace(0, 1, 60)[:, None]
    return spline(a * (1 - t) ** 3 + 3 * b * t * (1 - t) ** 2 + 3 * c * t * t * (1 - t) + d * t**3, step)


def props(habit, level):
    """The trunk below the waist, dividing into roots on its way down."""
    rng = np.random.default_rng([habit.seed, 9])
    foot = np.array([0.05, -0.04, -0.46])
    line = [bent(habit, UP * habit.waist), bent(habit, [0.01, -0.01, 1.05]), [0.03, -0.02, 0.50], foot]
    trunk = Branch(spline(line, 0.05), habit.trunk, tint=BARK)
    for height, a, reach, w in habit.roots:
        out, side = unit(a), unit(a + math.pi / 2)
        s = trunk.along[np.argmin(abs(trunk.path[:, 2] - height))]
        start = trunk.at(s)
        bend = rng.uniform(-0.10, 0.10) * reach
        foot = out * reach - UP * 0.42
        path = arch(
            start,
            start + out * (0.20 + 0.34 * reach) - UP * 0.17 * height + side * bend,
            foot * [0.98, 0.98, 0] + UP * (0.70 * height + 0.05) - side * bend,
            foot,
        )
        root = Branch(path, w, tint=BARK)
        forks = ((0.42, 1), (0.63, -1)) if reach > 1 else ((0.50, 1),)
        turn = 1 if rng.uniform() < 0.5 else -1
        for t, way in forks if level < 2 else ():
            f = root.length * t
            fork, d = root.at(f), root.direction(f)
            spread = side * way * turn * rng.uniform(0.42, 0.74) * (0.6 + 0.4 * reach) + out * rng.uniform(-0.16, 0.30)
            toe = root.path[-1] + spread
            drop = fork[2]
            branch = arch(
                fork,
                fork + d * 0.24 + normal(spread) * 0.10,
                toe * [1, 1, 0] - spread * 0.12 + UP * drop * 0.52,
                toe,
            )
            kid = Branch(branch, 0.6 * w, tint=BARK)
            girth(kid, (0.055 if reach > 1 else 0.046) * rng.uniform(0.9, 1.1), 0.026)
            root.kids.append(Side(f, kid))
        girth(root, w, 0.036)
        trunk.kids.append(Side(s, root))
    girth(trunk, habit.trunk, 0.085)
    return trunk


def waist(skin, trunk, level):
    """The first ring of the skin. Roots and limbs both grow from it."""
    n = (20, 12, 8, 6)[level]
    angle = np.arange(n) * math.tau / n
    d = trunk.direction(0)
    first = normal(np.cross([0, 1, 0], d))
    points = skin.plain(trunk, 0, first, np.cross(d, first), angle)
    step = round(math.tau * trunk.width(0) / STRIP) / n
    u = np.column_stack([np.arange(n), np.arange(1, n + 1)]) * step
    return skin.ring(points, BARK, u, np.zeros(n))


def sprigs(skin, bodies, habit, level):
    """Leafy shoots turn up from the outer half of each limb. Yields each twig end and its way."""
    for i, body in enumerate(bodies):
        rng = np.random.default_rng([habit.seed, i, 31])
        first = max(body.length * (0.40 if i else 0.60), max((k.at for k in body.kids), default=0) + 0.46)
        for j, s in enumerate(np.arange(first, body.length * 0.97, habit.step)):
            t = (s - first) / (body.length - first)
            d = body.direction(s)
            level_ = normal(np.cross(d, UP))
            turn = rng.uniform(-0.35, 0.35) + (0.3 if j % 2 else 0)
            over = math.cos(turn) * level_ + math.sin(turn) * np.cross(level_, d)
            for way in (1, -1):  # One of each pair joins the skin. Thin wood has no room for two.
                length = rng.uniform(0.42, 0.70) * (1.05 - 0.35 * t)
                away = normal(over * way + d * rng.uniform(0.45, 0.9))
                length *= 1 - 0.45 * max(away[2], 0)  # No shoot stands up like a pole.
                yield from sprig(skin, body, s, away, length, t, rng, level, way > 0)
        yield body.path[-1], body.direction(body.length), rng.integers(1 << 30)


def sprig(skin, body, s, away, length, t, rng, level, joined):
    lift = rng.uniform(0.10, 0.42)
    start = body.at(s)
    path = spline(
        [
            start,
            start + away * 0.40 * length,
            start + (away + UP * lift * 0.45) * 0.75 * length,
            start + (away * 0.98 + UP * lift) * length,
        ],
        0.09,
    )
    shoot = Branch(path, np.linspace(0.020 - 0.005 * t, 0.007, len(path)), tint=YOUNG)
    if level == 0 and joined and start[2] < 2.5:
        body.kids.append(Side(s, shoot))
    elif level < 2:
        skin.twig(path[[0, len(path) // 2, -1] if level == 0 else [0, -1]], 0.018 - 0.004 * t, YOUNG)
    turn = normal(np.cross(shoot.direction(shoot.length * 0.7), UP))
    for k, f in enumerate((0.38, 0.58, 0.78, 1.0)):
        at = shoot.at(f * shoot.length)
        way = shoot.direction(min(f, 0.98) * shoot.length)
        if f < 1:
            way = normal(way * 0.6 + turn * (1 if k % 2 else -1) * rng.uniform(0.6, 1) + UP * rng.uniform(0.2, 0.7))
            end = at + way * rng.uniform(0.09, 0.22)
            if level == 0:
                skin.twig([at, end], 0.0062, YOUNG)
            at = end
        yield at, normal(way + UP * 0.35), rng.integers(1 << 30)


# How far along the blade each corner of the outline stands, and how far out.
OUTLINE = (
    ((0.5,), (1.0,)),
    ((0.24, 0.74), (0.92, 0.92)),
    ((0.17, 0.50, 0.82), (0.76, 1.02, 0.80)),
    ((0.11, 0.33, 0.64, 0.88), (0.60, 0.96, 0.98, 0.67)),
    ((0.11, 0.33, 0.64, 0.88), (0.60, 0.96, 0.98, 0.67)),
)


def leaf(batch, p, along, face, size, wide, fold, curl, tint, index, cut):
    """A blade folded along its midrib. With `cut` 4 the midrib itself bends as well."""
    v = normal(along)
    side = normal(np.cross(v, face))
    n = np.cross(side, v)
    t, w = map(np.array, OUTLINE[cut])
    m = len(t)
    w = w * size * wide / 2

    def rib(t):
        return p + np.multiply.outer(t, v * size) + np.multiply.outer(0.10 * np.sin(np.pi * t) - curl * t * t, n * size)

    out = side * math.cos(fold), n * math.sin(fold)
    right = rib(t) + w[:, None] * (out[0] + out[1])
    left = rib(t) + w[:, None] * (out[1] - out[0])
    first = len(batch.v)
    batch.v.extend([p, *right, rib(1.0), *left[::-1]])
    batch.c.extend([tint * 0.86, *[tint] * m, tint * 1.06, *[tint] * m])
    u = 0.75 + (index % 2 + 0.5) / 8  # The two smooth, leathery blades of the sheet.
    half = 0.4375 / 8 * w / (size * wide / 2)
    batch.uv.extend([(u, 0.01), *zip(u + half, t), (u, 0.99), *zip(u - half[::-1], t[::-1])])
    corners = 2 * m + 2
    if cut < 4:
        # The fold runs straight from stalk to tip.
        batch.f.extend((first, first + k, first + k + 1) for k in range(1, corners - 1))
        return
    batch.v.append(rib(0.5))
    batch.c.append(tint * 1.05)
    batch.uv.append((u, 0.5))
    batch.f.extend((first + k, first + (k + 1) % corners, first + corners) for k in range(corners))


# Turn from the pair below, angle off the twig, length and breadth. Four pairs, oldest first.
PAIRS = ((0.0, 1.42, 1.00, 0.54), (1.45, 1.02, 0.94, 0.53), (0.70, 0.66, 0.72, 0.49), (1.50, 0.22, 0.46, 0.34))
GREENS = np.array([[0.050, 0.098, 0.030], [0.066, 0.118, 0.034], [0.084, 0.142, 0.040], [0.058, 0.104, 0.038]])
FRESH = np.array([0.215, 0.290, 0.062])
SPENT = np.array([0.52, 0.34, 0.045])


def tuft(batch, p, axis, seed, level):
    """Opposite pairs crowd at the end of a twig: old leaves spread, the newest stand upright."""
    rng = np.random.default_rng(seed)
    size = rng.uniform(0.140, 0.190) * (1, 1.12, 1.55, 2.2)[level]
    first = normal(np.cross(axis, [0.36, 0.93, 0.1]))
    other = np.cross(axis, first)
    a = rng.uniform(0, math.tau)
    tone = rng.uniform(0.78, 1.22)
    # The leaves nearest the eye have the roundest edges.
    cut = 4 - int(np.searchsorted((2.3, 2.8, 3.5), p[2])) if level == 0 else 0
    pairs = PAIRS if level == 0 else PAIRS[:3] if level == 1 else PAIRS[1:3] if level == 2 else PAIRS[1:2]
    for k, (turn, open_, long, wide) in enumerate(pairs):
        a += turn + rng.uniform(-0.22, 0.22)
        if level == 0 and k == 0 and rng.uniform() < 0.4:
            continue
        for half in (0, 1):
            b = a + half * math.pi + rng.uniform(-0.16, 0.16)
            out = math.cos(b) * first + math.sin(b) * other
            lay = open_ + rng.uniform(-0.18, 0.18)
            along = math.cos(lay) * axis + math.sin(lay) * out - UP * (0.16 if k < 2 else 0)
            face = math.sin(lay) * axis - math.cos(lay) * out
            tint = GREENS[rng.integers(len(GREENS))] * tone * rng.uniform(0.82, 1.2)
            if k == 3:
                tint = FRESH * rng.uniform(0.85, 1.15)
            elif k == 0 and rng.uniform() < 0.05:
                tint = SPENT * rng.uniform(0.7, 1.1)
            leaf(
                batch,
                p + axis * 0.006 * k,
                along,
                face,
                size * long * rng.uniform(0.9, 1.1),
                wide,
                rng.uniform(0.22, 0.42),
                rng.uniform(0.05, 0.22),
                tint,
                int(rng.integers(2)),
                min(cut, 1) if k == 3 else cut,
            )


def tree(habit, level):
    """Bark and leaves about the foot of the tree, before they have materials."""
    skin = Skin(DETAIL[level], lambda p: 0.4 * lumps(p))  # A mangrove stem is nearly a true column.
    trunk, bodies = scaffold(habit)
    roots = props(habit, level)
    if level < 2:
        scars(roots, [(0.09, 5.2, 0.052, 0.018, "scar")], BARK)
        scars(bodies[1], [(bodies[1].length * 0.42, 2.0, 0.030, 0.11, "broken")], BARK)
    leaves = Batch()
    ends = list(sprigs(skin, bodies, habit, level))
    for p, axis, seed in ends:
        if level < 2 or seed % 10 < (7, 5)[level - 2]:
            tuft(leaves, p, axis, seed, level)
    if level == 0 and habit.drops:
        # The seed sprouts on the tree and hangs there until it is as long as a hand.
        low = sorted(ends, key=lambda end: end[0][2])[: habit.drops * 3 : 3]
        for p, _, seed in low:
            long = 0.17 + 0.09 * (seed % 97) / 97
            skin.twig(
                [p - UP * 0.01, p - UP * (0.05 + long * 0.6), p - UP * (0.05 + long)],
                0.0075,
                [0.30, 0.33, 0.13],
                foot=0.4,
            )
    ring = waist(skin, trunk, level)
    skin.grow(trunk, ring, 0)
    skin.grow_roots(roots, ring)
    stain(skin)
    return skin, leaves


def stain(skin):
    """Spring tides and splashed clay darken the roots. The mark wavers from root to root."""
    p = np.asarray(skin.p)
    line = p[:, 2] - LEVEL + 0.07 * np.sin(5.1 * p[:, 0] + 3.3 * p[:, 1]) + 0.03 * np.sin(17 * p[:, 1] - 13 * p[:, 0])
    wet = smoothstep(0.62, 0.10, line)[:, None]
    skin.c = list(np.asarray(skin.c) * (1 + (np.array([0.56, 0.47, 0.38]) - 1) * wet))
