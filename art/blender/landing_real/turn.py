"""A full turn from the stool, using the game's standing camera and a 16:9 frame."""

import math

TARGETS = {"turn_120": "right", "turn_180": "inland"}
CEILINGS = (1_270_000, 700_000, 650_000, 650_000, 650_000, 700_000)


def blender(point):
    x, y, z = point
    return x, -z, y


def workshop(block):
    """Detail frames and a reverse view from the water side of the shelter."""
    x, y, z = block
    for key, eye, target, degrees in (
        ("block", [x + 0.96, y + 1.07, z - 0.21], [x - 0.05, y + 0.23, z], 36),
        ("post", [x + 1.24, y + 0.47, z + 0.13], [x + 0.42, y + 0.12, z - 0.49], 31),
        ("basket", [x + 1.24, y + 0.47, z + 0.13], [-3.1, 0.305, -6.99], 14),
        ("foliage", [x - 2.08, y + 1.62, z + 0.73], [x - 1.42, y + 2.29, z + 0.95], 33),
        ("behind", [x, y + 1.5, z], [x, y + 0.8, z + 10], 40),
    ):
        yield key, {"eye": eye, "target": target, "fov_degrees": degrees}


def cameras(stool):
    x, y, z = stool
    eye = [x, y + 1.15, z]
    for angle in range(0, 360, 60):
        heading = math.radians(angle)
        yield (
            f"turn_{angle:03}",
            {
                "eye": eye,
                "target": [x + math.sin(heading), eye[1] - math.tan(0.07), z - math.cos(heading)],
                "fov_degrees": math.degrees(2 * math.atan(0.366)),
            },
        )


def corners(node, bounds):
    """Transform the eight local box corners by the glTF node's scale, rotation and translation."""
    from itertools import product

    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    sx, sy, sz = node.get("scale", (1, 1, 1))
    tx, ty, tz = node.get("translation", (0, 0, 0))
    for a, b, c in product(*zip(bounds["min"], bounds["max"], strict=True)):
        u, v, t = a * sx, b * sy, c * sz
        # Rotate v by the unit quaternion using v + 2 q × (q × v + w v).
        i, j, k = y * t - z * v + w * u, z * u - x * t + w * v, x * v - y * u + w * t
        yield tx + u + 2 * (y * k - z * j), ty + v + 2 * (z * i - x * k), tz + t + 2 * (x * j - y * i)


def intersects(box, cam):
    """Reject a primitive only when all eight corners lie outside the same plane."""
    ox, oy, oz = cam["eye"]
    dx, dy, dz = (a - b for a, b in zip(cam["target"], cam["eye"], strict=True))
    flat = math.hypot(dx, dz)
    ux, uz = dx / flat, dz / flat
    length = math.hypot(flat, dy)
    cosine, sine = flat / length, dy / length
    tangent = math.tan(math.radians(cam["fov_degrees"]) / 2)
    left = right = top = bottom = front = False
    for x, y, z in box:
        ahead = (x - ox) * ux + (z - oz) * uz
        across = (z - oz) * ux - (x - ox) * uz
        depth = cosine * ahead + sine * (y - oy)
        rise = cosine * (y - oy) - sine * ahead
        h = depth * tangent
        front |= depth > 0
        top |= rise <= h
        bottom |= rise >= -h
        left |= across >= -h * 16 / 9
        right |= across <= h * 16 / 9
        if front and top and bottom and left and right:
            return True
    return False


def counts(doc, views):
    """Bound submissions before instancing or occlusion. Landing exports flat TRS nodes."""
    result = {name: {"triangles": 0, "draws": 0, "extension_draws": 0} for name in views}
    for node in doc["nodes"]:
        if "children" in node or "matrix" in node:
            raise ValueError("Expected independent Landing placements")
        if "mesh" not in node:
            continue
        for part in doc["meshes"][node["mesh"]]["primitives"]:
            box = list(corners(node, doc["accessors"][part["attributes"]["POSITION"]]))
            triangles = doc["accessors"][part["indices"]]["count"] // 3
            for name, cam in views.items():
                if intersects(box, cam):
                    result[name]["triangles"] += triangles
                    result[name]["draws"] += 1
                    result[name]["extension_draws"] += int(node.get("extras", {}).get("extension", False))
    return result


def audit(doc):
    stool = next(n["translation"] for n in doc["nodes"] if n["name"] == "stool")
    views = counts(doc, dict(cameras(stool)))
    for (name, report), limit in zip(views.items(), CEILINGS, strict=True):
        if report["triangles"] > limit:
            raise ValueError(f"{name} exceeds {limit:,} triangles: {report}")
        if report["extension_draws"] > 60:
            raise ValueError(f"{name} exceeds 60 extra primitive placements: {report}")
    return views
