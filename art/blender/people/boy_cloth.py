"""A single shoulder wrap, gathered onto a knot over the anatomical left clavicle."""

import bpy
import numpy as np
from boy_body import dress_line
from mathutils.bvhtree import BVHTree
from model import mesh
from sculpt import smooth
from studio import simple


def cotton(out):
    """One UV tile follows the selvedge through pleats, across both faces and into the knot."""
    n = 1024
    rng = np.random.default_rng(1612)
    row, col = np.mgrid[:n, :n]
    u = row / n + 0.0013 * np.sin(col / 55) + rng.normal(0, 0.00060, row.shape)
    rgb = np.full((*row.shape, 3), [0.67, 0.573, 0.414])
    # Unequal bands of faded indigo. A single fine ochre stripe passes the waist.
    for c, w in (
        (0.027, 0.004),
        (0.043, 0.009),
        (0.085, 0.003),
        (0.133, 0.013),
        (0.153, 0.003),
        (0.229, 0.017),
        (0.25, 0.003),
        (0.28, 0.003),
        (0.303, 0.012),
        (0.444, 0.008),
        (0.607, 0.003),
        (0.674, 0.009),
        (0.697, 0.002),
        (0.767, 0.010),
        (0.811, 0.003),
        (0.872, 0.011),
        (0.918, 0.002),
    ):
        dye = [0.465, 0.271, 0.071] if c == 0.444 else [0.132, 0.169, 0.225]
        rgb[abs(u - c) < w] = dye
    grain = (
        1
        + 0.16 * rng.standard_normal(row.shape)
        + 0.09 * rng.standard_normal((1, n))
        + 0.088 * rng.standard_normal((n, 1))
        + 0.09 * np.sin(row * 2.35)
        + 0.08 * np.sin(col * 1.61)
    )
    # Occasional undyed weft over the indigo warp.
    fleck = (rng.random((n, n)) + rng.random((n, 1)) * 0.41) > 1.125
    rgb[fleck] = 0.48 * rgb[fleck] + 0.52 * np.array([0.65, 0.53, 0.37])
    rgb *= grain[:, :, None]
    rgb[rng.random(row.shape) > 0.973] = [0.43, 0.34, 0.25]
    tex = bpy.data.images.new("Strip weave", n, n, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.clip(rgb, 0, 1), np.ones_like(u))).astype("f").ravel()
    )
    tex.filepath_raw = str(out / "strip_weave.png")
    tex.file_format = "PNG"
    tex.save()
    m = simple("Strip weave", (0.53, 0.42, 0.3), 0.81)
    t = m.node_tree
    shader = t.nodes["Principled BSDF"]
    image = t.nodes.new("ShaderNodeTexImage")
    image.image = tex
    t.links.new(image.outputs[0], shader.inputs["Base Color"])
    return m


def grid(name, p, uv, m, level=0):
    h, w = p.shape[:2]
    i = np.arange((h - 1) * w).reshape(h - 1, w)[:, :-1].ravel()
    faces = np.stack((i, i + 1, i + w + 1, i + w), 1)
    obj = mesh(name, p.reshape(-1, 3), faces.tolist(), m, level)
    obj.data.uv_layers.new().data.foreach_set(
        "uv", uv.reshape(-1, 2)[faces].astype("f").ravel()
    )
    return obj


KNOT = np.array([0.087, -0.015, 1.058])


def gather_edges(p, s, t):
    """Pin both ends to one knot. Relax warp and weft against the shoulder.

    Each edge pulls equally at its endpoints. Keep the lower folds at
    their cut lengths and let only the free upper cloth take up tension.
    """
    pin = smooth(0.22, 0.50, s) * smooth(0.85, 0.68, s) * smooth(0.87, 1.0, t)
    flat = p.copy()
    flat[:, :, 2] += 0.054 * pin
    high = smooth(1.014, 1.062, flat[:, :, 2])
    flat[:, :, 0] += high * (KNOT[0] - flat[:, :, 0])
    flat[:, :, 1] += high * (KNOT[1] - flat[:, :, 1])
    result = flat.copy()
    top = pin > 0.97
    shape = smooth(0.78, 0.98, t) * smooth(-0.06, 0.5, s)
    length = [np.linalg.norm(np.diff(flat, axis=axis), axis=2) for axis in (0, 1)]
    for _ in range(28):
        change = np.zeros_like(p)
        for axis in (0, 1):
            line = np.diff(result, axis=axis)
            norm = np.maximum(1e-6, np.linalg.norm(line, axis=2))
            delta = line * (1 - length[axis] / norm)[:, :, None]
            force = change.swapaxes(0, axis)
            force[:-1] += delta.swapaxes(0, axis)
            force[1:] -= delta.swapaxes(0, axis)
        result += shape[:, :, None] * (0.18 * change + 0.09 * (flat - result))
        result[top] = KNOT + 0.18 * (flat[top] - KNOT)
    return result


