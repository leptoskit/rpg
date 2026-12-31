"""The loose hair on Mma Nkoyo's sheet, rendered from strands.

Three kinds of picture, each seen from straight above in even light: the soft
curls that lie along her hairline, the hair combed from a parting up to its
braid, and single curls for the cards that stand clear of everything else.

A strand here is a lock of several hairs, up to half a millimetre wide. A
single hair is lost at the size she is seen in the game.

Every strand also has a rank from nought to one, kept beside the picture. A
card that lets less of its picture through loses whole strands, lowest first.
"""

import hashlib
import inspect

import bpy
import numpy as np
import OpenImageIO as oiio
import plait
from strands import curves

SIZE = 1024
# Each picture's lower left corner on the sheet and its size, in pixels. The
# curls repeat every 256 pixels both ways, inside a gutter wide enough for a
# triangle that crosses the seam.
FUZZ, FUZZ_REPEAT, FUZZ_GUTTER, FUZZ_PERIOD = (0, 576, 384), 256, 64, 0.040
# The combed hair repeats along its length only, every 16 mm. The parting is
# its lower edge, and this many pixels of it are bare scalp.
COMBED, COMBED_REPEAT, COMBED_GUTTER = (384, 576, 512, 128), 256, 128
COMBED_PERIOD, PARTING = 0.016, 28
CURL, CURL_SIDE = 128, 0.020
CURLS = [(384 + CURL * (i % 5), 704 + CURL * (i // 5)) for i in range(10)]
GREY = np.array([0.23, 0.185, 0.15])
DARK = np.array([0.050, 0.040, 0.034])
# The scalp in a parting lies in the shade of the rows beside it. Under
# combed hair it has more light.
SCALP = np.array([0.075, 0.040, 0.026])
ROOTS = np.array([0.110, 0.060, 0.037])


def pigments(rng, count, dark, grey):
    """Every lock is white, grey or still dark."""
    kind = rng.random(count)
    colour = np.where((kind < dark + grey)[:, None], GREY, plait.SILVER)
    colour = np.where((kind < dark)[:, None], DARK, colour)
    return colour * rng.uniform(0.84, 1.10, (count, 1))


def curl(rng, count, length, radius, steps=48):
    """Loose open curls that start at the origin and grow along +Y, lying flat."""
    t = np.linspace(0, 1, steps)
    # Each turn carries the hair on by less than its own width, so it loops.
    turns = length / rng.uniform(0.0042, 0.0072, (count, 1))
    angle = 2 * np.pi * (rng.random((count, 1)) + turns * t)
    # A curl opens as it grows, and no two turns are the same size.
    size = radius * (0.45 + 0.55 * t) * (1 + 0.25 * np.sin(1.7 * angle + 1))
    path = np.empty((count, steps, 3))
    path[:, :, 0] = size * np.cos(angle)
    path[:, :, 1] = length * t + 0.6 * size * np.sin(angle)
    path[:, :, 2] = 0.42 * size * (1 - np.cos(angle))
    path[:, :, :2] -= path[:, :1, :2].copy()
    return path


def turned(path, way):
    """Swing each curl round the vertical by its own angle."""
    c, s = np.cos(way)[:, None], np.sin(way)[:, None]
    x, y = path[:, :, 0].copy(), path[:, :, 1].copy()
    path[:, :, 0], path[:, :, 1] = c * x - s * y, s * x + c * y
    return path


def held(path, colour, low, high):
    """Keep each strand inside its own picture: what leaves it is cut off."""
    inside = np.all((path[:, :, :2] >= low) & (path[:, :, :2] <= high), axis=2)
    some = inside.any(axis=1)
    path, colour, inside = path[some], colour[some], inside[some]
    steps = np.arange(path.shape[1])
    # A point outside moves to the last one inside before it, or to the first.
    last = np.maximum.accumulate(np.where(inside, steps, -1), axis=1)
    last = np.where(last < 0, inside.argmax(axis=1)[:, None], last)
    return np.take_along_axis(path, last[:, :, None], axis=1), colour


def fuzz(rng):
    """Curls over one repeat. They grow up the sheet, and lean every way."""
    count = 170
    length = rng.uniform(0.012, 0.026, (count, 1))
    path = curl(rng, count, length, rng.uniform(0.0018, 0.0034, (count, 1)))
    path = turned(path, rng.normal(0, 0.75, count))
    path[:, :, :2] += rng.uniform(0, FUZZ_PERIOD, (count, 1, 2))
    path[:, :, 2] += rng.uniform(0, 0.0026, (count, 1))
    colour = pigments(rng, count, 0.10, 0.18)
    tiles = [
        path + [i * FUZZ_PERIOD, j * FUZZ_PERIOD, 0]
        for i in (-1, 0, 1)
        for j in (-1, 0, 1)
    ]
    gutter = FUZZ_PERIOD * FUZZ_GUTTER / FUZZ_REPEAT
    return held(
        np.concatenate(tiles), np.tile(colour, (9, 1)), -gutter, FUZZ_PERIOD + gutter
    )


def combed(rng):
    """Hair drawn from a parting at the bottom, up and along to the braid."""
    count = 150
    width = COMBED_PERIOD * COMBED[3] / COMBED_REPEAT
    t = np.linspace(0, 1, 40)
    slope = rng.normal(0.62, 0.13, (count, 1)).clip(0.3, 1.1)
    # A root may be anywhere, and every hair goes on until the braid takes it.
    start = rng.uniform(0, 1, (count, 2)) * [COMBED_PERIOD, 0.86 * width]
    start[:, 1] += 0.07 * width
    length = (width - start[:, 1:]) / np.sin(slope) + 0.0004
    # Hair pulled taut keeps a fine ripple.
    ripple = 0.00020 * np.sin(
        2 * np.pi * (rng.random((count, 1)) + length * t / rng.uniform(0.003, 0.006))
    )
    path = np.empty((count, 40, 3))
    path[:, :, 0] = start[:, :1] + length * t * np.cos(slope) - ripple * np.sin(slope)
    path[:, :, 1] = start[:, 1:] + length * t * np.sin(slope) + ripple * np.cos(slope)
    path[:, :, 2] = rng.uniform(0.0002, 0.0012, (count, 1)) + 0.0006 * t
    colour = pigments(rng, count, 0.40, 0.25)
    tiles = [path + [i * COMBED_PERIOD, 0, 0] for i in range(-3, 3)]
    gutter = COMBED_PERIOD * COMBED_GUTTER / COMBED_REPEAT
    return held(
        np.concatenate(tiles),
        np.tile(colour, (6, 1)),
        [-gutter, 0],
        [COMBED_PERIOD + gutter, width],
    )


def single(rng, index):
    """One to three curls rising from the foot of a card, seen from the side."""
    count = 1 + index % 3
    length = rng.uniform(0.50, 0.74, (count, 1)) * CURL_SIDE
    path = curl(rng, count, length, rng.uniform(0.0022, 0.0036, (count, 1)), 64)
    path = turned(path, rng.normal(0, 0.28, count))
    path[:, :, 0] += CURL_SIDE * rng.uniform(-0.08, 0.08, (count, 1))
    # Stand them on the middle of the card's foot, and keep them all on it.
    low, high = path[:, :, :2].min(axis=(0, 1)), path[:, :, :2].max(axis=(0, 1))
    fit = min(1.0, 0.88 * CURL_SIDE / (high - low).max())
    path[:, :, :2] = (path[:, :, :2] - [0.5 * (low[0] + high[0]), low[1]]) * fit
    path[:, :, :2] += [0.5 * CURL_SIDE, 0.04 * CURL_SIDE]
    return path, pigments(rng, count, 0.0, 0.12)


def render(sheet, samples):
    import silver

    rng = np.random.default_rng(3120)
    main = bpy.context.window.scene
    sc = bpy.data.scenes.new("Loose hair sheet")
    bpy.context.window.scene = sc
    paint = silver.hair_paint()
    tree = paint.node_tree
    order = tree.nodes.new("ShaderNodeAttribute")
    order.attribute_name = "strand_rank"
    kept = tree.nodes.new("ShaderNodeOutputAOV")
    kept.aov_name = "Rank"
    tree.links.new(order.outputs["Color"], kept.inputs["Color"])
    made = []

    def lay(name, strands, width, corner, scale):
        # One Blender unit is the whole sheet.
        path, colour = strands
        k = scale / SIZE
        place = path * k + [corner[0] / SIZE, corner[1] / SIZE, 0]
        o = curves(sc, name, place, width * k, paint, 0.6)
        data = o.data.attributes.new("strand_colour", "FLOAT_COLOR", "CURVE").data
        data.foreach_set(
            "color", np.column_stack((colour, np.ones(len(colour)))).ravel()
        )
        # Red is the rank. Green says that a strand is here at all.
        rank = np.zeros((len(colour), 4))
        rank[:, 0], rank[:, 1], rank[:, 3] = rng.random(len(colour)), 1, 1
        data = o.data.attributes.new("strand_rank", "FLOAT_COLOR", "CURVE").data
        data.foreach_set("color", rank.ravel())
        made.append(o)

    def ground(name, x, y, w, h, colour, lift):
        me = bpy.data.meshes.new(name)
        corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        me.from_pydata(
            [(a / SIZE, b / SIZE, lift) for a, b in corners], [], [(0, 1, 2, 3)]
        )
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = (*colour, 1)
        shader.inputs["Roughness"].default_value = 1.0
        me.materials.append(mat)
        o = bpy.data.objects.new(name, me)
        sc.collection.objects.link(o)
        made.append(o)

    corner = (FUZZ[0] + FUZZ_GUTTER, FUZZ[1] + FUZZ_GUTTER)
    lay("Fuzz", fuzz(rng), 0.00036, corner, FUZZ_REPEAT / FUZZ_PERIOD)
    corner = (COMBED[0] + COMBED_GUTTER, COMBED[1])
    lay("Combed", combed(rng), 0.00016, corner, COMBED_REPEAT / COMBED_PERIOD)
    # Her scalp closes the combed hair, where it is thin. It is in the shade
    # of the rows along the parting.
    ground("Roots", *COMBED, ROOTS, -2e-5)
    ground("Parting", COMBED[0], COMBED[1], COMBED[2], PARTING, SCALP, -1e-5)
    for i, corner in enumerate(CURLS):
        lay("Curl", single(rng, i), 0.00042, corner, CURL / CURL_SIDE)
    cam = bpy.data.cameras.new("Sheet")
    cam.type, cam.ortho_scale = "ORTHO", 1.0
    co = bpy.data.objects.new("Sheet", cam)
    co.location = 0.5, 0.5, 1
    sc.collection.objects.link(co)
    made.append(co)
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
    layer.use_pass_normal = True
    aov = layer.aovs.add()
    aov.name, aov.type = "Rank", "COLOR"
    r.image_settings.media_type = "MULTI_LAYER_IMAGE"
    r.image_settings.file_format = "OPEN_EXR_MULTILAYER"
    r.image_settings.color_depth = "32"
    r.filepath = str(sheet)
    bpy.ops.render.render(write_still=True, scene=sc.name)
    bpy.context.window.scene = main
    for o in made:
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.scenes.remove(sc)


def photograph(folder, samples=48):
    """Colour with cover, the nearest strand's normal, and the strands' ranks."""
    # Only a change to the strands themselves needs another exposure.
    recipe = (pigments, curl, turned, held, fuzz, combed, single, render)
    source = "".join(inspect.getsource(f) for f in recipe)
    source += f"{samples} {plait.SILVER} {GREY} {DARK} {SCALP} {ROOTS} {FUZZ} {COMBED}"
    source += f"{CURLS}"
    source += f"{FUZZ_PERIOD} {COMBED_PERIOD} {COMBED_GUTTER} {PARTING} {CURL_SIDE}"
    sheet = folder / f"loose_{hashlib.sha256(source.encode()).hexdigest()[:10]}.exr"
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
    return passes["Combined"], passes["Normal"], passes["Rank"]
