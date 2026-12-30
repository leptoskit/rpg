"""Golden cotton tied on the left shoulder over a closed, fitted lining."""

import bmesh
import boy_cloth
import boy_drape
import bpy
import cloth
import game
import numpy as np
import rig
import studio
import weave
from sculpt import smooth

KNOT = np.array([0.071, -0.018, 0.789])
# Height, half width, half depth and depth of the centre, in metres.
FORM = np.array(
    [
        [0.160, 0.115, 0.064, 0.024],
        [0.255, 0.108, 0.064, 0.014],
        [0.336, 0.108, 0.068, 0.005],
        [0.427, 0.108, 0.076, 0.002],
        [0.516, 0.101, 0.078, -0.003],
        [0.609, 0.088, 0.067, -0.003],
        [0.675, 0.088, 0.063, 0.000],
        [0.716, 0.098, 0.071, 0.007],
        [0.742, 0.098, 0.069, 0.010],
        [0.763, 0.088, 0.057, 0.010],
        [0.783, 0.074, 0.035, 0.009],
    ]
)


def support(z):
    levels, w, d, c = FORM.T
    return (np.interp(z, levels, column) for column in (w, d, c))


def woven_piece(z, v, triangles):
    """Follow the connected cotton from its hem, leaving the lining and tie out."""
    woven = (z < 0.28) & (v > 0.79)
    while True:
        count = woven.sum()
        woven[triangles[woven[triangles].any(1)]] = True
        if woven.sum() == count:
            return woven


def wind(u, v, *, lining=False):
    """Keep both corners high and the closed side just inside the bare arm."""
    angle = np.pi / 2 + u * 2 * np.pi
    if not lining:
        angle += (u - 0.5) * 0.64 * smooth(0.10, 0.33, v)
    turn = np.sin(angle)
    upper = 0.728 + 0.032 * turn + 0.010 * smooth(-0.9, 0.65, turn)
    hem = 0.207 + 0.007 * turn + 0.002 * np.cos(5 * angle)
    if lining:
        upper = (
            0.651
            + (0.038 + 0.012 * smooth(0.0, -0.59, np.cos(angle))) * np.cos(angle) ** 2
        )
        hem += 0.019
    z = upper * (1 - v) + hem * v
    w, d, c = support(z)
    gap = -0.002 if lining else 0.004 + u * 0.002
    x = (w + gap) * turn
    y = c - (d + gap) * np.cos(angle)
    if lining:
        # Fold the facing against her ribs beneath the armhole.
        roll = smooth(0.13, 0, v) * smooth(0.686, 0.652, z)
        x += roll * (0.068 * turn - x)
        y += roll * (-0.002 - 0.053 * np.cos(angle) - y)
        y *= 1 - 0.065 * smooth(0.14, 0, v) * smooth(0.003, 0.036, y)
        y += 0.009 * smooth(0.329, 0.221, z) * smooth(0, 0.048, y)
        return np.stack([x, y, z], 2)
    # A child can raise either arm without the selvedge crossing the upper arm.
    side = np.where(u < 0.5, 1, -1)
    bunch = smooth(0.36, 0.045, v) * smooth(0.19, 0.99, turn)
    y += bunch * side * (0.038 + 0.016 * v)
    x -= bunch * 0.017
    return np.stack([x, y, z], 2)


def gather(u, v, p):
    end = np.minimum(u, 1 - u)
    tie = smooth(0.165, 0.064, end) * smooth(0.109, 0, v)
    side = np.where(u < 0.5, 1, -1)
    phase = end * 152
    target = KNOT + np.stack(
        [
            0.007 * np.sin(phase) - 0.047 * end,
            side * (0.007 + 0.28 * v),
            0.005 * np.cos(phase) - 0.39 * v,
        ],
        2,
    )
    p += tie[:, :, None] * (target - p)
    grip = np.maximum(
        tie, smooth(0.107, 0.025, v) * (0.94 - 0.35 * smooth(0.32, 0.06, end))
    )
    return p, grip


WRAP = cloth.Pattern(
    "Shoulder wrapper",
    0.705,
    0.551,
    wind,
    gather,
    spacing=0.013,
    gsm=162,
    seconds=1.05,
    friction=0.52,
    bending=0.026,
)


