"""Mesh tools for characters: parts, reduction, UVs and painting by texel.

A `Part` is triangles plus everything that has to survive being reduced:
canonical points, masks, skin weights and face shapes. Blender reduces and
packs; the attributes are carried across here by where each new vertex lies on
the old surface, so any later level of detail keeps all of them.
"""

from dataclasses import dataclass, field

import bpy
import numpy as np
from human import vertex_normals
from mathutils import Vector
from mathutils.bvhtree import BVHTree


@dataclass
class Part:
    points: np.ndarray  # (V, 3) rest position
    triangles: np.ndarray  # (T, 3)
    uv: np.ndarray  # (T, 3, 2) one per corner
    normals: np.ndarray = None  # (V, 3)
    kind: np.ndarray = None  # (T,) which painter: an index into the character's list
    carried: dict = field(default_factory=dict)  # name -> (V, k): canon, masks, weights, occlusion
    shapes: dict = field(default_factory=dict)  # name -> (V, 3) offsets
    shape_normals: dict = field(default_factory=dict)
    uv2: np.ndarray = None

    def __post_init__(self):
        if self.normals is None:
            self.normals = vertex_normals(self.points, self.triangles)
        if self.kind is None:
            self.kind = np.zeros(len(self.triangles), dtype=int)

    def select(self, keep):
        """Only the triangles in `keep`, without the vertices they leave behind."""
        used, triangles = np.unique(self.triangles[keep], return_inverse=True)
        pick = lambda table: {name: values[used] for name, values in table.items()}
        return Part(self.points[used], triangles.reshape(-1, 3), self.uv[keep], self.normals[used], self.kind[keep],
                    pick(self.carried), pick(self.shapes), pick(self.shape_normals),
                    None if self.uv2 is None else self.uv2[keep])


def join(parts):
    """One part from several. Missing attributes become zero."""
    names = {}
    for part in parts:
        for name, values in part.carried.items():
            names[name] = values.shape[1]
    shapes = sorted({name for part in parts for name in part.shapes})
    start = np.cumsum([0] + [len(p.points) for p in parts])
    carried = {n: np.concatenate([p.carried.get(n, np.zeros((len(p.points), k))) for p in parts]) for n, k in names.items()}
    if "grid" in carried:  # each grid keeps a number of its own
        grids = 0
        for s, e in zip(start, start[1:]):
            own = carried["grid"][s:e, 0]
            own[own > 0] += grids
            grids = max(grids, own.max(initial=0))
    zero = lambda p: np.zeros_like(p.points)
    return Part(
        np.concatenate([p.points for p in parts]),
        np.concatenate([p.triangles + s for p, s in zip(parts, start)]),
        np.concatenate([p.uv for p in parts]),
        np.concatenate([p.normals for p in parts]),
        np.concatenate([p.kind for p in parts]),
        carried,
        {n: np.concatenate([p.shapes.get(n, zero(p)) for p in parts]) for n in shapes},
        {n: np.concatenate([p.shape_normals.get(n, zero(p)) for p in parts]) for n in shapes},
        None if parts[0].uv2 is None else np.concatenate([p.uv2 for p in parts]),
    )


