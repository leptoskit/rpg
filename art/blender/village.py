"""The village building kit: parts on a half-metre grid, and what joins them.

A part is a `Part`: plain arrays, straight and clean, made by a function that
takes a level of detail (0 is the most detailed). A `House` places parts along
the sides of a rectangle, then bends the whole building at once, so posts,
walls and roof lean together and no two copies of a part end up alike.

Along a side, x runs left to right as you face the wall, y runs into the
building from the wall's foot, and z is up. Parts that run round a building
carry their texture position from one to the next, so no join shows.

The occlusion that a shared texture cannot hold goes into vertex colours.
Undersides and cut ends get normals bent outwards and up. The engine lights a
downward normal with almost nothing, and in life the sunlit ground lights them.
"""

import math
import zlib

import bpy
import numpy as np
from kit import noise, smoothstep
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from surfaces import PERIOD, SIZE, STRIPS

FLOOR = 0.18  # the veranda stands this far above the ground
WALL_TOP = 2.50  # above the floor
RIDGE_IN = 2.0  # the ridge runs this far inside the outer wall
EAVE_OUT = 1.25
MATERIALS = ("earth", "palm", "painted", "craft", "board")

# (distance in from the wall, height), from the eave to the ridge.
STREET_ROOF = np.array(
    [(-1.25, 2.38), (-1.05, 2.72), (-0.62, 3.28), (0.10, 4.06), (0.90, 4.88), (1.55, 5.50), (2.00, 5.86)]
)
COURT_ROOF = np.array([(-0.92, 2.52), (-0.76, 2.86), (-0.34, 3.48), (0.36, 4.40), (1.00, 5.20), (1.50, 5.86)])
STREET_EAVE, COURT_EAVE = (-1.05, 2.15), (-0.74, 2.29)  # the lower lip
POST_IN = -0.95  # posts stand this far outside the wall

# What each level of detail keeps.
DETAIL = [
    {"across": 3, "street": 5, "court": 4, "court_across": 2, "wall": 2, "rows": (0, 0.14, 0.55, 1.30, 2.5)},
    {"across": 2, "street": 5, "court": 3, "court_across": 2, "wall": 1, "rows": (0, 0.14, 1.2, 2.5)},
    {"across": 1, "street": 3, "court": 2, "court_across": 1, "wall": 1, "rows": (0, 2.0, 2.5)},
    {"across": 1, "street": 1, "court": 1, "court_across": 1, "wall": 1, "rows": (0, 2.5)},
]


# --- Parts ---------------------------------------------------------------


class Part:
    """Arrays for one piece of building. `spans` is the texture length it uses, by track."""

    def __init__(self):
        self.pieces = []
        self.spans = {}

    def add(self, points, faces, u, v, strip, *, smooth, track=None, bend=None, tint=1.0, fixed=False, material=None):
        """Adds faces (rows of three or four indices into `points`).

        `u` is in metres and repeats, unless `fixed`, when it is texture U.
        `bend` is (direction, amount): how far normals turn from the surface.
        `tint` is a number, one number for each point, a colour, or rows of colour.
        """
        points = np.asarray(points, float).reshape(-1, 3)
        count = len(points)
        where = STRIPS.get(strip)  # None for a part with a texture of its own
        if where and not fixed and where.right - where.left < SIZE:
            # A patch that does not repeat: turn back at its edges, before the next patch begins.
            u = where.u(1 - np.abs(np.asarray(u, float) * SIZE / PERIOD / (where.right - where.left) % 2 - 1))
            fixed = True
        tint = np.asarray(tint, float)
        if tint.shape != (3,) or count == 3:
            tint = tint if tint.shape == (count, 3) else tint.reshape(-1, 1)
        self.pieces.append(
            {
                "points": points,
                "faces": np.asarray(faces, int),
                "u": np.broadcast_to(u, (count,)).astype(float),
                "v": np.broadcast_to(v, (count,)).astype(float),
                "material": MATERIALS.index(material or STRIPS[strip].sheet),
                "smooth": zlib.crc32(smooth.encode()),
                "track": track,
                "strip": strip,
                "bend": np.zeros(3) if bend is None else np.asarray(bend[0], float),
                "amount": 0.0 if bend is None else bend[1],
                "tint": np.broadcast_to(tint, (count, 3)).copy(),
                "fixed": fixed,
            }
        )

    def grid(self, points, u, v, strip, flip=False, **options):
        """Adds a sheet of quads. `points` is (rows, columns, 3), seen from its front."""
        points = np.asarray(points, float)
        rows, columns = points.shape[:2]
        index = np.arange(rows * columns).reshape(rows, columns)
        quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
        u, v = np.asarray(u, float), np.asarray(v, float)
        u = np.broadcast_to(u[None, :] if u.ndim == 1 else u, (rows, columns)).ravel()
        v = np.broadcast_to(v[:, None] if v.ndim == 1 else v, (rows, columns)).ravel()
        self.add(points.reshape(-1, 3), quads[:, ::-1] if flip else quads, u, v, strip, **options)

    def merge(self, other, offset=(0, 0, 0)):
        for piece in other.pieces:
            self.pieces.append({**piece, "points": piece["points"] + np.asarray(offset)})
        return self


def along(points, distance):
    """Position and outward normal at `distance` metres up a profile."""
    steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
    marks = np.concatenate([[0], np.cumsum(steps)])

    def at(s):
        return np.stack([np.interp(s, marks, points[:, k]) for k in range(2)], -1)

    here = at(np.clip(distance, 0, marks[-1]))
    tangent = at(np.clip(distance + 0.12, 0, marks[-1])) - at(np.clip(distance - 0.12, 0, marks[-1]))
    tangent /= np.linalg.norm(tangent, axis=-1, keepdims=True)
    return here, np.stack([-tangent[..., 1], tangent[..., 0]], -1)


def length_of(points):
    return np.linalg.norm(np.diff(points, axis=0), axis=1).sum()


def wall_inset(z):
    """How far the outer face stands in from its foot: thick below, thin above."""
    z = np.asarray(z, float)
    return 0.078 * z - 0.10 * np.exp(-z / 0.10) - 0.025 * np.sin(np.pi * np.clip(z / WALL_TOP, 0, 1))


def wall_v(z):
    return STRIPS["wall"].v(np.asarray(z) / WALL_TOP)


def wall(length, level, top=WALL_TOP, bottom=0.0):
    """A straight length of plastered wall."""
    rows = np.array([z for z in DETAIL[level]["rows"] if bottom <= z <= top])
    x = np.linspace(0, length, max(1, round(DETAIL[level]["wall"] * length / 2)) + 1)
    part = Part()
    points = np.zeros((len(rows), len(x), 3))
    points[..., 0] = x
    points[..., 1] = wall_inset(rows)[:, None]
    points[..., 2] = FLOOR + rows[:, None]
    part.grid(points, x, wall_v(rows), "wall", smooth="wall", track="wall")
    part.spans = {"wall": length}
    return part


def wall_path(path, normals, level):
    """Wall that follows a bent line; `normals` point out of the wall."""
    rows = np.array(DETAIL[level]["rows"])
    path, normals = np.asarray(path, float), np.asarray(normals, float)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    points = np.zeros((len(rows), len(path), 3))
    points[..., :2] = path[None] - normals[None] * wall_inset(rows)[:, None, None]
    points[..., 2] = FLOOR + rows[:, None]
    part = Part()
    part.grid(points, walked, wall_v(rows), "wall", smooth="wall", track="wall")
    part.spans = {"wall": walked[-1]}
    return part


def street_corner(level):
    """One metre each way round an outer corner. The origin is where the ridges meet."""
    a = np.linspace(0, np.pi / 2, (5, 3, 2, 2)[level] + 1)
    r, c = 0.7, RIDGE_IN - 0.7
    path = np.stack([c + r * np.sin(a), -c - r * np.cos(a)], 1)
    normals = np.stack([np.sin(a), -np.cos(a)], 1)
    path = np.concatenate([[(1.0, -RIDGE_IN)], path, [(RIDGE_IN, -1.0)]])
    normals = np.concatenate([[(0, -1)], normals, [(1, 0)]])
    return wall_path(path, normals, level)


def court_corner(level):
    """Half a metre each way into an inner corner. The origin is the corner itself."""
    a = np.linspace(0, np.pi / 2, (3, 2, 1, 1)[level] + 1)
    r = 0.3
    path = np.stack([-r + r * np.sin(a), -r + r * np.cos(a)], 1)
    normals = -np.stack([np.sin(a), np.cos(a)], 1)
    path = np.concatenate([[(-0.5, 0)], path, [(0, -0.5)]])
    normals = np.concatenate([[(0, -1)], normals, [(-1, 0)]])
    return wall_path(path, normals, level)


ARCH = 0.42  # a doorway's top starts to round over this far below its highest point


def opening(half, height, level):
    """The outline of a doorway's top, from the left shoulder to the right one."""
    a = np.linspace(np.pi, 0, (9, 5, 3, 3)[level])
    x, z = np.cos(a), np.sin(a)
    return np.stack([half * np.sign(x) * np.abs(x) ** 0.80, height - ARCH + ARCH * z**0.80], 1)


