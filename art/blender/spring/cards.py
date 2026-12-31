"""Two sheets of leaves for the Spring: boughs for the thicket, and dead leaves for the floor.

Nobody can afford the thicket leaf by leaf, so its leaves are cards. Both sheets are drawn here from the pachira
scan: each leaf is the blade the bushes wear, laid flat and photographed from above with no light on it. A sheet
holds pigment only, and the engine lights it.
"""

import math

import bpy
import numpy as np
import OpenImageIO as oiio
import texture_mips
from place import materials
from place.geometry import Batch, unit
from place.plants import UP, cutout
from woodland import broadleaf

BOUGH_SHEET, DEAD_SHEET = "bough_cards.png", "dead_leaves.png"
# Cells, in the 1024 units that `plants.uv` takes: four boughs, each 0.8 m square, with its stalk at the bottom.
BOUGHS = ((0, 512, 512, 1024), (512, 512, 1024, 1024), (0, 0, 512, 512), (512, 0, 1024, 512))
BOUGH = 0.8
# Ten dead leaves in two rows, each lying along its cell with its stalk at the bottom.
DEAD = tuple((205 * i + 4, 512 * j + 6, 205 * i + 201, 512 * j + 486) for j in range(2) for i in range(5))
# The scan is of a very dark leaf: about a twentieth of the light comes back. A leaf in a forest gives back
# nearer a tenth, so the sheets are drawn that much lighter.
LIFT = 2.3
# The scan has paler ground round each leaf. A blade's edge is cut this far inside it, so that no rim shows.
INSET = 0.68
SCAN = np.array([0.024, 0.047, 0.009])  # The scan's mean pigment along a blade, linear.
BROWNS = np.array([[0.30, 0.18, 0.08], [0.20, 0.09, 0.045], [0.12, 0.07, 0.04], [0.36, 0.24, 0.07], [0.18, 0.13, 0.08]])


def unlit(name, image=None):
    """A surface that gives out its own pigment and takes no light."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.remove(tree.nodes["Principled BSDF"])
    glow = tree.nodes.new("ShaderNodeEmission")
    colour = materials.attribute(tree, "tint")
    if image:
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        colour = materials.mix(tree, tex.outputs[0], colour, 1, "MULTIPLY")
    tree.links.new(colour, glow.inputs["Color"])
    tree.links.new(glow.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return mat


def green(rng):
    """A leaf's own green. A few are young and pale."""
    young = rng.random() < 0.12
    hue = np.array([1.3, 1.2, 0.75]) if young else np.array([0.92, 1.0, 0.82]) + rng.uniform(-0.08, 0.08, 3)
    return LIFT * hue * rng.uniform(0.72, 1.05)


def spray(leaves, wood, rng, start, heading, long, count, size):
    """A twig with a leaf on each side in turn, and one at its end. Hands back the twig's line."""
    t = np.linspace(0, 1, 7)
    bend = rng.uniform(-0.3, 0.3) * long
    path = start + np.outer(t * long, unit(heading)) + np.outer(np.sin(t * 2.2) * bend * 0.3, unit(heading + 1.571))
    wood.tube(path - 0.012 * UP, 0.0045 * (1.25 - t), [0.11, 0.085, 0.05], 5, caps=False)
    for k in range(count):
        f = (0.1 + 0.9 * (k + 0.6) / count) * 6
        p = path[int(f)] + (path[min(int(f) + 1, 6)] - path[int(f)]) * (f - int(f))
        hand = heading + (1 if k % 2 else -1) * rng.uniform(0.7, 1.25)
        blade(leaves, rng, p + 0.0015 * k * UP, hand, size * rng.uniform(0.8, 1.2))
    blade(leaves, rng, path[-1] + 0.02 * UP, heading + rng.uniform(-0.25, 0.25), size * 1.1)
    return path


def blade(leaves, rng, p, heading, long):
    broadleaf.blade(leaves, p, heading, long, rng.uniform(-0.25, 0.25), rng.uniform(-0.5, 0.5), green(rng), 9, INSET)


def whorl(leaves, rng, at, heading, size):
    """Leaflets that spread from one point like a hand, as the pachira's own do."""
    n = int(rng.integers(5, 8))
    for k in range(n):
        off = (k - (n - 1) / 2) / ((n - 1) / 2)
        blade(
            leaves, rng, at + 0.002 * k * UP, heading + off * 2.2 + rng.uniform(-0.1, 0.1), size * (1 - 0.35 * abs(off))
        )


def bough(kind, seed):
    """One bough, lying flat with its stalk at the origin and growing towards +Y."""
    rng = np.random.default_rng(seed)
    leaves, wood = Batch(), Batch()
    origin, up = np.zeros(3), math.pi / 2
    if kind == 0:
        # The end of a branch: one long twig and its side twigs.
        main = spray(leaves, wood, rng, origin, up, 0.52, 11, 0.17)
        for k, part in enumerate((0.25, 0.42, 0.58, 0.74)):
            side = up + (1 if k % 2 else -1) * rng.uniform(0.6, 0.95)
            spray(leaves, wood, rng, main[round(part * 6)], side, rng.uniform(0.2, 0.3), 6, 0.15)
    elif kind == 1:
        # Hands of leaflets at the ends of a forked twig.
        stem = np.array([origin, [0.01, 0.16, 0], [0.0, 0.3, 0]])
        wood.tube(stem - 0.012 * UP, [0.007, 0.006, 0.005], [0.11, 0.085, 0.05], 5, caps=False)
        for a, reach, size in (
            (up + 0.75, 0.3, 0.21),
            (up - 0.05, 0.36, 0.23),
            (up - 0.8, 0.28, 0.21),
            (up + 0.2, 0.08, 0.18),
        ):
            tip = stem[-1] + unit(a) * reach
            wood.tube([stem[-1] - 0.012 * UP, tip - 0.012 * UP], [0.005, 0.003], [0.11, 0.085, 0.05], 5, caps=False)
            whorl(leaves, rng, tip, a, size)
        whorl(leaves, rng, stem[1], up + 2.4, 0.16)
    elif kind == 2:
        # Two long twigs that hang, with larger leaves.
        for a in (up + 0.3, up - 0.28):
            spray(leaves, wood, rng, origin, a, 0.54, 10, 0.2)
        spray(leaves, wood, rng, origin, up, 0.3, 6, 0.17)
    else:
        # A crowd of short twigs.
        for a in np.linspace(-0.95, 0.95, 6):
            spray(leaves, wood, rng, origin, up + a + rng.uniform(-0.1, 0.1), rng.uniform(0.3, 0.52), 8, 0.15)
    return leaves, wood


