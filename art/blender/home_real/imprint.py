"""Press the shipping palm into a one-metre square of damp earth."""

import hashlib
import math

import gpu_textures
import numpy as np
from kit import smoothstep
from mathutils.bvhtree import BVHTree
from surfaces import blur, chopped_straw, noise2

BOY = "4c5c7171b30a9da86f449f05243d088f3dbb55947a14cfc345ecbaff4f086ac7"
# Keep the metre UV and the dry surround. Work at half a millimetre in
# the middle half metre only. One dry texel fills one 4x4 BC5 block.
DENSITY = 2048
SIDE = DENSITY // 2
AXIS = (np.arange(SIDE, dtype=np.float32) + 0.5) / DENSITY - 0.25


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
    a = AXIS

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
    load = blur(load, 2.2)
    if not held:
        load = 0.7 * load + 0.3 * np.roll(blur(load, 2.6), (6, -2 * mirror), (0, 1))
    # Squeeze slip into the gaps and break the lip where the skin pulls free.
    pushed = np.maximum(0, blur(load, 6.2) - load)
    clump = noise2(u, v, 73, 88, 770)
    crumb = noise2(u, v, 395, 419, 546)
    bank = pushed * np.maximum(0, 0.95 + 1.42 * clump + 1.1 * grit + 1.26 * crumb)
    weight = 0.62 if held else 1
    # Flatten the existing sweep under the pads before pressing the dent.
    height[region] += (0.0023 - height[region]) * smoothstep(0.01, 0.39, load) * 0.79
    height[region] += weight * (0.005 * bank - 0.0039 * load + 0.00010 * crumb * load)
    colour[region] *= 1 - weight * load[..., None] * [0.52, 0.44, 0.39]
    rough[region] -= weight * (0.014 * load + 0.024 * bank)
    footprint = np.zeros((SIDE, SIDE), bool)
    footprint[region] = load > 0.05
    print("Pressure", centre, "depth mm", round(3.9 * weight * load.max(), 2), "pixels", int((load > 0.3).sum()))
    return footprint


def slip(clay):
    """Four sweeps with ragged edges. All measurements are in metres."""
    x, y = np.meshgrid(AXIS, AXIS)
    grit = noise2(x, y, 178, 166, 402)
    grain = noise2(x, y, 821, 786, 433)
    body = noise2(x, y, 25, 32, 411)
    wet = np.zeros_like(x)
    ridge = np.zeros_like(x)
    damp = np.zeros_like(x)
    chaff = np.zeros_like(x)
    bend = y - 0.31 * x + 0.53 * x * x
    for i, (drop, dx, width) in enumerate(
        [(0.092, 0.002, 0.173), (0.028, 0.010, 0.206), (-0.043, 0.023, 0.189), (-0.132, 0.066, 0.163)]
    ):
        curve = bend - drop + (i - 1.5) * 0.047 * x + 0.005 * body
        q = (x - dx) / width
        d = np.hypot(q, curve / (0.068 if i == 3 else 0.058))
        # Water spreads into the dry plaster beyond the lip of each stroke.
        soak = smoothstep(0.031, -0.003, (d - 1) * 0.062 + 0.004 * body + 0.003 * grit)
        damp = np.maximum(damp, soak)
        t = d + 0.056 * body + 0.042 * grit + 0.018 * grain
        wipe = smoothstep(1.06, 0.90, t)
        bank = np.exp(-(((t - 0.95) / 0.075) ** 2))
        drag = noise2(x, bend, 45, 695, 915 + i)
        ridge = ridge * (1 - wipe) + bank * np.maximum(0, 0.78 + grit + 0.7 * grain) + 0.095 * drag * wipe
        wet = np.maximum(wet, wipe)
        chaff = np.maximum(chaff, smoothstep(0.66, 1, abs(q)) * wipe)
    edge = smoothstep(0.244, 0.219, np.maximum(abs(x), abs(y)))
    damp *= edge
    wet *= edge
    lumps = smoothstep(0.57, 0.92, grit + 0.27 * grain)
    straw = chopped_straw(wet.shape, DENSITY, 188, 310) * wet * np.clip(chaff + 0.23 * ridge + 0.08, 0, 1)
    height = wet * (0.0019 + 0.00025 * body + 0.00010 * grain + 0.00013 * grit + 0.00041 * lumps)
    height += 0.00086 * ridge * wet + 0.00045 * straw
    tone = 1 + 0.18 * body + 0.48 * grain + 0.27 * grit + 0.18 * ridge
    colour = tone[..., None] * clay + straw[..., None] * [0.21, 0.12, 0.064]
    # Broad matte reflection with sparse, round wet pockets.
    beads = smoothstep(0.84, 1.0, noise2(x, y, 98, 113, 748) + 0.12 * body)
    rough = 0.54 + 0.019 * body + 0.022 * grain - 0.24 * beads
    return (height, colour, rough), wet * (1 - 0.36 * chaff), damp


