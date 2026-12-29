"""The swept yard. Mask order and orientation match the tidal bed."""

import json
import math

import bpy
import numpy as np
import plan
from kit import noise, smoothstep, srgb
from place import materials
from place.earth import LAYERS, png, press, repeat, tiles_mesh
from place.geometry import Batch, unit
from place.surface import GROUND_RESPONSE
from woodland.stand import rise

ORIGIN = (-12, -32)
SHAPE = (6, 10)
GROUND = {"mask": "square_mask.ktx2", "origin_xz": [-12, 32], "size_m": 40, "layers": LAYERS, **GROUND_RESPONSE}
PRINTS = [
    (-7.41 + i * 0.18 + 0.079 * (-1) ** i, -24.83 + i * 0.41, 1.21 + 0.12 * (-1) ** i, (-1) ** i, 0.91, 0.49)
    for i in range(9)
]
PRINTS.extend([(-5.5 + 0.32 * i, -4.22 + 0.112 * (-1) ** i, 0.08, (-1) ** i, 0.8, 0.32) for i in range(6)])


def tile(i, j):
    return "square_ground" if (i, j) == (1, 2) else f"square_ground_{i}_{j}"


def marks(x, y):
    depth = press(x, y, plan.grade(x, y), PRINTS)
    # A broom held at an angle, each stroke interrupted by the next one.
    for i in range(10):
        px, py = -8.6 + 0.48 * i, -23.9 + 0.93 * i
        near = (abs(x - px) < 1.23) & (abs(y - py) < 1.22)
        u, v = x[near] - px, y[near] - py
        radius = np.hypot(u, v) + 0.014 * np.sin(8 * u + 2 * i)
        arc = smoothstep(0.64, 0.21, abs(radius - 0.77)) * smoothstep(0.05, 0.44, u)
        depth[near] += (
            0.0013 * arc * (0.72 * np.sin(364 * radius) + 0.4 * np.sin(272 * radius + i) + 0.34 * np.sin(111 * radius))
        )
    return depth


def surface(x, y):
    p = np.column_stack((x, y, np.zeros_like(x)))
    patch = noise(p, 0.42, 56)
    rough = noise(p, 2.4, 80)
    root = smoothstep(6.7, 2.9, np.hypot(x, y + 24) + 0.67 * patch)
    road = smoothstep(4.5, 1.45, abs(x + 0.33 * (-y) + 0.22 + patch))
    wear = np.clip(road * 0.57 + 0.13 * rough + 0.18 * patch + 0.18, 0, 1) * (1 - root)
    dust = smoothstep(1.47, 0.12, abs(abs(x + 0.32 * (-y)) - 4.6) + 0.41 * rough)
    wet = 0.13 + 0.33 * root + 0.09 * patch + 0.04 * rough
    return wet.clip(0, 1), 0.2 * root, wear, dust, patch, rough


def bake(out):
    materials.prepare(out, clay_tint=(0.83, 0.566, 0.414))
    repeat(out)
    q = (np.arange(2048) + 0.5) * 40 / 2048
    mask = np.zeros((2048, 2048, 4), np.float32)
    for k in range(0, 2048, 128):
        x, y = np.meshgrid(q - 12, q[k : k + 128] - 32)
        x, y = x.ravel(), y.ravel()
        wet, silt, wear, *_ = surface(x, y)
        wear = np.maximum(wear, smoothstep(0.0008, 0.004, marks(x, y)))
        mask[k : k + 128, :, :3] = np.stack((wet, silt, wear), axis=-1).reshape(128, 2048, 3)
    png(out / "square_mask.png", mask)
    folder = out / "terrain"
    folder.mkdir(exist_ok=True)
    tiles = []
    for i, j in np.ndindex(SHAPE):
        x, y = -12 + 4 * i, -32 + 4 * j
        size = 1024 if (i, j) in [(1, 1), (1, 2), (2, 2), (1, 6), (1, 7)] else 256
        step = 4 / size
        s = (np.arange(-1, size + 1) + 0.5) * step
        a, b = np.meshgrid(x + s, y + s)
        depth = marks(a.ravel(), b.ravel()).reshape(a.shape)
        dy, dx = np.gradient(depth, step)
        normal = np.stack((dx, dy, np.ones_like(dx)), axis=-1)
        normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
        name = tile(i, j)
        file = folder / f"{name}_normal.png"
        png(file, (0.5 + 0.5 * normal)[-2:0:-1, 1:-1])
        tiles.append({"node": name, "origin_xz": [x, -y], "size": size, "normal": str(file.relative_to(out))})
    (out / "ground.json").write_text(json.dumps({**GROUND, "width_m": 4, "tiles": tiles}, indent=2) + "\n")
    print("Baked", len(tiles), "tile normals. Mask ranges", mask.min((0, 1)), mask.max((0, 1)), flush=True)


