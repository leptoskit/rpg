"""Settle one continuous, overlapping length of cotton around the bind pose."""

import hashlib
from pathlib import Path

import bpy
import cloth
import model
import numpy as np
from sculpt import smooth

# Horizontal sections of the dressed support in metres. Span both calves in
# the A-pose. Smooth across the hips so the tucked edge is free to slide.
SECTIONS = np.array(
    [
        [0.13, 0.222, -0.052, 0.158],
        [0.32, 0.218, -0.050, 0.153],
        [0.47, 0.206, -0.049, 0.125],
        [0.60, 0.195, -0.065, 0.095],
        [0.73, 0.195, -0.125, 0.097],
        [0.86, 0.194, -0.136, 0.12],
        [0.96, 0.197, -0.14, 0.13],
        [1.05, 0.169, -0.152, 0.093],
        [1.14, 0.132, -0.137, 0.064],
        [1.22, 0.142, -0.137, 0.084],
        [1.29, 0.144, -0.157, 0.088],
        [1.35, 0.139, -0.146, 0.092],
        [1.42, 0.156, -0.068, 0.093],
    ]
)
WIDTH, HEIGHT = 1.61, 1.17


def winding(angle, z, gap):
    levels, x, left, right = SECTIONS.T
    rx, front, back = (np.interp(z, levels, v) for v in (x, left, right))
    # Sections become flatter over the two thighs.
    power = 1 - 0.51 * smooth(0.91, 0.58, z)
    s, c = np.sin(angle), np.cos(angle)
    a = (rx + gap) * np.sign(s) * abs(s) ** power
    b = (
        0.5 * (front + back)
        - (0.5 * (back - front) + gap) * np.sign(c) * abs(c) ** power
    )
    return np.stack([a, b, z], axis=-1)


def support():
    angle, z = np.meshgrid(
        np.linspace(0, -2 * np.pi, 64, endpoint=False), np.linspace(1.42, 0.13, 69)
    )
    xyz = winding(angle, z, 0)
    a = np.arange(angle.size).reshape(angle.shape)[:-1]
    b = np.roll(a, -1, axis=1)
    faces = np.stack([a, b, b + 64, a + 64], axis=2).reshape(-1, 4).tolist()
    faces.extend([list(range(63, -1, -1)), list(range(angle.size - 64, angle.size))])
    return model.mesh("Closed support", xyz.reshape(-1, 3), faces, None, 0)


def place(u, v):
    top = smooth(0.37, 0, v)
    end = smooth(0.86, 0.997, u)
    # Wind once around the body. The last handspan of the cloth
    # crosses the first and gathers into the corner above the left hip.
    angle = (1 - u) * 7.86 - 0.54 + 1.01 * top * end
    # Turn the selvedge inward. Lift the tucked corner and let its outer
    # edge fall back towards the midline below the hip.
    turn = np.maximum(0.036 - HEIGHT * v, 0)
    z = 1.37 - HEIGHT * v - 2 * turn + 0.021 * end + 0.019 * np.cos(angle) * top
    gap = 0.014 + 0.017 * u + 0.008 * np.sin(angle * 11 + 1.9 * v)
    return winding(angle, z, gap)


def tie(u, v, xyz):
    turn = np.maximum(0.036 - HEIGHT * v, 0)
    end = smooth(0.88, 0.995, u)
    angle = (1 - u) * 8.78 - 0.14 + 0.62 * end
    pleat = np.sin(130 * u) * 0.002
    z = 1.37 - HEIGHT * v - 2 * turn + 0.036 * end + 0.018 * np.cos(angle) + pleat
    gap = 0.006 + 0.007 * u + pleat - 0.12 * turn
    # Draw only the last few centimetres into the tuck.
    tuck = end * smooth(0.080, 0.018, v)
    gap += 0.018 * end - 0.016 * tuck
    pins = winding(angle - 0.06 * tuck, z - 0.016 * tuck, gap)
    weight = smooth(0.104 + 0.035 * end, 0.047 + 0.017 * end, v * HEIGHT)
    return np.where(weight[:, :, None] > 0, pins, xyz), weight