def shell(mat):
    t, a = np.mgrid[0:1:54j, -np.pi : np.pi : 105j]
    s, c = np.sin(a), np.cos(a)
    hem = 0.367 + 0.015 * s + 0.004 * np.sin(5 * a) + 0.0016 * np.sin(23 * a)
    # Both edges of the strip turn down under the arm. The left ends
    # come back up over the chest and shoulder blade to meet the knot.
    top = dress_line(0.101 * s) + 0.006 * np.cos(2 * a) + 0.034 * smooth(0.33, 0.65, s)
    top -= 0.192 * smooth(0.63, 0.95, s) + 0.039 * smooth(-0.80, -1.0, s)
    z = hem + (top - hem) * t
    waist = np.exp(-(((z - 0.808) / 0.125) ** 2))
    gather = smooth(0.65, 1.0, t) * smooth(-0.82, 0.96, s)
    # Cloth hangs free below the waist. Diagonal tension from the knot
    # gives way to shorter compression folds above the opposite hip.
    slope = z - 0.475 * 0.125 * s
    fall = 0.0032 * np.sin(9 * a + z * 4.0) + 0.0022 * np.sin(
        15 * a - 3 * z + 0.4 * np.cos(6 * a)
    )
    fold = np.cos((slope + 0.012 * np.cos(3 * a + t * 2)) * 112)
    pleat = 0.008 * np.exp(-(((fold + 0.83) / 0.39) ** 2)) * smooth(0.61, 0.91, z)
    radial = (
        fall
        - pleat
        + 0.006 * gather * np.sin(a * 19 + z * 4)
        + 0.003 * np.sin(140 * slope + np.sin(6 * a)) * smooth(0.54, 0.84, z)
    )
    shoulder = smooth(0.79, 0.94, z)
    radius = (
        0.137
        - 0.020 * t
        - 0.019 * waist
        - 0.011 * np.exp(-(((z - 0.595) / 0.132) ** 2))
    )
    x = (radius * (1 - shoulder) + 0.103 * shoulder + radial * (1 - 0.5 * shoulder)) * s
    y = 0.003 - (0.106 - 0.013 * waist + radial) * c
    y += 0.034 * smooth(0.52, 0.37, z) * smooth(-0.56, -1.0, c)
    y *= 1 - 0.065 * shoulder
    # Widen around the shoulder instead of shrinking the gathered folds
    # through the chest. Keep a clear channel beneath the swinging arm.
    y -= 0.008 * c * smooth(0.93, 1.015, z)
    # Converging crease lines follow the load from the left shoulder.
    radius = np.arctan2(0.087 - x, 1.048 - z)
    depth = 0.007 * smooth(0.52, 0.934, z) * (0.5 + 0.5 * c * c)
    y -= c * depth * (0.53 * np.cos(19 * radius) + 0.47 * np.sin(36 * radius + 0.32))
    points = gather_edges(np.stack((x, y, z), 2), s, t)
    # Align the warp threads to the gather. Leave the seam at centre back.
    uv = np.stack(
        (
            a / (2 * np.pi) + 0.5,
            (z - 0.27 - 0.47 * x + 0.004 * np.cos(4 * a + t)) / 0.865,
        ),
        2,
    )
    wrap = grid("Shoulder wrapper", points, uv, mat, 1)
    hem_edge = wrap.modifiers.new("Folded edge", "SOLIDIFY")
    hem_edge.thickness = 0.00145
    hem_edge.offset = -1
    return wrap, points[0], uv[0]


