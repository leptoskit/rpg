"""The short wrap bunches on the thighs as the boy reaches for an object."""

import cloth
import numpy as np
from mathutils import Quaternion, Vector
from sculpt import smooth
from skin_from_target import sample

BEND = ("Brace on knee", "Draw back", "Deep fold", "Clear the right hand")
REACH = {"pick_up", "put_down"}
SEATED = {"sit_down", "sit", "get_up"}


def glance(t):
    return window(t, 7.03, 7.53, 11.93, 12.44)


def window(t, start, full, release, end):
    return float(smooth(start, full, t) * smooth(end, release, t))


def angles(name, t, pose, heads):
    """Ease across each knee, leaving the exchange itself in the recorded pose.

    Axes are in posed space. Each finger turn is relative to its parent
    after the shoulder has lifted. Return joint-local deltas in bind axes.
    """
    pick = name == "pick_up"
    if pick:
        brace = window(t, 0.47, 0.78, 1.96, 2.23)
        reach = window(t, 0.40, 0.69, 0.82, 1.16)
        rise = window(t, 1.58, 1.89, 2.04, 2.33)
    else:
        brace = window(t, 0.70, 1.01, 2.13, 2.47)
        reach = window(t, 0.15, 0.46, 1.01, 1.32)
        rise = window(t, 1.81, 2.10, 2.24, 2.52)

    def turn(joint, tip, direction, degrees, parent):
        axis = (parent @ (heads[tip] - heads[joint])).cross(direction)
        local = (parent @ pose[joint].to_quaternion()).inverted() @ axis
        delta = Quaternion(local, np.deg2rad(degrees))
        rotations[joint] = delta
        return Quaternion(axis, np.deg2rad(degrees)) @ parent

    rotations = {}
    if name == "idle_look":
        weight = glance(t)
        if weight:
            normal = pose["spine_02"].to_3x3() @ Vector((1, -0.43, 0))
            turn("upperarm_l", "thumb_03_l", normal, 3.88 * weight, Quaternion())
        return rotations
    if name in SEATED:
        if name == "sit":
            return rotations
        descending = name == "sit_down"
        weight = (
            window(t, 0.59, 0.866, 1.15, 1.42)
            if descending
            else window(t, 0.60, 0.891, 1.15, 1.45)
        )
        if weight:
            # Sweep from the outside of each knee to the top of the lap.
            sweep = smooth(0.974, 1.225, t) if descending else smooth(1.163, 0.90, t)
            angle = 0.18 + 2.26 * sweep
            for side, sign in (("l", 1), ("r", -1)):
                thigh = pose["thigh_" + side].to_3x3()
                normal = thigh @ Vector((np.cos(angle) * sign, 0, np.sin(angle)))
                parent = turn(
                    "upperarm_" + side,
                    "thumb_03_" + side,
                    normal,
                    3.97 * weight,
                    Quaternion(),
                )
                for digit in ("index", "middle", "ring", "pinky"):
                    turn(
                        digit + "_01_" + side,
                        digit + "_03_" + side,
                        normal,
                        9.87 * weight,
                        parent,
                    )
                thumb = thigh @ Vector((sign, -0.6, 0.1))
                turn(
                    "thumb_01_" + side, "thumb_03_" + side, thumb, 9.87 * weight, parent
                )
        return rotations
    if brace:
        # The thumb leaves the knee around its outside edge on rising.
        outward = 0 if pick else 0.48 * smooth(1.80, 2.08, t)
        normal = pose["thigh_l"].to_3x3() @ Vector((outward, -1, 0))
        parent = turn("upperarm_l", "thumb_03_l", normal, 3.90 * brace, Quaternion())
        parent = turn("thumb_01_l", "thumb_03_l", normal, 9.8 * brace, parent)
        turn("thumb_02_l", "thumb_03_l", normal, 9.8 * brace, parent)
    if rise or reach:
        thigh = pose["thigh_r"]
        high = (thigh.inverted() @ heads["middle_03_r"]).z
        front = 0 if pick else smooth(0.366, 0.46, high)
        normal = thigh.to_3x3() @ Vector((-1 + 0.72 * front, -0.12 - 0.88 * front, 0))
        parent = turn(
            "upperarm_r", "middle_03_r", normal, 3.98 * max(rise, reach), Quaternion()
        )
        if reach and not pick:
            turn("pinky_01_r", "pinky_03_r", normal, 9.85 * reach, parent)
    return rotations


