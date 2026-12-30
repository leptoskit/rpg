"""Support Mum's long wrapper at the seat, leading knee and passing shin."""

import numpy as np

import cloth
import mum_wrap
import rig
from sculpt import smooth

# Relative to the leg length used by cloth.bridge and cloth.foot_weights.
SCALE = 0.7706496 / 0.8403479
FRONT = ("Over the knee", "Shin", "Crossing")
KNEE, SHIN, SLIDE = 0.22, 0.32, 0.112

# Distance down the panel, then ease in mm on the passing and reaching cuts.
BACK = np.array(
    [
        [0, 0, 0],
        [0.1, 17.778, 17.778],
        [0.18, 28.267, 28.267],
        [0.24, 37.217, 37.217],
        [0.25, 39.452, 37.964],
        [0.26, 40.853, 37.88],
        [0.3, 46.419, 40.957],
        [0.35, 48.482, 39.979],
        [0.365, 47.759, 38.353],
        [0.4, 43.46, 31.955],
        [0.44, 35.061, 21.178],
        [0.46, 28.174, 13.114],
        [0.475, 24.612, 8.678],
        [0.5, 20.393, 3.026],
        [0.55, 16.758, -3.323],
        [0.56, 16.234, -4.356],
        [0.63, 14.622, -9.022],
        [0.7, 15.733, -9.646],
        [0.72, 14.984, -10.561],
        [0.75, 14.513, -9.429],
        [0.84, 12.056, -5.03],
        [0.9, 9.156, -2.01],
        [0.92, 7.145, -1.879],
        [1, 0, 0],
    ]
)


def ease(z, reach):
    """Interpolate the two fitted back profiles with continuous tangents."""
    distance = np.clip((0.763 - z) / 0.537, 0, 1)
    stations = BACK[:, 0]
    offset = BACK[:, 1 + reach]
    slope = np.gradient(offset, stations)
    i = np.searchsorted(stations, distance).clip(1, len(stations) - 1) - 1
    span = stations[i + 1] - stations[i]
    f = (distance - stations[i]) / span
    blend = smooth(0, 1, f)
    return 0.001 * (
        offset[i] * (1 - blend)
        + offset[i + 1] * blend
        + span * f * (1 - f) * ((1 - f) * slope[i] - f * slope[i + 1])
    )


def back(rest, u, reach, side):
    """Lay out each weft by arc length, starting at the centre back."""
    z = rest[:, 2] / SCALE
    shin = smooth(0.64, 0.38, z)
    hem = smooth(0.775, 0.51, z)
    rx = 0.195 + shin * 0.048 + (0.012 + reach * 0.012) * hem
    ry = 0.16 + shin * 0.023 + reach * 0.038 * hem
    theta = np.linspace(-1.4, 8.5, 401)
    s, c = np.sin(theta), np.cos(theta)
    radius = (abs(s) ** 2.8 + abs(c) ** 2.8) ** (-1 / 2.8)
    points = rest.copy()
    # Only a few hundred sections need to be in memory together.
    active = np.flatnonzero(hem > 0)
    for start in range(0, len(active), 320):
        ids = active[start : start + 320]
        x = rx[ids, None] * radius * s
        y = -ry[ids, None] * radius * c + 0.038 + 0.012 * shin[ids, None]
        y -= side * 0.020 * shin[ids, None] * np.tanh(x / 0.115)
        y -= 0.056 * hem[ids, None] * smooth(0.15, 0.02, abs(x)) * smooth(0, -0.084, y)
        arc = np.column_stack(
            (np.zeros(len(ids)), np.hypot(np.diff(x), np.diff(y)).cumsum(1))
        )
        distance = (0.58 - u[ids]) * mum_wrap.WIDTH / SCALE + arc[
            :, np.searchsorted(theta, np.pi)
        ]
        row = np.arange(len(ids))
        j = (arc < distance[:, None]).sum(axis=1).clip(1, len(theta) - 1)
        t = ((distance - arc[row, j - 1]) / (arc[row, j] - arc[row, j - 1])).clip(0, 1)
        a = theta[j - 1] + t * (theta[j] - theta[j - 1])
        pleat = (
            0.004 * np.sin(13 * a + 3 * z[ids])
            + 0.002 * np.sin(19 * a)
            + 0.007 * smooth(0.865, 1, u[ids])
        )
        xx = x[row, j - 1] * (1 - t) + x[row, j] * t + pleat * np.sin(a)
        yy = y[row, j - 1] * (1 - t) + y[row, j] * t - pleat * np.cos(a)
        if side:
            pull = np.clip((0.86 - z[ids]) / 0.57, 0, 1)
            yy -= 0.042 * np.sin(np.pi * pull) * smooth(0.022, 0.168, yy)
            yy += (0.010 + 0.038 * smooth(0.18, 0.07, abs(xx))) * smooth(0.08, 0.18, yy)
        zz = z[ids] + shin[ids] * (reach * 0.022 + side * 0.018 * np.sin(2 * a))
        points[ids] = np.column_stack((xx, yy, zz)) * SCALE
    return rest + hem[:, None] * (points - rest)