def fringe(edge, uv, mat):
    """Uneven short warp ends, in small groups along the lower edge."""
    rng = np.random.default_rng(1612)
    u = np.linspace(0, len(edge) - 1, 346, endpoint=False)
    i = u.astype(int)
    mix = (u - i)[:, None]
    start = edge[i] + mix * (edge[i + 1] - edge[i])
    across = edge[i + 1] - edge[i]
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    tip = start + rng.normal(0, 0.0012, start.shape)
    tip[:, 2] -= rng.uniform(0.004, 0.013, len(u))
    w = across * rng.uniform(0.00045, 0.0016, (len(u), 1))
    points = np.stack((start - w, start + w, tip + 0.4 * w, tip - 0.4 * w), 1)
    faces = np.arange(4 * len(u)).reshape(-1, 4)
    obj = mesh("Warp ends", points.reshape(-1, 3), faces.tolist(), mat, 0)
    roots = uv[i] + mix * (uv[i + 1] - uv[i])
    coords = roots[:, None, :] + np.array(
        [[0, 0], [0.002, 0], [0.002, -0.008], [0, -0.008]]
    )
    obj.data.uv_layers.new().data.foreach_set("uv", coords.astype("f").ravel())
    return obj


def tube(name, centre, width, thickness, material, twists=0, sides=12):
    """Sweep a fluted, flattened loop along a folded length of the same cloth."""
    tangent = np.gradient(centre, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    # Parallel transport avoids a visible half turn at the top of the tie.
    n = np.array([0.0, -1.0, 0.0])
    frames = []
    for direction in tangent:
        n = n - direction * (n @ direction)
        n /= np.linalg.norm(n)
        frames.append(n)
    b = np.cross(tangent, frames)
    t, a = np.meshgrid(
        np.linspace(0, 1, len(centre)),
        np.linspace(0, 2 * np.pi, sides + 1),
        indexing="ij",
    )
    angle = twists * t * 2 * np.pi
    radius = 1 + 0.086 * np.sin(5 * a + angle) + 0.04 * np.cos(3 * a - 19 * t)
    x = radius * np.cos(a) * width
    y = radius * np.sin(a) * thickness
    w = x * np.cos(angle) - y * np.sin(angle)
    h = x * np.sin(angle) + y * np.cos(angle)
    points = (
        centre[:, None, :]
        + b[:, None, :] * w[:, :, None]
        + np.array(frames)[:, None, :] * h[:, :, None]
    )
    return grid(
        name,
        points,
        np.stack((0.15 * t, 0.11 + 0.21 * a / (2 * np.pi)), 2),
        material,
        1,
    )


def tie(mat):
    """An overhand knot with two short lengths tucked into its lower turn."""
    t = np.linspace(-0.35, 2 * np.pi + 0.36, 75)
    centre = KNOT + np.stack(
        (
            0.0075 * (np.sin(t) + 2 * np.sin(2 * t)),
            0.008 * (np.cos(t) - 2 * np.cos(2 * t)),
            0.007 * np.sin(3 * t),
        ),
        1,
    )
    return tube("Left shoulder knot", centre, 0.013, 0.010, mat, 0.52, 14)


def cord(surface):
    a = np.linspace(0, np.pi * 2, 97)
    z = 1.036 - 0.019 * np.cos(a) - 0.009 * np.maximum(np.cos(a), 0) ** 4
    points = []
    for t, h in zip(a, z):
        direction = np.array([np.sin(t), -np.cos(t), 0.0])
        p = np.array([0.0, -0.009, h])
        hit = surface.ray_cast(p, direction, 0.135)[0]
        if hit is None:
            raise ValueError(f"Open neck at cord height {h:.4f}")
        points.append(np.array(hit) + direction * 0.0063)
    points = np.array(points)
    for _ in range(3):
        points[1:-1] = 0.25 * points[:-2] + 0.5 * points[1:-1] + 0.25 * points[2:]
    return tube(
        "Palm fibre cord",
        points,
        0.0019,
        0.0017,
        simple("Cord", (0.016, 0.009, 0.006), 0.62),
        8,
        7,
    )


def dress(o, out):
    bpy.context.view_layer.update()
    surface = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    mat = cotton(out)
    fabric, edge, uv = shell(mat)
    return [fabric, tie(mat), fringe(edge, uv, mat), cord(surface)]