def weights(name, t, pose, heads):
    """The front follows the palm, the rear clears the folding shins."""
    if name == "idle_look":
        return [0, 0, 0, 0, 0, 0, 0, glance(t)]
    if name in SEATED:
        ankles = (heads["foot_l"] + heads["foot_r"]) / 2
        height = (pose["pelvis"].to_3x3().inverted() @ (ankles - heads["pelvis"])).z
        gather = 0
        if name == "sit_down":
            gather = window(t, 0.70, 0.915, 1.135, 1.296)
        if name == "get_up":
            gather = window(t, 0.81, 0.99, 1.155, 1.33)
        compress = np.clip((0.386 - heads["pelvis"].z) / 0.020, 0, 1)
        return [0, 0, 0, 0, smooth(-0.56, -0.414, height), compress, gather, 0]
    left = pose["thigh_l"].col[2].xyz
    flex = left.dot(pose["calf_l"].col[2].xyz)
    near = (heads["hand_l"] - heads["calf_l"]).length
    brace = max(smooth(0.309, 0.218, near), smooth(0.81, 0.43, flex))
    cross = window(t, 0.18, 0.47, 0.91, 1.16) if name == "put_down" else 0
    return [
        brace,
        smooth(0.64, -0.21, flex),
        smooth(-0.19, -0.73, flex),
        cross,
        0,
        0,
        0,
        0,
    ]


def draw_back(points, skin, hip, across):
    """Hang the loose back edge behind the calves, then return to bind space."""
    x, y, z = points.T
    axis = np.array(across)
    axis[2] = 0
    axis /= np.linalg.norm(axis)
    basis = np.stack((axis, [-axis[1], axis[0], 0], [0, 0, 1]), 1)
    placed = (skin[:, :, :3] @ points[:, :, None])[:, :, 0] + skin[:, :, 3]
    local = (placed - np.array(hip)) @ basis
    # Continue the back round the hip, gathering the excess length in
    # shallow diagonal folds. The weft at the hem arcs towards the knee
    # at each side. Don't pull it back under the heels with the shins.
    folded = smooth(0.395, 0.238, hip[2])
    back = smooth(-0.026, 0.031, y) * smooth(0.666, 0.565, z)
    flank = smooth(0.080, 0.002, y)
    course = smooth(0.34, 0.635, z)
    creases = (
        0.005
        * np.cos(74 * z + 13 * x + 0.56 * np.sin(40 * x))
        * smooth(0.400, 0.522, z)
    )
    fall = (0.263 - 0.136 * folded) * (0.64 + 0.36 * flank)
    height = (
        (z - 0.63) * fall / 0.29
        + 0.011
        - 0.012 * flank
        + 0.006 * np.sin(30 * x + 10 * z)
    )
    depth = 0.058 + 0.036 * course + creases - (0.17 - 0.082 * course) * flank
    width = x * (1.03 + 0.048 * (1 - course)) + 0.003 * np.sin(36 * x + 19 * z)
    target = np.stack((width, depth, height), 1)
    delta = ((target - local) * back[:, None]) @ basis.T
    return np.linalg.solve(skin[:, :, :3], delta[..., None])[..., 0]


