"""Indigo cotton tied on his right shoulder, falling to the middle of the calf."""

import hashlib
import itertools
from pathlib import Path

import boy_drape
import numpy as np
from sculpt import smooth

# The upper edge passes under his left arm at this height, in metres.
ARMPIT = 1.248
# The two ends are tucked over each other at his right hip.
TUCK = 1.05
HEM = 0.30
WIDTH, HEIGHT = 1.34, 1.30
SPACING = 0.016
# The share of points that may still creep when the solve stops.
RESTLESS = 0.005
# The knot sits where the top of his right shoulder is this far from the spine.
KNOT_REACH = 0.118
# Cloth taken up in folds on the way to the knot, and tied into the knot itself.
FOLDS, TIED = 0.08, 0.12
ARM_RADIUS = 0.058
# The sheet alone at each distance. The knot and its ends come on top.
TRIANGLES = (7500, 3600, 1200, 420)


def hull(points):
    """The convex outline of a set of points on a plane, counter-clockwise."""
    points = np.unique(points, axis=0)
    order = np.lexsort((points[:, 1], points[:, 0]))
    chain = []
    for pass_ in (order, order[::-1]):
        start = len(chain)
        for i in pass_:
            while len(chain) - start >= 2:
                a, b = points[chain[-2]], points[chain[-1]]
                turn = np.cross(b - a, points[i] - b)
                if turn > 0:
                    break
                chain.pop()
            chain.append(i)
        chain.pop()
    return points[chain]