def edges(u, v):
    """Measure the flat rectangle, including bias and bend constraints."""
    h, w = u.shape
    for y, x, t, c in [
        (1, 0, 1, 0.61),
        (0, 1, 0.90, 0.06),
        (1, 1, 0.65, 0.08),
        (1, -1, 0.65, 0.08),
        (2, 0, 0.052, 0.026),
        (0, 2, 0.052, 0.014),
    ]:
        a = np.s_[: h - y, max(0, -x) : min(w, w - x)]
        b = np.s_[y:, max(0, x) : min(w, w + x)]
        yield (
            a,
            b,
            np.hypot(WRAP.width * (u[b] - u[a]), WRAP.height * (v[b] - v[a])),
            t,
            c,
        )


def settle():
    rows, cols = WRAP.shape
    v, u = np.mgrid[0 : 1 : complex(rows), 0 : 1 : complex(cols)]
    anchor, pins = WRAP.tie(u, v, WRAP.place(u, v))
    free = (1 - pins)[:, :, None]
    p = anchor.copy()
    springs = list(edges(u, v))
    dt = 1 / 620
    velocity = np.zeros_like(p)
    for step in range(9000):
        previous = p.copy()
        velocity[:, :, 2] -= 9.81 * dt**2
        p += velocity * free
        for _ in range(3):
            boy_drape.relax(p, free, springs)
        x, y, z = p.transpose(2, 0, 1)
        w, d, c = support(z)
        # Slide down a continuous elliptical lining. Keep four cm of overlap.
        radius = np.hypot(x / w, (y - c) / d)
        stretch = np.maximum(0, (1.011 + 0.026 * u) / np.maximum(radius, 1e-6) - 1)
        x += x * stretch
        y += (y - c) * stretch
        opening = np.maximum(0, y[:, 0] - y[:, -1] + 0.041) * smooth(
            0.688, 0.605, z[:, 0]
        )
        y[:, 0] -= 0.38 * opening
        y[:, -1] += 0.38 * opening
        p += pins[:, :, None] * (anchor - p)
        delta = p - previous
        velocity = (
            delta * (0.92 - WRAP.friction * np.minimum(1, stretch * 30))[:, :, None]
        )
        if step % 10 == 0 and step * dt >= WRAP.seconds:
            speed = np.linalg.norm(delta, axis=2).max() / dt
            if speed < 0.001:
                print(
                    f"Yellow cotton {rows} x {cols} after {step * dt:.2f} s, peak {speed * 1000:.3f} mm/s"
                )
                break
    else:
        raise ValueError(f"Unsettled child wrapper, peak speed {speed:.5f} m/s")
    # Fan out from the knot at the left clavicle. Long folds on the
    # front follow the bias cut, slack across the hem falls straight.
    face = smooth(0.46, 0.60, u) * smooth(1.0, 0.90, u)
    distance = np.minimum(u, 1 - u)
    phase = 78 * distance / (1 + 1.1 * v) + 1.3 * np.sin(8 * v + 9 * u)
    tuck = np.sin(phase) + 0.38 * np.sin(phase * 1.85 + 0.83)
    tuck *= smooth(0, 0.05, distance) * smooth(0.49, 0.06, v)
    crease = np.cos(72 * u + 0.72 * np.sin(v * 5 + 7 * u)) + 0.48 * np.sin(
        105 * u + v * 4
    )
    # u advances from her right hip to her left. v runs down the cloth.
    diagonal = 36 * v + (40 + 32 * v) * (u - 0.76) + 1.1 * np.sin(13 * u - 5 * v)
    pull = np.sin(diagonal) + 0.27 * np.cos(diagonal * 1.7)
    pull *= (0.83 + 0.28 * np.sin(23 * v + 15 * u)) * face
    pull *= smooth(0.01, 0.14, v) * smooth(0.87, 0.39, v)
    offset = (
        0.0047
        + 0.0029 * tuck
        + 0.0053 * crease * smooth(0.21, 0.74, v)
        + 0.0091 * (pull + 0.40 * face)
    )
    p[:, :, 0] += offset * np.sin(2 * np.pi * u + np.pi / 2)
    p[:, :, 1] -= offset * np.cos(2 * np.pi * u + np.pi / 2)
    # Draw in the selvedge at the armpit. Leave the raised corners
    # running outside the shoulder, clear of both arm swings.
    x, y, z = p.transpose(2, 0, 1)
    side = smooth(0.548, 0.659, z) * smooth(0.746, 0.696, z)
    side *= smooth(0.064, 0.026, abs(y))
    x -= np.sign(x) * side * np.maximum(0, abs(x) - 0.081)
    # Fold the excess under. The hem turns upward a little towards the tie.
    hem = 0.201 + 0.006 * np.cos(2 * np.pi * u) + 0.003 * np.cos(5 * np.pi * u)
    hem += 0.005 * np.cos(17 * u + 0.3) + 0.0026 * np.sin(47 * u)
    # The outer edge follows the lower fold back into the overlap.
    y += 0.012 * np.sin(6 * v + 1) * smooth(0.88, 1, u) * smooth(0.28, 0.81, v)
    x -= 0.007 * smooth(0.954, 1, u) * smooth(0.33, 0.80, v)
    p[:, :, 2] += smooth(0.28, 1, v) * (hem - p[-1:, :, 2])
    # Turn the two corners up either side of the arm. Below the arm
    # they overlap, above it one rises in front and the other behind.
    tie = smooth(0.18, 0.05, distance) * smooth(0.661, 0.708, p[:, :, 2])
    tie *= smooth(0.789, 0.764, p[:, :, 2])
    edge = np.where(u < 0.5, 1, -1)
    y = p[:, :, 1]
    y += edge * tie * np.maximum(0, 0.059 + 0.009 * edge - edge * y)
    p[:, :, 0] -= tie * np.maximum(0, p[:, :, 0] - 0.080)
    y += 0.006 * smooth(0.331, 0.208, p[:, :, 2]) * smooth(0, 0.057, y)
    # Scoop down beneath her bare arm, rising to the chest on either side.
    scoop = smooth(-0.051, -0.082, x) * smooth(0.068, 0.006, abs(y))
    z -= 0.046 * smooth(0.555, 0.696, z) * scoop
    x += (
        0.008
        * smooth(-0.052, -0.079, x)
        * smooth(0.608, 0.667, z)
        * smooth(0.069, 0.036, y)
    )
    # Ease the gathered cloth over the top of the shoulder blade.
    shoulder = smooth(0.025, 0.054, x) * smooth(0.695, 0.748, z)
    shoulder *= smooth(0.78, 0.765, z)
    y += shoulder * 0.008 * smooth(0.008, 0.038, y)
    z += 0.006 * shoulder * smooth(0.715, 0.768, z)
    return p, np.stack((u, 1 - v), 2)


