"""Swept approach. The west edge belongs to the Landing survey, even at L3."""

import json

import bpy
import numpy as np
import track
from kit import noise, smoothstep
from place import materials
from place.earth import LAYERS, png, press, tiles_mesh
from place.geometry import Batch
from place.surface import GROUND_RESPONSE
from survey import join

GROUND = {"mask": "home_mask.ktx2", "origin_xz": [-13, 13], "size_m": 28, "layers": LAYERS, **GROUND_RESPONSE}
SHAPE = (4, 6)
STEPS = [(63.6 + i * 0.32, 112.9 + i * 0.21 + 0.07 * (-1) ** i, 0.6, (-1) ** i, 0.8, 0.52) for i in range(7)]


def tile(i, j):
    return f"home_ground_{i}_{j}"


def swept(x, y):
    d = press(x, y, np.zeros_like(x), STEPS)
    for k in range(15):
        u = x - 64.98 - 0.21 * np.sin(k * 2)
        v = y - 110.86 - k * 0.52
        r = np.hypot(u, v) + 0.012 * np.sin(u * 8 + k)
        mask = smoothstep(0.48, 0.18, abs(r - 0.76)) * smoothstep(0, 0.56, u)
        d += mask * 0.0012 * (np.sin(r * 275) + 0.52 * np.sin(r * 370))
    return d


def response(x, y):
    p = np.column_stack((x, y, np.zeros_like(x)))
    shade = noise(p, 0.55, 18)
    speckle = noise(p, 2.1, 45)
    wear = smoothstep(4, 1, abs(x - 65) + shade) * smoothstep(120, 117, y)
    wet = 0.08 + 0.04 * shade + 0.03 * speckle
    mask = np.stack((wet, 0.035 + 0.03 * shade, 0.11 + 0.53 * wear + 0.1 * speckle), axis=1)
    return mask.clip(0, 1) * smoothstep(62, 66.7, x)[:, None], shade, speckle


