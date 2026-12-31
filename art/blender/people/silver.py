"""Grey hair for an elder: solid clumps of curl on a low bed, and loose hairs.

The picture on every surface is rendered here from coiled strands, seen
from above for the body and from the side for the tufts. The clumps carry
the mass and hold their shape at any distance. Tufts carry the soft edge
beyond them, and single hairs dissolve the outline.

A card has two faces, a fraction of a millimetre apart. A game engine
turns the normal around on the back of a two-sided face, which puts out
the light on every other curl.
"""

import hashlib
import inspect

import bpy
import clumps
import coils
import numpy as np
import OpenImageIO as oiio
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import curves, norm, ringlets, surface

SIZE = 1024
CUTOFF = 0.124
# The alpha at which a rendered fibre ends, half way across its edge.
EDGE = 0.40
# Pixels from the lower left corner. The body repeats every 448 pixels,
# with a gutter wide enough for a triangle that crosses the seam.
BODY, REPEAT, GUTTER, PERIOD = 576, 448, 64, 0.052
CROWN_TUFTS = [(192 * (i % 5), 576 + 192 * (i // 5)) for i in range(10)]
BEARD_TUFTS = [(576 + 192 * (i % 2), 192 * (i // 2)) for i in range(6)]
SINGLES = [(960, 64 * i) for i in range(15)]
LOOPS = [(64 * i, 960) for i in range(12)]
TUFT, SINGLE = 192, 64
# Cards float this far above the body, whose stray ends are cut away.
LIFT = 0.25
BROW, LASH = (0.80, 0.965), (0.965, 0.965)
WHITE = np.array([0.70, 0.578, 0.460])
GREY = np.array([0.23, 0.172, 0.126])
DARK = np.array([0.060, 0.042, 0.031])
# The picture is stored this much too bright, so that a tint can lift the chin
# above the rest. A tint of 1 gives the pigments as they are written above.
HEADROOM = 0.8
# How much of each channel a card that faces the sky gives up.
WARMTH = np.array([0.0, 0.07, 0.20])
# Loose curls stand this far beyond the solid clumps, out to the outline.
HALO = 0.007
# Triangles in the whole groom. Solid clumps cost about 9,000 more than a
# coat made only of cards.
LIMIT = 24000


def pigments(rng, count, dark, grey):
    """Every hair is white, grey or still dark. None is halfway to blue."""
    kind = rng.random(count)
    colour = np.where((kind < dark + grey)[:, None], GREY, WHITE)
    colour = np.where((kind < dark)[:, None], DARK, colour)
    return colour * rng.uniform(0.84, 1.10, (count, 1))


def coil_paths(rng, count, reach, radius, pitch, spread, steps=40, *, tip=0.0):
    """Springs that start at the origin and grow along +Y, leaning at random.

    A tip towards the viewer opens each turn into a loop. Square on, a
    spring is only a zigzag.
    """
    up = np.tile([0.0, 1.0, 0.0], (count, 1))
    up[:, 2] = tip * rng.choice([-1, 1], count) * rng.uniform(0.6, 1.3, count)
    return ringlets(
        rng,
        np.zeros((count, 3)),
        up,
        up + rng.normal(0, spread, (count, 3)) * [1, 0.35, 1],
        reach,
        radius,
        pitch,
        1,
        steps,
    ).astype(float)


def locks():
    """Centres of the tufts in one repeat, unevenly spaced about 5 mm apart."""
    rng = np.random.default_rng(88)
    kept = []
    for point in rng.uniform(0, 1, (3000, 2)):
        gap = [abs(point - q) for q in kept]
        if all(np.hypot(*np.minimum(d, 1 - d)) > 0.088 for d in gap):
            kept.append(point)
    return np.array(kept)


def nearest_lock(points):
    """The offset to the closest tuft on a sheet that repeats every unit."""
    d = locks() - points[..., None, :]
    d -= np.round(d)
    i = np.linalg.norm(d, axis=-1).argmin(axis=-1)
    return np.take_along_axis(d, i[..., None, None], axis=-2)[..., 0, :]


def body_strands(rng):
    """Four beds of springs over one repeat, the lowest almost lost in shade."""
    out = []
    for bed in range(4):
        count = (260, 250, 230, 200)[bed]
        path = coil_paths(
            rng,
            count,
            np.full(count, 0.0085),
            rng.uniform(0.0012, 0.0021),
            0.0044,
            0.85,
        )
        # Growth is towards the viewer here, leaning far enough over that a
        # spring reads as an open curl and not as a ring.
        path = path[:, :, [0, 2, 1]]
        lean, way = rng.uniform(0.5, 1.25, count), rng.uniform(0, 2 * np.pi, count)
        across, rise = path[:, :, 0].copy(), path[:, :, 2].copy()
        c, s = np.cos(lean)[:, None], np.sin(lean)[:, None]
        path[:, :, 0], path[:, :, 2] = c * across + s * rise, c * rise - s * across
        across, along = path[:, :, 0].copy(), path[:, :, 1].copy()
        c, s = np.cos(way)[:, None], np.sin(way)[:, None]
        path[:, :, 0], path[:, :, 1] = c * across - s * along, s * across + c * along
        path[:, :, 2] = path[:, :, 2] * 0.42 + 0.0024 * bed
        path[:, :, :2] -= path[:, :, :2].mean(axis=1, keepdims=True)
        path[:, :, :2] += rng.uniform(0, PERIOD, (count, 1, 2))
        # Pull the springs together into locks, with a valley between them.
        pull = PERIOD * nearest_lock(path[:, :1, :2] / PERIOD)
        path[:, :, :2] += pull * (0.46 + 0.12 * bed)
        lift = np.exp(-((np.linalg.norm(pull, axis=2) / 0.0024) ** 2))
        path[:, :, 2] += 0.0022 * lift * bed / 3
        colour = pigments(
            rng, count, (0.22, 0.14, 0.06, 0.02)[bed], (0.70, 0.62, 0.30, 0.12)[bed]
        )
        out.append((path, colour))
    path = np.concatenate([p for p, _ in out])
    colour = np.concatenate([c for _, c in out])
    # Repeat into the gutter on every side.
    tiles = [path + [i * PERIOD, j * PERIOD, 0] for i in (-1, 0, 1) for j in (-1, 0, 1)]
    path, colour = np.concatenate(tiles), np.tile(colour, (9, 1))
    margin = PERIOD * GUTTER / REPEAT
    middle = path[:, :, :2].mean(axis=1)
    keep = np.all((middle > -margin - 0.003) & (middle < PERIOD + margin + 0.003), 1)
    return path[keep], colour[keep]


def tuft_strands(rng, beard):
    """A sheaf seen from the side, crowded at the root and open at the tips."""
    count = 6
    reach = rng.uniform(0.50, 0.95, count)
    radius = rng.uniform(0.070, 0.125)
    path = coil_paths(rng, count, reach, radius, 0.36, 0.42, 72, tip=0.6)
    # Coils near the middle reach the top. The shoulders fall away.
    path[:, :, 1] *= 1.22
    root = np.linspace(-0.34, 0.34, count) + rng.normal(0, 0.05, count)
    height = np.sqrt(np.clip(1 - (root / 0.47) ** 2, 0.2, 1))
    path[:, :, 1] *= height[:, None]
    path[:, :, 0] += root[:, None] + 0.40 * root[:, None] * path[:, :, 1]
    path[:, :, 0] = 0.46 * np.tanh(path[:, :, 0] / 0.46)
    path[:, :, 0] += 0.5
    path[:, :, 1] = 0.02 + 0.94 * np.tanh(path[:, :, 1] ** 2) ** 0.5
    path[:, :, 2] *= 0.7
    colour = pigments(rng, count, *((0.02, 0.12) if beard else (0.04, 0.32)))
    return path, colour


def single_strands(rng, index):
    """One or two curved hairs, each loose enough to see through."""
    count = 1 + index % 2
    path = coil_paths(rng, count, rng.uniform(0.74, 0.92, count), 0.13, 0.62, 0.10, 48)
    path[:, :, 0] += 0.5 - path[:, :, 0].mean() + rng.uniform(-0.12, 0.12, (count, 1))
    path[:, :, 0] = np.clip(path[:, :, 0], 0.08, 0.92)
    path[:, :, 1] = np.clip(0.02 + path[:, :, 1], 0.0, 0.95)
    return path, pigments(rng, count, 0.10, 0.22)


def loop_strands(rng, index):
    """One open curl that lies flat on the skin, seen from above."""
    count = 1 + (index % 3 == 2)
    turns = rng.uniform(0.45, 1.25, count)[:, None]
    t = np.linspace(0, 1, 48)
    angle = rng.uniform(0, 2 * np.pi, count)[:, None] + 2 * np.pi * turns * t
    size = rng.uniform(0.20, 0.36, count)[:, None] * (1 - 0.45 * t)
    drift = rng.normal(0, 0.30, (count, 2))
    path = np.empty((count, 48, 3))
    path[:, :, 0] = size * np.cos(angle) + drift[:, :1] * t
    path[:, :, 1] = size * np.sin(angle) * rng.uniform(0.7, 1.0) + drift[:, 1:] * t
    path[:, :, 2] = 0.1 * t
    middle = (path[:, :, :2].max(1) + path[:, :, :2].min(1)) / 2
    path[:, :, :2] += 0.5 - middle[:, None] + rng.uniform(-0.08, 0.08, (count, 1, 2))
    path[:, :, :2] = path[:, :, :2].clip(0.07, 0.93)
    return path, pigments(rng, count, 0.0, 0.20)


def hair_paint():
    """Matte fibre whose colour is a property of the strand."""
    m = bpy.data.materials.new("Painted strand")
    m.use_nodes = True
    t = m.node_tree
    b = t.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 1.0
    b.inputs["Specular IOR Level"].default_value = 0.0
    a = t.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "strand_colour"
    t.links.new(a.outputs["Color"], b.inputs["Base Color"])
    return m


def photograph(folder, samples=64):
    """Render the whole sheet of strands once, straight down, in even light."""
    # Only a change to the strands themselves needs another exposure.
    recipe = (
        pigments,
        coil_paths,
        locks,
        nearest_lock,
        body_strands,
        tuft_strands,
        single_strands,
        loop_strands,
        render,
    )
    source = "".join(inspect.getsource(f) for f in recipe)
    source += f"{samples} {WHITE} {GREY} {DARK}"
    sheet = folder / f"strands_{hashlib.sha256(source.encode()).hexdigest()[:10]}.exr"
    if not sheet.exists():
        render(sheet, samples)
    passes = {}
    file = oiio.ImageInput.open(str(sheet))
    if file is None:
        raise ValueError(oiio.geterror())
    while file.seek_subimage(len(passes), 0):
        # One part per pass. Rows run from the top, unlike Blender's.
        names = file.spec().channelnames
        part = file.read_image(len(passes), 0, 0, len(names), oiio.FLOAT)
        passes[names[0].split(".")[-2]] = part[::-1]
    file.close()
    height = 1 - passes["Depth"][:, :, 0].clip(0, 1)
    return passes["Combined"], passes["Normal"], height


def render(sheet, samples):
    rng = np.random.default_rng(745)
    main = bpy.context.window.scene
    sc = bpy.data.scenes.new("Strand sheet")
    bpy.context.window.scene = sc
    paint = hair_paint()
    groups = []

    def lay(name, path, colour, width):
        o = curves(sc, name, path, width, paint, 0.55)
        data = o.data.attributes.new("strand_colour", "FLOAT_COLOR", "CURVE").data
        data.foreach_set(
            "color", np.column_stack((colour, np.ones(len(colour)))).ravel()
        )
        groups.append(o)

    # One Blender unit is the sheet. Lift every subject clear of the bed.
    k = REPEAT / SIZE / PERIOD
    path, colour = body_strands(rng)
    lay("Body", path * k + [GUTTER / SIZE, GUTTER / SIZE, 0], colour, 0.00028 * k)
    for corner in CROWN_TUFTS + BEARD_TUFTS:
        path, colour = tuft_strands(rng, corner in BEARD_TUFTS)
        size = TUFT / SIZE
        lay("Tuft", path * size + [*np.divide(corner, SIZE), LIFT], colour, 0.0032)
    for i, corner in enumerate(SINGLES):
        path, colour = single_strands(rng, i)
        size = SINGLE / SIZE
        lay("Loose", path * size + [*np.divide(corner, SIZE), LIFT], colour, 0.0018)
    for i, corner in enumerate(LOOPS):
        path, colour = loop_strands(rng, i)
        size = SINGLE / SIZE
        lay("Loop", path * size + [*np.divide(corner, SIZE), LIFT], colour, 0.0010)
    # Pale down between the roots closes the body, as it does on a scalp.
    span = BODY / SIZE
    bed = bpy.data.meshes.new("Down")
    bed.from_pydata(
        [(0, 0, 0), (span, 0, 0), (span, span, 0), (0, span, 0)], [], [(0, 1, 2, 3)]
    )
    ground = bpy.data.materials.new("Down")
    ground.use_nodes = True
    shader = ground.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*(0.55 * GREY + 0.10 * WHITE), 1)
    shader.inputs["Roughness"].default_value = 1.0
    bed.materials.append(ground)
    o = bpy.data.objects.new("Down", bed)
    sc.collection.objects.link(o)
    groups.append(o)
    cam = bpy.data.cameras.new("Sheet")
    cam.type, cam.ortho_scale = "ORTHO", 1.0
    co = bpy.data.objects.new("Sheet", cam)
    co.location = 0.5, 0.5, 1
    sc.collection.objects.link(co)
    groups.append(co)
    sc.camera = co
    sc.world = bpy.data.worlds.new("Even light")
    sc.world.use_nodes = True
    sc.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    r = sc.render
    r.engine = "CYCLES"
    r.resolution_x = r.resolution_y = SIZE
    r.film_transparent = True
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = False
    sc.cycles.pixel_filter_type = "BOX"
    sc.cycles_curves.shape = "RIBBONS"
    layer = sc.view_layers[0]
    layer.use_pass_normal = layer.use_pass_z = True
    r.image_settings.media_type = "MULTI_LAYER_IMAGE"
    r.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    r.image_settings.color_depth = "32"
    r.filepath = str(sheet)
    bpy.ops.render.render(write_still=True, scene=sc.name)
    bpy.context.window.scene = main
    for o in groups:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(sc)


def soften(image, radius):
    """A box blur, run twice on each axis, that wraps at the borders."""
    for axis in (0, 1, 0, 1):
        image = sum(np.roll(image, i, axis) for i in range(-radius, radius + 1))
        image = image / (2 * radius + 1)
    return image


def spread(rgb, covered, steps=24):
    """Carry each fibre's colour out over the empty texels around it."""
    rgb, covered = rgb.copy(), covered.copy()
    for _ in range(steps):
        for axis, shift in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(covered, shift, axis) & ~covered
            rgb[near] = np.roll(rgb, shift, axis)[near]
            covered |= near
    return rgb


def atlas(folder):
    """Colour with alpha, a tangent normal map and the body's alpha quantiles."""
    rgba, normal, height = photograph(folder)
    alpha = rgba[:, :, 3].astype(float)
    cards = np.ones_like(alpha, bool)
    cards[:BODY, :BODY] = False
    alpha[cards & (height < LIFT * 0.7)] = 0
    rgb = rgba[:, :, :3] / np.maximum(alpha, 1e-4)[:, :, None]
    rgb = spread(rgb, alpha > 0.5)
    normal = spread(normal, alpha > 0.5)
    # Light passes from one pale hair to the next many more times than this
    # render follows it. Lift the hollows, and leave the brightest turns.
    light = rgb.max(axis=2, keepdims=True).clip(1e-4)
    rgb = rgb * WHITE[0] * np.tanh(1.45 * light / WHITE[0]) / light
    # A cluster of dark hairs repeats across the head as a spot, and a gap
    # between two curls is a hole in it. Level the body at both sizes. What
    # is left is the contrast from one fibre to the next.
    middle = slice(GUTTER, GUTTER + REPEAT)
    for reach, power in ((34, 0.6),):
        tone = rgb[middle, middle].mean(axis=2)
        level = (tone.mean() / soften(tone, reach)) ** power
        rgb[:BODY, :BODY] *= np.pad(level, GUTTER, mode="wrap")[:, :, None]
    # The uppermost springs outlast the rest as a layer thins.
    body = height[:BODY, :BODY]
    low, high = np.quantile(body, (0.03, 0.985))
    fibre = np.clip((body - low) / (high - low), 0, 1)
    # Whole tufts survive to the very edge. Seen from across a room, single
    # fibres blur away, and only the tufts can still break up the line.
    y, x = (np.mgrid[:BODY, :BODY] + 0.5 - GUTTER) / REPEAT
    crest = smooth(
        0.060, 0.012, np.linalg.norm(nearest_lock(np.dstack((x, y))), axis=2)
    )
    alpha[:BODY, :BODY] = 0.16 + 0.84 * (0.70 * fibre + 0.30 * crest)
    # Roots stand in the shade of their neighbours, which this sheet lacks.
    for corners, size, floor in (
        (CROWN_TUFTS, TUFT, 0.46),
        (BEARD_TUFTS, TUFT, 0.62),
        (SINGLES, SINGLE, 0.72),
        (LOOPS, SINGLE, 0.92),
    ):
        rise = (np.arange(size) + 0.5) / size
        shade = floor + (1 - floor) * smooth(0.0, 0.62, rise)
        for x, y in corners:
            rgb[y : y + size, x : x + size] *= shade[:, None, None]
            alpha[y : y + 2, x : x + size] = 0
            alpha[y + size - 2 : y + size, x : x + size] = 0
            alpha[y : y + size, x : x + 2] = 0
            alpha[y : y + size, x + size - 2 : x + size] = 0
    rgb[960:, 768:896], alpha[960:, 768:896] = WHITE * 0.96, 1
    rgb[960:, 960:], alpha[960:, 960:] = (0.085, 0.072, 0.064), 1
    rgb = rgb / HEADROOM
    image = bpy.data.images.new("Fibre density", SIZE, SIZE, alpha=True)
    # Store an sRGB file from linear light.
    srgb = np.where(
        rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb.clip(1e-6) ** (1 / 2.4) - 0.055
    )
    pixels = np.dstack((srgb.clip(0, 1), alpha.clip(0, 1)))
    image.pixels.foreach_set(pixels.astype("f").ravel())
    image.alpha_mode = "CHANNEL_PACKED"
    image.filepath_raw = str(folder / "Fibre density.png")
    image.file_format = "PNG"
    image.save()
    ranks = np.quantile(alpha[middle, middle], np.linspace(0, 1, 101))
    image["alphaTiles"] = {
        "body": [0.0, float(SIZE - BODY), float(BODY), float(ranks[55])],
        **{
            f"card{i}": [float(x), float(SIZE - y - size), float(size), EDGE]
            for i, (x, y, size) in enumerate(
                [(*c, TUFT) for c in CROWN_TUFTS + BEARD_TUFTS]
                + [(*c, SINGLE) for c in SINGLES + LOOPS]
            )
        },
    }
    image["alphaRidge"] = 1.6
    normal[:, :, 2] = np.maximum(normal[:, :, 2], 0.25)
    n = norm(normal * [0.8, 0.8, 1])
    n[960:] = [0, 0, 1]
    relief = coils.texture(
        "Fibre normal", np.dstack((0.5 + 0.5 * n, np.ones((SIZE, SIZE)))), folder, True
    )
    return image, relief, ranks


class Groom:
    """Collects cards, then hands them to the shared game mesh."""

    def __init__(self):
        self.parts, self.count = [], 0

    def add(self, points, faces, uv, normals, tint, cover, sky, bind=None):
        n = len(points)
        # The sky lights the top of the head, and pale hair takes on its blue.
        # An eye corrects for that. This renderer does not, so the hair does.
        warm = 1 - np.clip(normals[:, 2:], 0, 1) * WARMTH
        tint = np.asarray(tint, float).reshape(-1, 1) * HEADROOM
        tint = np.broadcast_to(tint, (n, 1)) * warm
        rgba = np.column_stack((tint, np.broadcast_to(cover, n)))
        roots = np.zeros_like(points) if bind is None else bind
        self.parts.append(
            (points, faces + self.count, uv, normals, rgba.clip(0, 1), sky, roots)
        )
        self.count += n

    def cards(
        self,
        base,
        up,
        side,
        tiles,
        size,
        normal,
        tint,
        sky,
        bind=None,
        sides=(1, -1),
        cover=CUTOFF / EDGE,
    ):
        """Stand one picture on each root, with a separate face for each side.

        A card that lies on the scalp shows only the side with the plus sign.
        """
        across = norm(np.cross(up, side))
        n = len(base)
        # Start below the skin, so that no root ends in the air.
        corner = np.stack(
            [base - side, base + side, base + up + side, base + up - side], 1
        )
        inset = 1.5
        tex = (
            np.asarray(tiles, float)[:, None]
            + inset
            + (size - 2 * inset) * np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
        ) / SIZE
        for sign in sides:
            order = [0, 1, 2, 3] if sign > 0 else [1, 0, 3, 2]
            points = corner - sign * across[:, None] * 0.00012
            self.add(
                points[:, order].reshape(-1, 3),
                np.arange(n * 4).reshape(-1, 4),
                tex[:, order],
                np.repeat(normal, 4, axis=0),
                np.repeat(tint, 4),
                cover,
                np.repeat(np.broadcast_to(sky, n), 4),
                None if bind is None else np.repeat(bind, 4, axis=0),
            )


def coverage(ranks, share):
    """Vertex alpha at which this share of the body passes the alpha test."""
    needed = np.interp(1 - np.clip(share, 0, 1), np.linspace(0, 1, 101), ranks)
    return np.where(share > 0.004, np.clip(CUTOFF / needed, 0, 1), 0.0)


def layer(groom, p, f, n, share, ranks, tint, sky, seed, bind=None):
    """Drape the body over one height of the simplified scalp or jaw."""
    # Take the plane of the raised face. Where the coat climbs from the
    # hairline, the skull below would stretch each coil into a streak.
    face = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    axis = abs(face).argmax(axis=1)
    axes = np.array([[1, 2], [0, 2], [0, 1]])[axis]
    q = np.take_along_axis(p[f], axes[:, None, :], axis=2) / PERIOD
    q = q + np.array([0.37, 0.61]) * seed
    q -= np.floor(q.mean(axis=1))[:, None]
    edge = GUTTER / REPEAT - 0.004
    uv = (GUTTER + REPEAT * q.clip(-edge, 1 + edge)) / SIZE
    # Each triangle owns its corners. Its picture has a different origin
    # from its neighbour's.
    ids = f.ravel()
    groom.add(
        p[ids],
        np.arange(len(ids)).reshape(-1, 3),
        uv,
        n[ids],
        tint[ids],
        coverage(ranks, share)[ids],
        np.broadcast_to(sky, len(p))[ids],
        None if bind is None else bind[ids],
    )


def clump(groom, rng, seat, axis, facing, radius, height, tone, foot, bind=None):
    """Solid clumps of curl, each with its own piece of the body's picture.

    The foot is how much of its colour a clump keeps where it meets the next.
    """
    points, normals, faces, down, flat = clumps.domes(
        rng, seat, axis, radius, height, 6
    )
    count, each = down.shape
    # The head is one cushion in the light, and each clump only a swell on it.
    normals = norm(0.40 * normals + 0.60 * facing[:, None])
    # Each takes a piece that lies wholly inside the body's picture.
    flat = flat / PERIOD
    edge = abs(flat).max(axis=(1, 2), keepdims=True) - GUTTER / REPEAT + 0.01
    middle = edge + (1 - 2 * edge) * rng.random((count, 1, 2))
    uv = (GUTTER + REPEAT * (middle + flat)) / SIZE
    faces = (faces + each * np.arange(count)[:, None, None]).reshape(-1, 3)
    # Pale on top. The foot stands in the shade of its neighbours.
    lit = np.interp(down, [0, 0.5, 1], [1.0, 0.96, foot])
    groom.add(
        points.reshape(-1, 3),
        faces,
        uv.reshape(-1, 2)[faces],
        normals.reshape(-1, 3),
        (tone[:, None] * lit).ravel(),
        1.0,
        np.interp(down, [0, 0.5, 1], [1.0, 0.95, 0.85]).ravel(),
        None if bind is None else np.repeat(bind, each, axis=0),
    )


def spaced(rng, S, weight, gap, count):
    """Roots no nearer than their own gap, densest hair first."""
    p, n, t, _ = S
    tri = p[t]
    area = np.linalg.norm(
        np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1
    )
    chance = area * weight[t].mean(axis=1) * (weight[t].min(axis=1) > 0.02)
    pick = rng.choice(len(t), count * 14, p=chance / chance.sum())
    b = rng.dirichlet((1, 1, 1), len(pick))
    root = np.einsum("ij,ijk->ik", b, tri[pick])
    room = np.einsum("ij,ij->i", b, gap[t[pick]])
    kept, grid = [], {}
    cell = float(gap.max())
    for i, point in enumerate(root):
        key = tuple(np.floor(point / cell).astype(int))
        close = (
            j
            for a in (-1, 0, 1)
            for c in (-1, 0, 1)
            for d in (-1, 0, 1)
            for j in grid.get((key[0] + a, key[1] + c, key[2] + d), ())
        )
        if all(np.linalg.norm(root[j] - point) >= room[i] for j in close):
            grid.setdefault(key, []).append(i)
            kept.append(i)
            if len(kept) == count:
                break
    kept = np.array(kept)
    mix = lambda field: np.einsum("ij,ij...->i...", b[kept], field[t[pick[kept]]])
    return root[kept], norm(mix(n)), mix


def rim(p, mask, floor):
    """How far each point lies inside the edge of the hair, in metres."""
    outside = p[(mask < 0.08) & (p[:, 2] > floor)]
    tree = KDTree(len(outside))
    for i, v in enumerate(outside):
        tree.insert(v, i)
    tree.balance()
    d = np.zeros(len(p))
    inside = np.flatnonzero(mask > 0.02)
    d[inside] = [tree.find(p[i])[2] for i in inside]
    return d


def smooth_normals(n, f):
    total = np.zeros_like(n)
    for corner in f.T:
        np.add.at(total, corner, n[f].mean(axis=1))
    return norm(n + 1.5 * norm(total))


def mane(groom, S, mask, length, eye, ranks, rng):
    """A round cushion over the scalp that breaks up into single curls.

    The mask is the density of the hair. It climbs slowly from the edge, so
    the first centimetre or more is separate curls on bare skin.
    """
    depth = rim(S[0], mask, eye[2] - 0.12)
    full = smooth(0.16, 0.95, mask)
    # Hair rises within a centimetre of its edge, so the outline is a
    # cushion and not the shape of the skull under it.
    loft = length * (0.14 + 0.86 * smooth(0.002, 0.036, depth))
    p, n, f, near = coils.patch(S, mask, 1040, 0.10)
    n = smooth_normals(n, f)

    def shade(q):
        """Pale round the face, darker behind, almost brown at the nape."""
        _, y, z = (q - eye).T
        back = smooth(0.030, 0.125, y)
        nape = back * smooth(0.012, -0.052, z)
        return (1 - 0.26 * back) * (1 - 0.42 * nape)

    wave = np.sin(p @ [211, 97, -160]) * np.sin(p @ [-83, 231, 119])
    # The body lies on the skin where the hair is thin, and only climbs once
    # it is thick enough to hide the way in underneath.
    d = depth[near] + 0.0032 * wave
    grown = smooth(0.05, 0.96, mask[near] * (1 + 0.16 * wave))
    lump = rng.normal(0, 0.12, len(p)).clip(-0.2, 0.2)
    rise = (
        length[near]
        * smooth(0.56, 0.86, grown)
        * smooth(0.004, 0.040, d)
        * (1 + 0.10 * wave + lump)
    )
    # The bed is the shade between the clumps. Where the hair is too short to
    # clump, the bed is the hair, and keeps its own colour.
    dense = smooth(0.50, 0.80, mask) * smooth(0.0045, 0.0085, loft)
    stands = dense[near]
    low = 0.42 * rise + 0.25 * (rise - 0.016).clip(0)
    low = np.maximum(low, (loft[near] - HALO - 0.0030) * stands)
    bed = p + n * (0.0004 + low)[:, None]
    tint = (0.86 - 0.16 * stands) * shade(p) * (0.93 + 0.13 * wave)
    share = np.minimum(1.75 * grown**1.8, 1)
    layer(groom, bed, f, n, share, ranks, tint, 0.80, 0)
    # Clumps of curl are the body. Each is solid, so it holds at any distance.
    grain = np.sin(S[0] @ [131, -77, 59]) * np.sin(S[0] @ [-49, 113, 97])
    room = 0.0086 + 0.0018 * grain
    seat, facing, mix = spaced(rng, S, dense, room, 700)
    m = len(seat)
    radius = (0.84 * mix(room) * rng.uniform(0.72, 1.16, m)).clip(0.0042, 0.0075)
    radius *= 0.6 + 0.4 * mix(dense)
    top = (mix(loft) - HALO * rng.uniform(0.7, 1.2, m)).clip(0.0025)
    height = np.minimum(0.62 * radius, top - 0.0005)
    clump(
        groom,
        rng,
        seat + facing * (top - height)[:, None],
        norm(facing + rng.normal(0, 0.22, (m, 3))),
        facing,
        radius,
        height,
        shade(seat) * rng.uniform(0.76, 1.22, m),
        0.74,
    )
    print("Clumps on the scalp", m, flush=True)
    # Past the brow of the head you look under the hem. Give it a lining
    # without holes, or the sky shows between the curls. Start it where the
    # coat is full, because it throws a solid shadow. Light comes through hair,
    # so the lining faces the sky and neither side of the head.
    solid = smooth(0.62, 0.80, grown)
    ahead = p[f][:, :, 1].min(axis=1) < eye[1] + 0.130
    hem = f[ahead & (d[f].min(axis=1) < 0.050)][:, ::-1]
    open_sky = np.broadcast_to(norm([0, -0.60, 0.80]), n.shape)
    layer(groom, bed, hem, open_sky, solid, ranks, 1.15 * tint, 0.95, 0)
    # Sprays stand at the outline, and lean over where the head faces you.
    root, normal, mix = spaced(
        rng,
        S,
        mask * smooth(0.10, 0.70, mask),
        0.0026 + 0.0020 * smooth(0.0, 0.02, depth),
        1500,
    )
    lean = rng.random(len(root)) < 0.35
    for flat in (True, False):
        pick = lean == flat
        q, m = root[pick], int(pick.sum())
        rise, deep, facing = (mix(v)[pick] for v in (loft, depth, S[1]))
        facing = norm(facing)
        up = rng.normal(0, 1, (m, 3))
        up = norm(up - np.einsum("ij,ij->i", up, facing)[:, None] * facing)
        up = norm(
            facing + up * rng.uniform(*((1.0, 2.2) if flat else (0.0, 0.7)), (m, 1))
        )
        # Each one ends at the outline, and is long enough to show its curls
        # however short the hair. At the hairline it starts on the skin.
        # Farther in, the bed hides its root.
        reach = np.clip(0.80 * rise, 0.0065, 0.0135) * rng.uniform(0.85, 1.15, m)
        climb = np.einsum("ij,ij->i", up, facing)
        base = rise * rng.uniform(0.86, 1.08, m) - reach * climb
        base = base.clip(0) * smooth(0.004, 0.030, deep)
        wide = np.clip(reach * rng.uniform(0.86, 1.10, m), 0.0062, 0.0135)
        # A leaning spray lies on the bed, and shows its face to the viewer.
        side = np.cross(up, facing if flat else rng.normal(size=(m, 3)))
        groom.cards(
            q + facing * (base - 0.0003)[:, None],
            up * reach[:, None],
            norm(side) * (0.5 * wide)[:, None],
            np.array(CROWN_TUFTS)[rng.integers(0, len(CROWN_TUFTS), m)],
            TUFT,
            norm(facing + 0.14 * up),
            shade(q) * rng.uniform(1.05, 1.25, m),
            0.95,
            sides=(1,) if flat else (1, -1),
            cover=0.5,
        )
    # Loose curls all along the edge thin out to nothing. Those that lie on
    # the skin read from in front. The rest stand, and read where you look
    # along the skin, which is where a flat curl has no size at all.
    band = smooth(0.0, 0.10, mask) * smooth(1.0, 0.55, mask)
    root, normal, mix = spaced(
        rng, S, band, 0.0027 + 0.0022 * smooth(0.30, 0.03, mask), 800
    )
    stand = rng.random(len(root)) < 0.36
    for flat in (True, False):
        pick = stand != flat
        q, facing, m = root[pick], normal[pick], int(pick.sum())
        up = rng.normal(0, 1, (m, 3))
        up = norm(up - np.einsum("ij,ij->i", up, facing)[:, None] * facing)
        tilt = rng.uniform(*((0.05, 0.55) if flat else (1.1, 3.0)), (m, 1))
        up = norm(up + facing * tilt)
        reach = rng.uniform(*((0.0070, 0.0175) if flat else (0.0055, 0.0105)), m)
        side = np.cross(up, facing if flat else rng.normal(size=(m, 3)))
        sink = 0.40 if flat else 0.12
        groom.cards(
            q + facing * 0.0004 - up * (sink * reach)[:, None],
            up * reach[:, None],
            norm(side) * (0.50 * reach)[:, None],
            np.array(LOOPS)[rng.integers(0, len(LOOPS), m)],
            SINGLE,
            norm(facing + 0.2 * up),
            shade(q) * rng.uniform(0.36, 0.78, m),
            0.95,
            sides=(1,) if flat else (1, -1),
        )
    # A few single hairs stand clear of the whole mass.
    root, normal, mix = spaced(rng, S, full * mask, np.full(len(S[0]), 0.0060), 150)
    rise, m = mix(loft), len(root)
    up = norm(normal + rng.normal(0, 0.34, (m, 3)))
    reach = rng.uniform(0.0052, 0.0088, m)
    side = norm(np.cross(up, rng.normal(size=(m, 3)))) * (0.46 * reach)[:, None]
    groom.cards(
        root + normal * (0.72 * rise)[:, None],
        up * reach[:, None],
        side,
        np.array(SINGLES)[rng.integers(0, len(SINGLES), m)],
        SINGLE,
        norm(normal + 0.3 * up),
        shade(root) * rng.uniform(0.62, 1.0, m),
        0.95,
    )


def whiskers(groom, S, mask, length, landmarks, ranks, rng):
    """Short on the cheek, long and round at the chin, single over the lip."""
    eye, lip = landmarks[36:48].mean(0), landmarks[48:55]
    x, y, z = (S[0] - eye).T
    moustache = (abs(x) < 0.031) & (abs(z + 0.046) < 0.009) & (y < -0.006)
    depth = rim(S[0], mask, landmarks[8, 2] - 0.065)
    # The sideburn shares its field with the scalp, whose hair is longer.
    length = np.where(z > -0.045, np.minimum(length, 0.0045), length)

    def fall(points, normals, reach):
        """Long hair turns down together. Short hair keeps to the cheek."""
        long = smooth(0.006, 0.017, reach)
        return norm(
            normals * (1 - 0.42 * long)[:, None]
            + np.column_stack(
                (np.zeros(len(points)), -0.10 * long, -0.30 - 0.72 * long)
            )
        )

    p, n, f, near = coils.patch(S, mask, 540, 0.075, moustache)
    n = smooth_normals(n, f)
    reach, d = length[near], depth[near]
    down = fall(p, n, reach)
    # The coat starts on the skin, or the sky shows between it and the lip.
    seat = 0.2 + 0.8 * smooth(0.002, 0.014, d)
    chin = smooth(0.007, 0.018, reach)
    thin = 1 - 0.45 * moustache[near]
    # Where the beard is long enough to stand off the jaw, its body is clumps.
    full = mask * smooth(0.0060, 0.0105, length) * (1 - moustache)
    for i, (at, share, sky) in enumerate(((0.22, 0.96, 0.78), (0.56, 0.90, 0.86))):
        share = share * smooth(0.10, 0.92, mask[near]) * smooth(0, 0.009, d)
        share = share * thin * (0.60 + 0.40 * chin)
        layer(
            groom,
            p + down * (0.0005 + at * reach * seat)[:, None],
            f,
            norm(n + 0.3 * down),
            share,
            ranks,
            (0.86 + 0.14 * at) * (0.66 + 0.59 * chin),
            sky,
            3 + i,
            bind=p,
        )
    seat_at, facing, mix = spaced(rng, S, full, np.full(len(S[0]), 0.0072), 260)
    reach, m = mix(length), len(seat_at)
    radius = 0.0056 * rng.uniform(0.85, 1.15, m)
    top = 0.62 * reach * (0.2 + 0.8 * smooth(0.002, 0.014, mix(depth)))
    height = np.minimum(0.80 * radius, top - 0.0005).clip(0.0015)
    axis = fall(seat_at, facing, reach)
    pale = smooth(0.007, 0.016, reach)
    under = smooth(0.020, 0.010, abs(seat_at[:, 0]))
    under *= smooth(-0.088, -0.078, seat_at[:, 2] - eye[2])
    clump(
        groom,
        rng,
        seat_at + axis * (top - height).clip(0)[:, None],
        norm(axis + rng.normal(0, 0.20, (m, 3))),
        norm(facing + 0.3 * axis),
        radius,
        height,
        (0.80 + 0.42 * pale) * rng.uniform(0.94, 1.06, m) * (1 - 0.55 * under),
        0.92,
        bind=seat_at,
    )
    print("Clumps in the beard", m, flush=True)
    long = smooth(0.0065, 0.013, length)
    root, normal, mix = spaced(
        rng,
        S,
        mask * np.maximum(long, 1.6 * moustache),
        np.full(len(S[0]), 0.0029),
        420,
    )
    reach, m = mix(length), len(root)
    seat = 0.2 + 0.8 * smooth(0.002, 0.014, mix(depth))
    up = norm(fall(root, normal, reach) + rng.normal(0, 0.34, (m, 3)))
    # The moustache combs outwards and hangs over the lip.
    comb = mix(moustache.astype(float))
    comb *= smooth(0.0065, 0.0045, reach)
    aside = np.column_stack(
        (0.55 * np.sign(root[:, 0]), -0.75 * np.ones(m), -0.80 * np.ones(m))
    )
    up = norm(
        up * (1 - comb)[:, None]
        + comb[:, None] * (norm(aside) + rng.normal(0, 0.24, (m, 3)))
    )
    tall = 0.0030 + reach * rng.uniform(0.40, 0.66, m)
    tall += comb * rng.uniform(0.0020, 0.0042, m)
    wide = np.clip(tall * rng.uniform(0.72, 0.95, m), 0.007, 0.0135)
    side = np.cross(up, normal + rng.normal(0, 0.45, (m, 3)))
    side = norm(side) * (0.5 * wide)[:, None]
    # Nearly white on the chin. Up the sides, dark hairs are still mixed in.
    chin = smooth(0.007, 0.016, reach)
    mixed = np.where(rng.random(m) < 0.34, 0.34, rng.uniform(0.66, 0.98, m))
    tint = mixed + chin * (rng.uniform(1.06, 1.24, m) - mixed)
    # Under the lip the beard is thin and brown. One white curl there is a mark.
    patch = smooth(0.020, 0.010, abs(root[:, 0]))
    patch *= smooth(-0.088, -0.078, root[:, 2] - eye[2]) * (1 - comb)
    picture = np.array(BEARD_TUFTS)[rng.integers(0, len(BEARD_TUFTS), m)]
    groom.cards(
        root
        + up * (rng.uniform(0.10, 0.52, m) * reach * seat)[:, None]
        + normal * 0.0010,
        up * tall[:, None],
        side,
        picture,
        TUFT,
        norm(normal + 0.24 * up),
        tint * (1 - 0.30 * comb) * (1 - 0.55 * patch),
        0.92,
        bind=root,
        cover=0.5,
    )
    # Single hairs carry the thin edge on the cheek and the whole moustache.
    over = S[0][:, 2] - np.interp(S[0][:, 0], lip[:, 0], lip[:, 2])
    weight = mask * (0.35 + 0.65 * smooth(0.012, 0.003, depth)) * (1 - 0.72 * long)
    weight = np.maximum(weight, moustache * mask * 3.4 * smooth(0.0002, 0.0014, over))
    root, normal, mix = spaced(rng, S, weight, np.full(len(S[0]), 0.0018), 380)
    reach, m = mix(length), len(root)
    hangs = mix(moustache.astype(float))
    long = smooth(0.0065, 0.013, reach)
    up = norm(
        normal * (0.62 - 0.22 * hangs)[:, None]
        + rng.normal(0, 0.30, (m, 3)) * (1 - 0.40 * hangs)[:, None]
        + np.column_stack(
            (
                np.sign(root[:, 0]) * (0.18 + 0.34 * hangs),
                -0.10 * hangs,
                -0.52 - 0.34 * hangs - 0.4 * long,
            )
        )
    )
    tall = rng.uniform(0.0042, 0.0072, m) * (1 + 0.42 * hangs + 0.35 * long)
    side = norm(np.cross(up, rng.normal(size=(m, 3)))) * (0.44 * tall)[:, None]
    picture = np.array(SINGLES)[rng.integers(0, len(SINGLES), m)]
    groom.cards(
        root + up * (0.60 * reach * long)[:, None] - normal * 0.0005,
        up * tall[:, None],
        side,
        picture,
        SINGLE,
        norm(normal + 0.35 * up),
        rng.uniform(0.40, 1.0, m) * (1 - long) + rng.uniform(0.95, 1.2, m) * long,
        0.95,
        bind=root,
    )


def ribbons(groom, path, width, tint, texel, centre):
    """Tapered strips for hairs too long and separate to be cards."""
    count, cuts = len(path), path.shape[1]
    facing = norm(np.cross(np.gradient(path, axis=1), [0, -1, 0]))
    offset = facing * width[:, :, None] * 0.5
    points = np.stack([path - offset, path + offset], axis=2).reshape(-1, 3)
    base = np.arange(count * cuts).reshape(count, cuts)[:, :-1].ravel() * 2
    quads = base[:, None] + [0, 1, 3, 2]
    groom.add(
        points,
        quads,
        np.tile(
            np.array(texel) + [[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01]],
            (len(quads), 1),
        ),
        norm((points - centre) * [10, 0, 2] + [0, -1, 0]),
        np.repeat(tint, 2 * cuts),
        1.0,
        np.full(len(points), 0.78),
        np.repeat(path[:, 0], 2 * cuts, axis=0),
    )


def sampled(name, count, cuts, rng):
    """Paths of a strand groom, thinned to a few points along each hair."""
    data = bpy.data.objects[name].data
    p = np.empty((len(data.points), 3), dtype="f")
    data.attributes["position"].data.foreach_get("vector", p.ravel())
    paths = p.reshape(-1, 9, 3).astype(float)
    choose = rng.permutation(len(paths))[:count]
    steps = np.rint(np.linspace(0, 8, cuts + 1)).astype(int)
    return paths[choose][:, steps]


def brows(groom, landmarks, rng, *, count=220, cuts=5):
    """Curled tufts, thick at the inner end, that droop over the outer end.

    At the size of a face in the game a brow is a soft grey bar. Thin hairs
    far apart in tone read there as a few white scratches, so the hairs are
    broad and most of them are grey.
    """
    path = sampled("hair_brows", 4 * count, 4, rng)
    # A last few roots lie out on the temple, where they read as scratches.
    path = path[abs(path[:, 0, 0]) < 0.049]
    out = smooth(0.012, 0.047, abs(path[:, 0, 0]))
    path = path[rng.random(len(path)) < 1 - 0.45 * out][:count]
    # The skin under the brow, as a height above the plane of the face.
    x, y, z = (path.reshape(-1, 3) - landmarks[27]).T
    form = lambda a, c: np.stack((a * 0 + 1, abs(a), c, a**2, abs(a) * c, c**2), -1)
    skin = np.linalg.lstsq(form(x, z), y, rcond=None)[0]
    root = path[:, 0] - landmarks[27]
    n = len(root)
    side, out = np.sign(root[:, 0]), smooth(0.012, 0.047, abs(root[:, 0]))
    # Hairs gather into tufts that share a direction and a curl.
    heads = np.flatnonzero(rng.random(n) < 0.17)
    gap = np.linalg.norm(
        root[:, None, [0, 2]] - root[None, heads][:, :, [0, 2]], axis=2
    )
    tuft = gap.argmin(axis=1)
    lean, curl, grow = (rng.normal(0, 1, len(heads))[tuft] for _ in range(3))
    # Up at the inner end, along the bone in the middle, down at the outer end.
    start = np.interp(out, [0, 0.35, 0.75, 1], [1.00, 0.50, 0.12, -0.20])
    start += 0.28 * lean + rng.normal(0, 0.16, n)
    turn = -np.interp(out, [0, 0.5, 1], [0.9, 1.3, 1.9]) - 0.60 * curl
    turn += rng.normal(0, 0.35, n)
    reach = np.interp(out, [0, 0.3, 0.7, 1], [0.0054, 0.0072, 0.0088, 0.0080])
    reach *= (1 + 0.14 * grow).clip(0.7, 1.35) * rng.uniform(0.75, 1.15, n)
    t = np.linspace(0, 1, cuts + 1)
    angle = start[:, None] + turn[:, None] * t**1.3
    step = np.stack((side[:, None] * np.cos(angle), np.sin(angle)), axis=-1)
    step = np.cumsum((step[:, 1:] + step[:, :-1]) / 2, axis=1) / cuts
    flat = np.concatenate((np.zeros((n, 1, 2)), step), axis=1) * reach[:, None, None]
    flat += (root[:, [0, 2]] + rng.normal(0, 0.0006, (n, 2)))[:, None]
    high = rng.uniform(0.0008, 0.0030, n)[:, None] * np.sin(np.pi * 0.62 * t)
    bend = flat[:, :, 0], form(flat[:, :, 0], flat[:, :, 1]) @ skin, flat[:, :, 1]
    path = np.stack((bend[0], bend[1] - 0.0004 - high, bend[2]), -1) + landmarks[27]
    width = rng.uniform(0.00036, 0.00058, (n, 1)) * np.linspace(1.0, 0.35, cuts + 1)
    # The same three pigments as the head, as fractions of the white strip.
    kind = rng.random(n) + 0.10 * lean
    dark = 0.28 - 0.12 * out
    tint = np.where(kind < dark, 0.11, np.where(kind < dark + 0.40, 0.25, 0.43))
    ribbons(groom, path, width, tint, BROW, landmarks[27])


def lashes(groom, landmarks, rng, count=72):
    path = sampled("hair_lashes", count, 1, rng)
    width = np.full((len(path), 1), 0.00016) * [1.0, 0.18]
    ribbons(groom, path, width, np.ones(len(path)), LASH, landmarks[27])


def build(skin_object, landmarks, folder, growth):
    """The whole groom as one game mesh, in the layout every head shares."""
    rng = np.random.default_rng(1174)
    crown, facial, length = growth
    S = surface(skin_object)
    if len(crown) != len(S[0]):
        raise ValueError("Groom the neutral mesh before subdivision")
    image, relief, ranks = atlas(folder)
    groom = Groom()
    eye = landmarks[36:48].mean(0)
    mane(groom, S, crown, length, eye, ranks, rng)
    whiskers(groom, S, facial, length, landmarks, ranks, rng)
    brows(groom, landmarks, rng)
    lashes(groom, landmarks, rng)
    skin = coils.material((image, relief), "Curls and fibres", CUTOFF, 0.14)
    skin.use_backface_culling = True
    return coils.assemble(groom.parts, [skin], limit=LIMIT)