def front(u):
    return smooth(0.390, 0.264, u) + smooth(0.715, 0.848, u)


def skin(co, vertex, u):
    x, y, z = co / SCALE
    if z > 0.98:
        return mum_wrap.weights(vertex)
    leg = smooth(1.01, 0.85, z) * 0.975
    width = 0.155 + 0.19 * smooth(0.03, -0.09, y)
    left = smooth(-width, width, x)
    turn = smooth(0.025, 0.12, y) * smooth(0.08, 0.15, abs(x))
    calf = (
        0.81 * smooth(0.61, 0.30, z) * (1 - turn) + 0.96 * smooth(0.615, 0.43, z) * turn
    )
    mix = cloth.bridge(co, leg, left, calf, scale=SCALE)
    # The front targets already follow the legs. Skin them to the pelvis
    # so the calf rotation is applied only once.
    share = front(u) * smooth(0.87, 0.68, co[2])
    mix = {name: w * (1 - share) for name, w in mix.items()}
    mix["pelvis"] += share
    return mix


def close_edge(points, u, faces):
    """Roll the outside selvedge onto the first turn of the cloth.

    Without the return, a side view looks directly into the dark space
    between the two layers. Keep the narrow fold at the tuck.
    """
    from mathutils.bvhtree import BVHTree

    inner = faces[(u[faces] < 0.39).all(1)]
    tree = BVHTree.FromPolygons(points, inner, all_triangles=True)
    x, y, z = points.T
    press = smooth(0.88, 0.969, u) * smooth(1.23, 1.169, z)
    for i in np.flatnonzero(press):
        hit, _, _, _ = tree.ray_cast((x[i], -0.40, z[i]), (0, 1, 0), 0.39)
        if hit is not None:
            y[i] += press[i] * np.clip(hit.y - y[i] - 0.0018, -0.008, 0.040)


def tuck_calf(height):
    """Keep a band of continuous skin inside the rear hem as the heel rises."""
    band = (height > 0.265) & (height < 0.36)
    height[band] += 0.021 * smooth(0.265, 0.333, height[band])