def refine(part, longest):
    """Splits edges longer than `longest` (V,), bending them along the surface.

    The base mesh is coarse over the scalp. With a rounder surface to start
    from, `reduce` can spend triangles where the outline curves.
    """
    t = part.triangles
    pairs = np.sort(np.stack([t, np.roll(t, -1, 1)], 2).reshape(-1, 2), 1)
    edges, which = np.unique(pairs, axis=0, return_inverse=True)
    a, b = edges.T
    long = np.linalg.norm(part.points[a] - part.points[b], axis=1) > np.minimum(longest[a], longest[b])
    a, b = a[long], b[long]
    number = np.full(len(edges), -1)
    number[long] = len(part.points) + np.arange(len(a))
    cut = number[which.reshape(-1, 3)]  # the new vertex on each triangle's three edges
    middle = (part.points[a] + part.points[b]) / 2
    fall = lambda k: ((middle - part.points[k]) * part.normals[k]).sum(1)[:, None] * part.normals[k]
    points = np.concatenate([part.points, middle - (fall(a) + fall(b)) / 4])
    triangles, uv, source = [], [], []
    corner = lambda i, k: (t[i, k], part.uv[i, k])
    half = lambda i, k: (cut[i, k], (part.uv[i, k] + part.uv[i, (k + 1) % 3]) / 2)
    for i in range(len(t)):
        ring = []
        for k in range(3):
            ring.append(corner(i, k))
            if cut[i, k] >= 0:
                ring.append(half(i, k))
        if len(ring) == 6:
            faces = [(0, 1, 5), (1, 2, 3), (3, 4, 5), (1, 3, 5)]
        elif len(ring) == 5:
            # Start the fan at the corner whose two edges are both cut.
            k = next(n for n in range(5) if cut[i].min() < 0 and ring[n][0] < len(part.points)
                     and ring[n - 1][0] >= len(part.points) and ring[(n + 1) % 5][0] >= len(part.points))
            ring = ring[k:] + ring[:k]
            faces = [(0, 1, 4), (1, 2, 4), (2, 3, 4)]
        elif len(ring) == 4:
            k = next(n for n in range(4) if ring[n][0] >= len(part.points))
            ring = ring[k:] + ring[:k]
            faces = [(0, 1, 2), (0, 2, 3)]
        else:
            faces = [(0, 1, 2)]
        for face in faces:
            triangles.append([ring[n][0] for n in face])
            uv.append([ring[n][1] for n in face])
            source.append(i)
    grow = lambda values: np.concatenate([values, (values[a] + values[b]) / 2])
    normals = grow(part.normals)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    return Part(points, np.array(triangles), np.array(uv), normals, part.kind[source],
                *({n: grow(v) for n, v in table.items()} for table in (part.carried, part.shapes, part.shape_normals)))


# --- In and out of Blender -----------------------------------------------


def to_blender(name, part, uvs=("uv",)):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(part.points.tolist(), [], part.triangles.tolist())
    for layer_name in uvs:
        layer = mesh.uv_layers.new(name=layer_name)
        layer.data.foreach_set("uv", getattr(part, layer_name).astype(np.float32).ravel())
    kind = mesh.attributes.new("kind", "INT", "FACE")
    kind.data.foreach_set("value", part.kind.astype(np.int32))
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    return obj


def read(array, attribute, shape, kind=np.float32):
    out = np.empty(int(np.prod(shape)), dtype=kind)
    array.foreach_get(attribute, out)
    return out.reshape(shape).astype(float if kind == np.float32 else int)


def surface_lookup(part, points, among=None):
    """The nearest triangle to each point, and where on it: (triangle, weights).

    `among` limits the search to some of the triangles.
    """
    among = np.arange(len(part.triangles)) if among is None else among
    used, triangles = np.unique(part.triangles[among], return_inverse=True)
    tree = BVHTree.FromPolygons(part.points[used].tolist(), triangles.reshape(-1, 3).tolist())
    triangle = np.empty(len(points), dtype=int)
    nearest = np.empty((len(points), 3))
    for i, point in enumerate(points):
        hit = tree.find_nearest(Vector(point))
        triangle[i], nearest[i] = among[hit[2]], hit[0]
    a, b, c = (part.points[part.triangles[triangle, k]] for k in range(3))
    return triangle, barycentric(nearest, a, b, c)


