"""The pictures on Efiong's hair, rendered from thousands of coiled strands.

One sheet holds four kinds of picture. A bed of curls repeats both ways. The
surface of a twist, unrolled, repeats along its length. Three whole twists are
seen from the side with their loose hairs, for the cards that stand in a rope.
Small tiles hold the short hairs of the hairline.

The strands are lit evenly from everywhere. What is left in the colour is the
shade that one hair throws on the next.
"""

import hashlib
import inspect

import bpy
import coils
import numpy as np
import OpenImageIO as oiio
from sculpt import smooth
from strands import curves, norm

SIZE = 1024
CUTOFF = 0.124
# The alpha at which a rendered hair ends, half way across its edge.
EDGE = 0.40
# Pixels from the lower left corner, and metres.
BED, REPEAT, GUTTER, PERIOD = 576, 448, 64, 0.069
STRIP_ROW, STRIP_ROWS = 832, 192
STRIP = (0.164, 0.164 * STRIP_ROWS / SIZE)
SIDE, SIDE_SIZE = 576, (448, 192)
SIDES = (0, 192, 384)
SIDE_METRES = 0.0448
TILE_ROW, TILE, TILE_METRES = 768, 64, 0.0080
TILES = 15
BROW, LASH = (0.9492, 0.7812), (0.9805, 0.7812)
# Turns of one twist: metres for each of its two strands to come round.
PITCH = STRIP[0] / 10
# The rope in a side picture ends here, and its loose hairs go on. Half its
# thickness, and the length of the knob it ends in.
END, GIRTH, KNOB = 0.0408, 0.0056, 0.0058
# Pictures float above the bed, so that each can be told by its depth.
LIFT = 0.30
# As light as the ends of the twists, which the sun has bleached. The mesh
# darkens everything below them.
PIGMENT = np.array((0.0470, 0.0375, 0.0345))
LOOSE = np.array((0.074, 0.056, 0.046))
BROW_COLOUR, LASH_COLOUR = (0.021, 0.015, 0.012), (0.012, 0.009, 0.008)


def coiled(rng, lines, radius, pitch):
    """Wind each line into a spring of its own size and hand."""
    count = len(lines)
    ahead = norm(np.gradient(lines, axis=1))
    u = norm(np.cross(ahead, rng.normal(size=(count, 1, 3))))
    v = np.cross(ahead, u)
    step = np.linalg.norm(np.diff(lines, axis=1), axis=2)
    far = np.pad(np.cumsum(step, axis=1), ((0, 0), (1, 0)))
    pitch = pitch * rng.uniform(0.75, 1.35, (count, 1))
    turn = rng.choice([-1, 1], (count, 1)) * 2 * np.pi * far / pitch
    turn += rng.uniform(0, 2 * np.pi, (count, 1))
    # A hair is not a machined spring: its turns open and close.
    turn += 0.7 * np.sin(far * rng.uniform(250, 700, (count, 1)))
    radius = radius * rng.uniform(0.55, 1.45, (count, 1))
    radius = radius * (1 + 0.25 * np.sin(far * rng.uniform(200, 900, (count, 1))))
    wave = np.cos(turn)[..., None] * u + np.sin(turn)[..., None] * v
    return lines + radius[..., None] * wave


def greys(rng, count, spread=0.30):
    """The strands are pictured in grey, and coloured later."""
    return np.repeat(0.36 * np.exp(rng.normal(0, spread, (count, 1))), 3, axis=1)


def repeated(paths, colour, period, margin):
    """Copies on every side, for what crosses the edge of a repeat."""
    out, tint = [], []
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            moved = paths + [i * period[0], j * period[1], 0]
            middle = moved[:, :, :2].mean(axis=1)
            keep = np.all((middle > -margin) & (middle < np.add(period, margin)), 1)
            out.append(moved[keep])
            tint.append(colour[keep])
    return np.concatenate(out), np.concatenate(tint)


