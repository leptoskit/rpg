"""Eyes, teeth, lashes and face shapes for anyone built on the base mesh."""

import os

import numpy as np

import human
from human import BODY_VERTICES
from kit import smoothstep
from mesh import Part, number_grid

# The names every speaking character has, in the order they are stored.
EXPRESSIONS = ("blink_l", "blink_r", "brows_up", "brows_down", "smile", "grin", "frown", "worry", "surprise",
               "jaw_open")
MOUTHS = ("say_pp", "say_ff", "say_th", "say_dd", "say_kk", "say_ch", "say_ss", "say_nn", "say_rr", "say_aa", "say_e",
          "say_i", "say_o", "say_u")
SHAPES = EXPRESSIONS + MOUTHS

# Each expression as a sum of face units: ARKit-style names, `*` for both sides.
RECIPES = {
    "blink_l": {"eyeBlinkLeft": 1.0},
    "blink_r": {"eyeBlinkRight": 1.0},
    "brows_up": {"browInnerUp": 1.2, "browOuterUp*": 1.25, "eyeWide*": 0.2},
    "brows_down": {"browDown*": 1.7, "eyeSquint*": 0.5},
    # Lips closed. The cheeks and lower lids carry it, or it is a smirk.
    "smile": {"mouthSmile*": 0.95, "mouthDimple*": 0.30, "cheekSquint*": 1.10, "eyeSquint*": 0.65, "browOuterUp*": 0.30},
    # All his teeth, and too big for his face.
    "grin": {"mouthSmile*": 1.20, "mouthStretch*": 0.30, "cheekSquint*": 1.45, "eyeSquint*": 0.90, "mouthUpperUp*": 0.80,
             "mouthLowerDown*": 0.45, "jawOpen": 0.46, "browOuterUp*": 0.65, "browInnerUp": 0.40},
    "frown": {"mouthFrown*": 1.5, "browDown*": 1.3, "mouthShrugLower": 0.8, "mouthPucker": 0.2, "eyeSquint*": 0.3},
    "worry": {"browInnerUp": 1.9, "browDown*": 0.35, "mouthFrown*": 1.0, "mouthStretch*": 0.35, "eyeWide*": 0.35, "mouthPress*": 0.3},
    "surprise": {"browInnerUp": 1.0, "browOuterUp*": 1.2, "eyeWide*": 1.0, "jawOpen": 0.62, "mouthFunnel": 0.55},
    "jaw_open": {"jawOpen": 1.0},
}
# What some mouth shapes need on top of their viseme.
MORE = {"say_aa": {"jawOpen": 0.30, "mouthFunnel": 0.20}}


def unit_offsets(base, folder, recipe):
    total = np.zeros_like(base.positions)
    for name, amount in recipe.items():
        for side in ("Left", "Right") if name.endswith("*") else ("",):
            total += amount * base.target(os.path.join(folder, name.rstrip("*") + side + ".target"))
    return total


def eyeballs(base, points):
    """Centre and radius of each eye, left first."""
    out = []
    for side in "lr":
        eye = points[base.vertices[f"helper-{side}-eye"]]
        out.append(((eye.max(0) + eye.min(0)) / 2, np.ptp(eye[:, 0]) / 2))
    return out


def shapes(base, points, faceunits, visemes, scale):
    """Offsets in metres for every face shape, on every base vertex.

    `scale` is how much larger this head is than the base's.
    """
    canon = base.positions[: BODY_VERTICES] * 10
    out = {}
    for name in EXPRESSIONS:
        out[name] = unit_offsets(base, faceunits, RECIPES[name]) * human.SCALE * scale
    for name in MOUTHS:
        file = {"pp": "PP", "ff": "FF", "th": "TH", "dd": "DD", "ch": "CH", "ss": "SS", "rr": "RR", "e": "E", "i": "I",
                "o": "O", "u": "U"}.get(name[4:], name[4:])
        out[name] = base.target(os.path.join(visemes, f"viseme_{file}.target")) * human.SCALE * scale
        out[name] += unit_offsets(base, faceunits, MORE.get(name, {})) * human.SCALE * scale

    # A grown face folds beside the mouth and the eye. A child's cheek only gets rounder.
    x, y, z = (base.positions * 10).T
    x = np.abs(x)
    cheek = np.minimum.reduce([(x - 2.8) / 1.2, (8.0 - x) / 1.5, (y - 61.0) / 2.0, (72.0 - y) / 1.6, (z - 4.0) / 2.0])
    temple = np.minimum.reduce([(x - 4.8) / 0.6, (8.6 - x) / 1.0, (y - 70.0) / 1.0, (76.0 - y) / 1.2, (z - 3.0) / 2.0])
    inward = np.maximum(cheek, temple)
    fade = 0.85 * smoothstep(0, 1, inward)[:, None]
    for name in ("smile", "grin"):
        out[name] += fade * (human.calm(out[name], base.groups["body"][:, :, 0], inward > 0) - out[name])

    # Close the lids over these eyes, whatever their size.
    for side in "lr":
        offset = out[f"blink_{side}"]
        x = canon[:, 0] * (1 if side == "l" else -1)
        upper = np.where((np.abs(x - 3.3) < 0.5) & (offset[: BODY_VERTICES, 1] < 0.8 * offset[: BODY_VERTICES, 1].min()))[0]
        lower = np.where((np.abs(x - 3.3) < 0.5) & (np.abs(canon[:, 1] - 72.47) < 0.12) & (canon[:, 2] > 13.6))[0]
        gap = points[upper, 1].min() - points[lower, 1].max()
        travel = -(offset[upper, 1].mean() - offset[lower, 1].mean())
        offset *= np.clip((gap + 0.0006) / travel, 0.8, 2.2)

    # No lid may pass through an eye.
    for offset in out.values():
        for center, radius in eyeballs(base, points):
            moved = points[: BODY_VERTICES] + offset[: BODY_VERTICES]
            away = moved - center
            distance = np.linalg.norm(away, axis=1)
            rest = np.linalg.norm(points[: BODY_VERTICES] - center, axis=1)
            floor = np.minimum(radius * 1.035, rest)
            short = (np.abs(offset[: BODY_VERTICES]).max(1) > 1e-6) & (distance < floor) & (away[:, 2] > 0)
            offset[: BODY_VERTICES][short] += away[short] * (floor[short] / distance[short] - 1)[:, None]
    return out