def bake(out, boy):
    from place.earth import png
    from survey import VILLAGE
    from texture_mips import average, from_srgb, pixels, to_srgb

    tree = palm(boy)
    dry = {role: pixels(out / f"dry_{role}.png")[::-1, :, :3] for role in ("normal", "color", "orm")}

    def expand(a, n):
        return a.repeat(n, 0).repeat(n, 1)

    def centre(a):
        k = len(a) // 4
        return a[k:-k, k:-k]

    # Wet the same earth as the plaster. Use the median to leave out straw.
    clay = np.median(from_srgb(centre(dry["color"])), axis=(0, 1))
    fields, mix, damp = slip(0.65 * clay)
    print("Dry and wet linear RGB", clay, 0.65 * clay, flush=True)

    # Quantise the dry surround to keep the extra detail local to wet clay.
    dry["normal"] = np.round(dry["normal"] * 12) / 12

    def write(name, fields):
        height, colour, rough = fields
        dy, dx = np.gradient(height * DENSITY)
        normals = expand(dry["normal"], 4)
        n = centre(normals) * 2 - 1
        n *= 1 - mix[..., None]
        n += np.stack([-dx, -dy, mix], axis=-1)
        centre(normals)[:] = 0.5 + 0.5 * n / np.linalg.norm(n, axis=-1, keepdims=True)
        paint = dry["color"].copy()
        base = from_srgb(centre(paint)) * (1 - 0.37 * average(average(damp))[..., None])
        centre(paint)[:] = to_srgb(
            base * (1 - average(average(mix))[..., None]) + average(average(colour * mix[..., None]))
        )
        orm = dry["orm"].copy()
        r = centre(orm)[..., 1]
        r += (0.63 - r) * average(average(damp))
        r += average(average(rough * mix)) - r * average(average(mix))
        for key, values in (("color", paint), ("normal", normals), ("orm", orm)):
            png(out / f"{name}_{key}.png", values[::-1])

    wall = next(t for t in VILLAGE["thing"] if t["id"] == "wall_clay")
    first, second = (m["mark"] for m in wall["shows"]["two_prints"])
    _, north, up = second["from"]
    write("wet", fields)
    held = tuple(v.copy() for v in fields)
    press(held, tree, (0, 0), first["size"], 0.09, 1, True)
    write("pressed", held)
    palm_mask = press(fields, tree, (0, 0), first["size"], 0.09, 1, False)
    write("printed", fields)
    small = press(fields, tree, (-north, up), second["size"], -0.18, -1, False)
    if not small.any() or (small & palm_mask).any() or mix[small | palm_mask].min() < 0.6:
        raise ValueError("Hand contact overlaps or leaves the slip")
    # A separating line along the diagonal gives a lower bound on the gap,
    # including the thumb and the tips, without looking at the camera.
    diagonal = (AXIS[None, :] - AXIS[:, None]) / math.sqrt(2)
    gap = diagonal[small].min() - diagonal[palm_mask].max()
    print(f"Projected hand gap at least {1000 * gap:.1f} mm", flush=True)
    if gap < 0.005:
        raise ValueError("Too little room for the clay between the two hands")
    write("two_prints", fields)