def doorway(level, half=0.5, height=1.80, depth=0.34, hanging=None, frame=0.09):
    """Two metres of wall with a way through, and a burnished clay roll round it.

    `hanging` is "cloth" or "mat", which closes the opening, or None.
    """
    if level > 2:
        # Far away it is a dark mark on a plain wall.
        part = wall(2.0, level)
        foot, head = -0.14, 0.07  # clear of the straight wall
        corners = [
            (1 - half, foot, FLOOR),
            (1 + half, foot, FLOOR),
            (1 + half, head, FLOOR + height),
            (1 - half, head, FLOOR + height),
        ]
        return part.merge(slab(corners, "timber", 1.0, [0, 1], smooth="way", tint=0.45))
    part = Part()
    rows = [z for z in DETAIL[level]["rows"] if z < height - ARCH - 0.02]
    rows = np.array([*rows, height - ARCH])
    arch = opening(half, height, level)

    def face(x, z):
        return np.stack([x + 1.0, wall_inset(z), FLOOR + z], -1)

    for side in (-1, 1):
        x = np.array([-1.0, -half] if side < 0 else [half, 1.0])
        gx, gz = np.meshgrid(x, rows)
        part.grid(face(gx, gz), x + 1, wall_v(rows), "wall", smooth="wall", track="wall")
    # Over the opening, from the arch up to the wall's own rows.
    lower = np.concatenate([[(-1.0, height - ARCH)], arch, [(1.0, height - ARCH)]])
    points = np.stack([lower, np.stack([lower[:, 0], np.full(len(lower), WALL_TOP)], 1)])
    part.grid(
        face(points[..., 0], points[..., 1]),
        points[..., 0] + 1,
        wall_v(points[..., 1]),
        "wall",
        smooth="wall",
        track="wall",
    )
    # The thickness of the wall, seen through the doorway.
    line = np.concatenate([[(-half, 0)], arch, [(half, 0)]])
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    jamb = np.zeros((2, len(line), 3))
    for k, deep in enumerate((0.0, depth)):
        jamb[k] = np.stack([line[:, 0] + 1, wall_inset(line[:, 1]) + deep, FLOOR + line[:, 1]], -1)
    v = STRIPS["burnished"].v([0.45, 0.95])
    part.grid(jamb, walked, v, "burnished", smooth="jamb", flip=True, tint=0.92)
    if frame and level < 2:
        # A roll of clay, wider at its feet.
        away = np.gradient(line, axis=0)
        away = np.stack([-away[:, 1], away[:, 0]], 1) / np.linalg.norm(away, axis=1, keepdims=True)
        section = [
            (-0.015, 0.03),
            (-0.012, -0.045),
            (0.30 * frame, -0.085),
            (1.05 * frame, -0.070),
            (1.55 * frame, 0.02),
        ]
        if level:
            section = [section[0], (frame * 0.7, -0.09), section[-1]]
        elif frame < 0.1:
            section = [section[0], (0.0, -0.070), (0.85 * frame, -0.082), section[-1]]
        ring = np.zeros((len(section), len(line), 3))
        for k, (out, deep) in enumerate(section):
            spread = line + away * out * (1 + 0.15 * np.exp(-line[:, 1:] / 0.3))
            ring[k] = np.stack([spread[:, 0] + 1, wall_inset(line[:, 1]) + deep, FLOOR + spread[:, 1]], -1)
            ring[k, [0, -1], 2] = FLOOR - 0.02
        # Its feet are dusty, like everything else that meets the floor.
        t = np.linspace(0.42, 0.98, len(section))[:, None] * np.ones(len(line))
        t[:, [0, -1]] = 0.12
        part.grid(ring, walked, STRIPS["burnished"].v(t), "burnished", smooth="frame")
    if hanging:
        strip = STRIPS[hanging]
        columns = np.linspace(-1, 1, (7, 5, 3, 2)[level])
        tall = np.array([0.03, 0.9, height + 0.02] if level < 2 else [0.03, height + 0.02])
        gx, gz = np.meshgrid(columns, tall)
        points = np.stack(
            [gx * (half + 0.09) + 1, 0.20 + 0.035 * np.cos(gx * 8.5) * (1.3 - gz / height), FLOOR + gz], -1
        )
        fold = 1 - 0.16 * (np.cos(columns * 8.5) > 0)
        part.grid(
            points,
            strip.u(gz / 2.05),
            strip.v(1 - np.abs(gx) * 0.98),
            hanging,
            smooth=hanging,
            fixed=True,
            tint=np.tile(fold, len(tall)),
        )
    part.spans = {"wall": 2.0}
    return part


def door_leaf(level, half=0.55, height=1.86):
    """The carved door. It hangs from its left edge, which is the origin."""
    part = Part()
    strip = STRIPS["door"]
    line = np.concatenate([[(-half, 0)], opening(half, height, level), [(half, 0)]]) * (1, 0.99)
    foot = np.stack([line[:, 0], np.full(len(line), 0.02)], 1)
    for side, flip in ((-0.03, False), (0.03, True)):
        outline = np.stack([foot[1:-1], line[1:-1]])
        points = np.stack([outline[..., 0] + half, np.full(outline.shape[:2], side), outline[..., 1]], -1)
        u, v = strip.u(outline[..., 1] / 1.953), strip.v(0.5 - outline[..., 0] / (2.04 * half))
        part.grid(points, u, v, "door", smooth=f"door{side}", fixed=True, flip=flip)
    edge = np.stack([np.stack([line[:, 0] + half, np.full(len(line), y), line[:, 1]], -1) for y in (-0.03, 0.03)])
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    part.grid(edge, walked, STRIPS["timber"].v([0.2, 0.32]), "timber", smooth="door_edge")
    return part


def tiers(profile, count):
    """Where each course of thatch starts up the slope; lower ones are shorter."""
    share = np.linspace(0.86, 1.10, count) if count > 1 else np.ones(1)
    marks = np.concatenate([[0], np.cumsum(share)]) / share.sum()
    return marks * length_of(profile)


# Which depth of thatch each course wears: old at the eave, new near the ridge.
WEATHER = ("thatch_b", "thatch_a", "thatch_b", "thatch_a", "thatch_a")


def slope_rows(profile, eave, tier, marks, level):
    """The two sheets of one course as (distance in, height) rows: its lip and its top."""
    last = tier == len(marks) - 2
    lift = 0.125 if tier else 0.10
    start, normal = along(profile, marks[tier])
    end, end_normal = along(profile, marks[tier + 1] + (0.0 if last else 0.05))
    outer = start + normal * lift
    under = np.array(eave) if tier == 0 else start - normal * 0.02 + (np.array([0.03, 0.02]))
    top = end + end_normal * (0.01 if not last else 0.0)
    return np.array([under, outer]), np.array([outer, top]), marks[tier + 1] - marks[tier]


def thatch(length, level, profile, eave, count, columns, seed=0, rafters=True, soft=True):
    """A straight length of roof from the eave to the ridge."""
    part = Part()
    marks = tiers(profile, count)
    x = np.linspace(0, length, max(1, round(columns * length / 2)) + 1)
    up = (0.0, -0.75, 0.75)
    for tier in range(count):
        lip, top, tall = slope_rows(profile, eave, tier, marks, level)
        strip = STRIPS[WEATHER[tier] if count > 1 else "thatch_a"]
        for rows, name in ((lip, "cut"), (top, strip)):
            points = np.zeros((2, len(x), 3))
            points[..., 0] = x
            points[..., 1:] = rows[:, None]
            if name == "cut":
                if tier == 0 or level < 3:
                    size = np.linalg.norm(rows[1] - rows[0]) / STRIPS["cut"].metres
                    v = STRIPS["cut"].v([0.02, min(0.98, size)])
                    part.grid(points, x, v, "cut", smooth=f"lip{tier}", track=f"lip{tier}", bend=(up, 0.78), tint=0.97)
            else:
                v = strip.v([0.0, min(1.0, tall / 1.0)])
                part.grid(points, x, v, "thatch_a", smooth=f"top{tier}", track=f"top{tier}")
        part.spans[f"lip{tier}"] = part.spans[f"top{tier}"] = length
    if level < 3 and soft:
        soffit(part, x, eave, level)
    if level < 2:
        fringe(part, np.linspace(0, length, max(1, round(length / (level + 1))) + 1), eave, level)
    if rafters and level == 0:
        for k in range(round(length)):
            part.merge(rafter(eave, seed + k), (k + 0.5, 0, 0))
    return part


def soffit(part, x, eave, level):
    """The underside, from the eave's lip to the top of the wall."""
    points = np.zeros((2, len(x), 3))
    points[..., 0] = x
    points[0, :, 1:], points[1, :, 1:] = eave, (0.26, FLOOR + WALL_TOP + 0.02)
    v = STRIPS["thatch_b"].v([0.05, 0.95])
    part.grid(
        points,
        x,
        v,
        "thatch_b",
        smooth="soffit",
        track="soffit",
        flip=True,
        bend=((0, -0.94, 0.28), 0.90),
        tint=0.85,
    )
    part.spans["soffit"] = x[-1]


def fringe(part, x, eave, level):
    """Leaf tips hanging from the lower lip, cut out by alpha: two thin layers."""
    d, z = eave
    for back, drop, shift in ((0.0, 0.23, 0.0), (0.07, 0.20, 1.7))[: 2 - level if eave is STREET_EAVE else 1]:
        points = np.zeros((2, len(x), 3))
        points[..., 0] = x
        points[0, :, 1:], points[1, :, 1:] = (d + back - 0.05, z + 0.055 - drop), (d + back - 0.012, z + 0.055)
        v = STRIPS["fringe"].v([0.0, 1.0])
        part.grid(
            points,
            x + shift,
            v,
            "fringe",
            smooth="fringe",
            track="fringe",
            bend=((0, -0.75, 0.66), 0.75),
            tint=0.95 - back,
        )
    part.spans["fringe"] = x[-1]


def rafter(eave, seed):
    """A pole under the thatch; its end pokes out below the eave."""
    rng = np.random.default_rng(2000 + seed)
    r, sway = 0.034, rng.normal(0, 0.03)
    a = np.array([sway, eave[0] - 0.07 + rng.uniform(-0.03, 0.03), eave[1] - 0.005])
    b = np.array([0.0, 0.10, FLOOR + WALL_TOP - 0.03])
    ring = np.array([(-r, 0, 0.012), (0, 0, -r * 1.15), (r, 0, 0.012)])
    part = Part()
    points = np.stack([a + ring, b + ring])
    offset = rng.uniform(0, PERIOD)
    part.grid(
        np.swapaxes(points, 0, 1),
        np.array([0, 1.3]) + offset,
        STRIPS["timber"].v([0.0, 0.18, 0.36]),
        "timber",
        smooth="rafter",
        bend=((0, -0.95, 0.22), 0.75),
    )
    part.add(
        a + ring, [(0, 1, 2)], offset, STRIPS["timber"].v([0.1, 0.14, 0.12]), "timber", smooth="rafter_end", tint=1.0
    )
    return part


def round_corner(r, a):
    """Plan position at radius `r` and angle `a`: squarer the further out it is."""
    m = 2.0 + 0.9 * np.clip(r / 3.2, 0, 1)
    k = (np.abs(np.sin(a)) ** m + np.abs(np.cos(a)) ** m) ** (-1 / m)
    return r * k * np.sin(a), -r * k * np.cos(a)


