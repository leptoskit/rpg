"""Short coiled hair. Eight cuts through a layer of curls, then a broken perimeter."""

import bpy
import numpy as np
from mathutils.kdtree import KDTree
from model import mesh
from sculpt import smooth
from strands import norm, ringlets, scatter, surface


def raster(paths, size, periodic=False):
    """Deposit anti-aliased fibres from the Blender groom into texel space."""
    points = (
        paths[:, :-1, None]
        + np.diff(paths, axis=1)[:, :, None] * np.arange(8)[None, None, :, None] / 8
    )
    x, y = points.reshape(-1, 2).T * size
    a = np.zeros((size, size))
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            u, v = np.rint(x).astype(int) + i, np.rint(y).astype(int) + j
            w = np.maximum(0, 1.1 - np.hypot(x - u, y - v))
            np.add.at(a, (v % size, u % size), w)
    if not periodic:
        a[:3] = a[-3:] = a[:, :3] = a[:, -3:] = 0
    return 1 - np.exp(-a * (0.28 if periodic else 1.85))


def texture(name, pixels, folder, data=False):
    image = bpy.data.images.new(name, 1024, 1024, alpha=not data, is_data=data)
    image.pixels.foreach_set(pixels.astype("f").ravel())
    image.filepath_raw = str(folder / (name + ".png"))
    image.file_format = "PNG"
    image.save()
    return image


def tuft_tile():
    """Project the short portrait curls into a repeated density tile."""
    rng = np.random.default_rng(231)
    n = 446
    roots = np.zeros((n, 3))
    roots[:, :2] = rng.uniform(0, 0.069, (n, 2))
    normal = np.broadcast_to([0.0, 0.0, 1.0], roots.shape)
    # Same radius, pitch and root jitter as the close portrait's short coils.
    growth = normal + [0.08, 0.26, -0.15] + rng.normal(0, 0.40, roots.shape)
    strands = ringlets(
        rng, roots, normal, growth, np.full(n, 0.012), 0.00238, 0.00365, 13, 44
    )
    paths = strands.reshape(n, 13, 44, 3)[:, :3, 6:25, :2].reshape(-1, 19, 2)
    density = raster(paths / 0.069, 512, True)
    # Group the subpixel fibres into curls that remain visible one mip down.
    for axis in (0, 1):
        density = 0.57 * density + 0.215 * (
            np.roll(density, 1, axis) + np.roll(density, -1, axis)
        )
    density = np.clip(density * 1.55, 0, 1)
    return density


def clumps():
    """Rounded groups at a 10 mm pitch, with dark channels between them."""
    rng = np.random.default_rng(169)
    y, x = np.mgrid[:512, :512] / 512
    y += 0.007 * np.sin(41 * x + np.cos(31 * y))
    cells = rng.uniform(-0.29, 0.29, (10, 10, 2))
    field = np.zeros_like(x)
    for j in range(10):
        for i in range(10):
            u, v = (cells[j, i] + [i, j]) / 10
            dx, dy = abs(x - u), abs(y - v)
            r = np.hypot(np.minimum(dx, 1 - dx), np.minimum(dy, 1 - dy))
            field = np.maximum(field, smooth(rng.uniform(0.05, 0.068), 0.012, r))
    return field


