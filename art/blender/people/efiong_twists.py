"""Efiong's short twists: lumpy ropes lying over one another on a dense bed.

Each rope is a solid core with the lumps of a two-strand twist, and it ends in a
wound knob. Three cards cross inside it, each a picture of the whole twist with
its loose hairs, so some of them stand clear of the outline from every side. The
sun passes through those hairs and turns them brown. Small cards lay the short
hairs of the hairline on the skin.
"""

import tomllib
from pathlib import Path

import bpy
import coils
import efiong_brows
import efiong_strands as sheet
import face
import numpy as np
import outline
import refine
from efiong import VIEWS
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm, scatter, surface

# Of each level: ropes, sides around one, rings along its body, planes of
# cards, triangles in the bed, heights of the bed, cards along the hairline.
LEVELS = (
    (174, 4, 5, 3, 540, (1.0,), 680),
    (110, 4, 4, 2, 420, (1.0,), 160),
    (60, 3, 3, 1, 300, (1.0,), 0),
    (0, 0, 0, 0, 140, (1.3,), 0),
)
NODES = 12
CORE = 0.84


def hairline(normals, rotation, cameras):
    """Where the drawing's hair ends, carried onto the skull by its cameras.

    Returns the edge function that coils.groom takes: metres inside the line.
    The side view decides wherever the skin turns away from the front.
    """
    config = tomllib.loads(Path(__file__).with_name("efiong_fit.toml").read_text())
    around = {
        "side": [[100, 560], [-200, 500], [-200, -200], [700, -200], [560, 90]],
        "front": [[600, 345], [840, 200], [840, -200], [-200, -200], [-200, 330]],
    }
    turn = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])

    def edge(p, landmarks, facing=normals):
        facing = facing @ turn.T @ rotation
        q = (p - landmarks[36:48].mean(0)) @ turn.T @ rotation * 1000
        inside, share = [], []
        for view, camera in zip(("front", "side"), cameras[[0, 2]]):
            x, y, _, _ = VIEWS[view]
            # The side view shows his right. Fold his left over onto it.
            seen = q if view == "front" else np.column_stack((-abs(q[:, 0]), q[:, 1:]))
            image = face.project(seen, camera) - [x, y]
            line = np.array(config["hairline"][view], float)
            region = np.vstack((line, around[view]))
            far = np.linalg.norm(refine.nearest(image, line)[0] - image, axis=1)
            far *= 0.001 / camera[3]
            inside.append(np.where(outline.within(image, region), far, -far))
            if view == "front":
                span = smooth(line[:, 0].min(), line[:, 0].min() + 12, image[:, 0])
                span *= smooth(line[:, 0].max(), line[:, 0].max() - 12, image[:, 0])
                share.append(np.maximum(facing[:, 2], 0) ** 2 * span)
            else:
                share.append(0.02 + facing[:, 0] ** 2)
        # The trace is smooth. A real hairline wanders by a few millimetres.
        x, _, z = p.T
        wander = np.sin(233 * x + 1) * np.cos(197 * z) + 0.6 * np.sin(420 * x - 310 * z)
        return np.average(inside, axis=0, weights=share) + 0.0014 * wander

    return edge


def lengths(p, landmarks, edge):
    """The bed fills under the ropes, which make most of the depth themselves."""
    inside = edge(p, landmarks)
    return 0.0022 + 0.0050 * smooth(0.001, 0.015, inside)


def groom(skin, L, edge):
    """The scalp mask and the depth of the bed, for coils.groom."""
    return coils.groom(skin, L, edge=edge, length=lengths(skin[0], L, edge))


def follicles(growth, inside):
    """Colour the scalp only where the bed covers it. The edge is all hairs."""
    return smooth(-0.0025, 0.0065, inside), *growth[1:]


def flat(v, n):
    """The part of v that lies in the plane of the skin."""
    return v - (v * n).sum(-1, keepdims=True) * n


