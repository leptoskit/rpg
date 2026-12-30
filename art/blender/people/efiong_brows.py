"""Efiong's brows and lashes, as ribbons no wider than a few hairs.

The two edges of his right brow were traced on the front drawing. The hairs
stand up from the skin at the nose, lean outwards along the middle, and turn
down past the corner. The left brow is its mirror image, with its own hairs.
"""

import tomllib
from pathlib import Path

import bpy
import efiong_strands as sheet
import face
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from sculpt import smooth
from strands import norm, surface

# Hairs in each brow, spans along one, then upper and lower lashes of both eyes.
LEVELS = ((270, 2, 200, 24), (70, 1, 70, 0))
# Fit frame, in millimetres, to the drawing's axes.
AXES = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])


def trace():
    text = Path(__file__).with_name("efiong_fit.toml").read_text()
    brow = tomllib.loads(text)["brow"]
    return (np.array(brow[key], float) for key in ("across", "top", "bottom"))


def pictured(points, landmarks, camera, rotation):
    """Where these points of the head fall on the front drawing, in pixels."""
    q = (points - landmarks[36:48].mean(0)) @ AXES.T @ rotation * 1000
    return face.project(q, camera)


def mask(points, landmarks, camera, rotation):
    """How deep each point of the skin lies inside a brow, from 0 to 1."""
    across, top, bottom = trace()
    right = points * [1, 1, 1]
    # Fold his left side over onto the one that was traced.
    middle = landmarks[27, 0]
    right[:, 0] = middle - abs(points[:, 0] - middle)
    x, y = pictured(right, landmarks, camera, rotation).T
    order = np.argsort(across)
    high = np.interp(x, across[order], top[order])
    low = np.interp(x, across[order], bottom[order])
    ends = smooth(across.min() - 1, across.min() + 8, x)
    ends *= smooth(across.max(), across.max() - 12, x)
    inside = np.minimum(y - high, low - y)
    front = points[:, 1] < landmarks[36:48, 1].mean() + 0.026
    return smooth(1.5, 6.5, inside) * ends * front


def ribbons(groom, path, width, tint, texel, centre):
    """Flat strips that follow each path and face away from the head."""
    count, points = path.shape[:2]
    away = norm((path - centre) * [6, 0, 2] + [0, -1, 0])
    side = norm(np.cross(np.gradient(path, axis=1), away)) * width[..., None] / 2
    strip = np.stack((path - side, path + side), 2).reshape(-1, 3)
    base = np.arange(count * points).reshape(count, points)[:, :-1].ravel() * 2
    normals = np.repeat(away.reshape(-1, 3), 2, axis=0)
    uv = np.tile(np.array(texel), (len(strip), 1))
    tint = np.repeat(tint, 2 * points)
    faces = base[:, None] + [0, 1, 3, 2]
    roots = np.repeat(path[:, 0], 2 * points, axis=0)
    groom.add(strip, faces, uv, normals, tint, 1.0, 0.70, 1, roots)


def onto(image, tree, landmarks, camera, rotation):
    """The points of the skin that fall on these pixels of the front drawing."""
    ahead = Vector((0, 1, 0))
    point = np.tile(landmarks[21] - [0.015, 0.04, 0], (len(image), 1))
    for _ in range(6):
        gap = (image - pictured(point, landmarks, camera, rotation)) / camera[3] / 1000
        point[:, 0] += gap[:, 0]
        point[:, 2] -= gap[:, 1]
        for k, start in enumerate(point):
            start = Vector((start[0], landmarks[27, 1] - 0.04, start[2]))
            hit = tree.ray_cast(start, ahead)[0]
            if hit is None:
                raise ValueError("The brow leaves the face")
            point[k] = hit
    return point


