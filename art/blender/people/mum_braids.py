"""Ten swept cornrows and a coil at the nape. All lengths below are metres."""

import bpy
import mum
import mum_plait
import numpy as np
import plait
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm


def rows(o, L):
    """Trace the three drawings on the skull. Guide points are mm from the eye line."""
    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    eye = L[36:48].mean(0)
    centre = eye + [0, 0.074, 0.012]
    # A short row starts high on the centre parting. Below it, one long
    # arch from the forehead, two from the temple and one over the ear.
    guides = [
        [
            (2, 38, 98),
            (20, 54, 100),
            (30, 80, 103),
            (30, 96, 101),
            (23, 124, 93),
            (11, 149, 66),
            (5, 162, 34),
            (3, 161, -9),
        ],
        [
            (2.5, 18, 83),
            (16, 25, 94),
            (28, 33, 99),
            (40, 43, 96),
            (51, 66, 87),
            (54, 94, 81),
            (39, 131, 64),
            (23, 154, 33),
            (13, 158, -11),
        ],
        [
            (31, 20, 76),
            (40, 28, 79),
            (50, 41, 76),
            (58, 54, 71),
            (62, 75, 64),
            (65, 94, 64),
            (52, 131, 40),
            (36, 147, 16),
            (23, 155, -15),
        ],
        [
            (54, 35, 55),
            (61, 46, 55),
            (67, 67, 51),
            (72, 92, 46),
            (68, 116, 30),
            (56, 135, 12),
            (38, 146, -4),
            (29, 151, -22),
        ],
        [
            (64, 55, 17),
            (66, 70, 24),
            (70, 89, 22),
            (72, 107, 15),
            (64, 125, 0),
            (51, 137, -18),
            (32, 142, -32),
        ],
    ]
    # Radii at the root, first crossing, crown, turn and nape in mm.
    widths = [
        [5.4, 8.4, 10.6, 9, 7],
        [7.8, 10.6, 11.8, 10.8, 8],
        [5.6, 8.8, 9.5, 9.5, 8],
        [5.6, 8.2, 9.9, 10, 7],
        [5, 7.8, 9.1, 10, 7],
    ]
    for sign in (-1, 1):
        for i, guide in enumerate(guides):
            ray = np.array(guide, dtype=float) * [sign, 1, 1]
            if i < 2:
                ray[:3, 0] += [5, 3, 1]
                ray[:3, 2] += sign * np.array([-1.2, -3.3, -1])
            if i == 0:
                ray[:2, 0] += sign * np.array([-7.0, -3.0])
            if i == 3 and sign > 0:
                ray[:2, 1] += 6
            source = eye + ray / 1000
            knots = np.r_[0, np.linalg.norm(np.diff(source, axis=0), axis=1).cumsum()]
            directions = (
                np.stack(
                    [
                        np.interp(np.linspace(0, knots[-1], 181), knots, c)
                        for c in source.T
                    ],
                    1,
                )
                - centre
            )
            hits = [tree.ray_cast(centre, d) for d in directions]
            if any(h[0] is None for h in hits):
                raise ValueError("Open skull on a cornrow path")
            pos = np.array([h[0] for h in hits])
            for _ in range(52):
                pos[1:-1] = 0.25 * (pos[:-2] + 2 * pos[1:-1] + pos[2:])
            normal = norm(pos - centre)
            distance = np.r_[0, np.linalg.norm(np.diff(pos, axis=0), axis=1).cumsum()]
            t = distance / distance[-1]
            width = np.interp(t, [0, 0.16, 0.45, 0.8, 1], widths[i]) * 0.001
            # Let one short row slide over its mate at the top of the part.
            if i == 0:
                pos -= normal * (0.0033 * np.exp(-(((t - 0.165) / 0.11) ** 2)))[:, None]
                if sign < 0:
                    pos -= normal * (0.004 * smooth(0.12, 0.0, t))[:, None]
            yield pos + normal * (width * 0.10)[:, None], normal, width
    # Tilt the winding axis so the turns cross in profile and the tip tucks in.
    t = np.linspace(0, 1, 540)
    angle = 2 * np.pi * (3.68 * t + 0.16)
    radius = np.interp(t, [0, 0.27, 0.52, 0.76, 1], [0.025, 0.033, 0.035, 0.027, 0.004])
    y = np.interp(t, [0, 0.26, 0.52, 0.76, 1], [0.146, 0.160, 0.176, 0.189, 0.194])
    z = -0.033 + radius * np.sin(angle)
    centre = np.array([0, 0.162, -0.033])
    pitch = 0.6
    sideways = np.array([np.cos(pitch), np.sin(pitch), 0])
    axis = np.array([-np.sin(pitch), np.cos(pitch), 0])
    p = (
        eye
        + centre
        + np.outer(radius * np.cos(angle), sideways)
        + np.outer(y - 0.162 + 0.0032 * np.sin(2 * angle) + 0.14 * (z + 0.033), axis)
        + np.outer(z + 0.033, [0, 0, 1])
    )
    yield p, np.tile(axis, (len(t), 1)), 0.0109 * (1 - 0.55 * smooth(0.946, 1, t))


