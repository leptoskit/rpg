"""Efiong's cloth, cut and settled the way Dad's is.

A wrapper to the middle of the calf under a two-turn roll. Above it the same
plain indigo wraps his chest in two panels, a corner of each tied in the knot
on his right shoulder, and falls from there in deep folds. The end of it falls
from the knot over the back of that shoulder and lies on the arm. Under the
panels a plain length of sun-faded blue lies over his left shoulder, and at
the hollow of his collarbones an ochre bead hangs on a fibre cord.
"""

from itertools import pairwise

import bpy
import numpy as np
import wrap
from mathutils.bvhtree import BVHTree
from sculpt import smooth

# From the roll to the middle of his calf.
LENGTH = 0.78
# One tile of the picture is this far across the cloth from its border, and
# this far along it. No cut of the cloth is broader, so each shows its border once.
STRIP = 0.80
FRINGE = 0.019
FRINGE_TINT = 0.007
TILE = 0.20
INDIGO = (0.038, 0.039, 0.075)
CREAM = (0.80, 0.72, 0.58)
FADED = (0.150, 0.190, 0.250)
# It was dyed by hand in a vat. What the deepest of it keeps of the palest,
# and how far toward the palest most of it has come.
DEEP = (0.32, 0.29, 0.38)
USUAL = 0.28
# The one pair of cream threads along the border, as fractions of the tile
# from that edge. The fringe of the hem takes its colour from the second, at
# the texel Dad's fringe reads.
BORDER_PAIR = (0.043, 31 / 512)
# Threads to the texel, against the 2.62 radians weave.spin turns for each.
COUNT = 0.6
# The faded band ends under the indigo, this high above the ground in front and
# behind. It stops short of the hollow of his back, which it would hang clear of.
TUCK = (1.10, 1.22)
# Where it crosses the ridge of his shoulder: from beside the neck, this far out.
STOLE_INNER = 0.070
STOLE_SPAN = 0.072
# It lies square to a shoulder that falls away from the neck, so it leans in
# toward his middle as it hangs: this far for each metre of fall.
STOLE_LEAN = 0.25
# A point every warp crosses on top of the shoulder: back of the middle, and the height there.
STOLE_RIDGE = (0.015, 1.45)
# It is a broader cloth folded along its length: this many soft folds across
# it, each standing twice this far, on cloth this broad when it is opened out.
STOLE_FOLDS = 3
STOLE_FOLD_DEPTH = 0.0035
# The picture of it runs this far across one tile, edge to edge.
STOLE_TILE = 0.9
# The indigo presses it flat to him below the first of these heights. Above the
# second, where it shows, it lies as loose as it does over the shoulder.
STOLE_PRESSED = (1.24, 1.34)
STOLE_GRID = ((56, 16), (32, 6), (18, 4), (10, 3))
# Past the near level his cloth stands this far off him and off the cloth
# under it, for each level further: what his moving puts through a coarse cloth.
ROOM = 0.003
# At the two levels past the near one the wrapper hangs this much wider than
# Dad's cut leaves it, and goes this much further round him: near it is 52 cm
# across the hem and 1,456 mm round, and at those 47 cm and 1,276 mm.
LET_OUT = 1.10
LAPPED = 1.037
# The knot sits on the ridge of his right shoulder, this far from his middle.
KNOT = 0.12
# Its weight rests on him: how far above its seat the middle of it is, and how
# much it leans to the slope of his shoulder, which falls away to the outside.
# Level and higher, there was 3 to 4 cm of air under its outer side.
KNOT_RESTS = (0.002, 0.2)
# It is a loose wad, not a neat coil: how big its turns are, how much bigger
# one of them is than the one across from it, and how broad and how thick the
# bunched cloth is.
KNOT_WAD = (0.0145, 0.22, (0.0185, 0.0155))
# The top edge of each panel is its selvedge. Distances along it, and how many
# degrees off upright it runs from each: down across him from the knot, then
# nearly level round under his left arm.
NECK = (
    (0.0, 57.0),
    (0.04, 57.0),
    (0.09, 45.0),
    (0.37, 45.0),
    (0.47, 72.0),
    (0.53, 72.0),
)
# The end of each panel falls from the knot. Distances along it, and how many
# degrees off upright it runs from each: down inside the crease of his arm,
# out close under the armpit, then down his side, where the front panel laps
# over the back one down to the roll. Run further round him, the end of the
# front panel showed on his back as a flap with a corner.
SIDE = (
    (0.0, 8.0),
    (0.14, 8.0),
    (0.21, 52.0),
    (0.26, 52.0),
    (0.36, 8.0),
    (0.90, 8.0),
)
# The panels end at this height, under the roll, and the roll's own bone carries them there.
FLOOR = 0.95
# Below this height his trunk is taken as a column. Above it, as his chest and back.
RIBS = 1.19
# The roll that holds the panels, as wrap.belt winds it: how far it stands
# from its middle at his sides and before and behind him, how far forward its
# middle is, and the heights it lies between.
ROLL = ((0.150, 0.111), -0.022, (0.955, 1.07))
# Each panel is woven on him with this many crossings along its top edge.
WOVEN = 48
# One panel at each distance: ribs that leave the knot, this many to a pleat
# from the top edge round to the end, and rings across them.
PLEAT_RIBS = (8, 5, 2, 2)
PANEL_RINGS = (26, 13, 7, 4)
# The rings lie closest at the knot, where the cloth is gathered: this share
# of them in even steps, and the rest in steps that grow. The first is this
# far from the corner, under the knot.
CLOSE = 0.45
START = 0.035
# The panels end this far under the top edge of the roll.
TUCKED = 0.015
# The panels are measured lying this far off his skin, on a surface faired at this step.
REST = 0.008
FAIR = 0.01
# The bones of his trunk. Cloth that lies on him goes where the skin under it goes.
TRUNK = (
    "pelvis",
    "spine_01",
    "spine_02",
    "spine_03",
    "neck_01",
    "clavicle_l",
    "clavicle_r",
)
# The knot gathers each panel into this many pleats, which open into deep
# folds as they fall across him. The first lies under the border and carries
# its cream threads: it is this many degrees of the cloth broad at the knot,
# and the others share the rest of the corner. How deep they stand, and no
# deeper than this share of the breadth each has where it is. Each rises to
# its crest over this share of its breadth and falls to the next crease over
# the rest, and where it runs across him it sags over the fold below by this
# share of its depth, and by no more than this share of the way to the
# crease it falls to: past that it folds over the valley in a pocket at every
# ring, and each pocket shows as a black dash. At the roll
# they keep this share of their depth, from this height up to that one, or he
# has a paunch from the side. A distance too far to show them keeps none, and
# stands the cloth this share of their depth off him.
FOLDS = 5
FOLD_FIRST = 14.0
FOLD_DEPTH = 0.048
FOLD_STEEP = 0.70
FOLD_CREST = 2 / 3
FOLD_VALLEY = 1.5
FOLD_SAG = 0.55
FOLD_LEAN = 0.6
FOLD_WAIST = (0.45, 1.10, 1.30)
FOLD_KEPT = (1.0, 1.0, 0.0, 0.0)
FOLD_MEAN = 0.45
# No two pleats are alike. Each crease but the border's lies up to this share
# of a pleat's breadth to either side, each pleat stands at least this share
# of the full depth, and about this share of them fade to this much of
# their depth as they fall.
FOLD_STRAY = 0.28
FOLD_LEAST = 0.8
FOLD_SHORT = (0.2, 0.6)
# The end of each panel, round his right arm, is no cut line on his ribs. From
# the knot down to his armpit it hangs this far off him, and its edge rolls
# under: this far back into the cloth, and this far down towards him. The
# pleat beside it is whole above the second of these heights and gone by the
# first, so it dies away down his side and does not end in a point at his
# armpit.
ARMHOLE = (0.016, 0.006, 0.010)
ARMHOLE_PLEAT = (1.22, 1.36)
# The end of the back panel falls from the knot over the back of his right
# shoulder, and lies on the back and the outside of that arm to the
# elbow, as the drawing has it. The bones of the arm above the elbow, and how
# many degrees the arm has turned about itself, from the pose it is bound
# in, as he stands in `idle` (measured from the clip). From where to where
# round the arm the cloth lies as he stands, in degrees from the outside of
# the arm towards its back, and the same where it has just left the knot.
# Along the arm from the joint of his shoulder: where the cloth has come out
# of the knot's bunch, where it is as broad as it gets, and where it ends at
# its front edge, at its longest (which is this share of the way across it),
# and at its inner edge. How far off his skin it lies at the top and at its
# end. Then its crossings round and along at each distance, the rows that
# bring it out of the knot, its folds, how deep they stand at the top and at
# the end, and how far each laps over the next there (above 1 it folds back
# on itself).
ARM = ("upperarm_r", "upperarm_twist_01_r")
ARM_TWISTS = -33.0
CAPE_ROUND = ((-5.0, 92.0), (15.0, 68.0))
CAPE_ALONG = (0.005, 0.12, 0.214, 0.263, 0.228)
CAPE_LONGEST = 0.6
CAPE_ROOM = (0.008, 0.006)
CAPE_GRID = ((30, 24), (9, 10), (5, 6), (3, 4))
CAPE_NECK = (4, 3, 2, 1)
CAPE_FOLDS = (3, 3, 0, 0)
CAPE_FOLD_DEPTH = (0.005, 0.009)
CAPE_LAPS = (0.7, 0.45)
# His bead: how high it hangs at the hollow of his collarbones and how far to
# his left of the middle, its size, and its ochre. Its cord: how high it lies
# at the sides and the back of his neck, how thick it is, and the two browns
# of its twisted fibre. The colours are what the dye of dyed() must be over
# the cream of the fringe.
BEAD = (1.432, 0.006)
BEAD_SIZE = 0.008
BEAD_OCHRE = (0.96, 0.56, 0.05)
CORD = (1.487, 1.486)
CORD_SIZE = 0.0017
CORD_FIBRE = ((0.05, 0.032, 0.02), (0.085, 0.055, 0.034))
CORD_GRID = ((64, 4), (32, 3), (16, 3), None)
BEAD_GRID = ((8, 5), (6, 4), (4, 3), None)
# The knot draws the fan of cloth under it in to this share of its spread, and
# lets it out again over this distance.
GATHER = (0.55, 0.22)
# Where in the picture of the indigo's light a piece that is not cut from the
# wrapper reads its own.
LIT = (0.5, 0.85)


def paint(name, rgb, path, alpha=None):
    """Save one tile, first row at the bottom, and return its image."""
    rows, cols = rgb.shape[:2]
    tex = bpy.data.images.new(name, cols, rows, alpha=alpha is not None)
    if alpha is None:
        alpha = np.ones((rows, cols))
    tex.pixels.foreach_set(np.dstack((np.clip(rgb, 0, 1), alpha)).astype("f").ravel())
    tex.filepath_raw = str(path)
    tex.file_format = "PNG"
    tex.save()
    return tex


def cloth(name, colour, tex, *, masked=False):
    """Dry handwoven cotton: no sheen of its own, and very little shine."""
    from studio import simple

    material = simple(name, colour, 0.92)
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    shader.inputs["Sheen Weight"].default_value = 0.0
    shader.inputs["Specular IOR Level"].default_value = 0.15
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = tex
    tree.links.new(image.outputs[0], shader.inputs["Base Color"])
    if masked:
        cut = tree.nodes.new("ShaderNodeMath")
        cut.operation = "GREATER_THAN"
        cut.inputs[1].default_value = 0.42
        tree.links.new(image.outputs[1], cut.inputs[0])
        tree.links.new(cut.outputs[0], shader.inputs["Alpha"])
    return material


def yarns(rows, cols, rng):
    """Where each warp and pick runs, a little off the straight, and how each pick took.

    Counted in threads as weave.spin counts them. A pair of picks is four
    texels here, so the half-size copy of the picture still holds them and
    they cannot beat against it into bands.
    """
    row, col = np.mgrid[:rows, :cols].astype("f")
    pick = row + 1.35 * np.sin(col / 94) + 0.62 * np.sin(col / 35 + row / 79)
    pick += 0.48 * rng.standard_normal(row.shape, dtype="f")
    warp = col + 0.74 * np.sin(row / 37 + col / 45)
    # Every pick takes the dye nearly alike. A pick that stood out would run
    # across the cloth as a line and show every pleat it crosses as a zigzag.
    yarn = 0.5 + 0.16 * (rng.random((rows, 1), dtype="f") - 0.5)
    return row, col, warp * COUNT, pick * COUNT, yarn


