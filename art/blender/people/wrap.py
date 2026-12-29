"""Strip-woven cotton. The seated lap and the walking hem have different rest folds."""

import math

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from model import mesh
from sculpt import smooth
from strands import norm
from studio import simple


def cotton(out):
    n = 512
    rng = np.random.default_rng(1612)
    y, x = np.mgrid[:n, :n]
    s = x / n + 0.0017 * np.sin(y / 65) + rng.normal(0, 0.00065, x.shape)
    # Two salvaged strips meet at a slightly raised, pale running stitch.
    # The few pale picks are broken, irregular yarns in a 115 mm strip.
    # No solid bands. The colour comes from the dyed warp.
    stripe = np.zeros_like(s)
    for centre, width, strength in [
        (0.038, 0.0102, 0.94),
        (0.076, 0.0068, 0.76),
        (0.318, 0.0031, 0.54),
        (0.644, 0.0022, 0.41),
        (0.961, 0.0032, 0.46),
    ]:
        shift = 0.0018 * np.sin(y / 22 + centre * 17)
        broken = 0.64 + 0.36 * (np.sin(y * 0.47 + centre * 100) > -0.27)
        stripe += strength * broken * np.exp(-(((s - centre + shift) / width) ** 4))
    for centre in [0.115, 0.435, 0.907]:
        pick = (y + 1.25 * np.sin(x / 34 + centre * 8)) / n
        stripe += 0.36 * np.exp(-(((pick - centre) / 0.003) ** 4)) * (x % 17 < 11)
    # Short lengths of thicker, unevenly spun yarn catch the light.
    for _ in range(52):
        i, j = rng.integers(n, size=2)
        stripe[i : i + rng.integers(4, 16), j : j + 2] += rng.uniform(0.22, 0.64)
    grain = (
        1
        + 0.18 * rng.normal(size=s.shape)
        + 0.13 * np.sin(x * 1.76)
        + 0.15 * np.cos(y * 1.58)
        + 0.1 * rng.normal(size=(1, n))
        + 0.05 * rng.normal(size=(n, 1))
    )
    rgb = (
        np.array([0.24, 0.277, 0.342]) + stripe[:, :, None] * [0.348, 0.312, 0.237]
    ) * grain[:, :, None]
    rgb[(abs(s - 0.982) < 0.0025) & (y % 19 < 10)] = [0.405, 0.398, 0.373]
    tex = bpy.data.images.new("Indigo strips", n, n, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.maximum(rgb, 0), np.ones_like(x))).astype("f").ravel()
    )
    tex.filepath_raw = str(out / "indigo.png")
    tex.file_format = "PNG"
    tex.save()
    m = simple("Handwoven cotton", (0.025, 0.046, 0.071), 0.92)
    t = m.node_tree
    bs = t.nodes["Principled BSDF"]
    bs.inputs["Sheen Weight"].default_value = 0.0
    bs.inputs["Specular IOR Level"].default_value = 0.15
    image = t.nodes.new("ShaderNodeTexImage")
    image.image = tex
    t.links.new(image.outputs[0], bs.inputs["Base Color"])

    return m


def panel(name, points, uv, m):
    h, w = points.shape[:2]
    faces = [(i, i + 1, i + 1 + w, i + w) for i in range(w * (h - 1)) if (i + 1) % w]
    if name == "Lap wrap":
        faces = [f[::-1] for f in faces]
    o = mesh(name, points.reshape(-1, 3), faces, m, 0)
    o.data.uv_layers.new().data.foreach_set(
        "uv", uv.reshape(-1, 2)[faces].astype("f").ravel()
    )
    return o


def drape(body, m, sitting):
    tree = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    v, u = np.mgrid[-1:1:53j, 0:1:49j]
    t = abs(v)
    fall = smooth(0.0, 0.97, t)
    # Pull the inside selvedge towards the other hip. The outer edge
    # stays inside the deltoid so the arm can swing without catching it.
    x = (
        0.073
        + 0.111 * u
        - (0.238 - 0.192 * u) * fall
        - (0.154 - 0.169 * u) * np.sin(t * np.pi)
    )
    z = (
        1.484
        - 0.036 * (u - 0.28) ** 2
        - 0.515 * t**1.36
        - 0.134 * (1 - u) * np.sin(t * np.pi)
    )
    fold = 2 * np.pi * (6.1 * u + 0.17 * np.cos(3.9 * t + 3 * u) + 0.26 * t)
    r = (
        0.006 * np.sin(fold)
        + 0.003 * np.sin(2.33 * fold + 0.9 * t)
        + 0.004 * np.cos(13 * t + 6 * u)
    )
    z += 0.004 * (1 - smooth(0, 0.18, t))
    y = np.zeros_like(x)
    for i, j in np.ndindex(x.shape):
        side = 1 if v[i, j] > 0 else -1
        hit = tree.ray_cast((x[i, j], side * 0.36, z[i, j]), (0, -side, 0), 0.52)[0]
        y[i, j] = max(0.084, side * hit.y if hit else 0.084)
    for _ in range(5):
        y = np.maximum(y, (2 * y + np.roll(y, 1, 1) + np.roll(y, -1, 1)) / 4)
    y = (y + 0.018 + r + 0.004 * (1 - u) * fall) * np.sign(v) * smooth(
        0, 0.095, t
    ) + 0.018 * (1 - smooth(0, 0.12, t))
    z += 0.34 * r * (1 - smooth(0, 0.15, t))
    if not sitting:
        # The ends meet inside the folded waistband. Keep the outside of
        # the cloth close to the ribs as it passes under the arm.
        # Hang the inner edge on the bias. A pleat slackens between
        # clavicle and hip, then disappears inside the wrapped waist.
        drape = smooth(0.08, 0.3, t) * smooth(0.94, 0.69, t)
        z -= 0.039 * np.sin(np.pi * u) * drape
        y += np.sign(v) * (0.015 + 1.28 * r) * drape
        x *= 1 - 0.045 * smooth(0.25, 0.78, t)
        y *= 1 - 0.091 * smooth(0.18, 0.74, t)
        z -= 0.029 * fall
        # Draw in the fabric where it tucks into the opposite hip.
        x += 0.012 * (1 - u) ** 3 * smooth(0.37, 0.65, t)
    # The broad end turns around the ribs. Parallel rays at the chest
    # would stop short of the side seams, leaving an open strip of skin.
    around = smooth(0.42, 0.79, t)
    azimuth = (u - 0.5) * (np.pi + 0.14) + 0.16 * (1 - fall)
    for i, j in zip(*np.nonzero(around)):
        angle = azimuth[i, j]
        dx = np.sin(angle)
        dy = np.sign(v[i, j]) * np.cos(angle)
        hit = tree.ray_cast((0, 0.01, z[i, j]), (dx, dy, 0), 0.26)[0]
        if hit is None:
            raise ValueError("Shoulder drape missed the torso")
        gap = 0.012 + 0.005 * np.sin(fold[i, j])
        x[i, j] += around[i, j] * (hit.x + dx * gap - x[i, j])
        y[i, j] += around[i, j] * (hit.y + dy * gap - y[i, j])
    return panel(
        "Shoulder cloth", np.stack((x, y, z), 2), np.stack((u * 4, v * 6), 2), m
    )


def standing(sc, collision, material, out, *, sitting):
    """Roll the top of a long wrapper and tuck its outer edge over the left hip."""
    import hashlib
    from pathlib import Path

    import cloth

    length = 0.91
    turn = 0.06
    start_angle = -1.09
    sweep = math.tau + 2.12

    def roll(distance, angle):
        # The top six centimetres wind back around the waist. The roll
        # twists as it runs round the hip and dips where the ends cross.
        phase = np.clip(1 - distance / turn, 0, 1) * 4.15
        depth = 0.009 + 0.0025 * np.sin(7 * angle + 1.6 * phase)
        radius = depth * (1 - np.cos(phase))
        z = 1.022 - 0.019 * np.cos(angle) + 0.006 * np.sin(2 * angle)
        z += 0.018 * np.sin(phase + 0.23 * np.sin(4 * angle)) - np.maximum(
            distance - turn, 0
        )
        return radius, z

    def place(u, v):
        # Ease the underlap out of the near shin. The opening remains
        # on the left as the outside edge drops straight from the tuck.
        wide = smooth(0.07, 0.36, v)
        angle = start_angle + u * sweep + (0.78 - 1.19 * u) * wide
        over = smooth(0.62, 0.83, u)
        radius, z = roll(length * v, angle)
        pleat = 0.006 * np.sin(14 * angle + 2 * v) + 0.003 * np.cos(8 * angle)
        slack = 0.023 * over + pleat + radius
        x = (0.17 + 0.066 * wide + slack) * np.sin(angle)
        y = 0.01 + 0.045 * v - (0.143 + 0.008 * wide + slack) * np.cos(angle)
        z += 0.021 * v * smooth(0.79, 1.0, u)
        return np.stack((x, y, z), 2)

    def tie(u, v, xyz):
        a = start_angle + u * sweep
        top = length * v
        gathered = smooth(0.72, 0.96, u)
        a += (0.009 + 0.028 * gathered) * np.sin(15 * a + 12 * top)
        weights = smooth(turn + 0.052, turn + 0.008, top)
        body = BVHTree.FromObject(collision, bpy.context.evaluated_depsgraph_get())
        for j, i in zip(*np.nonzero(weights)):
            angle = a[j, i]
            lip, h = roll(top[j, i], angle)
            axis = (np.sin(angle), -np.cos(angle), 0)
            hit, _, _, _ = body.ray_cast((0, 0.01, h), axis, 0.35)
            if hit is None:
                raise ValueError("Open waist on the cloth collider")
            over = smooth(0.59, 0.77, u[j, i])
            gather = np.sin(15 * angle + top[j, i] * 24)
            radius = 0.006 + (0.011 + 0.32 * lip) * over + lip + 0.002 * gather
            xyz[j, i] = np.asarray(hit) + radius * np.asarray(axis)
        return xyz, weights

    pattern = cloth.Pattern("Lap wrap", 1.54, length, place, tie, bending=0.045)
    # The four budgets must all decimate the same settled folds. Invalidate
    # the cached points when the cut, solver or posed collider changes.
    h, w = pattern.shape
    v, u = np.mgrid[0 : 1 : complex(h), 0 : 1 : complex(w)]
    start = place(u, v)
    tied, pin = tie(u, v, start.copy())
    stamp = hashlib.sha256(Path(cloth.__file__).read_bytes())
    for values in (
        start,
        tied,
        pin,
        [v.co[:] for v in collision.data.vertices],
        [loop.vertex_index for loop in collision.data.loops],
        [
            60,
            sc.render.fps_base,
            *bpy.app.version,
            pattern.width,
            pattern.height,
            pattern.gsm,
            pattern.seconds,
            pattern.spacing,
            pattern.bending,
            pattern.friction,
        ],
    ):
        stamp.update(np.asarray(values).tobytes())
    path = out / f"cotton_{stamp.hexdigest()[:16]}.npy"
    if path.exists():
        grid = np.load(path, allow_pickle=False)
        if grid.shape != (h, w, 3) or not np.isfinite(grid).all():
            raise ValueError("Invalid cached cotton grid")
    else:
        original = sc.render.fps
        sc.render.fps = 60
        try:
            surface = cloth.settle(sc, collision, material, pattern)
        finally:
            sc.render.fps = original
        grid = np.empty((h, w, 3), dtype="f")
        surface.data.vertices.foreach_get("co", grid.ravel())
        data = surface.data
        bpy.data.objects.remove(surface, do_unlink=True)
        bpy.data.meshes.remove(data)
        np.save(path, grid)
    print(
        "Settled cut", path.name, w, h, grid.min((0, 1)), grid.max((0, 1)), flush=True
    )
    # The tie is a wound selvedge, pinched and twisted by hand.
    # Keep the turn in the same place on the seated and walking cuts.
    x, y, z = np.moveaxis(grid, 2, 0)
    angle = np.arctan2(x, 0.01 - y)
    turn_weight = smooth(turn + 0.035, turn - 0.012, v * length)
    twist = 5 * angle + 6.2 * v * length / turn + np.sin(3 * angle)
    crease = turn_weight * (0.0045 * np.sin(twist) - 0.0016)
    x += np.sin(angle) * crease
    y -= np.cos(angle) * crease
    z += turn_weight * (0.005 * np.sin(twist + 1.2) - 0.010 * np.cos(angle))
    # Pull the outer panel up to the left-hand tuck. The ridges
    # radiate from the hip, then die away above the knees.
    fall = smooth(0.62, 0.9, z) * smooth(1.0, 0.95, z)
    front = smooth(-0.02, -0.096, y) * smooth(0.47, 0.81, u)
    ridge = 83 * (z - 0.38 * x + 1.4 * x * x + 0.28 * (z - 0.98) * x)
    y -= front * fall * (0.006 + 0.006 * np.cos(ridge))
    z += smooth(0.43, 0.20, z) * (
        0.029 * smooth(-0.028, 0.15, x) - 0.032 * smooth(0.01, 0.106, y)
    )
    if not sitting:
        clear_calves(grid.reshape(-1, 3))
    return panel("Lap wrap", grid, np.stack((u * 14, 8 * v), 2), material), pattern


def fold_map(skirt):
    """Keep short folds from the simulated grid when simplifying the lap."""
    me = skirt.data
    # Rebuild the draped grid by the coordinates of the flat cut.
    uv = np.empty((len(me.loops), 2), dtype="f")
    me.uv_layers[0].data.foreach_get("uv", uv.ravel())
    w, h = [len(np.unique(axis.round(5))) for axis in uv.T]
    xy = np.rint(uv * [(w - 1) / 14, (h - 1) / 8]).astype(int)
    x, y = xy.T
    grid = np.zeros((h, w, 3))
    grid[y, x] = [me.vertices[loop.vertex_index].co[:] for loop in me.loops]
    assert np.count_nonzero(grid[:, :, 2]) == w * h
    # Compare the fine normal to a broader patch of the same drape.
    # Use the coarse tangent frame, with the bitangent along the weft.
    coarse = grid.copy()
    for _ in range(5):
        coarse[:, 1:-1] = (coarse[:, :-2] + 2 * coarse[:, 1:-1] + coarse[:, 2:]) / 4
        coarse[1:-1] = (coarse[:-2] + 2 * coarse[1:-1] + coarse[2:]) / 4
    dv, du = np.gradient(coarse, axis=(0, 1))
    normal = norm(np.cross(dv, du))
    tangent = norm(du)
    bitangent = np.cross(tangent, normal)
    v, u = np.gradient(grid, axis=(0, 1))
    detail = norm(np.cross(v, u))
    xyz = np.stack([(detail * axis).sum(2) for axis in (tangent, bitangent, normal)], 2)
    xyz[:, :, 2] = np.maximum(xyz[:, :, 2], 0.45)
    rgb = norm(xyz) * 0.5 + 0.5
    # Centre samples on the same UV1 rectangle as the visibility bake.
    # The shoulder uses the neutral section above the lap.
    size = 256
    image = np.full((size, size, 3), [0.5, 0.5, 1.0])
    t = (np.arange(size) + 0.5) / size - 0.01
    x = np.clip(t * (w - 1) / 0.98, 0, w - 1)
    y = np.clip(t[: int(size * 0.66)] * (h - 1) / 0.64, 0, h - 1)
    from skin_from_target import sample

    image[: len(y)] = sample(rgb, np.stack(np.meshgrid(x, y), axis=2))
    return image


def cloth_maps(lower, sash, level):
    """Reserve separate UV1 rectangles for the lap and the shoulder before decimating."""
    import occlusion

    material = lower.data.materials[0]
    tree = material.node_tree
    bs = tree.nodes["Principled BSDF"]
    for obj in (lower, sash):
        me = obj.data
        uv = np.empty((len(me.loops), 2), dtype="f")
        me.uv_layers[0].data.foreach_get("uv", uv.ravel())
        if obj == lower:
            uv /= [14, 8]
            uv[:] = uv * [0.98, 0.64] + [0.01, 0.01]
        else:
            uv /= [4, 12]
            uv[:] = uv * [0.98, 0.32] + [0.01, 0.83]
        drape = me.uv_layers.new(name="Drape")
        drape.data.foreach_set("uv", uv.ravel())
        me.uv_layers.active_index = 0
        me.uv_layers[0].active_render = True
    # Only the two lengths, in their settled pose. Keep the baked
    # visibility separate so that it only affects indirect light.
    visibility = bpy.data.images.new(
        "Cotton visibility", 1024, 1024, alpha=False, is_data=True
    )
    target = tree.nodes.new("ShaderNodeTexImage")
    target.image = visibility
    ao = tree.nodes.new("ShaderNodeAmbientOcclusion")
    ao.only_local = True
    ao.samples = 24
    ao.inputs["Distance"].default_value = 0.06
    emission = tree.nodes.new("ShaderNodeEmission")
    output = tree.nodes["Material Output"]
    tree.links.new(ao.outputs["AO"], emission.inputs["Color"])
    tree.links.new(emission.outputs[0], output.inputs["Surface"])
    tree.nodes.active = target
    bpy.ops.object.select_all(action="DESELECT")
    lower.select_set(True)
    sash.select_set(True)
    bpy.context.view_layer.objects.active = lower
    bpy.ops.object.bake(
        type="EMIT", uv_layer="Drape", margin=6, margin_type="EXTEND", use_clear=True
    )
    tree.links.new(bs.outputs[0], output.inputs["Surface"])
    for node in (emission, ao, target):
        tree.nodes.remove(node)
    visibility.pack()
    occlusion.attach(tree, visibility, "Drape")
    if level:
        rgb = fold_map(lower)
    else:
        # Alternating warp and weft in the repeating colour UV. The tile
        # averages to a flat tangent normal under mip filtering.
        y, x = np.mgrid[:512, :512] * (np.pi / 4)
        height = 0.077 * np.cos(x) * np.cos(y) + 0.048 * np.cos(2 * x)
        du = np.roll(height, 1, axis=1) - np.roll(height, -1, axis=1)
        dv = np.roll(height, 1, axis=0) - np.roll(height, -1, axis=0)
        rgb = norm(np.stack((du, dv, np.ones_like(du)), axis=2)) * 0.5 + 0.5
    h, w = rgb.shape[:2]
    image = bpy.data.images.new(
        "Cotton folds" if level else "Cotton weave", w, h, alpha=False, is_data=True
    )
    image.pixels.foreach_set(np.dstack((rgb, np.ones((h, w)))).astype("f").ravel())
    image.pack()
    coords = tree.nodes.new("ShaderNodeUVMap")
    coords.uv_map = "Drape" if level else lower.data.uv_layers[0].name
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    bump = tree.nodes.new("ShaderNodeNormalMap")
    bump.uv_map = coords.uv_map
    bump.inputs["Strength"].default_value = 0.86
    tree.links.new(coords.outputs[0], tex.inputs["Vector"])
    tree.links.new(tex.outputs["Color"], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], bs.inputs["Normal"])


def paddle(out):
    m = simple("Pale adzed wood", (0.47, 0.266, 0.11), 0.68)
    rng = np.random.default_rng(231)
    y, x = np.mgrid[0:256, 0:1024]
    rings = (
        y
        + 0.66 * np.sin(0.042 * x)
        + 4 * np.cos(0.006 * x + 0.018 * y)
        + 0.15 * rng.normal(size=x.shape)
    )
    fibres = (
        0.82
        + 0.017 * np.sin(rings * 3.2)
        + 0.011 * np.cos(rings * 1.41)
        + 0.025 * np.sin(rings * 0.26)
        + rng.normal(0, 0.022, x.shape)
    )
    fibres *= 0.76 + 0.24 * smooth(320, 685, x)
    rgb = fibres[:, :, None] * [0.91, 0.787, 0.626]
    tex = bpy.data.images.new("Split wood", 1024, 256, alpha=False)
    tex.pixels.foreach_set(np.dstack((rgb, np.ones_like(x))).astype("f").ravel())
    tex.filepath_raw = str(out / "wood.png")
    tex.file_format = "PNG"
    tex.save()
    t = m.node_tree
    image = t.nodes.new("ShaderNodeTexImage")
    image.image = tex
    t.links.new(image.outputs[0], t.nodes["Principled BSDF"].inputs["Base Color"])
    t, a = np.mgrid[0:1:51j, 0:6.2831853:13j]
    # Resolve the rounded nose separately from the long straight shaft.
    t[-2:] = [[0.986], [1.0]]
    width = np.interp(
        t,
        [0, 0.02, 0.05, 0.48, 0.61, 0.76, 0.9, 0.96, 0.986, 1],
        [0.002, 0.021, 0.016, 0.018, 0.04, 0.072, 0.065, 0.057, 0.042, 0.004],
    )
    width[1:-2] = (width[:-3] + 2 * width[1:-2] + width[2:-1]) * 0.25
    axis = norm(np.array([1, 0.018, 0.225]))
    side = norm(np.cross(axis, [0, -1, 0.45]))
    normal = np.cross(axis, side)
    points = (
        [-0.745, -0.488, 0.452]
        + 1.127 * t[:, :, None] * axis
        + (width * np.cos(a))[:, :, None] * side
        + ((0.014 - 0.0035 * smooth(0.48, 0.68, t)) * np.sin(a))[:, :, None] * normal
    )
    points[:, :, 1] += (
        0.0025 * np.exp(-(((t - 0.69) / 0.045) ** 2)) * np.sin(127 * t + 3 * a)
    )
    # A shallow scoop at the blade, resting against the heel of the
    # palm. The edge clears the last knuckle at the narrower end.
    along = points[:, :, 0]
    points[:, :, 1] += 0.028 * smooth(0.144, 0.216, along) - 0.011 * smooth(
        0.059, 0.134, along
    )
    points[:, :, 2] += 0.003 * smooth(0.042, 0.137, along)
    # Close both ends and weld the duplicated UV seam before reducing it.
    import bmesh

    obj = panel("Paddle", points, np.stack((t, a / (2 * np.pi)), 2), m)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.000001)
    ends = bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary])
    uv = bm.loops.layers.uv.active
    for face in ends["faces"]:
        for loop in face.loops:
            loop[uv].uv = (0.96 if loop.vert.co.x > 0 else 0.03, 0.46)
    bm.to_mesh(obj.data)
    bm.free()
    return obj


def solid(name, rings, mat, shade, colour):
    """Loft closed sections orthogonal to the length of the tool."""
    rows, cols = rings.shape[:2]
    quads = []
    for j in range(rows - 1):
        for i in range(cols):
            a, b = j * cols + i, j * cols + (i + 1) % cols
            quads.append((a, b, b + cols, a + cols))
    quads.append(tuple(reversed(range(cols))))
    quads.append(tuple(range((rows - 1) * cols, rows * cols)))
    part = mesh(name, rings.reshape(-1, 3), quads, mat, 0)
    for poly in part.data.polygons:
        poly.use_smooth = name == "Handle" and poly.loop_total == 4
    paint = part.data.color_attributes.new("Wear", "FLOAT_COLOR", "POINT")
    rgb = np.broadcast_to(shade, (rows, cols)).reshape(-1, 1) * colour
    uv = part.data.uv_layers.new()
    uv.data.foreach_set(
        "uv",
        np.tile([0.25 if name == "Handle" else 0.75, 0.5], len(uv.data)).astype("f"),
    )
    paint.data.foreach_set(
        "color", np.column_stack((rgb, np.ones(len(rgb)))).astype("f").ravel()
    )
    return part


def knife():
    # A palm swell, a narrow neck under the index finger and a rounded butt.
    # One draw for both parts. Separate roughness and metalness values
    # on a two-texel strip leave the colour free for wear and grain.
    tool = simple("Iron and heartwood", (1, 1, 1), 0.61)
    props = bpy.data.images.new("Grip and blade", 2, 1, alpha=False, is_data=True)
    props.pixels.foreach_set([1, 0.61, 0, 1, 1, 0.43, 0.82, 1])
    props.pack()
    tree = tool.node_tree
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = props
    image.interpolation = "Closest"
    channels = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(image.outputs[0], channels.inputs[0])
    bs = tree.nodes["Principled BSDF"]
    tree.links.new(channels.outputs[1], bs.inputs["Roughness"])
    tree.links.new(channels.outputs[2], bs.inputs["Metallic"])
    length = np.array([0, 1, 3, 7, 13, 25, 39, 57, 79, 95, 105, 115, 121, 123])
    radius = np.array([7, 11, 14, 16, 16.4, 15.2, 14.2, 14, 13.5, 12, 11, 12.5, 12, 9])
    axis = norm(np.array([0.119, -0.003, -0.041]))
    up = norm(np.cross(axis, [0, 1, 0]))
    side = np.cross(up, axis)
    angle = np.arange(14) * (2 * np.pi / 14)
    x = length[:, None] / 123
    r = radius[:, None] * (1 + 0.035 * np.sin(3 * angle + 2 * x))
    grip_mm = (
        length[:, None, None] * axis
        + (0.84 * r * np.cos(angle))[:, :, None] * side
        + (r * np.sin(angle) + 1.5 * np.sin(6 * x))[:, :, None] * up
    )
    grain = 0.77 + 0.099 * np.sin(8 * angle - x) + 0.09 * np.sin(3 * angle + x)
    grain[[0, -1]] *= 0.53
    yield solid(
        "Handle",
        grip_mm * 0.001 + [-0.15, -0.482, 0.706],
        tool,
        grain,
        [0.157, 0.069, 0.025],
    )

    # The blackened back of the blade runs almost to the point. Only
    # the narrow honed bevel has been cleaned with a stone.
    run = np.array([0, 4, 7, 10, 27, 42, 55, 66, 72, 76], dtype=float)
    back = np.array([6, 6, 9, 9, 8, 7, 5, 2, -0.5, -3.2])
    edge = np.array([-5, -5, -10, -11, -11, -11, -10, -8, -6, -3.8])
    bevel = edge + np.minimum(2, (back - edge) * 0.35)
    high = np.stack([edge, bevel, back - 0.25, back, back, back - 0.25, bevel], 1)
    wide = np.array([0, 1.02, 1.68, 1.49, -1.49, -1.68, -1.02])
    wide = (1 - 0.95 * (run / 76) ** 4)[:, None] * wide
    forged = run[:, None, None] * axis + high[:, :, None] * up + wide[:, :, None] * side
    # Cant the edge into the paddle at the bottom of the stroke.
    forged[:, :, 1] += 4.45 * run[:, None] / run[-1]
    shade = np.array([1.0, 0.35, 0.115, 0.23, 0.25, 0.12, 0.36])
    yield solid(
        "Knife",
        forged * 0.001 + [-0.034, -0.485, 0.663],
        tool,
        shade,
        [0.52, 0.495, 0.444],
    )


def shavings(m):
    for i in range(3):
        t, a = np.mgrid[0:1:12j, -1:1:2j]
        x = 0.034 + 0.006 * i + 0.011 * t + 0.004 * np.sin(6 * t)
        y = -0.481 - 0.015 * t + 0.0008 * i + 0.002 * a
        z = 0.638 + 0.008 * np.sin(t * 5) + 0.002 * i + 0.012 * t
        yield panel(
            "Shaving",
            np.stack((x, y, z), 2),
            np.stack((0.82 + t * 0.02, 0.41 + a * 0.015), 2),
            m,
        )


def clear_calves(p):
    """Set the side folds outside the swept width of both lower legs."""
    x, y, z = p.T
    shin = smooth(0.59, 0.32, z)
    d = abs(y - (0.032 + 0.031 * shin))
    edge = (0.219 + 0.018 * shin) * smooth(0.133, 0.052, d)
    limit = smooth(0.72, 0.57, z) * smooth(0.054, 0.139, abs(x))
    p[:, 0] += (
        limit * np.sign(x) * 0.5 * (edge - abs(x) + np.hypot(edge - abs(x), 0.017))
    )
    # Let the front fold fall forward of the advancing knee.
    lead = smooth(-0.006, -0.053, y) * smooth(-0.16, -0.082, y)
    p[:, 1] -= 0.040 * lead * smooth(0.77, 0.58, z) * smooth(0.29, 0.45, z)
    # The loose corners of the overlap can cut diagonally through the
    # leading shin on a long stride. Ease them out along the front only.
    toe = smooth(0.063, -0.005, y) * smooth(0.525, 0.374, z)
    p[:, 1] -= 0.5 * toe * (y + 0.081 + np.hypot(y + 0.081, 0.014))
    # Pull the gathered fabric closer at the hips. Preserve the bottom
    # width where the legs need separate clearance.
    waist = smooth(0.60, 0.77, z)
    p[:, 0] -= 0.76 * waist * np.sign(x) * np.maximum(abs(x) - 0.189, 0)
    heel = smooth(0.083, 0.148, y) * smooth(0.69, 0.5, z)
    p[:, 1] += 0.023 * heel * smooth(0.11, 0.178, abs(x))
    # Only the cloth immediately behind the heel needs the full depth.
    # Bound both sides of the fold so an inward pleat clears the heel
    # and the adjacent outward pleat does not stand out like a sail.
    rear = smooth(0.036, 0.109, y) * smooth(0.63, 0.465, z)
    low = (
        0.184
        - 0.034 * smooth(0.135, 0.222, abs(x))
        - 0.018 * smooth(0.06, 0.008, abs(x))
    )
    high = 0.205 - 0.031 * smooth(0.112, 0.235, abs(x))
    p[:, 1] += (
        0.5
        * rear
        * (low + high - 2 * y + np.hypot(y - low, 0.016) - np.hypot(y - high, 0.016))
    )
    p[:, 1] += 0.038 * rear * smooth(0.034, 0.12, abs(x))


def settle(sc, arm, o, sash, offset, joints, indices, weights, sitting, profile, out):
    """Run the cotton against the full posed thighs before removing any hidden skin."""
    import time

    import bake
    import bmesh
    import rig

    start = time.monotonic()
    collision = o.copy()
    collision.data = o.data.copy()
    sc.collection.objects.link(collision)
    bm = bmesh.new()
    bm.from_mesh(collision.data)
    bmesh.ops.delete(
        bm,
        geom=[v for v in bm.verts if v.co.z > 1.54 or abs(v.co.x) > 0.37],
        context="VERTS",
    )
    bm.to_mesh(collision.data)
    bm.free()
    rig.attach(
        collision,
        arm,
        rig.skin_weights(
            collision,
            bake.source_indices(collision.data),
            offset,
            joints,
            indices,
            weights,
            profile,
        ),
    )
    if sitting:
        # Keep an animated copy for the descent. The standing cut is
        # solved against exactly the same bind collider in both builds.
        moving = collision.copy()
        moving.data = collision.data.copy()
        sc.collection.objects.link(moving)
    bpy.context.view_layer.objects.active = collision
    bpy.ops.object.modifier_apply(modifier="Skeleton")
    collision.parent = None
    lower, pattern = standing(
        sc, collision, sash.data.materials[0], out, sitting=sitting
    )
    if sitting:
        import sitting as seat

        bpy.data.objects.remove(collision, do_unlink=True)
        collision = moving
        rig.sit(arm)
        seat.settle(sc, arm, collision, lower, pattern, out)
        bpy.context.view_layer.objects.active = collision
        bpy.ops.object.modifier_apply(modifier="Skeleton")
        collision.parent = None
    collision.modifiers.new("Knees", "COLLISION")
    collision.collision.thickness_outer = 0.008
    collision.collision.cloth_friction = 3
    bpy.context.view_layer.objects.active = sash
    bpy.ops.object.modifier_apply(modifier="Skeleton")
    sash.parent = None
    sash.vertex_groups.clear()
    tuck = sash.vertex_groups.new(name="Tucked ends")
    for row in range(53):
        locked = row in (0, 1, 29, 30, 51, 52)
        tuck.add(
            list(range(49 * row, 49 * (row + 1))), 1.0 if locked else 0.58, "REPLACE"
        )
    tuck.add(
        [i * 49 + j for i in range(17, 35) for j in range(46, 49)], 0.97, "REPLACE"
    )
    shoulder = sash.modifiers.new("Settle shoulder", "CLOTH")
    shoulder.settings.quality = 6
    shoulder.settings.mass = 0.18
    shoulder.settings.vertex_group_mass = tuck.name
    shoulder.settings.bending_stiffness = 1.6
    shoulder.settings.compression_stiffness = 37
    shoulder.settings.shear_stiffness = 24
    shoulder.collision_settings.use_self_collision = True
    shoulder.collision_settings.self_distance_min = 0.005
    shoulder.collision_settings.distance_min = 0.005
    shoulder.collision_settings.collision_quality = 4
    shoulder.point_cache.frame_start = 1
    shoulder.point_cache.frame_end = 13
    last = 13
    for frame in range(1, last + 1):
        sc.frame_set(frame)
        bpy.context.view_layer.update()
        if frame % 7 == 0:
            print("Drape frame", frame, round(time.monotonic() - start, 2), flush=True)
    bpy.context.view_layer.objects.active = sash
    bpy.ops.object.modifier_apply(modifier=shoulder.name)
    clearance(sash, collision, sitting)
    bpy.data.objects.remove(collision, do_unlink=True)
    sc.frame_set(0)
    return lower


