"""Ten swept cornrows and a coil at the nape. All lengths below are metres."""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm


def rows(o, L):
    """Intersect rays from within the skull, then smooth along each row."""
    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    eye = L[36:48].mean(0)
    centre = eye + [0, 0.074, 0.012]
    # The first part starts at the widow's peak. Each following part begins
    # further back on the temple. Rays are in mm relative to the eye line.
    guides = [
        [
            (1, 9, 79),
            (11, 14, 88),
            (21, 44, 105),
            (16, 100, 106),
            (8, 146, 71),
            (3, 161, -13),
        ],
        [
            (7, 9, 75),
            (27, 13, 83),
            (43, 41, 91),
            (38, 100, 88),
            (27, 142, 52),
            (13, 155, -19),
        ],
        [
            (21, 9, 69),
            (39, 12, 73),
            (53, 31, 78),
            (57, 92, 65),
            (41, 136, 37),
            (21, 149, -22),
        ],
        [
            (37, 9, 60),
            (48, 15, 61),
            (64, 43, 57),
            (68, 91, 44),
            (55, 134, 17),
            (26, 149, -29),
        ],
        [
            (53, 19, 36),
            (61, 27, 40),
            (73, 51, 34),
            (73, 91, 23),
            (60, 125, 1),
            (40, 146, -32),
        ],
    ]
    t = np.linspace(0, 1, 181)
    for sign in (-1, 1):
        for i, guide in enumerate(guides):
            ray = np.asarray(guide, dtype=float) * [sign, 1, 1]
            source = eye + ray / 1000
            knots = np.r_[0, np.linalg.norm(np.diff(source, axis=0), axis=1).cumsum()]
            directions = (
                np.array([np.interp(t, knots / knots[-1], c) for c in source.T]).T
                - centre
            )
            hits = [tree.ray_cast(centre, d) for d in directions]
            if any(p is None for p, *_ in hits):
                raise ValueError("Open skull on a cornrow path")
            pos = np.array([h[0] for h in hits])
            for _ in range(68):
                pos[1:-1] = 0.25 * (pos[:-2] + 2 * pos[1:-1] + pos[2:])
            normal = norm(pos - centre)
            distance = np.r_[0, np.linalg.norm(np.diff(pos, axis=0), axis=1).cumsum()]
            width = 0.00725 + 0.00056 * np.sin(i + 4 * t)
            # The two outer rows form the widest part of her silhouette.
            if i >= 3:
                grow = smooth(0.025, 0.16, t) * smooth(0.87, 0.56, t)
                width += grow * (0.0035 if i == 3 else 0.0060)
                pos[:, 0] += sign * grow * (0.0019 if i == 3 else 0.0044)
            # Measure from where the braid emerges, excluding its buried root.
            width *= 0.39 + 0.61 * smooth(0.013, 0.040, distance)
            lift = 0.09 - 1.15 * smooth(0.021, 0.002, distance)
            yield pos + normal * (width * lift)[:, None], normal, width
    # Wind the ends into a full coil. The rear turn is held against the head.
    t = np.linspace(0, 1, 301)
    angle = 2 * np.pi * 2.39 * t
    radius = 0.045 * (1 - 0.94 * t)
    z = -0.033 + radius * np.sin(angle)
    # Lie the braid against the sloping back of the skull. Tuck the tail
    # beneath the last turn, leaving each of the other turns visible.
    depth = 0.168 + 0.48 * z + 0.017 * np.sin(t * np.pi * 0.91)
    depth -= 0.009 * smooth(-0.039, -0.073, z)
    points = eye + np.column_stack(
        [
            radius * np.cos(angle),
            depth,
            z,
        ]
    )
    yield (
        points,
        np.tile(norm(np.array([0.0, 1.0, -0.41])), (len(t), 1)),
        0.0108 * (1 - 0.57 * smooth(0.88, 1, t)),
    )


def scalp(me, L, paths):
    """Interpolate the fractional row number and distance along the parting."""
    p = np.array([v.co for v in me.vertices])
    x, y, z = (p - L[36:48].mean(0)).T
    # A single rounded hairline turns behind the temple, dips in front
    # of the ear, clears its rim, and feathers down the nape.
    edge = np.interp(
        abs(x),
        [0, 0.014, 0.025, 0.041, 0.055, 0.067, 0.081],
        [0.077, 0.073, 0.066, 0.052, 0.031, 0.013, 0.007],
    )
    side = np.interp(
        y,
        [0.016, 0.040, 0.056, 0.075, 0.097, 0.110, 0.126, 0.147],
        [0.040, 0.014, -0.012, -0.007, 0.006, -0.006, -0.043, -0.069],
    )
    edge += smooth(0.016, 0.045, y) * (side - edge)
    margin = z - edge + 0.0014 * np.sin(x * 285) + 0.0011 * np.cos(317 * y)
    # Preserve the auricle, even where it stands off the skull.
    ear = np.hypot((y - 0.097) / 0.023, (z + 0.017) / 0.030)
    margin = np.minimum(margin, np.where(abs(x) > 0.055, (ear - 1.0) * 0.025, 1))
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
    lane = np.where(k == 0, np.minimum(lane, abs(x[ids]) / 0.022), lane)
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


