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
from surfaces import PERIOD, STRIPS

FLOOR = 0.18  # the veranda stands this far above the ground
WALL_TOP = 2.50  # above the floor
RIDGE_IN = 2.0  # the ridge runs this far inside the outer wall
EAVE_OUT = 1.25
MATERIALS = ("earth", "palm", "painted")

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
        """
        points = np.asarray(points, float).reshape(-1, 3)
        count = len(points)
        self.pieces.append(
            {
                "points": points,
                "faces": np.asarray(faces, int),
                "u": np.broadcast_to(u, (count,)).astype(float),
                "v": np.broadcast_to(v, (count,)).astype(float),
                "material": MATERIALS.index(material or STRIPS[strip].sheet),
                "smooth": zlib.crc32(smooth.encode()),
                "track": track,
                "bend": np.zeros(3) if bend is None else np.asarray(bend[0], float),
                "amount": 0.0 if bend is None else bend[1],
                "tint": np.broadcast_to(np.asarray(tint, float).reshape(-1, 1), (count, 1)).copy(),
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


def thatch(length, level, profile, eave, count, columns, seed=0, rafters=True):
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
    if level < 3:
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


def thatch_corner(level, seed=0):
    """A rounded hip. The origin is where the ridges meet."""
    part = Part()
    count = DETAIL[level]["street"]
    marks = tiers(STREET_ROOF, count)
    most = (8, 5, 3, 3)[level]

    def sheet(rows, a):
        points = np.zeros((len(rows), len(a), 3))
        for k, (inwards, z) in enumerate(rows):
            points[k, :, 0], points[k, :, 1] = round_corner(max(RIDGE_IN - inwards, 0.0), a)
            points[k, :, 2] = z
        return points

    def outward(a):
        return np.stack([np.sin(a), -np.cos(a), np.ones_like(a)], -1)

    for tier in range(count):
        lip, top, tall = slope_rows(STREET_ROOF, STREET_EAVE, tier, marks, level)
        radius = RIDGE_IN - lip[1, 0]
        columns = max(2, round(most * min(1, radius / 3.0 + 0.12)))
        a = np.linspace(0, np.pi / 2, columns + 1)
        span = (RIDGE_IN - top.mean(0)[0]) * np.pi / 2 * 1.05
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
    span = (RIDGE_IN + 0.5) * np.pi / 2
    if level < 3:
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


def ridge(length, level, seed=0):
    """Mats folded over the top, a pole laid along them, and crossed pins that hold it."""
    part = Part()
    top = STREET_ROOF[-1][1]
    if level < 2:
        rows = np.array([(-0.36, -0.30), (-0.20, -0.02), (0.0, 0.09), (0.20, -0.02), (0.36, -0.30)])
    else:
        rows = np.array([(-0.36, -0.30), (0.0, 0.09), (0.36, -0.30)])
    reach = np.array([0.02, 0.24, 0.44, 0.24, 0.02])[:: 1 if level < 2 else 2]
    x = np.linspace(0, length, max(1, round((2, 2, 1, 1)[level] * length / 2)) + 1)
    points = np.zeros((len(rows), len(x), 3))
    points[..., 0] = x
    points[..., 1] = rows[:, :1] + RIDGE_IN
    points[..., 2] = rows[:, 1:] + top
    part.grid(points, x, STRIPS["thatch_a"].v(reach), "thatch_a", smooth="ridge", track="ridge")
    part.spans["ridge"] = length
    if level < 2:
        part.merge(stick((0, RIDGE_IN, top + 0.12), (length, RIDGE_IN, top + 0.12), 0.05, seed, tip=1.0))
    if level == 0:
        rng = np.random.default_rng(4000 + seed)
        middle = length / 2 + rng.normal(0, 0.28)
        for way in (-1, 1):
            tall, lean = rng.uniform(0.15, 0.27), rng.normal(0, 0.05)
            low = (middle + 0.05 * way, RIDGE_IN + 0.34 * way, top - 0.20)
            high = (middle + 0.05 * way + lean, RIDGE_IN - 0.62 * tall * way, top + 0.12 + tall)
            part.merge(stick(low, high, 0.045, seed * 2 + way, tip=0.7))
    return part


def ridge_end(level):
    """A bound knot of leaf over the place where ridges meet."""
    part = Part()
    top = STREET_ROOF[-1][1]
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
        self.count = 0

    def place(self, part, origin=(0, 0, 0), turn=0.0, ring=None, mitre=None, tint=1.0, name="house", bent=True):
        """Puts a part at `origin`, turned by `turn` degrees.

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
            self.placed.append(
                {
                    **piece,
                    "points": points @ rotate.T + np.asarray(origin),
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
            "tint": np.concatenate([p["tint"] for p in self.placed])[:, 0],
            "weld": weld,
            "palm": np.repeat([p["material"] == 1 for p in self.placed], sizes),
            "earth": np.repeat([p["material"] == 0 for p in self.placed], sizes),
        }

    def build(self, rays=48, shade=True):
        """Returns one Blender object per name, with vertex colours."""
        data = self.arrays()
        light = occlusion(data, rays) if shade else np.ones(len(data["points"]))
        color = data["tint"] * light
        p = data["points"]
        # Slow drift of tone, so repeated texture never shows as repeated.
        drift = 1 - 0.13 * smoothstep(-0.1, 0.8, noise(p + (0, 0, self.seed * 5), 0.42, 71))
        grey = 0.45 * smoothstep(-0.05, 0.7, noise(p + (0, 0, self.seed * 5), 0.30, 72)) * data["palm"]
        rgb = np.stack([color * drift] * 3, 1)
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
        origin = Vector(points[vertex]) + normal * 0.035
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