def cotton(out):
    """Four undyed stripes, two narrow above and two broad at the hem."""
    n = 1536
    rng = np.random.default_rng(1612)
    row, col = np.mgrid[:n, :n].astype("f")
    pick = (
        row + 1.3 * np.sin(col / 110) + 0.33 * rng.standard_normal(row.shape, dtype="f")
    )
    warp = col + 0.91 * np.cos(row / 49 + col / 71)
    v = 1 - pick / n
    yarn = rng.random((n, 1), dtype="f")
    rgb = np.full((*v.shape, 3), [0.584, 0.321, 0.014], dtype="f")
    for centre, width in [
        (0.096, 0.0027),
        (0.107, 0.0027),
        (0.844, 0.013),
        (0.902, 0.013),
    ]:
        band = smooth(width + 0.002, width - 0.0013, abs(v - centre))
        rgb += (band * (0.91 + 0.09 * yarn))[:, :, None] * (
            np.array([0.901, 0.724, 0.441]) - rgb
        )
    dye = rgb.copy()
    weave.spin(rgb, warp, pick, yarn, rng)
    rgb = 0.64 * rgb + 0.36 * dye
    tex = bpy.data.images.new("Golden cotton", n, n, alpha=False)
    tex.pixels.foreach_set(
        np.dstack((np.clip(rgb, 0, 1), np.ones_like(row))).astype("f").ravel()
    )
    tex.filepath_raw = str(out / "golden_cotton.png")
    tex.file_format = "PNG"
    tex.save()
    mat = studio.simple("Golden cotton", (0.66, 0.31, 0.02), 0.89)
    mat.use_backface_culling = False
    tree = mat.node_tree
    image = tree.nodes.new("ShaderNodeTexImage")
    image.image = tex
    tree.links.new(image.outputs[0], tree.nodes["Principled BSDF"].inputs["Base Color"])
    return mat


def lining(mat, level):
    rows, cols = [(19, 30), (13, 22), (10, 16), (7, 12)][level]
    v, u = np.mgrid[0 : 1 : complex(rows), 0 : 1 : complex(cols + 1)]
    p = wind(u, v, lining=True)
    p[:, -1] = p[:, 0]
    layer = boy_cloth.grid("Closed lining", p, np.stack((u, 0.63 - 0.24 * v), 2), mat)
    bm = bmesh.new()
    bm.from_mesh(layer.data)
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.00001)
    if sum(e.is_boundary for e in bm.edges) != 2 * cols:
        raise ValueError("Lining is open at the side")
    bm.to_mesh(layer.data)
    bm.free()
    layer.data.flip_normals()
    return layer


