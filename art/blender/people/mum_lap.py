"""Press the outside lap against both hands once, then transfer it by UV."""

import cloth
import numpy as np
from sculpt import smooth
from skin_from_target import sample

WIDTH = 0.38
DROP = 0.632


def settle(body, pose, hip):
    """Lay the central part of the long front panel over the knees and shins."""
    v, u = np.mgrid[0:1:49j, 0:1:31j]
    length = v * DROP
    x = (u - 0.5) * WIDTH
    # Follow the thigh, then turn over the kneecap. Measure down the yarn.
    stations = [0, 0.09, 0.18, 0.24, 0.29, 0.33, 0.37, 0.43, 0.54, DROP]
    y = np.interp(
        length,
        stations,
        [-0.14, -0.228, -0.315, -0.372, -0.420, -0.452, -0.468, -0.468, -0.446, -0.427],
    )
    z = np.interp(
        length,
        stations,
        [0.595, 0.574, 0.555, 0.544, 0.531, 0.508, 0.472, 0.412, 0.304, 0.214],
    )
    over = smooth(0.26, 0.39, length)
    grain = 0.003 * np.sin(124 * x + 14 * length) + 0.002 * np.cos(
        177 * x - 11 * length
    )
    y += (0.018 * smooth(0.118, 0.19, abs(x)) - grain) * over
    z += (grain - 0.013 * smooth(0.108, 0.19, abs(x))) * (1 - over)
    z -= 0.030 * smooth(0.035, 0.15, length) * smooth(0.375, 0.249, length)
    placed = np.stack((x + 0.05, y, z), 2) + [hip.x, hip.y, 0]
    return cloth.settle_pose(
        body,
        pose,
        ["hand_l", "hand_r"],
        points=placed,
        flat=np.stack([u * WIDTH, length], 2),
        ease=lambda x, y: 0.003,
    )


def seated(rest, u, skin, hip, grid):
    """Place the back over the seat, join around the knees, then undo skinning."""
    posed = (skin[:, :, :3] @ rest[..., None])[..., 0] + skin[:, :, 3]
    z = rest[:, 2]
    length = np.clip((0.88 - z) / 0.655, 0, 1)
    x = np.interp(
        u,
        [0, 0.09, 0.18, 0.25, 0.33, 0.39, 0.46, 0.56, 0.68, 0.748, 0.82, 0.90, 1],
        [
            0.147,
            0.091,
            -0.04,
            -0.143,
            -0.202,
            -0.214,
            -0.184,
            -0.024,
            0.171,
            0.218,
            0.20,
            0.153,
            -0.037,
        ],
    )
    front = smooth(0.431, 0.255, u) + smooth(0.694, 0.881, u)
    x += 0.006 * np.sin(67 * u + 7 * length)
    coords = np.column_stack(
        ((x / WIDTH + 0.5) * (grid.shape[1] - 1), length * (grid.shape[0] - 1))
    )
    points = sample(grid, coords[None])[0]
    points[:, 0] = hip.x + x + 0.05
    # Keep the overlap distinct from the layer turned inside.
    outer = smooth(0.825, 1, u)
    points[:, 1] -= 0.005 * outer * smooth(0.34, 0.58, length)
    points[:, 2] += 0.002 * outer - 0.013 * smooth(0.02, 0.173, length) * smooth(
        0.57, 0.46, length
    )
    y = np.interp(
        length,
        [0, 0.16, 0.25, 0.34, 0.50, 0.72, 1],
        [0.144, 0.133, 0.073, 0.02, -0.09, -0.181, -0.180],
    )
    h = np.interp(
        length,
        [0, 0.16, 0.25, 0.34, 0.50, 0.72, 1],
        [0.569, 0.461, 0.419, 0.414, 0.414, 0.384, 0.196],
    )
    edge = smooth(0.111, 0.21, abs(x))
    points[:, 1] += (hip.y + y - points[:, 1]) * (1 - front)
    points[:, 2] += (h - points[:, 2]) * (1 - front) - 0.029 * edge
    points[:, 0] -= (1 - front) * 0.038
    # The back turn rounds the hips and tucks beneath the thighs.
    seat = smooth(0.70, 0.39, length) * (1 - front)
    outer_leg = smooth(0.103, 0.215, abs(x))
    points[:, 0] -= (0.053 + 0.023 * smooth(0.26, 0.12, length)) * (x / 0.214) * seat
    points[:, 1] -= 0.079 * outer_leg * seat
    points[:, 0] -= 0.025 * (x / 0.214) * smooth(0.25, 0.61, length)
    points[:, 1] += 0.036 * outer_leg * front * smooth(0.22, 0.64, length)
    points[:, 2] += 0.016 * outer_leg * seat
    points[:, 1] -= (
        0.023 * smooth(0.08, 0.185, length) * smooth(0.32, 0.196, length) * seat
    )
    points[:, 2] -= 0.021 * smooth(0.50, 0.60, length) * smooth(0.72, 0.64, length)
    points[:, 1] += (
        0.015 * smooth(0.43, 0.55, length) * smooth(0.71, 0.6, length) * front
    )
    points[:, 2] -= (
        0.008
        * smooth(0.01, 0.07, x)
        * smooth(0.08, 0.15, length)
        * smooth(0.38, 0.21, length)
    )
    points[:, 2] -= (
        0.016
        * smooth(0.106, 0.018, x)
        * smooth(0.015, 0.09, length)
        * smooth(0.205, 0.125, length)
    )
    points[:, 2] = np.maximum(
        points[:, 2],
        0.414
        * smooth(-0.185, -0.141, points[:, 1] - hip.y)
        * smooth(0.197, 0.14, abs(points[:, 0] - hip.x)),
    )
    delta = (points - posed) * smooth(0.971, 0.82, z)[:, None]
    return rest + np.linalg.solve(skin[:, :, :3], delta[..., None])[..., 0]