def scalp(me, L, paths):
    """Interpolate the fractional row number and distance along the parting."""
    p = np.array([v.co for v in me.vertices])
    x, y, z = (p - L[36:48].mean(0)).T
    # A single rounded hairline turns behind the temple, dips in front
    # of the ear, clears its rim, and feathers down the nape.
    edge = np.interp(
        abs(x),
        [0, 0.014, 0.026, 0.039, 0.048, 0.054, 0.059, 0.064, 0.069],
        [0.081, 0.079, 0.076, 0.072, 0.067, 0.057, 0.047, 0.039, 0.030],
    )
    side = np.interp(
        y,
        [0.034, 0.042, 0.048, 0.058, 0.065, 0.073, 0.086, 0.101, 0.110, 0.126, 0.147],
        [
            0.049,
            0.041,
            0.028,
            0.004,
            -0.012,
            0.003,
            0.013,
            0.008,
            -0.002,
            -0.043,
            -0.069,
        ],
    )
    edge += smooth(0.033, 0.049, y) * (side - edge)
    margin = (
        z
        - edge
        + 0.0027 * smooth(0, 0.036, x)
        + 0.0014 * np.sin(x * 285)
        + 0.0011 * np.cos(317 * y)
    )
    # The sideburn falls steeply towards the ear. Convert the vertical
    # falloff there to a wider fade measured along the skin.
    margin *= 1 - 0.55 * smooth(0.029, 0.05, y) * smooth(0.087, 0.061, y)
    ear = np.hypot((y - 0.097) / 0.023, (z + 0.017) / 0.030)
    margin = np.minimum(margin, np.where(abs(x) > 0.055, (ear - 1) * 0.025, 1))

    ids = np.flatnonzero(margin > -0.016)
    distance, progress = [], []
    for pos, _, _ in paths[:5]:
        tree = KDTree(len(pos))
        for i, v in enumerate(pos):
            tree.insert(v, i)
        tree.balance()
        q = p[ids].copy()
        q[:, 0] = -abs(q[:, 0])
        pair = np.array([tree.find(point)[1:] for point in q])
        distance.append(pair[:, 1])
        progress.append(pair[:, 0] / (len(pos) - 1))
    nearest = np.argsort(distance, axis=0)[:2]
    d = np.take_along_axis(np.array(distance), nearest, axis=0)
    k, other = nearest
    lane = k + 0.5 + (other - k) * d[0] / np.maximum(d.sum(0), 1e-6)
    lane = np.where(k == 0, np.minimum(lane, abs(x[ids]) / 0.018), lane)
    along = np.take_along_axis(np.array(progress), k[None], axis=0)[0]
    for name, values in [
        ("roots", margin[ids]),
        ("row", lane * np.sign(x[ids])),
        ("along", along),
    ]:
        data = np.zeros(len(p), dtype="f")
        data[ids] = values
        if name == "roots":
            data[margin <= -0.016] = -0.016
        me.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", data)


