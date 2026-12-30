"""Short coiled hair. Shells over the roots, with separate fibres at the surface."""

from functools import cache

import bpy
import numpy as np
import occlusion
from mathutils.bvhtree import BVHTree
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


def tuft_tile(*, resolve=False):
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
    if resolve:
        # An unfiltered cut through the outermost fibres. Keep the gaps
        # between turns for colour and relief, even where opacity is dense.
        surface_fibres = raster(paths[::2] / 0.069, 512, True)
    # Group the subpixel fibres into curls that remain visible one mip down.
    for axis in (0, 1):
        density = 0.57 * density + 0.215 * (
            np.roll(density, 1, axis) + np.roll(density, -1, axis)
        )
    density = np.clip(density * 1.55, 0, 1)
    return (density, surface_fibres) if resolve else density


def clumps():
    """Rounded groups at a 10 mm pitch, with dark channels between them."""
    rng = np.random.default_rng(169)
    y, x = np.mgrid[:512, :512] / 512
    y += 0.007 * np.sin(41 * x + np.cos(31 * y))
    cells = rng.uniform(-0.48, 0.48, (10, 10, 2))
    field = np.zeros_like(x)
    for j in range(10):
        for i in range(10):
            u, v = (cells[j, i] + [i, j]) / 10
            dx, dy = abs(x - u), abs(y - v)
            r = np.hypot(np.minimum(dx, 1 - dx), np.minimum(dy, 1 - dy))
            field = np.maximum(field, smooth(rng.uniform(0.032, 0.079), 0.012, r))
    return field


@cache
def overhead():
    """Project short locks from above onto a repeating 69 mm square.

    Three staggered beds of hooks cover one another. At a crossing the
    upper fibre hides the lower and shades the hollow alongside it.
    """
    from boy import PORTRAIT_COILS

    rng = np.random.default_rng(464)
    height = np.zeros((512, 512))
    for layer, count in enumerate((28, 24, 21)):
        _, _, _, radius, pitch, _ = PORTRAIT_COILS[layer % 2]
        n = count**2
        normal = np.tile([0.0, 0.0, 1.0], (n, 1))
        xy = np.indices((count, count)).reshape(2, n).T
        centres = (xy + rng.random((n, 2))) / count
        h = ringlets(
            rng,
            np.zeros_like(normal),
            normal,
            normal + rng.normal(0, 0.20, (n, 3)),
            np.full(n, pitch),
            radius,
            pitch,
            1,
            44,
        )[:, 9:41, :2]
        h -= h.mean(axis=1, keepdims=True)
        span = np.ptp(h, axis=1).max(axis=1)
        h *= (rng.uniform(0.0021, 0.0042, n) / span)[:, None, None]
        strand = raster(centres[:, None] + h / 0.069, 512, periodic=True)
        height = np.maximum(height, strand * (0.52 + 0.24 * layer))
    # Surround each lock with softer fibres. The local horizon darkens
    # recesses at the root, independently of the alpha-test threshold.
    blur = height
    for step in (1, 1, 2, 3):
        for axis in (0, 1):
            blur = 0.5 * blur + 0.25 * (
                np.roll(blur, step, axis) + np.roll(blur, -step, axis)
            )
    occlusion = np.clip(1 - 1.6 * np.maximum(blur - height, 0), 0.25, 1)
    coverage = np.clip(0.67 * height + 0.95 * blur, 0, 1)
    return coverage, height, occlusion


def brow_taper(x, inner):
    return inner + (1 - inner) * smooth(0.013, 0.026, abs(x))