def roots(skin, mask, inside, eye, count):
    """Evenly spread starts, each in the widest gap that is left."""
    rng = np.random.default_rng(1607)
    p, n, deep = scatter(rng, skin, mask**4, 5400, field=inside)
    # The temples and the sideburns have only short fuzz.
    _, y, z = (p - eye).T
    temple = smooth(0.042, 0.018, z) * smooth(0.074, 0.060, y)
    clear = deep > 0.0035 + 0.030 * temple
    p, n, deep = p[clear], n[clear], deep[clear]
    keep = [int(np.argmin(deep - 0.4 * p[:, 2]))]
    distance = np.full(len(p), np.inf)
    while len(keep) < count:
        distance = np.minimum(distance, np.linalg.norm(p - p[keep[-1]], axis=1))
        keep.append(int(np.argmax(distance * rng.uniform(0.70, 1, len(p)))))
    return p[keep], n[keep], deep[keep]


def courses(p, n, deep, length, stand, eye, rng):
    """Where each rope would run on its own: up out of the bed, then over."""
    count = len(p)
    x, y, z = (p - eye).T
    top = smooth(0.035, 0.085, z)
    side = smooth(0.040, 0.066, abs(x)) * (1 - top)
    back = smooth(0.080, 0.130, y) * (1 - top)
    front = smooth(0.036, 0.004, y) * (1 - side)
    # They fall away from the crown, and over the ears back as well as down.
    fall = norm(flat(p - eye - [0, 0.105, 0.105], n))
    fall += (side + back)[:, None] * [0, 0, -0.75] + side[:, None] * [0, 0.55, 0]
    # At the edge of the forehead some turn to both sides or stand up. The
    # rest, and those behind them, lie forward over the gap.
    front *= smooth(0.024, 0.009, deep) * (rng.random(count) < 0.5)
    crown = top * smooth(0.045, 0.085, y)
    up = rng.normal(0, 0.6, (count, 3)) + np.column_stack(
        (0.5 * np.sign(x), 0 * x, rng.choice([-0.8, 0.8], count))
    )
    fall = norm(flat(fall * (1 - front)[:, None] + up * front[:, None], n))
    other = np.cross(n, fall)
    t = np.linspace(0, 1, NODES)
    heading = rng.normal(0, 0.42 + 0.95 * crown + 0.35 * front, count)[:, None]
    heading = heading + rng.normal(0, 0.75, (count, 1)) * t
    curl = rng.uniform(0.7, 2.1, (count, 1)) * rng.choice([-1, 1], (count, 1))
    heading = heading + curl * smooth(0.66, 1, t)
    rest = rng.uniform(0.0, 0.42, count) + rng.uniform(0, 0.30, count) * top
    rest += rng.uniform(0, 0.45, count) * front
    rest += rng.uniform(0.35, 0.80, count) * stand
    lift = 0.95 + (rest[:, None] - 0.95) * smooth(0, 0.50, t)
    lift = lift + rng.uniform(-0.5, 1.0, (count, 1)) * smooth(0.70, 1, t)
    ahead = np.cos(lift)[..., None] * (
        np.cos(heading)[..., None] * fall[:, None]
        + np.sin(heading)[..., None] * other[:, None]
    )
    ahead += np.sin(lift)[..., None] * n[:, None]
    step = (length / (NODES - 1))[:, None, None] * ahead[:, :-1]
    return p[:, None] + np.pad(np.cumsum(step, axis=1), ((0, 0), (1, 0), (0, 0)))


def settle(paths, length, radius, skin, bed):
    """Push the ropes off the skull and off each other, as if they had weight."""
    count = len(paths)
    tree = KDTree(len(skin[0]))
    for i, point in enumerate(skin[0]):
        tree.insert(point, i)
    tree.balance()
    t = np.tile(np.linspace(0, 1, NODES), count)
    rope = np.repeat(np.arange(count), NODES)
    thick = radius[rope]
    near = (thick[:, None] + thick) * 0.76
    near[rope[:, None] == rope] = 0
    step = length / (NODES - 1)
    for turn in range(26):
        q = paths.reshape(-1, 3)
        away = q[:, None] - q
        far = np.linalg.norm(away, axis=2)
        over = np.maximum(near - far, 0) * (far > 1e-9)
        push = (away * (over / np.maximum(far, 1e-9))[..., None]).sum(1)
        q = q + 0.30 * push * (smooth(0.05, 0.45, t))[:, None]
        if turn % 5 == 0 or turn > 22:
            close = np.array([tree.find(point)[1] for point in q])
        n = skin[1][close]
        height = ((q - skin[0][close]) * n).sum(1)
        least = 0.0025 + (0.55 * bed[close] + 0.55 * thick) * smooth(0, 0.40, t)
        q = q + np.maximum(least - height, 0)[:, None] * n
        paths = q.reshape(count, NODES, 3)
        for k in range(1, NODES):
            along = norm(paths[:, k] - paths[:, k - 1])
            paths[:, k] = paths[:, k - 1] + along * step[:, None]
    return paths