def thatch_corner(level, seed=0, profile=STREET_ROOF, soft=True):
    """A rounded hip. The origin is where the ridges meet."""
    part = Part()
    count = DETAIL[level]["street"]
    ridge_in = profile[-1][0]
    marks = tiers(profile, count)
    most = (8, 5, 3, 3)[level]

    def sheet(rows, a):
        points = np.zeros((len(rows), len(a), 3))
        for k, (inwards, z) in enumerate(rows):
            points[k, :, 0], points[k, :, 1] = round_corner(max(ridge_in - inwards, 0.0), a)
            points[k, :, 2] = z
        return points

    for tier in range(count):
        lip, top, tall = slope_rows(profile, STREET_EAVE, tier, marks, level)
        radius = ridge_in - lip[1, 0]
        columns = max(2, round(most * min(1, radius / 3.0 + 0.12)))
        a = np.linspace(0, np.pi / 2, columns + 1)
        span = (ridge_in - top.mean(0)[0]) * np.pi / 2 * 1.05
        strip = STRIPS[WEATHER[tier] if count > 1 else "thatch_a"]
        if tier == 0 or level < 3:
            size = np.linalg.norm(lip[1] - lip[0]) / STRIPS["cut"].metres
            part.grid(
                sheet(lip, a),
                a / a[-1] * span,
                STRIPS["cut"].v([0.02, min(0.98, size)]),
                "cut",
                smooth=f"lip{tier}",
                track=f"lip{tier}",
                bend=((0.53, -0.53, 0.75), 0.78),
                tint=0.97,
            )
        v = strip.v([0.0, min(1.0, tall)])
        part.grid(sheet(top, a), a / a[-1] * span, v, "thatch_a", smooth=f"top{tier}", track=f"top{tier}")
        part.spans[f"lip{tier}"] = part.spans[f"top{tier}"] = span
    a = np.linspace(0, np.pi / 2, (6, 4, 3, 3)[level] + 1)
    span = (ridge_in + 0.5) * np.pi / 2
    if level < 3 and soft:
        under = sheet([STREET_EAVE, (0.26, FLOOR + WALL_TOP + 0.02)], a)
        part.grid(
            under,
            a / a[-1] * span,
            STRIPS["thatch_b"].v([0.05, 0.95]),
            "thatch_b",
            smooth="soffit",
            track="soffit",
            flip=True,
            bend=((0.67, -0.67, 0.28), 0.90),
            tint=0.85,
        )
        part.spans["soffit"] = span
    if level < 2:
        d, z = STREET_EAVE
        for back, drop, shift in ((0.0, 0.23, 0.0), (0.07, 0.20, 1.7))[: 2 - level]:
            points = sheet([(d + back - 0.05, z + 0.055 - drop), (d + back - 0.012, z + 0.055)], a)
            part.grid(
                points,
                a / a[-1] * span + shift,
                STRIPS["fringe"].v([0.0, 1.0]),
                "fringe",
                smooth="fringe",
                track="fringe",
                bend=((0.53, -0.53, 0.66), 0.75),
                tint=0.95 - back,
            )
        part.spans["fringe"] = span
    return part


