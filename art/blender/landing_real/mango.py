"""The bush mango, Irvingia gabonensis, that shades the path above the Landing.

The habit follows village trees: a short grey bole that forks low, a root flare over bare
clay, plates of bark lifting off tan wood, and leafy shoots that hang from upturned limbs.
"""

import math

import numpy as np
import trees
from kit import smoothstep, srgb
from place import materials
from place.geometry import Batch, colour, link, unit
from place.limbs import STRIP, TILE, Branch, Detail, Side, Skin, normal

UP = np.array([0.0, 0.0, 1.0])
FLARE = 0.74  # Height at which the roots have merged into the bole.
PIPE = 2.35
DETAIL = (
    Detail(least=0.15),
    Detail(row=3.6, least=0.17, blend=2, crotch=4, thinnest=4, facet=0.10),
    Detail(row=6, least=0.34, blend=1, crotch=2, thinnest=4, facet=0.17),
    Detail(row=9, least=0.60, blend=1, crotch=2, thinnest=4, facet=0.26),
)
# Azimuth, reach and girth of each surface root, and how far it wanders sideways.
ROOTS = (
    (0.35, 1.02, 1.00, 0.16),
    (1.36, 0.78, 0.82, -0.12),
    (2.42, 1.15, 1.06, 0.10),
    (3.38, 0.80, 0.78, 0.17),
    (4.36, 1.08, 1.02, -0.15),
    (5.42, 0.86, 0.88, 0.11),
)
GREY = np.array([0.65, 0.62, 0.575])
LEAF = np.array([0.20, 0.28, 0.22])
TWIG = np.array([0.46, 0.395, 0.335])  # Young wood is red-brown and smooth.
# Limb tips and elbows set the shape of the crown. The fruit hangs between them.
FORK = np.array([0.16, -0.27, 1.95])


def spline(points, step):
    """A centripetal curve through every point, resampled evenly."""
    p = np.asarray(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        t1 = np.linalg.norm(b - a) ** 0.5
        t2 = t1 + np.linalg.norm(c - b) ** 0.5
        t3 = t2 + np.linalg.norm(d - c) ** 0.5
        t = np.linspace(t1, t2, 24, endpoint=False)[:, None]
        l = (a * (t1 - t) + b * t) / t1
        m = (b * (t2 - t) + c * (t - t1)) / (t2 - t1)
        r = (c * (t3 - t) + d * (t - t2)) / (t3 - t2)
        l, r = (l * (t2 - t) + m * t) / t2, (m * (t3 - t) + r * (t - t1)) / (t3 - t1)
        out.append((l * (t2 - t) + r * (t - t1)) / (t2 - t1))
    out = np.vstack([*out, p[-2:-1]])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]
    s = np.linspace(0, along[-1], max(3, round(along[-1] / step) + 1))
    return np.column_stack([np.interp(s, along, out[:, k]) for k in range(3)])


def girth(branch, base, tip):
    """Wood above a side shoot is thinner by what that shoot feeds."""
    s, e = branch.along, PIPE
    shed = np.zeros(len(s))
    for kid in branch.kids:
        if kid.branch.end != "tip":
            continue
        w = kid.branch.width(0)
        shed += w**e * smoothstep(kid.at - 0.6 * w, kid.at + 1.6 * w, s)
    rest = base**e - tip**e - shed[-1]
    if rest < 0:
        shed *= (base**e - tip**e) / shed[-1]
        rest = 0
    branch.radius = np.maximum(tip, (base**e - shed - rest * s / s[-1]).clip(0) ** (1 / e))


def nearest(branch, point):
    i = int(np.argmin(np.linalg.norm(branch.path - point, axis=1)))
    return branch.along[i]


