"""A single shoulder wrap, gathered onto a knot over the anatomical left clavicle."""

import bmesh
import bpy
import numpy as np
from boy_drape import KNOT, WRAP, pleats, settle
from mathutils.bvhtree import BVHTree
from model import mesh
from sculpt import smooth
from studio import simple


def cotton(out):
    """One UV tile follows the selvedge through pleats, across both faces and into the knot."""
    n = 1536
    rng = np.random.default_rng(1612)
    row, col = np.mgrid[:n, :n].astype("f")
    # Yarn runs across the whole uncut sheet. A displaced pick bends
    # the dye boundary with it, and the next pick has a different load.
    pick = row + 1.35 * np.sin(col / 94) + 0.62 * np.sin(col / 35 + row / 79)
    pick += 0.48 * rng.standard_normal(row.shape, dtype="f")
    warp = col + 0.74 * np.sin(row / 37 + col / 45)
    v = 1 - pick / n
    rgb = np.full((*row.shape, 3), [0.565, 0.516, 0.411], dtype="f")
    yarn = rng.random((n, 1), dtype="f")
    for centre, width in (
        (0.024, 0.003),
        (0.041, 0.010),
        (0.076, 0.003),
        (0.103, 0.014),
        (0.131, 0.002),
        (0.167, 0.003),
        (0.301, 0.008),
        (0.392, 0.004),
        (0.418, 0.013),
        (0.455, 0.003),
        (0.472, 0.019),
        (0.548, 0.003),
        (0.586, 0.009),
        (0.614, 0.017),
        (0.72, 0.003),
        (0.746, 0.011),
        (0.795, 0.008),
        (0.862, 0.002),
        (0.885, 0.011),
        (0.936, 0.004),
    ):
        dye = [0.44, 0.249, 0.065] if centre == 0.301 else [0.116, 0.148, 0.193]
        # Short undyed lengths at the edges where the yarn took less colour.
        spread = width * (
            1
            + 0.09 * np.sin(19 * centre + col / 47)
            + 0.055 * np.cos(col / 16 - 41 * centre)
        )
        edge = smooth(spread + 0.0024, spread - 0.002, abs(v - centre))
        edge *= 1 - 0.64 * (rng.random(row.shape, dtype="f") < 0.12) * smooth(
            0.44 * spread, spread, abs(v - centre)
        )
        saturation = edge * (0.74 + 0.23 * yarn)
        rgb += saturation[:, :, None] * (np.array(dye, dtype="f") - rgb)
    reed = np.sin(warp * 2.18)
    thread = np.sin(pick * 2.62)
    grain = (
        1
        + 0.125 * rng.standard_normal(row.shape, dtype="f")
        + 0.11 * rng.standard_normal((1, n), dtype="f")
        + 0.13 * (yarn - 0.5)
        + 0.12 * reed
        + 0.105 * thread
        + 0.145 * reed * thread
    )
    fleck = (rng.random(row.shape, dtype="f") + 0.48 * yarn) > 1.17
    rgb[fleck] = 0.45 * rgb[fleck] + 0.55 * np.array([0.65, 0.59, 0.49])
    rgb *= grain[:, :, None]
    tex = bpy.data.images.new("Strip weave", n, n, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.clip(rgb, 0, 1), np.ones_like(row))).astype("f").ravel()
    )
    tex.filepath_raw = str(out / "strip_weave.png")
    tex.file_format = "PNG"
    tex.save()
    m = simple("Strip weave", (0.53, 0.42, 0.3), 0.81)
    m.use_backface_culling = False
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


HEM = 0.361


def cut(fabric):
    """Level the lower edge after settling. Interpolate the weave through the cut."""
    bm = bmesh.new()
    try:
        bm.from_mesh(fabric.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            plane_co=(0, 0, HEM),
            plane_no=(0, 0, 1),
            dist=1e-6,
            clear_inner=True,
        )
        bm.to_mesh(fabric.data)
    finally:
        bm.free()


def fringe(edge, uv, mat):
    """Uneven short warp ends, in small groups along the lower edge."""
    rng = np.random.default_rng(1612)
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(edge, axis=0), axis=1))]
    u = np.linspace(0, distance[-1], 488, endpoint=False)
    i = np.searchsorted(distance, u, side="right") - 1
    mix = ((u - distance[i]) / (distance[i + 1] - distance[i]))[:, None]
    start = edge[i] + mix * (edge[i + 1] - edge[i])
    across = edge[i + 1] - edge[i]
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    tip = start + rng.normal(0, 0.0012, start.shape)
    tip[:, 2] -= rng.uniform(0.010, 0.018, len(u)) + 0.002 * np.sin(145 * u)
    tip[:, :2] += 0.0027 * np.cos(169 * u[:, None] + np.array([0, 2]))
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


def fit_hips(points):
    """Round the sides of the support under the hands, keeping the pleats."""
    x, y, z = np.moveaxis(points, -1, 0)
    # Taper all the way down to the border. The lap on the boy's left
    # starts wider, so take in a little more on that side.
    rise = smooth(HEM, 0.525, z)
    hip = rise * smooth(0.760, 0.605, z)
    hem = (1 - rise) * (0.074 + 0.052 * smooth(-0.12, 0.12, x))
    side = smooth(0.024, 0.106, abs(x))
    front = smooth(0.012, -0.060, y)
    x *= 1 - hem - hip * (0.140 + 0.058 * front)
    y *= 1 - hip * side * (0.065 + 0.155 * front)
    # Leave the back round over the calves as the sides come in.
    y += 0.003 * smooth(0.450, HEM, z) * smooth(0, 0.065, y)
    # Ease the loose side fold against the waist where the elbow passes.
    waist = smooth(0.710, 0.795, z) * smooth(0.866, 0.811, z)
    x *= 1 - 0.061 * waist * side


def wrap(mat, points, pattern):
    points, pattern = pleats(points, pattern)
    fit_hips(points)
    if np.max(points[-1, :, 2]) >= HEM:
        raise ValueError("The cut is too short to level the hem")
    fabric = grid(WRAP.name, points, pattern, mat)
    cut(fabric)
    me = fabric.data
    me.flip_normals()
    tex = me.uv_layers[0]
    uv = np.empty((len(me.loops), 2), np.float32)
    tex.data.foreach_get("uv", uv.ravel())
    height = np.array([v.co.z for v in me.vertices])
    loops = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", loops)
    hem = np.flatnonzero(abs(height[loops] - HEM) < 1e-5)
    if not len(hem) or np.ptp(uv[hem, 0]) < 0.999:
        raise ValueError("The hem must cross the full width of the cloth")
    # The repeated border of the weave follows the flat pattern even
    # where the gathered edge twists through the shoulder knot.
    uv[:, 1] = 1 - uv[:, 1]
    tex.data.foreach_set("uv", uv.ravel())
    _, indices = np.unique(uv[hem, 0], return_index=True)
    border = hem[indices]
    edge = np.array([me.vertices[me.loops[i].vertex_index].co[:] for i in border])
    return [fabric, tie(mat), fringe(edge, uv[border], mat)]


def dress(o, out):
    bpy.context.view_layer.update()
    surface = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    return [*wrap(cotton(out), *settle(out)), cord(surface)]