def forelock(tree, landmarks, camera, turn):
    """One thin twist hangs over the middle of the forehead, as it was traced."""
    trace = np.array(
        [[338, 156], [343, 164], [343, 173], [335, 183], [333, 192], [340, 201]]
        + [[341, 209], [336, 216], [341, 223]],
        float,
    )
    k = np.linspace(0, len(trace) - 1, NODES)
    image = np.column_stack([np.interp(k, range(len(trace)), c) for c in trace.T])
    path = efiong_brows.onto(image, tree, landmarks, camera, turn)
    s = np.linspace(0, 1, NODES)
    path[:, 1] -= 0.0030 + 0.0016 * np.sin(5 * s) + 0.0010 * s
    return path


def choose(tries, over, radius, skin, mask, rng):
    """Of the courses tried for each rope, the one that covers most bare skin."""
    p, n = scatter(rng, skin, mask**2, 5000)
    bare = np.ones(len(p), bool)
    best = np.zeros(len(radius), int)
    for i in rng.permutation(len(radius)):
        cover = []
        for path in tries[:, i]:
            away = path[2:, None] - p
            height = (away * n).sum(2)
            beside = np.linalg.norm(away - height[:, :, None] * n, axis=2)
            over_it = (beside < 1.1 * radius[i]) & (abs(height) < 0.030)
            cover.append(over_it.any(0))
        gain = np.array([(c & bare).sum() for c in cover]) / max(map(np.sum, cover))
        best[i] = np.argmax(gain - over[:, i] / 0.0015)
        bare &= ~cover[best[i]]
    print(f"Ropes leave {bare.mean():.0%} of the bed open", flush=True)
    return tries[best, np.arange(len(radius))]


def lay(skin, mask, inside, bed, edge, landmarks, count, lock):
    """Centre lines of all the ropes, their lengths and their thickness."""
    rng = np.random.default_rng(7126)
    eye = landmarks[36:48].mean(0)
    p, n, deep = roots(skin, mask, inside, eye, count)
    full = smooth(0.003, 0.024, deep)
    full *= 0.55 + 0.45 * smooth(-0.035, 0.03, p[:, 2] - eye[2])
    length = rng.uniform(0.031, 0.046, count) * (0.66 + 0.34 * full)
    radius = rng.uniform(0.0053, 0.0066, count) * (0.78 + 0.22 * full)
    # One in four stands clear of the rest. Those at the back lie lower.
    back = smooth(0.045, 0.110, p[:, 1] - eye[1])
    length *= 1 - 0.09 * back
    stand = (rng.random(count) < 0.27) * (1 - 0.5 * back)
    # Of many courses for each rope, take one that keeps off the face. Shorten
    # the ropes that have none.
    for turn, attempts in enumerate((8, 8, 8, 24)):
        tries = np.stack(
            [courses(p, n, deep, length, stand, eye, rng) for _ in range(attempts)]
        )
        facing = np.tile(np.repeat(n, NODES, axis=0), (attempts, 1))
        out = edge(tries.reshape(-1, 3), landmarks, facing)
        out = out.reshape(attempts, count, NODES)
        _, y, z = np.moveaxis(tries - eye, -1, 0)
        out -= 0.02 * smooth(0.030, 0.012, z) * smooth(0.072, 0.060, y)
        # On the forehead the knobs make the hairline, and may hang over it.
        out += 0.002 * smooth(0.045, 0.060, z) * smooth(0.030, 0.010, y)
        over = np.maximum(0.0005 - out, 0).sum(2)
        if turn < 3:
            length = np.where(over.min(0) > 0.001, 0.80 * length, length)
    paths = choose(tries, over, radius, skin, mask, rng)
    paths = settle(paths, length, radius, skin, bed)
    middle = np.argmin(np.linalg.norm(p - lock[0], axis=1))
    paths[middle], radius[middle] = lock, 0.0031
    length[middle] = np.linalg.norm(np.diff(lock, axis=0), axis=1).sum()
    return paths, length, radius