def settle(sc, out, spacing):
    """The cached neutral grid is shared by every level and by the motion tests."""
    pattern = cloth.Pattern(
        "Lap wrap",
        WIDTH,
        HEIGHT,
        place,
        tie,
        spacing=spacing,
        bending=0.083,
        friction=1.3,
    )
    stamp = hashlib.sha256(str((spacing, bpy.app.version)).encode())
    stamp.update(Path(__file__).read_bytes().split(b"def cotton(")[0])
    stamp.update(Path(cloth.__file__).read_bytes())
    cache = out / ("tuck_" + stamp.hexdigest()[:12] + ".npy")
    if cache.exists():
        grid = np.load(cache, allow_pickle=False)
    else:
        collider = support()
        sc.render.fps = 24
        layer = cloth.settle(sc, collider, None, pattern)
        grid = np.array([v.co[:] for v in layer.data.vertices]).reshape(
            *pattern.shape, 3
        )
        for item in (layer, collider):
            data = item.data
            bpy.data.objects.remove(item, do_unlink=True)
            bpy.data.meshes.remove(data)
        np.save(cache, grid)
    if grid.shape != (*pattern.shape, 3) or not np.isfinite(grid).all():
        raise ValueError("Unexpected settled cotton grid")
    for axis in (1, 0):
        span = np.linalg.norm(np.diff(grid, axis=axis), axis=2).sum(axis)
        print(
            "Settled cut",
            axis,
            np.round(np.percentile(span, [0, 50, 100]), 4),
            flush=True,
        )
    return grid


def cotton(out):
    """Three fine undyed picks about a handspan apart."""
    import studio

    rng = np.random.default_rng(513)
    n = 1024
    y, x = np.mgrid[:n, :n]
    s = (y + 0.48 * np.sin(2 * np.pi * x / 128) + rng.normal(0, 0.21, x.shape)) / n
    stripe = np.zeros_like(s)
    for centre in (
        0.044,
        0.117,
        0.195,
        0.281,
        0.387,
        0.501,
        0.623,
        0.746,
        0.861,
        0.969,
    ):
        for offset in [-0.005, 0, 0.005]:
            stripe += np.exp(-(((s - centre - offset) / 0.00136) ** 4))
    grain = (
        1
        + 0.115 * rng.normal(size=s.shape)
        + 0.077 * rng.normal(size=(n, 1))
        + 0.07 * rng.normal(size=(1, n))
    )
    grain += 0.063 * np.sin(2 * np.pi * x / 3.2) + 0.046 * np.cos(2 * np.pi * y / 3.2)
    rgb = ([0.381, 0.166, 0.124] + stripe[:, :, None] * [0.369, 0.445, 0.410]) * grain[
        :, :, None
    ]
    tex = bpy.data.images.new("Red cotton", n, n, alpha=False)
    tex.pixels.foreach_set(np.dstack([rgb, np.ones_like(s)]).astype("f").ravel())
    tex.filepath_raw = str(out / "cotton.png")
    tex.file_format = "PNG"
    tex.save()
    m = studio.simple("Red cotton", (0.22, 0.032, 0.024), 0.86)
    tree = m.node_tree
    node = tree.nodes.new("ShaderNodeTexImage")
    node.image = tex
    tree.links.new(node.outputs[0], tree.nodes["Principled BSDF"].inputs["Base Color"])
    return m


def dress(grid):
    """Ease the settled folds around the fitted waist, from the tuck to the hem."""
    x, y, z = grid.transpose(2, 0, 1)
    v, u = np.mgrid[0 : 1 : complex(len(x)), 0 : 1 : complex(x.shape[1])]
    waist = np.exp(-(((z - 1.12) / 0.145) ** 2))
    hip = smooth(0.59, 0.77, z) * smooth(1.12, 0.95, z)
    x *= 0.93 - 0.20 * waist - 0.057 * hip
    y *= 0.935
    z *= 0.914
    y -= (y + 0.023) * 0.103 * waist
    # The cloth hangs vertically off the seat until the calf lifts it.
    lower = smooth(0.86, 0.62, z)
    x -= (
        np.sign(x)
        * smooth(0.117, 0.186, abs(x))
        * (
            0.59 * np.maximum(abs(x) - 0.178, 0)
            + smooth(0.084, 0.185, x) * (0.017 * lower + 0.013 * hip)
        )
    )
    y += 0.78 * np.maximum(0, -0.141 - y)
    y += lower * smooth(-0.022, -0.073, y) * (-0.137 - y) * 0.66
    y -= 0.85 * np.maximum(y - 0.123, 0)
    y += smooth(0.56, 0.18, z) * smooth(0.056, 0.129, y) * (0.125 - y) * 0.67
    x += (
        np.sign(x)
        * smooth(0.054, 0.186, abs(x))
        * smooth(0.61, 0.35, z)
        * (0.018 + 0.022 * smooth(-0.043, 0.08, y))
    )
    x *= 1 - 0.115 * smooth(0.075, 0.151, x) * smooth(1.24, 1.128, z) * smooth(
        0.78, 0.954, z
    )
    y += 0.02 * smooth(0.66, 0.34, z) * smooth(0.016, 0.115, y)
    # Compensate for bringing the legs together from the bind pose.
    hem = 0.222 + 0.014 * smooth(0.055, 0.179, abs(x))
    z += (hem[-1] - z[-1]) * smooth(0.21, 1, v)
    # Gather the outer selvedge at her left and let it drop across the knees.
    end = smooth(0.876, 1, u)
    fall = smooth(0.02, 0.8, v)
    inside = 1 - smooth(0.95, 1, u)
    edge = 0.062 - 0.088 * v
    x += end * (edge - x[:, -1:]) + 0.012 * end * inside * fall
    y -= end * (0.015 + 0.016 * fall + 0.008 * np.sin(91 * u + v * 2))
    lifted = smooth(0.816, 0.936, u)
    z += (0.061 * lifted - 0.048 * end) * fall
    # A shallow roll under tension follows the rib cage, turning down just
    # under the arm. The first two rows return inside against the skin.
    turn = np.maximum(0.031 - HEIGHT * v, 0)
    angle = (1 - u) * 8.78 - 0.14 + 0.62 * smooth(0.88, 0.995, u)
    s, c = np.sin(angle), np.cos(angle)
    roll = 0.0035 * np.sin(2 * np.pi * (v * HEIGHT - 0.017) / 0.033)
    depth = 0.009 * u + roll - 0.155 * turn
    rim = 1.186 + 0.037 * smooth(-0.22, 0.85, c) - 0.025 * s**6
    band = smooth(0.181, 0.036, v)
    x += band * ((0.122 + 0.63 * depth) * np.sign(s) * abs(s) ** 0.88 - x)
    front = 0.100 + 0.011 * smooth(1.23, 1.18, z)
    span = np.where(c > 0, front, 0.104)
    y += band * (-0.024 - (span + depth) * np.sign(c) * abs(c) ** 0.72 - y)
    z += band * (rim - abs(v * HEIGHT - 0.031) - z)
    # Creases meet at a raised point just inside the outside corner.
    pull = smooth(-0.054, -0.121, y) * smooth(0.34, 0.08, v) * smooth(0.021, 0.085, v)
    distance = np.hypot(0.097 - x, 0.022)
    ridge = np.sin(23.0 * np.arctan2(1.218 - z, distance))
    y -= pull * (0.007 + 0.010 * ridge) + 0.006 * end * band
    y -= (
        0.012
        * smooth(-0.036, -0.1, y)
        * smooth(1.024, 1.162, z)
        * smooth(1.225, 1.183, z)
    )
    knot = smooth(0.89, 1, u) * smooth(0.25, 0.052, v)
    x += knot * 0.022
    z += knot * (0.005 + 0.012 * np.sin(64 * u - 1.7))
    y -= knot * (0.002 + 0.007 * np.sin(109 * u + 13 * v))
    y -= 0.011 * smooth(0.945, 1, u) * smooth(0.021, 0.118, v)
    x -= (
        0.011
        * smooth(0.122, 0.171, x)
        * smooth(-0.06, -0.118, y)
        * smooth(0.36, 0.58, z)
    )
    y += 0.009 * smooth(0.054, 0.126, y) * smooth(0.64, 0.4, z)
    # Let gravity close the gap between the upper turn and her back.
    y -= 0.0015 * smooth(0.04, 0.089, y) * smooth(1.07, 1.165, z)
    # Pull the outer layer over the rounded fullness below the roll and
    # allow the front edge to hang over the inside turn at the knee.
    y += 0.78 * np.maximum(0, -0.165 - y)
    z -= 0.029 * smooth(0.9, 0.995, u) * smooth(0.14, 0.46, v) * smooth(1, 0.86, v)
    x += np.sign(x) * 0.004 * band * smooth(0.05, 0.105, abs(x))
    return grid


def bodice(height):
    z = height / 0.914
    mid = smooth(0.98, 1.12, z)
    upper = smooth(1.12, 1.29, z)
    return {"pelvis": 1 - mid, "spine_01": mid - upper, "spine_03": upper}


def weights(vertex):
    x, y, z = vertex.co
    z /= 0.914
    if z > 0.98:
        return bodice(vertex.co.z)
    leg = smooth(0.98, 0.66, z)
    shin = smooth(0.62, 0.27 + 0.143 * smooth(0.020, 0.116, y), z)
    left = smooth(-0.145, 0.145, x)
    return {
        "pelvis": 1 - leg,
        "thigh_l": leg * left * (1 - shin),
        "thigh_r": leg * (1 - left) * (1 - shin),
        "calf_l": leg * left * shin,
        "calf_r": leg * (1 - left) * shin,
    }


def arm_clearance(arm, take):
    """Keep forearms and wrists outside the folded edge during the backswing."""
    import rig
    from mathutils import Matrix, Quaternion

    bones = arm.data.bones
    bag = take.layers[0].strips[0].channelbag(take.slots[0])
    curves = {(c.data_path, c.array_index): c.keyframe_points for c in bag.fcurves}
    for side, sign in (("l", 1), ("r", -1)):
        chain = [part + "_" + side for part in ("upperarm", "lowerarm", "hand")]
        chain.insert(0, "clavicle_" + side)
        chest = bones[chain[0]].parent.matrix_local
        bind = [rig.local(bones[k]) for k in chain]

        def keys(name):
            return [
                curves[f'pose.bones["{name}"].rotation_quaternion', i] for i in range(4)
            ]

        tracks = [keys(k) for k in chain]
        for i in range(len(tracks[0][0])):
            orient = [Quaternion([c[i].co.y for c in row]) for row in tracks]
            pose = chest.copy()
            matrices = []
            for rest, q in zip(bind, orient):
                pose = pose @ rest @ q.to_matrix().to_4x4()
                matrices.append(pose)
            elbow, wrist = (m.translation for m in matrices[2:])
            clearance = max(
                (0.197 - sign * elbow.x) * smooth(0.21, 0.104, abs(elbow.y)) / 0.24,
                (0.259 - sign * wrist.x) * smooth(0.245, 0.115, abs(wrist.y)) / 0.45,
                0.0,
            )
            change = Matrix.Rotation(-sign * min(clearance, 0.38), 3, "Y")
            space = matrices[1].to_3x3()
            adjusted = orient[1] @ (space.inverted() @ change @ space).to_quaternion()
            for channel, value in zip(tracks[1], adjusted):
                channel[i].co.y = value


def outfit(sc, out, arm, take, level, spacing):
    import game
    import rig
    import wrap

    fps = sc.render.fps
    grid = dress(settle(sc, out, spacing))
    if level == 3:
        # Preserve separate supports over the calves when reducing the flat
        # back panel. A single triangle across them cuts through on the step.
        x, y, z = grid.transpose(2, 0, 1)
        y += (
            smooth(0.052, 0.126, y)
            * smooth(0.67, 0.366, z)
            * (0.009 + 0.013 * np.cos(x * 49))
        )
    sc.render.fps = fps
    arm_clearance(arm, take)
    h, w = grid.shape[:2]
    v, u = np.mgrid[0 : 1 : complex(h), 0 : 1 : complex(w)]
    obj = wrap.panel("Lap wrap", grid, np.stack((u, v), 2), cotton(out))
    for p in obj.data.polygons:
        p.flip()
    obj.data.update()
    game.reduce(obj, (10400, 3150, 1040, 360)[level])
    if level == 3:
        # A chord between distant points of the top turn needs extra clearance.
        for v in obj.data.vertices:
            _, y, z = v.co
            v.co.y -= 0.014 * smooth(-0.045, -0.121, y) * smooth(1.103, 1.172, z)
        obj.data.update()
    rig.attach(obj, arm, (weights(v) for v in obj.data.vertices))
    return [obj], swing(obj, take["strides"])


def swing(obj, strides):
    """Lag the loose corner behind the step and lift both hems at full reach."""
    obj.shape_key_add(name="Basis")
    rest = np.array([v.co for v in obj.data.vertices])
    x, y, z = rest.T
    fall = smooth(0.77, 0.32, z)
    side = np.tanh(x / 0.115)
    front = np.tanh((0.028 - y) / 0.095)
    lead = np.column_stack((0.012 * front, -0.050 * side, 0.031 * front * side))
    bell = np.column_stack((0.027 * side, -0.036 * front, 0.02475 * front**2))
    lead *= fall[:, None]
    bell *= fall[:, None]
    bell[:, 1] += 0.0495 * smooth(0.02, 0.126, y) * smooth(0.57, 0.35, z)

    # Follow the uncut panel so only the outside edge lags behind the knee.
    uv = np.empty((len(rest), 2))
    for loop, texel in zip(obj.data.loops, obj.data.uv_layers.active.data):
        uv[loop.vertex_index] = texel.uv
    free = smooth(0.84, 1, uv[:, 0]) * smooth(0.18, 0.95, uv[:, 1])
    for name, offset, drift in (
        ("Lead left", lead, -0.048),
        ("Lead right", -lead, 0.048),
        ("Bell", bell, 0.0),
    ):
        block = obj.shape_key_add(name=name, from_mix=False)
        points = rest + offset
        points += free[:, None] * [drift, -0.032, 0.012]
        if name == "Bell":
            points[:, 1] += (
                0.022
                * smooth(0.04, 0.129, points[:, 1])
                * smooth(0.548, 0.34, points[:, 2])
            )
        block.data.foreach_set("co", points.astype("f").ravel())

    lag = speed = lift = 0.0
    values = []
    for stride in strides:
        speed = 0.77 * speed + 0.08 * (stride - lag)
        lag += speed
        lift = 0.79 * lift + 0.21 * abs(stride)
        offset = np.clip(lag - stride, -1, 1)
        values.append(
            [max(0, offset), max(0, -offset), min(1, 0.56 * abs(stride) + 0.44 * lift)]
        )
    return values