def undercoat(skin_object, landmarks, beard=False):
    """Put the root colour and the same curl relief into the skin bake."""
    S = surface(skin_object)
    crown, face = masks(S, landmarks, beard)
    data = skin_object.data
    if len(crown) != len(data.vertices):
        raise ValueError("Bake the roots on the neutral mesh before subdivision")
    roots = np.maximum(crown * 0.985, face * 0.75)
    data.attributes.new("roots", "FLOAT", "POINT").data.foreach_set(
        "value", roots.astype("f")
    )
    tile = tuft_tile() * (0.7 + 0.3 * clumps())
    img = bpy.data.images.new("Follicles", 512, 512, alpha=False, is_data=True)
    img.pixels.foreach_set(
        np.dstack((tile, tile, tile, np.ones_like(tile))).astype("f").ravel()
    )
    t = data.materials[0].node_tree
    bs = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    surface_color = bs.inputs["Base Color"]
    root = t.nodes.new("ShaderNodeAttribute")
    root.attribute_name = "roots"
    position = t.nodes.new("ShaderNodeTexCoord")
    scale = t.nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = 1 / 0.069
    t.links.new(position.outputs["Object"], scale.inputs[0])
    fibres = t.nodes.new("ShaderNodeTexImage")
    fibres.image = img
    fibres.projection = "BOX"
    fibres.projection_blend = 0.32
    t.links.new(scale.outputs[0], fibres.inputs[0])
    shade = t.nodes.new("ShaderNodeMixRGB")
    shade.inputs[1].default_value = (0.012, 0.008, 0.006, 1)
    shade.inputs[2].default_value = (0.004, 0.002, 0.001, 1)
    t.links.new(fibres.outputs[0], shade.inputs[0])
    mix = t.nodes.new("ShaderNodeMixRGB")
    t.links.new(root.outputs["Fac"], mix.inputs[0])
    t.links.new(surface_color.links[0].from_socket, mix.inputs[1])
    t.links.new(shade.outputs[0], mix.inputs[2])
    t.links.new(mix.outputs[0], surface_color)
    gloss = t.nodes.new("ShaderNodeMixRGB")
    t.links.new(root.outputs["Fac"], gloss.inputs[0])
    t.links.new(bs.inputs["Roughness"].links[0].from_socket, gloss.inputs[1])
    gloss.inputs[2].default_value = (0.8, 0.8, 0.8, 1)
    t.links.new(gloss.outputs[0], bs.inputs["Roughness"])
    bump = t.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00041
    t.links.new(bs.inputs["Normal"].links[0].from_socket, bump.inputs["Normal"])
    t.links.new(root.outputs["Fac"], bump.inputs["Strength"])
    t.links.new(fibres.outputs[0], bump.inputs["Height"])
    t.links.new(bump.outputs[0], bs.inputs["Normal"])


def atlas(folder, rng):
    """The coiled tile has a wraparound gutter. The top strip holds edge tufts."""
    group = clumps()
    density = tuft_tile() * (0.65 + 0.35 * group)
    shape = np.pad(group, ((128, 128), (256, 256)), mode="wrap")
    alpha = np.zeros((1024, 1024))
    alpha[:768] = np.pad(density, ((128, 128), (256, 256)), mode="wrap")
    # Sixteen curl patches, then brow and lash strokes. Each carries a
    # transparent margin so the corners cannot show up as little leaves.
    for i in range(32):
        y, x = divmod(i, 8)
        if i < 16:
            # Open C and S arcs. One end of every fibre lands in the root
            # layer. Tight, end-on springs would merge into a block at mip 2.
            t = np.linspace(0, 1, 52)
            lines = []
            for j in range(3):
                phase = rng.uniform(-0.45, 0.45)
                bend = rng.uniform(0.10, 0.23) * np.sin(
                    t * np.pi * (1 + (i + j) % 2) + phase
                )
                x0 = 0.255 + 0.245 * j
                lines.append(
                    np.stack((x0 + bend, 0.07 + rng.uniform(0.64, 0.85) * t), 1)
                )
            lines = np.array(lines)
        else:
            t = np.linspace(0, 1, 32)
            lines = np.stack(
                (0.50 + rng.uniform(-0.26, 0.26) * np.sin(t * np.pi), 0.08 + 0.84 * t),
                1,
            )[None]
        alpha[768 + y * 64 : 832 + y * 64, x * 128 : x * 128 + 64] = raster(lines, 64)
    tone = rng.uniform(0.84, 1.17, alpha.shape) * (0.34 + 0.91 * alpha)
    rgb = tone[:, :, None] * [0.185, 0.169, 0.163]
    rgb[768:] *= 0.83
    # A few front-facing, lit arcs between the darker masses.
    rgb[:768] *= (0.68 + 1.17 * smooth(0.58, 0.88, alpha[:768]))[:, :, None]
    rgb[:768] *= (0.82 + 0.67 * shape)[:, :, None]
    relief = alpha.copy()
    relief[:768] += 9 * shape
    dy, dx = np.gradient(relief)
    normals = norm(np.stack((-dx * 2.4, -dy * 2.4, np.ones_like(alpha)), 2))
    return (
        texture("Fibre density", np.dstack((rgb, alpha)), folder),
        texture(
            "Fibre normal",
            np.dstack((0.5 + 0.5 * normals, np.ones_like(alpha))),
            folder,
            True,
        ),
        density,
    )


