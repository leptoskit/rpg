"""The silk-cotton by the bend, in a frame tangent to the path. -Y faces the boy."""

from math import cos, sin, tau

import gpu_textures
import numpy as np
from landing_real import track
from mathutils.bvhtree import BVHTree
from place.geometry import Batch, mesh

AT = np.array([53.4, 106.0])
HEADING = np.arctan2(5.1, 2.8)
FRAME = np.array([[cos(HEADING), -sin(HEADING)], [sin(HEADING), cos(HEADING)]])


def path(landing, material=None):
    """Read the actual grade under the root. Never resample or write the released bank."""
    doc, b = gpu_textures.read(landing / "landing_lod0.glb")

    def data(i, n):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        return np.frombuffer(b, kind, n * a["count"], v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)

    for node in doc["nodes"]:
        if not node.get("name", "").startswith("clay beyond the landing"):
            continue
        prim = doc["meshes"][node["mesh"]]["primitives"][0]
        xyz = data(prim["attributes"]["POSITION"], 3)
        xy = (track.village(xyz[:, [0, 2]] * [1, -1]) - AT) @ FRAME
        points = np.column_stack([xy, xyz[:, 1]])
        faces = data(prim["indices"], 1).reshape(-1, 3)
        tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
        hit = tree.ray_cast((0, 0, 12), (0, 0, -1))[0]
        if hit is None:
            continue
        points[:, 2] -= hit.z
        if material:
            mesh("path_contact", material, points, faces, xy * 0.32, [0.48, 0.32, 0.19])
        return hit.z
    raise ValueError("Root is outside the path")


def arch(x, a):
    # Shoulder grows continuously out of the tree. Lower edge curls under a resonant chamber.
    wave = np.sin(a)
    up = np.sign(wave) * abs(wave) ** 0.59
    top = 1.10 - 0.29 * x + 0.61 * np.maximum(0, -x - 0.37) ** 2 - 1.19 * np.maximum(0, x - 0.55) ** 1.64
    bottom = -0.26 + 0.92 * np.exp(-(((x + 0.49) / 0.69) ** 4))
    z = bottom + (top - bottom) * (0.5 + up * 0.5)
    width = (
        0.143 + 0.063 * (1 - up) + 0.185 * np.maximum(-0.38 - x, 0) ** 1.6 + 0.08 * np.exp(-(((x - 0.58) / 0.43) ** 2))
    )
    y = 0.135 * x * x + width * np.sign(np.cos(a)) * abs(np.cos(a)) ** 0.72
    vein = np.sin(15 * x + 5 * z + 1.8 * np.sin(4 * x + 3 * z)) + 0.46 * np.sin(32 * x + 12 * z)
    y += 0.017 * vein + 0.009 * np.sin(z * 17 + x * 4)
    z += 0.012 * vein + 0.004 * np.cos(29 * x + 8 * a)
    return np.stack((x, y, z), axis=-1)


def grain_uv(x, a, z):
    # Spend most of the strip on the path-facing surface of the arch.
    u = x * 0.93 + z * 0.24 + 0.018 * np.sin(15 * z + 4 * x)
    v = np.interp(a, [0, 1.57, 3.35, tau], [0.022, 0.187, 0.596, 0.68])
    return np.stack((u, v + 0.012 * np.sin(x * 9 + 2.7 * a)), axis=-1)