def scars(branch, places, tint=GREY):
    """Old wounds: the bark has closed over a branch that was shed or cut."""
    for s, angle, width, length, end in places:
        d = branch.direction(s)
        side = normal(np.cross(d, UP if abs(d[2]) < 0.8 else unit(0.3)))
        out = math.cos(angle) * side + math.sin(angle) * np.cross(d, side)
        start = branch.at(s)
        reach = branch.width(s) + length
        away = normal(out + d * (0.10 if end == "scar" else 0.55))
        path = start + np.linspace(0, reach, 5)[:, None] * away
        if end == "broken":
            path += np.linspace(0, 1, 5)[:, None] ** 2 * UP * length * 0.22
        branch.kids.append(Side(s, Branch(path, width * np.linspace(1, 0.86, 5), end=end, tint=tint)))


def secondary(parent, s, angle, length, width, rng):
    """A side limb leaves low, turns up to the light and sags at its leafy end."""
    d = parent.direction(s)
    side = normal(np.cross(d, UP) + 1e-6)
    out = math.cos(angle) * side + math.sin(angle) * np.cross(side, d)
    away = normal(out + d * rng.uniform(0.75, 1.25) + UP * 0.06)
    start = parent.at(s)
    turn = normal(np.cross(UP, away)) * rng.uniform(-0.24, 0.24)
    lift = rng.uniform(0.16, 0.40)
    points = [
        start,
        start + away * length * 0.24,
        start + (away + turn * 0.35 + UP * lift * 0.5) * length * 0.52,
        start + (away * 0.98 + turn + UP * lift * 0.72) * length * 0.79,
        start + (away * 0.98 + turn * 1.3 + UP * lift * 0.36) * length,
    ]
    path = spline(points, 0.07)
    return Branch(path, np.interp(np.linspace(0, 1, len(path)), [0, 1], [width, 0.006]), tint=TWIG * 1.15)