def finer(paths, times=5):
    """A smooth curve through the nodes of each rope, and how far along it."""
    p = np.concatenate(
        (
            2 * paths[:, :1] - paths[:, 1:2],
            paths,
            2 * paths[:, -1:] - paths[:, -2:-1],
        ),
        axis=1,
    )
    a, b, c, d = (p[:, i : p.shape[1] - 3 + i, None] for i in range(4))
    t = np.linspace(0, 1, times, endpoint=False)[:, None]
    curve = b + 0.5 * t * (
        c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a))
    )
    curve = np.concatenate((curve.reshape(len(paths), -1, 3), paths[:, -1:]), axis=1)
    step = np.linalg.norm(np.diff(curve, axis=1), axis=2)
    return curve, np.pad(np.cumsum(step, axis=1), ((0, 0), (1, 0)))


def sample(curve, far, stations):
    """Points and directions at these distances. Past the end it runs straight."""
    points = np.empty((*stations.shape, 3))
    for i, s in enumerate(stations):
        for axis in range(3):
            points[i, :, axis] = np.interp(s, far[i], curve[i, :, axis])
        past = np.maximum(s - far[i, -1], 0)[:, None]
        points[i] += past * norm(curve[i, -1:] - curve[i, -5:-4])
    ahead = norm(np.gradient(points, axis=1))
    return points, ahead


def frames(ahead, rng):
    """Two directions across each rope that turn no more than it does."""
    u = np.empty_like(ahead)
    last = rng.normal(size=(len(ahead), 3))
    for k in range(ahead.shape[1]):
        last = norm(flat(last, ahead[:, k]))
        u[:, k] = last
    return u, np.cross(ahead, u)


class Groom:
    """Parts of one mesh, each in the layout that coils.join takes."""

    def __init__(self):
        self.parts, self.count = [], 0

    def add(self, points, faces, uv, normals, tint, cover, sky, slot, bind=None):
        n = len(points)
        rgba = np.ones((n, 4))
        rgba[:, :3] = np.broadcast_to(np.asarray(tint, float).T, (3, n)).T
        rgba[:, 3] = cover
        self.parts.append(
            (
                points,
                (faces + self.count).tolist(),
                uv[faces] if len(uv) == n else uv,
                np.full(len(faces), slot),
                rgba.clip(0, 1),
                normals,
                np.broadcast_to(sky, n),
                # Hair with a root moves with the face at that place.
                np.zeros((n, 3)) if bind is None else bind,
            )
        )
        self.count += n

    def mesh(self, materials):
        points, faces, uv, slots, *rest = zip(*self.parts, strict=True)
        faces = [face for part in faces for face in part]
        uv = [tex.reshape(-1, 2) for tex in uv]
        print("Coil triangles", sum(len(f) - 2 for f in faces), flush=True)
        slots = np.concatenate(slots)
        paint, normals, sky, roots = rest
        return coils.join(
            points, faces, uv, slots, paint, normals, sky, roots, materials
        )