def braid_tile():
    """Orthographic height bake of a repeat of three crossing bundles of fibres.

    Coordinates run along, across and above a straight plait. Each fibre
    follows its bundle around the centre, then feeds into the next crossing.
    The topmost fibre shades the texel. Bake six crossings including gutters.
    """
    rng = np.random.default_rng(253)
    u = np.arange(1024)
    angle = (u - 128) * (2 * np.pi / 768)
    depth = np.full((768, 1024), -180.0)
    colour = np.full_like(depth, 0.085)
    for lock in range(3):
        phase = angle + lock * 2 * np.pi / 3
        for _ in range(128):
            alpha = rng.uniform(0, 2 * np.pi)
            radius = rng.uniform(0.0, 1.0) ** 0.36
            spin = alpha + angle * 2 + 0.09 * np.sin(9 * angle + alpha)
            y = 383 + 169 * np.sin(phase) + 142 * radius * np.cos(spin)
            z = 64 * np.sin(2 * phase) + 78 * radius * np.sin(spin)
            y += 1.36 * np.sin(17 * phase + alpha) + 0.85 * np.sin(35 * spin)
            z += 1.6 * np.sin(27 * spin)
            tone = rng.uniform(0.135, 0.282)
            for offset in (-2, -1, 0, 1, 2):
                at = np.rint(y).astype(int) + offset
                top = z - 0.86 * offset**2
                show = top > depth[at, u]
                pixels = (at[show], u[show])
                depth[pixels] = top[show]
                colour[pixels] = tone * (1 - 0.092 * abs(offset))

    # Surrounding ridges occlude the deep crossing and the centre of the weave.
    def neighbours(p, step):
        return sum(np.roll(p, i, axis) for axis in (0, 1) for i in (-step, step)) / 4

    broad = depth
    for r in (1, 2, 4, 8, 16):
        broad = (neighbours(broad, r) + broad) * 0.5
    ao = np.clip(0.85 + 0.0014 * broad + 0.007 * np.minimum(0, depth - broad), 0.31, 1)
    dy, dx = np.gradient(0.86 * broad + 0.14 * depth)
    n = norm(np.stack((-dx, -dy, np.ones_like(depth)), axis=2))
    return (colour * ao)[:, :, None] * [1, 0.958, 0.93], 0.5 + 0.5 * n


def material(out):
    """Share one atlas between the baked plait, brow hairs, lashes and nape."""
    import coils

    images = coils.atlas(out, np.random.default_rng(1824))
    for im, tile in zip(images, braid_tile()):
        pixels = np.empty((1024, 1024, 4), dtype="f")
        im.pixels.foreach_get(pixels.ravel())
        pixels[:768, :, :3] = tile
        pixels[:768, :, 3] = 1
        im.pixels.foreach_set(pixels.ravel())
        im.save()
    mat = coils.material(images, "Curls and fibres", 0.13)
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.53
    shader.inputs["Specular IOR Level"].default_value = 0.16
    for node in mat.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            node.inputs["Strength"].default_value = 0.74
    return mat


