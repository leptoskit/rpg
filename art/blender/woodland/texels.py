"""Bound the length on screen of a tree texel anywhere over the swept ground."""

import math
import struct

from .views import SIZE

# The ground has six by ten four-metre tiles. Allow 5 m beyond them on
# every side for the follow camera, plus 20 cm of wind travel per vertex.
REACH = (17.2, 37.2, 13.2)


def focal_limit(fov):
    # At a corner of a rectilinear lens angular magnification in the
    # radial direction is sec(angle)^2. Include all bearings and tilts.
    tangent = math.tan(math.radians(fov / 2))
    return 720 / tangent * (1 + tangent**2 * (1 + (16 / 9) ** 2))


def projected(a, b, c, uv, tx, ty, focal):
    # glTF X,Z correspond to east and south. Distance to the triangle's
    # bounding box is a lower bound on distance to any of its fragments.
    x, south, north = REACH
    dx = max(0, min(a[0], b[0], c[0]) - x, -max(a[0], b[0], c[0]) - x)
    dz = max(0, min(a[2], b[2], c[2]) - south, -max(a[2], b[2], c[2]) - north)
    distance = math.hypot(dx, dz)
    if distance == 0:
        raise ValueError("Tree card in reach of the camera")
    # Compute the largest singular value of the map from UV to metres.
    du, dv = tx[0] - uv[0], tx[1] - uv[1]
    su, sv = ty[0] - uv[0], ty[1] - uv[1]
    area = abs(du * sv - dv * su)
    if not area:
        raise ValueError("Degenerate tree UVs")
    uu = vv = cross = 0
    for i in range(3):
        u = (b[i] - a[i]) * sv - (c[i] - a[i]) * dv
        v = (c[i] - a[i]) * du - (b[i] - a[i]) * su
        uu += u * u
        vv += v * v
        cross += u * v
    size = math.sqrt(0.5 * (uu + vv + math.hypot(uu - vv, 2 * cross))) / (SIZE * area)
    return focal * size / distance


def check(file, document, start, cameras):
    """Read actual indices, positions and UVs from the embedded GLB."""
    node = next(n for n in document["nodes"] if n["name"] == "woodland")
    if set(node).intersection({"translation", "scale", "rotation", "matrix"}):
        raise ValueError("Forest positions must be in world metres")
    primitive = document["meshes"][node["mesh"]]["primitives"][0]

    def read(index):
        attr = document["accessors"][index]
        view = document["bufferViews"][attr["bufferView"]]
        fmt = {5123: "H", 5125: "I", 5126: "f"}[attr["componentType"]]
        item = struct.Struct("<" + fmt * {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[attr["type"]])
        stride = view.get("byteStride", item.size)
        file.seek(start + view.get("byteOffset", 0) + attr.get("byteOffset", 0))
        data = file.read(view["byteLength"] - attr.get("byteOffset", 0))
        return [item.unpack_from(data, i * stride) for i in range(attr["count"])]

    positions = read(primitive["attributes"]["POSITION"])
    uv = read(primitive["attributes"]["TEXCOORD_0"])
    ids = [i for (i,) in read(primitive["indices"])]
    focal = max(focal_limit(c["fov_degrees"]) for c in cameras.values())
    maximum = max(
        projected(positions[i], positions[j], positions[k], uv[i], uv[j], uv[k], focal)
        for i, j, k in zip(*[iter(ids)] * 3, strict=True)
    )
    print(f"{len(ids) // 3} tree triangles, 1440p upper bound {maximum:.4f} px/texel", flush=True)
    if maximum > 1:
        raise ValueError("Tree texels exceed one pixel")
