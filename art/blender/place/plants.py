"""Reusable forest edge. A fan, pinnate frond and pleated blade share one cutout."""

import math

import bpy
import numpy as np
from kit import srgb

from . import materials
from .geometry import Batch, link, unit

UP = np.array([0.0, 0.0, 1.0])
# The tree already has its own trunk. Start the cutout at the first fork.
THICKET = (0, 36, 256, 256)
FAN = (0, 512, 512, 1024)
SPRAY = (0, 256, 256, 512)
BLADE = (512, 192, 704, 680)
FERN = (256, 0, 512, 512)
FROND = (704, 0, 1024, 1024)


def foliage(out):
    if "backlit leaves" in bpy.data.materials:
        return bpy.data.materials["backlit leaves"]
    m = materials.material("backlit leaves", rough=0.43)
    tree = m.node_tree
    n, l = tree.nodes, tree.links
    shader = n["Principled BSDF"]
    tex = n.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(out / "leaves.png"), check_existing=True)
    base = materials.mix(tree, tex.outputs[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    l.new(base, shader.inputs["Base Color"])
    leaf = next(t for t in n if t.type == "BSDF_TRANSLUCENT")
    l.new(base, leaf.inputs[0])
    clip = n.new("ShaderNodeMath")
    clip.operation = "ROUND"
    l.new(tex.outputs["Alpha"], clip.inputs[0])
    cut = n.new("ShaderNodeMixShader")
    l.new(clip.outputs[0], cut.inputs[0])
    l.new(n.new("ShaderNodeBsdfTransparent").outputs[0], cut.inputs[1])
    out_socket = n["Material Output"].inputs[0]
    l.new(out_socket.links[0].from_socket, cut.inputs[2])
    l.new(cut.outputs[0], out_socket)
    return m


def wind(obj):
    """UV1 has bend in metres and phase in turns. The soil line stays still."""
    data = obj.data
    p = np.empty(len(data.vertices) * 3, np.float32)
    data.vertices.foreach_get("co", p)
    x, y, z = p.reshape(-1, 3).T
    bend = np.minimum(0.19, np.maximum(0, z) * 0.023)
    phase = (0.61 * x + 0.24 * y + 0.031 * z) % 1
    ids = np.empty(len(data.loops), np.int32)
    data.loops.foreach_get("vertex_index", ids)
    uv = data.uv_layers.new(name="wind")
    uv.data.foreach_set("uv", np.stack((bend, 1 - phase), axis=-1)[ids].ravel())
    data.uv_layers.active_index = 0
    obj["wind"] = "bend_phase"
    return obj


def uv(cell, n, m):
    x, y, r, t = cell
    return np.stack(np.meshgrid(np.linspace(x + 0.5, r - 0.5, n), np.linspace(y + 0.5, t - 0.5, m)), -1) / 1024


def fan(batch, p, angle, length, tilt, tint, cell=FAN):
    u = unit(angle + 1.571) * length * 0.5
    v = (unit(angle) + UP * tilt) * length
    batch.grid([[p - u, p + u], [p + v - u, p + v + u]], tint, uv(cell, 2, 2))


def crown(b, g, base, size, rng, level, hero=False, spread=1, forest=False, twigs=True):
    """Clusters grow on the ends of real forks, leaving holes between them."""
    count = ([18, 15, 11, 8] if hero else [12, 10, 8, 6])[level]
    per = ([17, 13, 9, 5] if hero else [10, 7, 5, 3])[level]
    # A vertical leader carries the forks above the end of the parent limb.
    b.tube([base, base + UP * size * 0.64], [size * 0.024, size * 0.006], [0.63, 0.54, 0.38], 4, caps=False)
    for i in range(count):
        a = i * 2.4 + rng.uniform(-0.25, 0.25)
        joint = base + UP * size * (0.08 + 0.56 * i / count)
        span = size * rng.uniform(0.56, 1.12)
        tip = joint + span * unit(a) + size * UP * rng.uniform(0.17, 0.58)
        middle = (joint + tip) / 2 + unit(a + 1.3) * size * 0.084 + UP * size * 0.07
        b.tube(
            [joint, middle, tip],
            np.array([0.044, 0.025, 0.009]) * size * (0.46 if forest else 1),
            [0.72, 0.64, 0.48],
            [10, 7, 5, 4][level] if twigs else 3,
            0.6,
            caps=twigs,
            rough=0.06,
        )
        for j in range(per):
            side = j * 2.4 + a
            start = middle + (tip - middle) * rng.uniform(-0.34, 1.12)
            fork = start + size * (unit(side) * rng.uniform(0.15, 0.42) + UP * rng.uniform(-0.24, 0.31))
            if twigs:
                b.tube([start, fork], [0.011 * size, 0.002 * size], [0.68, 0.63, 0.46], 4, 0.65, caps=False)
            elif forest and level < 3:
                # Keep the silhouette connected in L1 with a tapered twig.
                half = unit(side + math.pi / 2) * size * 0.008
                b.grid([[start - half, start + half], [fork - half * 0.24, fork + half * 0.24]], [0.68, 0.63, 0.46])
            for k in range(([8, 7, 5, 4] if hero else [8, 6, 4, 3])[level]):
                angle = side + k * 2.4
                length = (
                    spread
                    * (size * ([0.060, 0.081, 0.115, 0.176] if hero else [0.193, 0.27, 0.36, 0.55])[level])
                    * rng.uniform(0.7, 1.26)
                )
                # Neighbouring petioles share a fork. A crown has dense
                # clumps, with daylight between them.
                cluster = 0.16 if forest else 0.38
                p = fork + cluster * length * (unit(angle) * rng.uniform(0.03, 0.46) + UP * rng.uniform(-0.32, 0.41))
                color = np.array([0.49, 0.61, 0.41]) * rng.uniform(0.48, 1.37)
                if forest:
                    color = 0.67 * color * [0.4, 0.47, 0.51] + np.array([0.069, 0.092, 0.083])
                cell = THICKET if forest and length > 1.6 else FAN if hero or forest else SPRAY
                fan(g, p, angle, length, rng.uniform(-0.84, 1.03), color, cell)


def tree(level, seed):
    rng = np.random.default_rng(seed)
    b, g = Batch(), Batch()
    height = rng.uniform(5.0, 8.0)
    base = np.array([rng.uniform(-0.9, 0.9), 0, height])
    if level == 3:
        # The upper end is inside the foliage and the foot is buried.
        b.tube([[0, 0, -0.34], base * 0.48, base + UP * 3], [0.36, 0.175, 0.056], [0.71, 0.65, 0.53], 4, caps=False)
        # Three intersecting groups of sprays, visible from every bearing.
        for i in range(3):
            h = unit(i * math.pi / 3) * 4.67
            mid = base - UP * 1.6 + unit(2.4 * i) * 0.86
            g.grid(
                [[mid - h, mid + h], [mid - h + UP * 8.4, mid + h + UP * 8.4]], [0.21, 0.29, 0.18], uv(THICKET, 2, 2)
            )
    else:
        b.tube(
            [[0, 0, -0.34], [0.11, 0.17, 0.52], base * 0.48, base, base + UP * 3],
            [0.41, 0.26, 0.175, 0.114, 0.056],
            [0.71, 0.65, 0.53],
            9 - level,
            0.56,
            rough=0.09,
        )
        crown(b, g, base, 5.41, rng, level, spread=0.692, forest=True)
    return b, g


def palm(level, seed):
    rng = np.random.default_rng(seed)
    b, g, fruit = Batch(), Batch(), Batch()
    top = np.array([-0.18, 0.17, 8.5])
    t = np.linspace(-0.04, 1, 48 // (level + 1))
    stem = t[:, None] * top + np.sin(t[:, None] * 4) * [0.17, 0.15, 0]
    b.tube(
        stem,
        0.215 + 0.108 * np.exp(-t * 11) + 0.022 * np.cos(t * 32),
        [0.94, 0.81, 0.59],
        14 - 3 * level,
        0.69,
        rough=0.042,
    )
    for i in range(76 // (level + 1) if level < 3 else 0):
        a = unit(i * 2.4)
        p = top - UP * (0.029 * i * (level + 1) + 0.2)
        b.tube([p + 0.13 * a, p + 0.32 * a + UP * 0.19], [0.14, 0.075], [0.72, 0.49, 0.25], 5)
    for i in range([41, 32, 24, 15][level]):
        a = 2.4 * i
        f = i / [41, 32, 24, 15][level]
        rise = 2.93 - 5.18 * f + rng.uniform(-0.32, 0.32)
        reach = rng.uniform(3.6, 4.65) * (0.57 + 0.43 * math.sin(f * 2.76))
        t = np.linspace(0, 1, [20, 12, 8, 5][level])
        axis, side = unit(a), unit(a + math.pi / 2)
        path = top + np.outer(t, axis) * reach + np.outer(t * rise + t * (1 - t) * 5.82, UP)
        path += np.outer(t * t, side) * rng.uniform(-0.33, 0.33)
        if level < 3:
            b.tube(path, np.linspace(0.066, 0.008, len(t)), [0.8, 0.69, 0.33], 5 if level == 0 else 3, caps=False)
        color = np.array([0.36, 0.48, 0.51]) * rng.uniform(0.54, 1.21)
        if level <= 1:
            # Two ranks of irregular, drooping pinnae on each side.
            pairs = 102 if level == 0 else 36
            for j in range(pairs):
                k = 0.085 + 0.905 * j / pairs
                p = (
                    top
                    + k * reach * axis
                    + UP * (k * rise + k * (1 - k) * 5.82)
                    + (path[-1] - top - reach * axis - UP * rise) * k * k
                )
                for sign in (-1, 1):
                    length = (0.98 - 0.57 * k**3) * rng.uniform(0.73, 1.09)
                    shoulder = sign * side * length * 0.59 + axis * (0.14 + 0.25 * k)
                    mid = p + shoulder * 0.69 + UP * (0.115 * (j % 2) - 0.03)
                    tip = p + shoulder - UP * length * rng.uniform(0.54, 0.96)
                    w = axis * rng.uniform(0.012, 0.026) * (1 if level == 0 else 2.02)
                    g.grid(
                        [[p - w, p + w], [mid - w, mid + w], [tip - 0.06 * w, tip + 0.06 * w]], color, uv(BLADE, 2, 3)
                    )
        else:
            width = 0.85 + 0.09 * level
            g.grid(
                [[p + sign * width * side - UP * abs(sign) * 0.64 for sign in [-1, 0, 1]] for p in path],
                color,
                uv(FROND, 3, len(t)),
            )
    # Old fronds hang from separate heels. Some have lost their tips
    # or an entire rank of leaflets. Leave the gaps open to the light.
    dry = np.random.default_rng(seed + 305)
    for i in range([8, 7, 5, 3][level]):
        angle = i * 2.4 + dry.uniform(-0.42, 0.42)
        axis, side = unit(angle), unit(angle + math.pi / 2)
        span = dry.uniform(0.57, 1.5)
        drop = dry.uniform(1.7, 3.6)
        stop = (1, 0.31, 0.73, 0.48, 1, 0.93, 0.28, 0.61)[i]
        t = np.linspace(0, stop, 8 - level)
        spine = top + np.outer(0.18 + t * (2.9 - 1.84 * t) * span, axis) - np.outer(0.34 + drop * t**1.39, UP)
        spine += np.outer(t**2 * dry.uniform(-0.63, 0.63), side)
        b.tube(spine, 0.036 * (1.03 - 0.88 * t), [0.63, 0.38, 0.21], 4, caps=False)
        for hand in (-1, 1):
            if i == 6 or (i in (1, 3, 5) and hand > 0):
                continue
            edge = spine + np.outer(0.29 + 0.34 * np.sin(math.pi * t), hand * side) - np.outer(t * 0.42, UP)
            edge += np.outer(dry.uniform(-0.13, 0.16, len(t)), axis)
            coords = uv(FROND, 3, len(t))[:, :2].copy()
            coords[:, :, 0] = coords[:, ::-1, 0]
            coords[:, :, 1] *= stop
            g.grid(np.stack((spine, edge), axis=1), np.array([0.49, 0.226, 0.132]) * dry.uniform(0.57, 1.21), coords)
    for i in range([180, 90, 45, 16][level]):
        a = 2.4 * i
        h = (i + 0.5) / [180, 90, 45, 16][level]
        p = top + [0.28, -0.24, -0.85] + UP * 0.65 * h + unit(a) * (0.24 * math.sin(h * math.pi) ** 0.5)
        r = [0.042, 0.057, 0.076, 0.108][level]
        fruit.tube(
            [p - 0.038 * UP, p, p + 0.04 * UP],
            [r * 0.44, r, 0.43 * r],
            srgb(rng.choice(["c86715", "8d3514", "ee8827", "5f1b0e"])),
            5,
        )
    return b, g, fruit


def rosette(g, p, size, seed, level):
    rng = np.random.default_rng(seed)
    for i in range([14, 11, 8, 5][level]):
        a = i * 2.4
        n = [9, 6, 4, 2][level]
        t = np.linspace(0, 1, n)
        length = size * rng.uniform(0.63, 1.19)
        reach = unit(a) * length * (0.92 - 0.048 * i)
        path = p + np.outer(t, reach) + np.outer(t * (1 - t) * 1.29 + t * (0.074 * i - 0.032), UP) * length
        side = unit(a + 1.57) * length * rng.uniform(0.129, 0.241)
        path += np.outer(t * t, side) * rng.uniform(-0.98, 0.98)
        # A blade twists about its rib. A few have torn margins or a dead tip.
        angle = rng.uniform(-1.1, 1.1) * t + rng.uniform(-0.42, 0.42)
        side = np.outer(np.cos(angle), side) + np.outer(np.sin(angle), UP) * np.linalg.norm(side)
        rise = (0.063 + 0.067 * np.sin(4.1 * t + a)) * length
        rows = np.stack([path - side + np.outer(rise, UP), path, path + side + np.outer(rise, UP)], axis=1)
        colour = np.broadcast_to(rng.uniform(0.49, 1.09) * np.array([0.62, 0.82, 0.74]), rows.shape).copy()
        colour *= 0.62 + t[:, None, None] * 0.48
        if n > 3 and i % 3:
            k, edge = rng.integers(1, n - 1), 2 * (i % 2)
            rows[k, edge] += (path[k] - rows[k, edge]) * rng.uniform(0.26, 0.86)
            colour[k, edge] *= [1.21, 0.47, 0.37]
        if i % 5 == 3:
            colour[-1] *= [1.35, 0.43, 0.34]
        g.grid(rows, colour, uv(FERN if i % 4 == 0 else BLADE, 3, n))


def vine(b, g, p, size, seed, level, support=None):
    rng = np.random.default_rng(seed)
    n = [31, 22, 13, 7][level]
    t = np.linspace(0, 1, n)
    path = p + np.stack((0.12 * np.sin(t * 11), 0.058 * np.sin(t * 17), size * t), -1)
    if support is not None:
        path = np.array([support(q) for q in path])
    b.tube(path, 0.013, [0.67, 0.55, 0.35], 5)
    for i, q in enumerate(path):
        a = i * 2.4
        length = rng.choice([0.084, 0.119, 0.159, 0.205]) * rng.uniform(0.86, 1.1)
        side = unit(a + math.pi / 2)
        tip = unit(a) * length + UP * length * rng.uniform(-0.5, 1.1)
        tilt = side + UP * rng.uniform(-0.64, 0.64)
        rows = []
        for v in np.linspace(0, 1, [7, 5, 4, 3][level]):
            mid = q + tip * v + UP * length * (v - v * v) * 0.61
            width = length * (0.06 + 0.26 * math.sin(v * math.pi)) * (1 - v**5)
            rows.append([mid + tilt * width * k + UP * 0.24 * abs(k) * width for k in [-1, 0, 1]])
        g.grid(rows, np.array([0.61, 0.86, 0.39]) * rng.uniform(0.63, 1.19), uv(BLADE, 3, len(rows)))


FRUIT = np.array([0.10, -0.07, 7.975])


class Grove:
    """Build once per species and seed. Place the same mesh on any bank."""

    def __init__(self, out, level):
        self.bark = materials.material("forest bark", out, materials.BARK, smooth_bark=True)
        self.green = foliage(out)
        self.fruit = materials.material("oil fruit", rough=0.36)
        self.level = level
        self.cache = {}

    def put(self, species, name, base, seed=41, scale=1, turn=0, distance=0):
        level = min(3, self.level + distance)
        key = species, seed, level
        if key not in self.cache:
            parts = species(level, seed)
            templates = []
            for index, (batch, mat) in enumerate(zip(parts, (self.bark, self.green, self.fruit))):
                label = f"{species.__name__}_{seed}_{level}_{index}"
                o = batch.make(label, mat, FRUIT if index == 2 else None)
                templates.append(o.data)
                bpy.data.objects.remove(o, do_unlink=True)
            self.cache[key] = templates
        for i, data in enumerate(self.cache[key]):
            o = link(name + ("_stem", "_leaves", "_fruit")[i], data)
            o.location = base
            o.rotation_euler.z = turn
            o.scale = (scale,) * 3
            if i == 2:
                o.location = base + scale * (
                    unit(turn) * FRUIT[0] + unit(turn + math.pi / 2) * FRUIT[1] + UP * FRUIT[2]
                )
            if i == 1:
                if "wind" not in data.uv_layers:
                    wind(o)
                o["wind"] = "bend_phase"