def cores(paths, length, radius, sides, rings, rng):
    """Solid ropes that swell where the picture on them does."""
    count = len(paths)
    scale = radius / sheet.GIRTH
    curve, far = finer(paths)
    # The last rings make a neck and a knob. The point after them closes it.
    tail = scale[:, None] * [0.0110, 0.0060, 0.0016, 0.0]
    body = np.linspace(0.12, 1, rings, endpoint=False)
    body = body * (length - tail[:, 0])[:, None]
    s = np.concatenate((body, length[:, None] - tail), axis=1)
    middle, ahead = sample(curve, far, s)
    u, v = frames(ahead, rng)
    start = rng.uniform(0, sheet.STRIP[0], (count, 1))
    turn = np.linspace(0, 1, sides + 1)
    along = start + s / scale[:, None]
    ridge = sheet.lump(along[..., None], turn * sheet.STRIP[1])
    girth = np.append(np.ones(rings), [0.76, 1.18, 0.74, 0.0])
    size = radius[:, None] * girth * rng.uniform(0.90, 1.10, s.shape) * CORE
    size = size[..., None] * (0.74 + 0.34 * ridge)
    angle = -2 * np.pi * turn
    spoke = (
        np.cos(angle)[:, None] * u[:, :, None] + np.sin(angle)[:, None] * v[:, :, None]
    )
    points = middle[:, :, None] + size[..., None] * spoke
    slope = np.gradient(size, axis=1) / np.gradient(s, axis=1)[..., None]
    normals = norm(spoke - slope.clip(-1.2, 1.2)[..., None] * ahead[:, :, None])
    normals[:, -1] = ahead[:, -1, None]
    row = sheet.STRIP_ROW + 1.5 + (sheet.STRIP_ROWS - 3) * turn
    uv = np.stack(
        np.broadcast_arrays((along / sheet.STRIP[0])[..., None], row / sheet.SIZE),
        -1,
    )
    at = np.arange(points[..., 0].size).reshape(points.shape[:3])
    a, b, c, d = at[:, :-1, :-1], at[:, 1:, :-1], at[:, 1:, 1:], at[:, :-1, 1:]
    faces = np.concatenate(
        (
            np.stack((a, b, c), -1)[:, :-1].reshape(-1, 3),
            np.stack((a, c, d), -1).reshape(-1, 3),
        )
    )
    out = np.broadcast_to((s / length[:, None])[..., None], points.shape[:3])
    return points, faces, uv, normals, out


def halos(paths, length, radius, planes, rng):
    """Pictures of a whole twist that cross in the middle of each rope."""
    count = len(paths)
    scale = radius / sheet.GIRTH
    curve, far = finer(paths)
    first = np.maximum(length - sheet.END * scale, 0.10 * length)
    last = length + (sheet.SIDE_METRES - sheet.END) * scale
    bend = length - 0.0115 * scale
    s = np.stack((first, 0.5 * (first + bend), bend, length - 0.002 * scale, last), 1)
    middle, ahead = sample(curve, far, s)
    u, v = frames(ahead, rng)
    x = (sheet.END - (length[:, None] - s) / scale[:, None]) / sheet.SIDE_METRES
    # Each one winds round the rope. Flat, they make a star when a twist points
    # at the camera.
    wind = np.array([0, 0.30, 0.65, 1.20, 1.75])[:, None]
    wind = wind * rng.choice([-1, 1], (count, 1, 1))
    out = []
    for plane in range(planes):
        angle = np.pi * (plane + rng.uniform(0, 1, (count, 1, 1))) / planes + wind
        across = np.cos(angle) * u + np.sin(angle) * v
        half = sheet.SIDE_SIZE[1] / sheet.SIDE_SIZE[0] * sheet.SIDE_METRES / 2
        points = np.stack(
            [middle + k * half * scale[:, None, None] * across for k in (-1, 1)], 2
        )
        picture = rng.integers(0, len(sheet.SIDES), count)
        flip = rng.integers(0, 2, count)
        row = np.array(sheet.SIDES)[picture][:, None] + 1.5
        edges = [row + 189 * abs(k - flip[:, None]) for k in (0, 1)]
        column = sheet.SIDE + (sheet.SIDE_SIZE[0] - 2) * x
        uv = np.stack([np.stack(np.broadcast_arrays(column, e), -1) for e in edges], 2)
        # Its hairs are round, so they face outwards on both sides of the rope.
        normals = np.stack([across * k for k in (-1, 1)], 2)
        normals[:, -1] += 1.2 * ahead[:, -1, None]
        at = np.arange(points[..., 0].size).reshape(points.shape[:3])
        faces = np.stack((at[:, :-1, 0], at[:, 1:, 0], at[:, 1:, 1], at[:, :-1, 1]), -1)
        along = np.repeat((s / length[:, None])[:, :, None], 2, axis=2)
        out.append(
            (
                points.reshape(-1, 3),
                faces.reshape(-1, 4),
                uv.reshape(-1, 2) / sheet.SIZE,
                norm(normals).reshape(-1, 3),
                along.ravel(),
            )
        )
    return out


