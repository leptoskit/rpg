"""Efiong's cloth, cut and settled the way Dad's is.

A wrapper to the middle of the calf under a two-turn roll, a pleated indigo
length over his right shoulder with its ends knotted there, and under it a
plain length of sun-faded blue over his left.
"""

import bpy
import numpy as np
import wrap
from mathutils.bvhtree import BVHTree
from sculpt import smooth

# From the roll to the middle of his calf.
LENGTH = 0.78
# The wrapper is three broad strips sewn side by side. One tile runs this far up the warp.
STRIP = wrap.WIDTH / 3
TILE = 0.13
INDIGO = (0.118, 0.125, 0.218)
CREAM = (0.80, 0.72, 0.58)
FADED = (0.27, 0.34, 0.44)
# The two cream warps beside one selvedge, as fractions of the strip. The fringe
# of the hem takes its colour from the second, at the texel Dad's fringe reads.
PINSTRIPES = (0.043, 31 / 512)
# Threads to the texel, against the 2.62 radians weave.spin turns for each.
COUNT = 0.6
# The faded band ends under the indigo, this high above the ground in front and
# behind. It stops short of the hollow of his back, which it would hang clear of.
TUCK = (1.10, 1.22)
# Where it crosses the ridge of his shoulder: from beside the neck, this far out.
STOLE_INNER = 0.074
STOLE_SPAN = 0.088
# It lies square to a shoulder that falls away from the neck, so it leans in
# toward his middle as it hangs: this far for each metre of fall.
STOLE_LEAN = 0.25
# A point every warp crosses on top of the shoulder: back of the middle, and the height there.
STOLE_RIDGE = (0.015, 1.45)
STOLE_FOLDS = 2
STOLE_GRID = ((56, 16), (32, 6), (18, 4), (10, 3))
# Where his indigo length gathers beside the neck, how far it spreads along the
# shoulder, and how far out it lies on his chest. Dad's are 0.072, 0.12 and 0.15.
# His is drawn into the knot, short of the cap of the shoulder.
CREST = (0.066, 0.076)
REACH = 0.138
# Rows and columns of the settled shoulder length at each distance, as in wrap.clearance.
SHOULDER_GRID = ((64, 40), (36, 21), (24, 13), (14, 8))


def paint(name, rgb, path):
    """Save one tile, first row at the bottom, and return its image."""
    rows, cols = rgb.shape[:2]
    tex = bpy.data.images.new(name, cols, rows, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.clip(rgb, 0, 1), np.ones((rows, cols)))).astype("f").ravel()
    )
    tex.filepath_raw = str(path)
    tex.file_format = "PNG"
    tex.save()
    return tex


def cloth(name, colour, tex):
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