def skeleton():
    """The same tree at every level: the bole, its six limbs, their side limbs and fruiting shoots."""
    draws = np.random.default_rng(311)
    tips, elbows, fruiting = [], [], []
    for i in range(6):
        axis = unit(i * 2.4 + 0.11)
        reach = draws.uniform(1.85, 3.44)
        tip = FORK + axis * reach + UP * (0.85 if i in (0, 3) else draws.uniform(1.22, 3.1))
        tips.append(tip)
        elbows.append(FORK + 0.47 * (tip - FORK) + unit(i * 2.4 + 1.37) * 0.38)
        fruiting.append(draws.uniform(size=(6, 4)))

    def limb(start, i):
        """Bend at each old side shoot, first one way and then the other."""
        tip, elbow = tips[i], elbows[i]
        out = normal((tip - elbow) * [1, 1, 0])
        crown = tip + out * 0.42 + UP * (0.62 if i in (0, 3) else 0.86)
        path = spline([*start, elbow, tip, crown], 0.07)
        s = np.linspace(0, 1, len(path))[:, None]
        sway = normal(np.cross(out, UP))
        kink = np.abs((s * 5.5 + i * 0.37) % 2 - 1) - 0.5
        return path + (sway * kink * 0.105 + UP * np.roll(kink, 3, 0) * 0.05) * smoothstep(0.12, 0.35, s)

    limbs = {}
    bole = [
        [0, 0, -0.42],
        [0.01, 0.02, 0.0],
        [0.055, 0.0, 0.52],
        [0.035, -0.10, 1.02],
        [0.08, -0.19, 1.42],
        [0.075, -0.225, 1.80],
    ]
    trunk = Branch(
        limb([*np.array(bole), np.array([-0.05, -0.20, 2.10]), np.array([-0.38, -0.09, 2.40])], 1), 0.25, tint=GREY
    )
    # The kinks belong to the limb. Straighten the bole again.
    limbs[1] = trunk
    east = trunk.at(nearest(trunk, [0.075, -0.215, 1.80]))
    limbs[5] = Branch(limb([east, east + [0.16, -0.06, 0.30], east + [0.46, -0.16, 0.72]], 5), 0.18, tint=GREY)
    low = trunk.at(nearest(trunk, [0.05, -0.12, 1.06]))
    limbs[0] = Branch(limb([low, low + [0.27, 0.05, 0.25], low + [0.62, 0.17, 0.66]], 0), 0.11, tint=GREY)
    fork = limbs[5].at(1.22)
    limbs[2] = Branch(limb([fork, fork + [0.0, -0.30, 0.17]], 2), 0.11, tint=GREY)
    fork = limbs[5].at(0.66)
    limbs[3] = Branch(limb([fork, fork + [0.09, 0.26, 0.17], fork + [0.22, 0.66, 0.36]], 3), 0.105, tint=GREY)
    fork = trunk.at(nearest(trunk, [-0.45, -0.07, 2.42]))
    limbs[4] = Branch(limb([fork, fork + [-0.17, -0.27, 0.32]], 4), 0.115, tint=GREY)

    side = []
    forks = {1: nearest(trunk, fork), 5: 1.22}
    for i, body in limbs.items():
        rng = np.random.default_rng([i, 40])
        first = nearest(body, elbows[i]) - (0.10 if i in (0, 3) else 0.32)
        if i in forks:
            first = max(first, forks[i] + 0.58)
        # Each collar needs its own length of limb.
        last = body.length * 0.965
        stops = np.linspace(first, last, 1 + int((last - first) / 0.29))
        for j, s in enumerate(stops):
            s += rng.uniform(-0.03, 0.03)
            t = j / (len(stops) - 1)
            grown = Branch(body.path, body.radius)
            angle = j * 2.4 + i + rng.uniform(-0.3, 0.3)
            # Shaded shoots under a limb die young.
            if math.sin(angle) < -0.55:
                angle = -angle
            length = (1.52 - 0.66 * t) * rng.uniform(0.82, 1.14)
            kid = secondary(grown, s, angle, length, (0.043 - 0.014 * t) * rng.uniform(0.86, 1.12), rng)
            body.kids.append(Side(s, kid))
            side.append((i, j, kid))

    for i, body in limbs.items():
        if i not in (1, 5):
            girth(body, body.radius[0], 0.014)
    limbs[5].kids += [Side(0.66, limbs[3]), Side(1.22, limbs[2])]
    girth(limbs[5], 0.182, 0.014)
    trunk.kids += [
        Side(nearest(trunk, low), limbs[0]),
        Side(nearest(trunk, east), limbs[5]),
        Side(nearest(trunk, fork), limbs[4]),
    ]
    girth(trunk, 0.262, 0.014)
    low = []
    for i in range(6):
        for j, (at, out, along, drop) in enumerate(fruiting[i]):
            a = i * 2.4 + j * 1.41
            start = elbows[i] + (tips[i] - elbows[i]) * (0.13 + 0.83 * at)
            knee = start + unit(a) * (0.27 + 0.30 * out) + 0.27 * UP
            end = knee + unit(a + 0.35) * (0.32 + 0.36 * along) - UP * (0.24 + 0.57 * drop)
            low.append((i, j, a, [limbs[i].at(nearest(limbs[i], start)), knee, end]))
    return trunk, limbs, side, low


def profile(points, rows):
    """Distance from the bole and height, from under the clay up to the plain trunk."""
    path = spline([[d, 0, z] for d, z in points], 0.01)
    # Rows stand closer where the root turns out along the ground.
    at = np.linspace(1, 0, rows + 1) ** 0.85 * (len(path) - 1)
    return path[np.rint(at).astype(int)][:, [0, 2]]


def crest_line(r, top, reach):
    """Down the bole, out along the clay, then deep enough to stay buried on a leaning tree."""
    return [
        (r, top),
        (r + 0.015, 0.45),
        (r + 0.09, 0.26),
        (r + 0.23, 0.185),
        (reach * 0.80, 0.105),
        (reach * 1.02, -0.13),
        (reach * 1.12, -0.45),
    ]