def tree(lod, scrape=False):
    batch = Batch()
    n, m = (101, 56, 32)[lod], (44, 24, 14)[lod]
    x, a = np.meshgrid(np.linspace(-1.48, 1.63, n), np.linspace(tau, 0, m + 1))
    p = arch(x, a)
    z = p[:, :, 2]
    ripple = np.sin(54 * x + 37 * z + np.sin(89 * z)) + np.sin(123 * x + 68 * z)
    green = np.clip(2.8 * (np.sin(a) - 0.53) + ripple * 0.33 + 0.4 * np.cos(9 * x), 0, 1)
    occlusion = (0.18 + 0.82 * np.clip(0.78 + np.sin(a), 0, 1)) * np.clip(z * 2.9 + 0.38, 0.18, 1)
    tint = (1 - green[..., None]) * [0.63, 0.50, 0.345] + green[..., None] * [0.76, 0.74, 0.44]
    batch.grid(p, tint * occlusion[..., None], grain_uv(x, a, z))
    surface = BVHTree.FromPolygons(batch.v, batch.f, all_triangles=True)
    # A receding wall visible through the opening keeps the resonance chamber dark.
    xx, h = np.meshgrid(np.linspace(-1.36, 0.34, n // 2), np.linspace(0, 1, 10))
    cavity = np.stack((xx, 0.045 + 0.28 * np.sin(h * 3.14) + 0.04 * np.cos(12 * xx + 5 * h), h * 1.0 - 0.24), axis=2)
    # Map across the recessed wall, away from the folded trunk UVs.
    uv = np.stack((1.82 * xx + 0.37 * h, 0.455 + 0.181 * np.sin(7 * h + 3 * xx)), axis=2)
    batch.grid(cavity, [0.079, 0.046, 0.025], uv)
    trunk_start = len(batch.uv)
    angle, t = np.meshgrid(np.linspace(0, tau, (63, 37, 19)[lod]), np.linspace(0, 1, (32, 22, 13)[lod]) ** 2)
    z = t * 8.9 - 0.43
    radius = 0.47 + 0.27 * np.exp(-1.01 * z) - 0.015 * z
    radius += 0.04 * np.sin(7 * angle + z * 0.4) + 0.018 * np.sin(16 * angle + np.sin(1.7 * z))
    trunk = np.stack(
        (-1.44 + radius * np.cos(angle) + 0.10 * np.sin(1.1 * z), 0.34 + radius * np.sin(angle) + z * 0.082, z), axis=2
    )
    batch.grid(trunk, [0.54, 0.43, 0.30], np.stack((angle * 0.57, z * 0.88), axis=2))
    for k, bearing in enumerate([1.36, 2.48, 3.62, 5.37]):
        t = np.linspace(0, 1, (21, 13, 7)[lod])
        distance = 0.036 + (1.39 + 0.48 * sin(k * 4)) * t**1.45
        roots = np.column_stack(
            [
                -1.44 + distance * np.cos(bearing + t * 0.21),
                0.34 + distance * np.sin(bearing + t * 0.21),
                2.57 * (1 - t) ** 1.63 - 0.44 * t,
            ]
        )
        batch.tube(
            roots,
            0.232 + 0.11 * np.sin(3.14 * t) - 0.147 * t,
            [0.48, 0.46, 0.225],
            (15, 9, 5)[lod],
            caps=False,
            rough=0.102,
        )
    # One continuous strip follows the arch. Keep the remaining trunk, cavity
    # and buttresses on the plain bark portion of the same atlas.
    rng = np.random.default_rng(91)
    for i in range(trunk_start, len(batch.uv)):
        u, v = batch.uv[i]
        batch.uv[i] = (u, 0.40 + 0.276 * abs((v * 3.62) % 2 - 1))

    # Map the scuffed patch onto exactly the same face diagonals as the living bark.
    # Just inside the surface in Rest, just outside in Scraped. Its boundary,
    # split fibres and bruising come from the bake. The climb surface stays put.
    rows = np.flatnonzero((a[:, 0] >= 1.55) & (a[:, 0] <= 3.44))
    cols = np.flatnonzero(abs(x[0]) < 0.215)
    part = np.ix_(rows, cols)
    u = 0.257 + x[part] * 1.04
    v = 0.858 - (a[part] - 2.46) * 0.144
    delta = np.stack((np.zeros_like(u), np.cos(a[part]), np.sin(a[part])), axis=-1)
    batch.grid(p[part] + delta * (0.0010 if scrape else -0.015), tint[part], np.stack((u, v), axis=-1))

    # Ragged cushions. Each cutout carries a strip of fine, uneven tips.
    for k in range((245, 92, 0)[lod]):
        centre = rng.uniform(-1.15, 1.06)
        angle = rng.uniform(1.02, 2.1)
        if (abs(centre) < 0.12 and angle > 1.84) or sin(19 * centre + 3.2 * angle) < -0.72:
            continue
        foot, normal, *_ = surface.find_nearest(arch(centre, angle))
        up = np.array(normal)
        across = np.cross(up, [0.0, 1.0, rng.uniform(-0.9, 0.9)])
        side = across / max(0.01, np.linalg.norm(across)) * rng.uniform(0.012, 0.038)
        start = np.array(foot) - up * 0.003
        end = start + up * rng.uniform(0.009, 0.019)
        u = rng.uniform(0.54, 0.82)
        batch.grid(
            [[start - side, start + side], [end - side, end + side]],
            rng.uniform(0.58, 1.0) * np.array([1, 0.93, 0.79]),
            np.array([[[u, 0.748], [u + 0.14, 0.748]], [[u, 0.976], [u + 0.14, 0.976]]]),
        )
    return batch