def barycentric(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    size = np.maximum(d00 * d11 - d01 * d01, 1e-30)
    v, w = (d11 * d20 - d01 * d21) / size, (d00 * d21 - d01 * d20) / size
    out = np.clip(np.stack([1 - v - w, v, w], 1), 0, 1)
    return out / out.sum(1, keepdims=True)


def reduce(part, count, freely, uvs=("uv",)):
    """Collapses edges until about `count` triangles are left.

    `freely` (V,) says where detail may go: 0 keeps it, 1 gives it up.
    """
    if count >= len(part.triangles):
        return part
    obj = to_blender("reduce", part, uvs)
    group = obj.vertex_groups.new(name="freely")
    for step in np.unique(np.round(freely, 2)):
        group.add(np.where(np.abs(freely - step) < 0.0051)[0].tolist(), float(step), "REPLACE")
    modifier = obj.modifiers.new("reduce", "DECIMATE")
    modifier.ratio = count / len(part.triangles)
    modifier.vertex_group = "freely"
    modifier.vertex_group_factor = 1.0
    modifier.use_collapse_triangulate = True
    # `use_symmetry` folds triangles over along the arms, which shows as dark streaks.
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    points = read(mesh.vertices, "co", (len(mesh.vertices), 3))
    triangles = read(mesh.loops, "vertex_index", (len(mesh.polygons), 3), np.int32)
    corners = {name: read(mesh.uv_layers[name].data, "uv", (len(triangles), 3, 2)) for name in uvs}
    kind = read(mesh.attributes["kind"].data, "value", (len(triangles),), np.int32)
    bpy.data.objects.remove(obj)

    if "uv2" in uvs:
        corners = chart(part, points, triangles, kind)
    where, share = surface_lookup(part, points)
    corner = part.triangles[where]
    carry = lambda values: np.einsum("nk,nkd->nd", share, values[corner])
    normals = carry(part.normals)
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    # Where two sides have merged, as when lips close, the old directions are wrong.
    own = vertex_normals(points, triangles)
    wrong = (own * normals).sum(1) < 0.6
    normals[wrong] = own[wrong]
    return Part(points, triangles, corners["uv"], normals, kind,
                {n: carry(v) for n, v in part.carried.items()},
                {n: carry(v) for n, v in part.shapes.items()},
                {n: carry(v) for n, v in part.shape_normals.items()},
                corners.get("uv2"))


def islands(part):
    """Which piece of the texture map each triangle belongs to."""
    place = np.concatenate([part.triangles.reshape(-1, 1), np.round(part.uv.reshape(-1, 2) * 65536).astype(np.int64)], 1)
    _, corner = np.unique(place, axis=0, return_inverse=True)
    corner = corner.reshape(-1, 3)
    name = np.arange(corner.max() + 1)
    while True:
        low = name[corner].min(1)
        new = name.copy()
        np.minimum.at(new, corner.ravel(), np.repeat(low, 3))
        if (new == name).all():
            return low
        name = new


def chart(source, points, triangles, kind):
    """Map coordinates for a reduced mesh, looked up on the mesh it came from.

    Collapsing edges drags coordinates over the seams of the map. Here each
    triangle finds its place on the map first. Its corners follow from there,
    so they stay on the same side of any seam.
    """
    piece = islands(source)
    middle = points[triangles].mean(1)
    home, share = np.empty(len(triangles), dtype=int), np.empty((len(triangles), 3))
    for k in np.unique(kind):
        home[kind == k], share[kind == k] = surface_lookup(source, middle[kind == k], np.where(source.kind == k)[0])
    # The map near the middle is nearly flat: where would each corner be on it?
    corner, flat = source.points[source.triangles[home]], source.uv[home]
    edges = np.swapaxes(corner[:, 1:] - corner[:, :1], 1, 2)
    slope = np.swapaxes(flat[:, 1:] - flat[:, :1], 1, 2) @ np.linalg.pinv(edges)
    scale = np.linalg.norm(slope, axis=(1, 2)) / np.sqrt(2)
    start = np.einsum("nk,nkd->nd", share, flat)
    guess = start[:, None] + np.einsum("nij,nkj->nki", slope, points[triangles] - middle[:, None])
    out = {name: np.empty((len(triangles), 3, 2)) for name in ("uv", "uv2")}
    for number in np.unique(piece[home]):
        mine = np.where(piece[home] == number)[0]
        among = np.where(piece == number)[0]
        at, want = points[triangles[mine]].reshape(-1, 3), guess[mine].reshape(-1, 2)
        size, reach = np.repeat(scale[mine], 3), np.linalg.norm(want - np.repeat(start[mine], 3, 0), axis=1)
        where, share = surface_lookup(source, at, among)
        found = np.einsum("nk,nkd->nd", share, source.uv[where])
        a, b, c = (source.points[source.triangles[among, k]] for k in range(3))
        for i in np.where(np.linalg.norm(found - want, axis=1) > 0.35 * reach + 1e-4)[0]:
            # Near in space but far on the map: weigh both, over the whole piece.
            on = barycentric(np.broadcast_to(at[i], a.shape), a, b, c)
            place = np.einsum("nk,nkd->nd", on, np.stack([a, b, c], 1))
            spot = np.einsum("nk,nkd->nd", on, source.uv[among])
            best = np.argmin(((place - at[i]) ** 2).sum(1) + ((spot - want[i]) ** 2).sum(1) / size[i] ** 2)
            where[i], share[i] = among[best], on[best]
        for name in out:
            out[name][mine] = np.einsum("nk,nkd->nd", share, getattr(source, name)[where]).reshape(-1, 3, 2)
    return out


def number_grid(part, shape):
    """Remembers which row and column of a (rows, columns) grid each vertex is."""
    row, column = np.divmod(np.arange(shape[0] * shape[1]), shape[1])
    part.carried["grid"] = np.stack([np.ones(len(row)), row, column], 1)


def thin(part, count):
    """Reduces a part made only of grids to about `count` triangles.

    Whole rows and columns go, those that change the shape least first. Cloth
    keeps its stripes straight this way, which collapsing edges does not do.
    """
    grid = np.round(part.carried["grid"]).astype(int)
    uv, uv2 = np.zeros((len(part.points), 2)), np.zeros((len(part.points), 2))
    kind = np.zeros(len(part.points), dtype=int)
    uv[part.triangles] = part.uv
    if part.uv2 is not None:
        uv2[part.triangles] = part.uv2
    kind[part.triangles] = part.kind[:, None]
    sheets = []
    for number in np.unique(grid[:, 0]):
        own = np.where(grid[:, 0] == number)[0]
        table = np.full(grid[own, 1:].max(0) + 1, -1)
        table[grid[own, 1], grid[own, 2]] = own
        # A corner no triangle used (the tip of a dome) stands in for its neighbour.
        for row in table:
            row[row < 0] = row[row >= 0][0]
        sheets.append([table, None, None])

    def costs(table):
        """What it costs to lose each line, for rows and then for columns."""
        out = []
        for lines in (part.points[table], part.points[table].swapaxes(0, 1)):
            cost = np.full(len(lines), np.inf)
            ring = np.linalg.norm(lines[0] - lines[-1], axis=1).max() < 1e-6
            if len(lines) > (4 if ring else 2):
                a, b, p = lines[:-2], lines[2:], lines[1:-1]
                along = b - a
                t = np.clip(((p - a) * along).sum(-1) / np.maximum((along**2).sum(-1), 1e-12), 0, 1)
                cost[1:-1] = np.linalg.norm(p - a - t[..., None] * along, axis=-1).max(1)
            out.append(cost)
        return out

    size = lambda: sum(2 * (s[0].shape[0] - 1) * (s[0].shape[1] - 1) for s in sheets)
    for sheet in sheets:
        sheet[1:] = costs(sheet[0])
    while size() > count:
        # The least change for each triangle saved.
        price, i, axis = min((s[1 + axis].min() / (s[0].shape[1 - axis] - 1), i, axis) for i, s in enumerate(sheets) for axis in (0, 1))
        if np.isinf(price):
            break
        sheet = sheets[i]
        sheet[0] = np.delete(sheet[0], sheet[1 + axis].argmin(), axis)
        sheet[1:] = costs(sheet[0])
    triangles = []
    for table, _, _ in sheets:
        a, b, c, d = (v.ravel() for v in (table[:-1, :-1], table[1:, :-1], table[1:, 1:], table[:-1, 1:]))
        own = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
        corner = part.points[own]
        normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
        if (normal * part.normals[own].mean(1)).sum() < 0:
            own = own[:, ::-1]
        triangles.append(own[np.linalg.norm(normal, axis=1) > 1e-12])
    triangles = np.concatenate(triangles)
    out = Part(part.points, triangles, uv[triangles], part.normals, kind[triangles[:, 0]], part.carried, part.shapes,
               part.shape_normals, None if part.uv2 is None else uv2[triangles])
    return out.select(np.ones(len(triangles), dtype=bool))


def seal(part, near, reach):
    """Closes the slit in a mesh around `near`, so nothing shows through it."""
    edges = np.sort(part.triangles[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2), 1)
    edges, times = np.unique(edges, axis=0, return_counts=True)
    edges = edges[times == 1]
    edges = edges[(np.linalg.norm(part.points[edges].mean(1) - near, axis=1) < reach)]
    beside = {}
    for a, b in edges:
        beside.setdefault(a, []).append(b)
        beside.setdefault(b, []).append(a)
    start = max(beside, key=lambda v: part.points[v, 0])
    loop, last = [start], None
    while True:
        following = next((v for v in beside[loop[-1]] if v != last), start)
        if following == start:
            break
        last = loop[-1]
        loop.append(following)
    # Two chains from one corner of the mouth to the other, stitched together.
    far = int(np.argmin(part.points[loop, 0]))
    one, two = loop[: far + 1], [loop[0]] + loop[:far - 1 if far else None:-1]
    i = j = 0
    stitched = []
    while i < len(one) - 1 or j < len(two) - 1:
        ahead = lambda chain, k: part.points[chain[k + 1], 0] if k < len(chain) - 1 else -np.inf
        if ahead(one, i) > ahead(two, j):
            stitched.append((one[i], one[i + 1], two[j]))
            i += 1
        else:
            stitched.append((one[i], two[j + 1], two[j]))
            j += 1
    stitched = np.array([t for t in stitched if len(set(t)) == 3])
    corner = part.points[stitched]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    if (normal * part.normals[stitched].mean(1)).sum() < 0:
        stitched = stitched[:, ::-1]
    # One spot of lip colour each: what lies between the lips on the map is not lip.
    uv, uv2 = np.zeros((len(part.points), 2)), np.zeros((len(part.points), 2))
    uv[part.triangles], uv2[part.triangles] = part.uv, part.uv2
    dot = np.array([[0, 0], [1, 0], [0, 1]]) * 2e-4
    return Part(part.points, np.concatenate([part.triangles, stitched]),
                np.concatenate([part.uv, uv[stitched[:, :1]] + dot]), part.normals,
                np.concatenate([part.kind, np.full(len(stitched), part.kind[0])]), part.carried, part.shapes, part.shape_normals,
                np.concatenate([part.uv2, uv2[stitched[:, :1]] + dot]))


def pack(part, scale, margin=0.004, equal=True):
    """Lays UV islands out in one square without overlaps.

    `scale` (T,) makes some islands denser than others. Returns (T, 3, 2).
    """
    obj = to_blender("pack", part)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    if equal:
        bpy.ops.uv.average_islands_scale()
    bpy.ops.object.mode_set(mode="OBJECT")
    layer = obj.data.uv_layers["uv"].data
    uv = read(layer, "uv", (len(part.triangles), 3, 2)) * scale[:, None, None]
    layer.foreach_set("uv", uv.astype(np.float32).ravel())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, rotate_method="CARDINAL", scale=True, margin_method="FRACTION", margin=margin,
                            shape_method="CONCAVE")
    bpy.ops.object.mode_set(mode="OBJECT")
    uv = read(obj.data.uv_layers["uv"].data, "uv", (len(part.triangles), 3, 2))
    bpy.data.objects.remove(obj)
    return uv