def build(out, level):
    n = [34, 15, 14, 8][level]
    x, y = np.meshgrid(np.linspace(-12, 12, 6 * n + 1), np.linspace(-32, 8, 10 * n + 1))
    indices = np.arange(x.size).reshape(x.shape)
    v = indices[:-1, :-1].ravel()
    w = x.shape[1]
    faces = np.concatenate((np.column_stack([v, v + 1, v + w + 1]), np.column_stack([v, v + w + 1, v + w])))
    x, y = x.ravel(), y.ravel()
    wet, silt, wear, dust, patch, rough = surface(x, y)
    depth = marks(x, y)
    p = np.column_stack([x, y, plan.ground(x, y) - depth])
    uv = p[:, :2] / 2 + 0.128 * np.stack((noise(p, 0.47, 50), noise(p, 0.58, 18)), axis=-1)
    tint = np.array([0.84, 0.48, 0.36]) * (1 + 0.13 * patch + 0.104 * rough)[:, None] + np.outer(
        dust, [0.08, 0.21, 0.26]
    )
    mat = materials.material("swept laterite", out, materials.CLAY)
    tiles_mesh(p, faces, uv, tint.clip(0.15, 1), np.stack((wet, silt, wear), -1), mat, tile, ORIGIN, SHAPE)
    for entry in json.loads((out / "ground.json").read_text())["tiles"]:
        # Lay the fine strokes over the scan in the same tangent frame as the export.
        obj = bpy.data.objects[entry["node"]]
        m = obj.data.materials[0] = mat.copy()
        tree = m.node_tree
        n, l = tree.nodes, tree.links
        detail = n.new("ShaderNodeTexImage")
        detail.image = bpy.data.images.load(str(out / entry["normal"]), check_existing=True)
        detail.image.colorspace_settings.name = "Non-Color"
        coord = n.new("ShaderNodeUVMap")
        coord.uv_map = "tile"
        l.new(coord.outputs[0], detail.inputs[0])
        normal = next(node for node in n if node.type == "NORMAL_MAP")
        color = normal.inputs["Color"]
        combined = materials.mix(tree, color.links[0].from_socket, detail.outputs[0], 1, "LINEAR_LIGHT")
        l.new(combined, color)

    # Keep the four grids on one lattice so the bank cannot split.
    # Beyond the road its slope changes little over eight metres.
    def lattice(a, b):
        return [v for v in range(a, b + 1, 4) if abs(v) <= 36 or (abs(v) - 36) % 8 == 0]

    verge = Batch()
    for x0, x1, y0, y1 in [(-132, -12, -140, 140), (12, 132, -140, 140), (-12, 12, 8, 140), (-12, 12, -140, -32)]:
        x, y = np.meshgrid(lattice(x0, x1), lattice(y0, y1))
        # Decaying leaves replace swept clay beyond the apron. Follow the
        # footpath out between the compounds before the last turn.
        distance = np.maximum(abs(x) - 12, abs(y + 12) - 20)
        road = smoothstep(9, 4, abs(x - 0.55 * (y + 10))) * smoothstep(5, 14, y) * smoothstep(63, 36, y)
        organic = smoothstep(0, 6, distance) * (1 - road)
        tint = [0.56, 0.32, 0.24] + organic[:, :, None] * np.array([-0.526, -0.285, -0.216])
        verge.grid(np.stack((x, y, plan.grade(x, y) + rise(x, y) - 0.042), -1), tint, np.stack((x / 2, y / 2), -1))
    verge.make("outer yard", mat)
    scatter(level)


def scatter(level):
    rng = np.random.default_rng(77)
    litter = materials.material("dry litter", rough=0.71)
    for name, origin, count, spread in [
        ("litter_open", [-5, -18], 109, [3.8, 7]),
        ("litter_root", [-3.14, -24.19], 1590, [1.49, 1.67]),
        ("litter_west", [-10.42, -24.1], 569, [1.18, 3.2]),
    ]:
        b = Batch()
        points = rng.normal(origin, spread, (count, 2))
        z = plan.ground(*points.T)
        for (x, y), h in list(zip(points, z))[: count // (level + 1)]:
            a = rng.uniform(0, 6.28)
            length = 0.025 + 0.108 * rng.random() ** 1.85
            width = length * rng.uniform(0.085, 0.184)
            d, side = unit(a), unit(a + math.pi / 2)
            color = srgb(rng.choice(["c88042", "d4ae67", "b77438", "ac7337", "a26028", "b99c55", "cc9136"]))
            fragment = rng.uniform(0.46, 0.92) if rng.random() < 0.63 else 1
            curl = rng.uniform(-0.043, 0.19)
            p = np.array([x, y, h + rng.uniform(0.001, 0.006)])
            rows = []
            for t in np.linspace(0, fragment, [6, 4, 3, 2][level]):
                c = p + d * length * t + plan.UP * length * (0.027 * math.sin(t * 5 + a) + curl * t**3)
                w = width * (0.048 + math.sin(t * math.pi) ** 0.69)
                twist = side + plan.UP * (0.39 * math.sin(4.6 * t + a))
                rows.append([c - w * twist + 0.22 * w * plan.UP, c, c + 0.87 * w * twist + 0.17 * w * plan.UP])
            # Face the open blade upwards. A pale midrib survives at distance.
            b.grid(np.asarray(rows)[:, ::-1], color * np.array([0.81, 1.45, 0.93])[:, None])
        b.make(name, litter, [*origin, float(plan.ground(*origin))])
    b = Batch()
    xy = rng.uniform([-12, -30], [8, -3], (5100 // (level + 1), 2))
    for (x, y), z in zip(xy, plan.ground(*xy.T)):
        r = rng.uniform(0.003, 0.022)
        p = np.array([x, y, z - 0.003])
        a = rng.random() * 6.28
        base = [p + r * unit(a + j * 2.094) for j in range(3)]
        i = len(b.v)
        b.v.extend([*base, p + r * 0.67 * plan.UP])
        b.c.extend([srgb("b0754a") * rng.uniform(0.37, 1.68)] * 4)
        b.uv.extend([(0, 0), (1, 0), (1, 1), (0, 1)])
        b.f.extend([(i + j, i + (j + 1) % 3, i + 3) for j in range(3)])
    b.make("grit", materials.material("soil crumbs"))
