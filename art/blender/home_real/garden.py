"""Follow the ground on both sides of the join behind the shade tree."""

import gpu_textures
import numpy as np
import track
from mathutils.bvhtree import BVHTree
from place import plants
from place.geometry import Batch, unit
from survey import HEIGHT
from woodland import cards
from woodland.views import BUSH, FAR

UP = np.array([0.0, 0.0, 1.0])
EYE = (64.7, 121.0, 1.15)
ROUTE = [
    (64.1, 114.6),
    (62.8, 116.15),
    (61.65, 117.34),
    (60.86, 119.04),
    (60.26, 120.72),
    (58.14, 123.6),
    (57.0, 126.4),
    (55.1, 129.6),
]


class Leaves(Batch):
    """The base of each leaf meets the soil, a stalk or a woody fork."""

    def __init__(self):
        super().__init__()
        self.fans = []
        self.blades = []

    def grid(self, p, tint, uv=None):
        if len(p[0]) == 2:
            self.fans.append(len(self.v))
        else:
            self.blades.append(len(self.v) + 1)
        super().grid(p, tint, uv)

    def attach(self, tree):
        # Each spray is one quad. Seat the centre of its narrow end
        # on the nearest twig without changing the outer silhouette.
        for i in self.fans:
            mid = (self.v[i] + self.v[i + 1]) / 2
            point, _, _, distance = tree.find_nearest(mid)
            if distance > 0.6:
                raise ValueError(f"No branch near {mid}")
            point = tree.find_nearest(point)[0]
            self.v[i] += np.array(point) - mid
            self.v[i + 1] += np.array(point) - mid
        bases = np.array([(self.v[i] + self.v[i + 1]) / 2 for i in self.fans])
        gap = max(tree.find_nearest(p)[3] for p in bases)
        if gap > 0.0001:
            raise ValueError(f"Detached spray, gap {gap} m")
        print(f"{len(bases)} sprays, max stem gap {gap:.6f} m, {len(self.blades)} rooted blades")