# Place the long skirt in the recorded crouches. The pelvis tips over
# sixty degrees while reaching down. The cotton still falls vertically.
SUPPORTS = {"pick_up": (19, 29, 46), "sit_down": (20, 29, 39)}
FOLDS = ("Lean", "Brace", "Bend", "Lower", "Sit back", "Touch seat")
SPREAD = "Free the calf"
PRESS = "Underarm"


def position(arm):
    return {b.name: b.matrix @ b.bone.matrix_local.inverted() for b in arm.pose.bones}


def supports(sc, arm):
    import clip_proof

    for name, keys in SUPPORTS.items():
        clip_proof.select_clip(sc, arm, name)
        for frame in keys:
            sc.frame_set(frame)
            yield position(arm), {b.name: b.head.copy() for b in arm.pose.bones}


def compress(points):
    x, y, z = points.T
    grip = smooth(0.966, 1.101, z) * smooth(1.211, 1.171, z)
    dx = -np.sign(x) * smooth(0.027, 0.106, abs(x)) * grip * 0.042
    dy = smooth(-0.018, -0.102, y) * grip * 0.022
    return np.stack([dx, dy, np.zeros_like(x)], 1)


def bend(rest, u, skin, heads, seat):
    hip = heads["pelvis"]
    feet, knees = [np.array([heads[b + s] for s in "lr"]) for b in ("foot_", "calf_")]
    placed = (skin[:, :, :3] @ rest[..., None])[..., 0] + skin[:, :, 3]
    z = rest[:, 2]
    t = np.clip((0.868 - z) / 0.648, 0, 1)
    # Two overlapping turns in front, a soft curve around each knee.
    across = np.interp(
        u,
        [0, 0.087, 0.166, 0.23, 0.31, 0.367, 0.44, 0.57, 0.69, 0.755, 0.82, 0.9, 1],
        [
            0.65,
            0.36,
            -0.11,
            -0.61,
            -0.955,
            -1,
            -0.86,
            -0.07,
            0.88,
            1,
            0.93,
            0.58,
            -0.16,
        ],
    )
    forward = smooth(0.452, 0.242, u) + smooth(0.662, 0.876, u)
    reach = smooth(0.87, 0.635, z)
    # The left shin leads in the reach and turns out as she sits.
    clearance = smooth(0.675, 0.767, u) * smooth(0.97, 0.892, u)
    if seat:
        clearance *= 0.42
    else:
        clearance += smooth(0.15, 0.048, u)
    flare = (0.012 if seat else 0.030) + 0.038 * clearance
    width = 0.158 + 0.018 * reach + flare * smooth(0.654, 0.348, z)
    x = hip.x + (knees[:, 0].mean() - hip.x) * reach * 0.57 + across * width
    x += 0.004 * np.sin(77 * u + 4 * z)
    front = knees[:, 1].min() - 0.088
    rear = max(hip.y + 0.137, feet[:, 1].max() + 0.093)
    h = hip.z
    knee = knees[:, 2].mean()
    rise = np.clip((0.82 - h) / 0.28, 0, 1)
    # A loose yarn turns over the knee. The back stays over the heel
    # until the cloth is pressed inwards by the seat.
    line = np.interp(
        t,
        [0, 0.22, 0.45, 0.56, 0.66, 1],
        [
            hip.y - 0.146,
            (hip.y - 0.146 + front) * 0.5,
            front + 0.028,
            front,
            front,
            front + 0.038,
        ],
    )
    high = np.interp(
        t,
        [0, 0.22, 0.45, 0.56, 0.66, 1],
        [
            h + 0.042,
            0.59 * h + 0.41 * knee + 0.036,
            knee + 0.073,
            knee + 0.045,
            knee - 0.02,
            0.212,
        ],
    )
    low = h + 0.055 - (h - 0.142) * t
    back = rear - 0.038 * t
    if seat:
        on_seat = smooth(0.73, 0.50, h)
        # The hands sweep across the outside of the knees as she sits.
        line += (
            (0.087 - 0.012 * on_seat) * smooth(0.08, 0.24, t) * smooth(0.53, 0.30, t)
        )
        x -= (
            (0.062 - 0.008 * on_seat)
            * across
            * smooth(0.02, 0.18, t)
            * smooth(0.548, 0.38, t)
        )
        high -= (0.064 - 0.015 * on_seat) * smooth(0.02, 0.20, t) * smooth(0.6, 0.44, t)
        back += on_seat * np.interp(
            t, [0, 0.18, 0.4, 0.72, 1], [0.0, -0.03, -0.164, -0.244, -0.244]
        )
        low += on_seat * (
            np.interp(
                t,
                [0, 0.16, 0.32, 0.62, 0.72, 1],
                [0.564, 0.458, 0.421, 0.416, 0.385, 0.193],
            )
            - low
        )
    else:
        # Her left hand rests on a knee at the bottom of the reach.
        fold = rise * smooth(0.0, 0.22, t) * smooth(0.70, 0.50, t)
        high -= 0.106 * fold + 0.035 * fold * smooth(0.018, 0.116, x - hip.x)
        line += 0.063 * fold + 0.058 * rise * smooth(0.54, 0.95, t)
        back -= rise * (0.063 * smooth(0.12, 0.70, t))
        width_tuck = smooth(0.09, 0.24, t) * smooth(0.65, 0.51, t)
        x -= (0.032 + 0.021 * rise) * width_tuck * across
        x -= (
            0.029
            * width_tuck
            * smooth(0.62, 0.79, u)
            * smooth(0.93, 0.865, u)
            * smooth(0.63, 0.225, rise)
        )
        low -= 0.025 * fold
    y = back + (line - back) * forward
    y += 0.055 * across**2 * (2 * forward - 1) * smooth(0.38, 0.68, t) * (1 - clearance)
    y += 0.009 * np.sin(77 * u + 3 * t) - 0.004 * smooth(0.85, 0.99, u)
    height = low + (high - low) * forward
    height -= (
        0.038
        * across**2
        * smooth(0.4, 0.535, t)
        * smooth(0.83, 0.59, t)
        * (1 - clearance)
    )
    height += 0.015 * np.sin(9 * u + 3 * t) * reach
    # A soft diagonal gather follows her bracing hand as it slides
    # across the outside of the knee.
    pressure = (
        smooth(0.7, 0.78, u)
        * smooth(0.942, 0.862, u)
        * smooth(0.12, 0.33, t)
        * smooth(0.80, 0.65, t)
    )
    if not seat:
        pressure = (
            pressure
            + smooth(0.129, 0.067, u) * smooth(0.32, 0.53, t) * smooth(0.846, 0.68, t)
        ) * smooth(0.655, 0.29, rise)
    x -= (0.036 if seat else 0.029) * pressure
    height -= 0.024 * pressure
    y += 0.012 * pressure
    goal = np.column_stack((x, y, height))
    delta = (goal - placed) * smooth(0.945, 0.794, z)[:, None]
    return rest + np.linalg.solve(skin[:, :, :3], delta[..., None])[..., 0]


def spread(rest, u):
    z = rest[:, 2]
    loose = smooth(0.63, 0.28, z)
    dx = (
        0.045
        * loose
        * (
            smooth(0.7, 0.777, u) * smooth(0.912, 0.82, u)
            - smooth(0.20, 0.29, u) * smooth(0.448, 0.374, u)
        )
    )
    dy = loose * (
        0.040 * smooth(0.395, 0.498, u) * smooth(0.74, 0.63, u)
        - 0.036 * (smooth(0.395, 0.304, u) + smooth(0.704, 0.787, u))
    )
    fall = smooth(0.49, 0.26, z) * smooth(0.35, 0.44, u) * smooth(0.79, 0.66, u)
    return rest + np.stack([dx, dy, -0.032 * fall], 1)