def bend(points, middle, low):
    """Lay the overlapping edge on the bent leg and leave room for the grip."""
    x, y, z = points.T
    front = smooth(0.014, -0.042, y)
    # Section under the hand from the free warp ends up to the hip.
    depth = np.interp(
        z,
        [0.344, 0.365, 0.389, 0.410, 0.437, 0.47, 0.51, 0.56],
        [0.026, 0.032, 0.038, 0.045, 0.048, 0.059, 0.071, 0.082],
    )
    depth -= 0.009 * smooth(0.078, 0.115, x)
    depth -= 0.0026 * smooth(0.492, 0.43, z) * smooth(0.38, 0.418, z)
    left = np.zeros_like(points)
    left[:, 1] = (-depth - y) * smooth(-0.047, 0.004, x) * front * smooth(0.56, 0.48, z)
    left[:, 2] = -smooth(0.409, 0.35, z) * front * 0.021
    left[:, 0] = 0.008 * smooth(0.452, 0.36, z) * smooth(-0.03, 0.03, x) * 2
    left[:, 0] -= 0.008 * smooth(0.452, 0.36, z)
    left[:, 0] -= (
        0.007
        * smooth(0.072, 0.118, x)
        * smooth(0.506, 0.423, z)
        * smooth(0.389, 0.42, z)
        * smooth(0.035, -0.025, y)
    )
    left[:, 1] += (
        0.006
        * smooth(0.053, 0.101, x)
        * smooth(0.501, 0.431, z)
        * smooth(0.395, 0.423, z)
        * front
    )
    # At full flex the knee curls back under the hem. Roll the edge out.
    deep = low - middle
    deep[:, 1] += (
        (
            -0.060 * smooth(0.41, 0.359, z)
            + 0.007 * smooth(0.484, 0.433, z) * smooth(0.382, 0.414, z)
            - 0.010
            * smooth(0.059, 0.105, x)
            * smooth(0.49, 0.436, z)
            * smooth(0.38, 0.412, z)
        )
        * front
        * smooth(-0.035, 0.04, x)
    )
    deep[:, 2] -= 0.046 * smooth(0.41, 0.359, z) * front
    right = np.zeros_like(points)
    right[:, 1] = (
        (-depth - y) * smooth(0.01, -0.065, x) * front * smooth(0.64, 0.527, z)
    )
    right[:, 0] = (
        smooth(-0.018, -0.104, x)
        * (0.024 * smooth(0.437, 0.497, z) - 0.004)
        * smooth(0.622, 0.526, z)
        * smooth(0.04, -0.01, y)
    )
    right[:, 0] += (
        0.022
        * smooth(-0.06, -0.114, x)
        * smooth(0.526, 0.418, z)
        * smooth(0.051, -0.019, y)
    )
    right[:, 1] += (
        0.012
        * smooth(-0.046, -0.107, x)
        * smooth(0.523, 0.483, z)
        * smooth(0.315, 0.365, z)
        * front
    )
    right[:, 1] += (
        0.0055
        * smooth(0.6, 0.545, z)
        * smooth(0.47, 0.514, z)
        * front
        * smooth(-0.026, -0.093, x)
    )
    return left, middle, deep, right


def lap(person, pose, hip):
    """Press the short front overlap once, before sampling the four reductions."""
    v, u = np.mgrid[0:1:27j, 0:1:25j]
    x = (u - 0.5) * 0.254
    length = v * 0.313
    edge = smooth(0.090, 0.134, abs(x))
    stations = [0, 0.054, 0.12, 0.18, 0.214, 0.24, 0.268, 0.313]
    y = np.interp(
        length,
        stations,
        [-0.075, -0.128, -0.194, -0.254, -0.288, -0.309, -0.322, -0.33],
    )
    z = np.interp(
        length, stations, [0.038, 0.032, 0.023, 0.012, 0.004, -0.011, -0.036, -0.080]
    )
    over = smooth(0.18, 0.264, length)
    grain = 0.004 * np.sin(124 * x + 18 * length) + 0.002 * np.sin(177 * x - 9 * length)
    y += 0.009 * edge - grain * over
    z += grain * (1 - over) - 0.020 * edge - 0.007 * smooth(0.047, 0, abs(x))
    placed = np.stack((x, y, z), 2) + np.array(hip)
    return cloth.settle_pose(
        person,
        pose,
        ["hand_l", "hand_r"],
        points=placed,
        flat=np.stack((0.272 * u, length), 2),
    )