def bed_strands(rng):
    """Twists lying across one another, over a mat of curls in the dark."""
    count, steps = 2600, 44
    at = rng.uniform(0, PERIOD, (count, 2))
    way = rng.uniform(0, 2 * np.pi, count)
    reach = rng.uniform(0.004, 0.009, count)[:, None, None]
    t = np.linspace(-0.5, 0.5, steps)[None, :, None]
    ahead = np.stack((np.cos(way), np.sin(way), rng.normal(0, 0.35, count)), 1)
    across = np.stack((-np.sin(way), np.cos(way), np.zeros(count)), 1)
    line = np.pad(at, ((0, 0), (0, 1)))[:, None] + t * reach * ahead[:, None]
    line += t**2 * reach * rng.normal(0, 1.6, (count, 1, 1)) * across[:, None]
    line[:, :, 2] += rng.uniform(0.0006, 0.0026, (count, 1))
    paths = [coiled(rng, line, 0.0010, 0.0040)]
    # Keep the twists of one repeat apart, or they pile up in one corner.
    places = np.stack(np.meshgrid(np.arange(5), np.arange(5)), -1).reshape(-1, 2)
    places = (places + 0.5 + rng.uniform(-0.3, 0.3, (25, 2))) * PERIOD / 5
    for i, (x, y) in enumerate(rng.permutation(places)):
        twist = side_strands(rng, 1000)[0]
        twist = twist[rng.permutation(len(twist))]
        bow = twist[:, :, 0] - END / 2
        side = twist[:, :, 1] + rng.normal(0, 9) * bow**2
        turn = rng.uniform(0, 2 * np.pi)
        lying = np.empty_like(twist)
        lying[:, :, 0] = x + np.cos(turn) * bow - np.sin(turn) * side
        lying[:, :, 1] = y + np.sin(turn) * bow + np.cos(turn) * side
        tilt = rng.normal(0, 0.06)
        lying[:, :, 2] = 0.0040 + 0.00016 * i + 0.75 * twist[:, :, 2] + tilt * bow
        paths.append(lying[lying[:, :, 2].mean(1) > 0.0025])
    paths = [p[:, np.linspace(0, p.shape[1] - 1, steps).astype(int)] for p in paths]
    paths = np.concatenate(paths)
    margin = PERIOD * GUTTER / REPEAT + 0.004
    return repeated(paths, greys(rng, len(paths)), (PERIOD, PERIOD), margin)


def lump(u, v):
    """Height of an unrolled twist: two strands side by side, never even."""
    turn = 2 * np.pi
    a, b = u / STRIP[0], v / STRIP[1]
    warp = 0.10 * np.sin(turn * 3 * a + 1.1) + 0.07 * np.sin(turn * (7 * a + b) + 0.4)
    ridge = abs(np.cos(turn * (b - 10 * a + warp)))
    deep = 0.82 + 0.18 * np.sin(turn * (13 * a - b) + 2.0)
    return 1 - deep * (1 - ridge**0.60)


def strip_strands(rng):
    """The skin of a twist, laid flat. Hairs run with the strand they are in."""
    count = 9000
    steps = 46
    at = rng.uniform(0, 1, (count, 2)) * STRIP
    slope = np.arctan2(STRIP[1], PITCH) + rng.normal(0, 0.34, count)
    reach = rng.uniform(0.005, 0.012, count)[:, None]
    t = np.linspace(-0.5, 0.5, steps)[None]
    line = np.zeros((count, steps, 3))
    line[:, :, 0] = at[:, :1] + t * reach * np.cos(slope)[:, None]
    line[:, :, 1] = at[:, 1:] + t * reach * np.sin(slope)[:, None]
    bow = t**2 * reach * rng.normal(0, 0.9, (count, 1))
    line[:, :, 0] -= bow * np.sin(slope)[:, None]
    line[:, :, 1] += bow * np.cos(slope)[:, None]
    line[:, :, 2] = 0.0044 * lump(line[:, :, 0], line[:, :, 1])
    line[:, :, 2] += rng.uniform(0.0002, 0.0013, (count, 1))
    paths = coiled(rng, line, 0.00058, 0.0030)
    return repeated(paths, greys(rng, count), STRIP, 0.007)


def girth(s, rng):
    """Radius along a twist that ends in a wound knob."""
    a, b, c = rng.uniform(0, 2 * np.pi, 3)
    r = GIRTH * (1 + 0.10 * np.sin(s * 520 + a) + 0.06 * np.sin(s * 1130 + b))
    neck = smooth(END - 0.0150, END - 0.0115, s) * smooth(END - 0.0078, END - 0.011, s)
    r *= 1 - 0.28 * neck
    knob = np.sqrt(np.clip(1 - ((s - END + KNOB) / KNOB) ** 2, 0, 1))
    return np.where(s > END - KNOB, 1.16 * GIRTH * knob, r * (1 + 0.04 * np.sin(c)))