def fit(batches, corner, span, margin=0.03):
    """Move and shrink a bough so that it fills its cell and stays inside it."""
    points = np.vstack([np.asarray(b.v) for b in batches if b.v])
    low, high = points[:, :2].min(0), points[:, :2].max(0)
    scale = min(1.0, (span - 2 * margin) / (high - low).max())
    shift = np.array([corner[0] + span / 2 - scale * (low[0] + high[0]) / 2, corner[1] + margin - scale * low[1], 0])
    for b in batches:
        b.v = [np.asarray(v) * [scale, scale, 1] + shift for v in b.v]


def shoot(file, span, size):
    """Photograph what lies on the ground from above, with no light: pigment and outline only."""
    scene = bpy.context.scene
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    lens = bpy.data.cameras.new("above")
    lens.type, lens.ortho_scale = "ORTHO", span
    camera = bpy.data.objects.new("above", lens)
    camera.location = (span / 2, span / 2, 5)
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.filepath = str(file)
    bpy.ops.render.render(write_still=True)
    # Give the cut-away part the colour of the leaf beside it, so that no dark rim shows when the sheet is shrunk.
    rgba = texture_mips.pixels(file)
    rgb, known = rgba[..., :3].copy(), rgba[..., 3] > 0.5
    for _ in range(32):
        total, count = np.zeros_like(rgb), np.zeros(known.shape)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            total += np.roll(rgb * known[..., None], step, axis)
            count += np.roll(known, step, axis)
        new = ~known & (count > 0)
        rgb[new] = total[new] / count[new][:, None]
        known |= new
    rgb[~known] = rgb[known].mean(0)
    pixels = np.rint(np.dstack([rgb, rgba[..., 3]]).clip(0, 1) * 255).astype(np.uint8)
    spec = oiio.ImageSpec(size, size, 4, oiio.UINT8)
    spec.attribute("oiio:UnassociatedAlpha", 1)
    image = oiio.ImageOutput.create(str(file))
    if not image.open(str(file), spec) or not image.write_image(pixels) or not image.close():
        raise ValueError(f"Cannot write {file.name}: {oiio.geterror()}")
    return float((rgba[..., 3] > 0.5).mean())


def bake(out, scene_reset):
    """Draw both sheets into `out`. `scene_reset` empties the scene before each."""
    scan = out / "sources/pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_1k.jpg"
    for sheet in (BOUGH_SHEET, DEAD_SHEET):
        scene_reset()
        leaf = unlit("leaf pigment", bpy.data.images.load(str(scan)))
        twig = unlit("twig pigment")
        leaves, wood = Batch(), Batch()
        if sheet == BOUGH_SHEET:
            for kind, cell in enumerate(BOUGHS):
                parts = bough(kind, 90 + kind)
                fit(parts, np.array(cell[:2]) / 1024 * 2 * BOUGH, BOUGH)
                for batch, part in zip((leaves, wood), parts, strict=True):
                    first = len(batch.v)
                    batch.v += part.v
                    batch.c += part.c
                    batch.uv += part.uv
                    batch.f += [tuple(i + first for i in face) for face in part.f]
            span, size = 2 * BOUGH, 2048
        else:
            rng = np.random.default_rng(97)
            span, size = 0.5, 1024
            for k, (x0, y0, x1, _) in enumerate(DEAD):
                start = np.array([(x0 + x1) / 2, y0 + 4, 0]) / 1024 * span
                # The scan's blue rises where the leaf shines. Keep that from turning a brown leaf pink.
                tint = BROWNS[k % len(BROWNS)] / SCAN * [1, 1, 0.7] * rng.uniform(0.8, 1.1)
                long = rng.uniform(0.185, 0.218)
                broadleaf.blade(
                    leaves,
                    start,
                    math.pi / 2 + rng.uniform(-0.04, 0.04),
                    long,
                    0,
                    rng.uniform(-0.5, 0.5),
                    tint,
                    12,
                    INSET,
                )
        leaves.make("leaves", leaf)
        if wood.v:
            wood.make("twigs", twig)
        cover = shoot(out / sheet, span, size)
        print(f"SHEET {sheet} covers {cover:.3f}", flush=True)


def sheet(name, file, rough):
    """A cut-out material on one of the sheets. Its name says how the exporter treats it."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = materials.material(name, rough=rough)
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(file), check_existing=True)
    base = materials.mix(tree, tex.outputs[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(base, tree.nodes["Principled BSDF"].inputs["Base Color"])
    for thin in (n for n in tree.nodes if n.type == "BSDF_TRANSLUCENT"):
        tree.links.new(base, thin.inputs[0])
    cutout(tree, tex.outputs["Alpha"])
    return mat