def bed(groom, skin, mask, depth, inside, budget, heights, ranks):
    """A dense mat under the ropes, which frays over its last millimetres."""
    p, n, f, near = coils.patch(skin, mask, budget, 0.10)
    x, y, z = p.T
    border = inside[near] + 0.0016 * np.sin(611 * x + 309 * y) * np.cos(487 * z)
    axis = abs(n[f].mean(1)).argmax(1)
    axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
    flat_uv = np.take_along_axis(p[f], axes[:, None, :], axis=2) / sheet.PERIOD
    ids = f.ravel()
    parts = []
    for i, height in enumerate(heights):
        share = smooth(-0.0010, 0.0065, border)
        if height == heights[-1] and len(heights) > 1:
            share = 0.72 * share * smooth(0.001, 0.007, border)
        q = flat_uv + np.array([0.37, 0.61]) * i
        q -= np.floor(q.mean(axis=1))[:, None]
        gap = sheet.GUTTER / sheet.REPEAT - 0.004
        uv = (sheet.GUTTER + sheet.REPEAT * q.clip(-gap, 1 + gap)) / sheet.SIZE
        points = p + (0.0004 + height * depth[near])[:, None] * n
        # Well inside, even the lowest curls stay clear of the cutoff.
        needed = np.interp(1 - share, np.linspace(0, 1, 101), ranks)
        needed = needed * (1 - 0.4 * share)
        cover = np.where(share > 0.004, np.clip(sheet.CUTOFF / needed, 0, 1), 0)
        parts.append((points[ids], uv.reshape(-1, 2), n[ids], cover[ids], height))
    return parts


def fringe(skin, inside, eye, count, rng):
    """Short hairs that thin out from the bed onto the bare skin."""
    p, n, t, _ = skin
    # The way out of the hair, from how the distance changes over the skin.
    way = np.zeros_like(p)
    for a, b in ((0, 1), (1, 2), (2, 0)):
        d = p[t[:, b]] - p[t[:, a]]
        rise = (inside[t[:, b]] - inside[t[:, a]]) / np.maximum((d**2).sum(1), 1e-10)
        for corner in t.T:
            np.add.at(way, corner, -rise[:, None] * d)
    weight = smooth(-0.0015, 0.0035, inside) * smooth(0.0100, 0.0055, inside)
    # The nape and the skin behind the ears carry fewer of them.
    weight *= 0.35 + 0.65 * smooth(-0.02, 0.02, p[:, 2] - eye[2])
    i = np.arange(len(p))
    base, up, chosen = scatter(rng, (p, n, t, None), weight, count, field=i)
    tree = KDTree(len(p))
    for k, point in enumerate(p):
        tree.insert(point, k)
    tree.balance()
    chosen = np.array([tree.find(point)[1] for point in base])
    out = norm(norm(flat(way[chosen], up)) + rng.normal(0, 0.55, base.shape))
    ahead = norm(norm(flat(out, up)) + rng.uniform(0.22, 0.75, (count, 1)) * up)
    across = norm(np.cross(ahead, up))
    size = sheet.TILE_METRES * rng.uniform(0.50, 1.05, (count, 1))
    size *= 0.75 + 0.25 * smooth(-0.004, 0.003, inside[chosen])[:, None]
    base = base + 0.0001 * up
    points = np.stack(
        [
            base + size * (h * ahead + k * across)
            for h, k in ((0, -0.5), (0, 0.5), (1, 0.5), (1, -0.5))
        ],
        1,
    )
    corner = np.array([[1, 1], [63, 1], [63, 62], [1, 62]], float)
    tile = rng.integers(0, sheet.TILES, count) * sheet.TILE
    uv = corner + np.column_stack((tile, np.full(count, sheet.TILE_ROW)))[:, None]
    return points, uv / sheet.SIZE, up


def open_sky(points, normals, tree, reach=0.030):
    """The share of the sky that hair and skin leave open at each point."""
    k = np.arange(20) + 0.5
    angle, r = k * np.pi * (3 - np.sqrt(5)), np.sqrt(k / 20)
    rays = np.column_stack((r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - k / 20)))
    side = norm(np.cross(normals, [0.31, 0.92, 0.23]))
    other = np.cross(normals, side)
    ways = (
        rays[:, 0, None, None] * side
        + rays[:, 1, None, None] * other
        + rays[:, 2, None, None] * normals
    )
    start = points + 0.0010 * normals
    seen = np.zeros(len(points))
    for way in ways:
        for i, (p, d) in enumerate(zip(start, way)):
            seen[i] += tree.ray_cast(Vector(p), Vector(d), reach)[0] is None
    return seen / len(rays)


