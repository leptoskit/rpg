"""Preserve facial hair on Dad's dressed actor before GPU compression."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import crown
from lap_shape import accessor
from sculpt import smooth
from surface_map import finish

CUTOFF = 0.088
# How strongly to paint the brows that have no hairs. follicles squares it.
BROW_PAINT = 0.97
# Atlas squares in PNG coordinates, followed by the opacity gain.
BANDS = {
    "jaw": (0, 512, 512, 1.24),
    "chin": (512, 512, 512, 1.0),
    "moustache": (0, 256, 256, 1.08),
}


def roots(points):
    """Follow the fitted jaw and moustache in rest-space millimetres."""
    x, y, z = (1000 * points).T
    x = abs(x)
    jaw = np.interp(
        x,
        [0, 16, 28, 38, 55, 66, 74, 82],
        [1522, 1521, 1535, 1546, 1556, 1566, 1595, 1600],
    )
    # A thirteen millimetre fade on the cheek and under the jaw. Fade the
    # sideburns towards the ears instead of wrapping onto their lobes.
    front = np.interp(x, [0, 28, 55, 68, 75], [99, 95, 67, 51, 46])
    mask = smooth(-4, 9, jaw - y) * smooth(-4, 9, z - front)
    # The face primitive extends down past the clavicles.
    mask *= smooth(1480, 1491, y) * smooth(84, 78, x)
    mask *= 1 - 0.11 * smooth(28, 53, x)
    mask *= 1 - 0.19 * smooth(1520, 1550, y)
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
    corner = (
        smooth(9, 3, abs(x - 35))
        * smooth(1519, 1531, y)
        * smooth(1561, 1550, y)
        * smooth(116, 130, z)
    )
    return np.maximum.reduce((mask, 0.91 * moustache, 0.58 * chin, 0.76 * corner))


def brows(points):
    """Cover his brow bone as the hairs of level 0 do, for levels without any."""
    x, y, _ = (1000 * points).T
    x = abs(x)
    line = np.interp(
        x, [13, 18, 28, 38, 55, 66], [1629.5, 1630.5, 1632.5, 1633, 1632.5, 1631]
    )
    high = np.interp(x, [13, 24, 42, 55, 66], [4.5, 5.5, 5.5, 4, 2.5])
    return (
        BROW_PAINT
        * smooth(high, 0.55 * high, abs(y - line))
        * smooth(12, 19, x)
        * smooth(67, 60, x)
    )


def follicles(grid):
    """Leave bare skin between short, slightly hooked hairs at the edges."""
    rng = np.random.default_rng(7031)
    rows, cols = np.nonzero(grid)
    field = grid[rows, cols]
    angle = rng.normal(0, 0.63, len(rows)) + 0.5 * np.sign(grid.shape[1] / 4 - cols)
    reach = rng.uniform(0.6, 4.8, len(rows)) * grid.shape[1] / 2048
    seed = rng.random(len(rows)) < field**2.35 * 0.52
    mask = grid**2
    for step in range(6):
        t = step / 5
        theta = angle + 0.52 * t
        x = np.rint(cols + reach * t * np.sin(theta)).astype(int)
        y = np.rint(rows + reach * t * np.cos(theta)).astype(int)
        np.maximum.at(
            mask, (y[seed], x[seed]), (0.56 + 0.44 * field[seed]) * (1 - 0.38 * t)
        )
    return mask


def ear_fold(points):
    """Sky blocked by the upper helix where it joins the temple."""
    x, y, z = (1000 * points).T
    return (
        smooth(68, 75, abs(x))
        * smooth(89, 81, abs(x))
        * smooth(1596, 1616, y)
        * smooth(1640, 1624, y)
        * smooth(-5, 11, z)
        * smooth(52, 31, z)
    )


def paint(doc, data, path, *, visibility=False):
    """Rasterize the fade on the actual face islands, leaving other skin alone."""
    parts = {m["name"]: m["primitives"][0] for m in doc["meshes"]}
    face, hairs = parts["Face"], "Whiskers" in parts
    mat = doc["materials"][face["material"]]
    slot = (
        mat["occlusionTexture"]
        if visibility
        else mat["pbrMetallicRoughness"]["baseColorTexture"]
    )
    texture = doc["textures"][slot["index"]]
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
            if xyz[:, 1].min() > 1.64 or xyz[:, 2].max() < -0.005:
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
            points = xyz[0] + ab[inside] @ (xyz[1:] - xyz[0])
            shade = roots(points)
            if not hairs and not visibility:
                shade = np.maximum(shade, brows(points))
            if visibility:
                # The engine samples sky at the skin, even underneath
                # several layers of hair. Cycles shadows those roots directly.
                # At the front the beard overlaps the deeper chin tuft.
                density = 0.91 + 0.26 * smooth(0.082, 0.115, points[:, 2])
                shade = np.maximum(
                    0.82 * ear_fold(points), np.minimum(density * shade, 0.95)
                )
            layer[inside] = np.maximum(layer[inside], shade)
        if grid.max() < 0.8:
            raise ValueError("Missing facial hair or ear fold")
        pixels = np.empty((h, w, 4), "f")
        image.pixels.foreach_get(pixels.ravel())
        rgb = pixels[:, :, :3]
        if visibility:
            rgb *= 1 - grid[::-1, :, None]
        else:
            rgb += follicles(grid)[::-1, :, None] * (np.array([10, 6, 5]) / 255 - rgb)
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


# Level 1 keeps 120 of the 380 hairs in his brows and 46 of the 116 lashes.
# Draw each that much wider, so that his eyes do not change at the switch.
BROW_FILL = {"dad_L1.glb": 380 / 120}
LASH_FILL = {"dad_L1.glb": 116 / 46}


def thicken_brows(doc, data, part, actor):
    """Widen the hairs over his eyes by what their number leaves bare."""
    # The brow quads share their solid texel with the lashes. Widen only
    # paired edges across the shaft, leaving both tips tapered.
    points = accessor(doc, data, part["attributes"]["POSITION"])
    uv = accessor(doc, data, part["attributes"]["TEXCOORD_0"])
    tri = accessor(doc, data, part["indices"]).reshape(-1, 3)
    tri = tri[uv[tri, 1].max(1) < 0.08]
    brow = points[tri, 1].mean(1) > 1.623
    grow = {True: 0.46}
    if fill := BROW_FILL.get(actor.name):
        grow = {
            True: (1.92 * fill - 1) / 2,
            False: (LASH_FILL[actor.name] - 1) / 2,
        }
    for above, share in grow.items():
        part_tri = tri[brow == above]
        edges = np.concatenate([part_tri[:, [i, (i + 1) % 3]] for i in range(3)])
        pairs = np.unique(
            np.sort(edges[np.ptp(uv[edges, 1], axis=1) < 1e-6], axis=1), axis=0
        )
        if not len(pairs) or len(np.unique(pairs)) != pairs.size:
            raise ValueError("Expected separate tapered ribbons")
        a, b = pairs.T
        add = (points[b] - points[a]) * share
        points[a] -= add
        points[b] += add


def fine_curls(path, source):
    """Use four turns at the scale of one crown curl, leaving the strips intact."""
    path.write_bytes(source)
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        image.colorspace_settings.name = "Non-Color"
        image.alpha_mode = "CHANNEL_PACKED"
        pixels = np.empty((1024, 1024, 4), "f")
        image.pixels.foreach_get(pixels.ravel())
        coat = pixels[:768]
        small = coat.reshape(192, 4, 256, 4, 4).mean(axis=(1, 3))
        # Preserve contrast in the narrow spaces between adjacent fibres.
        small[:, :, 3] = np.clip(2.2 * (small[:, :, 3] - 0.22) + 0.22, 0, 1)
        small[:, :, :3] *= [1.22, 1.14, 1.13]
        fibre = np.tile(small, (4, 4, 1))
        coat[:] = 0
        for x, y, size, _ in BANDS.values():
            # Start each part with the same frequency in face space.
            rows, cols = np.mgrid[0:size, 0:size]
            pixels[1024 - y - size : 1024 - y, x : x + size] = fibre[
                rows * 768 // size, cols * 1024 // size
            ]
        image.pixels.foreach_set(pixels.ravel())
        image.save()
        return path.read_bytes()
    finally:
        bpy.data.images.remove(image)


def separate_shells(doc, data, part, tiles, colour):
    """Keep a complete UV island in one tile, including through facial motion."""
    attrs = part["attributes"]
    uv = accessor(doc, data, attrs["TEXCOORD_0"])
    points = accessor(doc, data, attrs["POSITION"])
    faces = accessor(doc, data, part["indices"]).reshape(-1, 3)
    faces = faces[uv[faces, 1].mean(1) > 0.25]
    parent = np.arange(len(points))
    while True:
        prior = parent.copy()
        np.minimum.at(parent, faces.ravel(), np.repeat(parent[faces].min(1), 3))
        parent = parent[parent]
        if np.array_equal(parent, prior):
            break
    ids = np.unique(faces)
    groups = {key: [] for key in BANDS}
    for root in np.unique(parent[ids]):
        island = ids[parent[ids] == root]
        x, y, _ = points[island].mean(0)
        key = "jaw" if abs(x) > 0.036 else ("chin" if y < 1.538 else "moustache")
        groups[key].extend(island)
    for key, (x, y, size, gain) in BANDS.items():
        ids = np.array(groups[key], dtype=int)
        if not len(ids):
            raise ValueError(f"No {key} islands")
        local = (uv[ids] - [0, 0.25]) / [1, 0.75]
        uv[ids] = (local * (size - 4) + [x + 2, y + 2]) / 1024
        alpha = np.clip(colour[ids, 3] / 65535 * gain, 0, 1)
        colour[ids, 3] = np.rint(65535 * alpha)
        # A sample must pass after multiplication by COLOR_0. Transparent
        # boundary vertices cannot pass even with a fully opaque texel.
        effective = float(np.median(alpha[alpha > CUTOFF]))
        tiles[key] = [x, y, size, CUTOFF / effective]
        print(key, "median passing alpha", round(effective, 3), flush=True)


def facial_atlas(doc, data, part, path):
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
    uv = accessor(doc, data, attrs["TEXCOORD_1"])
    uv[hooks, 0] = (7.5 + 16 * (uv[hooks, 0] > 0.5)) / 32
    uv[hooks, 1] = 0.125
    # The darkening belongs in the dense coat. The sparse tips still
    # catch a glint along the open cheek.
    coat = row >= 0.25
    uv[coat, 0] *= 0.70
    colour[coat, :3] = np.rint(colour[coat, :3] * 0.83)
    cap = next(m for m in doc["materials"] if m["name"] == "Crown coils")
    mat["occlusionTexture"] = dict(cap["occlusionTexture"])
    mat["normalTexture"]["scale"] = 0.08
    # The isolated beard cards now carry vertex alpha .371.
    tiles = {"brows": [960, 0, 64, CUTOFF]}
    for x in range(0, 1024, 128):
        tiles[f"curl{x}"] = [x, 128, 128, CUTOFF / 0.371]
    separate_shells(doc, data, part, tiles, colour)
    mat["alphaCutoff"] = CUTOFF
    mat["extensions"]["KHR_materials_specular"]["specularFactor"] = 0.052
    slot["index"] = len(doc["textures"])
    doc["textures"].append({**tex, "source": len(doc["images"])})
    doc["images"].append(
        {
            "name": "Facial fibres",
            "mimeType": "image/png",
            "bufferView": len(doc["bufferViews"]),
            "extras": {"alphaTiles": tiles},
        }
    )
    png = fine_curls(path, data[start : start + view["byteLength"]])
    doc["bufferViews"].append({**view, "byteOffset": len(data), "byteLength": len(png)})
    data.extend(png)
    data.extend(bytes(-len(data) % 4))


def fit(doc, data, actor):
    """Bake the roots and give the animated beard its own alpha test."""
    with TemporaryDirectory() as temp:
        paint(doc, data, Path(temp) / "chin.png")
        paint(doc, data, Path(temp) / "ear.png", visibility=True)
        for mesh in doc["meshes"]:
            part = mesh["primitives"][0]
            if mesh["name"] == "Whiskers":
                thicken_brows(doc, data, part, actor)
                facial_atlas(doc, data, part, Path(temp) / "fibres.png")
            if mesh["name"] == "Coils":
                # The approved cotton export predates the finer hooks. Set
                # their absolute alpha so rebuilding from either gives the same result.
                attrs = part["attributes"]
                cards = accessor(doc, data, attrs["TEXCOORD_0"])[:, 1] < 0.25
                colour = accessor(doc, data, attrs["COLOR_0"], raw=True)
                colour[cards, 3] = round(round(65535 * 0.124 / 0.214) * crown.DAD_HOOKS)


if __name__ == "__main__":
    finish(fit)