def material(images, name, threshold):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.62
    b.inputs["Specular IOR Level"].default_value = 0.24
    color, relief = [t.nodes.new("ShaderNodeTexImage") for _ in range(2)]
    color.image, relief.image = images[:2]
    normal = t.nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.64
    t.links.new(relief.outputs[0], normal.inputs["Color"])
    t.links.new(normal.outputs[0], b.inputs["Normal"])
    t.links.new(color.outputs[0], b.inputs["Base Color"])
    cut = t.nodes.new("ShaderNodeMath")
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = threshold
    t.links.new(color.outputs[1], cut.inputs[0])
    t.links.new(cut.outputs[0], b.inputs["Alpha"])
    return m


def patch(S, weights, count):
    """Simplify a connected patch once and reuse the connectivity at every height."""
    p, n, t, _ = S
    f = t[(weights[t].mean(1) > 0.30) & (weights[t].min(1) > 0.01)]
    ids, triangles = np.unique(f.ravel(), return_inverse=True)
    if len(f) == 0:
        raise ValueError("The groom has no surface under its roots")
    guide = mesh("Root guide", p[ids], triangles.reshape(-1, 3).tolist(), None, 0)
    if len(f) > count:
        bpy.context.view_layer.objects.active = guide
        mod = guide.modifiers.new("Profile budget", "DECIMATE")
        mod.ratio = count / len(f)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    tree = KDTree(len(ids))
    for i in ids:
        tree.insert(p[i], int(i))
    tree.balance()
    xyz = np.array([v.co for v in guide.data.vertices])
    near = np.array([tree.find(v)[1] for v in xyz])
    faces = np.array([list(f.vertices) for f in guide.data.polygons])
    bpy.data.objects.remove(guide, do_unlink=True)
    return xyz, norm(n[near]), faces, weights[near]


def masks(S, L, beard):
    p, _, _, attr = S
    crown = attr["scalp"].copy()
    lip = np.vstack([L[48:60], L[48]])
    from skin import inside, seg

    face = attr["beard"].copy() if beard else np.zeros(len(p))
    # The root under a whisker must stay outside the moving lip border.
    q = p[:, [0, 2]]
    near = p[:, 1] < L[48, 1] + 0.014
    edge = lip[:, [0, 2]]
    face[near] *= smooth(0.0017, 0.0046, seg(q[near], edge)) * (~inside(q[near], edge))
    if beard:
        # Paint the moustache above the moving upper lip, leaving the
        # philtrum thinner than the wings. No roots on nostrils or ears.
        h = p[:, 2] - np.interp(p[:, 0], L[48:55, 0], L[48:55, 2])
        moustache = (
            smooth(0.0013, 0.0045, h)
            * smooth(0.014, 0.008, h)
            * smooth(0.033, 0.023, abs(p[:, 0]))
        )
        moustache *= smooth(0.003, -0.001, p[:, 2] - L[33, 2])
        face = np.maximum(face, moustache * near)
        face *= 1 - attr["lip"]
        face *= smooth(0.078, 0.061, abs(p[:, 0]))
        # Thin across the upper cheeks. Keep the chin and under-jaw dense.
        cheek = smooth(0.022, 0.046, abs(p[:, 0])) * smooth(
            -0.030, -0.004, p[:, 2] - L[48, 2]
        )
        face *= 1 - 0.25 * cheek
        patch = smooth(0.011, 0.003, abs(p[:, 0])) * smooth(
            0.009, 0.003, abs(p[:, 2] - L[57, 2] + 0.006)
        )
        face = np.maximum(face, 0.86 * patch * near * (1 - attr["lip"]))
    face *= 1 - smooth(0.003, 0.011, p[:, 2] - L[33, 2])
    return crown, face


