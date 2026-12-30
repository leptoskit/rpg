"""A fallen leaf curled around its midrib. The tip goes into the goat's mouth first."""

from math import pi

import bpy
import gpu_textures
import numpy as np
from mathutils import Matrix, Quaternion
from place.geometry import Batch

GOAT = "goat-real/pelt09/village_doe_lod0.glb"


def socket(art):
    doc, _ = gpu_textures.read(art / GOAT)
    nodes = doc["nodes"]
    i = next(i for i, n in enumerate(nodes) if n.get("name") == "leaf")
    parents = {k: i for i, n in enumerate(nodes) for k in n.get("children", [])}
    if nodes[parents[i]]["name"] != "jaw":
        raise ValueError("The goat carries the leaf by its jaw")
    transform = Matrix.Identity(4)
    while True:
        n = nodes[i]
        x, y, z, w = n.get("rotation", [0, 0, 0, 1])
        transform = (
            Matrix.LocRotScale(n.get("translation", [0] * 3), Quaternion((w, x, y, z)), n.get("scale", [1] * 3))
            @ transform
        )
        if i not in parents:
            break
        i = parents[i]
    expected = np.eye(4)
    expected[:3, 3] = [0.508, 0.481, 0]
    if not np.allclose(transform, expected, atol=0.0001):
        raise ValueError(f"Changed leaf socket: {transform}")
    return transform


def leaf(lod, bitten=False):
    batch = Batch()
    n, m = (27, 17) if not lod else (17, 9)
    u, v = np.meshgrid(np.linspace(0, 1, n), np.linspace(-1, 1, m))
    # One chewed-out hole. Keep the opening on both levels.
    i, j = int((n - 1) * 0.34), int((m - 1) * 0.76)
    r = 2 if not lod else 1
    # Fit the boundary to a slightly scalloped ellipse and darken torn tissue.
    du, dv = np.meshgrid(np.arange(n) - i, np.arange(m) - j)
    radius = np.maximum(abs(du), abs(dv))
    rim = radius == r
    theta = np.arctan2(dv[rim], du[rim])
    teeth = 1 + 0.056 * np.sin(5 * theta + 0.4) + 0.035 * np.cos(3 * theta)
    u[rim] = i / (n - 1) + 0.061 * teeth * np.cos(theta)
    v[rim] = j * 2 / (m - 1) - 1 + 0.251 * teeth * np.sin(theta)
    w = np.maximum(0, np.sin(pi * u**1.18)) ** 0.73
    x = -0.074 + 0.145 * u
    y = (0.034 * w + 0.0007) * v + 0.003 * np.sin(u * 5)
    z = 0.013 * (2 * u - 1) ** 2 + 0.022 * w * v * v + 0.0025 * w * v * np.sin(u * 10)
    z += 0.0019 * abs(v) ** 4 * np.sin(u * 28 + 3 * v) - 0.0009 * np.sin(pi * u)
    if bitten:
        # Draw the eaten half back to the bite, leaving a crimp at the lips.
        pinch = np.clip((u - 0.495) * 8, 0, 1)
        x = np.maximum(x, -0.003 + 0.003 * np.sin(14 * v))
        y *= 0.16 + 0.84 * pinch
        z = 0.24 * pinch * z - 0.039 * np.maximum(0, 2 * u - 1) ** 1.48 + 0.001 * np.sin(19 * v)
    mid = (m - 1) // 2
    z[mid] += 0.00086
    uv = np.stack((0.81 + v * 0.156, 0.51 + u * 0.46), axis=2)
    tint = np.tile([0.94, 0.77, 0.66], (m, n, 1))
    tint[rim] = [0.62, 0.31, 0.13]
    batch.grid(np.stack((x, y, z), axis=2), tint, uv)
    batch.f = [f for f in batch.f if max(radius.ravel()[list(f)]) > r]
    # Carry the rib past the blade as a short woody petiole.
    a = np.linspace(0, 1, 7 if not lod else 5)
    rib = np.column_stack([x[mid], y[mid], z[mid]])
    extension = rib[-1] + np.column_stack([a * 0.019, -a * 0.002, a * (-0.013 if bitten else 0.012)])
    before = len(batch.uv)
    batch.tube(
        np.vstack([rib[::2][:-1], extension]),
        np.linspace(0.00032, 0.00136, len(rib[::2]) - 1 + len(a)),
        [1, 0.93, 0.85],
        4,
        caps=False,
    )
    batch.uv[before:] = np.asarray(batch.uv[before:]) * [0.22, 2] + [0.809, 0.57]
    return batch


def at_lips(art, obj):
    transform = socket(art)
    bpy.ops.import_scene.gltf(filepath=str(art / GOAT), import_pack_images=True)
    bpy.context.scene.frame_set(0)
    x, y, z = transform.translation
    obj.location = (x, -z, y)
    return (x, -z, y)