def clearance(o, body, sitting):
    """Fair the simulated folds and keep the top surface clear of the posed chest."""
    from game import reduce

    bpy.context.view_layer.objects.active = o
    tree = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    sub = o.modifiers.new("Round the folds", "SUBSURF")
    sub.levels = 1
    bpy.ops.object.modifier_apply(modifier=sub.name)
    fair = o.modifiers.new("Ease the selvedge", "SMOOTH")
    fair.factor = 0.68
    fair.iterations = 9
    bpy.ops.object.modifier_apply(modifier=fair.name)
    reduce(o, 8100 if sitting else 5900)
    for vertex in o.data.vertices:
        if not sitting and vertex.co.y > 0:
            # Keep the back selvedge on the rib cage, away from the arm.
            x, y, z = vertex.co
            reach = -0.155 + 0.3 * (y - 0.07)
            vertex.co.x += (
                max(reach - x, 0) * smooth(1.32, 1.19, z) * smooth(1.10, 1.18, z)
            )
        hit, n, _, _dist = tree.find_nearest(vertex.co, 0.066 if sitting else 0.14)
        if hit is None:
            continue
        distance = (vertex.co - hit).dot(n)
        if distance < 0.006:
            vertex.co = hit + n * 0.006
        elif not sitting:
            x, _y, z = vertex.co
            slack = smooth(1.018, 1.16, z) * smooth(1.43, 1.35, z)
            line = x - 0.78 * (z - 1.17) + 0.036 * np.sin(9.4 * z + 5 * x)
            fold = 0.53 + 0.38 * np.cos(line * 89) + 0.09 * np.sin(line * 149)
            gap = 0.007 + (0.006 + 0.021 * fold) * slack
            pull = smooth(1.455, 1.359, z)
            vertex.co = vertex.co.lerp(hit + n * gap, pull)
        elif 0.68 < vertex.co.z < 0.98:
            # Let the free edge fall against the upper arm.
            fall = (
                smooth(0.066, 0.159, vertex.co.x)
                * smooth(0.98, 0.91, vertex.co.z)
                * smooth(0.68, 0.8, vertex.co.z)
            )
            vertex.co = vertex.co.lerp(hit + n * 0.007, fall * 0.86)
    o.data.update()


def finish(o, fringe):
    """Return the cut edge under the cloth and break the hem with loose yarn."""
    import bmesh
    from mathutils import Vector

    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    maps = list(bm.loops.layers.uv.values())
    rng = np.random.default_rng(608)
    rim = {}
    roll = {}
    for edge in [e for e in bm.edges if e.is_boundary]:
        loop = edge.link_loops[0]
        other = loop.link_loop_next
        a, b = loop.vert, other.vert
        for v in (a, b):
            if v not in rim:
                outward = (b.co - a.co).cross(v.normal).normalized()
                roll[v] = bm.verts.new(v.co - 0.0012 * v.normal + 0.0013 * outward)
                rim[v] = bm.verts.new(v.co - 0.0026 * v.normal)
        for ring in [(b, a, roll[a], roll[b]), (roll[b], roll[a], rim[a], rim[b])]:
            face = bm.faces.new(ring)
            face.smooth = True
            for corner, source in zip(face.loops, [other, loop, loop, other]):
                for uv in maps:
                    corner[uv].uv = source[uv].uv
        if fringe and a.co.z < 0.44:
            for _ in range(int(rng.integers(1, 5))):
                u = rng.uniform(0.03, 0.96)
                root = a.co.lerp(b.co, u)
                tip = root + Vector(
                    (
                        rng.normal(0, 0.0017),
                        rng.normal(0, 0.0016),
                        -rng.uniform(0.002, 0.011),
                    )
                )
                width = (b.co - a.co).normalized() * 0.00046
                strand = bm.faces.new(
                    [bm.verts.new(point) for point in (root - width, root + width, tip)]
                )
                for corner in strand.loops:
                    for uv in maps:
                        corner[uv].uv = loop[uv].uv.lerp(other[uv].uv, u)
    bm.to_mesh(o.data)
    bm.free()