def stud(H):
    """The one brass stud sits against the anterior surface of the right lobe."""
    import studio

    centre = H[7486] + [0.0005, -0.004, 0.006]
    bpy.ops.mesh.primitive_ico_sphere_add(
        subdivisions=2, radius=0.0021, location=centre
    )
    o = bpy.context.object
    o.name = o.data.name = "Brass stud"
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    o.data.shade_smooth()
    mat = studio.simple("Hammered brass", (0.58, 0.328, 0.06), 0.34)
    mat.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.92
    o.data.materials.append(mat)
    return o


def material(out):
    """Share one atlas between the baked plait, brow hairs, lashes and nape."""
    import coils

    images = coils.atlas(out, np.random.default_rng(1824))
    tint, ridge, roughness, alpha, (wisps, tips), _ = plait.bake()
    roots, pulled = mum_plait.roots()
    for im, tile in zip(images, (tint, ridge)):
        pixels = np.empty((1024, 1024, 4), dtype="f")
        im.pixels.foreach_get(pixels.ravel())
        pixels[:768, :, :3] = tile
        pixels[:768, :, 3] = 1
        if im == images[0]:
            pixels[:768, :, 3] = alpha
            pixels[832:960, :768] = wisps
            pixels[832:960, 768:960] = roots
        else:
            pixels[832:960, :768, :3] = tips
            pixels[832:960, 768:960, :3] = pulled
        im.pixels.foreach_set(pixels.ravel())
        im.save()
    mat = coils.material(images, "Curls and fibres", 0.13)
    shader = mat.node_tree.nodes["Principled BSDF"]
    pixels = np.full((1024, 1024, 4), 0.51, dtype="f")
    pixels[:768, :, :3] = roughness[:, :, None]
    pixels[:, :, 3] = 1
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = coils.texture("Plait roughness", pixels, out, data=True)
    split = mat.node_tree.nodes.new("ShaderNodeSeparateColor")
    mat.node_tree.links.new(node.outputs[0], split.inputs[0])
    mat.node_tree.links.new(split.outputs[1], shader.inputs["Roughness"])

    shader.inputs["Specular IOR Level"].default_value = 0.245
    for node in mat.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.74
    return mat