def side_strands(rng, count=3900):
    """One twist lying along +X: a body of two wound strands, and loose hairs."""
    steps = 46
    first = rng.uniform(-0.004, END - 0.002, count)
    s = first[:, None] + np.linspace(0, 1, steps) * rng.uniform(
        0.004, 0.011, (count, 1)
    )
    s = np.minimum(s, END - 0.00005)
    r = girth(s, np.random.default_rng(rng.integers(1 << 30)))
    # The knob is wound tighter than the rest.
    turn = 2 * np.pi * (s / PITCH + 0.9 * smooth(END - 0.013, END, s))
    turn += np.pi * rng.integers(0, 2, (count, 1)) + 0.4
    inside = 0.60 * r
    psi = rng.uniform(0, 2 * np.pi, (count, 1)) + 2.2 * turn
    rho = rng.uniform(0.70, 1.0, (count, 1)) * inside
    line = np.stack(
        (
            s,
            0.44 * r * np.cos(turn) + rho * np.cos(psi),
            0.44 * r * np.sin(turn) + rho * np.sin(psi),
        ),
        -1,
    )
    body = coiled(rng, line, 0.00050, 0.0029)
    # Loose hairs leave the surface and curl back, two to four millimetres out.
    count = 190
    s = np.append(
        rng.uniform(0.0, END - 0.002, count - 34), rng.uniform(END - 0.006, END, 34)
    )
    angle = rng.uniform(0, 2 * np.pi, count)
    out = np.column_stack((np.zeros(count), np.cos(angle), np.sin(angle)))
    out[-34:, 0] = rng.uniform(0.2, 1.6, 34)
    out = norm(out)
    root = np.column_stack((s, np.zeros((count, 2))))
    root[-34:, 0] = END - KNOB
    root += 0.93 * GIRTH * out
    along = np.zeros((count, 3))
    along[:, 0] = rng.normal(0, 0.9, count)
    along += np.cross(out, [1.0, 0, 0]) * rng.normal(0, 0.8, (count, 1))
    t = np.linspace(0, 1, steps)[None, :, None]
    reach = rng.uniform(0.0016, 0.0042, count)[:, None, None]
    arch = np.where(rng.random((count, 1, 1)) < 0.6, np.sin(np.pi * t), t * (1.6 - t))
    line = root[:, None] + reach * arch * out[:, None]
    line += t * reach * 1.5 * along[:, None]
    loose = coiled(rng, line, 0.0011, 0.0090)
    # A hair that would leave the picture is left out. Cut, it ends in a line.
    fits = loose[:, :, 0].max(1) < SIDE_METRES - 0.0004
    loose = loose[fits & (abs(loose[:, :, 1]).max(1) < 0.0092)]
    paths = np.concatenate((body, loose))
    paths[:, :, 0] = np.maximum(paths[:, :, 0], 0)
    colour = np.concatenate((greys(rng, len(body)), greys(rng, len(loose), 0.25)))
    # Mark the loose hairs, which are browner than the body once it is coloured.
    colour[len(body) :, 2] *= 0.4
    return paths, colour, len(body)


def fringe_strands(rng):
    """Short hairs growing the same way, each with half a curl in it."""
    count, steps = 13, 30
    t = np.linspace(0, 1, steps)[None, :, None]
    reach = rng.uniform(0.0022, 0.0046, (count, 1, 1))
    lean = rng.normal(0, 0.5, (count, 1))
    ahead = np.column_stack((np.sin(lean), np.cos(lean), np.zeros(count)))
    root = np.zeros((count, 1, 3))
    root[:, 0, 0] = TILE_METRES * rng.uniform(0.14, 0.86, count)
    root[:, 0, 1] = rng.uniform(0.0002, 0.0024, count)
    line = root + t * reach * ahead[:, None]
    line[:, :, 0] += (t[..., 0] ** 2) * rng.normal(0, 0.0016, (count, 1))
    paths = coiled(rng, line, 0.00050, 0.0052)
    low, high = paths[:, :, :2].min(1), paths[:, :, :2].max(1)
    inside = (low[:, 0] > 0.0003) & (high < TILE_METRES - 0.0003).all(1)
    paths = paths[inside]
    paths[:, :, 1] = np.maximum(paths[:, :, 1], 0.0002)
    return paths, greys(rng, len(paths), 0.2) * [1, 1, 0.4]


def paint():
    """Matte strands whose grey is their own."""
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