def terrain(landing, points, faces, uv, tint, verge):
    """Sample the bank for the path and roots without exporting the track twice."""
    doc, data = gpu_textures.read(landing)
    verts = [points, np.asarray(verge.v)]
    surface = [np.column_stack((uv, tint)), np.column_stack((verge.uv, verge.c))]
    tris = [faces, np.asarray(verge.f) + len(points)]
    offset = len(points) + len(verge.v)

    def array(index):
        acc = doc["accessors"][index]
        view = doc["bufferViews"][acc["bufferView"]]
        if "byteStride" in view:
            raise ValueError("Expected dense bank attributes and indices")
        dtype = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[acc["componentType"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        width = {"VEC3": 3, "VEC2": 2, "VEC4": 4, "SCALAR": 1}[acc["type"]]
        column = np.frombuffer(data, dtype, count=acc["count"] * width, offset=start)
        if acc.get("normalized"):
            column = column / np.iinfo(dtype).max
        return column.reshape(-1, width if width > 1 else 3)

    for node in doc["nodes"]:
        if not node.get("name", "").startswith("clay beyond the landing"):
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            x, h, south = array(prim["attributes"]["POSITION"]).T
            bank_uv = array(prim["attributes"]["TEXCOORD_0"]) * [1, -1] + [0, 1]
            bank_tint = array(prim["attributes"]["COLOR_0"])[:, :3]
            surface.append(np.column_stack((bank_uv, bank_tint)))
            verts.append(np.column_stack((track.village(np.column_stack((x, -south))), h - HEIGHT)))
            tris.append(array(prim["indices"]).astype(np.int32) + offset)
            offset += len(x)
    vertices, triangles, attributes = map(np.vstack, (verts, tris, surface))
    tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)

    def ground(x, y, *, sample=False):
        hit, _, index, _ = tree.ray_cast((x, y, 12), (0, 0, -1))
        if hit is None:
            raise ValueError(f"No garden ground at {x}, {y}")
        if sample:
            face = triangles[index]
            a, b, c = vertices[face, :2]
            u, v = np.linalg.solve(np.column_stack((a - c, b - c)), [x, y] - c)
            return np.r_[hit, [u, v, 1 - u - v] @ attributes[face]]
        return np.array(hit)

    return ground


def footpath(batch, ground, level):
    line = np.array(ROUTE)
    arc = np.r_[0, np.linalg.norm(np.diff(line, axis=0), axis=1).cumsum()]
    t = np.linspace(0, arc[-1], (158, 121, 83, 57)[level])
    xy = np.stack([np.interp(t, arc, a) for a in line.T], axis=1)
    tangent = np.gradient(xy, axis=0)
    side = tangent[:, ::-1] * [1, -1] / np.linalg.norm(tangent, axis=1)[:, None]
    width = 0.45 + 0.059 * np.cos(t * 2.2) + 0.04 * np.sin(t * 6.2)
    across = np.linspace(-1, 1, 9)
    xy = xy[:, None] + side[:, None] * (width[:, None] * across)[..., None]
    samples = np.array([[ground(*p, sample=True) for p in row] for row in xy])
    rows = samples[:, :, :3]
    # The centre wears pale. Let ragged edges disappear under the local soil.
    rows[:, :, 2] += 0.009 - 0.031 * abs(across) ** 6
    rows[:5, :, 2] -= np.linspace(0.03, 0, 5)[:, None]
    rows[-6:, :, 2] -= np.linspace(0, 0.065, 6)[:, None]
    # Keep the bank grain and colour on the shoulders. Wear fades into the swept yard.
    wear = np.clip((1 - abs(across) * 1.32)[None, :] + 0.12 * np.sin(13 * t[:, None] + 17 * across), 0, 1)
    wear *= 1 + 0.38 * np.exp(-(((t[:, None] - 5) / 1.83) ** 2))
    wear *= np.clip((t[:, None] - 0.22) / 1.67, 0, 1)
    tint = samples[:, :, 5:] + wear[:, :, None] * [0.26, 0.17, 0.10]
    batch.grid(rows, tint, samples[:, :, 3:5])


def fence(b, ground, level):
    rng = np.random.default_rng(139)
    for a, c in [
        ((61.84, 114.05), (60.59, 116.56)),
        ((59.72, 118.05), (58.42, 121.20)),
        ((62.54, 120.0), (61.02, 124.8)),
    ]:
        roots = [ground(*p) for p in np.linspace(a, c, round(np.linalg.norm(np.subtract(a, c)) / 0.36) + 1)]
        posts = []
        for root in roots:
            lean = rng.uniform(-0.07, 0.07, 3)
            top = root + lean + UP * rng.uniform(0.65, 0.92)
            b.tube([root - UP * 0.08, top], [0.039, 0.025], [0.48, 0.38, 0.26], 6 - level, rough=0.14)
            posts.append((root + top) * 0.5)
        for j in range(5 if level < 2 else 3):
            line = [p + UP * (0.11 * j - 0.21) + [0.049 * (-1) ** (i + j), 0, 0] for i, p in enumerate(posts)]
            b.tube(line, 0.019 if level < 2 else 0.029, [0.82, 0.66, 0.39], 5 - level // 2, rough=0.15)


def plantain(b, g, base, h, rng, level):
    top = base + UP * h
    b.tube(
        [base - UP * 0.08, base + UP * h * 0.6, top], [h * 0.084, h * 0.059, h * 0.032], [0.39, 0.51, 0.17], 8 - level
    )
    for j in range(9 - level):
        a = j * 2.4 + h
        scale = h * rng.uniform(0.92, 1.39)
        t = np.linspace(0, 1, (11, 8, 6, 4)[level])[:, None]
        spine = top + scale * (t * unit(a) * (0.91 - j * 0.058) + UP * t * (1.46 - (1.62 - j * 0.14) * t))
        edge = unit(a + 1.57) * scale * (0.012 + 0.117 * np.sin(np.pi * t) ** 0.63)
        fold = UP * scale * 0.038 * np.sin(np.pi * t)
        rows = np.stack([spine - edge - fold, spine, spine + edge - fold], axis=1)
        if level < 2:
            rows[3, 0] = spine[3] - 0.18 * edge[3]
            rows[-3, 2] = spine[-3] + 0.41 * edge[-3]
        tint = np.array([0.44, 0.71, 0.28]) * rng.uniform(0.66, 1.2)
        g.grid(rows, tint, plants.uv(plants.BLADE, 3, len(t)))


def build(b, g, screen, ground, level):
    start = len(b.f) + len(g.f) + len(screen.f)
    fence(b, ground, level)
    structure = np.random.default_rng(511)
    leaves = np.random.default_rng(512)
    # Long leader, low fork, leaning crown and spreading bush.
    for i, xy in enumerate(
        [
            (60.6, 113.85),
            (59.2, 115.3),
            (57.8, 116.9),
            (57.6, 119.64),
            (56.4, 121.2),
            (62.86, 124.29),
            (63.1, 125.4),
            (65.2, 127.3),
            (59.4, 125.9),
            (60.6, 127.1),
        ]
    ):
        forks, lean, spread, rise = [
            (2, 0.06, 0.38, 1.5),
            (4, -0.12, 0.54, 0.77),
            (3, 0.41, 0.52, 1.28),
            (6, 0.04, 0.69, 0.35),
        ][i % 4]
        root = ground(*xy) - 0.065 * UP
        base = root + np.array([lean, 0, rise])
        b.tube([root, base], [0.075, 0.04], [0.52, 0.45, 0.33], 6 - level)
        for j in range(forks):
            a = 2.4 * j + i
            tip = base + unit(a) * spread + UP * structure.uniform(0.43, 1.04)
            b.tube([base, tip], [0.037, 0.009], [0.52, 0.47, 0.38], 5 - level // 2)
            for k in range(18 - 4 * level):
                axis = unit(k * 2.4)
                p = tip + axis * leaves.uniform(0.03, 0.27) + UP * leaves.uniform(-0.29, 0.12)
                plants.fan(
                    g, p, k * 2.4, 0.45 + 0.055 * level, leaves.uniform(-0.82, 1.12), [0.31, 0.54, 0.26], plants.SPRAY
                )
    rng = np.random.default_rng(513)
    for x, y in [(60.4, 114.9), (57.5, 118.1), (61.5, 123.5), (64.5, 126.6), (56.0, 123.1)]:
        for dx, dy, h in [(0, 0, 1.63), (-0.37, 0.39, 1.12), (0.36, -0.22, 0.69)]:
            plantain(b, g, ground(x + dx, y + dy), h, rng, level)
    rng = np.random.default_rng(514)
    line_x, line_y = np.array(ROUTE).T
    for i in range(112):
        x, y = rng.uniform(51.3, 61.8), rng.uniform(113.7, 128.9)
        if abs(x - np.interp(y, line_y, line_x)) < 1.82 or (x > 56.4 and 118.1 < y < 122.6):
            continue
        root = ground(x, y) - UP * 0.07
        if x > 58 and y < 122:
            plants.rosette(g, root, rng.uniform(0.63, 1.17), 901 + i, min(3, level + 1))
            continue
        turn, size = rng.uniform(-0.8, 0.8), rng.uniform(0.54, 1.47)
        # Stagger the projected shrubs. Leave the centre of the bend open.
        if x > 55 and 115 < y < 122:
            turn += (-1) ** i * 1.08
            size *= 0.47 if y > 118 else 0.72
            root = ground(x - 0.32 * (i % 3), y + 0.38 * (-1) ** i) - UP * 0.06
        cards.plant(screen, BUSH, root, turn, i, size, [0.55, 0.73, 0.41], eye=EYE)
        if x < 55.4 or y > 126:
            cards.plant(
                screen, FAR, root, rng.uniform(-0.65, 0.65), i, rng.uniform(1.31, 2.41), [0.62, 0.82, 0.51], eye=EYE
            )
        elif i % 2:
            plants.rosette(g, root, rng.uniform(0.66, 1.32), 102 + i, min(3, level + 1))
    # The inside of the bend is close enough to see individual leaves.
    for i in range(43):
        x, y = rng.uniform(59.7, 64.1), rng.uniform(118.3, 126.6)
        if x < np.interp(y, line_y, line_x) + 1.14 or np.hypot(x - EYE[0], y - EYE[1]) < 2.3:
            continue
        size = rng.uniform(0.5, 1.22)
        # Two clumps showed only their pale tips through the fence.
        if 60.0 < x < 62.1 and 119.4 < y < 122.2:
            continue
        root = ground(x, y) - UP * 0.03
        plants.rosette(g, root, size, 608 + i, min(3, level + 1))
    # The adjoining track has tall screens west of the gate. Let low
    # whole plants break up their edge without narrowing the walk.
    for i, (x, y, size) in enumerate(
        [(60.23, 116.38, 1.06), (60.04, 116.53, 0.74), (59.92, 116.99, 0.86), (59.25, 117.72, 0.62)]
    ):
        plants.rosette(g, ground(x, y) - UP * 0.03, size, 1140 + i, min(3, level + 1))
    for i in range(24):
        root = ground(rng.uniform(64.5, 72), rng.uniform(126.9, 129.1)) - UP * 0.05
        plants.rosette(g, root, rng.uniform(0.81, 1.51), 1100 + i, min(3, level + 1))
        if i % 2:
            cards.plant(screen, BUSH, root, 0.4 * i, i, 1.03, [0.55, 0.73, 0.41], eye=EYE)
    # A young plantain in front of the neighbouring bank softens
    # the vertical edge of the taller plants without crossing the turn.
    plantain(b, g, ground(59.52, 116.73), 0.94, rng, level)
    # Rosettes share a point below the soil. Plantain blades start at
    # the centre of the top cap. Check all three-column grids, even L3.
    wood = BVHTree.FromPolygons(b.v, b.f, all_triangles=True)
    for index in g.blades:
        p = g.v[index]
        if np.hypot(p[0] - 61.3, p[1] - 121.2) < 0.30:
            raise ValueError("A pale tip projects through the fence")
        if p[2] > ground(*p[:2])[2] + 0.001 and wood.find_nearest(p)[3] > 0.002:
            raise ValueError(f"Detached leaf at {p}")
    g.attach(wood)
    distance = min(
        BVHTree.FromPolygons(batch.v, batch.f, all_triangles=True).find_nearest(EYE)[3] for batch in (g, screen)
    )
    print(f"Back garden {len(b.f) + len(g.f) + len(screen.f) - start} triangles, leaf clearance {distance:.3f} m")
    if distance < 0.5:
        raise ValueError("Leaves block the view beside the shade tree")