def cotton(out):
    """Deep indigo in broad strips, with two cream warps beside one selvedge."""
    import weave

    rows, cols = 512, 2048
    rng = np.random.default_rng(1707)
    row, col, warp, pick, yarn = yarns(rows, cols, rng)
    rgb = np.full((rows, cols, 3), INDIGO, dtype="f")
    # Each hank takes the vat a little differently: streaks up the warp, bands across.
    streak = rng.standard_normal((1, cols // 8), dtype="f").repeat(8, 1)
    band = rng.standard_normal((rows // 4, 1), dtype="f").repeat(4, 0)
    rgb *= (1 + 0.04 * streak + 0.012 * band + 0.03 * np.sin(0.32 * col))[:, :, None]
    # The picks cross the pale warps one over, one under, and never quite hide them.
    under = np.sin(pick * 2.62 + np.pi * np.floor(warp / 2.88)) > 0
    for centre in PINSTRIPES:
        edge = smooth(7.5, 4.5, abs(warp / COUNT - centre * cols))
        rgb += (edge * (0.62 + 0.32 * under))[:, :, None] * (np.array(CREAM) - rgb)
    # The strips are whipped together edge to edge. The seam sits in its own shadow.
    selvedge = np.minimum(col, cols - 1 - col)
    rgb *= (1 - 0.28 * smooth(3.5, 0.5, selvedge))[:, :, None]
    stitch = (selvedge < 7) & ((row + 0.6 * selvedge) % 24 < 3)
    rgb[stitch] = 0.4 * rgb[stitch] + 0.6 * np.array([0.27, 0.29, 0.40])
    weave.spin(rgb, warp, pick, yarn, rng)
    # The roots of the fringe read this one place on the second pale warp.
    column = round(PINSTRIPES[1] * cols)
    rgb[24:34, column - 5 : column + 5] = CREAM
    tex = paint("Indigo strips", rgb, out / "efiong_indigo.png")
    return cloth("Indigo cotton", (0.020, 0.022, 0.056), tex)


def faded(out):
    """Plain cotton that was indigo once, with years of sun on one shoulder."""
    import weave

    n = 512
    rng = np.random.default_rng(1708)
    row, col, warp, pick, yarn = yarns(n, n, rng)
    rgb = np.full((n, n, 3), FADED, dtype="f")
    # The sun takes most from the ridges of the folds it has always been worn in.
    turn = 2 * np.pi / n
    ridge = 0.5 + 0.5 * np.sin(3 * turn * col + 1.3 * np.sin(turn * row))
    rgb += (0.16 * ridge)[:, :, None] * (np.array([0.62, 0.66, 0.68]) - rgb)
    streak = rng.standard_normal((1, n // 8), dtype="f").repeat(8, 1)
    band = rng.standard_normal((n // 4, 1), dtype="f").repeat(4, 0)
    rgb *= (1 + 0.05 * streak + 0.045 * band)[:, :, None]
    weave.spin(rgb, warp, pick, yarn, rng)
    tex = paint("Faded plain weave", rgb, out / "efiong_faded.png")
    return cloth("Faded cotton", (0.13, 0.20, 0.32), tex)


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


def reflect(obj):
    """Turn a mesh left for right, with its faces still outward."""
    mesh = obj.data
    xyz = np.empty(3 * len(mesh.vertices), dtype="f")
    mesh.vertices.foreach_get("co", xyz)
    xyz[0::3] *= -1
    mesh.vertices.foreach_set("co", xyz)
    mesh.flip_normals()
    mesh.update()


def reflected(sc, obj):
    twin = obj.copy()
    twin.data = obj.data.copy()
    sc.collection.objects.link(twin)
    reflect(twin)
    return twin


def surface(obj):
    return BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())


def shoulder_length(sc, arm, body, material, level):
    """Dad's pleated length over the left shoulder of whatever body it is given.

    Efiong is slighter. His gathers into less of the shoulder, short of its cap.
    """
    import rig

    sash = wrap.drape(body, material, CREST, REACH)
    rig.attach(sash, arm, (wrap.shoulder(v.co) for v in sash.data.vertices))
    sc.frame_set(0)
    return wrap.settle_shoulder(sc, sash, body, level)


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


def course(tree, x, stations, folds):
    """One warp's way over his left shoulder, hem to hem.

    It stays in an upright plane that leans in toward his middle as it falls
    and crosses the ridge at x. folds is how far a fold lifts it at each of
    the stations, which are distances from the ridge. Returns its points and
    their own distances from the ridge.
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

    room = 0.006 + np.interp(s - crossing(), stations, folds)
    p += outward() * room[:, None]
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return np.array([place(*point)[:] for point in p]), s - crossing()


def band(tree, rows, cols, folds):
    """Every crossing of the faded band, and the flat cloth it is cut from.

    Each warp takes its own course over the shoulder, and all are one length,
    measured both ways from the ridge. Where the body leaves the weft slack,
    the slack lies in soft folds along the band, as deep as folds allows.
    """
    u = np.linspace(0, 1, cols)
    across = STOLE_INNER + STOLE_SPAN * u
    crest = 1 - np.cos(2 * np.pi * STOLE_FOLDS * u)
    # How much longer a weft is for each steepness of its folds.
    steep = np.linspace(0, 1.2, 61)
    wave = np.sin(np.linspace(0, 2 * np.pi, 97))
    longer = np.sqrt(1 + (steep[:, None] * wave) ** 2).mean(1)
    t, depth = np.array([-1.0, 1.0]), np.zeros(2)
    width = None
    for _ in range(3):
        lines = [course(tree, x, t, depth * crest[k]) for k, x in enumerate(across)]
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
        if width is not None:
            break
        weft = np.linalg.norm(np.diff(grid, axis=1), axis=2).sum(1)
        # Cut it to the narrowest it lies. A weft the body asks more of draws its
        # warps together, which cloth does without a ruffle. Slack would buckle.
        width = float(np.percentile(weft, 12))
        slack = np.interp(np.clip(width / weft, 1, None), longer, steep)
        depth = folds * slack * weft / (2 * np.pi * STOLE_FOLDS)
        for _ in range(4):
            depth[1:-1] = (depth[:-2] + 2 * depth[1:-1] + depth[2:]) / 4
        depth = np.minimum(depth, 0.002)
    flat = np.stack(np.broadcast_arrays(u * width, (t + front)[:, None]), 2)
    return grid, flat.copy()


def lay(tree, grid, flat):
    """Bring every thread to its length without letting the cloth into the skin.

    Returns the least room left under it.
    """
    import thread_length
    from mathutils import Vector

    def clear(room):
        least = np.inf
        for p in grid.reshape(-1, 3):
            hit, normal, _, _ = tree.find_nearest(Vector(p), 0.05)
            if hit is None:
                continue
            off = (Vector(p) - hit).dot(normal)
            least = min(least, off)
            if off < room:
                p[:] = hit + normal * (room + 0.0005)
        return least

    for _ in range(6):
        clear(0.004)
        thread_length.constrain(grid, flat)
    return clear(0.0025)


def stole(body, material, level):
    """A plain band over his left shoulder, from the ribs in front to the ribs behind.

    Both ends stop a hand above the roll, where the indigo hides them.
    """
    import thread_length

    rows, cols = (n + 1 for n in STOLE_GRID[level])
    tree = surface(body)
    grid, flat = band(tree, rows, cols, (1.0, 0.6, 0.0, 0.0)[level])
    least = lay(tree, grid, flat)
    width, length = flat[-1, -1]
    print(
        f"Faded band {width:.3f} by {length:.3f} m, strain",
        *[round(float(abs(k).max()), 4) for k in thread_length.strain(grid, flat)],
        f"least room {1000 * least:.1f} mm",
        flush=True,
    )
    sheet = wrap.panel("Faded cloth", grid, flat / 0.12, material)
    # Blender numbers a second mesh of the same name. The file should not.
    sheet.name = sheet.data.name = "Faded cloth"
    mesh = sheet.data
    spread = (0.01 + 0.98 * flat / [width, length]).reshape(-1, 2)
    mesh.uv_layers.new(name="Drape").data.foreach_set(
        "uv", spread[[loop.vertex_index for loop in mesh.loops]].astype("f").ravel()
    )
    mesh.uv_layers.active_index = 0
    mesh.uv_layers[0].active_render = True
    return sheet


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


def faded_maps(under, level):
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
    if level:
        return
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
    """Lay the broad strips over the coordinates Dad's cut left in his narrow ones."""
    layer = obj.data.uv_layers[0]
    uv = np.empty((len(obj.data.loops), 2), dtype="f")
    layer.data.foreach_get("uv", uv.ravel())
    # The fringe keeps its one texel.
    fringe = np.all(uv == np.array([31 / 512, 29 / 512], dtype="f"), axis=1)
    new = np.stack(strip(*uv.T), 1).astype("f")
    new[fringe] = uv[fringe]
    layer.data.foreach_set("uv", new.ravel())


def knot(material, level, seat):
    """The two ends of the indigo length, tied in an overhand knot on his right shoulder."""
    import boy_cloth

    t = np.linspace(-0.41, 2 * np.pi + 0.63, (56, 32, 18, 10)[level])
    centre = seat + np.stack(
        (
            0.0115 * (np.sin(t) + 2 * np.sin(2 * t)),
            0.0115 * (np.cos(t) - 2 * np.cos(2 * t)),
            0.004 + 0.0105 * np.sin(3 * t),
        ),
        1,
    )
    sides = (12, 8, 5, 4)[level]
    turns = boy_cloth.tube("Knot", centre, 0.0165, 0.0125, material, 0.51, sides)
    pieces = [(turns, 0.42, 0.092)]
    for sign in (-1, 1):
        s = np.linspace(0, 1, (12, 8, 5, 3)[level])
        # One end falls behind the shoulder, the other forward over the collarbone.
        centre = seat + np.stack(
            (
                -0.010 - 0.030 * s + 0.004 * np.sin(7 * s),
                sign * (0.014 + 0.062 * s),
                0.006 + 0.016 * np.sin(2.4 * s) - 0.072 * s**2,
            ),
            1,
        )
        end = boy_cloth.tube(
            "End", centre, 0.016, 0.006, material, 0.14 * sign, (8, 6, 4, 4)[level]
        )
        pieces.append((end, 0.10, 0.075))
    for piece, length, girth in pieces:
        piece.modifiers.clear()
        mesh = piece.data
        uv = np.empty((len(mesh.loops), 2), dtype="f")
        mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
        along, around = uv[:, 0] / 0.15, (uv[:, 1] - 0.11) / 0.21
        plain = np.stack((0.30 + around * girth / STRIP, along * length / TILE), 1)
        mesh.uv_layers[0].data.foreach_set("uv", plain.astype("f").ravel())
        # The knot shares the light of the gathered cloth it sits on.
        drape = mesh.uv_layers.new(name="Drape")
        drape.data.foreach_set("uv", np.tile([0.5, 0.85], len(mesh.loops)).astype("f"))
        mesh.uv_layers.active_index = 0
        mesh.uv_layers[0].active_render = True
        yield piece


def outfit(sc, arm, o, out, level):
    """Both lengths, the roll and the knot, carried by the skeleton as Dad's cloth is."""
    import rig
    from game import join_parts

    indigo, blue = cotton(out), faded(out)
    body = support(sc, o)
    lower, pattern = wrap.standing(sc, body, indigo, out, LENGTH)
    under = stole(body, blue, level)
    # Dad's length goes over the left shoulder. Settle Efiong's on his mirror
    # image, on top of the faded cloth, and turn the result back.
    twin = reflected(sc, body)
    resting = reflected(sc, under)
    lift(twin, resting)
    bpy.data.objects.remove(resting, do_unlink=True)
    over = shoulder_length(sc, arm, twin, indigo, level)
    reflect(over)
    for collider in (body, twin):
        bpy.data.objects.remove(collider, do_unlink=True)
    sc.frame_set(0)
    roll = wrap.belt(arm, indigo, False, level)
    wrap.cloth_maps(lower, over, roll, level)
    faded_maps(under, level)
    lower, binding = wrap.game_cut(lower, pattern, False, level, out, wearer="efiong")
    rows, cols = (n + 1 for n in SHOULDER_GRID[level])
    crest = np.array([v.co[:] for v in over.data.vertices]).reshape(rows, cols, 3)
    seat = crest[rows // 2].mean(0) + [0, 0.008, 0.020]
    if not level:
        wrap.finish(over)
        wrap.finish(under)
        relief(indigo)
    recount(lower, lambda u, v: (3 * (1 - u / 14), v / 8 * LENGTH / TILE))
    recount(
        over,
        lambda u, v: (
            u / 4 * wrap.SASH_WIDTH / STRIP,
            (v / 12 + 0.5) * wrap.SASH_LENGTH / TILE,
        ),
    )
    recount(
        roll,
        lambda u, v: (
            0.30 + u / 0.35 * wrap.BELT_WIDTH / STRIP,
            v / 21 * wrap.BELT_LENGTH / TILE,
        ),
    )
    pieces = list(knot(indigo, level, seat))
    rig.attach(lower, arm, (wrap.hem(co) for co in binding))
    rig.attach(over, arm, (wrap.shoulder(v.co, -1) for v in over.data.vertices))
    rig.attach(under, arm, (wrap.shoulder(v.co) for v in under.data.vertices))
    hold = wrap.shoulder(seat, -1)
    for piece in pieces:
        rig.attach(piece, arm, (hold for _ in piece.data.vertices))
    join_parts(lower, [over, roll, *pieces])
    return [lower, under]