def undercoat(
    skin_object,
    landmarks,
    beard=False,
    *,
    growth=None,
    inner_brow=1.0,
    tufts=None,
    root_colours=((0.012, 0.008, 0.006), (0.004, 0.002, 0.001)),
):
    """Put the root colour and the same curl relief into the skin bake."""
    S = surface(skin_object)
    crown, face, _ = growth if growth is not None else groom(S, landmarks, beard)
    data = skin_object.data
    if len(crown) != len(data.vertices):
        raise ValueError("Bake the roots on the neutral mesh before subdivision")
    from skin import seg

    # A faint shadow below the separate hairs, tapering out at the tail.
    brow = np.minimum(seg(S[0], landmarks[17:22]), seg(S[0], landmarks[22:27]))
    shadow = smooth(0.009, 0.002, brow) * smooth(0.051, 0.026, abs(S[0][:, 0]))
    shadow *= brow_taper(S[0][:, 0], inner_brow)
    roots = np.maximum.reduce(
        (
            smooth(0.0, 0.83, crown),
            face**0.74 * (0.94 if beard else 0.57),
            shadow * 0.25,
        )
    )
    if beard:
        data.attributes["beard"].data.foreach_set("value", face.astype("f"))
    data.attributes.new("roots", "FLOAT", "POINT").data.foreach_set(
        "value", roots.astype("f")
    )
    if tufts:
        _, height, visibility = overhead()
        tile = np.clip(1.25 * height * visibility, 0, 1)
    else:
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
    for slot, colour in enumerate(root_colours, 1):
        shade.inputs[slot].default_value = (*colour, 1)
    t.links.new(fibres.outputs[0], shade.inputs[0])
    mix = t.nodes.new("ShaderNodeMixRGB")
    coverage = root.outputs["Fac"]
    if tufts or beard:
        # Resolve tiny breaks in the hairline in the base map, even when
        # the individual hairs are smaller than a pixel.
        strokes = t.nodes.new("ShaderNodeMath")
        strokes.operation = "MULTIPLY_ADD"
        t.links.new(fibres.outputs[0], strokes.inputs[0])
        strokes.inputs[1].default_value = 1.32 if tufts else 1.08
        strokes.inputs[2].default_value = 0.67 if tufts else 0.76
        mask = t.nodes.new("ShaderNodeMath")
        mask.operation = "MULTIPLY"
        mask.use_clamp = True
        t.links.new(coverage, mask.inputs[0])
        t.links.new(strokes.outputs[0], mask.inputs[1])
        coverage = mask.outputs[0]
    relief = coverage
    if beard:
        # The gaps in the cards must reveal dark roots, even under direct
        # sun. Use the nine-millimetre skin taper without the texture holes.
        data.attributes.new("scalp_cover", "FLOAT", "POINT").data.foreach_set(
            "value", crown.astype("f")
        )
        scalp = t.nodes.new("ShaderNodeAttribute")
        scalp.attribute_name = "scalp_cover"
        floor = t.nodes.new("ShaderNodeMath")
        floor.operation = "MAXIMUM"
        t.links.new(scalp.outputs["Fac"], floor.inputs[0])
        t.links.new(coverage, floor.inputs[1])
        coverage = floor.outputs[0]
    t.links.new(coverage, mix.inputs[0])
    t.links.new(surface_color.links[0].from_socket, mix.inputs[1])
    t.links.new(shade.outputs[0], mix.inputs[2])
    t.links.new(mix.outputs[0], surface_color)
    gloss = t.nodes.new("ShaderNodeMixRGB")
    t.links.new(coverage, gloss.inputs[0])
    t.links.new(bs.inputs["Roughness"].links[0].from_socket, gloss.inputs[1])
    gloss.inputs[2].default_value = (0.8, 0.8, 0.8, 1)
    if beard:
        matte = t.nodes.new("ShaderNodeMixRGB")
        t.links.new(scalp.outputs["Fac"], matte.inputs[0])
        t.links.new(gloss.outputs[0], matte.inputs[1])
        matte.inputs[2].default_value = (0.93, 0.93, 0.93, 1)
        gloss = matte
    t.links.new(gloss.outputs[0], bs.inputs["Roughness"])
    bump = t.nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = 0.00041
    t.links.new(bs.inputs["Normal"].links[0].from_socket, bump.inputs["Normal"])
    t.links.new(relief, bump.inputs["Strength"])
    t.links.new(fibres.outputs[0], bump.inputs["Height"])
    t.links.new(bump.outputs[0], bs.inputs["Normal"])


