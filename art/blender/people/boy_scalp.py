"""Paint one matte root layer into the boy's existing colour and roughness maps."""

import bpy
import numpy as np
from sculpt import smooth

# The dark end of the root ramp in coils.undercoat, encoded as sRGB.
ROOT = (13, 7, 3)


def mask(obj, size):
    """Sample the groom outline in physical space on the level-zero UV islands."""
    mesh = obj.data
    xyz = np.array([obj.matrix_world @ v.co for v in mesh.vertices])
    x, y, z = xyz.T
    # Follow the short hooks just inside the visible edge at each temple,
    # dipping behind the ear and climbing again at the nape. Units are mm.
    angle = np.degrees(np.arctan2(abs(x), -(y + 0.010)))
    line = np.interp(
        angle,
        [0, 15, 30, 39, 47, 54, 65, 75, 90, 100, 110, 125, 140, 160, 180],
        [
            1207,
            1203,
            1197,
            1190,
            1174,
            1147,
            1133,
            1144,
            1148,
            1140,
            1111,
            1100,
            1092,
            1088,
            1086,
        ],
    )
    depth = 1000 * z - line
    # Keep the ears outside the painted part even where a hook overhangs.
    depth = np.minimum(depth, np.maximum(76 - 1000 * abs(x), 1000 * z - 1142))
    uv = mesh.uv_layers[0].data
    grid = np.zeros((size, size), dtype=np.float32)
    for face in mesh.polygons:
        corners = depth[list(face.vertices)]
        if corners.max() <= 0:
            continue
        tri = np.array([uv[i].uv for i in face.loop_indices]) * size - 0.5
        x0, y0 = np.maximum(0, np.floor(tri.min(0)).astype(int))
        x1, y1 = np.minimum(size, np.ceil(tri.max(0)).astype(int) + 1)
        axes = tri[1:] - tri[0]
        if abs(np.linalg.det(axes)) < 1e-6:
            continue
        rows, cols = np.mgrid[y0:y1, x0:x1]
        a, b = ((np.stack((cols, rows), 2) - tri[0]) @ np.linalg.inv(axes)).transpose(
            2, 0, 1
        )
        coverage = smooth(
            0, 9, corners[0] * (1 - a - b) + corners[1] * a + corners[2] * b
        )
        where = (a >= 0) & (b >= 0) & (a + b <= 1)
        layer = grid[y0:y1, x0:x1]
        np.maximum(layer, coverage, out=layer, where=where)
    if not grid.any():
        raise ValueError("No scalp texels on this face")
    # Carry the colour into two padding texels for bilinear sampling.
    for _ in range(2):
        grid = np.maximum.reduce(
            [np.roll(grid, shift, axis) for shift in (-1, 0, 1) for axis in (0, 1)]
        )
    return grid


def maps(doc):
    material = next(m for m in doc["materials"] if m["name"].startswith("Skin"))
    pbr = material["pbrMetallicRoughness"]
    for key in ("baseColorTexture", "metallicRoughnessTexture"):
        image = doc["images"][doc["textures"][pbr[key]["index"]]["source"]]
        yield doc["bufferViews"][image["bufferView"]]


def paint(face, doc, data, folder):
    """Use Blender's PNG reader in data mode to preserve every unmasked byte."""
    result = []
    mask_image = None
    for colour, view in zip((True, False), maps(doc), strict=True):
        start = view["byteOffset"]
        source = bytes(data[start : start + view["byteLength"]])
        path = folder / "roots.png"
        path.write_bytes(source)
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = "Non-Color"
            width, height = image.size
            if width != height:
                raise ValueError("Expected a square skin atlas")
            if mask_image is None:
                mask_image = mask(face, width)
            pixels = np.empty((height, width, 4), dtype=np.float32)
            image.pixels.foreach_get(pixels.ravel())
            if colour:
                rgb = pixels[:, :, :3]
                rgb += mask_image[:, :, None] * (
                    np.array(ROOT, dtype=np.float32) / 255 - rgb
                )
            else:
                pixels[:, :, 1] += mask_image * (0.90 - pixels[:, :, 1])
            image.pixels.foreach_set(pixels.ravel())
            image.save()
            result.append((source, path.read_bytes()))
        finally:
            bpy.data.images.remove(image)
    return result


def replace(doc, data, painted):
    """Every level uses the same input bake and receives the same two PNGs."""
    for view, (source, replacement) in zip(maps(doc), painted, strict=True):
        start = view["byteOffset"]
        if data[start : start + view["byteLength"]] != source:
            raise ValueError("Expected all four levels to share their skin maps")
        stop = start + ((len(source) + 3) // 4) * 4
        padded = replacement + bytes(-len(replacement) % 4)
        data[start:stop] = padded
        view["byteLength"] = len(replacement)
        for other in doc["bufferViews"]:
            if other.get("byteOffset", 0) >= stop:
                other["byteOffset"] += len(padded) - (stop - start)