def stick(a, b, thick, seed=0, sides=3, tip=0.5, strip="timber"):
    """A straight pole from `a` to `b` with no end caps."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    axis = (b - a) / np.linalg.norm(b - a)
    side = np.cross(axis, (0.31, 0.95, 0.05) if abs(axis[1]) < 0.8 else (1, 0, 0.1))
    side /= np.linalg.norm(side)
    other = np.cross(axis, side)
    turn = np.linspace(0, 2 * np.pi, sides + 1) + seed
    ring = np.cos(turn)[:, None] * side + np.sin(turn)[:, None] * other
    points = np.stack([a + ring * thick, b + ring * thick * tip], 1)
    part = Part()
    offset = (seed * 0.731) % PERIOD
    part.grid(
        points,
        np.array([0, np.linalg.norm(b - a)]) + offset,
        STRIPS[strip].v(np.linspace(0, 0.9, sides + 1)),
        strip,
        smooth="stick",
        flip=True,
    )
    return part


def ridge(length, level, seed=0, crest=(RIDGE_IN, STREET_ROOF[-1][1])):
    """Mats folded over the top, a pole laid along them, and crossed pins that hold it.

    `crest` is how far in from the wall the ridge runs, and how high.
    """
    part = Part()
    middle_in, top = crest
    if level < 2:
        rows = np.array([(-0.36, -0.30), (-0.20, -0.02), (0.0, 0.09), (0.20, -0.02), (0.36, -0.30)])
    else:
        rows = np.array([(-0.36, -0.30), (0.0, 0.09), (0.36, -0.30)])
    reach = np.array([0.02, 0.24, 0.44, 0.24, 0.02])[:: 1 if level < 2 else 2]
    x = np.linspace(0, length, max(1, round((2, 2, 1, 1)[level] * length / 2)) + 1)
    points = np.zeros((len(rows), len(x), 3))
    points[..., 0] = x
    points[..., 1] = rows[:, :1] + middle_in
    points[..., 2] = rows[:, 1:] + top
    part.grid(points, x, STRIPS["thatch_a"].v(reach), "thatch_a", smooth="ridge", track="ridge")
    part.spans["ridge"] = length
    if level < 2:
        part.merge(stick((0, middle_in, top + 0.12), (length, middle_in, top + 0.12), 0.05, seed, tip=1.0))
    if level == 0:
        rng = np.random.default_rng(4000 + seed)
        middle = length / 2 + rng.normal(0, 0.28)
        for way in (-1, 1):
            tall, lean = rng.uniform(0.15, 0.27), rng.normal(0, 0.05)
            low = (middle + 0.05 * way, middle_in + 0.34 * way, top - 0.20)
            high = (middle + 0.05 * way + lean, middle_in - 0.62 * tall * way, top + 0.12 + tall)
            part.merge(stick(low, high, 0.045, seed * 2 + way, tip=0.7))
    return part


def ridge_end(level, top=STREET_ROOF[-1][1]):
    """A bound knot of leaf over the place where ridges meet."""
    part = Part()
    sides = (7, 5, 4, 3)[level]
    a = np.linspace(0, 2 * np.pi, sides + 1)
    rows = [(0.44, -0.40), (0.30, 0.02), (0.13, 0.20), (0.0, 0.26)] if level < 2 else [(0.42, -0.36), (0.0, 0.22)]
    points = np.stack([np.stack([r * np.cos(a), r * np.sin(a), np.full(len(a), top + z)], 1) for r, z in rows])
    part.grid(points, a * 0.35, STRIPS["thatch_a"].v(np.linspace(0.0, 0.7, len(rows))), "thatch_a", smooth="knot")
    if level == 0:
        band = np.stack(
            [
                np.stack([r * np.cos(a), r * np.sin(a), np.full(len(a), top + z)], 1)
                for r, z in ((0.27, 0.05), (0.21, 0.13))
            ]
        )
        part.grid(band * (1.06, 1.06, 1), a * 0.27, STRIPS["rope"].v([0, 1]), "rope", smooth="knot_rope")
    return part


def platform(length, level, reach=1.12, depth=0.0):
    """The raised veranda floor and its rounded edge, down to `depth`."""
    x = np.linspace(0, length, max(1, round((2, 1, 1, 1)[level] * length / 2)) + 1)
    part = Part()
    platform_rows(
        part,
        lambda rows: np.stack([np.stack([x, np.full(len(x), d), np.full(len(x), z)], 1) for d, z in rows]),
        x,
        reach,
        depth,
        level,
    )
    part.spans = {"floor": length, "edge": length}
    return part


def platform_rows(part, sheet, u, reach, depth, level):
    if level > 2:
        rows = [(-reach - 0.2, depth - 0.02), (0.1, FLOOR)]
        part.grid(sheet(rows), u, STRIPS["ground"].v([0.0, 1.0]), "ground", smooth="floor", track="floor")
        return
    top = [(-reach, FLOOR - 0.008), (0.12, FLOOR)]
    part.grid(sheet(top), u, STRIPS["ground"].v([0.0, 1.0]), "ground", smooth="floor", track="floor")
    edge = [(-reach - 0.17, depth - 0.03), (-reach - 0.11, FLOOR - 0.06), (-reach, FLOOR - 0.008)]
    if level > 1:
        edge = [edge[0], edge[2]]
    # Half of the edge is dust: feet and the broom go over it all day.
    v = STRIPS["burnished"].v(np.linspace(0.02, 0.50, len(edge)))
    part.grid(sheet(edge), u, v, "burnished", smooth="edge", track="edge")


def platform_corner(level):
    a = np.linspace(0, np.pi / 2, (6, 4, 3, 2)[level] + 1)
    part = Part()

    def sheet(rows):
        points = np.zeros((len(rows), len(a), 3))
        for k, (inwards, z) in enumerate(rows):
            points[k, :, 0], points[k, :, 1] = round_corner(RIDGE_IN - inwards, a)
            points[k, :, 2] = z
        return points

    span = (RIDGE_IN + 0.6) * np.pi / 2
    platform_rows(part, sheet, a / a[-1] * span, 1.12, 0.0, level)
    part.spans = {"floor": span, "edge": span}
    return part


def post(level, seed=0, height=2.03, foot=0.0):
    """A mangrove pole in a clay collar. The origin is its foot, on the floor."""
    rng = np.random.default_rng(5000 + seed)
    sides, spans = (5, 4, 3, 3)[level], (2, 1, 1, 1)[level]
    z = np.linspace(foot - 0.02, height, spans + 1)
    sway = np.concatenate([[(0, 0)], np.cumsum(rng.normal(0, 0.022, (spans, 2)), 0)])
    sway -= np.linspace(0, 1, spans + 1)[:, None] * sway[-1]
    turn = np.linspace(0, 2 * np.pi, sides + 1) + rng.uniform(0, 2)
    radius = np.linspace(0.082, 0.062, spans + 1) * rng.uniform(0.9, 1.12)
    points = np.zeros((sides + 1, spans + 1, 3))
    points[..., 0] = np.cos(turn)[:, None] * radius + sway[:, 0]
    points[..., 1] = np.sin(turn)[:, None] * radius + sway[:, 1]
    points[..., 2] = FLOOR + z
    part = Part()
    part.grid(
        points,
        z + rng.uniform(0, PERIOD),
        STRIPS["timber"].v(np.linspace(0, 1, sides + 1)),
        "timber",
        smooth=f"post{seed}",
        flip=True,
    )
    if level == 0:
        r = np.array([0.140, 0.088])
        ring = np.stack(
            [
                np.stack([np.cos(turn) * k, np.sin(turn) * k, np.full(len(turn), z)], 1)
                for k, z in zip(r, (FLOOR - 0.02, FLOOR + 0.09))
            ]
        )
        part.grid(ring, turn * 0.15, STRIPS["burnished"].v([0.02, 0.35]), "burnished", smooth=f"collar{seed}")
    return part


def plate(length, level, eave):
    """The long pole the posts carry and the rafters rest on."""
    part = Part()
    z = np.interp(POST_IN, [eave[0], 0.16], [eave[1], FLOOR + WALL_TOP]) if eave is STREET_EAVE else eave[1] + 0.02
    inwards = POST_IN if eave is STREET_EAVE else eave[0] + 0.06
    r = 0.062
    rows = [(inwards - r, z + 0.02), (inwards - 0.3 * r, z - r), (inwards + r, z - 0.3 * r), (inwards + r, z + 0.05)]
    if level:
        rows = [rows[0], rows[2]]
    points = np.array([[(x, *row) for x in (0, length)] for row in rows])
    v = STRIPS["timber"].v(np.linspace(0, 0.6, len(rows)))
    part.grid(points, np.array([0, length]), v, "timber", smooth="plate", flip=True, bend=((0, -0.95, 0.22), 0.80))
    return part


def bench(length, level):
    """A clay seat grown out of the wall. Its ends round over and die into it."""
    part = Part()
    ends = [(0.0, 0.02, 0.07, 0.14, 0.24), (0.0, 0.06, 0.22), (0.0, 0.16), (0.0, 0.16)][level]
    x = np.array([*ends, *(length - e for e in ends[::-1])])
    if level == 0:
        x = np.insert(x, len(ends), length / 2)
    full = np.sqrt(1 - np.clip(1 - np.minimum(x, length - x) / ends[-1], 0, 1) ** 2)
    rows = [(-0.45, 0.0), (-0.475, 0.16), (-0.45, 0.32), (-0.39, 0.40), (-0.28, 0.425), (0.06, 0.42)]
    if level:
        rows = [rows[0], rows[2], rows[4], rows[5]] if level < 2 else [rows[0], rows[3], rows[5]]
    walked = np.concatenate([[0], np.cumsum([math.dist(a, b) for a, b in zip(rows, rows[1:])])])
    points = np.stack([np.stack([x, 0.06 + (d - 0.06) * full, FLOOR - 0.01 + z * full**0.45], 1) for d, z in rows])
    v = STRIPS["burnished"].v(0.02 + 0.96 * walked / walked[-1])
    part.grid(points, x, v, "burnished", smooth=f"bench{length}")
    return part


# Things people leave about. They use the same two materials.


def lathe(part, profile, sides, strip, v, **options):
    """A turned shape from (radius, height) rows, foot first."""
    a = np.linspace(0, 2 * np.pi, sides + 1)
    points = np.stack([np.stack([r * np.cos(a), r * np.sin(a), np.full(len(a), z)], 1) for r, z in profile])
    widest = max(r for r, _ in profile)
    part.grid(points, a * widest, STRIPS[strip].v(v), strip, **options)


def jar(level, height=0.52, tint=0.85):
    """A coiled water jar, dark with use, and the water in it."""
    part = Part()
    profile = np.array([(0.20, 0.0), (0.40, 0.17), (0.49, 0.42), (0.42, 0.68), (0.24, 0.85), (0.22, 0.92), (0.30, 1.0)])
    if level:
        profile = profile[[0, 2, 3, 4, 6]]
    v = np.linspace(0.10, 0.95, len(profile))
    lathe(part, profile * height, (12, 7)[min(level, 1)], "burnished", v, smooth=f"jar{height}", tint=tint)
    mouth = np.array([(0.30, 1.0), (0.21, 0.90), (0.0, 0.84)]) * height
    lathe(part, mouth, (12, 7)[min(level, 1)], "burnished", [0.9, 0.8, 0.7], smooth=f"mouth{height}", tint=0.45)
    return part


def bowl(level, inside, tint):
    """A small bowl of paint: `inside` is the strip the paint is taken from."""
    part = Part()
    sides = (9, 6)[min(level, 1)]
    lathe(
        part,
        [(0.045, 0.0), (0.085, 0.035), (0.095, 0.065)],
        sides,
        "burnished",
        [0.3, 0.6, 0.9],
        smooth="bowl",
        tint=0.7,
    )
    a = np.linspace(0, 2 * np.pi, sides + 1)
    rim, middle = (
        np.stack([r * np.cos(a), r * np.sin(a), np.full(len(a), z)], 1) for r, z in ((0.095, 0.065), (0.0, 0.048))
    )
    where = STRIPS[inside]
    part.grid(
        np.stack([rim, middle]),
        where.u(0.55 + 0.02 * np.cos(a)),
        where.v(0.27),
        inside,
        smooth="paint",
        fixed=True,
        tint=tint,
    )
    return part


def broom(level):
    """Palm ribs bound in a bunch. It leans on the wall behind it."""
    part = Part()
    sides = (7, 5)[min(level, 1)]
    lathe(
        part,
        [(0.13, 0.0), (0.075, 0.34), (0.030, 0.62), (0.024, 1.02), (0.0, 1.03)],
        sides,
        "thatch_b",
        [0, 0.34, 0.6, 0.98, 1],
        smooth="broom",
        tint=0.8,
    )
    lathe(part, [(0.040, 0.56), (0.040, 0.64)], sides, "rope", [0, 1], smooth="binding", tint=0.7)
    for piece in part.pieces:
        x, y, z = piece["points"].T
        piece["points"] = np.stack([x, y * 0.62 + z * 0.24, z], 1)
    return part


def firewood(level, seed=0):
    """Split mangrove, stacked against a wall. Its ends face along the wall."""
    part = Part()
    rng = np.random.default_rng(6000 + seed)
    for row, count in enumerate((5, 4, 2)):
        for k in range(count):
            r = rng.uniform(0.045, 0.065)
            y = -0.10 - 0.115 * (k + 0.5 * row) + rng.normal(0, 0.008)
            z = 0.06 + row * 0.098
            a, b = (
                (rng.normal(0, 0.03), y, z),
                (0.72 + rng.normal(0, 0.05), y + rng.normal(0, 0.02), z + rng.normal(0, 0.006)),
            )
            sides, turn = (5, 4)[min(level, 1)], rng.uniform(0, 2)
            part.merge(stick(a, b, r, turn, sides, tip=1.0))
            ring = turn + np.linspace(0, 2 * np.pi, sides, endpoint=False)
            for end, way in ((a, -1), (b, 1)):
                cap = np.array(end) + np.stack([0 * ring, np.cos(ring) * r, np.sin(ring) * r], 1)
                fan = [(0, i, i + 1)[::way] for i in range(1, sides - 1)]
                v = STRIPS["timber"].v(0.5 + 0.12 * np.cos(ring))
                part.add(cap, fan, 0.3 + 0.03 * np.sin(ring), v, "timber", smooth="log_end", bend=((way, 0, 0.6), 0.5))
    return part


def hearth(level):
    """Three clay stones that hold a pot over the fire, and its ash."""
    part = Part()
    if level == 0:
        for k in range(3):
            a = k * 2 * np.pi / 3 + 0.4
            stone = Part()
            lathe(
                stone,
                [(0.105, 0.0), (0.095, 0.12), (0.055, 0.19), (0.0, 0.20)],
                7,
                "burnished",
                [0.2, 0.5, 0.8, 0.9],
                smooth=f"stone{k}",
                tint=0.42,
            )
            part.merge(stone, (0.21 * math.cos(a), 0.21 * math.sin(a), 0))
        lathe(
            part,
            [(0.42, 0.004), (0.24, 0.022), (0.0, 0.03)],
            9,
            "ground",
            [0.1, 0.3, 0.5],
            smooth="ash",
            tint=[[0.80]] * 10 + [[0.38]] * 10 + [[0.25]] * 10,
        )
    return part


def floor_mat(level, length=1.75):
    """A sleeping mat left out. One corner has curled."""
    part = Part()
    x, y = np.linspace(0, length, (5, 2)[min(level, 1)]), np.array([-0.46, 0.0, 0.46])
    gx, gy = np.meshgrid(x, y)
    curl = 0.10 * smoothstep(length - 0.35, length, gx) * smoothstep(-0.1, 0.46, gy)
    strip = STRIPS["mat"]
    points = np.stack([gx - 0.4 * curl, gy, 0.018 + curl], -1)
    part.grid(points, strip.u(gx / 2.05), strip.v(1 - np.abs(gy) / 0.46 * 0.98), "mat", smooth="floor_mat", fixed=True)
    return part


def sill(level, half=0.5):
    """The threshold: a worn timber set across the doorway."""
    part = Part()
    rows = [(-0.10, -0.02), (-0.08, 0.075), (0.02, 0.088), (0.16, 0.07), (0.18, -0.02)]
    if level:
        rows = [rows[0], rows[1], rows[3], rows[4]]
    points = np.array([[(x + 1, d, FLOOR + z) for x in (-half - 0.02, half + 0.02)] for d, z in rows])
    part.grid(
        points, np.array([0, 2 * half]), STRIPS["timber"].v(np.linspace(0.1, 0.75, len(rows))), "timber", smooth="sill"
    )
    return part


def step(level, width=1.3):
    """A clay step from the street up to the veranda."""
    part = Part()
    x = np.array([-0.5, -0.43, 0.43, 0.5]) * width
    full = np.array([0, 1, 1, 0])
    rows = [(-0.30, -0.02), (-0.27, 0.085), (0.0, 0.095)]
    points = np.stack([np.stack([x, np.where(full, d, d * 0.8), -0.02 + (z + 0.02) * full], 1) for d, z in rows])
    part.grid(points, x, STRIPS["burnished"].v([0.02, 0.30, 0.90]), "burnished", smooth="step")
    return part


# --- Open halls ----------------------------------------------------------

# A hall has no ceiling, so its roof needs an inside. (distance in, height).
HALL_ROOF = np.array(
    [(-1.25, 2.38), (-1.05, 2.72), (-0.62, 3.30), (0.10, 4.16), (0.90, 5.10), (1.70, 5.98), (2.50, 6.80)]
)
HALL_UNDER = np.array([(-1.05, 2.15), (0.10, 3.75), (1.10, 4.98), (2.50, 6.50)])


def mats(level, sheet, columns, bend, tint, under=HALL_UNDER):
    """The inside of a roof: a lap of leaf mats for each stretch of its underside."""
    part = Part()
    rows = under if level < 2 else under[[0, -2, -1]] if level < 3 else under[[0, -1]]
    for k, (low, high) in enumerate(zip(rows, rows[1:])):
        strip = "thatch_b" if k % 2 == 0 else "thatch_a"
        points = sheet([low, high])
        # What light there is comes off the red floor.
        shade = np.repeat([tint - 0.10 * k, tint - 0.10 * (k + 1)], len(columns))[:, None] * (1.0, 0.90, 0.74)
        v = STRIPS[strip].v([0.05, 0.95])
        part.grid(points, columns, v, strip, smooth=f"mats{k}", track="mats", flip=True, bend=(bend, 0.75), tint=shade)
    part.spans["mats"] = columns[-1]
    return part


def ceiling(length, level, tint=0.72, under=HALL_UNDER):
    """The underside of a straight length of hall roof, from the eave to the ridge."""
    x = np.linspace(0, length, max(1, round((2, 1, 1, 1)[level] * length / 2)) + 1)
    return mats(
        level, lambda rows: np.array([[(q, *row) for q in x] for row in rows]), x, (0, -0.80, 0.35), tint, under
    )


def ceiling_corner(level, tint=0.72):
    """The underside of a rounded hall corner. The origin is where the ridges meet."""
    a = np.linspace(0, np.pi / 2, (5, 4, 3, 2)[level] + 1)
    middle = HALL_ROOF[-1][0]

    def sheet(rows):
        return np.array([np.stack([*round_corner(middle - d, a), np.full(len(a), z)], 1) for d, z in rows])

    return mats(level, sheet, a / a[-1] * middle * np.pi / 2, (0.57, -0.57, 0.35), tint)


def verge(level, profile=HALL_ROOF, eave=STREET_EAVE, under=HALL_UNDER, count=None):
    """The cut end of a roof at an open gable, seen from its left end, and the pole that edges it."""
    part = Part()
    count = count or DETAIL[level]["street"]
    marks = tiers(profile, count)
    outer = []
    for tier in range(count):
        lip, top, _ = slope_rows(profile, eave, tier, marks, level)
        outer += [lip[1], top[1]] if level < 3 else [lip[1]]
    outer = np.array([*outer, (under[-1][0] + 0.04, profile[-1][1])])
    # The nearest place on the underside, so the end is as thick as the roof.
    share = np.linspace(0, 1, 60)[:, None, None]
    line = (under[:-1] * (1 - share) + under[1:] * share).reshape(-1, 2)
    inner = line[np.argmin(np.linalg.norm(outer[:, None] - line[None], axis=2), axis=1)]
    inner[0], inner[-1] = under[0], under[-1]
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(inner, axis=0), axis=1))])
    points = np.array([[(0, *q) for q in side] for side in (outer, inner)])
    part.grid(points, walked, STRIPS["cut"].v([0.95, 0.05]), "cut", smooth="verge", bend=((-0.9, 0, 0.5), 0.4))
    if level < 3:
        for k, (a, b) in enumerate(zip(under, under[1:])):
            part.merge(stick((0.02, *a), (0.02, *b), 0.055, 3 * k, sides=5 - level, tip=1.0))
    return part


def sweep(path, inwards, rows, strip, v, level_z=None, **options):
    """Clay that follows a line: `rows` are (distance in from the line, height) from its outer foot.

    `level_z` is an optional function of (walked, row) that lowers or raises each point.
    """
    path, inwards = np.asarray(path, float), np.asarray(inwards, float)
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    points = np.zeros((len(rows), len(path), 3))
    for k, (d, z) in enumerate(rows):
        points[k, :, :2] = path + inwards * np.broadcast_to(d, len(path))[:, None]
        points[k, :, 2] = z + (level_z(walked, k) if level_z else 0)
    part = Part()
    part.grid(points, walked, STRIPS[strip].v(v), strip, **options)
    part.spans = {options["track"]: walked[-1]} if options.get("track") else {}
    return part


def rounded(a, b, r, steps=4):
    """A closed rectangle, half sizes `a` and `b`, with round corners: points and inward directions."""
    points, ways = [], []
    for k, (x, y) in enumerate(((1, -1), (1, 1), (-1, 1), (-1, -1))):
        for t in np.linspace(0, np.pi / 2, steps):
            way = np.array([np.cos(t + (k - 1) * np.pi / 2), np.sin(t + (k - 1) * np.pi / 2)])
            points.append(np.array([x * (a - r), y * (b - r)]) + r * way)
            ways.append(-way)
    return np.array([*points, points[0]]), np.array([*ways, ways[0]])


def turned(rows, sides, strip, turn=0.0, along_u=True, start=0.0, scale=1.0, stretch=(0.0, 1.0), **options):
    """A post or block from (height, radius) rows. Its grain runs up it, unless `along_u` is off."""
    rows = np.asarray(rows, float)
    a = np.linspace(0, 2 * np.pi, sides + 1)
    points = np.stack([np.stack([r * np.cos(a + turn), r * np.sin(a + turn), np.full(len(a), z)], 1) for z, r in rows])
    walked = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(rows, axis=0), axis=1))])
    part = Part()
    if along_u:
        u = np.repeat(start + rows[:, :1] / scale, sides + 1, axis=1)
        v = np.repeat(STRIPS[strip].v(np.linspace(*stretch, sides + 1))[None], len(rows), axis=0)
    else:
        u, v = (
            start + a * rows[:, 1].max(),
            STRIPS[strip].v(stretch[0] + (stretch[1] - stretch[0]) * walked / walked[-1]),
        )
    part.grid(points, u, v, strip, **options)
    return part


OILED = np.array([1.0, 0.80, 0.66])  # hull wood, rubbed with palm oil and hands
REGISTER = PERIOD / 9  # metres of the carved strip that one mark takes


def carved_post(level, seed, mark, height, radius=0.125, marks=1, foot=0.80):
    """A family's post: worn plain at the foot, its mark at a boy's eye height, plain above.

    `mark` counts from 0 in the order craft.py gives. No two are turned alike.
    The carved part uses the sheet's round and height together, so marks keep their shape.
    """
    rng = np.random.default_rng(5200 + seed)
    sides = (8, 6, 4, 3)[level] if marks == 1 else (10, 7, 5, 3)[level]
    size = 2 * np.pi * radius * 1.10 / STRIPS["carved"].metres
    tall = marks * REGISTER * size
    top = foot + tall
    part = Part()
    lean = rng.normal(0, 0.006, 2)
    turn = rng.uniform(0, 6)
    grain = rng.uniform(0, PERIOD)
    r = radius
    if level > 2:
        rows = [(-0.02, r), (height, r)]
        part.merge(turned(rows, sides, "hull", turn, start=grain, smooth=f"carved{seed}", tint=OILED))
    else:
        # Each carver had their own idea of a good foot and a good neck.
        kind = seed % 3
        low = [(-0.02, 1.30), (0.16, 1.22), (0.24, 0.92), (foot - 0.14, 1.02), (foot - 0.07, 0.74), (foot, 1.10)]
        if kind == 1:
            low = [(-0.02, 1.12), (0.34, 1.05), (0.44, 1.26), (0.54, 1.02), (foot - 0.06, 0.80), (foot, 1.10)]
        if kind == 2:
            low = [(-0.02, 1.42), (0.10, 1.38), (foot - 0.22, 0.94), (foot - 0.10, 0.80), (foot, 1.10)]
        rest = height - top
        high = [(top, 1.10), (top + 0.06, 0.76), (top + 0.14, 1.04), (top + 0.55 * rest, 0.90)]
        high += [(height - 0.26, 0.82), (height - 0.12, 1.15), (height, 1.32)]
        if marks > 1:
            high = [(top, 1.10), (top + 0.05, 0.76), (top + 0.12, 1.02), (height, 0.92)]
        if level:
            low, high = [low[0], low[-2], low[-1]], [high[0], high[1], high[-1]]
        if level > 1:
            low, high = [low[0], low[-1]], [high[0], high[-1]]
        for k, rows in enumerate((low, high)):
            rows = [(z, q * r) for z, q in rows]
            worn = OILED * (1.0 if k == 0 else 0.86)
            part.merge(
                turned(rows, sides, "hull", turn, start=grain, stretch=(0, 0.9), smooth=f"carved{seed}{k}", tint=worn)
            )
        rows = []
        for k in range(marks):
            a, b = foot + k * REGISTER * size, foot + (k + 1) * REGISTER * size
            # Wood is cut away between marks, so the post reads as carved in outline.
            rows += [(a, 1.10), (a + 0.05 * size, 1.0), (b - 0.05 * size, 1.0)] if level == 0 else [(a, 1.05)]
        rows.append((top, 1.10 if level == 0 else 1.05))
        body = turned(
            [(z - foot, q * r) for z, q in rows],
            sides,
            "carved",
            turn,
            start=mark * REGISTER,
            scale=size,
            smooth=f"marks{seed}",
        )
        for piece in body.pieces:
            piece["fixed"] = True
            piece["u"] = piece["u"] / PERIOD
        part.merge(body, (0, 0, foot))
    for piece in part.pieces:
        z = piece["points"][:, 2:]
        piece["points"] = piece["points"] + np.concatenate([lean[None] * z, 0 * z], 1) + (0, 0, FLOOR)
    return part


def pedestal(level, radius=0.36, height=0.34, seed=0):
    """Polished clay heaped round the foot of a great post."""
    rows = [(-0.02, 1.0), (0.05, 1.02), (0.18, 0.80), (0.29, 0.72), (0.34, 0.58), (0.31, 0.30)]
    if level:
        rows = [rows[0], rows[2], rows[5]]
    rows = [(FLOOR + z * height / 0.34, q * radius) for z, q in rows]
    sides = (12, 8, 5, 3)[level]
    return turned(rows, sides, "burnished", 0.3, False, stretch=(0.05, 0.95), smooth=f"pedestal{seed}", tint=0.95)


def slit_drum(level, length=2.15, radius=0.46):
    """A great drum, hollowed through one slit from a single log. x runs along it; the ground is z = 0.

    It is a plain log: the figures some carry belong to real societies.
    """
    part = Part()
    half = length / 2
    x = np.array([-1.0, -0.90, -0.84, -0.66, -0.50, -0.49, 0.0, 0.49, 0.50, 0.66, 0.84, 0.90, 1.0]) * half
    fat = np.array([0.88, 0.97, 0.93, 0.98, 1.0, 1.0, 1.02, 1.0, 1.0, 0.98, 0.93, 0.97, 0.88]) * radius
    wide = np.array([0.0, 0.0, 0.0, 0.075, 0.075, 0.026, 0.032, 0.026, 0.075, 0.075, 0.0, 0.0, 0.0])
    if level:
        keep = [0, 3, 6, 9, 12]
        x, fat, wide = x[keep], fat[keep], np.array([0, 0.045, 0.045, 0.045, 0])
    middle = radius + 0.19
    folds = 3
    steps = folds * (4, 3, 2, 1)[level]
    gap = np.arcsin(wide / fat)
    turn = gap[None] + np.linspace(0, 1, steps + 1)[:, None] * (2 * np.pi - 2 * gap[None])
    points = np.stack([np.broadcast_to(x, turn.shape), np.sin(turn) * fat, middle + np.cos(turn) * fat], -1)
    fold = np.abs((np.linspace(0, folds, steps + 1) + 1) % 2 - 1)
    # Hands and beaters have polished the lips. The belly keeps its adze marks and dust.
    height = np.cos(turn)
    tint = (0.62 + 0.38 * smoothstep(0.55, 1.0, height))[..., None] * OILED
    part.grid(points, x, STRIPS["hull"].v(fold), "hull", smooth="drum", tint=tint.reshape(-1, 3))
    # The slit stops short of both ends, so the log rings instead of splitting.
    cut = slice(2, -2) if level == 0 else slice(None)
    lips, x_cut = points[[0, -1]][:, cut], x[cut]
    drop = np.array([0, 0, 0.20])
    inner = np.array([lips[0], lips[0] - drop])
    other = np.array([lips[1] - drop, lips[1]])
    dark = np.repeat([[0.50], [0.10]], len(x_cut), axis=0)
    part.grid(inner, x_cut, STRIPS["hull"].v([0.2, 0.4]), "hull", smooth="slit_a", tint=dark, flip=True)
    part.grid(other, x_cut, STRIPS["hull"].v([0.4, 0.2]), "hull", smooth="slit_b", tint=dark[::-1], flip=True)
    part.grid(
        np.array([inner[1], other[0]]),
        x_cut,
        STRIPS["hull"].v([0.3, 0.4]),
        "hull",
        smooth="slit_c",
        tint=0.08,
        flip=True,
    )
    for end, way in ((0, -1), (-1, 1)):
        outline = points[:, end]
        centre = np.array([x[end], 0, middle])
        rings = [
            outline,
            centre + (outline - centre) * 0.80 + (0.0, 0, 0),
            centre + (outline - centre) * 0.72 - (0.035 * way, 0, 0),
        ]
        rings = np.array(
            [*(rings if level == 0 else rings[:1]), np.repeat((centre - (0.03 * way, 0, 0))[None], len(outline), 0)]
        )
        spread = 0.5 + (rings[..., 1] / radius) * 0.42
        part.grid(
            rings,
            0.4 + rings[..., 2] * 0.9,
            STRIPS["hull"].v(spread),
            "hull",
            smooth=f"drum_end{end}",
            flip=way > 0,
            tint=0.74 * OILED,
            bend=((way, 0, 0.5), 0.3),
        )
    for way in (-1, 1):
        # A lug at each end, where it is lifted.
        a, b = (way * (half - 0.05), 0, middle - 0.02), (way * (half + 0.17), 0, middle - 0.03)
        if level < 2:
            part.merge(peg(a, b, 0.085, 6 - level, way))
        # What it lies on.
        at = way * half * 0.62
        part.merge(
            peg(
                (at, -0.46, 0.105),
                (at + 0.05 * way, 0.44, 0.10),
                0.115,
                7 - 2 * level if level < 3 else 3,
                2 + way,
                tip=0.9,
            )
        )
    return part


def peg(a, b, thick, sides, seed=0, tip=0.85, strip="hull", tint=OILED * 0.8):
    """A short length of wood with both ends closed."""
    part = Part()
    a, b = np.asarray(a, float), np.asarray(b, float)
    body = stick(a, b, thick, seed, sides, tip, strip)
    for piece in body.pieces:
        piece["tint"] = np.broadcast_to(tint, piece["tint"].shape).copy()
    part.merge(body)
    grid = body.pieces[0]["points"].reshape(sides + 1, 2, 3)
    axis = (b - a) / np.linalg.norm(b - a)
    for k, way in ((0, -1), (1, 1)):
        ring = grid[:-1, k]
        fan = [(0, i, i + 1) for i in range(1, sides - 1)]
        normal = np.cross(ring[1] - ring[0], ring[2] - ring[0])
        if normal @ axis * way < 0:
            fan = [f[::-1] for f in fan]
        turn = np.linspace(0, 2 * np.pi, sides, endpoint=False)
        v = STRIPS[strip].v(0.5 + 0.10 * np.cos(turn))
        part.add(
            ring,
            fan,
            0.3 + 0.03 * np.sin(turn),
            v,
            strip,
            smooth=f"peg_end{k}",
            tint=np.tile(np.asarray(tint) * 0.85, (sides, 1)),
        )
    return part


def round_stool(level, seed=0):
    """A round seat on short splayed legs, all one piece of wood, dished and shiny on top."""
    rng = np.random.default_rng(5500 + seed)
    tall, r = rng.uniform(0.21, 0.30), rng.uniform(0.150, 0.175)
    sides = (12, 7, 5, 3)[level]
    a = np.linspace(0, 2 * np.pi, sides + 1)
    rows = [(0.0, -0.030), (0.62, -0.048), (0.96, -0.030), (1.03, -0.008), (0.97, 0.008), (0.66, -0.004), (0.0, -0.012)]
    if level:
        rows = [rows[1], rows[3], rows[6]]
    points = np.array([np.stack([q * r * np.cos(a), q * r * np.sin(a), np.full(len(a), tall + z)], 1) for q, z in rows])
    worn = np.interp([z for _, z in rows], [-0.048, -0.02, 0.008], [0.55, 0.85, 1.0])
    worn[[-1, -2] if not level else [-1]] = 1.0
    part = Part()
    tint = np.repeat(worn, sides + 1)[:, None] * OILED
    grain = STRIPS["hull"].v(0.42 + points[..., 1])
    part.grid(points, rng.uniform(0, PERIOD) + points[..., 0], grain, "hull", smooth=f"round{seed}", tint=tint)
    legs = 3 + seed % 2
    for k in range(legs):
        turn = 2 * np.pi * (k + rng.uniform(-0.06, 0.06)) / legs
        way = np.array([math.cos(turn), math.sin(turn), 0])
        foot = way * r * rng.uniform(0.92, 1.04) + (0, 0, 0.0)
        part.merge(
            peg(foot, way * r * 0.60 + (0, 0, tall - 0.03), 0.026, (6, 4, 3, 3)[level], k, 1.45, tint=OILED * 0.82)
        )
    return part


def stool(level, seed=0):
    """A low stool cut from one block: two feet and a seat dished by sitting. The ground is z = 0."""
    rng = np.random.default_rng(5400 + seed)
    tall, half, deep = rng.uniform(0.22, 0.31), rng.uniform(0.19, 0.235), rng.uniform(0.105, 0.135)
    x = np.array([-1.0, -0.94, -0.55, -0.28, 0.0, 0.28, 0.55, 0.94, 1.0])
    foot = x * (0.90, 0.90, 1.05, 1, 1, 1, 1.05, 0.90, 0.90) * half
    under = np.array([0, 0, 0, 0.50, 0.60, 0.50, 0, 0, 0]) * tall + rng.normal(0, 0.004, 9)
    if level:
        x, foot, under = (q[[0, 2, 4, 6, 8]] for q in (x, foot, under))
    top = tall * (0.90 + 0.17 * np.abs(x) ** 2.2)
    top[[0, -1]] -= 0.012
    lean = rng.normal(0, 0.012)
    part = Part()

    def line(across, z, y):
        return np.stack([across, np.full(len(x), y) + lean * z / tall, z], 1)

    seat = np.array(
        [line(x * half, top - 0.006, -deep), line(x * half, top - 0.014, 0), line(x * half, top - 0.004, deep)]
    )
    seat = seat if level == 0 else seat[[0, 2]]
    v = STRIPS["hull"].v(np.linspace(0.40, 0.66, len(seat)))
    start = rng.uniform(0, PERIOD)
    part.grid(seat, start + x * half, v, "hull", smooth=f"seat{seed}", tint=OILED)
    for y, flip in ((-deep, False), (deep, True)):
        points = np.array([line(foot, under, y * 1.08), line(x * half, top - 0.006, y)])
        height = STRIPS["hull"].v(0.1 + points[..., 2])
        part.grid(points, start + foot, height, "hull", smooth=f"side{y}", flip=flip, tint=OILED * 0.86)
    low = np.array([line(foot, under, deep * 1.08), line(foot, under, -deep * 1.08)])
    part.grid(low, start + foot, STRIPS["hull"].v([0.7, 0.9]), "hull", smooth="under", tint=OILED * 0.6)
    for k, flip in ((0, True), (-1, False)):
        end = np.array([[line(foot, under, y * 1.08)[k] for y in (-deep, deep)], [seat[0][k], seat[-1][k]]])
        v = STRIPS["hull"].v([0.1, 0.1 + tall])
        part.grid(end, np.array([0, 2 * deep]), v, "hull", smooth=f"end{k}", flip=flip, tint=OILED * 0.86)
    return part


# --- The waterside -------------------------------------------------------

CHAR = np.array([0.27, 0.25, 0.24])  # a new hull is singed black
WORN = np.array([0.95, 0.80, 0.66])  # and goes brown again where people touch it


def canoe(level, length, beam, depth, bow=0.35, stern=0.22, thwarts=6, age=0.5, seed=0):
    """A dugout, cut from one trunk. The bow is at +x, and z = 0 is the bottom of its middle.

    `bow` and `stern` are how far the ends lift. `age` runs from newly singed to worn brown.
    The ends are plain: the bosses some canoes carry there are a spirit's.
    """
    rng = np.random.default_rng(5700 + seed)
    s = np.array([-1, -0.965, -0.9, -0.78, -0.6, -0.36, -0.12, 0.12, 0.36, 0.6, 0.78, 0.9, 0.965, 1.0])
    s = s[[(slice(None)), [0, 2, 3, 5, 8, 10, 11, 13], [0, 3, 7, 10, 13], [0, 5, 8, 13]][level]]
    # The outside is the finer half: mud and the waterline are painted on it.
    outside, inside = (np.linspace(-1, 1, n) * np.pi / 2 for n in ((17, 9), (7, 7), (5, 5), (3, 3))[level])
    far = np.abs(s)
    lift = np.where(s > 0, bow, stern)
    # The tree was not straight, and neither is the canoe.
    crook = 0.035 * length / 6 * np.sin(s * 2.1 + seed) + rng.normal(0, 0.004, len(s))
    half = beam / 2 * (np.clip(1 - far**2.7, 0, 1) ** 0.72 * 0.90) + beam * 0.075
    keel = lift * 0.62 * far**4.4  # only the ends leave the ground
    top = depth + lift * far**2.1 + rng.normal(0, 0.006, len(s))
    top = np.maximum(top, keel + 0.13)
    hollow = smoothstep(0.96, 0.80, far)

    def section(wide, low, across):
        y = wide[None] * np.sign(np.sin(across))[:, None] * np.abs(np.sin(across))[:, None] ** 0.78
        z = top[None] - (top - low)[None] * np.maximum(np.cos(across), 0)[:, None] ** 0.92
        return np.stack([np.broadcast_to(s * length / 2, y.shape), y + crook, z], -1)

    outer = section(half, keel, outside)
    inner = section(half - 0.034, top - (top - keel - 0.065) * hollow - 0.004, inside)
    along_u = s * length / 2 + rng.uniform(0, PERIOD)
    v_out, v_in = (np.linspace(0.02, 0.98, len(across)) for across in (outside, inside))

    def paint(points, inside):
        p = points.reshape(-1, 3)
        rise = np.clip(((p[:, 2].reshape(points.shape[:2]) - keel) / (top - keel)), 0, 1).ravel()
        patch = noise(p + (0, 0, seed * 3.1), 1.7, 81) + 0.5 * noise(p + (0, 0, seed * 3.1), 5.0, 82)
        rub = smoothstep(0.55, 1.0, rise) * 0.55 + smoothstep(0.35, 0.0, rise) * (0.10 if inside else 0.45)
        brown = np.clip(age * 0.85 + rub * (0.25 + age) + 0.45 * patch - 0.26, 0, 1)[:, None]
        tone = CHAR * (1 - brown) + WORN * brown
        if inside:
            tone = tone * (0.62 + 0.38 * rise[:, None])
        else:
            # Creek mud dries grey along the bottom.
            grey = (smoothstep(0.42, 0.05, rise) * (0.35 + 0.4 * patch)).clip(0, 0.8)[:, None]
            tone = tone * (1 - grey) + np.array([0.80, 0.86, 0.95]) * grey
        return tone

    part = Part()
    part.grid(outer, along_u, STRIPS["hull"].v(v_out), "hull", smooth="canoe", flip=True, tint=paint(outer, False))
    part.grid(inner, along_u + 1.3, STRIPS["hull"].v(v_in), "hull", smooth="canoe_in", tint=paint(inner, True))
    for k, flip in ((0, True), (-1, False)):
        rail = np.stack([outer[k], inner[k]])
        rub = np.clip(0.55 + 0.45 * age + 0.3 * noise(rail.reshape(-1, 3), 2.0, 83), 0.3, 1)[:, None]
        part.grid(
            rail, along_u, STRIPS["hull"].v([0.40, 0.46]), "hull", smooth="canoe_rail", flip=not flip, tint=rub * WORN
        )
    for k, flip in ((0, True), (-1, False)):
        end = np.stack([outer[:: (len(outside) - 1) // (len(inside) - 1), k], inner[:, k]])
        part.grid(
            end, end[0, :, 1], STRIPS["hull"].v([0.3, 0.6]), "hull", smooth=f"canoe_end{k}", flip=flip, tint=0.55 * WORN
        )
    if level < 3:
        for k, at in enumerate(np.linspace(-0.66, 0.62, thwarts)[:: 1 if level < 2 else 2]):
            x = (at + rng.normal(0, 0.02)) * length / 2
            wide, high = (
                np.interp(x, s * length / 2, half) - 0.012,
                np.interp(x, s * length / 2, top) - rng.uniform(0.045, 0.075),
            )
            middle = np.interp(x, s * length / 2, crook)
            w, turn = rng.uniform(0.055, 0.095), rng.normal(0, 0.03)
            board = np.array(
                [
                    [(x + dx + turn * q, middle + q * wide, high + dz) for q in (-1, 1)]
                    for dx, dz in ((-w, -0.03), (-w, 0.0), (w, 0.0), (w, -0.03), (-w, -0.03))
                ]
            )
            board = board if level == 0 else board[1:3]
            v = STRIPS["hull"].v(np.linspace(0.5, 0.8, len(board)))
            part.grid(
                board,
                np.array([0, 2 * wide]) + k,
                v,
                "hull",
                smooth=f"thwart{k}",
                flip=True,
                tint=WORN * rng.uniform(0.7, 1),
            )
    return part


def paddle(level, length=1.45, seed=0):
    """A long narrow blade and a plain shaft. It lies along x."""
    part = stick((0, 0, 0), (length * 0.62, 0, 0.01), 0.016, seed, 5 - min(level, 2), 1.1, "hull")
    x = np.array([0.56, 0.66, 0.82, 0.95, 1.0]) * length
    wide = np.array([0.012, 0.058, 0.070, 0.045, 0.004])
    blade = np.array([np.stack([x, wide * way, 0.012 * (1 - abs(way)) + 0.0 * x], 1) for way in (-1, 0, 1)])
    for flip in (False, True):
        part.grid(
            blade - (0, 0, 0.008 * flip),
            x,
            STRIPS["hull"].v([0.3, 0.37, 0.44]),
            "hull",
            smooth=f"blade{flip}",
            flip=flip,
        )
    for piece in part.pieces:
        piece["tint"] = piece["tint"] * WORN * 0.9
    return part


def cloth_net(points, along_u, down, both=False, **options):
    """A sheet of net over `points` (rows, columns, 3). `down` is metres of net to each row.

    The strip holds 62 cm of net. Rows must fall on its joins, which `net_rows` gives.
    A net is seen from both sides, and through itself. `both` draws the back as well.
    """
    part = Part()
    tall = STRIPS["net"].metres
    rows = np.asarray(down) / tall
    flip = options.pop("flip", False)
    for way in (flip, not flip) if both else (flip,):
        for k, (a, b) in enumerate(zip(points, points[1:])):
            base = math.floor((rows[k] + rows[k + 1]) / 2)
            v = STRIPS["net"].v(np.clip([rows[k] - base, rows[k + 1] - base], 0, 1))
            part.grid(np.array([a, b]), along_u, v, "net", smooth=f"net{way}", flip=way, **options)
    return part


def net_rows(total, between=1):
    """Distances down a net, `total` strips long, with `between` cuts in every strip."""
    return np.linspace(0, total, total * between + 1) * STRIPS["net"].metres


def log(level, length=2.5, radius=0.25, seats=(), seed=0, strip="hull", broken=False):
    """A tree trunk on its side, its bark long gone, dished where people sit. x runs along it.

    With `seats` it is rounder, for it is seen from nearer. `broken` tears the end at -x, where the
    trunk gave way in a storm: the ring stands in slats, and long splinters are left in it.
    """
    rng = np.random.default_rng(5800 + seed)
    count, sides = ((13, 12), (7, 8), (4, 6), (2, 4))[level]
    if seats and level < 2:
        count, sides = ((23, 22), (9, 10))[level]
    x = np.linspace(-0.5, 0.5, count) * length
    a = np.linspace(0, 2 * np.pi, sides + 1)
    a = a - (0.3 * np.sin(a) if seats else 0)  # most of its faces are where it is seen, on top
    fat = radius * (1 - 0.10 * x / length + 0.05 * np.sin(x * 2.3 + seed) + rng.normal(0, 0.12 / count, count))
    points = np.stack([np.broadcast_to(x, (sides + 1, count)), np.sin(a)[:, None] * fat, np.cos(a)[:, None] * fat], -1)
    lumps = noise(points.reshape(-1, 3) + (0, 0, seed), 2.2, 84).reshape(points.shape[:2])
    lumps[-1] = lumps[0]
    worn = sum((np.exp(-(((x - at) / 0.27) ** 2)) for at in seats), np.zeros(count))
    up = np.clip(np.cos(a), 0, 1)[:, None] ** 1.5
    points[..., 1:] *= (1 + 0.09 * lumps * (1 - 0.8 * np.clip(worn, 0, 1) * up))[..., None]
    points[..., 2] -= 0.075 * worn * up
    points[..., 2] += radius * 0.94
    if broken:
        torn = rng.uniform(-0.05, 0.13, sides) + 0.10 * np.sin(a[:-1] * 2 + 1)
        points[:, 0, 0] += np.append(torn, torn[0])
        points[:, 1, 0] += 0.5 * np.append(torn, torn[0])
    fold = np.abs((np.linspace(0, 2, sides + 1) + 1) % 2 - 1)
    shine = np.clip(0.60 + 0.12 * lumps + 0.40 * worn * up, 0, 1)
    if seats:
        # The grain runs over the top unbroken, and folds back underneath, where nobody looks.
        around = np.where(a > np.pi, a - 2 * np.pi, a) / np.pi
        fold = 1 - np.abs((0.5 + around) % 2 - 1)
        # Clothes have rubbed the seats pale. The rest has gone grey-brown.
        shine = np.clip(0.50 + 0.14 * lumps + 0.55 * np.clip(worn, 0, 1) * up, 0, 1)
    tint = shine[..., None] * (np.array([0.92, 0.95, 0.98]) if seats else np.array([1.0, 0.92, 0.84]))
    part = Part()
    part.grid(points, x + seed, STRIPS[strip].v(fold), strip, smooth="log", tint=tint.reshape(-1, 3))
    for k, flip in ((0, False), (-1, True)):
        ring = points[:, k]
        deep = 0.13 if broken and k == 0 else 0.02 * (1 if k == 0 else -1)
        middle = ring[:-1].mean(0) + (deep, 0, 0)
        face = np.stack([ring, np.repeat(middle[None], sides + 1, 0)])
        v = STRIPS[strip].v(0.5 + 0.9 * (face[..., 1] - middle[1]))
        shade = np.repeat([[0.80], [0.38]], sides + 1, 0) if deep > 0.1 else 0.62
        part.grid(face, 0.3 + face[..., 2], v, strip, smooth=f"log_end{k}", flip=flip, tint=shade)
    if broken and level == 0:
        # Slats of the heart, torn out along the grain. Weather has turned their tips grey.
        for k in range(15):
            turn, out = rng.uniform(0, 2 * np.pi), radius * math.sqrt(rng.uniform(0.04, 0.80))
            y, z = out * math.sin(turn), radius * 0.94 + out * math.cos(turn)
            if k < 6:  # a ragged row of them along the top, which is what shows from the seat
                turn, out = -0.95 + 0.38 * k + rng.normal(0, 0.07), radius * rng.uniform(0.80, 0.93)
                y, z = out * math.sin(turn), radius * 0.94 + out * math.cos(turn)
            wide, thick, reach = rng.uniform(0.018, 0.048), rng.uniform(0.007, 0.014), rng.uniform(0.08, 0.27)
            root = x[0] + 0.16
            across = np.array([0, math.cos(turn), -math.sin(turn)])
            outward = np.array([0, math.sin(turn), math.cos(turn)])
            foot = np.array([root, y, z])
            tip = (
                foot
                - (0.16 + reach, 0, 0)
                + outward * (rng.normal(0.008, 0.012) + rng.uniform(0.0, 0.045) * max(math.cos(turn), 0))
                + across * rng.normal(0, 0.012)
            )
            base = [foot - across * wide, foot + outward * thick, foot + across * wide, foot - outward * thick]
            u = np.array([0, 0, 0, 0, 0.3]) + k
            v = STRIPS[strip].v(np.array([0.30, 0.34, 0.38, 0.34, 0.34]) + 0.03 * (k % 9))
            faces = [(q, (q + 1) % 4, 4) for q in range(4)]
            shade = np.outer([0.70, 0.75, 0.70, 0.65, 1.0], [1.0, 0.93, 0.84])
            part.add([*base, tip], faces, u, v, strip, smooth=f"splinter{k}", tint=shade)
    return part


def slab(corners, strip, u, v, **options):
    """One flat panel through four corners, anticlockwise from its lower left."""
    part = Part()
    a, b, c, d = np.asarray(corners, float)
    part.grid(np.array([[a, b], [d, c]]), np.array([0, u]), STRIPS[strip].v(v), strip, **options)
    return part


# --- Houses --------------------------------------------------------------


class House:
    """Parts placed along rectangles, then bent, shaded and turned into meshes."""

    def __init__(self, level, seed=1, sag=None, lean=(0.0, 0.0)):
        self.level, self.seed = level, seed
        self.sag = sag  # function of plan position: how far the ridge drops, in metres
        self.lean = lean
        self.placed, self.cursors = [], {}
        self.smoke = []  # (x, y, radius, amount): what a fire below has blackened
        self.paths = []  # lines of (x, y) that feet have kept pale
        self.lift = None  # function of points: how far each one is raised, for an eave that climbs
        self.weather = None  # function of (points, arrays): a colour factor for sun, rain and hands
        self.count = 0

    def place(
        self, part, origin=(0, 0, 0), turn=0.0, ring=None, mitre=None, tint=1.0, name="house", bent=True, warp=None
    ):
        """Puts a part at `origin`, turned by `turn` degrees.

        `warp` moves placed points, before the house is bent: a gable that rakes
        forward is a straight length of roof, warped. The texture follows it.

        `ring` names a run whose textures carry on from part to part. `mitre`
        is half the length of the wall it stands on, for roofs that meet in a
        valley: `origin` is then along that wall, from its middle.
        """
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        rotate = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        random = np.random.default_rng((self.seed, self.count))
        self.count += 1
        shift = random.uniform(0, PERIOD)
        for piece in part.pieces:
            points, u = piece["points"], piece["u"].copy()
            if mitre is not None:
                side, along_side = mitre
                x = points[:, 0] + along_side
                limit = side + points[:, 1]
                held = np.clip(x, -limit, limit)
                u = u + held - x
                points = np.column_stack([held, points[:, 1:]])
            key = None
            if not piece["fixed"]:
                if ring and piece["track"]:
                    key = (ring, piece["track"])
                    u = u + self.cursors.get(key, 0.0)
                else:
                    u = u + shift
            points = points @ rotate.T + np.asarray(origin)
            if warp:
                moved = warp(points)
                if piece["track"]:
                    u = u + (moved - points) @ rotate[:, 0]
                points = moved
            self.placed.append(
                {
                    **piece,
                    "points": points,
                    "u": u,
                    "bend": rotate @ piece["bend"],
                    "tint": piece["tint"] * tint,
                    "key": key,
                    "name": name,
                    "bent": bent,
                }
            )
        if ring:
            for track, span in part.spans.items():
                self.cursors[ring, track] = self.cursors.get((ring, track), 0.0) + span

    def bend(self, p):
        """The hand of the builder: nothing straight, nothing level."""
        q = p.copy()
        rise = smoothstep(0.05, 1.8, p[:, 2])
        roof = smoothstep(2.4, 3.6, p[:, 2])
        flat = p * (1, 1, 0) + (0, 0, self.seed * 3.7)
        q[:, 0] += 0.050 * noise(flat, 0.31, 61) * (0.4 + rise)
        q[:, 1] += 0.050 * noise(flat, 0.31, 62) * (0.4 + rise)
        # The eave wanders, and the thatch has humps where it was mended.
        q[:, 2] += (0.055 * noise(flat, 0.55, 63) + 0.020 * noise(flat, 1.3, 64)) * smoothstep(0.6, 2.0, p[:, 2])
        q[:, 2] += (
            0.085 * noise(p + (0, 0, self.seed), 0.62, 65) + 0.030 * noise(p + (0, 0, self.seed), 1.5, 66)
        ) * roof
        high = smoothstep(2.4, 5.7, p[:, 2])
        if self.sag is not None:
            q[:, 2] -= self.sag(p[:, 0], p[:, 1]) * high
        if self.lift is not None:
            q[:, 2] += self.lift(p)
        q[:, 0] += self.lean[0] * high
        q[:, 1] += self.lean[1] * high
        return q

    def arrays(self):
        """Joins every piece into flat arrays, bends them and computes normals."""
        points = np.concatenate([p["points"] for p in self.placed])
        sizes = np.array([len(p["points"]) for p in self.placed])
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]])

        def each(key):
            return np.repeat(np.array([p[key] for p in self.placed]), sizes, axis=0)

        us = []
        for p in self.placed:
            if p["fixed"]:
                us.append(p["u"])
                continue
            total = self.cursors.get(p["key"])
            # A run that goes all the way round must end where it began.
            fit = (
                1.0
                if total is None or p["key"][0].startswith("open")
                else max(1, round(total / PERIOD)) * PERIOD / total
            )
            us.append(p["u"] * fit / PERIOD)
        uv = np.stack([np.concatenate(us), np.concatenate([p["v"] for p in self.placed])], 1)
        faces, material, names = [], [], []
        for p, start in zip(self.placed, starts):
            f = p["faces"] + start
            if f.shape[1] == 4:
                f = np.concatenate([f[:, [0, 1, 2]], f[:, [0, 2, 3]]])
            faces.append(f)
            material.append(np.full(len(f), p["material"]))
            names += [p["name"]] * len(f)
        faces, material, names = np.concatenate(faces), np.concatenate(material), np.array(names)

        keys = np.round(points * 2000).astype(np.int64)
        bent = np.repeat([p["bent"] for p in self.placed], sizes)
        points = np.where(bent[:, None], self.bend(points), points)
        a, b, c = (points[faces[:, k]] for k in range(3))
        cross = np.cross(b - a, c - a)
        alive = np.linalg.norm(cross, axis=1) > 1e-6
        faces, material, names, cross = faces[alive], material[alive], names[alive], cross[alive]
        # Vertices in one place and one smooth group share a normal.
        _, weld = np.unique(np.column_stack([keys, each("smooth").astype(np.int64)]), axis=0, return_inverse=True)
        weld = weld.ravel()
        normals = np.zeros((weld.max() + 1, 3))
        for k in range(3):
            np.add.at(normals, weld[faces[:, k]], cross)
        normals = normals[weld]
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
        amount = each("amount")[:, None]
        target = each("bend")
        target = target / np.maximum(np.linalg.norm(target, axis=1, keepdims=True), 1e-9)
        shading = normals * (1 - amount) + target * amount
        shading /= np.maximum(np.linalg.norm(shading, axis=1, keepdims=True), 1e-9)
        return {
            "points": points,
            "faces": faces,
            "uv": uv,
            "material": material,
            "names": names,
            "normals": shading,
            "surface": normals,
            "amount": amount[:, 0],
            "tint": np.concatenate([p["tint"] for p in self.placed]),
            "weld": weld,
            "palm": np.repeat([p["material"] == 1 for p in self.placed], sizes),
            "timber": np.repeat([p["strip"] in ("timber", "hull", "carved") for p in self.placed], sizes),
            "earth": np.repeat([p["material"] == 0 for p in self.placed], sizes),
        }

    def build(self, rays=48, shade=True, reach=2.2):
        """Returns one Blender object per name, with vertex colours.

        `reach` is how near a thing must be to shade another, in metres.
        """
        data = self.arrays()
        light = occlusion(data, rays, reach) if shade else np.ones(len(data["points"]))
        color = data["tint"] * light[:, None]
        p = data["points"]
        # Slow drift of tone, so repeated texture never shows as repeated.
        drift = 1 - 0.13 * smoothstep(-0.1, 0.8, noise(p + (0, 0, self.seed * 5), 0.42, 71))
        grey = 0.45 * smoothstep(-0.05, 0.7, noise(p + (0, 0, self.seed * 5), 0.30, 72)) * data["palm"]
        rgb = color * drift[:, None]
        if self.weather is not None:
            rgb *= self.weather(p, data)
        rgb *= 1 - grey[:, None] * np.array([0.15, 0.17, 0.08])
        for x, y, radius, amount in self.smoke:
            away = np.hypot(p[:, 0] - x, p[:, 1] - y) + 0.25 * noise(p, 1.4, 73)
            soot = amount * (1 - smoothstep(0.25 * radius, radius, away)) * smoothstep(0.4, 1.7, p[:, 2])
            rgb *= 1 - soot[:, None] * np.array([0.93, 0.86, 0.80])  # soot takes the red out
        if self.paths:
            # Feet keep the ground pale. What they miss is a little darker.
            low, high = STRIPS["ground"].v(0), STRIPS["ground"].v(1)
            floor = data["earth"] & (data["uv"][:, 1] >= low - 1e-6) & (data["uv"][:, 1] <= high + 1e-6)
            missed = smoothstep(0.30, 0.95, distance_to(self.paths, p) + 0.20 * noise(p, 1.1, 74))
            rgb *= 1 - (floor * missed)[:, None] * np.array([0.17, 0.20, 0.22])
        objects = {}
        for name in dict.fromkeys(data["names"]):
            keep = data["names"] == name
            objects[name] = make_mesh(name, data, np.clip(rgb, 0, 1), keep)
        return objects


def distance_to(lines, points):
    """How far each point is, in plan, from the nearest of some bent lines."""
    nearest = np.full(len(points), np.inf)
    for line in lines:
        line = np.asarray(line, float)
        for a, b in zip(line, line[1:]):
            along_line = np.clip((points[:, :2] - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
            nearest = np.minimum(nearest, np.linalg.norm(points[:, :2] - a - along_line[:, None] * (b - a), axis=1))
    return nearest


def occlusion(data, rays, reach=2.2, strength=0.82, darkest=0.45):
    """How open each vertex is, traced against the whole building and the ground."""
    points, faces = data["points"], data["faces"]
    tree = BVHTree.FromPolygons(points.tolist(), faces.tolist())
    k = np.arange(rays) + 0.5
    z = np.sqrt(1 - k / rays)  # cosine-weighted
    phi = k * math.pi * (3 - math.sqrt(5))
    radial = np.sqrt(1 - z * z)
    fan = [Vector(d) for d in np.stack([radial * np.cos(phi), radial * np.sin(phi), z], 1)]
    _, first, back = np.unique(data["weld"], return_index=True, return_inverse=True)
    light = np.ones(len(first))
    for k, vertex in enumerate(first):
        normal = Vector(data["surface"][vertex])
        if normal.length < 0.5:
            continue
        # A bent normal looks where its light comes from.
        aim = Vector(data["normals"][vertex]) if data["amount"][vertex] > 0.5 else normal
        turn = Vector((0, 0, 1)).rotation_difference(aim)
        origin = Vector(points[vertex]) + normal * 0.035 * (reach / 2.2)
        seen = 0.0
        for direction in fan:
            ray = turn @ direction
            distance = reach
            hit = tree.ray_cast(origin, ray, reach)
            if hit[0] is not None:
                distance = hit[3]
            if ray.z < -1e-3:
                distance = min(distance, max(0.0, origin.z / -ray.z))
            seen += min(1.0, distance / reach) ** 0.6
        light[k] = seen / rays
    return np.maximum(darkest, 1 - strength * (1 - light))[back.ravel()]


def make_mesh(name, data, rgb, keep):
    faces, material = data["faces"][keep], data["material"][keep]
    used, loops = np.unique(faces, return_inverse=True)
    loops = loops.reshape(-1).astype(np.int32)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(used))
    mesh.vertices.foreach_set("co", data["points"][used].astype(np.float32).ravel())
    mesh.loops.add(len(loops))
    mesh.loops.foreach_set("vertex_index", loops)
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, len(loops), 3, dtype=np.int32))
    slots, index = np.unique(material, return_inverse=True)
    mesh.polygons.foreach_set("material_index", index.ravel().astype(np.int32))
    mesh.polygons.foreach_set("use_smooth", np.ones(len(faces), dtype=bool))
    layer = mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", data["uv"][used][loops].astype(np.float32).ravel())
    rgba = np.ones((len(used), 4), np.float32)
    rgba[:, :3] = rgb[used]
    mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT").data.foreach_set("color", rgba.ravel())
    mesh.update(calc_edges=True)
    mesh.normals_split_custom_set_from_vertices(data["normals"][used].astype(np.float32).tolist())
    for slot in slots:
        mesh.materials.append(bpy.data.materials[MATERIALS[slot]])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj
