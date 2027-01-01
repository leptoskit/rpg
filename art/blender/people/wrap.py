"""Strip-woven cotton. The seated lap and the walking hem have different rest folds."""

import math

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from model import mesh
from sculpt import smooth
from strands import norm
from studio import simple

WIDTH = 1.54
LENGTH = 0.91
SASH_WIDTH = 0.465
SASH_LENGTH = 1.21
BELT_LENGTH = 1.895
BELT_WIDTH = 0.038


def cotton(out):
    """Broken runs of pale yarn at the selvedge of a handwoven indigo strip."""
    import weave

    n = 512
    rng = np.random.default_rng(1612)
    row, col = np.mgrid[:n, :n].astype("f")
    pick = row + 1.35 * np.sin(col / 94) + 0.62 * np.sin(col / 35 + row / 79)
    pick += 0.48 * rng.standard_normal(row.shape, dtype="f")
    warp = col + 0.74 * np.sin(row / 37 + col / 45)
    yarn = rng.random((n, 1), dtype="f")
    s = warp / n
    rgb = np.full((*row.shape, 3), [0.206, 0.230, 0.295], dtype="f")
    # A 20 mm band on each 110 mm strip. The picks interrupt even
    # the bright threads. Between bands a few more run over and under.
    for k, centre in enumerate(
        [
            0.012,
            0.022,
            0.039,
            0.056,
            0.063,
            0.078,
            0.092,
            0.109,
            0.122,
            0.133,
            0.153,
            0.173,
            0.19,
            0.315,
            0.541,
            0.715,
            0.928,
        ]
    ):
        width = (0.0016, 0.0029, 0.0035, 0.0019, 0.0021)[k % 5]
        edge = smooth(width + 0.0025, width - 0.0015, abs(s - centre))
        over = np.sin(pick * 0.51 + 3 * k) > -0.13
        broken = (
            0.16 + 0.34 * over + 0.50 * rng.random((n // 8, 1), dtype="f").repeat(8, 0)
        )
        light = (0.86 if centre < 0.2 else 0.51) * edge * broken
        rgb += light[:, :, None] * (np.array([0.677, 0.62, 0.55], dtype="f") - rgb)
    # Slubs in the cross thread, with a few runs of undyed cotton.
    shade = (
        rng.standard_normal((n // 16, n // 16), dtype="f").repeat(16, 0).repeat(16, 1)
    )
    rgb *= (
        1 + 0.134 * shade + 0.087 * np.sin(0.32 * warp) + 0.078 * np.sin(0.51 * pick)
    )[:, :, None]
    for _ in range(112):
        i, j = rng.integers(n, size=2)
        rgb[i : i + rng.integers(1, 5), j : j + rng.integers(8, 76)] += rng.uniform(
            0.034, 0.19
        )
    for _ in range(212):
        i, j = rng.integers(n, size=2)
        rgb[i : i + rng.integers(4, 21), j : j + rng.integers(1, 4)] += rng.uniform(
            0.054, 0.26
        )
    weave.spin(rgb, warp, pick, yarn, rng)
    # Undyed warp at the edge. The roots sample the adjacent running stitch.
    rgb[20:38, 22:40] = [0.78, 0.704, 0.58]
    tex = bpy.data.images.new("Indigo strips", n, n, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.clip(rgb, 0, 1), np.ones_like(row))).astype("f").ravel()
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


def drape(body, m, crest=(0.072, 0.12), reach=0.15):
    """Lay the flat strip on the bias, from the wearer's right hip to his left clavicle.

    crest is where the gathered cloth starts beside the neck and how far it
    spreads along the shoulder. reach is how far out it lies on the chest.
    """
    import thread_length

    tree = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    v, u = np.mgrid[-1:1:53j, 0:1:49j]
    t = np.abs(v)
    side = np.sign(v)
    theta = math.radians(37.5)
    c, s = math.cos(theta), math.sin(theta)
    # Rotate both fabric directions together. Each half starts on the
    # tangent plane at the breastbone, then turns around the ribs.
    across = (u - 0.5) * SASH_WIDTH
    rise = (1 - t) * SASH_LENGTH / 2
    pleated = 0.70 * across
    diagonal = c * pleated + s * rise
    height = c * rise - s * pleated
    gather = smooth(0.38, 0.10, t)
    tucked = smooth(0.67, 1.0, t)
    z = 1.007 + height
    z += s * pleated * (gather + tucked)
    z -= 0.044 * u * gather
    z += 0.009 * tucked
    # Five soft box pleats store the spare width on the shoulder.
    phase = math.tau * (5 * u + 0.055 * np.sin(6 * u + 3 * t) + 0.023 * v)
    furrow = np.cos(phase)
    fold = (0.009 + 0.004 * np.sin(np.pi * t)) * furrow + 0.002 * np.cos(
        2 * phase + 0.72
    )
    shoulder = crest[0] + crest[1] * u + 0.018 * np.sin(phase)
    q = diagonal - 0.104
    x = (1 - gather) * q + gather * shoulder
    x = np.minimum(x, reach + 0.042 * gather)
    x = np.maximum(x, -0.151)
    z += gather * (0.012 + 0.009 * furrow)
    # Tuck the short edges under the two turns. Keep the long threads
    # on their diagonal until they turn out of sight around the ribs.
    fan = smooth(0.05, 0.41, t)
    a = q / 0.144
    a = np.clip(a, -1.95, 1.77)
    a += (1.79 - a) * smooth(0.78, 1.0, u) * fan
    a += smooth(0.13, 0, u) * smooth(0.53, 0.87, t) * (-1.83 - a)
    z = np.maximum(z, 0.994 - 0.011 * np.cos(a))
    y = 0.012 * np.ones_like(x)
    for i, j in np.ndindex(x.shape):
        k = side[i, j]
        if not k:
            continue
        point = x[i, j], k * 0.32, z[i, j]
        hit = tree.ray_cast(point, (0, -k, 0), 0.46)[0]
        rim = max(0.068, k * hit.y if hit else 0)
        relief = fold[i, j]
        turn = smooth(1.34, 1.19, z[i, j])
        y[i, j] += smooth(0, 0.164, t[i, j]) * (k * (rim + 0.022 + relief) - 0.012)
        if turn:
            direction = np.sin(a[i, j]), k * np.cos(a[i, j]), 0
            origin = (0, -0.009, min(1.235, z[i, j]))
            hit = tree.ray_cast(origin, direction, 0.28)[0]
            if hit is None:
                raise ValueError(f"Missed ribs at {origin}")
            gap = (
                0.007
                + (0.016 + relief) * smooth(1.014, 1.137, z[i, j])
                + 0.003 * (k < 0)
            )
            x[i, j] += turn * (hit.x + direction[0] * gap - x[i, j])
            y[i, j] += turn * (hit.y + direction[1] * gap - y[i, j])
    grid = np.stack((x, y, z), 2)
    # Carry the outer courses round the armhole instead of leaving
    # surplus length in the few centimetres above the clavicle.
    for _ in range(4):
        grid[1:-1] += 0.18 * (grid[:-2] + grid[2:] - 2 * grid[1:-1])
    grid = sample_lines(grid.swapaxes(0, 1), 53).swapaxes(0, 1).copy()
    flat = np.stack((across, SASH_LENGTH * v / 2), 2)
    thread_length.constrain(grid, flat)
    return panel("Shoulder cloth", grid, np.stack((4 * u, 6 * v), 2), m)


def standing(sc, collision, material, out, length=LENGTH):
    """Roll the top of a long wrapper and tuck its outer edge over the left hip."""
    import hashlib
    from pathlib import Path

    import cloth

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

    pattern = cloth.Pattern("Lap wrap", WIDTH, length, place, tie, bending=0.045)
    # The four budgets must all decimate the same settled folds. Invalidate
    # the cached points when the cut, solver or posed collider changes.
    h, w = pattern.shape
    v, u = np.mgrid[0 : 1 : complex(h), 0 : 1 : complex(w)]
    start = place(u, v)
    tied, pin = tie(u, v, start.copy())
    # Weighting the finished cloth cannot change the unbound simulation.
    solver = Path(cloth.__file__).read_bytes().split(b"\n\ndef bridge(")[0]
    stamp = hashlib.sha256(solver)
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
    # Keep the wound selvedge at the same gauge as the hanging cloth.
    import thread_length

    thread_length.constrain(grid, np.stack((u * pattern.width, v * length), 2))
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


def cloth_maps(lower, sash, roll, level, *, folds=fold_map):
    """Reserve separate UV1 rectangles for the wrapper, roll and shoulder."""
    import occlusion

    material = lower.data.materials[0]
    tree = material.node_tree
    bs = tree.nodes["Principled BSDF"]
    for obj in (lower, sash, roll):
        me = obj.data
        uv = np.empty((len(me.loops), 2), dtype="f")
        me.uv_layers[0].data.foreach_get("uv", uv.ravel())
        if obj == lower:
            uv /= [14, 8]
            uv[:] = uv * [0.98, 0.64] + [0.01, 0.01]
        elif obj == sash:
            uv /= [4, 12]
            uv[:] = uv * [0.98, 0.28] + [0.01, 0.85]
        else:
            uv[:] = uv[:, ::-1] / [21, 0.35] * [0.98, 0.025] + [0.01, 0.669]
        drape = me.uv_layers.new(name="Drape")
        drape.data.foreach_set("uv", uv.ravel())
        me.uv_layers.active_index = 0
        me.uv_layers[0].active_render = True
    # Only the garment, in its settled pose. Keep the baked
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
    roll.select_set(True)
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
        rgb = folds(lower)
    else:
        import weave

        rgb = weave.normal(512, 64, 64)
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


def paddle(out, *, rounded=False):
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
    if rounded:
        # Use closely spaced sections at the nose. Keep a narrow land
        # along each side for the bevel left by the last knife passes.
        nose = np.linspace(0, 1.54, 12)
        t, a = np.meshgrid(
            np.r_[np.arange(47) * 0.02, 0.938 + 0.062 * np.sin(nose)],
            np.linspace(0, 2 * np.pi, 17),
            indexing="ij",
        )
    else:
        t, a = np.mgrid[0:1:51j, 0:6.2831853:13j]
        t[-2:] = [[0.986], [1.0]]
    width = np.interp(
        t,
        [0, 0.02, 0.05, 0.48, 0.61, 0.76, 0.9, 0.96, 0.986, 1],
        [0.002, 0.021, 0.016, 0.018, 0.04, 0.072, 0.065, 0.057, 0.042, 0.004],
    )
    width[1:-2] = (width[:-3] + 2 * width[1:-2] + width[2:-1]) * 0.25
    thickness = (0.014 - 0.0035 * smooth(0.48, 0.68, t)) * np.sin(a)
    if rounded:
        width[-len(nose) :] = 0.062 * np.cos(nose[:, None])
        thickness += 0.0017 * smooth(0.851, 0.91, t) * np.sin(3 * a)
        thickness[-len(nose) :] *= 0.40 + 0.60 * np.cos(nose[:, None])
    axis = norm(np.array([1, 0.018, 0.225]))
    side = norm(np.cross(axis, [0, -1, 0.45]))
    normal = np.cross(axis, side)
    points = (
        [-0.745, -0.488, 0.452]
        + 1.127 * t[:, :, None] * axis
        + (width * np.cos(a))[:, :, None] * side
        + thickness[:, :, None] * normal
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
    if rounded:
        for face in obj.data.polygons:
            if face.center.x > 0.256 and abs(face.normal.dot(side)) > 0.27:
                face.use_smooth = False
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


def knife(*, fitted=False):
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
    if fitted:
        # Cross sections through the closed fist on the fitted rig. Keep
        # the bolster and the edge in the original cutting plane.
        centre = np.array(
            [
                [-157, -472, 686, 6],
                [-156, -472, 686, 9],
                [-154, -472, 686, 11],
                [-150, -472, 685, 12],
                [-142, -473, 683, 10],
                [-134, -471, 682, 9],
                [-126, -468, 681, 9],
                [-110, -470, 682, 11.6],
                [-94, -467, 682, 12],
                [-78, -468, 681, 10],
                [-65, -466, 678, 10],
                [-49, -476, 670, 11],
                [-38, -484, 665, 12],
                [-34, -485, 663, 10],
            ]
        )
        r = centre[:, 3, None] * (1 + 0.035 * np.sin(3 * angle + 2 * x))
        grip_mm = centre[:, None, :3] - [-150, -482, 706]
        grip_mm = (
            grip_mm
            + (0.84 * r * np.cos(angle))[:, :, None] * side
            + (r * np.sin(angle))[:, :, None] * up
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


def settle(
    sc, arm, o, sash, offset, joints, indices, weights, sitting, profile, out, level
):
    """Run the cotton against the full posed thighs before removing any hidden skin."""
    import bake
    import bmesh
    import rig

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
    lower, pattern = standing(sc, collision, sash.data.materials[0], out)
    if sitting:
        import sitting as seat

        bpy.data.objects.remove(collision, do_unlink=True)
        collision = moving
        rig.sit(arm)
        seat.settle(sc, arm, collision, lower, pattern, out)
        bpy.context.view_layer.objects.active = collision
        bpy.ops.object.modifier_apply(modifier="Skeleton")
        collision.parent = None
    sash = settle_shoulder(sc, sash, collision, level)
    bpy.data.objects.remove(collision, do_unlink=True)
    sc.frame_set(0)
    return lower, pattern, sash


def settle_shoulder(sc, sash, collision, level):
    """Let the pleated length find the chest, with both ends held at the waist."""
    import time

    start = time.monotonic()
    if not collision.modifiers.get("Knees"):
        collision.modifiers.new("Knees", "COLLISION")
    collision.collision.thickness_outer = 0.008
    collision.collision.cloth_friction = 3
    bpy.context.view_layer.objects.active = sash
    bpy.ops.object.modifier_apply(modifier="Skeleton")
    sash.parent = None
    sash.vertex_groups.clear()
    tuck = sash.vertex_groups.new(name="Tucked ends")
    for row in range(53):
        locked = row in (0, 1, 25, 26, 27, 51, 52)
        tuck.add(
            list(range(49 * row, 49 * (row + 1))), 1.0 if locked else 0.58, "REPLACE"
        )
    tuck.add(
        [i * 49 + j for i in range(17, 35) for j in range(46, 49)], 0.97, "REPLACE"
    )
    for row in (*range(13), *range(40, 53)):
        tuck.add([row * 49 + i for i in (0, 1, 47, 48)], 1.0, "REPLACE")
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
    return clearance(sash, collision, level)


def sample_lines(grid, count):
    """Space vertices by the distance along each fold before enforcing the gauge."""
    lines = []
    for row in grid:
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(row, axis=0), axis=1))]
        t = np.linspace(0, d[-1], count)
        lines.append(np.stack([np.interp(t, d, coord) for coord in row.T], 1))
    return np.array(lines)


def clearance(o, body, level):
    """Conform the gathered rectangle to the posed chest with the weave intact."""
    import thread_length
    from mathutils import Vector

    tree = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    # Thirteen columns cannot fold five pleats. Settle the far cuts where the
    # grid still can, then lay the coarse one over the outside of the folds.
    height, width = SASH_CUTS[min(level, 1)]
    grid = np.array([v.co[:] for v in o.data.vertices]).reshape(53, 49, 3)
    grid[:, 1:-1] = 0.65 * grid[:, 1:-1] + 0.175 * (grid[:, 2:] + grid[:, :-2])
    # Preserve the pleat spacing when budgeting each crossing.
    grid = sample_lines(grid, width + 1)
    grid = sample_lines(grid.swapaxes(0, 1), height + 1).swapaxes(0, 1).copy()
    v, u = np.mgrid[-0.5 : 0.5 : complex(height + 1), 0 : 1 : complex(width + 1)]
    flat = np.stack((u * SASH_WIDTH, v * SASH_LENGTH), 2)
    for iteration in range(8):
        # Bend along each warp before correcting any residual extension.
        grid[1:-1] += 0.32 * (grid[2:] + grid[:-2] - 2 * grid[1:-1])
        for p in grid.reshape(-1, 3):
            hit, n, _, _ = tree.find_nearest(Vector(p), 0.072)
            if hit is None:
                continue
            distance = (Vector(p) - hit).dot(n)
            if distance < 0.008:
                p[:] = hit + n * 0.009
            elif distance > 0.037 and iteration < 2:
                p[:] = hit + n * (0.037 + 0.28 * (distance - 0.037))
        thread_length.constrain(grid, flat)
    print(
        "Shoulder strain",
        *[round(abs(s).max(), 4) for s in thread_length.strain(grid, flat)],
        flush=True,
    )
    if level > 1:
        height, width = SASH_CUTS[level]
        grid = fit_grid(grid, stations(width, height))
        # What is left of a pleat in two columns is a tooth on his shoulder.
        for _ in range(2):
            grid[:, 1:-1] = (grid[:, :-2] + 2 * grid[:, 1:-1] + grid[:, 2:]) / 4
        v, u = np.mgrid[-0.5 : 0.5 : complex(height + 1), 0 : 1 : complex(width + 1)]
        # The average lies between the crests and the hollows. Stand it on the
        # crests, where his outline is. Both ends stay tucked in the roll.
        out = np.array(
            [tree.find_nearest(Vector(p))[1] for p in grid.reshape(-1, 3)]
        ).reshape(grid.shape)
        grid += (LOFT[level] * smooth(0.5, 0.38, abs(v)))[:, :, None] * out
    material = o.data.materials[0]
    bpy.data.objects.remove(o, do_unlink=True)
    return panel("Shoulder cloth", grid, np.stack((u * 4, v * 12), 2), material)


def belt(arm, material, sitting, level):
    """A separate soft roll makes two turns, crossing on the wearer's left."""
    import rig
    import thread_length

    rows, cols = [(6, 138), (4, 80), (3, 52), (2, 36)][level]
    v, u = np.mgrid[0 : 1 : complex(rows + 1), 0 : 1 : complex(cols + 1)]
    a = 0.05 + 2.17 * math.tau * u
    crest = 0.007 * np.sin(np.pi * v + 0.16 * np.sin(3 * a))
    step = 0.022 * (u * 2.17 - 1.1) + 0.004 * np.sin(2 * a + 4 * u)
    r = (
        crest
        + 0.0025 * np.sin(4 * a + 7 * u)
        + 0.003 * u
        + 0.002 * np.sin(8 * a + 3 * v)
    )
    x = (0.150 + r) * np.sin(a)
    y = -0.022 - (0.111 + r) * np.cos(a)
    z = 1.015 + (v - 0.5) * 0.033 + step - 0.017 * np.cos(a)
    z += 0.006 * np.sin(2 * a + 2 * u) - 0.029 * smooth(0.81, 1, u)
    grid = sample_lines(np.stack((x, y, z), 2), cols + 1)
    flat = np.stack((u * BELT_LENGTH, v * BELT_WIDTH), 2)
    thread_length.constrain(grid, flat)
    obj = panel("Two turns", grid, np.stack((v * 0.35, u * 21), 2), material)
    rig.attach(obj, arm, "pelvis")
    if sitting:
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier="Skeleton")
        obj.parent = None
    return obj


def finish(o, hem=None):
    """Return the cut edge under the cloth and break the hem with loose yarn."""
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.normal_update()
    maps = list(bm.loops.layers.uv.values())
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
    if hem is not None:
        from weave import ends

        points, roots = ends(*hem)
        for bundle, uv in zip(points, roots, strict=True):
            face = bm.faces.new([bm.verts.new(p) for p in reversed(bundle)])
            for loop in face.loops:
                loop[maps[0]].uv = (31 / 512, 29 / 512)
                loop[maps[1]].uv = uv * [0.98 / 14, 0.64 / 8] + [0.01, 0.01]
    bm.to_mesh(o.data)
    bm.free()


def waist(grid, v, length=LENGTH):
    """Spread the excess along the underlap instead of crimping the top edge."""
    u = np.linspace(0, 1, grid.shape[1])
    angle = np.linspace(-3.8, 10, 641)
    s, c = np.sin(angle), np.cos(angle)
    for i, d in enumerate(v[:, 0] * length - 0.06):
        weight = smooth(0.43, 0.18, d)
        if not weight:
            break
        hip = smooth(0, 0.29, d)
        x = (0.149 + 0.043 * hip) * s
        y = -0.022 + 0.042 * hip - (0.108 + 0.042 * hip) * c
        arc = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        t = (u - 0.5) * WIDTH + np.interp(np.pi + 0.08, angle, arc)
        a = np.interp(t, arc, angle)
        # Alternating layers sit one above the other at the left tuck.
        r = (
            0.007 * (u - 0.4)
            + 0.0035 * np.sin(12 * a + 9 * d)
            + 0.003 * np.cos(7 * a - 6 * d)
        )
        z = 1.018 - 0.019 * np.cos(a) + 0.006 * np.sin(2 * a) - d
        z += smooth(0.03, 0.24, d) * (0.031 + 0.012 * np.sin(a + 2 * d))
        bias = smooth(0.015, 0.14, d) * smooth(0.39, 0.20, d)
        r += (
            bias
            * 0.009
            * np.cos(77 * (d + 0.064 * np.sin(a)))
            * smooth(0.15, 0.95, np.cos(a))
        )
        guide = np.stack(
            (
                np.interp(t, arc, x) + r * np.sin(a),
                np.interp(t, arc, y) - r * np.cos(a),
                z,
            ),
            1,
        )
        grid[i] += weight * (guide - grid[i])


def gather_lap(rest, u, v, length=LENGTH):
    """Keep the back hanging from the hip line. Fan the outer 28 cm from the left tuck."""
    angle = np.linspace(-4 * math.pi, math.pi, 1201)
    s, c = np.sin(angle), np.cos(angle)
    along = WIDTH * (1 - u[0])
    piece = 0.28
    guide = rest.copy()
    for i, d in enumerate(v[:, 0] * length - 0.06):
        hip = smooth(0.0, 0.108, d)
        shin = smooth(0.23, 0.74, d)
        # A single convex section across both hips bridges the hollow.
        x = (0.149 + 0.041 * hip + 0.082 * shin) * s
        y = (
            -0.022
            + 0.038 * hip
            + 0.024 * shin
            - (0.107 + 0.051 * hip + 0.022 * shin) * c
        )
        dist = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        open_fold = smooth(0.012, 0.255, d)
        take = 0.188 * (1 - open_fold)
        # Keep the outer selvedge inside the last pleat. Ease the
        # gathered length into the front crossing, then release it.
        arc = np.interp(0.95 - 0.17 * open_fold, angle, dist)
        arc += hip * (np.interp(-np.pi + 0.052, angle, dist) + 0.5 * WIDTH - arc - take)
        arc = arc - along + take * np.minimum(along / piece, 1)
        a = np.interp(arc, dist, angle)
        layer = smooth(0.49, 0.79, u[i])
        fall = smooth(0.59, 0.15, d)
        phase = math.tau * (5 * along / piece + 0.41 - 1.2 * smooth(0, 0.32, d))
        pleats = (
            smooth(piece + 0.04, piece - 0.05, along) * smooth(0.0, 0.028, d) * fall
        )
        roll = 0.012 * pleats * np.cos(phase)
        r = 0.008 * layer - 0.004 + 0.0025 * np.sin(13 * a + 4 * d) + roll
        r += shin * 0.012 * smooth(0.28, 0.78, np.cos(a))
        r += 0.008 * pleats - 0.007 * smooth(0.034, 0, along)
        # Keep the back turn outside the sacrum and the returning
        # calf clear as the last foot comes to rest.
        r += 0.010 * smooth(0.15, 0.06, d) * smooth(0.3, 0.95, -np.cos(a))
        r += (
            0.018 * shin * smooth(0.42, 0.86, np.sin(a)) * smooth(0.04, 0.4, -np.cos(a))
        )
        z = 1.018 - 0.019 * np.cos(a) + 0.006 * np.sin(2 * a) - d
        z += smooth(0.01, 0.285, d) * (0.043 + 0.012 * np.sin(a + 2 * d))
        z += 0.005 * pleats * np.sin(phase)
        z += 0.021 * smooth(0.13, 0.0, d) * smooth(0.05, 0.9, np.cos(a))
        guide[i, :, 0] = np.interp(arc, dist, x) + r * np.sin(a)
        guide[i, :, 1] = np.interp(arc, dist, y) - r * np.cos(a)
        guide[i, :, 2] = z
    return guide


def straight_warp(points, flat):
    """Alternate the falling warp and the cross-thread length constraints."""
    import thread_length

    # Leave the first ten centimetres free to gather under the knot.
    start = np.searchsorted(flat[:, 0, 1], flat[0, 0, 1] + 0.10)
    hanging = points[start:]
    t = np.linspace(0, 1, len(hanging))[:, None, None]
    for _ in range(160):
        hanging[:] = (1 - t) * hanging[0] + t * hanging[-1]
        thread_length.constrain(points, flat)
        deviation = thread_length.warp_deviation(hanging)
        if deviation <= 0.005:
            return
    raise ValueError(f"Resting warp still bends by {deviation * 1000:.1f} mm")


def shape_hem(rest, lift, sign):
    """Ease the overlap as the legs separate, following the available cloth length."""
    z = rest[:, :, 2]
    centre = z.mean(1)
    shin = smooth(0.64, 0.38, centre)
    hem = smooth(0.775, 0.51, centre)
    rx = 0.195 + shin * 0.048 + 0.012 * hem + lift * 0.012 * hem
    ry = 0.16 + shin * 0.023 + lift * 0.038 * hem
    # Use arc length along a rounded section, so the outer selvedge can
    # slide over the inner one instead of stretching at the side seams.
    if sign:
        # The returning foot can be beside the other one or out to the
        # side during a turn. Trade depth for width in the passing cut.
        rx += 0.032 * (1 - lift) * hem * shin
    theta = np.linspace(-1.4, 8.2, 401)
    s, c = np.sin(theta), np.cos(theta)
    radius = (np.abs(s) ** 2.8 + np.abs(c) ** 2.8) ** (-1 / 2.8)
    u = np.linspace(0, 1, rest.shape[1])
    guide = rest.copy()
    for i in np.nonzero(hem)[0]:
        x = rx[i] * radius * s
        y = ry[i] * radius * (-c) + 0.038 + shin[i] * 0.012
        y -= sign * 0.017 * shin[i] * np.tanh(x / 0.115)
        y -= 0.056 * hem[i] * smooth(0.15, 0.02, abs(x)) * smooth(0.0, -0.084, y)
        arc = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        t = (u - 0.5) * WIDTH + np.interp(np.pi + 0.052, theta, arc)
        a = np.interp(t, arc, theta)
        pleat = 0.004 * np.sin(13 * a + 3 * centre[i]) + 0.002 * np.sin(19 * a)
        pleat += 0.007 * smooth(0.865, 1.0, u)
        guide[i, :, 0] = np.interp(t, arc, x) + pleat * np.sin(a)
        guide[i, :, 1] = np.interp(t, arc, y) - pleat * np.cos(a)
        if sign:
            y0 = guide[i, :, 1]
            x0 = guide[i, :, 0]
            y0 -= (
                (0.145 * lift - 0.063)
                * smooth(0.245, 0.123, abs(x0))
                * smooth(0.025, -0.09, y0)
            )
            # Allow the back panel to follow the trailing calf. Keep
            # the front opening and the pocket on either side intact.
            pull = np.clip((0.86 - centre[i]) / 0.57, 0, 1)
            y0 -= 0.023 * np.sin(np.pi * pull) * smooth(0.022, 0.168, y0)
            y0 += (0.020 + 0.038 * smooth(0.18, 0.07, abs(x0))) * smooth(0.08, 0.18, y0)
        guide[i, :, 2] += shin[i] * (lift * 0.022 + sign * 0.018 * np.sin(2 * a))
    result = rest + hem[:, None, None] * (guide - rest)
    if sign:
        _, y, z = result.transpose(2, 0, 1)
        # Ease over the seat and the leading knee, before enforcing
        # yarn length. The cut at rest remains the same width.
        y += (
            0.009
            * smooth(0.028, 0.105, y)
            * smooth(1.01, 0.90, z)
            * smooth(0.715, 0.90, z)
        )
        y -= (
            0.052
            * smooth(0.035, -0.094, y)
            * smooth(0.813, 0.59, z)
            * smooth(0.32, 0.55, z)
        )
        y -= (
            0.009
            * smooth(0.017, -0.10, y)
            * smooth(0.9, 0.63, z)
            * smooth(0.55, 0.68, z)
        )
        # Let the inner selvedge clear the knee before the outer edge
        # catches up. At passing, let both panels hang near the calf.
        lap = 0.004 * smooth(0.64, 0.94, u) - 0.012 * smooth(0.30, 0.023, u)
        y += lap * smooth(0, -0.135, y) * smooth(0.834, 0.49, z)
        y -= 0.044 * (1 - lift) * smooth(0.03, 0.19, y) * smooth(0.84, 0.21, z)
        y += 0.018 * (1 - lift) * smooth(0.016, -0.10, y) * smooth(0.48, 0.24, z)
    return result


def walking_cuts(rest):
    """Four corners of the phase and heel-lift blend, all in material space."""
    for lift, phase in enumerate(("Passing", "Reaching")):
        for sign, side in ((1, "left"), (-1, "right")):
            yield phase + " " + side, shape_hem(rest, lift, sign)


CUTS = [(74, 43), (42, 20), (26, 13), (16, 7)]
SASH_CUTS = [(64, 40), (36, 21), (24, 13), (14, 8)]
# How far the pleats stand out from their average past level 1, in metres.
LOFT = {2: 0.005, 3: 0.007}


def stations(width, height):
    """Evenly spaced warps and wefts, as fractions of a cut."""
    return np.linspace(0, 1, width + 1), np.linspace(0, 1, height + 1)


def fit_grid(points, stations):
    """Fit a coarse grid to the entire settled surface, including the folds between its vertices."""

    def projection(count, kept):
        # Each fine crossing interpolates between two retained neighbours.
        # Solve the least-squares fit along each thread direction in turn.
        at = np.linspace(0, 1, count)
        basis = np.stack([np.interp(at, kept, row) for row in np.eye(len(kept))], 1)
        return np.linalg.pinv(basis)

    u, v = stations
    rows = projection(len(points), v)
    cols = projection(points.shape[1], u)
    return np.einsum("ij,jkl,mk->iml", rows, points, cols, optimize=True)


def game_cut(
    lower,
    pattern,
    sitting,
    level,
    out,
    wearer="dad",
    *,
    stations=None,
    restore=True,
):
    """Keep complete warp and weft lines at every budget, including at the roll.

    stations fits a coarse grid to the near cut. restore then brings its yarns
    back to length. Without it the grid stays on the fitted surface, shorter
    than its yarn where the near cloth is gathered.
    """
    import thread_length
    from skin_from_target import sample

    width, height = CUTS[0 if stations is not None else level]
    h, w = pattern.shape
    grid = np.array([v.co[:] for v in lower.data.vertices]).reshape(h, w, 3)
    v, u = np.mgrid[0 : 1 : complex(height + 1), 0 : 1 : complex(width + 1)]
    # The separate belt conceals the top six centimetres of the
    # simulated tie. Cut at its fold and retain the original UV pitch.
    v = (0.06 + v * (pattern.height - 0.06)) / pattern.height
    flat = np.stack((u * pattern.width, v * pattern.height), 2)
    rest = sample(grid, np.stack((u * (w - 1), v * (h - 1)), 2))
    binding = None
    if sitting:
        thread_length.constrain(rest, flat)
        cuts = [("Seated", rest)]
    else:
        waist(rest, v, pattern.height)
        # Use the open shape to bind the motion. The tuck releases as
        # the feet separate, without moving the skinned stride samples.
        binding = shape_hem(rest, -0.08, 0)
        thread_length.constrain(binding, flat)
        # At 16 intervals the 56 mm gathers alias across 96 mm cells.
        # Carry the open fold used for skinning instead of pinching the
        # sides through the calves when straightening the hanging threads.
        if level == 3 and stations is None:
            neutral = binding.copy()
        else:
            neutral = gather_lap(rest, u, v, pattern.height)
            straight_warp(neutral, flat)
        cuts = [("Rest", neutral), *walking_cuts(rest)]
        for _, points in cuts[1:]:
            thread_length.constrain(points, flat)
        rest = cuts[0][1]
    if stations is not None:
        # Settle the gathers where the grid still resolves them. Fit the
        # retained lines to the whole surface and restore their yarn lengths.
        cuts = [(name, fit_grid(points, stations)) for name, points in cuts]
        if binding is not None:
            binding = fit_grid(binding, stations)
        u, v = np.meshgrid(*stations)
        v = (0.06 + v * (pattern.height - 0.06)) / pattern.height
        height, width = np.array(u.shape) - 1
        flat = np.stack((u * pattern.width, v * pattern.height), 2)
        for name, points in cuts if restore else ():
            if name == "Rest":
                # Alternate the hanging outline and the thread lengths.
                # Restoring lengths alone pushes the gathers out at the hip.
                outline = points[:, :, :2].copy()
                for _ in range(18):
                    points[:, :, :2] = (points[:, :, :2] + outline) / 2
                    thread_length.constrain(points, flat)
            else:
                thread_length.constrain(points, flat)
        rest = cuts[0][1]

    label = "seat" if sitting else "walk"
    thread_length.chart(
        out / f"cycles_{wearer}_threads_{label}_L{level}.png", cuts, flat
    )

    material = lower.data.materials[0]
    mesh = lower.data
    bpy.data.objects.remove(lower, do_unlink=True)
    bpy.data.meshes.remove(mesh)
    lower = panel("Lap wrap", rest, np.stack((u * 14, v * 8), 2), material)
    me = lower.data
    coords = np.stack((0.01 + 0.98 * u, 0.01 + 0.64 * v), 2).reshape(-1, 2)
    uv = me.uv_layers.new(name="Drape")
    uv.data.foreach_set(
        "uv", coords[[loop.vertex_index for loop in me.loops]].astype("f").ravel()
    )
    me.uv_layers.active_index = 0
    me.uv_layers[0].active_render = True
    if not level:
        finish(lower, (rest[-1], np.stack((14 * u[-1], 8 * v[-1]), 1)))
    if len(cuts) > 1:
        # The folded edge and fringe follow the point they grow from.
        # UV1 carries the roots even where the fringe samples undyed yarn.
        source = np.zeros((len(me.vertices), 2))
        source[[loop.vertex_index for loop in me.loops]] = [
            a.uv[:] for a in me.uv_layers[1].data
        ]
        source = (source - [0.01, 0.01]) / [0.98, 0.64]
        col = np.rint(np.interp(source[:, 0], u[0], np.arange(width + 1))).astype(int)
        row = np.rint(np.interp(source[:, 1], v[:, 0], np.arange(height + 1))).astype(
            int
        )
        base = np.array([v.co for v in me.vertices])
        # One weight split for each warp from knot to fringe. Keep
        # the bind height for release at the waist and the knee.
        height_at_root = base[:, 2] + (binding - rest)[row, col, 2]
        binding = np.column_stack((binding[-1, col, :2], height_at_root))
        lower.shape_key_add(name="Basis")
        for name, points in cuts[1:]:
            block = lower.shape_key_add(name=name, from_mix=False)
            shaped = base + (points - rest)[row, col]
            block.data.foreach_set("co", shaped.astype("f").ravel())
    return lower, binding


def swing(strides):
    """Blend between complete lengths of cotton, with a little lag at the heel."""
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
        left = 0.5 + 0.5 * np.clip(lag - stride, -1, 1)
        lift = min(1, 0.56 * abs(stride) + 0.44 * bell)
        values.append(
            [clearing * a * b for a in (1 - lift, lift) for b in (left, 1 - left)]
        )
    return values


def shoulder(co, side=1):
    """What carries the shoulder cloth: the ribs, then the collarbone it lies over."""
    x, _, z = co
    a = smooth(1.11, 1.29, z)
    b = smooth(1.32, 1.46, z) * smooth(0.07, 0.2, side * x)
    return {"spine_01": 1 - a, "spine_03": a - b, "clavicle_" + "rl"[side > 0]: b}


def hem(co):
    """What carries one warp of the wrapper, from its bind position at the hem."""
    import cloth

    x, y, z = co
    a = smooth(1.01, 0.85, z) * 0.975
    # The free ends cross the midline on a turn. Share the load
    # over the whole front, but keep the rear near the flexing knee.
    reach = 0.155 + 0.19 * smooth(0.03, -0.09, y)
    b = smooth(-reach, reach, x)
    turn = smooth(0.025, 0.12, y) * smooth(0.08, 0.15, abs(x))
    calf = (
        0.81 * smooth(0.61, 0.30, z) * (1 - turn) + 0.96 * smooth(0.615, 0.43, z) * turn
    )
    return cloth.bridge(co, a, b, calf)


def outfit(
    sc, arm, walk, o, offset, joints, indices, weights, out, level, sitting, profile
):
    """Fit the two lengths of cloth and the carver's tools to the working pose."""
    import rig
    from game import join_parts, reduce

    cloth = cotton(out)
    sash = drape(o, cloth)
    hem_motion = None
    rig.attach(sash, arm, (shoulder(v.co) for v in sash.data.vertices))
    lower, pattern, sash = settle(
        sc, arm, o, sash, offset, joints, indices, weights, sitting, profile, out, level
    )
    roll = belt(arm, cloth, sitting, level)
    cloth_maps(lower, sash, roll, level)
    # The far grids fold the gathers over themselves and through the roll when
    # they settle alone. Fit them to the near cut at their usual spacing.
    far = stations(*CUTS[level]) if level > 1 and not sitting else None
    lower, binding = game_cut(
        lower, pattern, sitting, level, out, stations=far, restore=False
    )
    objects = [sash, lower]
    if not level:
        finish(sash)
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
        rig.attach(sash, arm, (shoulder(v.co) for v in sash.data.vertices))
        rig.attach(lower, arm, (hem(co) for co in binding))
        hem_motion = swing(walk["strides"])
    objects.remove(sash)
    join_parts(lower, [sash, roll])
    return objects, hem_motion