class Form:
    """The smooth shape that carries the cloth: his body without its hollows.

    At each height the outline is the tight band round the torso or both
    legs, with the arms left out. Below his left arm it also takes in every
    outline above it, because cloth hangs plumb from the widest place and
    never follows the waist in. A table gives the distance of the form
    from an upright axis, by height and by angle. The angle is zero at
    his left and rises towards his back.
    """

    def __init__(self, points, triangles, joints):
        keep = np.ones(len(points), bool)
        for side in "lr":
            chain = [joints[f"{side}_{key}"] for key in ("uparm", "lowarm", "wrist")]
            chain.append(2 * chain[2] - chain[1])
            for k, (a, b) in enumerate(itertools.pairwise(chain)):
                line = b - a
                along = np.clip((points - a) @ line / (line @ line), 0, 1)
                near = np.linalg.norm(points - a - along[:, None] * line, axis=1)
                keep &= ~((near < (0.075, 0.065, 0.14)[k]) & ((along > 0.2) | (k > 0)))
        triangles = triangles[keep[triangles].all(1)]
        edges = np.vstack([triangles[:, [i, (i + 1) % 3]] for i in range(3)])
        a, b = points[edges[:, 0]], points[edges[:, 1]]
        self.levels = np.arange(0.06, points[:, 2].max() - 0.2, 0.01)
        self.angles = np.linspace(-np.pi, np.pi, 181)
        direction = np.stack((np.cos(self.angles), np.sin(self.angles)), 1)
        centre, table = [], []
        above = np.empty((0, 2))
        for z in self.levels[::-1]:
            cuts = (a[:, 2] - z) * (b[:, 2] - z) < 0
            t = ((z - a[cuts, 2]) / (b[cuts, 2] - a[cuts, 2]))[:, None]
            section = (a[cuts] + t * (b[cuts] - a[cuts]))[:, :2]
            # Above the arms the cloth lies on the chest and the shoulder
            # blade, inside the joint. The round of the shoulder stays bare.
            reach = np.interp(z, [ARMPIT, 1.34, 1.50], [0.25, 0.145, 0.125])
            section[:, 0] = section[:, 0].clip(-reach, reach)
            ring = hull(np.vstack((above, section)))
            if z <= ARMPIT:
                above = ring
            middle = np.array([0.0, 0.5 * (ring[:, 1].min() + ring[:, 1].max())])
            start = ring - middle
            side = np.roll(start, -1, axis=0) - start
            # Where the ray from the axis leaves each side of the outline. Two
            # points a hair apart make a side of no length, which stops no ray.
            turn = direction[:, [0]] * side[:, 1] - direction[:, [1]] * side[:, 0]
            reach = np.where(
                turn > 1e-7,
                np.cross(start, side)[None] / np.maximum(turn, 1e-7),
                np.inf,
            )
            centre.append(middle[1])
            table.append(reach.min(1))
        table = np.array(table[::-1]) + 0.004
        centre = np.array(centre[::-1])
        # Round the form off over three centimetres of height.
        weights = np.exp(-0.5 * (np.arange(-4, 5) / 1.5) ** 2)
        weights /= weights.sum()
        padded = np.pad(table, ((4, 4), (0, 0)), mode="edge")
        self.table = sum(w * padded[i : i + len(table)] for i, w in enumerate(weights))
        padded = np.pad(centre, 4, mode="edge")
        self.centre = sum(
            w * padded[i : i + len(centre)] for i, w in enumerate(weights)
        )
        # Measure round the chest for every height above the arms.
        self.chest = int(np.searchsorted(self.levels, ARMPIT))
        self.theta = np.linspace(-2.2 * np.pi, 2.2 * np.pi, 1409)
        radius = self.radius(self.theta[None], self.levels[: self.chest + 1, None])
        x = radius * np.cos(self.theta)
        y = radius * np.sin(self.theta)
        self.arc = np.zeros_like(x)
        self.arc[:, 1:] = np.cumsum(
            np.hypot(np.diff(x, axis=1), np.diff(y, axis=1)), axis=1
        )
        self.arc -= self.arc[:, [len(self.theta) // 2]]
        self.half = float(np.interp(np.pi, self.theta, self.arc[self.chest]))
        self.arm = np.array([joints["r_uparm"], joints["r_lowarm"]])
        # The knot lies on top of his right shoulder.
        near = keep & (abs(points[:, 0] + KNOT_REACH) < 0.012) & (points[:, 2] > 1.3)
        top = points[near][np.argmax(points[near, 2])]
        self.knot = np.array([-KNOT_REACH, top[1], top[2] + 0.012])

    def row(self, z):
        return np.clip((z - self.levels[0]) / 0.01, 0, len(self.levels) - 1.001)

    def middle(self, z):
        return np.interp(z, self.levels, self.centre)

    def radius(self, theta, z):
        """Distance of the form from its axis, at an angle and a height."""
        at = self.row(np.asarray(z))
        low = at.astype(int)
        mix = at - low
        turn = ((np.asarray(theta) + np.pi) / (2 * np.pi) % 1) * (len(self.angles) - 1)
        left = turn.astype(int)
        part = turn - left
        t = self.table
        return (1 - mix) * (
            (1 - part) * t[low, left] + part * t[low, left + 1]
        ) + mix * ((1 - part) * t[low + 1, left] + part * t[low + 1, left + 1])

    def course(self, z, s, gap):
        """A point on the form at one height, a distance round it from his left.

        A distance beyond half the girth carries on past his right side,
        where the two ends of the cloth lie over each other.
        """
        angle = np.array([np.interp(s, row, self.theta) for row in self.arc])
        at = np.minimum(self.row(np.asarray(z)), self.chest - 0.001)
        low = at.astype(int)
        mix = at - low
        index = tuple(np.indices(np.shape(z)))
        a = (1 - mix) * angle[(low, *index)] + mix * angle[(low + 1, *index)]
        r = self.radius(a, z) + gap
        return np.stack((r * np.cos(a), self.middle(z) + r * np.sin(a), z), -1)


def neckline(form, s):
    """Height of the upper edge, by distance round the body from his left side."""
    t = np.minimum(np.abs(s) / (form.half + FOLDS), 1)
    # The back sits a little higher than the front, which dips below the chest.
    return (
        ARMPIT
        + (form.knot[2] - 0.006 - ARMPIT) * t**1.3
        + 0.018 * (s > 0) * np.sin(np.pi * t)
    )


def gathered(form, s, down):
    """Take up the spare width near the upper edge, more of it towards the knot."""
    reach = np.abs(s)
    taken = FOLDS * smooth(0.15, form.half + FOLDS, reach) * smooth(0.25, 0.0, down)
    spare = (reach - form.half - FOLDS).clip(0)
    return np.sign(s) * np.minimum(reach - taken, form.half + spare)


def wind(form, u, v, ridge=0.0):
    """Hang every warp plumb from the sloping upper edge, once round the body."""
    s = (0.5 - u) * WIDTH
    down = v * HEIGHT
    return form.course(
        neckline(form, s) - down, gathered(form, s, down), 0.004 + 0.008 * u + ridge
    )


def gather(form, u, v):
    """Where the cloth is held, and how firmly.

    Both upper corners go into the knot. The upper edge is held along
    the chest and the back, and the two ends are tucked at his right hip.
    """
    s = (0.5 - u) * WIDTH
    reach = np.abs(s)
    down = v * HEIGHT
    end = np.minimum(u, 1 - u) * WIDTH
    # Small ridges in the held edge start the folds that fan out from the knot.
    ridge = 0.005 * np.sin(210 * reach) * smooth(0.18, 0.40, reach)
    p = wind(form, u, v, ridge * smooth(0.07, 0.0, down))
    tie = smooth(TIED + 0.05, TIED - 0.03, end) * smooth(0.10, 0.0, down)
    # Each corner leaves the knot as a rope lying on the shoulder, one
    # down the chest and the other down the shoulder blade.
    phase = 130 * end
    rope = form.course(
        form.knot[2] - 0.006 - 0.70 * down,
        np.sign(s) * (form.half - 0.60 * down - 0.10 * end),
        0.010 + 0.005 * np.sin(phase),
    )
    rope[..., 2] += 0.005 * np.cos(phase)
    edge = 0.92 * smooth(0.060, 0.012, down)
    tuck = (
        0.85
        * smooth(form.half - 0.14, form.half - 0.04, reach)
        * np.exp(-(((p[..., 2] - TUCK) / 0.03) ** 2))
    )
    p += tie[..., None] * (rope - p)
    return p, np.maximum(np.maximum(tie, edge), tuck)


def springs(u, v):
    """Warp, weft, both diagonals and the two bending pairs of the flat cut."""
    table = np.stack((u * WIDTH, v * HEIGHT), -1)
    h, w = u.shape
    bend = 0.03
    for dy, dx, tension, compression in (
        (1, 0, 1, 0.61),
        (0, 1, 0.90, 0.05),
        (1, 1, 0.62, 0.08),
        (1, -1, 0.62, 0.08),
        (2, 0, 2 * bend, bend),
        (0, 2, 2 * bend, 0.5 * bend),
    ):
        a = np.s_[: h - dy, max(0, -dx) : min(w, w - dx)]
        b = np.s_[dy:, max(0, dx) : min(w, w + dx)]
        yield a, b, np.linalg.norm(table[b] - table[a], axis=2), tension, compression


def layers(form, u, v):
    """Where each point may lie, as a share of the form's own girth.

    Nothing in the solve stops one layer passing through another. Past
    his right side the front of the cloth lies over the end of the back,
    and its own end lies over the back. There the back is held down on
    the form, and the front stays a finger's width outside it.
    """
    reach = np.abs((0.5 - u) * WIDTH)
    crossing = smooth(form.half - 0.28, form.half - 0.20, reach)
    crossing = crossing * smooth(0.10, 0.20, v * HEIGHT)
    front = u > 0.5
    inner = 1.012 + 0.030 * u + 0.050 * crossing * front
    return inner, crossing * ~front, crossing * front


def keep_out(form, p, bounds):
    """Push the cloth off the form and the bare arm. Return how hard it pressed."""
    inner, under, over = bounds
    x, y, z = p.transpose(2, 0, 1)
    middle = form.middle(z)
    radius = np.maximum(np.hypot(x, y - middle), 1e-6)
    share = radius / form.radius(np.arctan2(y - middle, x), z)
    press = np.maximum(0, inner / share - 1)
    # The outer layer hangs freer towards the hem. The one under it cannot.
    slack = 0.012 * under + over * (0.03 + 0.10 * smooth(0.90, 0.40, z))
    held = (under + over) * np.minimum(0, (inner + slack) / share - 1)
    x += x * (press + held)
    y += (y - middle) * (press + held)
    start, end = form.arm
    line = end - start
    along = np.clip((p - start) @ line / (line @ line), 0.05, 1)
    away = p - (start + along[..., None] * line)
    distance = np.linalg.norm(away, axis=2)
    push = np.maximum(0, ARM_RADIUS - distance) / np.maximum(distance, 1e-6)
    p += away * push[..., None]
    return press


def simulate(form, u, v):
    """A damped position solve of the hanging cloth, to rest."""
    rows, columns = u.shape
    anchor, pins = gather(form, u, v)
    free = (1 - pins)[..., None]
    p = anchor.copy()
    edges = list(springs(u, v))
    bounds = layers(form, u, v)
    # A finer grid carries less mass at each point, so it takes shorter steps.
    step = np.sqrt((34 * 44) / ((rows - 1) * (columns - 1))) / 600
    velocity = np.zeros_like(p)
    for count in range(9000):
        previous = p.copy()
        velocity[..., 2] -= 9.81 * step**2
        p += velocity * free
        for _ in range(3):
            boy_drape.relax(p, free, edges)
        press = keep_out(form, p, bounds)
        p += pins[..., None] * (anchor - p)
        moved = p - previous
        velocity = moved * (0.92 - 0.5 * np.minimum(1, press * 30))[..., None]
        if count % 20 == 0 and count * step >= 1.4:
            speed = np.linalg.norm(moved, axis=2) / step
            if speed.max() < 0.002:
                break
    # A few points may keep trembling between two contacts. The rest must lie still.
    restless = np.count_nonzero(speed > 0.002)
    if restless > RESTLESS * speed.size:
        raise ValueError(
            f"Shoulder wrapper still moving at {restless} points, "
            f"up to {speed.max() * 1000:.1f} mm/s"
        )
    print(
        f"Indigo cotton {rows} x {columns} at rest after {count * step:.2f} s, "
        f"{restless} points above 2 mm/s",
        flush=True,
    )
    return p


def level(points, table):
    """Cut the hem level across the hanging cloth, keeping every warp's dye.

    Each warp keeps its own folds. The rows are spread again along the
    length that is left, and the flat cut follows them.
    """
    rows, columns = points.shape[:2]
    u = np.linspace(0, 1, columns)
    hem = HEM + 0.006 * np.cos(9 * u + 0.4) + 0.003 * np.sin(31 * u)
    share = np.linspace(0, 1, rows)
    cut, flat = np.empty_like(points), np.empty_like(table)
    for column in range(columns):
        z = points[:, column, 2]
        below = np.flatnonzero(z < hem[column])
        if not len(below) or below[0] == 0:
            raise ValueError(f"Warp {column} does not reach the hem")
        last = below[0]
        t = (z[last - 1] - hem[column]) / (z[last - 1] - z[last])
        line, dye = (
            np.vstack(
                (a[:last, column], (1 - t) * a[last - 1, column] + t * a[last, column])
            )
            for a in (points, table)
        )
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        at = share * run[-1]
        for k in range(3):
            cut[:, column, k] = np.interp(at, run, line[:, k])
        for k in range(2):
            flat[:, column, k] = np.interp(at, run, dye[:, k])
    return cut, flat


def settle(folder, form, spacing=SPACING):
    """The settled grid and its flat cut, shared by every level of a build."""
    rows, columns = (1 + int(np.ceil(span / spacing)) for span in (HEIGHT, WIDTH))
    v, u = np.mgrid[0 : 1 : complex(rows), 0 : 1 : complex(columns)]
    stamp = hashlib.sha256(np.__version__.encode())
    stamp.update(Path(__file__).read_bytes().split(b"\n\ndef level(")[0])
    stamp.update(Path(boy_drape.__file__).read_bytes())
    for values in (form.table, form.centre, form.arm, [spacing]):
        stamp.update(np.asarray(values).tobytes())
    path = folder / f"indigo_{stamp.hexdigest()[:16]}.npy"
    if path.exists():
        points = np.load(path, allow_pickle=False)
        if points.shape != (rows, columns, 3) or not np.isfinite(points).all():
            raise ValueError("Invalid saved shoulder wrapper")
    else:
        points = simulate(form, u, v)
        np.save(path, points)
    return level(points, np.stack((u * WIDTH, v * HEIGHT), -1))


def cotton():
    import studio

    mat = studio.simple("Indigo cotton", (0.012, 0.016, 0.042), 0.89)
    mat.use_backface_culling = False
    return mat


def tie(mat, level, knot):
    """An overhand knot of the two corners, with both ends standing out of it."""
    import boy_cloth

    t = np.linspace(-0.41, 2 * np.pi + 0.63, (52, 30, 16, 10)[level])
    centre = knot + np.stack(
        (
            0.010 * (np.sin(t) + 2 * np.sin(2 * t)),
            0.010 * (np.cos(t) - 2 * np.cos(2 * t)),
            0.004 + 0.010 * np.sin(3 * t),
        ),
        1,
    )
    yield boy_cloth.tube("Knot", centre, 0.017, 0.013, mat, 0.51, (12, 8, 5, 4)[level])
    for sign in (-1, 1):
        s = np.linspace(0, 1, (12, 8, 5, 3)[level])
        centre = knot + np.stack(
            (
                -0.012 - 0.050 * s + 0.004 * np.sin(7 * s),
                sign * (0.012 + 0.030 * s),
                0.006 + 0.022 * np.sin(2.4 * s) - 0.050 * s**2,
            ),
            1,
        )
        yield boy_cloth.tube(
            "End", centre, 0.015, 0.006, mat, 0.14 * sign, (8, 6, 4, 4)[level]
        )


def influences(obj):
    """Hang the cloth from the chest and hips, and let each leg carry its side."""
    for vertex in obj.data.vertices:
        x, _, z = vertex.co
        if z > 0.98:
            mid = smooth(0.98, 1.12, z)
            upper = smooth(1.12, 1.29, z)
            tie = smooth(1.36, 1.44, z) * smooth(-0.05, -0.11, x)
            yield {
                "pelvis": 1 - mid,
                "spine_01": mid - upper,
                "spine_03": upper * (1 - tie),
                "clavicle_r": upper * tie,
            }
        else:
            leg = smooth(0.98, 0.66, z)
            shin = smooth(0.60, 0.36, z)
            left = smooth(-0.145, 0.145, x)
            yield {
                "pelvis": 1 - leg,
                "thigh_l": leg * left * (1 - shin),
                "thigh_r": leg * (1 - left) * (1 - shin),
                "calf_l": leg * left * shin,
                "calf_r": leg * (1 - left) * shin,
            }


def clear(points, skin, gap=0.006):
    """Lift the cloth off the skin wherever the smooth form lay inside it.

    Over the shoulder the cloth comes up through its top, as a strap
    does, and never out through the side into the arm.
    """
    from mathutils import Vector

    up = Vector((0, 0, 1))
    lifted = 0
    for p in points.reshape(-1, 3):
        at = Vector(p)
        hit, normal, _, _ = skin.find_nearest(at)
        if (at - hit).dot(normal) >= gap:
            continue
        lifted += 1
        over = skin.ray_cast(at, up, 0.12)[0] if p[2] > 1.34 and p[0] < -0.05 else None
        p[:] = over + up * gap if over is not None else hit + normal * gap
    return lifted


def cut(out, form, skin, mat, level):
    """The settled wrapper, its knot and both ends, before anything carries them."""
    import boy_cloth
    import game

    points, table = settle(out, form)
    for _ in range(2):
        lifted = clear(points, skin)
        # Ease each lifted point towards its neighbours so no row stands proud.
        points[1:-1, 1:-1] = 0.5 * points[1:-1, 1:-1] + 0.125 * (
            points[:-2, 1:-1] + points[2:, 1:-1] + points[1:-1, :-2] + points[1:-1, 2:]
        )
    print(
        "Lifted", lifted, "then", clear(points, skin), "points off the skin", flush=True
    )
    fabric = boy_cloth.grid("Shoulder wrapper", points, table / WIDTH, mat)
    fabric.data.flip_normals()
    pieces = list(tie(mat, level, form.knot))
    game.reduce(fabric, TRIANGLES[level])
    for obj in [fabric, *pieces]:
        obj.modifiers.clear()
    return fabric, pieces


def dress(out, arm, level, form, skin):
    """The wrapper as one skinned mesh."""
    import game
    import rig

    fabric, pieces = cut(out, form, skin, cotton(), level)
    for obj in [fabric, *pieces]:
        rig.attach(obj, arm, influences(obj))
    game.join_parts(fabric, pieces)
    return fabric