def tubes(tree, paths, level):
    """Rounded caps on the scalp, then a full tube for the gathered ends."""
    rng = np.random.default_rng(82)
    for i, (p, n, r) in enumerate(paths):
        knot = i == len(paths) - 1
        # Preserve the lower levels' reduction allocations as well as the
        # fitted soles. Most of the extra close-up rings go to the lobes.
        rings = (
            (220, 60, 30, 10)[level] if knot else (84, 21, 8 + (i % 5 == 1), 4)[level]
        )
        sides = (8, 6, 4, 3)[level] if knot else (8, 4, 3, 2)[level]
        distance = (
            mum.HEAD_SCALE
            * np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        )
        tangent = norm(np.gradient(p, axis=0))
        across = norm(np.cross(n, tangent))
        up = norm(np.cross(tangent, across))
        if not knot and level < 2:
            yield mum_plait.fan(
                tree, p, r[:, None], up, across, rng, level, extra=i % 5 == 0
            )
        along = np.linspace(0, distance[-1], rings + 1)

        samples = np.column_stack(
            [
                np.interp(along, distance, c)
                for c in np.column_stack([p, up, across, r]).T
            ]
        )
        p, up, across, r = np.split(samples, [3, 6, 9], axis=1)
        up, across = norm(up), norm(across)

        # Shift the cut into the repeat for each neighbour. Both the
        # surface sample and texture coordinates use the same phase.
        turn = ((i - 3) * 1.37) % plait.PAIRS + along / plait.PITCH
        angle = np.linspace(-np.pi / 2, (1.5 if knot else 0.5) * np.pi, sides + 1)
        if knot:
            normal = (
                np.cos(angle)[:, None] * up[:, None]
                + np.sin(angle)[:, None] * across[:, None]
            )
            point = p[:, None] + r[:, None] * normal
        else:
            point, normal = plait.lobes(p, r, up, across, turn, sides)
            if level < 2:
                yield mum_plait.strays(p, r, up, across, rng, (30, 8)[level])

        index = np.arange((rings + 1) * (sides + 1)).reshape(rings + 1, -1)[:-1, :-1]
        faces = index.reshape(-1, 1) + [0, sides + 1, sides + 2, 1]
        # Keep the UV at each crossing in the 128 pixel gutter, even
        # when a distant level has more than one turn between rings.
        step = np.minimum(1.0, np.diff(turn))
        start = (turn[0] + np.r_[0, step.cumsum()[:-1]]) % plait.PAIRS
        end = start + step
        uv = np.empty((rings, sides, 4, 2))
        uv[:, :, :, 0] = 128 + 128 * np.stack([start, end, end, start], axis=1)[:, None]

        v = 2 * plait.HEIGHT * (0.5 + np.arcsin(np.sin(angle)) / plait.ANGLE)

        uv[:, :, :, 1] = np.stack([v[:-1], v[:-1], v[1:], v[1:]], 1)
        yield point, normal, faces, uv.reshape(-1, 2) / 1024, np.zeros_like(point)


def ribbons(p, width, roots):
    """Narrow tapering fibres whose roots can follow the facial expression."""
    side = norm(np.cross(np.gradient(p, axis=1), [0, -1, 0]))
    count, steps = p.shape[:2]
    strip = side * width * np.linspace(1, 0.1, steps)[None, :, None]
    points = np.stack([p - strip, p + strip], axis=2)
    normals = norm(points * [7, 0, 0] + [0, -1, 0.08])
    first = np.arange(count * steps).reshape(count, steps)[:, :-1]
    faces = 2 * first.reshape(-1, 1) + [0, 1, 3, 2]
    uv = np.tile(
        [[0.95, 0.95], [0.98, 0.95], [0.98, 0.98], [0.95, 0.98]], (len(faces), 1)
    )
    return (
        points,
        normals,
        faces,
        uv,
        np.broadcast_to(roots[:, None, None], points.shape),
    )