def cuts(rest, u, v, faces):
    """Return absolute coordinates for the four travelling cuts and three folds."""
    height = rest[:, 2]
    lower = smooth(0.82, 0.535, height)
    line = np.flatnonzero(v > 0.998)
    line = line[np.argsort(u[line])]
    bottom = np.interp(u, u[line], height[line])
    z = height + smooth(0.52, 1, v) * (
        0.219 + 0.005 * np.cos(13 * u) + 0.018 * smooth(0.82, 0.99, u) - bottom
    )
    # Run the inner end underneath the loose selvedge. The stripe at the
    # bottom follows the same turn on both layers of cotton.
    # Across the cloth in thousandths of its width. Offsets in mm.
    x = 0.001 * np.interp(
        1000 * u,
        [0, 40, 90, 155, 220, 275, 343, 400, 710, 770, 830, 890, 950, 1000],
        [117, 103, 65, 14, -68, -144, -197, -202, 190, 185, 168, 134, 62, -54],
    )
    y = 0.001 * np.interp(
        1000 * u,
        [0, 40, 90, 160, 230, 270, 320, 400, 710, 765, 810, 860, 900, 950, 1000],
        [-52, -53, -51, -55, -59, -46, -3, 40, 65, 22, -12, -36, -50, -65, -69],
    )
    y += 0.006 * np.sin(49 * u + 4 * height) + 0.002 * np.sin(110 * u + 2 * height)
    knee = smooth(0.83, 0.43, z)
    ankle = smooth(0.46, 0.21, z)
    width = np.interp(
        u, [0.232, 0.31, 0.405, 0.70, 0.805, 0.89], [1, 0.62, 0, 0, 0.5, 1]
    )
    y += 0.045 * ankle * width - 0.067 * (1 - knee)
    guide = np.column_stack((x, y, z))
    travel = front(u) * width
    fit = lower * front(u)
    for k, name in enumerate(cloth.HEM_SHAPES):
        reach = k // 2
        points = back(rest, u, reach, (-1) ** k)
        x, y, z = points.T
        y += ease(z, reach) * smooth(0.020, 0.089, y) * smooth(0.153, 0.059, abs(x))
        # Gather at hand height. Release the fold gradually above the knee.
        hip = smooth(0.61, 0.702, z) * smooth(0.835, 0.746, z)
        seat = smooth(0.54, 0.656, z) * smooth(0.83, 0.747, z) * smooth(0.035, 0.088, y)
        x -= np.sign(x) * (
            0.027 * hip * smooth(0.079, 0.143, abs(x))
            + 0.040 * seat * smooth(0, 0.136, abs(x))
        )
        points += fit[:, None] * (guide - points)
        x += (
            0.024
            * smooth(0.163, 0.284, u)
            * smooth(0.402, 0.31, u)
            * smooth(0.53, 0.676, z)
            * smooth(0.80, 0.72, z)
        )
        close_edge(points, u, faces)
        yield name, points
    for name, axis, offset in zip(
        FRONT,
        (1, 1, 0),
        (
            -KNEE * knee * (1 - ankle) * travel,
            -SHIN * ankle * travel,
            SLIDE * smooth(0.80, 0.98, u) * lower,
        ),
        strict=True,
    ):
        points = rest.copy()
        points[:, axis] += offset
        yield name, points


def dress(panel, arm):
    """Bind the settled dress after reduction. Follow a single warp down to its hem."""
    mesh = panel.data
    rest = np.array([v.co[:] for v in mesh.vertices])
    uv = np.empty((len(rest), 2))
    uv[[loop.vertex_index for loop in mesh.loops]] = [
        d.uv[:] for d in mesh.uv_layers.active.data
    ]
    u, v = uv.T
    binding = rest.copy()
    binding[:, 2] = 0.224
    binding = back(binding, u, -0.08, 0)
    binding[:, 2] = rest[:, 2]
    rig.attach(
        panel,
        arm,
        (
            skin(co, vertex, t)
            for co, vertex, t in zip(binding, mesh.vertices, u, strict=True)
        ),
    )
    panel.shape_key_add(name="Basis")
    faces = np.array([p.vertices[:] for p in mesh.polygons])
    for name, points in cuts(rest, u, v, faces):
        key = panel.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", points.astype("f").ravel())


def leading_leg(arm):
    """Drape over the foremost knee, then hang to where a shin meets the hem."""
    hip = arm.pose.bones["pelvis"]
    local = hip.bone.matrix_local @ hip.matrix.inverted()
    foot, knee = [
        np.array([local @ arm.pose.bones[key + s].head for s in "lr"])
        for key in ("foot_", "calf_")
    ]
    dz = knee[:, 2] - foot[:, 2]
    f = np.clip((0.230 - foot[:, 2]) / np.maximum(0.001, dz), 0, 1)
    shin = foot * (1 - f[:, None]) + knee * f[:, None]
    lead = smooth(-0.15, 0.15, shin[1, 1] - shin[0, 1])
    cross = 0.5 + (lead * shin[0, 0] + (1 - lead) * shin[1, 0]) / 0.135
    top = 0.014 - knee[:, 1].min()
    bottom = 0.032 - shin[:, 1].min()
    # The hem hangs from the knee instead of tracing a retreating calf.
    bend = max(top - bottom + 0.045, 0)
    passing = smooth(0.422, 0.215, abs(foot[0, 1] - foot[1, 1]))
    top -= passing * min(0.013, 0.25 * bend)
    bottom += passing * min(0.041, 0.75 * bend)
    return np.clip(
        [top / KNEE, bottom / SHIN, cross],
        0,
        1,
    )