# --- Texels --------------------------------------------------------------


class Texels:
    """Which triangle covers each texel of a square map, and where in it."""

    def __init__(self, uv, size):
        self.size = size
        self.triangle = np.full((size, size), -1, dtype=int)
        self.share = np.zeros((size, size, 3))
        pixels = uv * size - 0.5
        for i, (a, b, c) in enumerate(pixels):
            low = np.maximum(np.floor(np.minimum(np.minimum(a, b), c)).astype(int), 0)
            high = np.minimum(np.ceil(np.maximum(np.maximum(a, b), c)).astype(int) + 1, size)
            if (high <= low).any():
                continue
            x, y = np.meshgrid(np.arange(low[0], high[0]), np.arange(low[1], high[1]))
            size2 = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
            if abs(size2) < 1e-12:
                continue
            v = ((x - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (y - a[1])) / size2
            w = ((b[0] - a[0]) * (y - a[1]) - (x - a[0]) * (b[1] - a[1])) / size2
            u = 1 - v - w
            # A sliver outside still counts, so that seams have no gaps.
            inside = (u > -0.02) & (v > -0.02) & (w > -0.02)
            yy, xx = y[inside], x[inside]
            self.triangle[yy, xx] = i
            self.share[yy, xx] = np.stack([u[inside], v[inside], w[inside]], 1)
        self.mask = self.triangle >= 0
        self.rows = self.triangle[self.mask]
        self.weights = self.share[self.mask]

    def pieces(self, size=120_000):
        """The covered texels in runs, each of which can be sampled on its own."""
        for start in range(0, len(self.rows), size):
            piece = object.__new__(Texels)
            piece.rows, piece.weights = self.rows[start : start + size], self.weights[start : start + size]
            yield piece

    def sample(self, part, values):
        """A per-vertex attribute at every covered texel."""
        return np.einsum("nk,nkd->nd", self.weights, values[part.triangles[self.rows]])

    def image(self, values, empty=0.0):
        """Texel values as an image, with island edges spread into the gaps."""
        values = values[:, None] if values.ndim == 1 else values
        out = np.full((self.size, self.size, values.shape[1]), np.nan)
        out[self.mask] = values
        return spread(out, 12, empty)


def spread(image, steps, empty):
    """Fills unknown (NaN) texels from their neighbours, a ring at a time."""
    image = image.copy()
    size = len(image)
    known = ~np.isnan(image[..., 0])
    around = ((0, 1), (0, -1), (1, 0), (-1, 0))
    for _ in range(steps):
        edge = np.zeros_like(known)
        for dy, dx in around:
            edge |= np.roll(known, (dy, dx), (0, 1))
        y, x = np.where(edge & ~known)
        total, count = np.zeros((len(y), image.shape[2])), np.zeros((len(y), 1))
        for dy, dx in around:
            at = (y + dy) % size, (x + dx) % size
            have = known[at][:, None]
            total += np.where(have, image[at], 0)
            count += have
        image[y, x] = total / count
        known[y, x] = True
    image[~known] = empty
    return image


def relief(texels, part, uv, height):
    """A tangent-space normal map from a painted height in metres."""
    a, b, c = (part.points[part.triangles[:, k]] for k in range(3))
    ua, ub, uc = uv[:, 0], uv[:, 1], uv[:, 2]
    d1, d2, e1, e2 = b - a, c - a, ub - ua, uc - ua
    det = e1[:, 0] * e2[:, 1] - e2[:, 0] * e1[:, 1]
    det = np.where(np.abs(det) < 1e-14, 1e-14, det)[:, None]
    along_u = np.linalg.norm((d1 * e2[:, 1:] - d2 * e1[:, 1:]) / det, axis=1)
    along_v = np.linalg.norm((d2 * e1[:, :1] - d1 * e2[:, :1]) / det, axis=1)
    image = texels.image(height)[..., 0]
    slope_u = (np.roll(image, -1, 1) - np.roll(image, 1, 1)) / 2 * texels.size
    slope_v = (np.roll(image, -1, 0) - np.roll(image, 1, 0)) / 2 * texels.size
    row = texels.rows
    n = np.stack([-slope_u[texels.mask] / np.maximum(along_u[row], 1e-6),
                  -slope_v[texels.mask] / np.maximum(along_v[row], 1e-6), np.ones(len(row))], 1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    return texels.image(n * 0.5 + 0.5, empty=0.5)


def tangents(part, uv):
    """Per-corner tangents (T, 3, 4) that match `relief`: along +u, then the sign of v."""
    a, b, c = (part.points[part.triangles[:, k]] for k in range(3))
    e1, e2 = uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]
    det = e1[:, 0] * e2[:, 1] - e2[:, 0] * e1[:, 1]
    sign = np.where(det < 0, -1.0, 1.0)
    face = ((b - a) * e2[:, 1:] - (c - a) * e1[:, 1:]) * sign[:, None]
    # Share the tangent between corners at the same place in space and in the map.
    corner_uv = np.round(uv.reshape(-1, 2) * 65536).astype(np.int64)
    key = np.concatenate([part.triangles.reshape(-1, 1), corner_uv, np.repeat(sign, 3)[:, None].astype(np.int64)], 1)
    _, index = np.unique(key, axis=0, return_inverse=True)
    index = index.ravel()
    total = np.zeros((index.max() + 1, 3))
    np.add.at(total, index, np.repeat(face, 3, 0))
    normal = part.normals[part.triangles].reshape(-1, 3)
    t = total[index]
    t = t - normal * (t * normal).sum(1, keepdims=True)
    length = np.linalg.norm(t, axis=1, keepdims=True)
    spare = np.cross(normal, np.where(np.abs(normal[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]]))
    t = np.where(length > 1e-9, t / np.maximum(length, 1e-9), spare / np.linalg.norm(spare, axis=1, keepdims=True))
    return np.concatenate([t, np.repeat(sign, 3)[:, None]], 1).reshape(-1, 3, 4)


def occlusion(part, others=(), rays=48, reach=0.22):
    """How open to the sky each vertex is, 0 to 1, traced against the character."""
    trees = [BVHTree.FromPolygons([Vector(p) for p in o.points], o.triangles.tolist()) for o in (part, *others)]
    k = np.arange(rays) + 0.5
    z = np.sqrt(1 - k / rays)  # weighted towards the normal
    phi = k * np.pi * (3 - np.sqrt(5))
    flat = np.sqrt(1 - z * z)
    fan = np.stack([flat * np.cos(phi), flat * np.sin(phi), z], 1)
    out = np.empty(len(part.points))
    for i, (p, n) in enumerate(zip(part.points, part.normals)):
        side = np.cross(n, (1.0, 0, 0) if abs(n[0]) < 0.9 else (0, 1.0, 0))
        side /= max(np.linalg.norm(side), 1e-9)
        world = fan @ np.stack([side, np.cross(n, side), n])
        start = Vector(p + n * 0.0015)
        light = 0.0
        for d in world:
            near = reach
            for tree in trees:
                hit = tree.ray_cast(start, Vector(d), near)
                if hit[0] is not None:
                    near = hit[3]
            light += (near / reach) ** 0.6
        out[i] = light / rays
    return out