def bake(out):
    q = (np.arange(1024) + 0.5) * 28 / 1024
    x, y = np.meshgrid(62 + q, 104 + q)
    mask = response(x.ravel(), y.ravel())[0]
    png(out / "home_mask.png", np.column_stack([mask, np.zeros(len(mask))]).reshape(1024, 1024, 4))
    folder = out / "terrain"
    folder.mkdir(exist_ok=True)
    tiles = []
    for i, j in np.ndindex(SHAPE):
        x, y = 62 + 4 * i, 104 + 4 * j
        size = 1024 if i == 0 and j in (1, 2, 3) else 128
        step = 4 / size
        a = (np.arange(-1, size + 1) + 0.5) * step
        u, v = np.meshgrid(x + a, y + a)
        dy, dx = np.gradient(swept(u.ravel(), v.ravel()).reshape(u.shape), step)
        n = np.stack([dx, dy, np.ones_like(dx)], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        file = folder / (tile(i, j) + "_normal.png")
        png(file, (0.5 + 0.5 * n)[-2:0:-1, 1:-1])
        tiles.append(
            {"node": tile(i, j), "origin_xz": [x - 75, 117 - y], "size": size, "normal": str(file.relative_to(out))}
        )
    (out / "ground.json").write_text(json.dumps({**GROUND, "width_m": 4, "tiles": tiles}, indent=2) + "\n")


def build(out, level, mat, review):
    seam, ns = join(out / "home_join.json")
    # Half-metre boundary, denser columns underfoot, fixed ramp with no extra step.
    n = [32, 24, 16, 8][level]
    x, y = np.meshgrid(np.r_[62.0, np.linspace(63.5, 66, n), np.linspace(66, 78, 3 * n + 1)[1:]], seam[:-4, 1])
    v = np.arange(x.size).reshape(x.shape)[:-1, :-1].ravel()
    w = x.shape[1]
    faces = np.concatenate([np.column_stack((v, v + 1, v + w + 1)), np.column_stack((v, v + w + 1, v + w))])
    x, y = x.ravel(), y.ravel()
    mask, patch, speckle = response(x, y)
    z = (0.011 * patch + 0.004 * speckle - swept(x, y)) * smoothstep(63.5, 64.1, x)
    z[x == 62] = seam[:-4, 2]
    p = np.column_stack((x, y, z))
    rim = json.loads((out / "rim.json").read_text())
    # Start with exactly the bank UVs. Continue their grain eastward and
    # let the worn stripes disperse into the yard over the first 4.7 m.
    row = np.rint((y - 104) * 2).astype(int)
    uv = np.asarray(rim["uv"])[row] + (x - 62)[:, None] * track.ROTATION[0] / 2
    amount = smoothstep(62, 66.7, x)[:, None]
    uv += amount * 0.083 * np.column_stack((patch, noise(p, 0.67, 78)))
    tint = np.asarray(rim["tint"])[row]
    dust = [0.81, 0.627, 0.465] * (1 + 0.13 * patch + 0.085 * speckle)[:, None]
    tint += amount * (dust - tint)
    tint = np.minimum(1, tint)
    tiles_mesh(p, faces, uv, tint, mask, mat, tile, (62, 104), SHAPE)
    for entry in json.loads((out / "ground.json").read_text())["tiles"]:
        obj = bpy.data.objects[entry["node"]]
        if obj.name.startswith("home_ground_0_"):
            normals = [ns[round((v.co.y - 104) * 2)] if v.co.x == 62 else v.normal[:] for v in obj.data.vertices]
            obj.data.normals_split_custom_set_from_vertices(normals)
        if not mat.node_tree or not any(n.type == "NORMAL_MAP" for n in mat.node_tree.nodes):
            continue
        m = obj.data.materials[0] = mat.copy()
        tree = m.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(out / entry["normal"]), check_existing=True)
        tex.image.colorspace_settings.name = "Non-Color"
        coord = tree.nodes.new("ShaderNodeUVMap")
        coord.uv_map = "tile"
        tree.links.new(coord.outputs[0], tex.inputs[0])
        color = next(node for node in tree.nodes if node.type == "NORMAL_MAP").inputs["Color"]
        combined = materials.mix(tree, color.links[0].from_socket, tex.outputs[0], 1, "LINEAR_LIGHT")
        tree.links.new(combined, color)
    # Continue the last two edges out to the rest of the yard, reusing their exact points.
    b = Batch()
    grid = p.reshape(-1, w, 3)
    north = np.broadcast_to(grid[-1], (5, w, 3)).copy()
    north[:, :, 1] = seam[-5:, 1, None]
    north[:, 0, :] = seam[-5:]
    b.grid(north, [0.79, 0.62, 0.46], north[:, :, :2] / 2)
    east = np.vstack((grid[:, -1], north[1:, -1]))
    # The bank outside x=84 rises high behind the cooking house. Join
    # its whole sloping edge, leaving no visible underside beyond the yard.
    far = east.copy()
    far[:, 0] = 84
    far[:, 2] = np.interp(east[:, 1], [104, 130], rim["east"])
    rows = np.stack([east, far], axis=1)
    b.grid(rows, [0.79, 0.62, 0.46], rows[:, :, :2] / 2)
    obj = b.make("verge", mat)
    normals = [ns[round((v.co.y - 104) * 2)] if v.co.x == 62 else v.normal[:] for v in obj.data.vertices]
    obj.data.normals_split_custom_set_from_vertices(normals)
    if review:
        x, y = np.meshgrid(np.linspace(49, 62, 32), seam[:, 1])
        z = (
            seam[:, 2, None]
            + (x - 62) * 0.055
            - 0.21 * np.maximum(0, 1 - np.abs(y - 111.2 - (x - 62) * 0.36) / 0.97) * np.minimum(1, (62 - x) * 0.42)
        )
        b = Batch()
        b.grid(np.stack([x, y, z], axis=-1), [0.74, 0.43, 0.32], np.stack([x, y], axis=-1) / 2)
        b.make("review_track", mat)