def tie(mat, level):
    t = np.linspace(-0.41, 2 * np.pi + 0.63, (44, 29, 15, 10)[level])
    centre = KNOT + np.stack(
        [
            0.006 * (np.sin(t) + 2 * np.sin(2 * t)),
            0.006 * (np.cos(t) - 2 * np.cos(2 * t)),
            0.006 * np.sin(3 * t),
        ],
        1,
    )
    yield boy_cloth.tube("Knot", centre, 0.010, 0.008, mat, 0.51, (10, 7, 5, 4)[level])
    # From the back panel, a doubled fold comes over the top of the shoulder
    # and passes under the knot. The arm hole stays entirely below this arc.
    q = np.linspace(0, 1, (20, 12, 9, 5)[level])
    curve = KNOT + np.column_stack(
        (
            0.002 - 0.019 * q + 0.003 * np.sin(5 * q),
            0.004 + 0.096 * q,
            0.020 * np.sin(q * np.pi) - 0.050 * q**3,
        )
    )
    yield boy_cloth.tube(
        "Shoulder fold", curve, 0.015, 0.008, mat, 0.35, (10, 8, 6, 4)[level]
    )
    for sign in (-1, 1):
        s = np.linspace(0, 1, (10, 7, 5, 3)[level])
        centre = KNOT + np.stack(
            [
                sign * (0.005 + 0.013 * s),
                -0.008 - 0.046 * s + 0.003 * np.sin(8 * s),
                -0.008 - 0.035 * s**2,
            ],
            1,
        )
        yield boy_cloth.tube(
            "End", centre, 0.009, 0.0037, mat, 0.14 * sign, (8, 6, 4, 4)[level]
        )


def influences(obj):
    for vertex in obj.data.vertices:
        x, _, z = vertex.co
        if z > 0.466:
            low = smooth(0.466, 0.586, z)
            high = smooth(0.586, 0.711, z)
            tie = smooth(0.666, 0.757, z) * smooth(0.023, 0.084, x)
            yield {
                "pelvis": 1 - low,
                "spine_01": low - high,
                "spine_03": high - tie,
                "clavicle_l": tie,
            }
        else:
            side = smooth(-0.049, 0.049, x)
            # Reserve a pelvis share through the deep knee bend.
            leg = 0.085 * smooth(0.465, 0.354, z)
            shin = smooth(0.334, 0.266, z)
            yield {
                "pelvis": 1 - leg,
                "thigh_l": leg * (1 - shin) * side,
                "thigh_r": leg * (1 - shin) * (1 - side),
                "calf_l": leg * shin * side,
                "calf_r": leg * shin * (1 - side),
            }


def dress(out, arm, level):
    mat = cotton(out)
    inner = lining(mat, level)
    points, uv = settle()
    fabric = boy_cloth.grid(WRAP.name, points, uv, mat)
    fabric.data.flip_normals()
    pieces = list(tie(mat, level))
    if level:
        game.reduce(fabric, (0, 2040, 822, 299)[level])
        for item in pieces:
            item.modifiers.clear()
            game.reduce(item, (0, 120, 53, 23)[level])
    for piece in pieces:
        for corner in piece.data.uv_layers.active.data:
            corner.uv.y = 0.29 + 0.45 * corner.uv.y
    for obj in [fabric, inner, *pieces]:
        obj.modifiers.clear()
        rig.attach(obj, arm, influences(obj))
    game.join_parts(fabric, [inner, *pieces])
    # Four common channels keep the two layers together at every level.
    points = np.array([v.co[:] for v in fabric.data.vertices])
    fabric.shape_key_add(name="Basis")
    x, y, z = points.T
    rear = smooth(-0.017, 0.055, y)
    low = smooth(0.353, 0.202, z)
    for index, name in enumerate(cloth.HEM_SHAPES):
        side = smooth(-0.062, 0.048, x if index % 2 == 0 else -x)
        if index < 2:
            delta = np.column_stack(
                (0.043 * x, 0.071 * rear - 0.016 * (1 - rear), 0.048 * rear + 0.017)
            )
        else:
            delta = np.column_stack((0.096 * x, 0.028 * rear - 0.010, 0.016 * rear))
        key = fabric.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set(
            "co", (points + delta * (low * side)[:, None]).astype("f").ravel()
        )
    return fabric