def facial_fibres(tree, L, level, rng):
    """Comb two slim brow arches and retain the actual lash curves and wet margin."""
    if level > 1:
        return
    t = np.linspace(0, 1, 3)
    eye = L[36:48].mean(0)
    for sign in (-1, 1):
        # Spread the same number of ribbon segments over finer individual
        # hairs. A few upright ones reach below the inner end of each arch.
        n = (103 + (sign > 0), 36)[level]
        # Single upright hairs at the bridge tip slowly into the arch.
        x = 0.010 + rng.uniform(0, 0.040, (n, 1))
        upright = smooth(0.023, 0.009, x)
        q = x + (rng.uniform(0.0038, 0.0061, x.shape) - upright * 0.0026) * t
        centre = (
            0.018
            + 0.00155 * smooth(0.033, 0.018, q)
            + 0.0086 * smooth(0.011, 0.038, q)
            - 0.0082 * smooth(0.037, 0.055, q)
        )
        rise = rng.normal(0, 0.00155, x.shape) + 0.00145 * np.sin(t * 3.2)
        rise *= 0.32 + 0.68 * smooth(0.056, 0.031, q)
        rise += upright * (0.0042 * t - 0.0039)
        p = np.stack([q * sign, np.full_like(q, -0.141), eye[2] + centre + rise], 2)
        for v in p.reshape(-1, 3):
            hit = tree.ray_cast(v, (0, 1, 0), 0.13)[0]
            if hit is None:
                raise ValueError("Brow hair missed the head")
            v[:] = hit
        p[:, :, 1] -= 0.00054
        width = 0.000138 * (0.43 + 0.57 * smooth(0.051, 0.033, x))
        yield ribbons(p, width[:, :, None], p[:, 0])
    lashes = bpy.data.objects["hair_lashes"].data
    points = np.empty((len(lashes.points), 3), dtype="f")
    lashes.attributes["position"].data.foreach_get("vector", points.ravel())
    upper = np.vstack([points.reshape(-1, 9, 3)[i : i + 132] for i in (0, 186)])
    p = upper[:: (2, 5)[level]][:, [0, 3, 6, 8]].copy()
    # The upper lashes project beyond the wet lid before turning upwards.
    q = np.linspace(0, 1, 4)
    outer = smooth(0.015, 0.036, abs(p[:, 0, 0]))[:, None]
    p[:, :, 1] -= 0.00079 + 0.0025 * q * outer
    p[:, :, 2] += 0.0018 * outer * q**2 - 0.00070
    p[:, :, 0] += np.sign(p[:, :, 0]) * 0.0018 * outer * q
    yield ribbons(p, 0.00023, p[:, 0])
    lower = np.vstack([points.reshape(-1, 9, 3)[i : i + 54] for i in (132, 318)])
    # Leave gaps between the short, fine lower lashes. Vary both
    # length and angle so their ends do not draw a second lid.
    ids = np.arange(0, len(lower), (3, 6)[level])
    ids += rng.integers(0, 3, len(ids))
    tips = lower[ids][:, [0, 3, 6]].copy()
    tips[:, 1:] = tips[:, :1] + (tips[:, 1:] - tips[:, :1]) * rng.uniform(
        0.48, 0.90, (len(tips), 1, 1)
    )
    tips[:, 1:, 0] += rng.normal(0, 0.00043, (len(tips), 1)) * [0.4, 1]
    tips[:, :, 1] -= 0.00048
    tips[:, :, 2] += 0.00032
    yield ribbons(tips, 0.000098, tips[:, 0])
    for bundle in np.split(upper, 2):
        margin = bundle[bundle[:, 0, 0].argsort()][::4, 0, :].copy()
        margin[:, 1] -= 0.00087
        margin[:, 2] -= 0.00078
        rim = np.stack((margin[:-1], margin[1:]), axis=1)
        yield ribbons(rim, 0.00074, margin[:-1])


