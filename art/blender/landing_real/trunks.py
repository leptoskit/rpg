"""Where each trunk near the walk stands and how thick it is, measured from the finished mesh.

The game reads these from look.json and puts an obstacle round each one.
"""

import json
import struct
from collections import defaultdict

import numpy as np

CHEST = 1.3  # Above the clay, in metres.
REACH = (0.06, 0.25, 0.6, 1.0)  # Where the roots are measured. A stilt root stands widest at one of these.
EDGE = -0.7  # Trees that stand lower than this are in the creek, out of reach.
NEAR = np.array([[-24, -37], [24, 12]])  # Corners of the ground about the walk, x and z.
BARK = ("bush mango bark", "tidal bark", "palm bark", "oil palm trunk", "branch bark")
TREES = ("bush mango", "mangrove", "path palm_stem", "overhanging branch")
# Wood that is no tree: the roots that lie on the shoulder, and in their mesh the stems of the forest behind it,
# which stand beyond the brush, out of reach.
LOOSE = ("bush mango roots",)
WIDEST = 3.5  # No tree here stands on roots that reach further. What does is several things in one mesh.
CLAY = ("landing_ground", "footing clay", "clay beyond", "turning bank", "tidal fringe")


def read(path):
    with path.open("rb") as f:
        f.seek(12)
        size, _ = struct.unpack("<II", f.read(8))
        doc = json.loads(f.read(size))
        f.read(8)
        return doc, f.read()


def values(doc, blob, index):
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
    width = {"VEC3": 3, "SCALAR": 1}[a["type"]]
    start = view.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.frombuffer(blob, kind, a["count"] * width, start).reshape(-1, width)


def turned(node, points):
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    axis = np.array([x, y, z])
    points = points * node.get("scale", (1, 1, 1))
    points = points + 2 * np.cross(axis, np.cross(axis, points) + w * points)
    return points + node.get("translation", (0, 0, 0))


def parts(doc, blob, names):
    """World points and triangles of every part whose node's name starts with one of `names`."""
    for node in doc["nodes"]:
        if "mesh" in node and node["name"].startswith(names):
            for part in doc["meshes"][node["mesh"]]["primitives"]:
                points = values(doc, blob, part["attributes"]["POSITION"]).astype(float)
                faces = values(doc, blob, part["indices"]).reshape(-1, 3)
                yield node, doc["materials"][part["material"]]["name"], turned(node, points), faces


def ground(doc, blob):
    """A function that gives the height of the clay at x, z."""
    corners = np.vstack([points[faces] for _, _, points, faces in parts(doc, blob, CLAY)])
    a, u, v = corners[:, 0], corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    area = u[:, 0] * v[:, 2] - u[:, 2] * v[:, 0]
    flat = abs(area) > 1e-9
    a, u, v, area = a[flat], u[flat], v[flat], area[flat]

    def height(x, z):
        dx, dz = x - a[:, 0], z - a[:, 2]
        s = (dx * v[:, 2] - dz * v[:, 0]) / area
        t = (dz * u[:, 0] - dx * u[:, 2]) / area
        under = (s >= -1e-6) & (t >= -1e-6) & (s + t <= 1 + 1e-6)
        return (a[:, 1] + s * u[:, 1] + t * v[:, 1])[under].max(initial=-np.inf)

    return height


def loops(points, faces, height):
    """The outlines where a level cut at `height` meets the mesh, as arrays of points."""
    above = points[faces][:, :, 1] > height
    cut = faces[above.any(1) & ~above.all(1)]
    # Points shared by two triangles join their pieces, whatever the seams between them.
    keys = np.unique(np.round(points, 4), axis=0, return_inverse=True)[1].ravel()
    ends, joined = {}, defaultdict(set)
    for face in cut:
        edge = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            a, b = sorted((face[i], face[j]), key=lambda k: keys[k])
            if (points[a][1] > height) != (points[b][1] > height):
                key = keys[a], keys[b]
                t = (height - points[a][1]) / (points[b][1] - points[a][1])
                ends[key] = points[a] + t * (points[b] - points[a])
                edge.append(key)
        joined[edge[0]].add(edge[1])
        joined[edge[1]].add(edge[0])
    while joined:
        front, loop = [next(iter(joined))], set()
        while front:
            key = front.pop()
            if key in joined:
                loop.add(key)
                front.extend(joined.pop(key))
        yield np.array([ends[k] for k in loop])


def measure(path):
    """One record per trunk: its node, its middle at chest height, its radius there and the reach of its roots.

    Nothing of the tree below a metre stands further from that middle than `roots`.
    """
    doc, blob = read(path)
    clay = ground(doc, blob)
    found = []
    for node, material, points, faces in parts(doc, blob, TREES):
        if node["name"].startswith(LOOSE):
            continue
        x, _, z = points[points[:, 1] < points[:, 1].min() + 0.6].mean(0)
        if not material.startswith(BARK) or not ((NEAR[0] < [x, z]) & ([x, z] < NEAR[1])).all():
            continue
        foot = clay(x, z)
        rings = [r for r in loops(points, faces, foot + CHEST) if len(r) > 3]
        if foot < EDGE or not rings:
            continue
        # The trunk is the thickest thing at chest height.
        ring = max(rings, key=lambda r: np.ptp(r, axis=0).sum())
        middle = (ring.max(0) + ring.min(0)) / 2
        low = np.vstack([ring, *(loop for height in REACH for loop in loops(points, faces, foot + height))])
        roots = float(np.hypot(*(low - middle)[:, [0, 2]].T).max())
        if roots > WIDEST:
            raise ValueError(f"{node['name']} is no single tree: it reaches {roots:.1f} m from its trunk")
        found.append(
            {
                "node": node["name"],
                "at": [round(float(v), 3) for v in (middle[0], foot, middle[2])],
                "radius": round(float(np.hypot(*(ring - middle)[:, [0, 2]].T).max()), 3),
                "roots": round(roots, 3),
            }
        )
    return found
