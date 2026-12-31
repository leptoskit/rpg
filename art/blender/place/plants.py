"""Reusable forest edge. A fan, pinnate frond and pleated blade share one cutout."""

import hashlib
import math

import bpy
import numpy as np
from kit import srgb

from . import materials
from .geometry import Batch, link, unit
from .surface import ONE_SIDED

UP = np.array([0.0, 0.0, 1.0])
FAN = (0, 512, 512, 1024)
SPRAY = (0, 256, 256, 512)
BLADE = (512, 192, 704, 680)
FERN = (256, 0, 512, 512)
FROND = (704, 0, 1024, 1024)
ROUGH = {"palm leaflets": 0.30}  # A palm leaflet is waxed, and shines more than a leaf of the forest edge.


def foliage(out, name="backlit leaves", rough=0.43):
    """Leaves that wear the leaf sheet. A name in `surface.ONE_SIDED` is a leaf whose two sides are two
    sheets, back to back: each shows from its own side only, and light passes through both as through one."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = materials.material(name, rough=rough)
    tree = m.node_tree
    n, l = tree.nodes, tree.links
    shader = n["Principled BSDF"]
    tex = n.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(out / "leaves.png"), check_existing=True)
    base = materials.mix(tree, tex.outputs[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    l.new(base, shader.inputs["Base Color"])
    leaf = next(t for t in n if t.type == "BSDF_TRANSLUCENT")
    l.new(base, leaf.inputs[0])
    if name in ONE_SIDED:
        m.use_backface_culling = True
        cutout(tree, n.new("ShaderNodeNewGeometry").outputs["Backfacing"], hide=True)
    else:
        cutout(tree, tex.outputs["Alpha"])
    return m


def cutout(tree, alpha, *, hide=False):
    """Clip the pigment and transmission together, also for shadows. With `hide`, `alpha` says where the
    surface is not there at all, as the back of a one-sided sheet is not."""
    n, l = tree.nodes, tree.links
    clip = n.new("ShaderNodeMath")
    clip.operation = "ROUND"
    l.new(alpha, clip.inputs[0])
    cut = n.new("ShaderNodeMixShader")
    l.new(clip.outputs[0], cut.inputs[0])
    out_socket = n["Material Output"].inputs[0]
    l.new(n.new("ShaderNodeBsdfTransparent").outputs[0], cut.inputs[2 if hide else 1])
    l.new(out_socket.links[0].from_socket, cut.inputs[1 if hide else 2])
    l.new(cut.outputs[0], out_socket)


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


def crown(b, g, base, size, rng, level, hero=False, spread=1, forest=False, twigs=True, mango=False):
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
            sprays = ([8, 7, 5, 4] if hero else [8, 6, 4, 3])[level]
            if mango:
                sprays += (4, 4, 2, 1)[level]
            for k in range(sprays):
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
                cell = FAN if hero or forest else SPRAY
                tilt = rng.uniform(-0.84, 1.03)
                if mango:
                    cell_x, cell_y = ((k + j) % 2) * 256, 512 + ((i + k // 2) % 2) * 256
                    cell = (cell_x, cell_y, cell_x + 256, cell_y + 256)
                    # Normalise the long axis after tilting the whole twig.
                    length = (0.48 + 0.037 * math.sin(i + 2 * j + k)) / math.hypot(1, tilt)
                fan(g, p, angle, length, tilt, color, cell)


def palm(level, seed):
    layout = np.random.default_rng(seed)
    b, g, fruit = Batch(), Batch(), Batch()
    top = np.array([-0.18, 0.17, 8.5])
    t = np.linspace(-0.04, 1, 48 // (level + 1))
    stem = t[:, None] * top + np.sin(t[:, None] * 4) * [0.038, 0.034, 0]
    b.tube(
        stem,
        0.215 + 0.108 * np.exp(-t * 11) + 0.022 * np.cos(t * 32),
        [0.265, 0.273, 0.247],
        14 - 3 * level,
        0.69,
        rough=0.042,
    )
    for i in range([127, 94, 48, 0][level]):
        a = unit(i * 2.4)
        h = 0.976 - 0.944 * i / [127, 94, 48, 1][level]
        p = top * h
        b.tube(
            [p + 0.135 * a, p + a * (0.273 + 0.078 * h**4) + UP * (0.128 + 0.113 * h**8)],
            [0.122, 0.068],
            [0.227, 0.201, 0.174],
            4,
            caps=False,
        )
    for i in range([24, 21, 17, 12][level]):
        a = 2.4 * i
        rng = np.random.default_rng([seed, i])
        f = ((i * 17) % 41) / 41
        rise = 3.06 - 5.83 * f + layout.uniform(-0.32, 0.32)
        reach = layout.uniform(3.58, 4.46) * (0.48 + 0.62 * math.sin(f * 2.76))
        t = np.linspace(0, 1, [20, 12, 8, 5][level])
        axis, side = unit(a), unit(a + math.pi / 2)
        path = top + np.outer(t, axis) * reach + np.outer(t * rise + t * (1 - t) * 5.82, UP)
        path += np.outer(t * t, side) * layout.uniform(-0.33, 0.33)
        if level < 3:
            b.tube(path, np.linspace(0.066, 0.008, len(t)), [0.396, 0.352, 0.126], 5 if level == 0 else 3, caps=False)
        color = np.array([0.269, 0.362, 0.281]) * rng.uniform(0.54, 1.21)
        if level <= 1:
            # Two ranks of irregular, drooping pinnae on each side.
            pairs = 97 if level == 0 else 30
            for j in range(pairs):
                k = 0.108 + 0.89 * j / (pairs - 1)
                p = (
                    top
                    + k * reach * axis
                    + UP * (k * rise + k * (1 - k) * 5.82)
                    + (path[-1] - top - reach * axis - UP * rise) * k * k
                )
                for sign in (-1, 1):
                    length = (0.83 - 0.49 * k**3) * rng.uniform(0.73, 1.09)
                    shoulder = sign * side * length * 0.77 + axis * (0.09 + 0.17 * k)
                    mid = p + shoulder * 0.69 + UP * (0.115 * (j % 2) - 0.03)
                    tip = p + shoulder - UP * length * rng.uniform(0.36, 1.02)
                    w = (
                        (axis * (1 - 0.43 * k) + side * (-sign * 0.23 * k) - UP * k * 0.89)
                        * rng.uniform(0.012, 0.026)
                        * (1 if level == 0 else 2.02)
                    )
                    g.grid(
                        [[p - w, p + w], [mid - w, mid + w], [tip - 0.06 * w, tip + 0.06 * w]], color, uv(BLADE, 2, 3)
                    )
        # A second rank of folded leaflets grows closer to the rachis.
        # In the distance that rank carries the whole frond.
        if level < 2:
            fold = path[::2] if level == 0 else path
            g.grid(
                [[p + sign * side * 0.54 - UP * (0.39 * abs(sign)) for sign in (-1, 0, 1)] for p in fold],
                color,
                uv(FROND, 3, len(fold)),
            )
        else:
            width = 0.85 + 0.09 * level
            g.grid(
                [[p + sign * width * side - UP * abs(sign) * 0.64 for sign in [-1, 0, 1]] for p in path],
                color,
                uv(FROND, 3, len(t)),
            )
    # A few old fronds are still attached below the fruit.
    dry = np.random.default_rng(seed + 305)
    for i in range([4, 4, 3, 2][level]):
        angle = i * 2.4 + dry.uniform(-0.42, 0.42)
        axis, side = unit(angle), unit(angle + math.pi / 2)
        span = dry.uniform(0.62, 1.41)
        drop = dry.uniform(1.7, 3.6)
        stop = (0.77, 0.58, 0.92, 0.66)[i]
        t = np.linspace(0, stop, 8 - level)
        spine = top + np.outer(0.18 + t * (2.9 - 1.84 * t) * span, axis) - np.outer(0.34 + drop * t**1.39, UP)
        spine += np.outer(t**2 * dry.uniform(-0.63, 0.63), side)
        b.tube(spine, 0.036 * (1.03 - 0.88 * t), [0.63, 0.38, 0.21], 4, caps=False)
        for hand in (-1, 1):
            edge = spine + np.outer(0.29 + 0.34 * np.sin(math.pi * t), hand * side) - np.outer(t * 0.42, UP)
            edge += np.outer(dry.uniform(-0.13, 0.16, len(t)), axis)
            coords = uv(FROND, 3, len(t))[:, :2].copy()
            coords[:, :, 0] = coords[:, ::-1, 0]
            coords[:, :, 1] *= stop
            g.grid(np.stack((spine, edge), axis=1), np.array([0.49, 0.226, 0.132]) * dry.uniform(0.57, 1.21), coords)
    rng = np.random.default_rng(seed + 411)
    for i in range([155, 64, 41, 16][level]):
        a = 2.4 * i
        h = (i + 0.5) / [155, 64, 41, 16][level]
        p = top + [0.34, -0.34, -0.99] + UP * 0.76 * h + unit(a) * (0.31 * math.sin(h * math.pi) ** 0.5)
        r = [0.058, 0.083, 0.089, 0.127][level]
        fruit.tube(
            [p - 0.038 * UP, p, p + 0.04 * UP],
            [r * 0.44, r, 0.43 * r],
            srgb(rng.choice(["ec6416", "b43309", "f79912", "ac2409"])),
            5,
        )
    return b, g, fruit


def rosette(g, p, size, seed, level):
    rng = np.random.default_rng(seed)
    for i in range([14, 11, 8, 5][level]):
        a = i * 2.4
        n = [9, 6, 4, 2][level]
        t = np.linspace(0, 1, n)
        length = size * rng.uniform(0.77, 1.34)
        reach = unit(a) * length * (0.92 - 0.048 * i)
        path = p + np.outer(t, reach) + np.outer(t * (1 - t) * 1.29 + t * (0.074 * i - 0.032), UP) * length
        side = unit(a + 1.57) * length * rng.uniform(0.078, 0.159)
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


FRUIT = np.array([0.16, -0.17, 7.89])


def fingerprint(mesh):
    """What a mesh is, whatever it is called: its corners, everything stored on it, and what it wears."""
    found = hashlib.sha256(repr([m.name for m in mesh.materials]).encode())
    corners = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", corners)
    sizes = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", sizes)
    found.update(corners.tobytes() + sizes.tobytes())
    for attribute in sorted(mesh.attributes, key=lambda a: a.name):
        if attribute.is_internal or not len(attribute.data):
            continue
        field = next(name for name in ("vector", "color", "value") if hasattr(attribute.data[0], name))
        values = np.empty(len(attribute.data) * np.size(getattr(attribute.data[0], field)), np.float32)
        attribute.data.foreach_get(field, values)
        found.update(f"{attribute.name} {attribute.domain} {attribute.data_type}".encode() + values.tobytes())
    return found.digest()


class Grove:
    """Build once per species and seed. Place the same mesh on any bank."""

    def __init__(self, out, level, *, bark=None):
        self.bark = bark or materials.material("forest bark", out, materials.BARK, smooth_bark=True)
        self.out = out
        self.green = foliage(out)
        self.fruit = materials.material("oil fruit", rough=0.36)
        self.level = level
        self.cache = {}
        self.meshes = {}

    def put(self, species, name, base, seed=41, scale=1, turn=0, distance=0, *, bark=None):
        """`bark` is what this species wears, if not the grove's. A species may say where its `fruit` hangs,
        and what its leaves `wear` at a level."""
        level = min(3, self.level + distance)
        key = species, seed, level
        hang = getattr(species, "fruit", FRUIT)
        if key not in self.cache:
            parts = species(level, seed)
            templates = []
            wear = getattr(species, "wear", lambda level: None)(level)
            green = foliage(self.out, wear, ROUGH[wear]) if wear else self.green
            for index, (batch, mat) in enumerate(zip(parts, (bark or self.bark, green, self.fruit))):
                label = f"{species.__name__}_{seed}_{level}_{index}"
                o = batch.make(label, mat, hang if index == 2 else None)
                # Two species may come out the same in one part: two palms that keep the same leaves, each on
                # a stem with its own shaded side. The same mesh under two names would be stored twice.
                made = o.data
                data = self.meshes.setdefault(fingerprint(made), made)
                templates.append(data)
                bpy.data.objects.remove(o, do_unlink=True)
                if data is not made:
                    bpy.data.meshes.remove(made)
            self.cache[key] = templates
        for i, data in enumerate(self.cache[key]):
            o = link(name + ("_stem", "_leaves", "_fruit")[i], data)
            o.location = base
            o.rotation_euler.z = turn
            o.scale = (scale,) * 3
            if i == 2:
                o.location = base + scale * (unit(turn) * hang[0] + unit(turn + math.pi / 2) * hang[1] + UP * hang[2])
            if i == 1:
                if "wind" not in data.uv_layers:
                    wind(o)
                o["wind"] = "bend_phase"