def build(skin_object, landmarks, folder, level, beard=False):
    """Return one game mesh in rest space. The input carries scalp and beard masks."""
    rng = np.random.default_rng(231)
    S = surface(skin_object)
    crown, facial = masks(S, landmarks, beard)
    images = atlas(folder, rng)
    # Reduce coverage by layer while sharing one colour/normal pair.
    depths = (
        [0.07, 0.22, 0.39, 0.56, 0.71, 0.82, 0.92, 1.0],
        [0.09, 0.38, 0.66, 0.91],
        [0.16, 0.46],
    )[level]
    materials = [
        material(
            images, "Coil " + name, max(0.055, float(np.quantile(images[2], 1 - cover)))
        )
        for name, cover in [
            ("base", 0.48),
            ("middle", 0.205),
            ("tips", 0.09),
        ]
    ]
    materials.append(material(images, "Loose fibres", 0.214))
    materials.append(material(images, "Brows and lashes", 0.124))
    xyz, faces, uv, slots, paint = [], [], [], [], []
    count = 0

    def append(p, f, tex, material, rgba=None):
        nonlocal count
        xyz.append(p)
        paint.append(np.ones((len(p), 4)) if rgba is None else rgba)
        faces.extend((f + count).tolist())
        uv.append(tex.reshape(-1, 2))
        slots.extend(np.broadcast_to(material, len(f)))
        count += len(p)

    for chin, mask in enumerate([crown, facial] if beard else [crown]):
        p, n, f, w = patch(S, mask, ((786, 475), (520, 280), (352, 180))[level][chin])
        x, y, z = (p - landmarks[36:48].mean(0)).T
        length = (
            (0.007 + 0.0076 * smooth(0.006, 0.079, z))
            if not chin
            else (0.0031 + 0.006 * smooth(0.005, -0.038, p[:, 2] - landmarks[48, 2]))
        )
        height = (
            length
            * (
                0.82
                + 0.09 * np.sin(328 * x + 259 * y)
                + 0.095 * np.cos(438 * z - 267 * y)
            )
            * smooth(0.08, 0.82, w)
        )
        direction = norm(
            n
            + rng.normal(0, 0.077, n.shape)
            + ([0.10, 0.19, -0.04] if not chin else [0, -0.04, -0.39])
        )
        # Use the most face-on plane for each triangle. Wrap whole faces to
        # the central tile so no triangle interpolates across a texture seam.
        axis = abs(n[f].mean(1)).argmax(1)
        axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
        base = np.take_along_axis(p[f], axes[:, None, :], axis=2) / (
            0.101 if not chin else 0.077
        )
        # Paint a density field into COLOR_0 in rest space. The glTF
        # alpha test multiplies the fibre sample by the interpolated
        # density, preserving skin between roots along an irregular edge.
        outside = S[0][(mask < 0.08) & (S[0][:, 2] > landmarks[8, 2] - 0.065)]
        border = KDTree(len(outside))
        for i, v in enumerate(outside):
            border.insert(v, i)
        border.balance()
        distance = np.array([border.find(v)[2] for v in p])
        density = w**0.45 * (
            0.34 + 0.66 * smooth(0.001, 0.012 if chin else 0.015, distance)
        )
        if chin:
            cheek = smooth(0.024, 0.044, abs(x)) * smooth(
                -0.02, 0.002, p[:, 2] - landmarks[48, 2]
            )
            density *= 1 - 0.19 * cheek
            density = np.maximum(
                density,
                0.86
                * w
                * smooth(0.03, 0.016, abs(x))
                * smooth(0.013, 0.004, abs(p[:, 2] - landmarks[51, 2])),
            )
            beard_height = p[:, 2] - landmarks[48, 2]
            centre = smooth(0.036, 0.023, abs(x))
            dense = centre * smooth(-0.006, 0.001, beard_height)
            density = np.maximum(density, 0.88 * dense * smooth(0.03, 0.59, w))
            density = np.maximum(
                density, 0.97 * w**0.37 * smooth(-0.017, -0.032, beard_height)
            )
        density *= 0.93 + 0.07 * np.cos(611 * x + 309 * y - 87 * z)
        for depth in depths:
            layer = p + direction * (0.00056 + depth * height)[:, None]
            shift = np.array([np.sin(16 * depth), np.cos(17 * depth)]) * 0.021
            q = base + shift
            q -= np.floor(q.mean(1))[:, None]
            coords = np.clip(q * 0.5 + [0.25, 0.125], [0.003, 0.003], [0.997, 0.747])
            shade = (0.50 + 0.50 * depth) * (0.92 + 0.08 * np.sin(x * 390))
            if chin:
                shade *= 0.49
            else:
                shade *= 0.294
            rgba = np.column_stack((shade, shade, shade, density))
            band = np.clip(np.floor(2.52 * depth + 0.14 * chin), 0, 2).astype(int)
            append(layer, f, coords, band, rgba)
    if level < 2:

        def fibres(root, tip, axis, width, index):
            d = tip - root
            corners = np.array([[-0.5, -0.15], [0.5, -0.15], [0.5, 1.15], [-0.5, 1.15]])
            points = (
                root[:, None]
                + d[:, None] * corners[None, :, 1:]
                + axis[:, None] * corners[None, :, :1] * width[:, None, None]
            )
            tile = np.column_stack((index % 8 * 128, 768 + index // 8 * 64))
            tex = (
                tile[:, None] + np.array([[0, 0], [64, 0], [64, 64], [0, 64]])
            ) / 1024
            append(
                points.reshape(-1, 3),
                np.arange(len(points) * 4).reshape(-1, 4),
                tex,
                4 if index.min() >= 16 else 3,
            )

        for chin, mask in enumerate([crown, facial] if beard else [crown]):
            amount = ((720, 748), (190, 90))[level][chin]
            weight = mask * (1 - mask + 0.06)
            if not chin:
                weight += mask * smooth(0.30, 0.82, S[1][:, 2]) * 0.23
            if chin:
                weight += mask * smooth(-0.3, -0.76, S[1][:, 2]) * 0.85
                weight += (
                    mask
                    * smooth(0.036, 0.019, abs(S[0][:, 0]))
                    * smooth(0, 0.005, S[0][:, 2] - landmarks[48, 2])
                    * 4.8
                )
            p, n = scatter(rng, S, weight, amount)
            h = (0.0047 if chin else 0.0079) * rng.uniform(0.46, 1.32, amount)
            if not chin:
                h += 0.0019 * smooth(0.30, 0.83, n[:, 2])
            growth = norm(
                n
                + [0, 0.13 if not chin else 0, -0.69 if chin else -0.1]
                + rng.normal(0, 0.25, p.shape)
            )
            axis = norm(np.cross(growth, rng.normal(size=p.shape)))
            fibres(
                p - n * 0.00065,
                p + growth * h[:, None],
                axis,
                rng.uniform(0.004, 0.0063, amount),
                rng.integers(0, 16, amount),
            )
        for name, num in [("hair_brows", (452, 119)), ("hair_lashes", (125, 48))]:
            if name not in bpy.data.objects:
                continue
            data = bpy.data.objects[name].data
            p = np.empty((len(data.points), 3), dtype="f")
            data.attributes["position"].data.foreach_get("vector", p.ravel())
            path = p.reshape(-1, 9, 3)
            path = path[rng.permutation(len(path))[: num[level]]]
            path[:, :, 1] -= 0.0018
            axis = norm(np.cross(path[:, -1] - path[:, 0], [0, -1, 0]))
            fibres(
                path[:, 0],
                path[:, -1],
                axis,
                np.full(len(path), 0.0024 if name == "hair_brows" else 0.0017),
                rng.integers(16, 32, len(path)),
            )
    if sum(len(f) - 2 for f in faces) > 15000:
        raise ValueError("Groom exceeds the 15,000 triangle budget")
    o = mesh("Coils", np.vstack(xyz), faces, None, 0)
    o.data.uv_layers.new().data.foreach_set("uv", np.vstack(uv).astype("f").ravel())
    colour = o.data.color_attributes.new(
        name="Growth", type="FLOAT_COLOR", domain="POINT"
    )
    colour.data.foreach_set("color", np.vstack(paint).astype("f").ravel())
    for m in materials:
        o.data.materials.append(m)
    o.data.polygons.foreach_set("material_index", np.array(slots, dtype=np.int32))
    o.data.update()
    print(
        "Coil triangles",
        sum(len(f) - 2 for f in faces),
        "layer count",
        len(depths),
        flush=True,
    )
    return o