def swing(skirt, strides):
    """A damped hem with a little lag behind the advancing leg, sampled at 30 Hz."""
    # The swept envelope is needed while stepping. At rest let the
    # sides fall back under the hips and the back lie close to the calf.
    p = np.array([v.co for v in skirt.data.vertices])
    x, y, z = p.T
    shin = smooth(0.68, 0.35, z)
    rear = smooth(0.043, 0.216, y)
    ease = np.zeros_like(p)
    ease[:, 0] = (
        np.sign(x)
        * (0.014 + 0.004 * shin)
        * smooth(0.775, 0.52, z)
        * smooth(0.121, 0.225, abs(x))
    )
    ease[:, 1] = (0.019 + 0.041 * shin) * rear * smooth(0.76, 0.524, z)
    skirt.data.vertices.foreach_set("co", (p - ease).astype("f").ravel())
    skirt.shape_key_add(name="Basis")
    skirt.shape_key_add(name="Step clearance", from_mix=False).data.foreach_set(
        "co", p.astype("f").ravel()
    )
    fall = smooth(0.77, 0.32, z)
    bias = np.tanh(x / 0.115)
    forward = np.tanh((0.028 - y) / 0.095)
    drift = (
        np.column_stack((0.012 * forward, -0.050 * bias, 0.031 * forward * bias))
        * fall[:, None]
    )
    flare = (
        np.column_stack((0.027 * bias, -0.036 * forward, 0.02475 * forward**2))
        * fall[:, None]
    )
    # A trailing calf pushes on the rear half even before the two feet
    # are furthest apart. Leave room for the roll from heel onto toe.
    back = smooth(0.02, 0.126, y) * smooth(0.57, 0.35, z)
    # Only the heel underneath lifts its own fold. Let the central
    # panels fall vertically instead of inflating behind the legs.
    outer = smooth(0.045, 0.128, abs(x))
    flare[:, 1] += back * (0.086 * outer - 0.039)
    flare[:, 2] -= 0.016 * back
    for name, change in [("Lead left", drift), ("Lead right", -drift), ("Bell", flare)]:
        block = skirt.shape_key_add(name=name, from_mix=False)
        block.value = 0.0
        block.data.foreach_set("co", (p - ease + change).astype("f").ravel())
    values = []
    lag = speed = bell = 0.0
    # A heel passes the other ankle before the legs reach full extension.
    # Keep the space open through that crossing, release it at a stop.
    steps = np.pad(abs(np.asarray(strides)), 8, mode="edge")
    sweep = np.lib.stride_tricks.sliding_window_view(steps, 17).max(axis=1)
    for stride, clearing in zip(strides, smooth(0.03, 0.26, sweep)):
        speed = 0.68 * speed + 0.074 * (stride - lag)
        lag += speed
        bell = 0.84 * bell + 0.16 * abs(stride)
        offset = np.clip(lag - stride, -1, 1)
        values.append(
            [
                clearing,
                max(0, offset),
                max(0, -offset),
                min(1, 0.56 * abs(stride) + 0.44 * bell),
            ]
        )
    return values


def outfit(
    sc, arm, walk, o, offset, joints, indices, weights, out, level, sitting, profile
):
    """Fit the two lengths of cloth and the carver's tools to the working pose."""
    import rig
    from game import join_parts, reduce

    cloth = cotton(out)
    sash = drape(o, cloth, sitting)
    hem_motion = None

    def shoulder(v):
        x, _, z = v.co
        a = smooth(1.11, 1.29, z)
        b = smooth(1.32, 1.46, z) * smooth(0.07, 0.2, x)
        return {"spine_01": 1 - a, "spine_03": a - b, "clavicle_l": b}

    rig.attach(sash, arm, (shoulder(v) for v in sash.data.vertices))
    lower = settle(
        sc, arm, o, sash, offset, joints, indices, weights, sitting, profile, out
    )
    objects = [sash, lower]
    cloth_maps(lower, sash, level)
    if level:
        reduce(sash, [0, 1400 if sitting else 1700, 635, 204][level])
        reduce(lower, [0, 1750, 690, 232][level])
    else:
        reduce(lower, 6300 if sitting else 6550)
        finish(sash, False)
        finish(lower, True)
    if sitting:
        board = paddle(out)
        if level:
            reduce(board, [0, 448, 178, 66][level])
        else:
            join_parts(board, list(shavings(board.data.materials[0])))
        hand = arm.pose.bones["hand_r"]
        grip, blade = knife()
        if level:
            for part in (grip, blade):
                reduce(part, [0, 76, 32, 14][level])
        join_parts(blade, [grip])
        blade.data.transform(hand.bone.matrix_local @ hand.matrix.inverted())
        rig.attach(blade, arm, "hand_r")
        objects.extend((board, blade))
    else:
        sash.vertex_groups.clear()
        rig.attach(sash, arm, (shoulder(v) for v in sash.data.vertices))

        def hem(v):
            x, _y, z = v.co
            a = smooth(1.01, 0.66, z) * 0.975
            calf = smooth(0.61, 0.30, z) * 0.81
            b = smooth(-0.155, 0.155, x)
            return {
                "pelvis": 1 - a,
                "thigh_l": a * b * (1 - calf),
                "thigh_r": a * (1 - b) * (1 - calf),
                "calf_l": a * b * calf,
                "calf_r": a * (1 - b) * calf,
            }

        rig.attach(lower, arm, (hem(v) for v in lower.data.vertices))
        hem_motion = swing(lower, walk["strides"])
    objects.remove(sash)
    join_parts(lower, [sash])
    return objects, hem_motion