def brow(rng, count, spans, tree, landmarks, camera, rotation):
    """Paths of the hairs in his right brow, rooted in the skin."""
    across, top, bottom = trace()
    u = rng.beta(1.22, 1.06, count)
    # Near the nose the hairs stand up and reach the top edge from below. On the
    # outer half they lie flat, so their roots fill all of it.
    v = rng.uniform(0, 1, count) ** 0.92 * np.interp(u, [0.35, 0.65], [0.86, 0.97])
    u += rng.normal(0, 0.012, count)
    k = np.linspace(0, 1, len(across))
    x, high, low = (np.interp(u, k, line) for line in (across, top, bottom))
    root = np.column_stack((x, low + v * (high - low)))
    rise = np.interp(u, [0, 0.10, 0.28, 0.55, 0.78, 1], [98, 74, 44, 26, 2, -24])
    rise = np.radians(rise - 26 * v * smooth(0.08, 0.4, u) + rng.normal(0, 9, count))
    scale = camera[3]
    reach = (
        scale
        * rng.uniform(4.6, 8.0, count)
        * np.interp(u, [0, 0.15, 0.7, 1], [0.62, 0.95, 0.95, 0.45])
    )
    t = np.linspace(0, 1, spans + 1)
    # They roll over towards the tail as they grow.
    bend = rise[:, None] - 0.45 * t
    step = (
        np.stack((-np.cos(bend), -np.sin(bend)), -1) * reach[:, None, None] * t[:, None]
    )
    paths = onto(
        (root[:, None] + step).reshape(-1, 2), tree, landmarks, camera, rotation
    )
    paths = paths.reshape(count, spans + 1, 3)
    paths[:, :, 1] -= 0.00010 + 0.00062 * np.sin(2.4 * t)
    return paths, u


def grow(groom, o, landmarks, camera, rotation, level):
    count, spans, upper, lower = LEVELS[level]
    rng = np.random.default_rng(3119)
    skin = surface(o)
    tree = BVHTree.FromPolygons(skin[0].tolist(), skin[2].tolist(), all_triangles=True)
    centre = landmarks[27]
    for side in (1, -1):
        paths, u = brow(rng, count, spans, tree, landmarks, camera, rotation)
        if side < 0:
            paths[..., 0] = 2 * centre[0] - paths[..., 0]
            for hair in paths:
                for i, q in enumerate(hair):
                    start = Vector((q[0], centre[1] - 0.04, q[2]))
                    hit = tree.ray_cast(start, Vector((0, 1, 0)))
                    lift = 0.00010 + 0.00062 * np.sin(2.4 * i / spans)
                    q[1] = hit[0][1] - lift
        width = 0.00037 * rng.uniform(0.72, 1.25, (count, 1))
        width = (
            width
            * np.linspace(1, 0.22, spans + 1)
            * (0.7 + 0.3 * smooth(1, 0.8, u))[:, None]
        )
        ribbons(groom, paths, width, rng.uniform(0.5, 1.8, count), sheet.BROW, centre)
    data = bpy.data.objects["hair_lashes"].data
    p = np.empty((len(data.points), 3), "f")
    data.attributes["position"].data.foreach_get("vector", p.ravel())
    paths = p.reshape(-1, 9, 3).astype(float)
    # None grow beside the tear ducts.
    ducts = np.linalg.norm(paths[:, None, 0] - landmarks[[39, 42]], axis=2)
    paths = paths[ducts.min(1) > 0.0048]
    above = paths[:, -1, 2] > paths[:, 0, 2]
    for chosen, limit, stations in ((above, upper, [0, 4, 8]), (~above, lower, [0, 8])):
        part = paths[chosen]
        part = part[rng.permutation(len(part))[:limit]][:, stations]
        if not len(part):
            continue
        part[:, :, 1] -= 0.00042
        if chosen is above:
            # Seen from the front a lash points at the viewer. Reach further.
            part[:, 1:, 1] += 0.5 * np.diff(part[:, :, 1], axis=1)
        thick = 0.00036 if chosen is above else 0.00020
        width = thick * rng.uniform(0.7, 1.25, (len(part), 1))
        width = width * np.linspace(1, 0.14, len(stations))
        ribbons(groom, part, width, np.ones(len(part)), sheet.LASH, centre)