def nape(tree, L, paths, rng, level):
    """A few short curls standing off the nape beneath the outer turn."""
    if level > 1:
        return
    p, n, r = paths[-1]
    ids = rng.integers(0, len(p) // 2, (136, 40)[level])
    tangent = norm(np.gradient(p, axis=0))[ids]
    up = norm(np.cross(tangent, n[ids]))
    root = p[ids] + r[ids, None] * up * 0.86
    # The loose ends sweep back a little as they leave the coil.
    tip = root + (up + 0.15 * n[ids]) * rng.uniform(0.003, 0.006, (len(ids), 1))
    # A few loose coils break the outline in front of and behind each ear.
    eye = L[36:48].mean(0)
    for sign in (-1, 1):
        # The lowest temple hairs turn back towards the ear independently.
        count = (42, 10)[level]
        t = np.linspace(0, 1, 4)
        y = rng.uniform(0.042, 0.073, (count, 1))
        z = 0.036 - 0.047 * smooth(0.042, 0.066, y) + rng.normal(0, 0.004, y.shape)
        sweep = y + 0.008 * t + 0.0019 * np.sin(4 * t + y * 300)
        rise = z + rng.uniform(0.009, 0.022, y.shape) * t
        strands = eye + np.stack([np.full_like(sweep, sign * 0.13), sweep, rise], 2)
        for v in strands.reshape(-1, 3):
            hit, axis, *_ = tree.ray_cast(v, (-sign, 0, 0), 0.095)
            if hit is None:
                raise ValueError("Temple fibre missed the head")
            v[:] = np.array(hit) + 0.00054 * np.array(axis)
        yield ribbons(strands[:, ::-1], 0.000115, np.zeros((count, 3)))
        for y, z in [(0.050, 0.025), (0.064, 0.004), (0.126, -0.024), (0.140, -0.041)]:
            for _ in range((24, 8)[level]):
                origin = eye + [
                    sign * 0.125,
                    y + rng.normal(0, 0.005),
                    z + rng.normal(0, 0.0065),
                ]
                hit, axis, *_ = tree.ray_cast(origin, (-sign, 0, 0), 0.086)
                if hit is None:
                    continue
                direction = norm(np.array(axis) + [0, 0.7, -0.36])
                root = np.vstack([root, np.array(hit) - 0.0004 * direction])
                tip = np.vstack(
                    [tip, np.array(hit) + direction * rng.uniform(0.002, 0.0045)]
                )
                tangent = np.vstack(
                    [tangent, norm(np.cross(direction, rng.normal(size=3)))]
                )
                up = np.vstack([up, axis])
    span = tangent * 0.0016
    verts = np.stack([root - span, root + span, tip + span, tip - span], 1)
    tile = np.column_stack(
        [rng.integers(0, 8, len(root)) * 128, np.full(len(root), 768)]
    )
    uv = tile[:, None] + np.array([[0, 0], [64, 0], [64, 64], [0, 64]])
    faces = np.arange(len(root) * 4).reshape(-1, 4)
    yield (
        verts,
        np.broadcast_to(up[:, None], verts.shape),
        faces,
        uv.reshape(-1, 2) / 1024,
        np.zeros_like(verts),
    )


def build(o, L, out, level, paths):
    import game
    import occlusion
    from model import mesh

    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    rng = np.random.default_rng(834)
    vertices, normals, faces, uvs, roots = [], [], [], [], []
    count = 0
    for source in (
        tubes(tree, paths, level),
        nape(tree, L, paths, rng, level),
        facial_fibres(tree, L, level, rng),
    ):
        for p, n, f, tex, root in source:
            vertices.append(p.reshape(-1, 3))
            normals.append(n.reshape(-1, 3))
            roots.append(root.reshape(-1, 3))
            # Both sides of a curled card can cross the skin tangent. Keep
            # each triangle facing its fibre normals and move its UVs with it.
            corners = np.array([[0, 1, 2], [0, 2, 3]])
            tri = f[:, corners].reshape(-1, 3)
            coords = tex.reshape(-1, 4, 2)[:, corners].reshape(-1, 3, 2)
            a, b, c = vertices[-1][tri].transpose(1, 0, 2)
            back = (np.cross(b - a, c - a) * normals[-1][tri].sum(1)).sum(1) < 0
            tri[back] = tri[back, ::-1]
            coords[back] = coords[back, ::-1]
            faces.append(tri + count)
            uvs.append(coords.reshape(-1, 2))
            count += len(vertices[-1])
    groom = mesh(
        "Coils", np.vstack(vertices), np.vstack(faces).tolist(), material(out), 0
    )
    me = groom.data
    me.uv_layers.new().data.foreach_set("uv", np.vstack(uvs).astype("f").ravel())
    for name, values in [("HairRoot", roots), ("FibreNormal", normals)]:
        me.attributes.new(name, "FLOAT_VECTOR", "POINT").data.foreach_set(
            "vector", np.vstack(values).astype("f").ravel()
        )
    tint = np.tile([0.81, 0.80, 0.78, 1.0], (len(me.vertices), 1)).astype("f")
    me.color_attributes.new(
        name="Growth", type="FLOAT_COLOR", domain="POINT"
    ).data.foreach_set("color", tint.ravel())
    me.normals_split_custom_set_from_vertices(np.vstack(normals).tolist())
    occlusion.visibility(me, np.full(len(me.vertices), 0.89))
    print("Braids and lashes", game.triangles(groom), flush=True)
    return groom
