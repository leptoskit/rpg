"""Dressing for the working bank. All lengths are metres."""

import math
from itertools import pairwise

import layout as plan
import numpy as np
from kit import srgb
from place import timber
from place.geometry import Batch, unit
from place.materials import WOOD, material
from place.palm import basket, wrap
from shelter import pole, stripped

UP = np.array([0.0, 0.0, 1.0])


def bindings(batch, nodes, radius, colour, slack):
    ny, nx = np.array(nodes.shape[:2]) - 1
    # A doubled turn cinches the diagonal to its neighbour. Set the
    # binding across the cord, following the local tilt of the net.
    for j in range(1, ny - 1):
        for i in range(1 + (j + 1) % 2, nx, 2):
            if i < nx * 0.73 and j % 2 == 0:
                continue
            p = nodes[j, i]
            side = nodes[j - 1, i + 1] - nodes[j + 1, i - 1]
            side *= radius * 2.55 / np.linalg.norm(side)
            tint = colour * slack.uniform(0.47, 0.87)
            if i > nx * 0.73:
                batch.tube(
                    [p - side, p + [0, radius, 0], p + side],
                    radius * np.array([1.4, 2.65, 1.5]),
                    tint,
                    3,
                    caps=False,
                )
            else:
                batch.tube([p - side, p + side], [radius * 1.92, radius * 1.51], tint, 3, caps=False)