def tubes(paths, level):
    """Rounded caps on the scalp, then a full tube for the gathered ends."""
    for i, (p, n, r) in enumerate(paths):
        knot = i == len(paths) - 1
        rings = (120, 48, 24, 10)[level] if knot else (72, 24, 9, 4)[level]
        sides = (9, 6, 4, 3)[level] if knot else (5, 4, 3, 2)[level]
        ids = np.rint(np.linspace(0, len(p) - 1, rings + 1)).astype(int)
        p, n, r = p[ids], n[ids], r[ids, None]
        tangent = norm(np.gradient(p, axis=0))
        across = norm(np.cross(n, tangent))
        up = norm(np.cross(tangent, across))
        angle = np.linspace(-1, 1, sides + 1) * np.pi * (1 if knot else 0.52)
        height = np.cos(angle)
        normal = (
            height[None, :, None] * up[:, None]
            + np.sin(angle)[None, :, None] * across[:, None]
        )
        # Four rings for each crossing at the closest level.
        repeat = (6, 4, 2, 1)[level] if knot else (3, 3, 1, 1)[level]
        phase = np.linspace(0, repeat * 2 * np.pi, rings + 1)[:, None]
        width = r * (1 + 0.081 * np.sin(phase * 6) + 0.043 * np.sin(phase * 3 + angle))
        point = p[:, None] + width[:, :, None] * normal
        if not knot:
            flat = 0.15 if i % 5 >= 3 else 0.415
            point -= up[:, None] * r[:, None] * height[None, :, None] * flat
        index = np.arange((rings + 1) * (sides + 1)).reshape(rings + 1, -1)[:-1, :-1]
        faces = index.reshape(-1, 1) + [0, sides + 1, sides + 2, 1]
        u = np.arange(rings) * repeat / rings
        stride = repeat / rings
        left = u % 1
        # A face crossing the periodic seam ends in the gutter, never at u=0.
        uv = np.empty((rings, sides, 4, 2))
        uv[:, :, :, 0] = 128 + 768 * (
            left[:, None, None] + np.array([0, stride, stride, 0])
        )
        v = np.linspace(111, 655, sides + 1)
        if knot:
            v = 383 + 272 * np.sin(angle)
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
    t = np.linspace(0, 1, 4)
    eye = L[36:48].mean(0)
    for sign in (-1, 1):
        n = (69, 24)[level]
        # Single upright hairs at the bridge tip slowly into the arch.
        length = rng.uniform(0, 0.039, (n, 1))
        x = 0.007 + length + np.minimum(length, 0.005)
        upright = smooth(0.023, 0.009, x)
        q = x + (0.0043 - upright * 0.0028) * t
        centre = (
            0.018
            + 0.00155 * smooth(0.033, 0.018, q)
            + 0.0085 * smooth(0.011, 0.041, q)
            - 0.009 * smooth(0.040, 0.055, q)
        )
        rise = (rng.normal(0, 0.0011, (n, 1)) + 0.0011 * np.sin(t * 2.8)) * smooth(
            0.056, 0.026, q
        )
        rise += upright * (0.0034 * t - 0.0026)
        p = np.stack([q * sign, np.full_like(q, -0.141), eye[2] + centre + rise], 2)
        for v in p.reshape(-1, 3):
            hit = tree.ray_cast(v, (0, 1, 0), 0.13)[0]
            if hit is None:
                raise ValueError("Brow hair missed the head")
            v[:] = hit
        p[:, :, 1] -= 0.00034
        yield ribbons(p, 0.00016, p[:, 0])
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
    tips = lower[:: (2, 6)[level]][:, [0, 4, 7]].copy()
    tips[:, :, 1] -= 0.00048
    tips[:, :, 2] += 0.00032
    yield ribbons(tips, 0.000125, tips[:, 0])
    for bundle in np.split(upper, 2):
        margin = bundle[bundle[:, 0, 0].argsort()][::4, 0, :].copy()
        margin[:, 1] -= 0.00087
        margin[:, 2] -= 0.00078
        rim = np.stack((margin[:-1], margin[1:]), axis=1)
        yield ribbons(rim, 0.00074, margin[:-1])


def gathered(tree, paths, rng, level):
    """Fan fine hairs into each braid over its first two centimetres."""
    if level > 1:
        return
    count = (12, 5)[level]
    for p, n, r in paths[:-1]:
        t = np.linspace(0, 1, 5)
        axis = norm(np.cross(n[4], p[8] - p[0]))
        # Scatter roots along the hairline, then follow the head into the row.
        span = np.linspace(-0.010, 0.010, count) + rng.normal(0, 0.00029, count)
        dst = rng.integers(11, 20, count)
        at = np.rint(dst[:, None] * t).astype(int)
        offset = span[:, None] * (1 - t) ** 1.25 + 0.00056 * np.sin(
            7 * t + span[:, None] * 72
        )
        hair = p[at] + axis * offset[:, :, None]
        normal = n[at]
        for v in hair.reshape(-1, 3):
            v[:] = tree.find_nearest(v)[0]
        hair += (
            normal
            * (0.00014 + 0.00084 * np.sin(t * 2.3) + 0.0018 * t**2)[None, :, None]
        )
        yield ribbons(hair, 0.000145, np.zeros((count, 3)))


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
        z = 0.009 - 0.024 * smooth(0.043, 0.059, y) + rng.normal(0, 0.004, y.shape)
        sweep = y + 0.008 * t + 0.0019 * np.sin(4 * t + y * 300)
        rise = z + rng.uniform(0.009, 0.022, y.shape) * t
        strands = eye + np.stack([np.full_like(sweep, sign * 0.13), sweep, rise], 2)
        for v in strands.reshape(-1, 3):
            hit, axis, *_ = tree.ray_cast(v, (-sign, 0, 0), 0.095)
            if hit is None:
                raise ValueError("Temple fibre missed the head")
            v[:] = np.array(hit) + 0.00054 * np.array(axis)
        yield ribbons(strands[:, ::-1], 0.00017, np.zeros((count, 3)))
        for y, z in [(0.046, 0.013), (0.064, 0.006), (0.126, -0.024), (0.140, -0.041)]:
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
    span = tangent * 0.0022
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
        tubes(paths, level),
        nape(tree, L, paths, rng, level),
        gathered(tree, paths, rng, level),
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
