"""Preserve facial hair on Dad's dressed actor before GPU compression."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from lap_shape import accessor
from sculpt import smooth
from surface_map import finish

CUTOFF = 0.088


def roots(points):
    """Follow the fitted jaw and moustache in rest-space millimetres."""
    x, y, z = (1000 * points).T
    x = abs(x)
    jaw = np.interp(
        x,
        [0, 16, 28, 38, 55, 66, 74, 82],
        [1522, 1521, 1535, 1546, 1556, 1566, 1595, 1600],
    )
    # A nine millimetre fade on the cheek and under the jaw. Fade the
    # sideburns towards the ears instead of wrapping onto their lobes.
    front = np.interp(x, [0, 28, 55, 68, 75], [99, 95, 67, 51, 46])
    mask = smooth(0, 9, jaw - y) * smooth(0, 9, z - front)
    mask *= 1 - 0.30 * smooth(28, 53, x)
    mask *= 1 - 0.25 * smooth(1520, 1543, y)
    lip = np.interp(x, [0, 9, 20, 29, 34], [1559, 1559, 1556, 1550, 1541])
    moustache = (
        smooth(-1, 4, y - lip)
        * smooth(10, 5, y - lip)
        * smooth(35, 26, x)
        * smooth(125, 138, z)
    )
    chin = (
        smooth(11, 2, x)
        * smooth(1514, 1527, y)
        * smooth(1536, 1529, y)
        * smooth(131, 139, z)
    )
    return np.maximum.reduce((mask, 0.81 * moustache, 0.58 * chin))


def paint(doc, data, path):
    """Rasterize the fade on the actual face islands, leaving other skin alone."""
    face = next(m for m in doc["meshes"] if m["name"] == "Face")["primitives"][0]
    surface = doc["materials"][face["material"]]["pbrMetallicRoughness"]
    texture = doc["textures"][surface["baseColorTexture"]["index"]]
    view = doc["bufferViews"][doc["images"][texture["source"]]["bufferView"]]
    start = view["byteOffset"]
    path.write_bytes(data[start : start + view["byteLength"]])
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        w, h = image.size
        vertices = accessor(doc, data, face["attributes"]["POSITION"])
        uv = accessor(doc, data, face["attributes"]["TEXCOORD_0"]) * [w, h] - 0.5
        triangles = accessor(doc, data, face["indices"]).reshape(-1, 3)
        grid = np.zeros((h, w), "f")
        for ids in triangles:
            xyz = vertices[ids]
            if xyz[:, 1].min() > 1.61 or xyz[:, 2].max() < 0.044:
                continue
            tri = uv[ids]
            axes = tri[1:] - tri[0]
            if abs(np.linalg.det(axes)) < 1e-6:
                continue
            x, y = np.maximum(0, np.floor(tri.min(0)).astype(int))
            u, v = np.minimum([w, h], np.ceil(tri.max(0)).astype(int) + 1)
            rows, cols = np.mgrid[y:v, x:u]
            ab = (np.stack((cols, rows), 2) - tri[0]) @ np.linalg.inv(axes)
            inside = (ab.min(2) >= 0) & (ab.sum(2) <= 1)
            layer = grid[y:v, x:u]
            layer[inside] = np.maximum(
                layer[inside], roots(xyz[0] + ab[inside] @ (xyz[1:] - xyz[0]))
            )
        if grid.max() < 0.9:
            raise ValueError("Expected dense chin roots")
        pixels = np.empty((h, w, 4), "f")
        image.pixels.foreach_get(pixels.ravel())
        rgb = pixels[:, :, :3]
        rgb += grid[::-1, :, None] * (np.array([16, 10, 7]) / 255 - rgb)
        image.pixels.foreach_set(pixels.ravel())
        image.save()
    finally:
        bpy.data.images.remove(image)
    # Replace in place. The original atlas can be several megabytes.
    stop = start + view["byteLength"]
    stop += -stop % 4
    png = path.read_bytes()
    view["byteLength"] = len(png)
    data[start:stop] = png + bytes(-len(png) % 4)
    for other in doc["bufferViews"]:
        if other.get("byteOffset", 0) >= stop:
            other["byteOffset"] += len(png) + (-len(png) % 4) - (stop - start)


def thicken_brows(doc, data, part):
    # The brow quads share their solid texel with the lashes. Widen only
    # paired edges across the brow shaft, leaving both tips tapered.
    points = accessor(doc, data, part["attributes"]["POSITION"])
    uv = accessor(doc, data, part["attributes"]["TEXCOORD_0"])
    tri = accessor(doc, data, part["indices"]).reshape(-1, 3)
    tri = tri[(uv[tri, 1].max(1) < 0.08) & (points[tri, 1].mean(1) > 1.623)]
    edges = np.concatenate([tri[:, [i, (i + 1) % 3]] for i in range(3)])
    pairs = np.unique(
        np.sort(edges[np.ptp(uv[edges, 1], axis=1) < 1e-6], axis=1), axis=0
    )
    if not len(pairs) or len(np.unique(pairs)) != pairs.size:
        raise ValueError("Expected separate tapered brow ribbons")
    a, b = pairs.T
    add = (points[b] - points[a]) * 0.46
    points[a] -= add
    points[b] += add


def facial_atlas(doc, data, part):
    """Keep crown and facial coverage independent even on a shared source map."""
    mat = doc["materials"][part["material"]]
    slot = mat["pbrMetallicRoughness"]["baseColorTexture"]
    tex = doc["textures"][slot["index"]]
    source = doc["images"][tex["source"]]
    view = doc["bufferViews"][source["bufferView"]]
    start = view["byteOffset"]
    # Narrow the free hooks to avoid drawing rings against the jaw.
    attrs = part["attributes"]
    colour = accessor(doc, data, attrs["COLOR_0"], raw=True)
    row = accessor(doc, data, attrs["TEXCOORD_0"])[:, 1]
    hooks = (row > 0.09) & (row < 0.25)
    colour[hooks, 3] = np.rint(0.64 * colour[hooks, 3])
    # The isolated beard cards now carry vertex alpha .371. The shells
    # span a range of densities around .35 through the thicker areas.
    tiles = {"brows": [960, 0, 64, CUTOFF]}
    for x in range(0, 1024, 128):
        tiles[f"curl{x}"] = [x, 128, 128, CUTOFF / 0.371]
    for y in range(256, 1024, 256):
        for x in range(0, 1024, 256):
            tiles[f"coat{x}_{y}"] = [x, y, 256, CUTOFF / 0.35]
    mat["alphaCutoff"] = CUTOFF
    mat["extensions"]["KHR_materials_specular"]["specularFactor"] = 0.052
    slot["index"] = len(doc["textures"])
    doc["textures"].append({**tex, "source": len(doc["images"])})
    doc["images"].append(
        {
            "name": "Facial fibres",
            "mimeType": "image/png",
            "bufferView": len(doc["bufferViews"]),
            "extras": {"alphaTiles": tiles, "maxSide": 512},
        }
    )
    doc["bufferViews"].append({**view, "byteOffset": len(data)})
    data.extend(data[start : start + view["byteLength"]])
    data.extend(bytes(-len(data) % 4))


def fit(doc, data, actor):
    """Bake the roots and give the animated beard its own alpha test."""
    with TemporaryDirectory() as temp:
        paint(doc, data, Path(temp) / "chin.png")
    for mesh in doc["meshes"]:
        if mesh["name"] == "Whiskers":
            thicken_brows(doc, data, mesh["primitives"][0])
            facial_atlas(doc, data, mesh["primitives"][0])


if __name__ == "__main__":
    finish(fit)