def turned(points, hinge, degrees):
    """Offsets of points carried round the jaw hinge."""
    a = np.radians(degrees)
    y, z = points[:, 1] - hinge[1], points[:, 2] - hinge[2]
    moved = np.stack([points[:, 0], hinge[1] + y * np.cos(a) - z * np.sin(a), hinge[2] + y * np.sin(a) + z * np.cos(a)], 1)
    return moved - points


def grid(points, closed_uv=None):
    """Triangles and UVs for a (rows, columns, 3) grid, facing along rows x columns."""
    rows, columns = points.shape[:2]
    i, j = np.meshgrid(np.arange(columns - 1), np.arange(rows - 1))
    a = (j * columns + i).ravel()
    quads = np.stack([a, a + columns, a + columns + 1, a + 1], 1)
    if closed_uv is None:
        u, v = np.meshgrid(np.linspace(0, 1, columns), np.linspace(1, 0, rows))
        closed_uv = np.stack([u, v], -1)
    flat, uv = points.reshape(-1, 3), closed_uv.reshape(-1, 2)
    triangles = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
    corner = flat[triangles]
    solid = np.linalg.norm(np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0]), axis=1) > 1e-12
    return flat, triangles[solid], uv[triangles[solid]]


IRIS = 0.60  # radius of the iris as a share of the eye's
CORNEA = 0.085  # how far the clear dome stands out, as a share of the eye's radius


def eye(center, radius, segments=22, rings=9):
    """The front of an eyeball with a raised cornea. `carried` holds its own map."""
    reach = np.radians(np.array([0, 9, 18, 27, 36, 44, 54, 70, 92]))[:rings]
    around = np.linspace(0, 2 * np.pi, segments + 1)
    flat = np.sin(reach)
    # The dome is steepest at the edge of the iris, which is where light catches.
    dome = CORNEA * np.clip(1 - (flat / (IRIS * 1.12)) ** 2, 0, 1) ** 1.0
    size = radius * (1 + dome)
    points = np.stack([
        center[0] + np.outer(size * np.sin(reach), np.sin(around)),
        center[1] + np.outer(size * np.sin(reach), np.cos(around)),
        center[2] + np.outer(size * np.cos(reach), np.ones_like(around)),
    ], -1)
    disc = np.stack([np.outer(reach / reach[-1], np.sin(around)), np.outer(reach / reach[-1], np.cos(around))], -1) * 0.5 + 0.5
    flat_points, triangles, uv = grid(points, disc)
    triangles, uv = triangles[:, ::-1], uv[:, ::-1]
    out = facing(flat_points, triangles, uv, center)
    out.carried["eye"] = np.stack([np.outer(np.sin(reach), np.sin(around)).ravel(), np.outer(np.sin(reach), np.cos(around)).ravel(),
                                   np.repeat(reach, segments + 1)], 1)
    number_grid(out, points.shape)
    return out


def facing(points, triangles, uv, center):
    """A part whose faces point away from `center`, with vertices welded."""
    key, index = np.unique(np.round(points, 7), axis=0, return_inverse=True)
    corner = points[triangles]
    normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
    if (normal * (corner.mean(1) - center)).sum() < 0:
        triangles, uv = triangles[:, ::-1], uv[:, ::-1]
    part = Part(points, triangles, uv)
    # Average normals across the seam where the grid closes.
    total = np.zeros((len(key), 3))
    np.add.at(total, index.ravel(), part.normals)
    part.normals = total[index.ravel()]
    part.normals /= np.maximum(np.linalg.norm(part.normals, axis=1, keepdims=True), 1e-9)
    return part