def build(o, landmarks, folder, level, growth, edge, camera, turn):
    """The whole groom as one game mesh: twists, then everything loose."""
    ropes, sides, rings, planes, budget, heights, short = LEVELS[level]
    rng = np.random.default_rng(2207)
    skin = surface(o)
    mask, _, depth = growth
    if len(mask) != len(skin[0]):
        raise ValueError("Groom the neutral mesh before subdivision")
    inside = edge(skin[0], landmarks)
    image, relief, ranks = sheet.atlas(folder)
    groom = Groom()
    solid, cards = [], []
    # Past the near level his loose hairs are drawn with his twists, one
    # draw for both.
    fuzz = 0 if level else 1
    if ropes:
        head = BVHTree.FromPolygons(
            skin[0].tolist(), skin[2].tolist(), all_triangles=True
        )
        lock = forelock(head, landmarks, camera, turn)
        course = lay(skin, mask, inside, depth, edge, landmarks, ropes, lock)
        points, faces, uv, normals, out = cores(*course, sides, rings, rng)
        solid.append((points.reshape(-1, 3), faces))
        cards = halos(*course, planes, rng)
    beds = bed(groom, skin, mask, depth, inside, budget, heights, ranks)
    corners = [skin[0], *(p for p, _ in solid)]
    triangles = [skin[2], *(f for _, f in solid)]
    offset = np.cumsum([0, *(len(p) for p in corners)])
    tree = BVHTree.FromPolygons(
        np.vstack(corners).tolist(),
        np.vstack([f + k for f, k in zip(triangles, offset)]).tolist(),
        all_triangles=True,
    )
    for points_, uv_, normals_, cover, height in beds:
        sky = open_sky(points_, normals_, tree, 0.022)
        shade = (0.10 + 0.32 * sky) * height
        quads = np.arange(len(points_)).reshape(-1, 3)
        groom.add(points_, quads, uv_, normals_, shade, cover, sky, 0)
    if ropes:
        shape = points.shape[:3]
        flat_points, flat_normals = points.reshape(-1, 3), normals.reshape(-1, 3)
        sky = open_sky(flat_points, flat_normals, tree)
        tone = rng.uniform(0.74, 1.0, (ropes, 1, 1))
        shade = (0.52 + 0.48 * sky) * np.broadcast_to(tone, shape).ravel()
        # The ends have been in the sun for longest.
        end = out.ravel() ** 2.4
        shade = (shade * (0.46 + 0.60 * end))[:, None] * (
            1 - end[:, None] * [0.0, 0.08, 0.15]
        )
        cover = sheet.CUTOFF / sheet.EDGE
        groom.add(
            flat_points, faces, uv.reshape(-1, 2), flat_normals, shade, 1.0, sky, 0
        )
        for points_, faces_, uv_, normals_, out in cards:
            sky = 0.62 + 0.38 * smooth(0.15, 0.8, out)
            shade = sky * (0.46 + 0.54 * out.clip(0, 1) ** 2.4)
            groom.add(points_, faces_, uv_, normals_, shade, cover, sky, fuzz)
    if short:
        points_, uv_, up = fringe(skin, inside, landmarks[36:48].mean(0), short, rng)
        groom.add(
            points_.reshape(-1, 3),
            np.arange(4 * short).reshape(-1, 4),
            uv_.reshape(-1, 2),
            np.repeat(up, 4, axis=0),
            0.55,
            sheet.CUTOFF / sheet.EDGE,
            0.8,
            fuzz,
        )
    if level < 2:
        efiong_brows.grow(groom, o, landmarks, camera, turn, level)
    twists = coils.material((image, relief), "Twists", sheet.CUTOFF)
    # A rope is closed. The cards drawn with it farther off show from both sides.
    twists.use_backface_culling = level == 0
    loose = coils.material((image, relief), "Loose hair", sheet.CUTOFF)
    for m, rough, shine, strength in (
        (twists, 0.72, 0.045, 0.60),
        (loose, 0.80, 0.030, 0.0),
    ):
        nodes = m.node_tree.nodes
        nodes["Principled BSDF"].inputs["Roughness"].default_value = rough
        nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = shine
        nodes["Normal Map"].inputs["Strength"].default_value = strength
    bpy.context.view_layer.update()
    return groom.mesh([twists, loose])