def atlas(folder, rng, pigment=None, tufts=None, *, resolve=False, silver=False):
    """The coiled tile has a wraparound gutter. The top strip holds edge tufts."""
    resolve = resolve and not tufts and pigment is None
    if tufts:
        density, group, visibility = overhead()
    else:
        group = clumps()
        if resolve:
            density, ridges = tuft_tile(resolve=True)
        else:
            density = tuft_tile()
        density *= 0.65 + 0.35 * group
    shape = np.pad(group, ((128, 128), (256, 256)), mode="wrap")
    alpha = np.zeros((1024, 1024))
    alpha[:768] = np.pad(density, ((128, 128), (256, 256)), mode="wrap")
    if tufts:
        tufts.project(alpha, raster, single=silver)
    else:
        # Cut through a spring at an angle. Each patch carries a root and
        # two offset turns. Keep a gutter around the 64 px square at every mip.
        for i in range(16):
            y, x = divmod(i, 8)
            t = np.linspace(0, 1, 84)
            phase = rng.uniform(-0.4, 0.4)
            angle = (2.15 + rng.random() * 0.65) * np.pi * t - np.pi / 2 + phase
            r = rng.uniform(0.31, 0.40)
            u = 0.50 + r * np.cos(angle)
            v = 0.68 + 0.064 * t + (0.196 if i >= 8 else 0.145) * np.sin(angle)
            stem = np.linspace(0, 1, 21, endpoint=False)
            u = np.r_[0.5 + (u[0] - 0.5) * stem, u]
            v = np.r_[0.105 + (v[0] - 0.105) * stem, v]
            lines = np.array(
                [np.stack((u, v), 1), np.stack((u * 0.87 + 0.078, v * 0.94 + 0.052), 1)]
            )
            alpha[768 + y * 64 : 832 + y * 64, x * 128 : x * 128 + 64] = raster(
                lines, 64
            )
    tone = rng.uniform(0.91, 1.08, alpha.shape)
    if pigment is None:
        tone *= 0.64 + 0.58 * alpha
        rgb = tone[:, :, None] * [0.219, 0.210, 0.223]
        if resolve:
            # Hair-dark intervals and a thin reflection on each rounded strand.
            # Preserve the density distribution that determines the alpha cuts.
            fibre = np.pad(ridges, ((128, 128), (256, 256)), mode="wrap")
            rgb[:768] *= (0.64 + 1.58 * fibre**1.6)[:, :, None]
            # Light catches the outside turn of a free curl, leaving the
            # short stem against the skin dark. Do not lift brow ribbons.
            rgb[768:896] *= 0.89 + 0.37 * alpha[768:896, :, None]
            # Warm charcoal even in the skylight. Limit the albedo at the
            # exposed turns so the mip chain cannot turn into white rings.
            rgb[:896] = np.minimum(rgb[:896], 0.31) * [1.04, 0.97, 0.84]
        else:
            rgb[:768] *= (0.74 + 0.48 * shape)[:, :, None]
    else:
        # Density already controls opacity. Brightening the same clumps
        # again in the colour map makes pale streaks over dark hair.
        rgb = tone[:, :, None] * pigment
        if tufts:
            sky = np.pad(visibility, ((128, 128), (256, 256)), mode="wrap")
            tufts.shade(rgb, shape, sky)
    # One opaque texel region for the actual tapered brow and eyelash ribbons.
    rgb[960:, 960:] = (
        (0.064, 0.047, 0.037) if pigment is None else np.array(pigment) * 0.62
    )
    alpha[960:, 960:] = 1
    if silver:
        # Silver brows can share the scalp texture without bleaching the lashes.
        rgb[960:, 960:] = (0.085, 0.072, 0.064)
        rgb[960:, 768:896] = (0.66, 0.60, 0.53)
        alpha[960:, 768:896] = 1
        # Preserve detail in pale coils. The dark scalp recipe boosts
        # highlights beyond a white fibre's reflectance.
        rgb[:960] = 0.72 * np.tanh(rgb[:960] / 0.94) + [0.237, 0.197, 0.162]
    elif tufts:
        # Give the brows their own warm strip alongside the darker lashes.
        rgb[960:, 768:896] = (0.218, 0.134, 0.076)
        alpha[960:, 768:896] = 1
    relief = alpha.copy()
    if resolve:
        relief[:768] = 0.54 * alpha[:768] + 2.5 * fibre
    else:
        relief[:768] += 3.4 * shape
    dy, dx = np.gradient(relief)
    normals = norm(np.stack((-dx * 1.1, -dy * 1.1, np.ones_like(alpha)), 2))
    if tufts:
        # Below the outer layer's cutoff, above the dense core's. In the
        # transition both layers still resolve the individual hooks.
        np.maximum(alpha[:768], 0.14, out=alpha[:768])
    fibres = texture("Fibre density", np.dstack((rgb, alpha)), folder)
    if tufts:
        fibres["alphaTiles"] = tufts.alpha_tiles()
    return (
        fibres,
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
    b.inputs["Roughness"].default_value = 0.86
    b.inputs["Specular IOR Level"].default_value = 0.10
    color, relief = [t.nodes.new("ShaderNodeTexImage") for _ in range(2)]
    color.image, relief.image = images[:2]
    normal = t.nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.32
    t.links.new(relief.outputs[0], normal.inputs["Color"])
    t.links.new(normal.outputs[0], b.inputs["Normal"])
    t.links.new(color.outputs[0], b.inputs["Base Color"])
    cut = t.nodes.new("ShaderNodeMath")
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = threshold
    t.links.new(color.outputs[1], cut.inputs[0])
    t.links.new(cut.outputs[0], b.inputs["Alpha"])
    return m


def patch(S, weights, count, cutoff, lip=None):
    """Simplify a connected patch once and reuse the connectivity at every height."""
    p, n, t, _ = S
    f = t[(weights[t].mean(1) > cutoff) & (weights[t].min(1) > 0.01)]
    ids, triangles = np.unique(f.ravel(), return_inverse=True)
    if len(f) == 0:
        raise ValueError("The groom has no surface under its roots")
    guide = mesh("Root guide", p[ids], triangles.reshape(-1, 3).tolist(), None, 0)
    if len(f) > count:
        bpy.context.view_layer.objects.active = guide
        mod = guide.modifiers.new("Profile budget", "DECIMATE")
        mod.ratio = count / len(f)
        if lip is not None and count >= 980:
            # Reserve detail below the nose only on the close groom.
            # At game density pinning this many vertices leaves broad
            # triangles spanning the chin, which then sink into the jaw.
            group = guide.vertex_groups.new(name="Upper lip")
            group.add(np.flatnonzero(lip[ids]).tolist(), 1.0, "REPLACE")
            mod.vertex_group = group.name
            mod.invert_vertex_group = True
            mod.vertex_group_factor = 2.8
        bpy.ops.object.modifier_apply(modifier=mod.name)
    tree = KDTree(len(ids))
    for i in ids:
        tree.insert(p[i], int(i))
    tree.balance()
    xyz = np.array([v.co for v in guide.data.vertices])
    near = np.array([tree.find(v)[1] for v in xyz])
    faces = np.array([list(f.vertices) for f in guide.data.polygons])
    bpy.data.objects.remove(guide, do_unlink=True)
    return xyz, norm(n[near]), faces, near


def groom(
    S, L, beard=False, *, density=None, length=None, edge=None, beard_density=None
):
    """Evaluate a hairline and optional beard once for both the skin and geometry.

    S is strands.surface(o). Density is a 0–1 multiplier per source point.
    Lengths are in metres. The edge function gives signed metres inside
    the hairline. An optional field of measured beard coverage replaces
    the generic jaw mask and drives the length of each whisker.
    """
    p, _, _, attr = S
    crown = attr["scalp"].copy()
    # Bridge the short taper between the front of the ear and the temple.
    x, y, z = (p - L[36:48].mean(0)).T
    temple = (
        smooth(0.051, 0.067, abs(x)) * smooth(0.033, 0.059, y) * smooth(0.080, 0.059, y)
    )
    temple *= smooth(-0.024, 0.020, z) * smooth(0.067, 0.031, z)
    crown = np.maximum(crown, 0.58 * temple)
    if edge is not None:
        crown = smooth(-0.004, 0.005, edge(p, L))
    ear = (
        smooth(0.055, 0.061, y)
        * smooth(0.113, 0.100, y)
        * smooth(0.019, 0.010, z)
        * smooth(-0.063, -0.040, z)
    )
    behind = (
        smooth(0.076, 0.086, y) * smooth(0.137, 0.116, y) * smooth(-0.052, -0.019, z)
    )
    behind *= smooth(0.044, 0.060, abs(x)) * smooth(0.030, 0.018, z)
    if edge is None:
        crown = np.maximum(crown, behind)
    crown *= 1 - ear * smooth(0.047, 0.054, abs(x))
    face = np.zeros(len(p))
    if beard:
        if beard_density is None:
            face = attr["beard"].copy()
        else:
            face = np.array(beard_density, dtype=float, copy=True)
        face *= 1 - attr["lip"]
        face *= 1 - ear * smooth(0.053, 0.064, abs(x))
    # Lay the first centimetre of scalp curls against the forehead.
    outside = p[(crown < 0.08) & (p[:, 2] > L[8, 2])]
    border = KDTree(len(outside))
    for i, v in enumerate(outside):
        border.insert(v, i)
    border.balance()
    distance = np.zeros(len(p))
    distance[crown > 0] = [border.find(v)[2] for v in p[crown > 0]]
    scalp_length = 0.0024 + (0.0046 + 0.0076 * smooth(0.006, 0.079, z)) * smooth(
        0.010, 0.019, distance
    )
    chin = smooth(0.0, -0.030, p[:, 2] - L[48, 2])
    lengths = np.where(
        crown > face, scalp_length, 0.0021 + (0.0025 + 0.0034 * chin) * face
    )
    if length is not None:
        lengths = np.asarray(length)
    if density is not None:
        crown *= density
        face *= density
    if (
        not all(
            a.shape == (len(p),) and np.isfinite(a).all() and a.min() >= 0
            for a in (crown, face, lengths)
        )
        or max(crown.max(), face.max()) > 1.001
    ):
        raise ValueError("Invalid groom field on the neutral mesh")
    return crown, face, lengths


def build(
    skin_object,
    landmarks,
    folder,
    level,
    beard=False,
    *,
    close=False,
    growth=None,
    brow_width=1.0,
    inner_brow=1.0,
    batch=False,
    tufts=None,
    pigment=None,
    silver=False,
    curl_clearance=None,
):
    """Return one game mesh in rest space. The input carries scalp and beard masks."""
    rng = np.random.default_rng(231)
    if close and level != 0:
        raise ValueError("Close curls require the full face")
    S = surface(skin_object)
    crown, facial, lengths = (
        growth if growth is not None else groom(S, landmarks, beard)
    )
    if silver and not tufts:
        raise ValueError("Silver hair needs the shared coil atlas")
    images = atlas(folder, rng, pigment, tufts, resolve=beard, silver=silver)
    # Reduce coverage by layer while sharing one colour/normal pair.
    depths = (
        [0.07, 0.22, 0.39, 0.56, 0.71, 0.82, 0.92, 1.0],
        [0.09, 0.38, 0.66, 0.91],
        [0.16, 0.46],
        [0.22],
    )[level]
    if tufts:
        depths = tufts.DEPTHS[level]
    cutoffs = [
        max(0.055, float(np.quantile(images[2], 1 - cover)))
        for cover in (0.64, 0.32, 0.118)
    ] + [tufts.HOOK_CUTOFF if tufts else 0.214, 0.124]
    if batch:
        materials = [material(images, "Curls and fibres", min(cutoffs))]
        if silver:
            materials[0].use_backface_culling = True
    else:
        names = [
            "Coil base",
            "Coil middle",
            "Coil tips",
            "Loose fibres",
            "Brows and lashes",
        ]
        materials = [
            material(images, name, cutoff) for name, cutoff in zip(names, cutoffs)
        ]
    xyz, faces, uv, slots, paint = [], [], [], [], []
    lighting, visibility, roots = [], [], []
    count = 0

    def append(p, f, tex, material, normal, light, rgba=None, bind=None):
        nonlocal count
        xyz.append(p)
        roots.append(np.zeros_like(p) if bind is None else bind)
        lighting.append(normal)
        visibility.append(np.broadcast_to(light, len(p)))
        rgba = np.ones((len(p), 4)) if rgba is None else rgba
        if batch:
            # Each append owns disjoint vertices. The old alpha test
            # texture * density > cutoff is identical after scaling
            # both sides by the same positive ratio. Never clip density.
            rgba[:, 3] *= min(cutoffs) / cutoffs[material]
            material = 0
        paint.append(rgba)
        faces.extend((f + count).tolist())
        uv.append(tex.reshape(-1, 2))
        slots.extend(np.broadcast_to(material, len(f)))
        count += len(p)

    coat = None
    for chin, mask in enumerate([crown, facial] if beard else [crown]):
        budget = (
            (1680, 980)
            if close
            else ((760, 455), (520, 280), (352, 180), (140, 76))[level]
        )
        count_faces = tufts.SHELL[level] if tufts and not chin else budget[chin]
        cutoff = 0.075 if chin else 0.16 if tufts else 0.30
        lip_mask = None
        if chin:
            x, y, z = (S[0] - landmarks[36:48].mean(0)).T
            lip_mask = (abs(x) < 0.031) & (abs(z + 0.046) < 0.009) & (y < -0.006)
        p, n, f, near = patch(S, mask, count_faces, cutoff, lip_mask)
        w = mask[near]
        # Keep the smooth scalp or jaw normal through the entire coat.
        # Filter the normal across neighbouring faces, never the positions.
        avg = np.zeros_like(n)
        for triangle in f.T:
            np.add.at(avg, triangle, n[f].mean(1))
        n = norm(n + (0.40 if chin else 1.5) * norm(avg))
        x, y, z = (p - landmarks[36:48].mean(0)).T
        height = (
            lengths[near]
            * rng.uniform(0.71, 0.98, len(p))
            * (1 if chin else smooth(0.08, 0.82, w))
        )
        direction = norm(
            n
            + rng.normal(0, 0.077, n.shape)
            + ([0.10, 0.19, -0.04] if not chin else [0, -0.04, -0.39])
        )
        if silver and chin:
            # Long whiskers turn downwards together below the jaw.
            fall = smooth(-0.061, -0.088, z)
            direction = norm(direction + fall[:, None] * [0, 0, -0.89])
        # Use the most face-on plane for each triangle. Wrap whole faces to
        # the central tile so no triangle interpolates across a texture seam.
        axis = abs(n[f].mean(1)).argmax(1)
        axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
        pitch = 0.058 if silver else 0.069 if tufts else 0.076
        if chin:
            lip_pitch, cheek_pitch = (0.043, 0.056) if silver else (0.042, 0.065)
            pitch = np.where(lip_mask[near[f]].any(axis=1), lip_pitch, cheek_pitch)[
                :, None, None
            ]
        base = np.take_along_axis(p[f], axes[:, None, :], axis=2) / pitch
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
        if beard and not chin:
            density *= 0.32 + 0.68 * smooth(0.001, 0.010, distance)
        if chin:
            # The sparse zone is carried by individual small loops. Only
            # turn on full layers where the reference hides most of the skin.
            density = 0.93 * smooth(0.21, 0.83, w) ** 0.91
            if silver:
                # Keep individual whiskers visible against the cheek. Only
                # the longer hair under the chin forms a continuous mass.
                tuft = smooth(-0.056, -0.084, z) * smooth(0.051, 0.025, abs(x))
                density = smooth(0.14, 0.74, w) ** 0.83
                density *= 0.83 + 0.17 * tuft
        density *= 0.93 + 0.07 * np.cos(611 * x + 309 * y - 87 * z)
        if tufts and not chin:
            height, density = tufts.underlayer(
                lengths[near], w, distance, density, level
            )
            direction = n
        if chin:
            # Whiskers overhang the vermilion. Keep each root above
            # the border even as its tip sweeps down across the lip.
            lip = landmarks[48:55]
            above = p[:, 2] - np.interp(p[:, 0], lip[:, 0], lip[:, 2])
            fringe = smooth(0.028, 0.018, abs(x)) * smooth(0.009, 0.003, above)
            fringe *= smooth(-0.0008, 0.0004, above) * smooth(0.0, -0.008, y)
            density = np.maximum(density, 0.75 * fringe)
        # Carry sparse hooks right up to the cheek on the same atlas as
        # the crown. Only the longer hairs need two layers underneath.
        layers = (0.38, 0.76) if tufts and chin and level < 2 else depths
        if silver:
            if level == 0:
                layers = (0.18, 0.42, 0.67, 0.89) if chin else (0.13, 0.42, 0.76)
            crest, n = tufts.clump(p, n)
            if chin:
                height *= 1.09 + 0.17 * crest
                density *= (0.77 + 0.23 * tuft) * (1 - 0.70 * lip_mask[near])
            else:
                # For tall locks the tip normal can point over the next
                # root. Keep the supporting mesh close to the skull normal.
                height *= 0.95 + 0.27 * crest
                direction = norm(0.82 * direction + 0.18 * n)
                density *= 0.87 + 0.21 * crest
        for depth in layers:
            loft, coverage = height, density
            core = tufts and not chin and len(layers) > 1 and depth == layers[0]
            if core and silver:
                # Keep the lowest layer continuous under the crown even
                # when seen edge on across the far side of the forehead.
                coverage = 1.46 * smooth(0.16, 0.74, w)
            elif core:
                # The dense bed stops behind the hairline. Only hooks and
                # scattered cards carry the last 25 mm down to the temples.
                loft, coverage = tufts.core(x, y, z, height, density, distance)
            layer = p + direction * (0.00056 + depth * loft)[:, None]
            if chin:
                layer[:, 2] -= (0.0015 + depth * 0.0024) * fringe
                layer[:, 1] -= 0.0009 * fringe
            shift = np.array([np.sin(16 * depth), np.cos(17 * depth)]) * 0.021
            if silver:
                shift *= 11
            q = base + shift
            if core:
                q += [0.26, 0.37]
            q -= np.floor(q.mean(1))[:, None]
            coords = np.clip(q * 0.5 + [0.25, 0.125], [0.003, 0.003], [0.997, 0.747])
            shade = (0.28 + 0.56 * depth) * (0.93 + 0.07 * np.sin(x * 390))
            if chin and not silver:
                shade *= 1.08
            band = np.clip(np.floor(2.52 * depth + 0.14 * chin), 0, 2).astype(int)
            if silver:
                band = 0
                if chin:
                    coverage = coverage * (0.57 + 0.65 * smooth(0.003, 0.014, height))
                    shade = 0.35 + 0.24 * depth + 0.31 * tuft
                else:
                    shade = 0.37 + 0.28 * depth - 0.19 * smooth(0.04, 0.161, y)
                shade = np.clip(shade * (0.92 + 0.48 * crest), 0.16, 1)
            elif tufts:
                band = 0
                shade *= tufts.GROUND * (0.62 if core else 1)
            rgba = np.column_stack((shade, shade, shade, coverage))
            append(
                layer,
                f,
                coords,
                band,
                n,
                0.69 + 0.26 * depth if silver else 0.12 + 0.85 * depth**1.5,
                rgba,
                p if chin else None,
            )
        if tufts and level < 3:
            pairs = None
            if beard:
                pairs = ((1180, 850), (745, 430), (65, 25))[level][chin]
            tufts.cards(
                append,
                layer,
                n,
                f,
                w,
                distance,
                level,
                count=pairs,
                skin=p if chin else None,
                silver=silver,
                eye_centre=landmarks[36:48].mean(0),
            )
        if not chin and level < 2 and curl_clearance is not None:
            coat = BVHTree.FromPolygons(layer.tolist(), f.tolist(), all_triangles=True)
    if level < 2 and not tufts:

        def fibres(root, tip, axis, width, index, normals):
            if coat is not None and not chin:
                # Test the outer turn against the actual last shell after
                # sampling, so trimming the crown cannot reseed the beard.
                keep = []
                for point, normal in zip(tip, normals, strict=True):
                    near, _, _, gap = coat.find_nearest(point)
                    keep.append(gap <= curl_clearance or (point - near) @ normal <= 0)
                print("Removed loose curls", len(keep) - sum(keep), flush=True)
                root, tip, axis, width, index, normals = (
                    a[keep] for a in (root, tip, axis, width, index, normals)
                )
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
                3,
                np.repeat(normals, 4, axis=0),
                np.tile([0.23, 0.23, 0.94, 0.94], len(root)),
                np.tile(
                    [[0.37, 0.37, 0.37, 1]] * 2 + [[0.89, 0.89, 0.89, 1]] * 2,
                    (len(root), 1),
                ),
                bind=np.repeat(root, 4, axis=0) if chin else None,
            )

        for chin, mask in enumerate([crown, facial] if beard else [crown]):
            amount = ((6750, 5900) if close else ((710, 730), (190, 90))[level])[chin]
            weight = mask * (1 - mask + (0.72 if close else 0.10))
            if not chin:
                weight += mask * smooth(0.30, 0.82, S[1][:, 2]) * 0.23
                if beard:
                    # Wind curls right around the head, including the sides.
                    weight += mask * 0.24
            if chin:
                weight = 0.08 + 1.24 * smooth(0.11, 0.31, mask) * smooth(
                    0.79, 0.21, mask
                )
                weight += (
                    mask
                    * smooth(0.036, 0.019, abs(S[0][:, 0]))
                    * smooth(0, 0.005, S[0][:, 2] - landmarks[48, 2])
                    * 0.81
                )
            # Sample a root and its growth length with identical barycentrics.
            # Require all three vertices to belong to the patch so no curl
            # bridges the ear, the corner of the mouth or the bare forehead.
            t = S[2]
            t = t[mask[t].min(1) > (0.009 if chin else 0.20)]
            if not len(t):
                raise ValueError("No triangles inside the hairline")
            p, n, reach = scatter(
                rng,
                (S[0], S[1], t, S[3]),
                weight * mask,
                amount,
                field=lengths if chin else lengths * smooth(0.08, 0.86, mask),
            )
            h = rng.uniform(0.0031, 0.0047, amount) * (0.73 if chin else 1)
            if chin:
                h *= 1 - 0.32 * smooth(0.034, 0.022, abs(p[:, 0])) * smooth(
                    -0.002, 0.005, p[:, 2] - landmarks[48, 2]
                )
            rise = reach * rng.uniform(0.51, 0.90, amount) + 0.34 * h
            if beard and not chin:
                # The turns overlap the coat. Their outer arcs project only
                # a couple of millimetres past it even along the silhouette.
                edge = smooth(0.0004, 0.004, reach)
                h *= 0.48 + 0.98 * edge
                rise = reach + (0.0007 + 0.0018 * edge)
            elif not chin:
                rise = np.minimum(rise, reach + 0.0005)
            else:
                rise *= 0.85 + 0.15 * smooth(0.003, 0.006, reach)
            growth_axis = norm(
                n
                + [0, 0.13 if not chin else 0, -0.69 if chin else -0.1]
                + rng.normal(0, 0.25, p.shape)
            )
            axis = norm(np.cross(growth_axis, rng.normal(size=p.shape)))
            fibres(
                p - n * 0.00065,
                p + growth_axis * rise[:, None],
                axis,
                h * rng.uniform(0.93, 1.27, amount),
                rng.integers(8 * chin, 8 * chin + 8, amount),
                n,
            )
    if level < 2:
        for name, amount, cuts, width in [
            (
                "hair_brows",
                905 if close else (423 if silver else 380, 120)[level],
                4 if close else 2,
                (0.00032 if close else 0.00045) * brow_width,
            ),
            (
                "hair_lashes",
                180 if close else (72 if silver else 116, 46)[level],
                3 if close else 1,
                0.00032 if tufts and not silver else 0.00016,
            ),
        ]:
            if name not in bpy.data.objects:
                continue
            data = bpy.data.objects[name].data
            p = np.empty((len(data.points), 3), dtype="f")
            data.attributes["position"].data.foreach_get("vector", p.ravel())
            paths = p.reshape(-1, 9, 3)
            choose = rng.permutation(len(paths))[:amount]
            path = paths[choose][
                :, np.rint(np.linspace(0, 8, cuts + 1)).astype(int)
            ].astype(float)
            path[:, :, 1] -= 0.00042
            if silver and name == "hair_brows":
                # The long unruly guard hairs lift away from the temple.
                stray = rng.random(len(path)) < 0.14
                path[stray, 1:] += 0.61 * (path[stray, 1:] - path[stray, :1])
                path[stray, -1, 2] += rng.uniform(-0.002, 0.005, stray.sum())
                path[stray, -1, 1] -= 0.0023
            side = norm(np.cross(np.gradient(path, axis=1), [0, -1, 0]))
            if tufts and name == "hair_lashes":
                # The portrait fibres project edge-on in profile. Fan the
                # ribbons towards both temples and extend the upper lashes.
                upper = path[:, -1, 2] > path[:, 0, 2]
                path[upper, 1:, 1] += 0.53 * np.diff(path[upper, :, 1], axis=1)
                facing = np.zeros_like(path)
                facing[:, :, 0] = np.sign(path[:, :, 0]) * 0.78
                facing[:, :, 1] = -1
                side = norm(np.cross(np.gradient(path, axis=1), facing))
            width = (
                width
                * rng.uniform(0.72, 1.24, (len(path), 1))
                * np.linspace(1.0, 0.18, cuts + 1)
            )
            if name == "hair_brows":
                u = abs(path[:, :, 0])
                width *= brow_taper(u, inner_brow)
                width *= (smooth(0.057, 0.029, u) * 0.62 + 0.38) * (
                    0.56 + 0.44 * smooth(0.011, 0.023, u)
                )
                # An asymmetric break at the peak, smaller than a scar.
                notch = (
                    path[:, 0, 0] - 0.037 + (path[:, 0, 2] - landmarks[24, 2]) * 0.35
                )
                width *= (0.14 + 0.86 * smooth(0.00035, 0.0012, abs(notch)))[:, None]
                path[:, :, 2] += 0.0011 * np.exp(-(((u - 0.036) / 0.009) ** 2))
            offset = side * width[:, :, None] * 0.5
            ribbon = np.stack([path - offset, path + offset], axis=2).reshape(-1, 3)
            base = (
                np.arange(len(path) * (cuts + 1)).reshape(-1, cuts + 1)[:, :-1].ravel()
                * 2
            )
            quads = base[:, None] + [0, 1, 3, 2]
            tex = np.tile(
                [[0.95, 0.95], [0.98, 0.95], [0.98, 0.98], [0.95, 0.98]],
                (len(quads), 1),
            )
            normals = norm((ribbon - landmarks[27]) * [10, 0, 2] + [0, -1, 0])
            if (tufts or silver) and name == "hair_brows":
                tex[:, 0] -= 0.16
            paint_brow = None
            if silver and name == "hair_brows":
                pigment_scale = rng.uniform(0.35, 1.0, len(path))
                paint_brow = np.ones((len(ribbon), 4))
                paint_brow[:, :3] = np.repeat(pigment_scale, 2 * (cuts + 1))[:, None]
            append(
                ribbon,
                quads,
                tex,
                4,
                normals,
                0.62,
                rgba=paint_brow,
                bind=np.repeat(path[:, 0], 2 * (cuts + 1), axis=0),
            )
    if sum(len(f) - 2 for f in faces) > (60000 if close else 15000):
        raise ValueError("Groom exceeds its triangle budget")
    o = mesh("Coils", np.vstack(xyz), faces, None, 0)
    o.data.attributes.new("HairRoot", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", np.vstack(roots).astype("f").ravel()
    )
    o.data.uv_layers.new().data.foreach_set("uv", np.vstack(uv).astype("f").ravel())
    colour = o.data.color_attributes.new(
        name="Growth", type="FLOAT_COLOR", domain="POINT"
    )
    colour.data.foreach_set("color", np.vstack(paint).astype("f").ravel())
    for m in materials:
        o.data.materials.append(m)
    o.data.polygons.foreach_set("material_index", np.array(slots, dtype=np.int32))
    o.data.update()
    direction = np.vstack(lighting).astype("f")
    o.data.attributes.new("FibreNormal", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", direction.ravel()
    )
    o.data.normals_split_custom_set_from_vertices(direction.tolist())
    occlusion.visibility(o.data, np.concatenate(visibility))
    print(
        "Coil triangles",
        sum(len(f) - 2 for f in faces),
        "layer count",
        len(depths),
        flush=True,
    )
    return o