TALL = (0.0, 0.50, 0.92, 1.0, 0.40)  # rows down a tooth and up its back


def teeth(marker, upper, gap=0.10, seed=1):
    """A row of a child's teeth: big new front ones with a small gap between.

    `marker` is where the base mesh keeps its own teeth.
    """
    rng = np.random.default_rng(seed)
    low, high = marker.min(0), marker.max(0)
    half, front, back = (high[0] - low[0]) / 2 * 0.98, high[2], low[2]
    sizes = np.array([0.23, 0.17, 0.17, 0.21, 0.24]) if upper else np.array([0.16, 0.165, 0.17, 0.20, 0.24])
    edges = np.concatenate([[0], np.cumsum(sizes)])
    edges = edges / edges[-1]
    tall = (high[1] - low[1]) * (1.22 if upper else 0.44)
    root = high[1] - (high[1] - low[1]) * 0.18 if upper else low[1] + (high[1] - low[1]) * 0.18
    way = -1 if upper else 1
    columns = []
    for side in (-1, 1):
        for k in range(len(sizes)) if side > 0 else reversed(range(len(sizes))):
            for t in (0.02, 0.28, 0.72, 0.98):
                t = t if side > 0 else 1 - t
                s = side * (edges[k] + (edges[k + 1] - edges[k]) * t)
                near = min(t, 1 - t)
                notch = 1.0 if near < 0.05 else 0.0
                middle = k == 0 and t < 0.05
                long = [1.0, 0.80, 0.86, 0.74, 0.70][k] if upper else [0.90, 0.92, 0.88, 0.78, 0.72][k]
                long += rng.uniform(-0.01, 0.01)
                columns.append((s + side * (gap * 0.09 if k == 0 and t < 0.05 else 0), notch + 0.9 * middle, long, near))
    rows = []
    for level in TALL:
        line = []
        behind = (0.0, 0.0, 0.0, 0.5, 1.0)[len(rows)]
        for s, notch, long, near in columns:
            angle = s * np.radians(82)
            inset = (0.0 if upper else 0.0016) + 0.0005 * notch + 0.0004 * (level > 0.9) + 0.0034 * behind + 0.0006 * (1 - level)
            a, b = half - inset, front - back - inset
            corner = 1 - 0.10 * (near < 0.05) * (level > 0.6)
            line.append((a * np.sin(angle), root + way * tall * level * long * corner, back + b * np.cos(angle) ** 0.9))
        rows.append(line)
    points = np.array(rows)
    flat, triangles, uv = grid(points)
    part = facing(flat, triangles, uv, np.array([0, points[..., 1].mean(), back + 0.3 * (front - back)]))
    level = np.repeat(TALL, len(columns))
    number_grid(part, points.shape)
    part.carried["tooth"] = np.stack([level, np.tile([c[1] for c in columns], len(TALL))], 1)
    return part


UPPER_LID = {"l": (6886, 6844, 6841, 6838, 6785, 6784, 6790, 6793, 6796, 6799)}


def lid_edge(base, side):
    """Vertices along the upper lid, from the nose outwards."""
    left = np.array(UPPER_LID["l"])
    if side == "l":
        return left
    mirror = base.positions[left] * (-1, 1, 1)
    return np.array([np.linalg.norm(base.positions[: BODY_VERTICES] - m, axis=1).argmin() for m in mirror])


def lashes(points, edge, center, side):
    """A thin wedge of lash along the upper lid. Returns the part and its lid vertices."""
    root = points[edge]
    t = np.linspace(0, 1, len(edge))
    long = 0.0006 + 0.0024 * np.sin(np.pi * np.clip(t * 0.86 + 0.08, 0, 1)) ** 0.8 * (0.55 + 0.6 * t)
    out = root - center
    out = out / np.linalg.norm(out, axis=1, keepdims=True)
    out = out * (1, 0.35, 1) + np.array([(0.15 if side == "l" else -0.15), 0, 0]) * t[:, None]
    out = out / np.linalg.norm(out, axis=1, keepdims=True)
    lift = np.array([0, 1.0, 0])
    base_line = root + out * 0.0004
    middle = root + out * long[:, None] * 0.6 + lift * long[:, None] * 0.05
    tip = root + out * long[:, None] + lift * long[:, None] * 0.38
    under = root + out * long[:, None] * 0.55 - lift * 0.0005
    rows = np.stack([base_line + lift * 0.0007, middle + lift * 0.0004, tip, under, base_line - lift * 0.0005])
    flat, triangles, uv = grid(rows)
    part = facing(flat, triangles, uv, (root.mean(0) + out.mean(0) * 0.001))
    return part, np.tile(edge, len(rows))