def seated(points, skin, grid, scale):
    """Turn the hem over both knees. Leave the knot and upper body untouched."""
    x, y, z = points.T
    local = np.stack(
        (
            (x / 0.254 + 0.5) * (grid.shape[1] - 1),
            (0.584 - z) / 0.244 * (grid.shape[0] - 1),
        ),
        1,
    )
    target = sample(grid, local[None])[0]
    placed = (skin[:, :, :3] @ points[:, :, None])[:, :, 0] + skin[:, :, 3]
    front = smooth(0.008, -0.043, y) * smooth(0.635, 0.548, z)
    delta = (target - placed) * front[:, None]
    delta[:, 2] -= 0.035 * front * smooth(0.413, 0.36, z)
    # The back edge ends behind the two calves, clear of the block.
    delta[:, 1] += 0.073 * smooth(0.0, 0.046, y) * smooth(0.526, 0.412, z)
    seat, compression = support(placed + delta, scale)
    delta[:, 2] += seat
    result = np.linalg.solve(skin[:, :, :3], delta[..., None])[..., 0]
    result[:, 1] += (
        0.006
        * smooth(0.0, -0.055, y)
        * smooth(0.425, 0.466, z)
        * smooth(0.576, 0.516, z)
    )
    result[:, 0] -= (
        0.014
        * smooth(0.023, 0.096, x)
        * smooth(0.674, 0.775, z)
        * smooth(0.888, 0.797, z)
        * smooth(0.038, -0.04, y)
    )
    # The transient tuck also needs support as his hands skim the knee.
    tuck = gather(points)
    placed += (skin[:, :, :3] @ (result + tuck)[..., None])[..., 0]
    lift = np.zeros_like(points)
    lift[:, 2] = np.maximum(0.305 / scale - placed[:, 2], 0) * smooth(
        -0.257, -0.18, placed[:, 1]
    )
    tuck += np.linalg.solve(skin[:, :, :3], lift[..., None])[..., 0]
    return result, np.linalg.solve(skin[:, :, :3], compression[..., None])[..., 0], tuck


def support(drape, scale):
    """Flatten the underside on the 30 cm stool and follow the last 2 cm of travel."""
    _, y, z = drape.T
    over = smooth(-0.265, -0.198, y)
    top = 0.302 / scale
    depth = np.maximum(top - z, 0) * over
    extra = np.zeros_like(drape)
    extra[:, 2] = 0.020 * over * smooth(top + 0.023, top, z)
    return depth, extra


def gather(points):
    """Tuck the sides temporarily as the hands travel over both knees."""
    x, y, z = points.T
    fold = smooth(0.417, 0.474, z) * smooth(0.658, 0.567, z)
    result = np.zeros_like(points)
    result[:, 0] = -np.sign(x) * 0.083 * smooth(0.02, 0.122, abs(x)) * fold
    result[:, 1] = (
        0.077
        * smooth(0.067, -0.075, y)
        * smooth(0.454, 0.486, z)
        * smooth(0.647, 0.543, z)
    )
    result[:, 1] += (
        0.029
        * smooth(0.083, 0.115, abs(x))
        * smooth(-0.043, 0.004, y)
        * smooth(0.49, 0.455, z)
        * smooth(0.402, 0.437, z)
    )
    return result


def waist(points):
    """Press the seam in under the left thumb as he looks around."""
    x, y, z = points.T
    press = (
        smooth(0.016, 0.076, x)
        * smooth(0.056, -0.042, y)
        * smooth(0.56, 0.695, z)
        * smooth(0.918, 0.818, z)
    )
    return press[:, None] * np.array([-0.018, 0.014, 0])