def render(sheet, samples):
    """Picture the whole sheet once, straight down, one unit across."""
    main = bpy.context.window.scene
    sc = bpy.data.scenes.new("Strand sheet")
    bpy.context.window.scene = sc
    mat = paint()

    def lay(name, paths, colour, width, scale, at):
        o = curves(sc, name, paths * scale + at, width * scale, mat, 0.6)
        data = o.data.attributes.new("strand_colour", "FLOAT_COLOR", "CURVE").data
        rgba = np.column_stack((colour, np.ones(len(colour))))
        data.foreach_set("color", rgba.astype("f").ravel())

    def ground(name, x, y, wide, high, grey, z=0.0):
        corners = [(x, y), (x + wide, y), (x + wide, y + high), (x, y + high)]
        data = bpy.data.meshes.new(name)
        data.from_pydata([(*np.divide(c, SIZE), z) for c in corners], [], [range(4)])
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        shader = m.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = (grey, grey, grey, 1)
        shader.inputs["Roughness"].default_value = 1.0
        data.materials.append(m)
        sc.collection.objects.link(bpy.data.objects.new(name, data))

    scale = REPEAT / SIZE / PERIOD
    paths, colour = bed_strands(np.random.default_rng(5023))
    lay("Bed", paths, colour, 0.00008, scale, [GUTTER / SIZE, GUTTER / SIZE, 0])
    ground("Under the bed", 0, 0, BED, BED, 0.10)
    scale = 1 / STRIP[0]
    paths, colour = strip_strands(np.random.default_rng(4667))
    lay("Strip", paths, colour, 0.00008, scale, [0, STRIP_ROW / SIZE, LIFT])
    ground("Under the strip", 0, STRIP_ROW, SIZE, STRIP_ROWS, 0.12, LIFT)
    scale = SIDE_SIZE[0] / SIZE / SIDE_METRES
    for i, row in enumerate(SIDES):
        paths, colour, body = side_strands(np.random.default_rng(311 + i))
        at = [SIDE / SIZE, (row + SIDE_SIZE[1] / 2) / SIZE, 2 * LIFT]
        lay("Twist", paths[:body], colour[:body], 0.00007, scale, at)
        lay("Loose", paths[body:], colour[body:], 0.00010, scale, at)
    scale = TILE / SIZE / TILE_METRES
    for i in range(TILES):
        paths, colour = fringe_strands(np.random.default_rng(900 + i))
        at = [i * TILE / SIZE, TILE_ROW / SIZE, 2 * LIFT]
        lay("Fringe", paths, colour, 0.00010, scale, at)
    camera = bpy.data.objects.new("Sheet", bpy.data.cameras.new("Sheet"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 1.0
    camera.location = 0.5, 0.5, 1
    sc.collection.objects.link(camera)
    sc.camera = camera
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
    for o in list(sc.collection.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(sc)


def photograph(folder, samples=32):
    """The sheet's colour, normal and height. Rendered again only when it changes."""
    recipe = (
        coiled,
        greys,
        repeated,
        bed_strands,
        lump,
        strip_strands,
        girth,
        side_strands,
        fringe_strands,
        render,
    )
    source = "".join(inspect.getsource(f) for f in recipe) + str(samples)
    source += repr((REPEAT, PERIOD, STRIP, PITCH, END, GIRTH, KNOB, SIDE_METRES))
    name = hashlib.sha256(source.encode()).hexdigest()[:10]
    sheet = folder / f"twist_strands_{name}.exr"
    if not sheet.exists():
        render(sheet, samples)
    passes = {}
    file = oiio.ImageInput.open(str(sheet))
    if file is None:
        raise ValueError(oiio.geterror())
    while file.seek_subimage(len(passes), 0):
        # One part for each pass. Its rows run from the top, unlike Blender's.
        names = file.spec().channelnames
        part = file.read_image(len(passes), 0, 0, len(names), oiio.FLOAT)
        passes[names[0].split(".")[-2]] = part[::-1]
    file.close()
    height = 1 - passes["Depth"][:, :, 0].clip(0, 1)
    return passes["Combined"], passes["Normal"], height


def spread(field, covered, steps=24):
    """Carry each hair out over the empty texels around it."""
    field, covered = field.copy(), covered.copy()
    for _ in range(steps):
        for axis, shift in ((0, 1), (0, -1), (1, 1), (1, -1)):
            near = np.roll(covered, shift, axis) & ~covered
            field[near] = np.roll(field, shift, axis)[near]
            covered |= near
    return field


def atlas(folder):
    """Colour with alpha, its normal map, and quantiles of the bed's alpha."""
    rgba, normal, height = photograph(folder)
    alpha = rgba[:, :, 3].astype(float)
    # Hairs of the bed and the strip reach under the other pictures.
    over = np.zeros_like(alpha, bool)
    over[:TILE_ROW, SIDE:] = over[TILE_ROW:STRIP_ROW] = True
    alpha[over & (height < 1.7 * LIFT)] = 0
    rgb = spread(rgba[:, :, :3] / np.maximum(alpha, 1e-4)[:, :, None], alpha > 0.5)
    tone, loose = rgb[:, :, 0], rgb[:, :, 2] < 0.7 * rgb[:, :, 0]
    normal = spread(normal, alpha > 0.5)
    rgb = np.zeros((SIZE, SIZE, 3))
    middle = slice(GUTTER, GUTTER + REPEAT)
    strip = slice(STRIP_ROW, STRIP_ROW + STRIP_ROWS)
    side = slice(SIDE, SIDE + SIDE_SIZE[0])
    for region, mean, colour in (
        ((slice(0, BED), slice(0, BED)), tone[middle, middle].mean(), PIGMENT),
        ((strip, slice(None)), tone[strip].mean(), PIGMENT),
        ((slice(0, TILE_ROW), side), None, LOOSE),
        ((slice(TILE_ROW, STRIP_ROW), slice(None)), None, LOOSE),
    ):
        part = tone[region]
        if mean is None:
            mean = part[alpha[region] > 0.5].mean()
        # Light passes between hairs more times than this render follows it.
        level = (part / mean) ** 1.05
        if region == (slice(0, BED), slice(0, BED)):
            # Less light reaches down between the twists than one tile shows.
            depth = height[region]
            low, high = np.quantile(depth, (0.02, 0.97))
            level = level * (0.22 + 0.90 * ((depth - low) / (high - low)).clip(0, 1))
        if region[0] == strip:
            v, u = np.mgrid[:STRIP_ROWS, :SIZE] + 0.5
            valley = lump(u * STRIP[0] / SIZE, v * STRIP[1] / STRIP_ROWS)
            level = level * (0.36 + 0.92 * valley)
        if colour is LOOSE:
            colour = np.where(loose[region][:, :, None], LOOSE, PIGMENT)
        rgb[region] = colour * level.clip(0.10, 4.0)[:, :, None]
    # The uppermost curls of the bed outlast the rest as it thins.
    depth = height[:BED, :BED]
    low, high = np.quantile(depth, (0.03, 0.985))
    alpha[:BED, :BED] = 0.26 + 0.74 * np.clip((depth - low) / (high - low), 0, 1)
    alpha[strip] = 1
    # Keep a clear border round every picture, except where a rope begins.
    for row in SIDES:
        alpha[[row, row + 1, row + 190, row + 191], SIDE:] = 0
    alpha[:TILE_ROW, -2:] = 0
    alpha[TILE_ROW + TILE - 2 : STRIP_ROW] = 0
    for i in range(TILES):
        alpha[TILE_ROW:STRIP_ROW, [i * TILE, i * TILE + TILE - 1]] = 0
    solid = slice(TILES * TILE, SIZE)
    alpha[TILE_ROW:STRIP_ROW, solid] = 1
    rgb[TILE_ROW:STRIP_ROW, TILES * TILE : TILES * TILE + 32] = BROW_COLOUR
    rgb[TILE_ROW:STRIP_ROW, TILES * TILE + 32 :] = LASH_COLOUR
    image = bpy.data.images.new("Twist strands", SIZE, SIZE, alpha=True)
    # Store an sRGB file from linear light.
    srgb = 1.055 * rgb.clip(1e-6) ** (1 / 2.4) - 0.055
    srgb = np.where(rgb <= 0.0031308, rgb * 12.92, srgb)
    pixels = np.dstack((srgb.clip(0, 1), alpha.clip(0, 1)))
    image.pixels.foreach_set(pixels.astype("f").ravel())
    image.alpha_mode = "CHANNEL_PACKED"
    image.filepath_raw = str(folder / "Twist strands.png")
    image.file_format = "PNG"
    image.save()
    ranks = np.quantile(alpha[middle, middle], np.linspace(0, 1, 101))
    squares = [
        (SIDE + 64 * i, row + 64 * j)
        for row in SIDES
        for i in range(SIDE_SIZE[0] // 64)
        for j in range(3)
    ]
    squares += [(i * TILE, TILE_ROW) for i in range(TILES)]
    tiles = {"bed": [0.0, float(SIZE - BED), float(BED), float(ranks[55])]}
    for i, (x, y) in enumerate(squares):
        tiles[f"hair{i}"] = [float(x), float(SIZE - y - 64), 64.0, EDGE]
    image["alphaTiles"] = tiles
    image["alphaRidge"] = 1.6
    normal[:, :, 2] = np.maximum(normal[:, :, 2], 0.25)
    n = norm(normal * [0.9, 0.9, 1])
    # A card's own direction says nothing about its hairs, which are round.
    n[:TILE_ROW, SIDE:] = n[TILE_ROW:STRIP_ROW] = [0, 0, 1]
    relief = coils.texture(
        "Twist normal", np.dstack((0.5 + 0.5 * n, np.ones((SIZE, SIZE)))), folder, True
    )
    return image, relief, ranks