def flare(skin, trunk, level):
    """Each root starts as a rib on the bole, turns out and runs along the ground."""
    rows, wide = (11, 6, 3, 2)[level], level == 0
    foot = nearest(trunk, trunk.at(0) + [0.04, -0.11, FLARE + 0.42])
    r, top = trunk.width(foot), trunk.at(foot)
    n = len(ROOTS) * (4 if wide else 2)
    columns = []
    for (a, reach, thick, wander), (b, *_) in zip(ROOTS, [*ROOTS[1:], (ROOTS[0][0] + math.tau,)]):
        crest = profile(crest_line(r, top[2], reach), rows)
        hollow = profile([(r, top[2]), (r * 0.95, 0.44), (r * 0.90, 0.20), (r * 0.97, 0.0), (r * 1.12, -0.42)], rows)
        out, across = unit(a), unit(a + math.pi / 2)
        t = np.linspace(1, 0, rows + 1)[:, None]
        drift = across * wander * reach * smoothstep(r, reach, crest[:, :1])
        rib = out * crest[:, :1] + drift + UP * crest[:, 1:]
        gap = unit((a + b) / 2) * hollow[:, :1] + UP * hollow[:, 1:]
        # The hollow stays darker: it is damp and holds dust.
        shade = 1 - 0.34 * np.sin(np.pi * np.minimum(1, t * 1.1))
        if not wide:
            columns += [(rib, 1.0), (gap, shade)]
            continue
        half = math.sin(math.tau / n) * r * (1 - t) ** 2 + (0.085 - 0.035 * t) * thick * (1 - (1 - t) ** 2)
        round_ = (r - np.sqrt((r * r - half * half).clip(0))) * (1 - t)
        fall = 0.125 * thick * smoothstep(0.10, 0.5, t)
        side = rib - out * round_ - UP * fall
        columns += [(side - across * half, 0.90), (rib, 1.06), (side + across * half, 0.90), (gap, shade)]

    step = round(math.tau * r / STRIP) / n
    per = n // len(ROOTS)
    middle = 1 if wide else 0  # The crest, within its root.

    def grain(points, t):
        """Every root wears its own width of bark. The slack folds into the hollows."""
        # Vertex i, then the next. Each edge belongs to the root whose crest is nearer.
        wide_ = np.maximum(step, np.linalg.norm(np.roll(points, -1, 0) - points, axis=1) / STRIP)
        wide_ = step + (wide_ - step) * smoothstep(0, 0.25, t)
        u = np.empty((n, 2))
        for m in range(len(ROOTS)):
            crest = m * per + middle
            up = down = crest * step
            for e in range(crest, crest + per // 2):
                u[e], up = (up, up + wide_[e]), up + wide_[e]
            for e in range(crest - 1, crest - 1 - per // 2, -1):
                # The first root borrows the last edge, one turn earlier.
                turn = n * step if e < 0 else 0
                u[e], down = (down - wide_[e] + turn, down + turn), down - wide_[e]
        return u

    ring = previous = None
    for k in range(rows + 1):
        points = np.array([column[k] for column, _ in columns])
        # The bole leans away from the centre of its roots.
        points += top * [1, 1, 0] * smoothstep(0, top[2], points[:, 2:])
        points += (points - points.mean(0)) * [1, 1, 0] * skin.lumps(points)[:, None] * 0.8
        shade = np.array([np.broadcast_to(tone, (rows + 1, 1))[k, 0] for _, tone in columns])[:, None] * GREY
        # Rain splashes red clay up the foot of the tree.
        splash = smoothstep(0.40, 0.07, points[:, 2] + 0.05 * np.sin(np.arange(n) * 2.3))[:, None]
        shade = shade * (1 + (np.array([0.80, 0.59, 0.42]) - 1) * splash)
        v = np.zeros(n)
        if ring:
            # A crest is longer than the hollow beside it. Level the rows, or the plates shear.
            rise = np.linalg.norm(points - previous, axis=1) / TILE
            v = ring.v + 0.25 * rise + 0.75 * rise.mean()
        new = skin.ring(points, shade, grain(points, 1 - k / rows), v)
        if ring:
            skin.bridge(ring, new)
        ring, previous = new, points
    return ring, foot


def lumps(p):
    """Slow swellings. A limb is never quite round."""
    x, y, z = np.asarray(p).T
    broad = np.sin(5.1 * z + 3.2 * x + 1.7) * np.sin(7.3 * x - 5.7 * y + 0.6)
    fine = np.sin(9.7 * z - 6.1 * y + 0.4) * np.sin(13.3 * y + 11.1 * x)
    return 0.095 * broad + 0.065 * fine


def leaf_card(batch, p, along, size, roll, tint, cell):
    from place.plants import uv

    v = normal(along)
    side = normal(np.cross(v, UP + 1e-3))
    u = (math.cos(roll) * side + math.sin(roll) * np.cross(v, side)) * size / 2
    v = v * size
    batch.grid([[p - u, p + u], [p + v - u, p + v + u]], tint, uv(cell, 2, 2))


def shoots(skin, leaves, side, level):
    """Leaves hang on real twigs. Coarser levels keep fewer, larger cards."""
    share = (1, 0.5, 0.26, 0.13)[level]
    grow = (1, 1.34, 1.8, 2.5)[level]
    count = 0
    for i, j, kid in side:
        rng = np.random.default_rng([i, j, 77])
        n = 7
        for k in range(n + 1):
            s = kid.length * (0.30 + 0.70 * k / n)
            end = k == n
            d = kid.direction(min(s, kid.length - 1e-3), 0.05)
            across = normal(np.cross(d, UP)) * (1 if k % 2 else -1)
            away = normal(
                d * (1 if end else 0.62)
                + across * (0.1 if end else rng.uniform(0.6, 1.0))
                + UP * rng.uniform(-0.1, 0.4)
            )
            length = rng.uniform(0.24, 0.46) * (1.0 - 0.25 * k / n)
            start = kid.at(s)
            path = np.array(
                [
                    start,
                    start + away * length * 0.5 + UP * 0.012,
                    start + away * length * 0.93 - UP * length * rng.uniform(0.10, 0.42),
                ]
            )
            r = 0.0075 * (1 - 0.3 * k / n)
            if level == 0 or (level == 1 and k % 2 == 0):
                skin.twig(path if level == 0 else path[::2], r, TWIG)
            cards = 9 if not end else 11
            tone = rng.uniform(0.72, 1.22)
            for c in range(cards):
                pick = rng.uniform()
                t = 0.22 + 0.78 * (c + rng.uniform(0, 0.8)) / cards
                roll, size = rng.uniform(0, math.tau), rng.uniform(0.40, 0.54)
                turn, sag, light = rng.uniform(-0.25, 0.25), rng.uniform(0.15, 0.85), rng.uniform(0.6, 1.3)
                if pick > share:
                    continue
                p = start + (path[-1] - start) * t + UP * 0.02 * math.sin(math.pi * t)
                spin = c * 2.4 + turn
                out = math.cos(spin) * across + math.sin(spin) * np.cross(away, across)
                along = normal(away * 0.75 + out * 0.8 - UP * sag)
                colour = np.array([0.49, 0.61, 0.41]) * tone * light
                colour = 0.67 * colour * [0.4, 0.47, 0.51] + np.array([0.069, 0.092, 0.083])
                x, y = (c % 2) * 256, 512 + ((c // 2 + k) % 2) * 256
                leaf_card(leaves, p, along, size * grow, roll, colour, (x, y, x + 256, y + 256))
                count += 1
    return count


def tree(level):
    """Bark and leaves about the foot of the tree, before they have materials."""
    trunk, limbs, side, low = skeleton()
    if level < 2:
        scars(trunk, [(nearest(trunk, [0.04, -0.09, 0.90]), 2.2, 0.066, 0.022, "scar")])
        scars(limbs[0], [(1.02, 1.2, 0.040, 0.12, "broken")])
    skin = Skin(DETAIL[level], lumps)
    if level >= 2:
        for body in limbs.values():
            body.kids = [k for k in body.kids if any(k.branch is b for b in limbs.values())]
    ring, s = flare(skin, trunk, level)
    skin.grow(trunk, ring, s)
    leaves = Batch()
    shoots(skin, leaves, side, level)
    for i, j, a, path in low:
        bow = path[1] * 0.45 + path[2] * 0.55 + UP * 0.07 + unit(a + 1.9) * 0.05
        skin.twig([*path[:2], bow, path[2]] if level == 0 else path, 0.013, TWIG)
        rng = np.random.default_rng([i, j, 5])
        for k in range((3, 2, 1, 0)[level]):
            p = path[2] + (path[1] - path[2]) * 0.24 * k
            along = normal(path[2] - bow) + unit(a + 2.4 * k) * 0.7 - UP * 0.4
            x, y = (k % 2) * 256, 512 + (j % 2) * 256
            leaf_card(
                leaves, p, along, 0.5, rng.uniform(0, math.tau), LEAF * rng.uniform(0.8, 1.2), (x, y, x + 256, y + 256)
            )
    return skin, leaves, low


def fruit(level, low, green):
    """Low shoots carry the fruit, and one tree in the grove wears their nearer leaves."""
    from props import shape

    skin = shape.surface(True, True)
    colour(skin, "tint", [srgb("7e9530" if v.co.z < 0.032 else "503915") for v in skin.vertices])
    skin.materials.append(materials.material("mango skin", rough=0.41))
    sprays = Batch()
    for i, j, a, (_, knee, end) in low:
        for k in range(5 - level):
            bud = end + (knee - end) * k / 5
            # Spur leaves vary in age, size and elevation.
            lateral = bud + unit(a + 1.45 * (-1) ** k) * 0.29 + 0.044 * UP
            sprays.tube([bud, lateral], [0.006, 0.003], [0.48, 0.4, 0.32], 3, caps=False)
            for at, turn, size, seed in ((lateral, 1.4, 1.26, [k, j, i, 23]), (bud, 0, 1.16, [i, j, k])):
                trees.spray(sprays, at, a + turn, size, max(1, level), np.random.default_rng(seed), veined=True)
        if i in (0, 3) and j % 2 == 0:
            stalk = end - UP * 0.083
            sprays.tube([end, stalk], [0.003, 0.0015], [0.45, 0.51, 0.29], 4)
            link("bush_mango", skin).location = stalk - [0.003, 0.001, 0.0416]
    sprays.make("mango sprays", green)


def grow(out, level, base, leaf, green):
    """Place the fruit tree at `base`. The trees above the path share its wood and leaves."""
    skin, leaves, low = tree(level)
    fruit(level, [(i, j, a, np.asarray(path) + base) for i, j, a, path in low], green)
    bark = materials.material("bush mango bark", out, materials.MANGO)
    wood = skin.make("bush mango", bark)
    wood.location = base
    canopy = leaves.make("bush mango canopy", leaf)
    canopy.location = base
    return wood, canopy


def runners(matrix, land):
    """Where each root goes to ground in the world, the way it heads and its girth."""
    for a, reach, thick, wander in ROOTS:
        d = np.linspace(0.36, 0.92, 15) * reach
        side = wander * reach * smoothstep(0.25, reach, d)
        height = np.interp(d, *np.transpose(crest_line(0.25, 1, reach)[2:]))
        path = unit(a) * d[:, None] + unit(a + math.pi / 2) * side[:, None] + UP * height[:, None]
        path = path @ matrix[:3, :3].T + matrix[:3, 3]
        # A leaning tree lifts the roots on one side and buries them on the other.
        shown = [k for k, (x, y, z) in enumerate(path) if z > land(x, y) + 0.02]
        k = min(max(shown, default=0), len(path) - 2)
        yield path[k], normal((path[k + 1] - path[k]) * [1, 1, 0]), 0.050 * thick