def cotton(out, level):
    """Plain deep indigo, with one pair of cream threads along its border."""
    import weave

    rows, cols = 512, 2048
    rng = np.random.default_rng(1707)
    _, _, warp, pick, yarn = yarns(rows, cols, rng)
    # The picture is the cloth at its palest. dyed() deepens it point by point.
    deep = np.array(DEEP)
    pale = np.array(INDIGO) / (deep + (1 - deep) * USUAL)
    rgb = np.full((rows, cols, 3), pale, dtype="f")
    # Each hank takes the vat differently, and the warp is wound from many:
    # streaks up the warp a finger wide, finer ones in them, and faint bands across.
    hank = rng.standard_normal((1, cols // 64), dtype="f").repeat(64, 1)
    hank = (hank + np.roll(hank, 21, 1) + np.roll(hank, -21, 1)) / 3
    streak = rng.standard_normal((1, cols // 8), dtype="f").repeat(8, 1)
    band = rng.standard_normal((rows // 4, 1), dtype="f").repeat(4, 0)
    rgb *= (1 + 0.09 * hank + 0.045 * streak + 0.018 * band)[:, :, None]
    # The picks cross the pale warps one over, one under, and never quite hide them.
    under = np.sin(pick * 2.62 + np.pi * np.floor(warp / 2.88)) > 0
    across = warp / COUNT / cols
    for centre in BORDER_PAIR:
        edge = smooth(5.5, 2.5, abs(across - centre) * cols)
        rgb += (edge * (0.62 + 0.32 * under))[:, :, None] * (np.array(CREAM) - rgb)
    # Few undyed flecks: a fleck is as broad as a thread, and these threads are broad.
    weave.spin(rgb, warp, pick, yarn - 0.18, rng)
    # The roots of the fringe read this one place on the second pale warp.
    column = round(BORDER_PAIR[1] * cols)
    rgb[24:34, column - 5 : column + 5] = CREAM
    alpha = None
    if level in (1, 2):
        # The last warp continues past u=0 into the unused end of the tile.
        # 63 tufts per 20 cm match the 488 bundles on the near cut.
        alpha = np.ones((rows, cols))
        width = round(FRINGE / STRIP * cols)
        along = np.arange(width)[::-1] / width
        across = np.arange(rows)[:, None] * 63 / rows
        tilt = rng.uniform(-0.45, 0.45, (63, 1))
        length = rng.uniform(0.59, 1, (63, 1))
        bundle = np.floor(across).astype(int).ravel()
        # Break up the roots as well as the tips or the mip reads as
        # another continuous cream stripe at the first switch.
        spacing = rng.uniform(0.6, 1.15, (21, 1))
        gap = abs(across % 1 - 0.5 + tilt[bundle] * along)
        alpha[:, -width:] = (gap < (0.36 - 0.19 * along) * spacing[bundle // 3]) & (
            along < length[bundle]
        )
        rgb[:, -width:] = CREAM
    elif level == 3:
        # At 20 m even the full strip is under two pixels at 1080p.
        # Average the cream yarn into the last few millimetres of indigo.
        edge = rgb[:, -round(FRINGE_TINT / STRIP * cols) :]
        edge += 0.55 * (np.array(CREAM) - edge)
    tex = paint("Indigo cloth", rgb, out / "efiong_indigo.png", alpha)
    return cloth("Indigo cotton", (0.020, 0.022, 0.056), tex, masked=alpha is not None)


def cloud(points, grain, rng):
    """A slow unevenness through space, between -1 and 1, that changes over about grain metres."""
    lattice = rng.random((24, 24, 24))
    p = np.asarray(points) / grain
    cell = np.floor(p).astype(int)
    t = p - cell
    t = t * t * (3 - 2 * t)
    value = 0
    for corner in np.ndindex(2, 2, 2):
        i, j, k = ((cell + corner) % 24).T
        weight = np.prod(np.where(corner, t, 1 - t), axis=1)
        value = value + weight * lattice[i, j, k]
    return 2 * value - 1


def dyed(sheet, material):
    """Give every point of the indigo its depth of dye.

    The vat left it deeper in some places than others. Wear and the sun have
    paled the ridges of its folds, its edges, and most of all its hem. The
    engine multiplies this into the picture of the cloth, as the shader does here.
    """
    from mathutils.kdtree import KDTree

    mesh = sheet.data
    count = len(mesh.vertices)
    place = np.empty((count, 3), dtype="f")
    normal = np.empty((count, 3), dtype="f")
    mesh.vertices.foreach_get("co", place.ravel())
    mesh.vertices.foreach_get("normal", normal.ravel())
    ends = np.empty((len(mesh.edges), 2), dtype=np.int32)
    mesh.edges.foreach_get("vertices", ends.ravel())

    def evened(value):
        total, number = value.copy(), np.ones(count)
        for a, b in (ends.T, ends.T[::-1]):
            np.add.at(total, a, value[b])
            np.add.at(number, a, 1)
        return total / (number if value.ndim == 1 else number[:, None])

    # How sharply the cloth turns outward at each point, for each metre.
    span = np.zeros(count)
    for a, b in (ends.T, ends.T[::-1]):
        np.add.at(span, a, np.linalg.norm(place[a] - place[b], axis=1))
    links = np.bincount(ends.ravel(), minlength=count).clip(1)
    span = (span / links).clip(0.002)
    around = (evened(place) * (links + 1)[:, None] - place) / links[:, None]
    proud = ((place - around) * normal).sum(1)
    # His chest is round too. Only a fold turns as sharply as this.
    ridge = smooth(14, 45, 2 * proud / span**2)
    for _ in range(2):
        ridge = evened(ridge)
    # What outfit() and tied() marked: the knot and the roll, which are all
    # turns, and how far up a fold of the panels each of their points stands.
    marks = {}
    for name in ("Turns", "Fold"):
        marks[name] = np.zeros(count, dtype="f")
        if name in mesh.attributes:
            mesh.attributes[name].data.foreach_get("value", marks[name])
            mesh.attributes.remove(mesh.attributes[name])
    turns, fold = marks["Turns"], marks["Fold"]
    rng = np.random.default_rng(1709)
    # A turn has worn in patches, and the crest of a fold all along it.
    patches = 0.5 * smooth(0.0, 0.6, cloud(place, 0.035, rng))
    ridge = np.maximum(turns * patches + (1 - turns) * ridge, fold**4)
    # How far each point is from an edge of the cloth.
    used = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("edge_index", used)
    free = np.unique(ends[np.bincount(used, minlength=len(ends)) == 1])
    # His bead and its cord are not cloth, and bring their own colours.
    tint = np.zeros((count, 3), dtype="f")
    if "Tint" in mesh.attributes:
        mesh.attributes["Tint"].data.foreach_get("vector", tint.ravel())
        mesh.attributes.remove(mesh.attributes["Tint"])
    free = free[~tint[free].any(1)]
    tree = KDTree(len(free))
    for index in free:
        tree.insert(place[index], int(index))
    tree.balance()
    away = np.array([tree.find(p)[2] for p in place])
    edge = smooth(0.03, 0.006, away) * (1 - turns)
    hem = smooth(0.07, 0.005, away) * smooth(0.50, 0.40, place[:, 2])
    vat = np.clip(1.7 * cloud(place, 0.21, rng) + 0.7 * cloud(place, 0.06, rng), -1, 1)
    pale = np.clip(USUAL + 0.42 * vat + 0.42 * ridge + 0.3 * edge + 0.45 * hem, 0, 1)
    deep = np.array(DEEP)
    rgb = deep + (1 - deep) * pale[:, None]
    # The fringe is undyed yarn.
    uv = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
    corner = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", corner)
    fringe = corner[np.all(uv == np.array([31 / 512, 29 / 512], dtype="f"), axis=1)]
    rgb[fringe] = 1
    # They read the same pale place of the picture as the fringe.
    rgb[tint.any(1)] = tint[tint.any(1)]
    cloth = np.ones(count, dtype=bool)
    cloth[fringe] = False
    print(
        "Dyed",
        int(cloth.sum()),
        "points: how pale at the 5th, 50th and 95th of a hundred",
        np.percentile(pale[cloth], [5, 50, 95]).round(2).tolist(),
        "folds",
        round(float((ridge[cloth] > 0.5).mean()), 2),
        "edges",
        round(float((edge[cloth] > 0.5).mean()), 2),
        "hem",
        round(float((hem[cloth] > 0.5).mean()), 2),
        flush=True,
    )
    paint = mesh.color_attributes.new("Dye", "FLOAT_COLOR", "POINT")
    paint.data.foreach_set(
        "color", np.column_stack((rgb, np.ones(count))).astype("f").ravel()
    )
    mesh.color_attributes.active_color = paint
    tree = material.node_tree
    shader = tree.nodes["Principled BSDF"]
    if any(node.bl_idname == "ShaderNodeVertexColor" for node in tree.nodes):
        return
    picture = shader.inputs["Base Color"].links[0].from_socket
    depth = tree.nodes.new("ShaderNodeVertexColor")
    depth.layer_name = paint.name
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs[0].default_value = 1
    tree.links.new(picture, mix.inputs[6])
    tree.links.new(depth.outputs["Color"], mix.inputs[7])
    tree.links.new(mix.outputs[2], shader.inputs["Base Color"])


def faded(out):
    """Plain cotton that was indigo once, with years of sun on one shoulder."""
    import weave

    n = 512
    rng = np.random.default_rng(1708)
    row, col, warp, pick, yarn = yarns(n, n, rng)
    rgb = np.full((n, n, 3), FADED, dtype="f")
    # The sun takes most from the ridges of the folds it has always been worn
    # in, which band() stands at these places across it.
    turn = 2 * np.pi / n
    across = col / (STOLE_TILE * n)
    ridge = 0.5 - 0.5 * np.cos(2 * np.pi * STOLE_FOLDS * across)
    ridge *= 0.75 + 0.25 * np.sin(turn * row + 5 * across)
    pale = np.array([0.40, 0.44, 0.47])
    rgb += (0.30 * ridge)[:, :, None] * (pale - rgb)
    # Its edges have frayed and gone paler still, here more and there less.
    rim = np.minimum(across, 1 - across) * STOLE_TILE * 0.12
    worn = smooth(0.011, 0.002, rim) * (0.6 + 0.4 * np.sin(3 * turn * row + 2.0))
    rgb += (0.55 * worn)[:, :, None] * (pale - rgb)
    streak = rng.standard_normal((1, n // 8), dtype="f").repeat(8, 1)
    band = rng.standard_normal((n // 4, 1), dtype="f").repeat(4, 0)
    rgb *= (1 + 0.06 * streak + 0.045 * band)[:, :, None]
    weave.spin(rgb, warp, pick, yarn, rng)
    tex = paint("Faded plain weave", rgb, out / "efiong_faded.png")
    return cloth("Faded cotton", (0.08, 0.11, 0.17), tex)


def support(sc, o):
    """His trunk and legs in the bind pose, whole, for the cotton to rest on."""
    import bmesh

    body = o.copy()
    body.data = o.data.copy()
    body.name = "Cloth support"
    sc.collection.objects.link(body)
    body.parent = None
    body.modifiers.clear()
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.delete(
        bm,
        geom=[v for v in bm.verts if v.co.z > 1.54 or abs(v.co.x) > 0.37],
        context="VERTS",
    )
    bm.to_mesh(body.data)
    bm.free()
    return body


def surface(obj):
    return BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())


def taut(y, z):
    """The upper outline of a section: the course a taut thread takes over it."""
    hull = []
    for p in zip(y, z, strict=True):
        while len(hull) > 1:
            (ay, az), (by, bz) = hull[-2], hull[-1]
            if (by - ay) * (p[1] - az) - (bz - az) * (p[0] - ay) < 0:
                break
            hull.pop()
        hull.append(p)
    return np.array(hull)


def course(tree, x, stations, folds, body=0.004):
    """One warp's way over his left shoulder, hem to hem.

    It stays in an upright plane that leans in toward his middle as it falls
    and crosses the ridge at x. folds is how far a fold lifts it at each of
    the stations, which are distances from the ridge, and body how far the
    layers under it hold it off him where nothing presses it. Returns its
    points and their own distances from the ridge.
    """
    from mathutils import Vector

    slope = float(np.hypot(1, STOLE_LEAN))
    up = Vector((STOLE_LEAN, 0, 1)) / slope
    ridge_y, ridge_z = STOLE_RIDGE

    def place(y, q):
        z = q / slope
        return Vector((x + (z - ridge_z) * STOLE_LEAN, y, z))

    # Look down the plane from under his jaw. Height is measured along the plane.
    y = np.linspace(-0.21, 0.21, 421)
    q = np.full(len(y), -np.inf)
    for i, v in enumerate(y):
        hit = tree.ray_cast(place(v, 1.55 * slope), -up, 0.6)[0]
        if hit is not None:
            q[i] = hit.z * slope
    front, back = (hem * slope for hem in TUCK)
    held = q > front
    hull = taut(y[held], q[held])
    line = np.vstack(([hull[0, 0], front], hull, [hull[-1, 0], back]))
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    s = np.arange(0, along[-1], 0.002)
    p = np.stack([np.interp(s, along, line[:, k]) for k in range(2)], 1)

    def soften(passes):
        for _ in range(passes):
            p[1:-1] += 0.5 * (p[:-2] + p[2:] - 2 * p[1:-1])

    def outward():
        tangent = np.gradient(p, axis=0)
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        return np.stack((-tangent[:, 1], tangent[:, 0]), 1)

    # Cloth turns a corner in a curve.
    soften(12)

    def crossing():
        i = np.flatnonzero(np.diff(np.sign(p[:, 0] - ridge_y)) > 0)[0]
        return s[i]

    loose = smooth(*STOLE_PRESSED, p[:, 1] / slope)
    room = 0.002 + loose * (body + np.interp(s - crossing(), stations, folds))
    p += outward() * room[:, None]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return np.array([place(*point)[:] for point in p]), s - crossing()


def band(tree, rows, cols, folds):
    """Every crossing of the faded band, and the flat cloth it is cut from.

    It is a broader cloth folded along its length, so it lies in soft folds,
    as deep as folds allows, with both edges turned under. Each warp takes
    its own course over the shoulder, and all are one length, measured both
    ways from the ridge.
    """
    u = np.linspace(0, 1, cols)
    across = STOLE_INNER + STOLE_SPAN * u
    crest = folds * STOLE_FOLD_DEPTH * (1 - np.cos(2 * np.pi * STOLE_FOLDS * u))
    # The layers folded under hold all of it off him but its two edges.
    body = 0.004 * smooth(0.0, 0.12, np.minimum(u, 1 - u))
    t = np.array([-1.0, 1.0])
    for _ in range(2):
        lines = [
            course(tree, x, t, np.full(len(t), crest[k]), body[k])
            for k, x in enumerate(across)
        ]
        front = min(-s[0] for _, s in lines)
        back = min(s[-1] for _, s in lines)
        t = np.linspace(-front, back, rows)
        grid = np.stack(
            [
                np.stack([np.interp(t, s, p[:, k]) for k in range(3)], 1)
                for p, s in lines
            ],
            1,
        )
    # Where the indigo presses the folds flat the cloth lies narrower, as if cut so.
    weft = np.linalg.norm(np.diff(grid, axis=1), axis=2)
    span = np.concatenate((np.zeros((rows, 1)), np.cumsum(weft, axis=1)), 1)
    span += (np.median(span[:, -1]) - span[:, -1:]) / 2
    flat = np.stack(np.broadcast_arrays(span, (t + front)[:, None]), 2)
    return grid, flat.copy()


def lay(tree, grid, flat, room=0.004, beneath=None):
    """Bring every thread to its length without letting the cloth into the skin.

    room is how far off him it keeps, for all of it or for each crossing.
    beneath is a cloth already on him that this one lies over. Returns the
    least room left under it.
    """
    import thread_length
    from mathutils import Vector

    rooms = np.broadcast_to(room, grid.shape[:2]).ravel()

    def clear(short):
        least = np.inf
        for p, keep in zip(grid.reshape(-1, 3), rooms, strict=True):
            hit, normal, _, _ = tree.find_nearest(Vector(p), 0.05)
            if hit is None:
                continue
            off = (Vector(p) - hit).dot(normal)
            least = min(least, off)
            if off < keep - short:
                p[:] = hit + normal * (keep - short + 0.0005)
            if beneath is None:
                continue
            under = beneath.find_nearest(Vector(p), 0.02)[0]
            if under is None:
                continue
            apart = Vector(p) - under
            above = apart.dot(normal)
            # Only where it lies over the other cloth, not beside its edge.
            if above < 0.004 and (apart - above * normal).length < 0.008:
                p[:] = Vector(p) + (0.0045 - above) * normal
        return least

    for _ in range(6):
        clear(0)
        thread_length.constrain(grid, flat)
    return clear(0.0015)


def stole(body, material, level):
    """A plain band over his left shoulder, from the ribs in front to the ribs behind.

    Both ends stop a hand above the roll, where the indigo hides them.
    """
    import thread_length

    rows, cols = (n + 1 for n in STOLE_GRID[level])
    tree = surface(body)
    grid, flat = band(tree, rows, cols, (1.0, 0.6, 0.0, 0.0)[level])
    least = lay(
        tree, grid, flat, 0.0015 + 0.0025 * smooth(*STOLE_PRESSED, grid[..., 2])
    )
    length = float(flat[-1, -1, 1])
    width = float(np.median(flat[:, -1, 0] - flat[:, 0, 0]))
    print(
        f"Faded band {width:.3f} by {length:.3f} m, strain",
        *[round(float(abs(k).max()), 4) for k in thread_length.strain(grid, flat)],
        f"least room {1000 * least:.1f} mm",
        flush=True,
    )
    # Edge to edge of its picture across, whatever breadth it lies at.
    part = np.stack(
        np.broadcast_arrays(np.linspace(0, 1, cols), flat[:, :1, 1] / length), 2
    )
    sheet = wrap.panel(
        "Faded cloth", grid, part * [STOLE_TILE, length / 0.12], material
    )
    # Blender numbers a second mesh of the same name. The file should not.
    sheet.name = sheet.data.name = "Faded cloth"
    mesh = sheet.data
    spread = (0.01 + 0.98 * part).reshape(-1, 2)
    mesh.uv_layers.new(name="Drape").data.foreach_set(
        "uv", spread[[loop.vertex_index for loop in mesh.loops]].astype("f").ravel()
    )
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    return sheet


def hull(points):
    """The outline a cloth drawn round these points takes, anticlockwise and closed."""
    points = sorted(map(tuple, points))

    def half(run):
        out = []
        for q in run:
            while (
                len(out) > 1
                and (
                    (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1])
                    - (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0])
                )
                <= 0
            ):
                out.pop()
            out.append(q)
        return out[:-1]

    ring = half(points) + half(points[::-1])
    return np.array([*ring, ring[0]])


def spaced(line, step=0.002):
    """The same line in even steps, and how far along it each one is."""
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    s = np.arange(0, along[-1], step)
    return np.stack([np.interp(s, along, line[:, k]) for k in range(2)], 1), s


def section(tree, x, facing, cap):
    """A taut thread over him in the upright plane at x, on his front (-1) or back (1).

    It lies REST off his skin, and stops at cap, the root of his neck. Returns
    points along it in even steps from the height of his ribs, up his chest
    and over his shoulder: each one's distance out from his middle and its
    height. Then how far along it the ridge of the shoulder is.
    """
    from mathutils import Vector

    centre = Vector((x, 0.02, RIBS))
    found = []
    # From level before him, up over the shoulder and a little way down behind.
    for angle in np.radians(np.arange(90.0, -32.0, -1.5)):
        way = Vector((0, facing * np.sin(angle), np.cos(angle)))
        hit = tree.ray_cast(centre + 0.6 * way, -way, 0.6)[0]
        if hit is not None and hit.z < cap:
            found.append((facing * hit.y, hit.z))
    if len(found) < 12:
        raise ValueError(f"No chest to lay the cloth on at {x:.3f}")
    line = taut(*np.array(sorted(found)).T)[::-1]
    if line[0, 1] > RIBS + 0.001:
        # Below the fullest of his chest the thread hangs free.
        line = np.vstack(([line[0, 0], RIBS], line))
    thread, _ = spaced(line, 0.004)
    # Cloth turns a corner in a curve.
    for _ in range(10):
        thread[1:-1] += 0.5 * (thread[:-2] + thread[2:] - 2 * thread[1:-1])
    way = np.gradient(thread, axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    # A quarter turn from the way the thread runs is the way out from him.
    thread, along = spaced(thread + REST * np.stack((way[:, 1], -way[:, 0]), 1), 0.004)
    return thread, float(along[thread[:, 1].argmax()])


def opened(tree, facing):
    """His chest or his back opened flat: what a cloth laid on that face of him lies on.

    Returns a function and the height of the knot. The function takes a
    distance toward his right side from his middle, a distance up the cloth
    from the height of his ribs, and how far off his skin to lie, and gives
    the place on him. Round his trunk the cloth bridges the hollows, as a
    wrap drawn round him does.
    """
    from mathutils import Vector

    crown = tree.ray_cast(Vector((-KNOT, 0.02, 1.62)), Vector((0, 0, -1)))[0]
    across = np.linspace(-0.16, 0.16, 33)
    steps = np.arange(0, 0.46, 0.004)
    threads, ridges = [], []
    for x in -across:
        thread, ridge = section(tree, x, facing, crown.z + 0.02)
        # Past its end the thread goes on the way it was going.
        more = thread[-1] + np.outer(np.arange(1, len(steps)), thread[-1] - thread[-2])
        threads.append(np.vstack((thread, more))[: len(steps)])
        ridges.append(ridge)
    threads, ridges = np.array(threads), np.array(ridges)
    # A cloth does not follow the step at the edge of the faded band. It
    # bridges from one section to the next.
    for _ in range(3):
        threads[1:-1] += 0.5 * (threads[:-2] + threads[2:] - 2 * threads[1:-1])
        ridges[1:-1] += 0.5 * (ridges[:-2] + ridges[2:] - 2 * ridges[1:-1])
    top = RIBS + float(np.interp(KNOT, across, ridges))

    # Round the column of his trunk, by the distance round it at each height.
    heights = np.arange(FLOOR - 0.06, 1.2351, 0.02)
    girth = np.arange(-0.40, 0.4001, 0.002)
    turns = np.radians(np.arange(0.0, 360.0, 2.0))
    ways = np.stack((np.cos(turns), np.sin(turns)), 1)
    reach = np.empty((len(heights), len(turns)))
    for row, z in zip(reach, heights, strict=True):
        for k, way_out in enumerate(ways):
            hit = tree.ray_cast((0, -0.009, z), (*way_out, 0), 0.4)[0]
            if hit is None:
                raise ValueError(f"No trunk to wrap at {z:.2f}")
            row[k] = (hit.x**2 + (hit.y + 0.009) ** 2) ** 0.5
    # The roll holds the panels out to itself, less the room two of them
    # need, and draws them in to his waist.
    (wide, deep), forward, (low, high) = ROLL
    held = (heights > low) & (heights < high)
    below = np.flatnonzero(heights <= low)
    above = np.flatnonzero(heights > heights[held][-1] - 0.001)
    for k, (sideways, behind) in enumerate(ways):
        # Where a line from his middle this way leaves the roll.
        a = (sideways / wide) ** 2 + (behind / deep) ** 2
        b = behind * (-0.009 - forward) / deep**2
        c = ((-0.009 - forward) / deep) ** 2 - 1
        out = (-b + (b * b - a * c) ** 0.5) / a
        reach[held, k] = np.maximum(reach[held, k], out - 0.016 - REST)
        # Under the roll nothing of them shows, and they do not go out over his seat.
        reach[below, k] = reach[below[-1] + 1, k]
        # From under his arms to the roll the cloth hangs taut. It does not
        # follow him into the small of his back or the hollow of his waist.
        line = taut(heights[above], reach[above, k])
        reach[above, k] = np.interp(heights[above], *line.T)
    # Nor does it show the step where the wrapper's waist begins.
    for _ in range(2):
        reach[1:-1] += 0.25 * (reach[:-2] + reach[2:] - 2 * reach[1:-1])
    rings = []
    for row in reach:
        ring = hull((row + REST)[:, None] * ways - [0, 0.009])
        # Twice round, so that a distance either way from his middle is on it.
        line, along = spaced(np.vstack((ring, ring[1:])))
        # The line runs along his front toward his left, and back along his
        # back toward his right. His middle on this face is where it crosses.
        x = line[:, 0]
        at = np.flatnonzero(
            (np.sign(x[1:]) != np.sign(x[:-1]))
            & (facing * (x[1:] - x[:-1]) < 0)
            & (along[1:] > 0.4)
        )[0]
        middle = along[at] + 0.002 * x[at] / (x[at] - x[at + 1])
        rings.append(
            np.stack(
                [
                    np.interp(middle + facing * girth, along, line[:, k])
                    for k in range(2)
                ],
                1,
            )
        )
    rings = np.array(rings)

    def rough(right, up):
        k = np.clip((min(up, 1.235) - heights[0]) / 0.02, 0, len(heights) - 1.001)
        g = np.clip((right - girth[0]) / 0.002, 0, len(girth) - 1.001)
        low, at = int(k), int(g)
        fk, fg = k - low, g - at
        xy = (1 - fk) * ((1 - fg) * rings[low, at] + fg * rings[low, at + 1]) + fk * (
            (1 - fg) * rings[low + 1, at] + fg * rings[low + 1, at + 1]
        )
        column = np.array((*xy, up))
        # His sides are column all the way up under his arms.
        chest = smooth(RIBS, RIBS + 0.10, up) * smooth(0.165, 0.115, abs(right))
        if not chest:
            return column
        i = np.clip((right - across[0]) / 0.01, 0, len(across) - 1.001)
        j = np.clip((up - RIBS) / 0.004, 0, len(steps) - 1.001)
        a, b = int(i), int(j)
        fi, fj = i - a, j - b
        forward, z = (1 - fi) * (
            (1 - fj) * threads[a, b] + fj * threads[a, b + 1]
        ) + fi * ((1 - fj) * threads[a + 1, b] + fj * threads[a + 1, b + 1])
        wall = np.array((-right, facing * forward, z))
        return column + chest * (wall - column)

    # One faired surface from the two, a step of FAIR between its places. A
    # cloth does not turn a corner where his chest becomes his side, and a
    # weave shows every small one that it is laid over.
    rights = np.arange(-0.39, 0.3901, FAIR)
    ups = np.arange(heights[0] - 0.03, top + 3.5 * FAIR, FAIR)
    faired = np.array([[rough(right, up) for right in rights] for up in ups])

    def fair():
        faired[1:-1, 1:-1] += 0.5 * (
            0.25
            * (
                faired[:-2, 1:-1]
                + faired[2:, 1:-1]
                + faired[1:-1, :-2]
                + faired[1:-1, 2:]
            )
            - faired[1:-1, 1:-1]
        )

    for _ in range(10):
        fair()
        for q in faired.reshape(-1, 3):
            hit, normal, _, _ = tree.find_nearest(Vector(q), 0.06)
            if hit is not None and (Vector(q) - hit).dot(normal) < REST:
                q[:] = hit + REST * normal
    for _ in range(4):
        fair()
    out = facing * np.cross(np.gradient(faired, axis=1), np.gradient(faired, axis=0))
    out /= np.linalg.norm(out, axis=2, keepdims=True)
    faired = np.concatenate((faired, out), 2)

    def curve(t):
        """How much of each of four places in a row a point between the middle two takes."""
        return np.array(
            (
                ((2 - t) * t - 1) * t / 2,
                ((3 * t - 5) * t * t + 2) / 2,
                ((4 - 3 * t) * t + 1) * t / 2,
                (t - 1) * t * t / 2,
            )
        )

    def place(right, up, room):
        i = np.clip((right - rights[0]) / FAIR, 1, len(rights) - 2.001)
        j = np.clip((up - ups[0]) / FAIR, 1, len(ups) - 2.001)
        a, b = int(i), int(j)
        found = curve(j - b) @ (curve(i - a) @ faired[b - 1 : b + 3, a - 1 : a + 3])
        return found[:3] + (room - REST) * found[3:] / np.linalg.norm(found[3:])

    return place, top


def edge(course, top, side):
    """The course of one edge of a panel on his opened chest, by the distance along it.

    side is 1 for the end, which swings toward his right, and -1 for the
    top edge, which runs toward his left.
    """
    along = np.arange(0, 1.0, 0.002)
    stations, degrees = np.array(course).T
    swing = np.radians(np.interp(along, stations, degrees))
    out = np.r_[0, np.cumsum(np.sin(swing))[:-1]] * 0.002
    drop = np.r_[0, np.cumsum(np.cos(swing))[:-1]] * 0.002
    return lambda far: np.array(
        (KNOT + side * np.interp(far, along, out), top - np.interp(far, along, drop))
    )


def woven(place, top, room):
    """One panel as a weave lies on him: every crossing one pitch from the next.

    The top edge is the first warp and the end is the first weft. Both leave
    the knot, and every other crossing is where its warp and its weft meet at
    their lengths, so the cloth takes his shape by the slant of its threads,
    as a weave does. room gives how far off him a place on his opened chest
    lies. Returns where each crossing is on him and on his opened chest, down
    each weft until it is under the roll, and the pitch.
    """
    cols = WOVEN
    pitch = NECK[-1][0] / cols
    rows = int(0.76 / pitch)

    def at(chart):
        return place(chart[0], chart[1], float(room(chart[0], chart[1])))

    def along(course, last, far):
        """The next crossing on an edge that runs the given course."""
        step = pitch
        for _ in range(20):
            chart = course(far + step)
            gap = np.linalg.norm(at(chart) - last)
            if abs(gap - pitch) < 2e-6:
                return chart, far + step
            step *= pitch / gap
        raise ValueError(f"An edge of the weave will not step on from {last}")

    charts = np.full((rows + 1, cols + 1, 2), np.nan)
    points = np.full((rows + 1, cols + 1, 3), np.nan)
    charts[0, 0] = KNOT, top
    points[0, 0] = at(charts[0, 0])
    neck, far = edge(NECK, top, -1), 0.0
    for i in range(1, cols + 1):
        charts[0, i], far = along(neck, points[0, i - 1], far)
        points[0, i] = at(charts[0, i])
    side, far = edge(SIDE, top, 1), 0.0
    for j in range(1, rows + 1):
        if points[j - 1, 0, 2] < FLOOR - 0.02:
            break
        charts[j, 0], far = along(side, points[j - 1, 0], far)
        points[j, 0] = at(charts[j, 0])
        for i in range(1, cols + 1):
            above, before = points[j - 1, i], points[j, i - 1]
            # Nothing is woven on below the roll.
            if not above[2] > FLOOR - 0.02 or np.isnan(before[0]):
                break
            chart = charts[j - 1, i] + charts[j, i - 1] - charts[j - 1, i - 1]
            for _ in range(20):
                here = at(chart)
                short = (
                    np.array(
                        (np.linalg.norm(here - above), np.linalg.norm(here - before))
                    )
                    - pitch
                )
                if abs(short).max() < 2e-6:
                    break
                slope = np.empty((2, 2))
                for k, nudge in enumerate(((0.001, 0), (0, 0.001))):
                    near = at(chart + nudge)
                    slope[:, k] = (
                        np.array(
                            (
                                np.linalg.norm(near - above),
                                np.linalg.norm(near - before),
                            )
                        )
                        - pitch
                        - short
                    ) / 0.001
                if abs(np.linalg.det(slope)) < 1e-6:
                    raise ValueError(f"The weave locks at {j}, {i}: {chart}, {here}")
                move = np.linalg.solve(slope, -short)
                # A long step is a guess that has left the cloth. Take it in parts.
                chart = chart + move * min(1.0, 0.012 / np.linalg.norm(move))
            else:
                raise ValueError(f"The weave will not close at {j}, {i}: {short}")
            charts[j, i], points[j, i] = chart, here
    return points, charts, pitch


def crowded(count):
    """Where count steps of a length fall, as shares of it: small at the knot, and growing."""
    t = np.linspace(0, 1, count + 1)
    return CLOSE * t + (1 - CLOSE) * t**2.2


def swell(part):
    """How far up its fold a crossing stands, by its place from one crease to the next.

    A long round rise to the crest, then a short fall to the next crease.
    Both leave a crease gently. Left as steep as they are higher up, the
    valley between two folds is a slit 50 degrees wide, and each of its
    faces shows as a black dash.
    """
    rise = np.sin(np.pi / 2 * np.clip(part / FOLD_CREST, 0, 1))
    fall = 1 - np.clip((part - FOLD_CREST) / (1 - FOLD_CREST), 0, 1) ** 1.3
    return np.where(part < FOLD_CREST, rise, fall) ** FOLD_VALLEY


def pleats(facing):
    """The pleats of one panel: where each crease leaves the knot, in degrees
    round the corner of the cloth, how deep each pleat stands, and how much
    of that it keeps as it falls. The same at every distance.
    """
    rng = np.random.default_rng(1711 + (facing > 0))
    creases = np.r_[0.0, np.linspace(FOLD_FIRST, 90.0, FOLDS)]
    breadth = (90.0 - FOLD_FIRST) / (FOLDS - 1)
    creases[2:-1] += breadth * rng.uniform(-FOLD_STRAY, FOLD_STRAY, FOLDS - 2)
    deep = FOLD_LEAST + (1 - FOLD_LEAST) * rng.random(FOLDS)
    # The fold under the border is the one the eye goes to.
    deep[0] = 1.0
    share, least = FOLD_SHORT
    kept = np.where(rng.random(FOLDS) < share, least, 1.0)
    kept[0] = 1.0
    return creases, deep, kept


def fan(level, points, charts, pitch, floor, facing):
    """The woven panel as the game keeps it: ribs that leave the knot, and rings across them.

    A rib is a straight line in the cloth from its corner in the knot. The
    first is the top edge and the last is the end, and each stops under the
    roll, where floor gives the height, or at the far end of the panel. The
    folds run along the ribs, a whole number of ribs to each, so every
    crease lies on one. Returns each crossing on his opened chest, and in
    the cloth: how far along the warp and down the weft. Both are counted by
    rib, then by ring.
    """
    per = PLEAT_RIBS[level]
    ribs, rings = FOLDS * per, PANEL_RINGS[level]
    rows, cols = (n - 1 for n in points.shape[:2])

    def at(woven, warp, weft):
        i, j = min(warp / pitch, cols - 1e-6), min(weft / pitch, rows - 1e-6)
        a, b = int(i), int(j)
        fi, fj = i - a, j - b
        return (1 - fj) * ((1 - fi) * woven[b, a] + fi * woven[b, a + 1]) + fj * (
            (1 - fi) * woven[b + 1, a] + fi * woven[b + 1, a + 1]
        )

    def shown(way, reach):
        """Whether the cloth this far along a rib is woven, and above where it is cut off."""
        warp, weft = reach * way
        if warp > cols * pitch or weft > rows * pitch:
            return False
        x, y, z = at(points, warp, weft)
        return not np.isnan(z) and z > floor(x, y)

    chart = np.empty((ribs + 1, rings + 1, 2))
    threads = np.empty((ribs + 1, rings + 1, 2))
    creases = pleats(facing)[0]
    turns = np.interp(np.arange(ribs + 1) / per, np.arange(FOLDS + 1), creases)
    for k, turn in enumerate(np.radians(turns)):
        way = np.array((np.cos(turn), np.sin(turn)))
        reach = START
        while shown(way, reach + pitch / 2):
            reach += pitch / 2
        if reach < 0.2:
            raise ValueError(f"A rib of the panel ends {reach:.2f} m from the knot")
        ends = [reach, reach + pitch / 2]
        for _ in range(12):
            middle = sum(ends) / 2
            ends[not shown(way, middle)] = middle
        for m, part in enumerate(crowded(rings)):
            warp, weft = threads[k, m] = (START + (ends[0] - START) * part) * way
            chart[k, m] = at(charts, warp, weft)
    return chart, threads


def pleated(place, top, room, chart, facing, level, floor):
    """Stand the folds on the woven panel, and let those that run across him sag.

    The knot gathers the cloth into pleats that run out along the ribs and
    broaden as they go, so they are close and shallow under the knot and lie
    across him as deep folds, each over the one below it. The border and the
    end lie on him. Returns every crossing on him, how far off him each is
    held at the least, and how far up its fold each stands.
    """
    per, kept = PLEAT_RIBS[level], FOLD_KEPT[level]
    right, up = chart.transpose(2, 0, 1)
    keep = room(right, up)
    drawn = gathered(right, up, top)

    def placed(off):
        return np.array(
            [
                [place(*crossing) for crossing in zip(*row, strict=True)]
                for row in zip(*drawn, keep + off, strict=True)
            ]
        )

    low = placed(0.0)
    out = (placed(0.01) - low) / 0.01
    # Round the panel from its top edge to its end, across every fold.
    across = np.gradient(low, axis=0)
    breadth = np.linalg.norm(across, axis=2) * per
    across /= np.linalg.norm(across, axis=2, keepdims=True)
    rib = np.arange(len(chart))[:, None]
    _, deep, lasting = pleats(facing)
    which = np.minimum(rib // per, FOLDS - 1)
    # Some keep their depth all the way down, and some lose it past his chest.
    reach = np.hypot(right - KNOT, top - up)
    lasting = lasting[which] + (1 - lasting[which]) * smooth(0.42, 0.20, reach)
    ridge = swell(rib % per / per) * deep[which] * lasting
    ridge = np.where(which == FOLDS - 1, ridge * smooth(*ARMHOLE_PLEAT, up), ridge)
    ridge = kept * ridge + (1 - kept) * FOLD_MEAN * np.sin(
        np.pi * rib / (len(chart) - 1)
    )
    depth = np.minimum(FOLD_DEPTH, FOLD_STEEP * breadth)
    least, waist, chest = FOLD_WAIST
    depth = depth * (least + (1 - least) * smooth(waist, chest, low[..., 2]))
    # None where the roll draws the cloth in, none where one panel lies on
    # the other, or the end of the upper one stands off the folds under it as
    # a stiff flap, and none where an arm hangs against his side.
    edge = floor(low[..., 0], low[..., 1]) + TUCKED
    depth = depth * smooth(edge + 0.005, edge + 0.065, low[..., 2])
    depth = depth * (1 - lapped(right, up)) * smooth(0.165, 0.125, abs(right))
    crest = depth * ridge
    # A fold that runs across him hangs over the one below it.
    down = -np.sign(across[..., 2])[..., None] * across
    sag = FOLD_SAG * abs(across[..., 2]) * crest
    falls = np.where(across[..., 2] < 0, (per - rib % per) % per, rib % per)
    sag = np.minimum(sag, FOLD_LEAN * falls * breadth / per)
    grid = low + crest[..., None] * out + sag[..., None] * down
    # The last pleat does not come down to his ribs at the armhole, where no
    # arm lies on it, and the edge itself turns under.
    away, back, under = ARMHOLE
    open_to_air = smooth(0.05, 0.11, reach) * smooth(0.21, 0.12, reach)
    open_to_air = open_to_air * smooth(1.26, 1.31, up)
    open_to_air = open_to_air * smooth(0.165, 0.125, abs(right))
    nearing = smooth(0.0, 0.6, (rib - (len(chart) - 1 - per)) / per)
    grid += (away * nearing * open_to_air)[..., None] * out
    grid[-1] -= open_to_air[-1][:, None] * (back * across[-1] + under * out[-1])
    return grid, keep, crest


def gathered(right, up, top):
    """Where a crossing of the woven cloth lies once the knot has drawn the cloth in."""
    across, down = right - KNOT, top - up
    reach = np.hypot(across, down)
    spread = np.arctan2(across, down)
    drawn, free = GATHER
    middle = np.radians(SIDE[0][1] - NECK[0][1]) / 2
    spread = middle + (spread - middle) * (
        drawn + (1 - drawn) * smooth(0.03, free, reach)
    )
    return KNOT + reach * np.sin(spread), top - reach * np.cos(spread)


def lapped(right, up):
    """Where the two panels lie one on the other: round both his sides, below the arms."""
    return smooth(0.11, 0.15, abs(right)) * smooth(1.31, 1.25, up)


def panels(body, level, under, floor):
    """The two indigo panels tied on his right shoulder, back then front.

    Each is woven on him once and counted along its ribs at this distance,
    so every distance shows the same folds. under is the cloth both lie
    over, and floor gives the height each ends at, under the roll. Returns
    each one's crossings on him and in the cloth, which way it faces, and
    how far up a fold each crossing stands.
    """
    import thread_length

    tree = surface(body)
    points = [list(v.co) for v in under.data.vertices]
    faces = [tuple(f.vertices) for f in under.data.polygons]
    sheets, beneath = [], BVHTree.FromPolygons(points, faces)
    for facing in (1, -1):
        place, top = opened(tree, facing)

        def room(right, up, front=facing < 0):
            # The front panel lies outside the back one where they lap.
            return 0.007 + 0.0045 * front * lapped(right, up)

        chart, threads = fan(level, *woven(place, top, room), floor, facing)
        # Every line of crossings keeps the length it has with the folds standing.
        grid, keep, crest = pleated(place, top, room, chart, facing, level, floor)
        flat = grid.copy()
        least = lay(tree, grid, flat, keep, beneath)
        print(
            "Indigo panel",
            "front" if facing < 0 else "back",
            f"knot at {top:.3f} m opened, folds to {1000 * crest.max():.0f} mm,",
            f"ends between {grid[:, -1, 2].min():.3f} and {grid[:, -1, 2].max():.3f} m,",
            "strain",
            *[round(float(abs(k).max()), 4) for k in thread_length.strain(grid, flat)],
            f"least room {1000 * least:.1f} mm",
            flush=True,
        )
        h, w = grid.shape[:2]
        first = len(points)
        points += grid.reshape(-1, 3).tolist()
        faces += [
            (first + i, first + i + 1, first + i + 1 + w, first + i + w)
            for i in range(w * (h - 1))
            if (i + 1) % w
        ]
        beneath = BVHTree.FromPolygons(points, faces)
        sheets.append((grid, threads, facing, crest / FOLD_DEPTH))
    return sheets


def tied(body, material, level, under, floor):
    """Both panels as one mesh over the faded cloth, with what recount and the knot need of them."""
    from game import join_parts
    from mathutils import Vector

    sheets = panels(body, level, under, floor)
    parts = []
    for k, (grid, threads, facing, crest) in enumerate(sheets):
        if facing < 0:
            # Counted the other way along its ribs, the front panel faces out.
            grid, threads, crest = grid[:, ::-1], threads[:, ::-1], crest[:, ::-1]
        sheets[k] = grid, threads, facing
        v, u = np.mgrid[0 : 1 : complex(len(grid)), 0 : 1 : complex(grid.shape[1])]
        # Dad's one length fills this rectangle of wrap.cloth_maps. The two panels share it.
        spread = np.stack((4 * (0.51 * k + 0.49 * u), 12 * (v - 0.5)), 2)
        parts.append(wrap.panel("Shoulder cloth", grid, spread, material))
        # dyed() reads this, and takes it off again.
        mark = parts[-1].data.attributes.new("Fold", "FLOAT", "POINT")
        mark.data.foreach_set("value", np.ascontiguousarray(crest, dtype="f").ravel())
    over = parts[0]
    join_parts(over, parts[1:])
    # Blender numbers a second mesh of the same name. The file should not.
    over.name = over.data.name = "Shoulder cloth"
    ridge = surface(body).ray_cast(Vector((-KNOT, 0.02, 1.62)), Vector((0, 0, -1)))[0]
    # The knot sits a little outside the corner it ties, over the end of his shoulder.
    return over, sheets, np.array(ridge) + [-0.010, 0.004, 0.016]


def tiles(sheets):
    """Lay the cloth with its border along each panel's top edge, from the places tied() gave its crossings."""

    def strip(u, v):
        across, down = u / 4, v / 12 + 0.5
        out = np.empty((2, len(u)))
        for k, (_, threads, _) in enumerate(sheets):
            rows, cols = (n - 1 for n in threads.shape[:2])
            own = (across > 0.5) == bool(k)
            i = np.rint((across[own] - 0.51 * k) / 0.49 * cols).astype(int)
            j = np.rint(down[own] * rows).astype(int)
            warp, weft = threads[j, i].T
            out[:, own] = weft / STRIP, warp / TILE
        return out

    return strip


def skinned(o, offset, joints, indices, weights):
    """His skin as the game will have it, and the bones of every point of it.

    offset is how many points of o are his head. The rest take joints,
    indices and weights. The join of the two is faired here as it will be
    there, so the cloth is laid on the neck he ends with.
    """
    import bake
    import efiong
    import rig

    skin = o.copy()
    skin.data = mesh = o.data.copy()
    ids = (
        bake.source_indices(mesh)
        if "source" in mesh.attributes
        else np.arange(len(mesh.vertices))
    )
    return skin, rig.skin_weights(skin, ids, offset, joints, indices, weights, efiong)


def worn(skin, influences):
    """What carries cloth that lies on him: the bones that carry the skin under it.

    Dad's length hangs from his shoulder and takes its bones from its height.
    This one is wound round the chest, and wherever its bones and the skin's
    differ the skin comes through it when he bends, turns his head or swings
    an arm. Returns the bones of every point of a cloth, evened over it so
    that no thread is pulled two ways, the bones of a single place, and a
    way to ask the same of skin that other bones than his trunk's hold.
    """
    from mathutils import Vector

    mesh = skin.data
    names = sorted({bone for mix in influences for bone, part in mix.items() if part})
    share = np.array([[mix.get(bone, 0.0) for bone in names] for mix in influences])
    places = np.array([vertex.co[:] for vertex in mesh.vertices])

    def by(holders, most=0.5, only=False):
        """The bones of the skin nearest a place, among the skin these bones mostly hold.

        most is the share of a point they must hold. only leaves every other
        bone out of the answer.
        """
        own = np.array([bone in holders for bone in names])
        held = share[:, own].sum(1) > most * share.sum(1)
        faces = [
            polygon.vertices[:]
            for polygon in mesh.polygons
            if held[list(polygon.vertices)].all()
        ]
        tree = BVHTree.FromPolygons(places.tolist(), faces)

        def at(co):
            hit, _, face, _ = tree.find_nearest(Vector(co))
            corners = list(faces[face])
            near = 1 / (np.linalg.norm(places[corners] - hit, axis=1) + 0.0005)
            mix = near @ share[corners]
            if only:
                mix = mix * own
            return mix / mix.sum()

        return at

    # An arm that hangs beside him is not what the cloth of his chest lies on.
    trunk = by(TRUNK)

    def bones(mix):
        return {bone: float(part) for bone, part in zip(names, mix, strict=True)}

    def carry(cloth, tucked=None, at=trunk, passes=4):
        mix = np.array([at(vertex.co) for vertex in cloth.data.vertices])
        ends = np.array([edge.vertices[:] for edge in cloth.data.edges])
        for _ in range(passes):
            total, number = mix.copy(), np.ones(len(mix))
            for a, b in (ends.T, ends.T[::-1]):
                np.add.at(total, a, mix[b])
                np.add.at(number, a, 1)
            mix = total / number[:, None]
        if tucked is not None:
            # Under the roll the roll's own bone has it.
            pelvis = np.array([tucked(vertex.co) for vertex in cloth.data.vertices])
            mix *= 1 - pelvis[:, None]
            mix[:, names.index("pelvis")] += pelvis
        return [bones(row / row.sum()) for row in mix]

    return carry, lambda co: bones(trunk(co)), by


def lift(body, sheet, gap=0.004):
    """Raise the support to the cloth already on it, less the room the next length keeps."""
    tree = surface(sheet)
    vertices = body.data.vertices
    moved = 0
    points = []
    for vertex in vertices:
        distance = tree.ray_cast(vertex.co, vertex.normal, 0.05)[3]
        rise = max(distance - gap, 0) if distance is not None else 0
        moved += rise > 0
        points.append(vertex.co + vertex.normal * rise)
    vertices.foreach_set("co", np.array(points, dtype="f").ravel())
    body.data.update()
    print("Support raised under", moved, "points", flush=True)


def relaid(line, grow):
    """A row of the cloth laid along its own course again, grow times as far apart, both ends going on the way they point."""
    steps = np.linalg.norm(np.diff(line, axis=0), axis=1)
    along = np.r_[0, np.cumsum(steps)]
    wanted = along[-1] / 2 + grow * (along - along[-1] / 2)
    out = np.column_stack([np.interp(wanted, along, side) for side in line.T])
    short, past = wanted < 0, wanted > along[-1]
    out[short] = line[0] + np.outer(wanted[short], (line[1] - line[0]) / steps[0])
    out[past] = line[-1] + np.outer(
        wanted[past] - along[-1], (line[-1] - line[-2]) / steps[-1]
    )
    return out


def far_lap():
    """Keep three close warps on each hip where the lap turns down the thigh."""
    width, height = wrap.CUTS[0]
    half = np.array([0, 6, 11, 16, 19, 25, 28, 32, 37]) / width
    # Keep the lines either side of the seat and the bend at the knee.
    down = np.array([0, 7, 13, 19, 26, 31, 36, 43]) / height
    return np.r_[half, 1 - half[-2::-1]], down


def shape_far_lap(seat):
    """Set the far cut's folds before restoring thread lengths, in metres."""
    # Ease each hip over the stool. Keep the two vertices around the
    # crest apart so the side does not come to a single point.
    seat[1, [6, 10], 0] += [0.020, -0.020]
    seat[2, [5, 11], 0] += [-0.015, 0.015]
    seat[2, [5, 11], 2] += 0.025
    # Let the outer thigh unfold along the weft under his right forearm.
    seat[2, 12, 1] -= 0.060
    # Turn the overlap down over the right knee. Its corner otherwise
    # projects above the waist from behind. Let the hem fall behind the calf.
    # Give the overlap room above the knee through the sit-down.
    seat[4, 13:16, 2] += 0.040
    seat[5, 12:14, 0] += 0.040
    seat[5, 12, 2] -= 0.040
    seat[7, 5, 1] += 0.030


def far_normals(points, joint):
    """Use the seated yarn directions, before undoing the bend at each thigh."""
    import cloth_normals

    linear = joint[:, :, :3]
    seated = np.einsum("ijk,ik->ij", linear, points.reshape(-1, 3)) + joint[:, :, 3]
    grid = seated.reshape(points.shape)
    warp, weft = np.gradient(grid, axis=(0, 1))
    # The first row below the roll turns under the seat. Weight the falling
    # segment twice as much as the underside at that crease.
    warp[1] = (grid[2] - grid[0] + grid[1] - grid[0]) / 3
    normal = np.cross(warp, weft).reshape(-1, 3)
    return cloth_normals.unskin_normals(linear, normal), seated


def seated_roll(delta, position, uv, *, far=False):
    """Tuck the inner lip into the seated lap at the back, in glTF axes."""
    # Only the first of the roll's 2.17 turns holds the lap. Keep the
    # outer turn's section and weave intact, including the crease.
    along, across = uv.T
    height = 1 - across
    inner = (height > 0.66) & (height < 0.70) & (along < 0.01 + 0.98 / 2.17)
    edge = smooth(0.694, 0.669, height[inner]) * smooth(0, 0.06, -position[inner, 2])
    delta[inner, 1] = -0.011 * edge
    delta[inner, 2] = 0.005 * edge
    if far:
        # The outer turn bridges the inner turn's crest on his left.
        x = position[inner, 0]
        delta[inner, 0] = -0.085 * x * smooth(0.10, 0.15, x)


def hung(lower, level):
    """Hang each warp of the wrapper level with the warps beside it, and past the near level as wide as it hangs near.

    Dad's cut takes up the gathers under the roll in height where its
    crossings are too few to fold them: one warp hangs above the next all
    the way down, by seven millimetres near and by two centimetres past
    that, and the hem and the border along it come out in teeth. His fringe
    hides them. The same warps stand closer together for it: at the two
    levels past the near one the wrapper hangs a tenth narrower, and its
    ends, which lap by five centimetres at the hem near, gape by two. The
    shapes it walks in are level and full already, and stay as they are.
    """
    mesh = lower.data
    count = len(mesh.vertices)
    drape = np.zeros((count, 2))
    layer = mesh.uv_layers["Drape"].data
    for loop in mesh.loops:
        drape[loop.vertex_index] = layer[loop.index].uv
    # The cut's own crossings come first, a row at a time from the roll down.
    # The turned edge and the fringe of the near level follow them.
    cols = 1 + int(np.argmax(np.diff(drape[:, 0]) < 0))
    across = drape[:cols, 0]
    rows = 0
    while (rows + 1) * cols <= count:
        row = drape[rows * cols : (rows + 1) * cols]
        if not np.allclose(row[:, 0], across, atol=1e-5) or np.ptp(row[:, 1]) > 1e-5:
            break
        rows += 1
    down = drape[: rows * cols : cols, 1]
    if rows < 2 or (np.diff(across) <= 0).any() or (np.diff(down) <= 0).any():
        raise ValueError("The wrapper is not the grid of warps it was cut as")
    co = np.empty((count, 3))
    mesh.vertices.foreach_get("co", co.ravel())
    grid = co[: rows * cols].reshape(rows, cols, 3)
    height = grid[:, :, 2].copy()
    for _ in range(2):
        height = np.column_stack(
            (
                (height[:, 0] + height[:, 1]) / 2,
                (height[:, :-2] + 2 * height[:, 1:-1] + height[:, 2:]) / 4,
                (height[:, -2] + height[:, -1]) / 2,
            )
        )
    move = np.zeros_like(grid)
    move[:, :, 2] = height - grid[:, :, 2]
    if level in (1, 2):
        # Extend the last row in every walking key for the cutout yarn.
        move[-1, :, 2] -= FRINGE
        for key in mesh.shape_keys.key_blocks[1:]:
            for point in key.data[-cols:]:
                point.co.z -= FRINGE
        # The furthest level already follows the near cut. Nothing
        # moves under the roll, where the gathers are.
        below = smooth(0.06, 0.20, grid[0, :, 2].mean() - grid[:, :, 2].mean(1))
        for line, share, out in zip(grid[:, :, :2], below, move[:, :, :2], strict=True):
            wide = line.mean(0) + (1 + (LET_OUT - 1) * share) * (line - line.mean(0))
            out[:] = relaid(wide, 1 + (LAPPED - 1) * share) - line
    if level == 3:
        # The far cut spans the entire hip in one face. Pull its hidden
        # anchors in until the cloth passes 2–3 mm inside the three rear
        # crossings on the roll's lower lip.
        move[:2, :, 1] -= 0.003 * smooth(0.035, 0.085, grid[:2, :, 1])
        move[0, 7:10, 1] -= (0.042, 0.0415, 0.019)
    # Every point moves with the place in the cloth it grows from.
    col = np.interp(drape[:, 0], across, np.arange(cols))
    row = np.interp(drape[:, 1], down, np.arange(rows))
    c0, r0 = (
        np.minimum(col.astype(int), cols - 2),
        np.minimum(row.astype(int), rows - 2),
    )
    cf, rf = (col - c0)[:, None], (row - r0)[:, None]
    co += (1 - rf) * ((1 - cf) * move[r0, c0] + cf * move[r0, c0 + 1]) + rf * (
        (1 - cf) * move[r0 + 1, c0] + cf * move[r0 + 1, c0 + 1]
    )
    mesh.vertices.foreach_set("co", co.astype("f").ravel())
    mesh.shape_keys.key_blocks["Basis"].data.foreach_set("co", co.astype("f").ravel())
    mesh.update()
    print(
        f"Wrapper hung level: {rows} by {cols} crossings, its warps moved",
        f"{1000 * abs(move[:, :, 2]).max():.1f} mm in height at the most,",
        f"{1000 * abs(move[:, :, 2]).mean():.1f} mm on the whole,",
        f"and {1000 * np.linalg.norm(move[:, :, :2], axis=2).max():.1f} mm outwards",
        flush=True,
    )


def shown(band, over, level):
    """At a distance, leave out the ends of the faded length that the indigo hides.

    A row of it stays if any point of it shows, and one more at each end,
    tucked under the indigo's edge.
    """
    import bmesh

    rows, cols = (n + 1 for n in STOLE_GRID[level])
    mesh = band.data
    if len(mesh.vertices) != rows * cols:
        raise ValueError("The faded length is not the grid it was laid as")
    panels = surface(over)
    hidden = np.array(
        [
            any(
                panels.ray_cast(vertex.co, way * vertex.normal, 0.05)[0] is not None
                for way in (1, -1)
            )
            for vertex in mesh.vertices
        ]
    ).reshape(rows, cols)
    seen = np.flatnonzero(~hidden.all(1))
    if not len(seen):
        raise ValueError("None of the faded length shows")
    kept = np.zeros(rows, dtype=bool)
    kept[max(seen[0] - 1, 0) : seen[-1] + 2] = True
    bm = bmesh.new()
    bm.from_mesh(mesh)
    gone = [v for v in bm.verts if not kept[v.index // cols]]
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    print(
        f"Faded band shows in {len(seen)} of {rows} rows, {kept.sum()} kept", flush=True
    )


def spread(mesh, step=0.004):
    """Points all over a cloth, its crossings and the faces between them, no further apart than step."""
    co = np.empty((len(mesh.vertices), 3))
    mesh.vertices.foreach_get("co", co.ravel())
    points = [co]
    for face in mesh.polygons:
        first, *rest = co[list(face.vertices)]
        for b, c in pairwise(rest):
            sides = np.linalg.norm((b - first, c - first, c - b), axis=1)
            count = max(1, int(np.ceil(sides.max() / step)))
            i, j = np.mgrid[0 : count + 1, 0 : count + 1]
            within = i + j <= count
            along = np.outer(i[within], b - first) + np.outer(j[within], c - first)
            points.append(first + along / count)
    return np.concatenate(points)


def raised(sheet, skin, tree, room, band=None):
    """Past the near level, lift a cloth to stand room off whatever it lies over.

    A cloth has few crossings at a distance, and the flat face between four
    of them cuts under what the cloth itself lies over: his skin, and for
    the panels the faded length, band. More comes through as he moves, the
    more the fewer its crossings are, so the room grows with the distance.
    Each face that is nearer than that moves out by what it lacks where it
    does, each corner by its share of that place. tree is his skin to cast on.
    """
    import efiong
    from mathutils import Vector
    from mathutils.interpolate import poly_3d_calc

    mesh = sheet.data
    width, low, high = efiong.COVERED["walk"]
    co = np.empty((len(mesh.vertices), 3), dtype="f")
    mesh.vertices.foreach_get("co", co.ravel())
    start = co.copy()
    faces = [tuple(face.vertices) for face in mesh.polygons]
    # His trunk and the roots of his arms, and which way is out of him at
    # each point. The game cuts away the skin that his wrapper always hides.
    beneath = [
        (Vector(vertex.co), Vector(vertex.normal))
        for vertex in skin.data.vertices
        if abs(vertex.co.x) < 0.25
        and 0.95 < vertex.co.z < 1.55
        and not (abs(vertex.co.x) < width and low < vertex.co.z < high)
    ]
    # The length is as coarse as the panels: a panel dips under it between its crossings too.
    for point in spread(band.data) if band else ():
        beneath.append((Vector(point), tree.find_nearest(point)[1]))
    through = 0
    for _ in range(8):
        cloth = BVHTree.FromPolygons(co.tolist(), faces)
        move = np.zeros(len(co))
        way = np.zeros((len(co), 3))
        for place, out in beneath:
            # The cloth is too near this point, or under it, if a line into him from room off it meets the cloth.
            hit, _, face, lack = cloth.ray_cast(place + room * out, -out, 0.025 + room)
            if hit is None or lack < 1e-5:
                continue
            through += 1
            # The least the corners can move for the face to stand that far
            # off the point. Shares by distance lift the near corner of a long
            # thin face several times over: one stood 7 cm off his chest.
            corners = list(faces[face])
            near = np.array(
                poly_3d_calc([Vector(co[corner]) for corner in corners], hit)
            )
            for corner, rise in zip(corners, lack * near / (near**2).sum()):
                if rise > move[corner]:
                    move[corner], way[corner] = rise, out
        if not move.any():
            break
        co += move[:, None] * way
    else:
        raise ValueError(f"The {sheet.name.lower()} still lies too near him")
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.update()
    moved = np.linalg.norm(co - start, axis=1)
    print(
        f"{sheet.name} raised at {(moved > 0).sum()} of {len(co)} crossings,",
        f"{1000 * moved.max():.1f} mm at the most, to stand {1000 * room:.0f} mm off {through} points",
        flush=True,
    )


def pressed(band, over, held, own):
    """Past the near level, the bones of the faded length under the indigo are the indigo's there.

    Each cloth takes its bones from the skin by its own crossings, and at a
    distance those are few: two cloths that lie together would part as he
    moves, the one through the other. held is the indigo's bones and own the
    faded length's, point by point.
    """
    from mathutils import Vector

    places = np.array([vertex.co for vertex in over.data.vertices])
    faces = [polygon.vertices[:] for polygon in over.data.polygons]
    panels = BVHTree.FromPolygons(places.tolist(), faces)
    shares = np.array([list(mix.values()) for mix in held])
    under = 0
    for vertex, mine in zip(band.data.vertices, own, strict=True):
        for way in (1, -1):
            hit, _, face, _ = panels.ray_cast(vertex.co, way * vertex.normal, 0.05)
            if hit is None:
                continue
            corners = list(faces[face])
            near = 1 / (np.linalg.norm(places[corners] - Vector(hit), axis=1) + 0.0005)
            mix = near @ shares[corners]
            mine.update(zip(mine, (mix / mix.sum()).tolist(), strict=True))
            under += 1
            break
    print(
        f"Faded length held by the indigo's bones at {under} of {len(own)} crossings",
        flush=True,
    )
    return own


def faded_far(band, material, level):
    """Past the near level, draw the faded length with the indigo: one draw for all his cloth.

    Each of its points takes the colour of its own picture there, all along
    it at once, and reads the pale place of the indigo's picture that his
    bead and cord read.
    """
    mesh = band.data
    shader = mesh.materials[0].node_tree.nodes["Principled BSDF"]
    picture = shader.inputs["Base Color"].links[0].from_node.image
    wide, tall = picture.size
    seen = np.empty((tall, wide, 4), dtype="f")
    picture.pixels.foreach_get(seen.ravel())

    def light(stored):
        """What a picture holds is for the eye. A colour is multiplied as light."""
        stored = np.asarray(stored, dtype=float)
        return np.where(
            stored > 0.04045, ((stored + 0.055) / 1.055) ** 2.4, stored / 12.92
        )

    # stole() lays the picture edge to edge of the band, and the same way in
    # its second layer: how far across it each point lies.
    line = light(seen[:, : round(STOLE_TILE * wide), :3]).mean(0)
    drape = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers["Drape"].data.foreach_get("uv", drape.ravel())
    corner = np.empty(len(mesh.loops), dtype=np.int32)
    mesh.loops.foreach_get("vertex_index", corner)
    across = np.zeros(len(mesh.vertices))
    across[corner] = (drape[:, 0] - 0.01) / 0.98
    # A point stands for the cloth halfway to its neighbours on either side.
    half = 0.5 / STOLE_GRID[level][1]
    total = np.vstack((np.zeros(3), np.cumsum(line, 0)))
    first = np.clip((across - half) * len(line), 0, len(line) - 1).astype(int)
    last = np.clip(np.ceil((across + half) * len(line)), first + 1, len(line))
    last = last.astype(int)
    colour = (total[last] - total[first]) / (last - first)[:, None] / light(CREAM)
    mesh.materials[0] = material
    places = ((31 / 512, 29 / 512), LIT)
    for layer, place in zip(mesh.uv_layers, places, strict=True):
        layer.data.foreach_set("uv", np.tile(place, len(mesh.loops)).astype("f"))
    tint = mesh.attributes.new("Tint", "FLOAT_VECTOR", "POINT")
    tint.data.foreach_set("vector", colour.astype("f").ravel())
    print(
        "Faded band drawn with the indigo, tinted",
        np.round(colour.min(0), 3).tolist(),
        "to",
        np.round(colour.max(0), 3).tolist(),
        flush=True,
    )


def faded_maps(under):
    """How much sky each part of the faded length sees, under the indigo, and its weave."""
    import occlusion
    import weave

    mesh = under.data
    tree = mesh.materials[0].node_tree
    shader = tree.nodes["Principled BSDF"]
    visibility = bpy.data.images.new(
        "Faded visibility", 128, 512, alpha=False, is_data=True
    )
    target = tree.nodes.new("ShaderNodeTexImage")
    target.image = visibility
    ao = tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 24
    ao.inputs["Distance"].default_value = 0.06
    emission = tree.nodes.new("ShaderNodeEmission")
    output = tree.nodes["Material Output"]
    tree.links.new(ao.outputs["AO"], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    tree.nodes.active = target
    bpy.ops.object.select_all(action="DESELECT")
    under.select_set(True)
    bpy.context.view_layer.objects.active = under
    bpy.ops.object.bake(
        type="EMIT", uv_layer="Drape", margin=6, margin_type="EXTEND", use_clear=True
    )
    tree.links.new(shader.outputs[0], output.inputs["Surface"])
    for node in (emission, ao, target):
        tree.nodes.remove(node)
    visibility.pack()
    occlusion.attach(tree, visibility, "Drape")
    rgb = weave.normal(512, 64, 64)
    image = bpy.data.images.new("Faded weave", 512, 512, alpha=False, is_data=True)
    image.pixels.foreach_set(np.dstack((rgb, np.ones((512, 512)))).astype("f").ravel())
    image.pack()
    coords = tree.nodes.new("ShaderNodeUVMap")
    coords.uv_map = mesh.uv_layers[0].name
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    bump = tree.nodes.new("ShaderNodeNormalMap")
    bump.uv_map = coords.uv_map
    bump.inputs["Strength"].default_value = 0.86
    tree.links.new(coords.outputs[0], tex.inputs["Vector"])
    tree.links.new(tex.outputs["Color"], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])


def lap_folds(lower):
    """Keep the standing gathers off the broad folds he sits on."""
    from strands import norm

    # The same normal map dresses both poses. Across the seat and hips
    # the standing creases turn into dark streaks as the lap opens.
    # Fade back to full relief at the front overlap and below the knees.
    normal = 2 * wrap.fold_map(lower) - 1
    h, w = normal.shape[:2]
    across = abs((np.arange(w) + 0.5) / w - 0.5) * wrap.WIDTH / 0.98
    down = ((np.arange(h) + 0.5) / h - 0.01) * LENGTH / 0.64
    seat = smooth(0.42, 0.22, across) * smooth(0.60, 0.40, down)[:, None]
    normal[:, :, :2] *= (1 - 0.92 * seat)[:, :, None]
    return 0.5 + 0.5 * norm(normal)


def relief(material):
    """Dad's weave, counted again for a strip more than four times as broad."""
    import weave

    for node in material.node_tree.nodes:
        image = getattr(node, "image", None)
        if image is not None and image.name.startswith("Cotton weave"):
            rgb = weave.normal((512, 2048), 256, 64)
            node.image = bpy.data.images.new(
                "Indigo weave", 2048, 512, alpha=False, is_data=True
            )
            node.image.pixels.foreach_set(
                np.dstack((rgb, np.ones(rgb.shape[:2]))).astype("f").ravel()
            )
            node.image.pack()
            bpy.data.images.remove(image)
            return
    raise ValueError("No weave on the indigo cotton")


def recount(obj, strip):
    """Lay his own cloth over the coordinates Dad's cut left in his narrow strips."""
    layer = obj.data.uv_layers[0]
    uv = np.empty((len(obj.data.loops), 2), dtype="f")
    layer.data.foreach_get("uv", uv.ravel())
    # The fringe keeps its one texel.
    fringe = np.all(uv == np.array([31 / 512, 29 / 512], dtype="f"), axis=1)
    new = np.stack(strip(*uv.T), 1).astype("f")
    new[fringe] = uv[fringe]
    layer.data.foreach_set("uv", new.ravel())


def plain(piece, uv):
    """Give a piece that is not cut from the wrapper its place in the picture and in the light."""
    mesh = piece.data
    mesh.uv_layers[0].data.foreach_set("uv", np.asarray(uv, dtype="f").ravel())
    # It shares the light of the gathered cloth under the knot.
    drape = mesh.uv_layers.new(name="Drape")
    drape.data.foreach_set("uv", np.tile(LIT, len(mesh.loops)).astype("f"))
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True


def knot(material, level, seat):
    """A corner of each panel, bunched and tied in a thick overhand knot on his right shoulder."""
    import boy_cloth

    t = np.linspace(-0.41, 2 * np.pi + 0.63, (48, 28, 16, 10)[level])
    turn, uneven, (broad, thick) = KNOT_WAD
    loose = turn * (1 + uneven * np.cos(t - 2.2))
    centre = seat + np.stack(
        (
            loose * (np.sin(t) + 2 * np.sin(2 * t)),
            loose * (np.cos(t) - 2 * np.cos(2 * t)),
            0.013 * np.sin(3 * t),
        ),
        1,
    )
    lift, lean = KNOT_RESTS
    centre[:, 2] += lift + lean * (centre[:, 0] - seat[0])
    sides = (20, 10, 6, 4)[level]
    piece = boy_cloth.tube("Knot", centre, broad, thick, material, 0.51, sides)
    piece.modifiers.clear()
    mesh = piece.data
    uv = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
    along, around = uv[:, 0] / 0.15, (uv[:, 1] - 0.11) / 0.21
    # Far from the border: the knot is plain.
    plain(piece, np.stack((0.30 + around * 0.13 / STRIP, along * 0.39 / TILE), 1))
    return piece


def cape(arm, tree, over, material, level, seat):
    """The end of the back panel, which falls from the knot over his right arm.

    It leaves the knot as a bunch, comes over the back of his shoulder, and
    lies on the back and the outside of his upper arm to the elbow, in
    folds that lap over one another and open as they fall. It is laid on the
    arm as the skeleton binds it, and worn() has it go where the skin under
    it goes. tree is his whole skin, and over the panels it must clear.
    """
    cols, rows = CAPE_GRID[level]
    neck, folds = CAPE_NECK[level], CAPE_FOLDS[level]
    shoulder, elbow = (
        np.array(arm.data.bones[name].head_local)
        for name in ("upperarm_r", "lowerarm_r")
    )
    length = np.linalg.norm(elbow - shoulder)
    bound = (elbow - shoulder) / length
    back = np.array((0.0, 1.0, 0.0))
    behind = back - (back @ bound) * bound
    behind /= np.linalg.norm(behind)
    # The outside of the arm, which is its top as it is bound.
    outside = np.cross(behind, bound)
    top, broadest, front, rear, inner = CAPE_ALONG
    part = np.linspace(0, 1, cols + 1)
    step = np.linspace(0, 1, rows + 1)[:, None]
    ends = np.where(
        part < CAPE_LONGEST,
        front + (rear - front) * smooth(0, CAPE_LONGEST, part),
        rear + (inner - rear) * smooth(CAPE_LONGEST, 1, part),
    )
    reach = top + (ends - top) * step
    # Round the arm: narrow where it leaves the bunch, and all of it lower down.
    opened = smooth(top, broadest, reach)
    low, high = (
        np.array(CAPE_ROUND[0])[:, None, None] * opened
        + np.array(CAPE_ROUND[1])[:, None, None] * (1 - opened)
        - ARM_TWISTS
    )
    down = (reach - top) / (rear - top)
    if folds:
        # No two folds are alike, and they wander a little as they fall.
        wave = part + 0.03 * np.sin(8.2 * part + 1.0 + 3.0 * down)
        wave = 2 * np.pi * folds * wave
        laps = np.interp(down, (0, 1), CAPE_LAPS) / (2 * np.pi * folds)
        across = part - laps * np.sin(wave)
        crest = (0.5 - 0.5 * np.cos(wave)) * (0.75 + 0.25 * np.cos(4.1 * part + 0.7))
    else:
        across, crest = part + 0 * down, np.full(down.shape, 0.5)
    angle = np.radians(low + (high - low) * across)
    way = np.cos(angle)[..., None] * outside + np.sin(angle)[..., None] * behind
    # How far from the middle of the arm his skin is, each way from each place along it.
    thick = np.full(reach.shape, np.nan)
    for at in np.ndindex(*reach.shape):
        start = shoulder + reach[at] * bound
        hit = tree.ray_cast(start.tolist(), way[at].tolist(), 0.14)[0]
        if hit is not None:
            thick[at] = np.linalg.norm(np.array(hit) - start)
    if np.isnan(thick[: rows // 2]).any():
        raise ValueError("No arm for the end of the cloth to lie on")
    for column in thick.T:
        found = np.flatnonzero(~np.isnan(column))
        column[:] = np.interp(np.arange(len(column)), found, column[found])
    # Cloth bridges the hollows of an arm, and does not turn in under it.
    thick = np.minimum(thick, 1.3 * np.median(thick, axis=1, keepdims=True))
    for _ in range(3):
        thick[1:-1] = np.maximum(thick[1:-1], 0.5 * (thick[:-2] + thick[2:]))
        thick[:, 1:-1] = np.maximum(
            thick[:, 1:-1], 0.5 * (thick[:, :-2] + thick[:, 2:])
        )
    # Its front edge lies on his shoulder as it comes from under the knot, or
    # the sky shows between them from his front and right.
    hugging = smooth(0.12, 0.0, part) * smooth(0.25, 0.05, down)
    rooms = 0.006 - 0.0045 * hugging
    off = thick + np.interp(down, (0, 1), CAPE_ROOM) * (1 - 0.8 * hugging)
    off = off + np.interp(down, (0, 1), CAPE_FOLD_DEPTH) * crest
    lying = shoulder + reach[..., None] * bound + off[..., None] * way
    # Out of the back of the knot, as a bunch that the first row opens from.
    root = seat + np.array((-0.012, 0.026, 0.0))
    # From the outside of the arm to its back is from his right to his left.
    bunch = root + np.outer(0.07 * (part - 0.5), (1.0, 0.0, 0.0))
    bunch = bunch + np.outer(0.012 * crest[0], back)
    # The knot rests on him, and the bunch is no higher over him than it is.
    for point in bunch:
        hit = tree.ray_cast((point[0], point[1], point[2] + 0.1), (0, 0, -1), 0.3)[0]
        if hit is not None:
            point[2] = min(point[2], hit[2] + 0.012)
    grid = np.empty((neck + rows + 1, cols + 1, 3))
    grid[neck:] = lying
    for j in range(neck):
        s = j / neck
        blend = s * s * (3 - 2 * s)
        grid[j] = (1 - blend) * bunch + blend * lying[0]
        grid[j] += 0.006 * np.sin(np.pi * s) * (back + [0, 0, 0.4])
    crest = np.concatenate((np.repeat(crest[:1], neck, 0), crest))
    panels = BVHTree.FromPolygons(
        [list(v.co) for v in over.data.vertices],
        [tuple(f.vertices) for f in over.data.polygons],
    )
    rooms = np.concatenate((np.repeat(rooms[:1], neck, 0), rooms))
    if level == 3:
        # One row spans the shoulder here. Gather the cloth under the
        # outer side of the knot so this chord clears the raised arm.
        grid[0] = 0.35 * grid[0] + 0.65 * grid[0, 0]
        grid[1] += (-0.002, 0.008, 0.003)
    flat = grid.copy()
    least = lay(tree, grid, flat, rooms, panels)
    broad = np.linalg.norm(np.diff(lying[-1], axis=0), axis=1).sum()
    print(
        f"Cloth over his arm ends {front:.2f} to {rear:.2f} m from his shoulder,",
        f"{broad:.2f} m of thread across its end,",
        f"arm {1000 * np.nanmin(thick):.0f} to {1000 * np.nanmax(thick):.0f} mm thick under it,",
        f"moved {1000 * np.linalg.norm(grid - flat, axis=2).max():.1f} mm clear,",
        f"least room {1000 * least:.1f} mm",
        flush=True,
    )
    v, u = np.mgrid[0 : 1 : complex(len(grid)), 0 : 1 : complex(cols + 1)]
    sheet = wrap.panel("Cloth over his arm", grid, np.stack((u, v), 2), material)
    mesh = sheet.data
    uv = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
    run = rear - top + 0.1
    plain(sheet, np.stack((0.32 + uv[:, 0] * broad / STRIP, uv[:, 1] * run / TILE), 1))
    # Where no fold stands, none has worn pale.
    marks = crest.ravel() / crest.max() if folds else np.zeros(crest.size)
    if not level:
        # Its cut edges turn under, and each new point is marked as the one it was turned from.
        count = len(mesh.vertices)
        wrap.finish(sheet)
        every = np.array([vertex.co[:] for vertex in mesh.vertices])
        apart = np.linalg.norm(every[count:, None] - every[None, :count], axis=2)
        marks = np.r_[marks, marks[apart.argmin(1)]]
    # dyed() reads this, and takes it off again.
    mark = mesh.attributes.new("Fold", "FLOAT", "POINT")
    mark.data.foreach_set("value", marks.astype("f"))
    return sheet


def necklace(tree, material, level):
    """His ochre bead on its cord of twisted fibre, round the root of his neck.

    The cord lies on the slope of his shoulders beside his neck and across
    the back of it, and falls from both sides to the bead at the hollow of
    his collarbones, drawn taut over him by the bead's weight. tree is his
    whole skin. Yields the cord, then the bead.
    """
    from mathutils import Vector

    if CORD_GRID[level] is None:
        return
    count, sides = CORD_GRID[level]
    height, left = BEAD
    side, nape = CORD

    def meet(turn, z):
        """Where a level line from outside meets him, coming in toward the middle of his neck."""
        way = np.array((np.sin(turn), -np.cos(turn), 0.0))
        start = np.array((0.0, -0.02, z)) + 0.3 * way
        hit, normal, _, _ = tree.ray_cast(start.tolist(), (-way).tolist(), 0.4)
        if hit is None:
            raise ValueError(f"No neck for his cord at {z:.3f} m")
        return np.array(hit), np.array(normal)

    def rest(points, room):
        """Keep a line of points this far off his skin."""
        for point in points:
            hit, normal, _, _ = tree.find_nearest(Vector(point), 0.05)
            if hit is not None and (Vector(point) - hit).dot(normal) < room:
                point[:] = hit + room * normal

    # Round him from the bead, by his left, the back of his neck and his right.
    turns = np.linspace(0, 2 * np.pi, 145)[:-1]
    front = np.minimum(turns, 2 * np.pi - turns) / (np.pi / 2)
    z = np.where(
        front < 1,
        height + (side - height) * front**0.8,
        side + (nape - side) * smooth(1, 2, front),
    )
    line = np.array([meet(turn, up)[0] for turn, up in zip(turns, z, strict=True)])
    line[0, 0] = left
    rest(line, CORD_SIZE + 0.0005)
    # The bead's weight draws both falls of the cord taut over him.
    held = front >= 1
    held[0] = True
    for _ in range(80):
        eased = 0.5 * (np.roll(line, 1, 0) + np.roll(line, -1, 0))
        line[~held] = eased[~held]
        rest(line, CORD_SIZE + 0.0005)
    # Even steps along it, from the bead round to the bead.
    closed = np.vstack((line, line[:1]))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    steps = np.linspace(0, run[-1], count + 1)
    path = np.stack([np.interp(steps, run, closed[:, k]) for k in range(3)], 1)
    way = np.roll(path[:-1], -1, 0) - np.roll(path[:-1], 1, 0)
    way = np.vstack((way, way[:1]))
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    off = np.array([tree.find_nearest(Vector(q), 0.05)[1] for q in path])
    off -= (off * way).sum(1)[:, None] * way
    off /= np.linalg.norm(off, axis=1, keepdims=True)
    level_way = np.cross(way, off)
    around = np.linspace(0, 2 * np.pi, sides + 1)
    tube = (
        path[:, None]
        + CORD_SIZE * np.cos(around)[None, :, None] * off[:, None]
        + CORD_SIZE * np.sin(around)[None, :, None] * level_way[:, None]
    )
    pale = np.full(tube.shape[:2] + (2,), (31 / 512, 29 / 512))
    cord = wrap.panel("Cord", tube, pale, material)
    plain(cord, np.tile((31 / 512, 29 / 512), len(cord.data.loops)))
    # Two plies twisted together: one brown, then the other, all along it.
    fibre = np.array(CORD_FIBRE)[np.arange(count + 1) % 2]
    tint = cord.data.attributes.new("Tint", "FLOAT_VECTOR", "POINT")
    tint.data.foreach_set("vector", np.repeat(fibre, sides + 1, 0).astype("f").ravel())
    print(
        f"Cord {run[-1]:.3f} m round, bead at",
        np.round(path[0], 3).tolist(),
        "back of his neck at",
        np.round(path[count // 2], 3).tolist(),
        flush=True,
    )
    yield cord
    wide, tall = BEAD_GRID[level]
    hit, normal = (np.array(found) for found in tree.find_nearest(Vector(path[0]))[:2])
    middle = hit + (0.9 * BEAD_SIZE) * normal
    lat, lon = np.mgrid[
        0 : np.pi : complex(tall + 1), 0 : 2 * np.pi : complex(wide + 1)
    ]
    # A bead is drilled through, and a little flat where the cord enters.
    ball = BEAD_SIZE * np.stack(
        (0.92 * np.cos(lat), np.sin(lat) * np.cos(lon), np.sin(lat) * np.sin(lon)), 2
    )
    pale = np.full(ball.shape[:2] + (2,), (31 / 512, 29 / 512))
    bead = wrap.panel("Bead", middle + ball, pale, material)
    plain(bead, np.tile((31 / 512, 29 / 512), len(bead.data.loops)))
    tint = bead.data.attributes.new("Tint", "FLOAT_VECTOR", "POINT")
    tint.data.foreach_set(
        "vector", np.tile(BEAD_OCHRE, len(bead.data.vertices)).astype("f")
    )
    yield bead


def brim(arm, material, roll, level):
    """How high round him the panels of his chest end: a little under the top edge of the roll.

    It is taken from the roll at its finest, so the panels end alike at
    every distance. Returns the height by where a place is round him.
    """
    finest = roll if not level else wrap.belt(arm, material, False, 0)
    co = np.empty((len(finest.data.vertices), 3), dtype="f")
    finest.data.vertices.foreach_get("co", co.ravel())
    if level:
        mesh = finest.data
        bpy.data.objects.remove(finest, do_unlink=True)
        bpy.data.meshes.remove(mesh)
    slots = 72
    turn = (np.arctan2(co[:, 0], co[:, 1] - ROLL[1]) + np.pi) / (2 * np.pi)
    slot = np.floor(turn * slots).astype(int) % slots
    top = np.array([co[slot == k, 2].max() for k in range(slots)])
    for _ in range(2):
        top = 0.5 * top + 0.25 * (np.roll(top, 1) + np.roll(top, -1))

    def floor(x, y):
        along = (np.arctan2(x, y - ROLL[1]) + np.pi) / (2 * np.pi) * slots - 0.5
        first = np.floor(along).astype(int)
        part = along - first
        edge = (1 - part) * top[first % slots] + part * top[(first + 1) % slots]
        return edge - TUCKED

    return floor


def let_out(roll, over, level, room=0.005):
    """Let the roll out where the cloth it holds would come through it.

    Dad's roll is one size, and at Efiong's hips two panels lie under it.
    Every upright line of the roll moves out from its middle by what the
    cloth inside it needs, evened round him.
    """
    forward = ROLL[1]

    def round_him(mesh):
        co = np.empty((len(mesh.vertices), 3), dtype="f")
        mesh.vertices.foreach_get("co", co.ravel())
        turn = np.arctan2(co[:, 0], co[:, 1] - forward)
        return co, turn, np.hypot(co[:, 0], co[:, 1] - forward)

    # No more places round him than the roll has upright lines there.
    slots = (72, 36, 24, 16)[level]
    held, turn, far = round_him(roll.data)
    cloth, where, stands = round_him(over.data)
    slot = np.floor((turn + np.pi) / (2 * np.pi) * slots).astype(int) % slots
    under = np.floor((where + np.pi) / (2 * np.pi) * slots).astype(int) % slots
    need = np.zeros(slots)
    for k in range(slots):
        mine = slot == k
        if not mine.any():
            continue
        low, high = held[mine, 2].min() - 0.004, held[mine, 2].max() + 0.004
        inside = (under == k) & (cloth[:, 2] > low) & (cloth[:, 2] < high)
        if inside.any():
            need[k] = max(0.0, stands[inside].max() + room - far[mine].min())
    most = need.max()
    for _ in range(slots // 6):
        need = np.maximum(
            need, 0.5 * need + 0.25 * (np.roll(need, 1) + np.roll(need, -1))
        )
    # Between two places a line of the roll moves by no less than either needs.
    need = np.maximum(need, np.maximum(np.roll(need, 1), np.roll(need, -1)))
    along = (turn + np.pi) / (2 * np.pi) * slots - 0.5
    first = np.floor(along).astype(int)
    part = along - first
    move = (1 - part) * need[first % slots] + part * need[(first + 1) % slots]
    held[:, 0] += move * np.sin(turn)
    held[:, 1] += move * np.cos(turn)
    roll.data.vertices.foreach_set("co", held.ravel())
    roll.data.update()
    print(
        f"Roll let out {1000 * most:.1f} mm at the most,",
        f"{1000 * move.mean():.1f} mm on the whole",
        flush=True,
    )


def outfit(sc, arm, o, out, level, skin):
    """All he wears: the wrapper and the roll, carried by the skeleton as Dad's are, and the rest by his skin.

    skin is what skinned() asks for after the body: how many of its points
    are his head, and the joints, indices and weights of the rest.
    """
    import rig
    from game import join_parts

    indigo, blue = cotton(out, level), faded(out)
    skin, influences = skinned(o, *skin)
    body = support(sc, skin)
    lower, pattern = wrap.standing(sc, body, indigo, out, LENGTH)
    under = stole(body, blue, level)
    # The panels lie over the faded cloth, and end under the roll.
    lift(body, under)
    sc.frame_set(0)
    roll = wrap.belt(arm, indigo, False, level)
    floor = brim(arm, indigo, roll, level)
    over, sheets, seat = tied(body, indigo, level, under, floor)
    bpy.data.objects.remove(body, do_unlink=True)
    whole = BVHTree.FromPolygons(
        [list(v.co) for v in skin.data.vertices],
        [tuple(f.vertices) for f in skin.data.polygons],
    )
    if level > 1:
        shown(under, over, level)
    if level:
        raised(under, skin, whole, ROOM * level)
        raised(over, skin, whole, ROOM * level, under)
    let_out(roll, over, level)
    wrap.cloth_maps(lower, over, roll, level, folds=lap_folds)
    if level:
        faded_far(under, indigo, level)
    else:
        faded_maps(under)
    lower, binding = wrap.game_cut(
        lower,
        pattern,
        False,
        level,
        out,
        wearer="efiong",
        stations=far_lap() if level == 3 else None,
    )
    hung(lower, level)
    hanging = cape(arm, whole, over, indigo, level, seat)
    if not level:
        wrap.finish(over)
        wrap.finish(under)
        relief(indigo)

    # The border of the wrapper is its hem.
    def border(u, v):
        height = (1 - v / 8) * LENGTH
        if level in (1, 2):
            height[v == 8] -= FRINGE
        elif level == 3:
            height[v == 8] -= FRINGE_TINT
        return height / STRIP, u / 14 * wrap.WIDTH / TILE

    recount(lower, border)
    recount(over, tiles(sheets))
    recount(
        roll,
        lambda u, v: (
            0.30 + u / 0.35 * wrap.BELT_WIDTH / STRIP,
            v / 21 * wrap.BELT_LENGTH / TILE,
        ),
    )
    bunch = knot(indigo, level, seat)
    for piece in (roll, bunch):
        # dyed() reads this, and takes it off again.
        mark = piece.data.attributes.new("Turns", "FLOAT", "POINT")
        mark.data.foreach_set("value", np.ones(len(piece.data.vertices), dtype="f"))
    rig.attach(lower, arm, (wrap.hem(co) for co in binding))
    carry, at, by = worn(skin, influences)
    worn_things = list(necklace(whole, indigo, level))
    on_his_arm = by(TRUNK + ARM + ("lowerarm_r", "lowerarm_twist_01_r"), 0.5)
    # Removing the copy of his skin takes its object with it.
    bpy.data.meshes.remove(skin.data)
    held = carry(over, lambda co: smooth(1.09, 1.03, co[2]))
    rig.attach(over, arm, held)
    rig.attach(
        under, arm, pressed(under, over, held, carry(under)) if level else carry(under)
    )
    hold = at(seat)
    rig.attach(bunch, arm, (hold for _ in bunch.data.vertices))
    # What lies over his arm leaves the knot with the knot's bones, and
    # takes the bones of the skin under it as it opens.
    lying = carry(hanging, at=on_his_arm, passes=0)
    free = [
        smooth(0.012, 0.065, float(np.linalg.norm(np.array(vertex.co) - seat)))
        for vertex in hanging.data.vertices
    ]
    rig.attach(
        hanging,
        arm,
        (
            {
                bone: part * mix.get(bone, 0.0) + (1 - part) * hold.get(bone, 0.0)
                for bone in {*mix, *hold}
            }
            for mix, part in zip(lying, free, strict=True)
        ),
    )
    if worn_things:
        cord, bead = worn_things
        rig.attach(cord, arm, carry(cord))
        rest = at(np.array(bead.data.vertices[0].co))
        rig.attach(bead, arm, (rest for _ in bead.data.vertices))
    pieces = [over, roll, bunch, hanging, *worn_things]
    if level:
        pieces.append(under)
    join_parts(lower, pieces)
    dyed(lower, indigo)
    return [lower] if level else [lower, under]