def mesh_net(batch, surface, nx, ny, level, rng, scale=1, *, close=False):
    """The two runs meet at every second intersection. Knot the visible crossings."""
    nx = max(6, nx // (1 + level))
    ny = max(6, ny // (1 + level))
    colour = srgb("a18b6b" if close else "af966b")
    radius = 0.00188 * scale * (1 + level * 0.42)
    nodes = np.array([[surface(i / nx, j / ny) for i in range(nx + 1)] for j in range(ny + 1)])
    if close:
        # A little play where the stopper slides. Both strands must still
        # pass through exactly the same point, including in the folds.
        slack = np.random.default_rng(767)
        nodes[1:-1, 1:-1] += slack.normal(size=(ny - 1, nx - 1, 3)) * [0.0018, 0.0025, 0.0017]
    for direction in (-1, 1):
        for start in range(-ny if direction == 1 else 0, nx + 1 + (ny if direction == -1 else 0), 2):
            points = [nodes[j, start + j * direction] for j in range(ny + 1) if 0 <= start + j * direction <= nx]
            if len(points) > 1:
                runs = [points]
                if len(points) > 20 and start % 17 == 0:
                    gap = len(points) * 2 // 3
                    runs = [points[:gap], points[gap + 2 :]]
                for run in runs:
                    if close and not level:
                        # The free edge is at arm's length. Put a small belly
                        # into each span there, alternating over and under.
                        curve = [run[0]]
                        for p, q in pairwise(run):
                            if p[0] > nodes[0, -1, 0] - 0.22:
                                curve.append((p + q) / 2 + [0, direction * 0.0016, -slack.uniform(0.001, 0.0034)])
                            curve.append(q)
                        run = curve
                    sag = np.clip(np.array(run)[:, 2] / 0.72, 0, 1)
                    tint = (0.39 + 0.66 * sag)[:, None, None] * colour * rng.uniform(0.58, 1.38)
                    batch.tube(run, radius, tint, 3, caps=False)
    for edge in (nodes[0], nodes[-1], nodes[:, 0], nodes[:, -1]):
        batch.tube(edge, radius * 1.98, colour, 4, caps=False)
    if close and level == 0:
        bindings(batch, nodes, radius, colour, slack)
    elif level == 0:
        for j in range(1, ny, 2):
            for p in nodes[j, 1:nx:2]:
                batch.tube(
                    [p - 0.004 * UP, p + 0.005 * UP], [radius * 2.3, radius * 1.68], colour * 0.67, 3, caps=False
                )


def nets(out, level, rng):
    wood = stripped(out)
    fibre = material("tied meshes", rough=0.87)
    for name, x, y, width, h in [("rack_a", -3.18, 4.72, 1.22, 1.72), ("rack_b", -2.47, 10.11, 1.56, 1.37)]:
        rack, net = Batch(weld=True), Batch()
        for sign in (-1, 1):
            base = x + width * sign * 0.5
            pole(rack, (base + sign * 0.26, y - 0.2, -0.08), (base - sign * 0.045, y, h + 0.21), 0.036, rng, level)
            wrap(net, (base, y, h), 0.046, level if name == "rack_a" else max(1, level), 3, 0.007)
        pole(
            rack,
            (x - width * 0.5 - 0.18, y - 0.047, h),
            (x + width * 0.5 + 0.11, y - 0.047, h + 0.04),
            0.034,
            rng,
            level,
        )

        def hanging(u, v, x=x, y=y, width=width, h=h, name=name):
            if name == "rack_a":
                # Two corners hang from the spar. The lower mesh runs
                # down in shallow, uneven pleats and gathers at the foot.
                belly = 4 * u * (1 - u)
                wave = math.sin(13 * u + 1.8 * v + 0.31 * math.sin(9 * u - 4 * v))
                hem = math.sin(math.pi * v)
                return [
                    x + width * (u - 0.5) * (1 - 0.11 * v) + 0.026 * hem * math.sin(6 * v + u * 3),
                    y
                    - 0.081
                    + 0.046 * belly
                    + 0.052 * wave * v
                    - 0.048 * hem * (u - 0.24)
                    + 0.013 * math.sin(21 * u - 4 * v) * v,
                    h
                    + 0.032 * u
                    - 0.174 * belly
                    - v * (h - 0.34 + 0.062 * wave)
                    + hem * 0.023 * math.sin(17 * u + 2 * v),
                ]
            a = math.sin(31 * u + 0.93 * v + 0.37 * math.sin(11 * u + v))
            bunch = 0.149 * math.sin(11 * u + 1.2 * v) + 0.092 * a
            return [
                x + width * (u - 0.5) * (1 - 0.12 * v) + 0.05 * a * v,
                y - 0.086 + bunch * (v + 0.42),
                h + 0.032 * u - 0.246 * math.sin(math.pi * u) ** 1.23 - v * (h - 0.29 + 0.087 * a),
            ]

        # Diagonal lines cross at every second sample, yielding a 4 cm opening.
        nx, ny = (62, 78) if name == "rack_a" else (38, 52)
        close = name == "rack_a"
        mesh_net(net, hanging, nx, ny, level, rng, 0.62 if close else 1, close=close)
        if close:
            for end in (0, 1):
                # The head rope returns over the spar and back into the mesh.
                t = np.linspace(0, math.tau, 15)
                loop = np.column_stack([0.014 * t / math.tau, 0.041 * (1 - np.cos(t)), 0.045 * np.sin(t)])
                net.tube(loop + hanging(end, 0), 0.0034, srgb("886538"), 5, caps=False)
        rack.make(name, wood)
        net.make(name + "_nets", fibre)
    x, y, angle = plan.SPEAR
    root = np.array([x, y, float(plan.ground(x, y))])
    rail = unit(math.radians(angle))
    cross = unit(math.radians(angle + 90))
    rest, shaft, net = Batch(), Batch(), Batch()
    for side in [-1, 1]:
        p = root + rail * (side * 0.455)
        pole(rest, p - UP * 0.09, p + UP * (plan.REST - 0.014), 0.026, rng, level)
        for sign in (-1, 1):
            rest.tube([p + UP * 0.52, p + UP * 0.69 + cross * 0.053 * sign], [0.021, 0.012], [0.61, 0.58, 0.4])
    rest.make("rest", wood)
    centre = root + UP * plan.REST
    shaft.tube(
        [centre - 0.61 * rail, centre + 0.64 * rail, centre + 0.71 * rail],
        [0.017, 0.022, 0.025],
        [2.06, 1.66, 1.24],
        12,
        scale=1.25,
    )
    shaft.tube([centre + 0.66 * rail, centre + 0.718 * rail], 0.0256, [3.8, 3.25, 2.4], 14)
    for side in (-1, 0, 1):
        shaft.tube(
            [centre - 0.59 * rail, centre - 0.78 * rail + cross * side * 0.04], [0.011, 0.002], [0.78, 0.55, 0.31], 6
        )
    shaft.make("spear", material("spear wood", out, WOOD))

    def drape(u, v):
        # A taut ridge follows the spear exactly. Below it the two skirts
        # fall under their own weight and concertina against the clay.
        s = 2 * v - 1
        r = abs(s)
        fold = math.sin(31 * u + 5 * r) * 0.052 + math.sin(15 * u - 2 * r) * 0.047
        hem = max(0, r - 0.7)
        return (
            centre
            + (1.17 * (u - 0.5) + fold * r) * rail
            + cross * (s * (0.23 + fold + hem * 1.24) + 0.028 * math.tanh(44 * s))
            + UP * (0.026 - min(0.604, max(0, r - 0.02) * 0.89) + r * fold * 0.51 + 0.04 * math.sin(49 * hem))
        )

    mesh_net(net, drape, 46, 64, level, rng, 1.36)
    net.make("spear_net", fibre)
    stowed = Batch()
    x, y, z, angle, _, _ = plan.place_of("canoe_dad")

    def bundle(u, v):
        return (
            np.array([x, y, z + 0.27])
            + unit(math.radians(angle)) * (u - 0.5) * 1.27
            + unit(math.radians(angle + 90)) * (v - 0.5) * 0.51
            + UP * (0.16 * math.sin(math.pi * v) + 0.082 * math.cos(22 * u + 3 * v))
        )

    mesh_net(stowed, bundle, 23, 13, level, rng)
    stowed.make("canoe_dad_net", fibre)


def trap(out, level, rng):
    # Curved collecting pen and two wings. Give the lifting gate its own pivot.
    reed = material("split cane", out, WOOD)
    wall, gate = Batch(), Batch()
    origin = np.array([*plan.TRAP, plan.WATER])

    def screen(batch, path, top):
        for i, p in enumerate(path):
            post = i % 6 == 0
            radius = 0.036 if post else 0.012 + level * 0.003
            d = p + UP * (top + rng.uniform(-0.058, 0.07) + 0.18 * post)
            start = p - UP * 0.72
            colour = np.array([1.17, 0.88, 0.56]) * rng.uniform(0.61, 1.38)
            batch.tube(
                [start, p + UP * 0.08, d],
                [radius * 1.18, radius, radius * 0.78],
                colour * np.array([0.19, 0.46, 1.0])[:, None, None],
                6 if post else 4,
                scale=1.52,
            )
        for z in np.linspace(0.04, top - 0.06, max(3, 7 - level * 2)):
            batch.tube([p + UP * (z + 0.018 * math.sin(p[0] * 5 + p[1])) for p in path], 0.017, [1.67, 1.14, 0.73], 4)

    n = [138, 91, 65, 42][level]
    screen(
        wall,
        [origin + np.array([2 * math.sin(a), 1.29 * math.cos(a), 0]) for a in np.linspace(0.14, 2 * math.pi - 0.14, n)],
        0.89,
    )
    for sign in (-1, 1):
        screen(
            wall,
            [origin + np.array([sign * (0.284 + 2.13 * t), 1.29 + 2.29 * t, 0]) for t in np.linspace(0, 1, n // 3)],
            0.64,
        )
        wall.tube(
            [origin + [sign * 0.34, 1.325, -0.48], origin + [sign * 0.34, 1.325, 1.51]], 0.036, [0.94, 0.77, 0.56]
        )
    screen(gate, [np.array([x, 0, 0]) for x in np.linspace(-0.287, 0.287, max(5, 14 - level * 3))], 0.91)
    gate.tube([[-0.21, 0, 0.87], [0, 0.02, 1.19], [0.21, 0, 0.89]], 0.012, [1.71, 1.24, 0.91])
    gate.make("trap_door", reed).location = origin + [0, 1.284, 0]
    wall.make("trap", reed)


def cut_ends(log, centres, along, sides):
    """Use the bark's own cross section. Cut back a centimetre of bark at the rim."""
    mantle = np.asarray(log.v).reshape(-1, sides + 1, 3)
    for end, sign in ((0, -1), (-1, 1)):
        centre = centres[end]
        rim = mantle[end, ::sign] - centre
        grain = np.column_stack([rim @ np.cross(UP, along), rim @ UP])
        # Both 1024 squares span half a metre. The dark annulus is the
        # cut bark, a narrow sapwood ring lies just inside it.
        tile = [0.75, 0.75 if end == 0 else 0.25]
        r = np.array([1, 0.96, 0.95, 0.875, 0.51, 0.18])[:, None, None]
        chisel = np.abs(0.005 * np.sin(23 * grain[:, 0]) + 0.003 * np.cos(29 * grain[:, 1]))
        height = (0.012 - chisel[None, :, None] * r) * np.minimum(1, (1 - r) * 20)
        rings = centre + rim * r + sign * along * height
        tint = np.array([0.072, 0.101, 1, 0.78, 0.73, 0.64])[:, None, None]
        log.grid(rings, tint, tile + grain * r)
        first = len(log.v) - sides - 1
        hub = len(log.v)
        log.v.append(centre + 0.012 * sign * along)
        log.uv.append(tile)
        log.c.append([0.61, 0.61, 0.61])
        log.f.extend((first + i, first + i + 1, hub) for i in range(sides))


def block(base, level):
    """Rolled bark lip and an adze-dished face with a separate planar UV island."""
    log = Batch()
    sides = (72, 52, 32, 20)[level]
    a = np.linspace(0, math.tau, sides + 1)
    axis = np.column_stack([np.cos(a), np.sin(a), np.zeros_like(a)])
    flare = 0.018 * np.cos(4 * a + 0.46) + 0.012 * np.sin(7 * a - 1)
    r = 0.186 + 0.005 * np.sin(3 * a) + 0.002 * np.cos(8 * a) + 0.0017 * np.sin(16 * a)
    chips = np.zeros_like(a)
    for angle, width, depth in ((0.34, 0.14, 0.013), (2.6, 0.21, 0.007), (4.2, 0.12, 0.014), (5.76, 0.18, 0.009)):
        chips += depth * np.maximum(0, 1 - np.abs(a - angle) / width)
    lip = 0.41 + 0.003 * np.cos(a - 0.7) + 0.0017 * np.cos(6 * a) - chips
    rows = []
    for radius, height in (
        (r + 0.041 + flare, -0.05),
        (r + 0.033 + flare * 0.9, 0.037 + 0.012 * np.sin(a * 5)),
        (r + 0.017 + flare * 0.48, 0.12),
        (r + 0.005 + flare * 0.19, 0.267),
        (r - 0.4 * chips, lip - 0.023),
        (r - 0.002 - chips, lip - 0.008),
        (r - 0.008 - chips, lip - 0.002),
    ):
        rows.append(base + radius[:, None] * axis + np.outer(np.broadcast_to(height, a.shape), UP))
    bark = np.asarray(rows)
    uv = np.stack(
        np.meshgrid(0.008 + np.abs(a - math.pi) * 0.147, [0.01, 0.15, 0.29, 0.55, 0.77, 0.797, 0.812]), axis=-1
    )
    tint = np.array([0.18, 0.38, 0.66, 0.76, 0.81, 1.04, 1.22])[:, None, None] * [1, 0.81, 0.66]
    log.grid(bark, tint, uv)

    face = [bark[-1]]
    for scale in (0.92, 0.85, 0.71, 0.52, 0.28):
        radius = (r - 0.003 - chips * scale) * scale
        height = 0.402 + (lip - 0.402) * scale**3
        face.append(base + radius[:, None] * axis + np.outer(height, UP))
    xy = np.asarray(face)[..., :2] - base[:2]
    # The bottom-right quarter spans 50 cm. Never interpolate across the bark seam.
    tile = np.array([0.75, 0.25])
    wood = np.array([0.32, 0.97, 0.86, 0.81, 0.73, 0.69])[:, None, None]
    log.grid(face, wood * [1, 0.91, 0.77], tile + xy)
    hub = len(log.v)
    log.v.append(base + UP * 0.402)
    log.uv.append(tile)
    log.c.append([0.67, 0.59, 0.52])
    log.f.extend((i, i + 1, hub) for i in range(hub - sides - 1, hub - 1))
    return log


def build(out, level):
    rng = np.random.default_rng(292)
    nets(out, level, rng)
    trap(out, level, rng)
    brown = material("hewn wood", out, WOOD)
    worn = timber.working_wood(out)
    stool, log = Batch(), Batch()

    def floor(x, y):
        return np.array([x, y, float(plan.ground(x, y))])

    for name, x, y, r, h in [
        ("basket_path", -2.62, 5.06, 0.213, 0.32),
        ("basket_shelter", -3.1, 6.99, 0.265, 0.61),
        ("basket_net", -2.87, 9.27, 0.24, 0.66),
        ("basket_creek", -0.78, 9.7, 0.17, 0.54),
    ]:
        woven, base = Batch(weld=True), floor(x, y)
        basket(woven, base, r, h, level, rng)
        woven.make(name, brown, base)
    p = floor(-2.13, 4.3)
    stool.tube([p + UP * 0.265, p + UP * 0.321], [0.168, 0.162], [1.64, 1.36, 1.14], 23, rough=0.046)
    for a in [0, 2.18, 4.07]:
        stool.tube(
            [p + unit(a) * 0.156 - UP * 0.016, p + unit(a) * 0.091 + UP * 0.291],
            [0.033, 0.041],
            [1.12, 0.85, 0.66],
            8,
            rough=0.067,
        )
    stool.make("stool", brown, p)
    p = floor(*plan.DAD)
    block(p, level).make("trunk", worn, p)
    loose = Batch()
    p = floor(-2.23, 4.77) + UP * 0.136
    along = unit(0.72)
    centres = [p + along * d for d in [-0.37, -0.17, 0.12, 0.48]]
    sides = (40, 32, 24, 16)[level]
    loose.tube(
        centres,
        [0.135, 0.156, 0.159, 0.16],
        [1.2, 0.91, 0.69],
        sides,
        caps=False,
        rough=0.072,
    )
    centre = p + unit(0.72) * 0.055
    loose.uv = list(np.array(loose.uv) * [0.46, 1] + 0.004)
    cut_ends(loose, centres, along, sides)
    loose.make("loose_log", worn, floor(*centre[:2]))
    p = floor(*plan.LOG[:2]) + UP * 0.205
    along = unit(math.radians(plan.LOG[2]))
    t = np.linspace(-1.263, 1.263, 32 if not level else 24)
    wear = sum(np.exp(-(((t - x) / 0.215) ** 2)) for x in (-0.52, 0.46))
    sides = [32, 28, 21, 16][level]
    centres = p + np.outer(t, along)
    log.tube(
        centres,
        0.219 - 0.014 * wear,
        (0.68 + 0.87 * wear[:, None, None]) * [1, 0.84, 0.67],
        sides,
        rough=0.022,
        caps=False,
    )
    log.uv = list(np.array(log.uv) * [0.356, 0.39] + 0.004)
    cut_ends(log, centres, along, sides)
    log.make("log", worn, floor(*plan.LOG[:2]))
