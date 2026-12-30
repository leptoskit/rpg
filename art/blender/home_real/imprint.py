"""Press the shipping palm into a one-metre square of damp earth."""

import hashlib
import math

import gpu_textures
import numpy as np
from kit import smoothstep
from mathutils.bvhtree import BVHTree
from surfaces import blur, chopped_straw, noise2

BOY = "4c5c7171b30a9da86f449f05243d088f3dbb55947a14cfc345ecbaff4f086ac7"
DENSITY = 1024


def palm(path):
    """Read the bind pose and lay the fingers flat using their skin weights."""
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != BOY:
            raise ValueError("Expected cotton01 boy_L0.glb")
    doc, data = gpu_textures.read(path)

    def column(index):
        a = doc["accessors"][index]
        view = doc["bufferViews"][a["bufferView"]]
        if "byteStride" in view:
            raise ValueError("Expected tightly packed hand data")
        dtype = {5121: "u1", 5123: "<u2", 5126: "<f4"}[a["componentType"]]
        size = {"SCALAR": 1, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        return np.frombuffer(
            data, dtype, count=size * a["count"], offset=view.get("byteOffset", 0) + a.get("byteOffset", 0)
        ).reshape(-1, size)

    body = next(n for n in doc["nodes"] if n["name"] == "Body")
    mesh = doc["meshes"][body["mesh"]]["primitives"][0]
    skin = doc["skins"][body["skin"]]
    bones = {doc["nodes"][n]["name"]: i for i, n in enumerate(skin["joints"])}
    matrices = column(skin["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
    wrist = matrices[bones["hand_l"]]

    def local(p):
        # Millimetres across the hand, along the fingers and toward the wall.
        return (p @ wrist[:3, :3].T + wrist[:3, 3])[:, [2, 1, 0]] * 1000

    def attribute(name):
        return column(mesh["attributes"][name])

    p = local(attribute("POSITION"))
    centres = local(np.linalg.inv(matrices)[:, :3, 3])
    joints, weights = attribute("JOINTS_0"), attribute("WEIGHTS_0")

    def influence(ids):
        return (weights * np.isin(joints, ids)).sum(axis=1)

    posed = p.copy()
    hand = influence([bones["hand_l"]])
    # Open the thumb and spread the fingertips around their own knuckles.
    for digit, angle in zip(("thumb", "index", "middle", "ring", "pinky"), (49, 13, -2, -16, -31), strict=True):
        ids = [bones[f"{digit}_0{i}_l"] for i in (1, 2, 3)]
        amount = influence(ids)
        hand += amount
        base, _, end = centres[ids]
        axis = end - base
        axis /= np.linalg.norm(axis)
        across = np.cross(axis, [0, 0, 1])
        across /= np.linalg.norm(across)
        a = math.radians(angle)
        c, s = math.cos(a), math.sin(a)
        basis = np.stack([across, axis, np.cross(across, axis)])
        rotate = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        target = (p - base) @ basis.T @ rotate + [base[0], base[1], 4]
        posed += (target - p) * amount[:, None]
    tri = column(mesh["indices"]).reshape(-1, 3)
    tri = tri[(hand[tri] > 0.45).all(axis=1)]
    ids, remap = np.unique(tri, return_inverse=True)
    points = posed[ids]
    # Seat the heel where the wrist ends. The uppermost fingertip sets the scale.
    bottom = max(-14, float(points[:, 1].min()))
    top = float(points[:, 1].max())
    points[:, 1] -= 0.5 * (bottom + top)
    scale = 140 / (top - bottom)
    points[:, :2] *= scale
    print("Left hand", len(points), "vertices", len(tri), "triangles", round(top - bottom, 2), "mm before fitting")
    return BVHTree.FromPolygons(points.tolist(), remap.reshape(-1, 3).tolist(), all_triangles=True)


def contact(tree, x, y):
    """Sample the palmar surface with parallel rays, in millimetres."""
    depth = np.zeros_like(x)
    for i, j in zip(*np.where((abs(x) < 76) & (abs(y) < 71)), strict=True):
        hit = tree.ray_cast((x[i, j], y[i, j], 65), (0, 0, -1), 110)[0]
        if hit is not None:
            depth[i, j] = max(0, hit.z)
    return depth


def press(fields, tree, centre, length, angle, mirror, held):
    """Displace clay in the contact area. Lift pulls a little slip up the wall."""
    height, colour, rough = fields
    # Work locally so the unaffected part of the first print stays byte-identical.
    a = (np.arange(DENSITY) + 0.5) / DENSITY - 0.5

    def span(offset):
        return slice(*np.searchsorted(a, [offset - length * 0.69, offset + length * 0.69]))

    region = span(centre[1]), span(centre[0])
    u, v = np.meshgrid(a[region[1]] - centre[0], a[region[0]] - centre[1])
    c, s = math.cos(angle), math.sin(angle)
    x = mirror * (u * c + v * s) * 140 / length
    y = (v * c - u * s) * 140 / length
    grit = noise2(u, v, 213, 197, 798)
    z = contact(tree, x + 0.78 * grit, y + 0.59 * noise2(u, v, 100, 139, 723))
    # Finger pads sit closer to the bones than the heel does. Let both
    # register while the shallow arch between the thumb and palm stays clear.
    heel = smoothstep(-18, -49, y)
    fingers = smoothstep(-2, 21, y)
    thumb = smoothstep(29, 49, x)
    reach = np.maximum(fingers, thumb)
    arch = np.exp(-(((x + 3) / 22) ** 2) - ((y + 22) / 17) ** 2)
    pad = smoothstep(52, 65, y + 0.22 * abs(x))
    load = smoothstep(0.05, 1.0, (z - 5 + 3 * reach) / (12 + 4 * heel - 5 * reach))
    load *= (1 - 0.87 * arch) * smoothstep(-70, -49, y + 0.15 * x)
    # Let the load fall between the pads, roughly every 20 mm.
    load *= 0.72 + 0.29 * heel + 0.18 * pad + 0.18 * reach * np.sin(0.32 * y + 0.17 * x)
    load = blur(load, 1.07)
    if not held:
        load = 0.7 * load + 0.3 * np.roll(blur(load, 1.3), (3, -mirror), (0, 1))
    # Squeeze slip into the gaps and break the lip where the skin pulls free.
    pushed = np.maximum(0, blur(load, 3.1) - load)
    clump = noise2(u, v, 73, 88, 770)
    crumb = noise2(u, v, 395, 419, 546)
    bank = pushed * np.maximum(0, 0.95 + 1.42 * clump + 1.1 * grit + 1.26 * crumb)
    weight = 0.62 if held else 1
    # Flatten the existing sweep under the pads before pressing the dent.
    height[region] += (0.0023 - height[region]) * smoothstep(0.01, 0.39, load) * 0.79
    height[region] += weight * (0.0059 * bank - 0.0039 * load + 0.00024 * crumb * load)
    colour[region] *= 1 - weight * load[..., None] * [0.52, 0.44, 0.39]
    rough[region] -= weight * (0.027 * load + 0.05 * bank)
    print("Pressure", centre, "depth mm", round(3.9 * weight * load.max(), 2), "pixels", int((load > 0.3).sum()))


def slip():
    """Four sweeps with ragged edges. All measurements are in metres."""
    a = (np.arange(DENSITY, dtype=np.float32) + 0.5) / DENSITY - 0.5
    x, y = np.meshgrid(a, a)
    grain = noise2(x, y, 322, 309, 41)
    grit = noise2(x, y, 114, 139, 42)
    body = noise2(x, y, 17, 14, 43)
    wet = np.zeros_like(x)
    ridge = np.zeros_like(x)
    chaff = np.zeros_like(x)
    bend = y - 0.56 * x + 0.68 * x * x
    for i, (drop, dx, width) in enumerate(
        [(0.117, -0.059, 0.36), (0.027, -0.016, 0.405), (-0.06, 0.02, 0.409), (-0.155, 0.03, 0.36)]
    ):
        curve = bend - drop + (i - 1.5) * 0.024 * x + 0.003 * body
        rake = noise2(x, curve, 34, 178, 24 + i)
        t = np.hypot((x - dx) / width, curve / 0.071) + 0.075 * body + 0.046 * grit + 0.025 * grain
        wipe = smoothstep(1.045, 0.91, t)
        # A finger carries the soil left by the previous pass at its upper edge.
        bank = np.exp(-(((t - 0.966) / 0.066) ** 2)) * (0.5 + 0.5 * smoothstep(-0.026, 0.035, curve))
        ridge = ridge * (1 - wipe) + bank * (1 + 0.74 * grit + 0.62 * grain) + 0.046 * rake * wipe
        wet = np.maximum(wet, wipe)
        chaff = np.maximum(chaff, smoothstep(0.67, 0.92, abs((x - dx) / width)) * wipe)
    wet *= smoothstep(0.487, 0.445, np.maximum(abs(x), abs(y)))
    lumps = smoothstep(0.66, 0.95, grit + 0.37 * grain)
    height = wet * (0.0023 + 0.00032 * body + 0.000105 * grain + 0.000069 * grit + 0.00036 * lumps)
    straw = chopped_straw(wet.shape, DENSITY, 188, 410) * wet * np.clip(chaff + 0.28 * ridge + 0.14, 0, 1)
    height += 0.00138 * ridge * wet + 0.0011 * straw
    slip_colour = 1 + 0.19 * body + 0.36 * grain + 0.24 * grit + 0.09 * ridge
    colour = slip_colour[..., None] * np.array([0.033, 0.008, 0.004])
    colour += straw[..., None] * [0.21, 0.12, 0.064]
    beads = smoothstep(0.71, 0.9, grit + 0.38 * grain + 0.23 * body)
    rough = 0.531 + 0.019 * body + 0.016 * grain - 0.27 * beads
    weight = wet * (1 - 0.57 * chaff)
    return (height, colour, rough), weight


def bake(out, boy):
    from place.earth import png
    from texture_mips import average, from_srgb, pixels, to_srgb

    tree = palm(boy)
    fields, mix = slip()
    dry = {role: pixels(out / f"dry_{role}.png")[::-1, :, :3] for role in ("normal", "color", "orm")}
    base = from_srgb(dry["color"])

    def write(name, fields):
        height, colour, rough = fields
        dy, dx = np.gradient(height * DENSITY)
        n = dry["normal"].repeat(2, axis=0).repeat(2, axis=1) * 2 - 1
        n *= 1 - mix[..., None]
        n += np.stack([-dx, -dy, mix], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        paint = base * (1 - average(mix[..., None])) + average(colour * mix[..., None])
        orm = dry["orm"].copy()
        orm[..., 1] = orm[..., 1] * (1 - average(mix)) + average(rough * mix)
        for key, values in (("color", to_srgb(paint)), ("normal", 0.5 + 0.5 * n), ("orm", orm)):
            png(out / f"{name}_{key}.png", values[::-1])

    write("wet", fields)
    held = tuple(v.copy() for v in fields)
    press(held, tree, (0, 0), 0.14, 0.09, 1, True)
    write("pressed", held)
    press(fields, tree, (0, 0), 0.14, 0.09, 1, False)
    write("printed", fields)
    press(fields, tree, (-0.20, -0.10), 0.09, -0.18, -1, False)
    write("two_prints", fields)
