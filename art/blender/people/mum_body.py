"""Fit the wrapped figure in the standing turnaround, in metres, Z up."""

import bases
import numpy as np
from model import swap
from sculpt import smooth

# In the 1254 px frontal study the soles are at 1218, the crown at 30,
# the eyes at 128, the shoulder caps at 262 and the hem at 1050.
HEIGHT = 1.630
EYE = 1.505
SHOULDER = 0.150


def heel_strike(arm, take):
    """Keep the right heel off the floor until the left heel starts to lift."""
    import rig
    from mathutils import Matrix, Quaternion

    bag = take.layers[0].strips[0].channelbag(take.slots[0])
    curves = {(c.data_path, c.array_index): c.keyframe_points for c in bag.fcurves}
    chain = ["pelvis", "thigh_r", "calf_r", "foot_r"]
    rest = [rig.local(arm.data.bones[name]).to_3x3() for name in chain]
    tracks = [
        [curves[f'pose.bones["{name}"].rotation_quaternion', i] for i in range(4)]
        for name in chain
    ]
    # The straight two-step section of the study travels along X before
    # stride.sample turns it into the game's forward frame.
    for i in range(163, 169):
        basis = Matrix.Identity(3)
        for local, track in zip(rest, tracks):
            q = Quaternion([c[i].co.y for c in track])
            basis = basis @ local @ q.to_matrix()
        pitch = 0.075 * smooth(162, 165, i) * smooth(169, 166, i)
        turn = basis.inverted() @ Matrix.Rotation(pitch, 3, "Y") @ basis
        for channel, value in zip(tracks[-1], q @ turn.to_quaternion()):
            channel[i].co.y = value


def compression(mesh):
    """Hold the ribcage under the taut edge and displace the soft underarm fold."""
    p = np.array([v.co for v in mesh.vertices])
    x, y, z = p.T
    band = (
        smooth(0.208, 0.155, abs(x)) * smooth(1.395, 1.34, z) * smooth(1.16, 1.247, z)
    )
    x *= 1 - 0.175 * band
    y -= 0.011 * band * smooth(-0.016, 0.061, y)
    fold = (
        smooth(0.145, 0.204, abs(x))
        * smooth(0.39, 0.23, abs(x))
        * smooth(1.395, 1.302, z)
        * smooth(1.12, 1.24, z)
    )
    x += np.sign(x) * 0.028 * fold
    mesh.vertices.foreach_set("co", p.astype("f").ravel())
    mesh.update()


def proportions(points, shoulder, eye):
    """Apply the same change of proportions to the skin, nail plates and pivots."""
    x, y, z = points.T
    u = abs(x)
    arm = smooth(0.096, 0.182, u) * smooth(0.92, 1.24, z)
    arm = np.maximum(arm, smooth(0.204, 0.30, u) * smooth(0.78, 0.977, z))
    leg = smooth(0.90, 0.59, z)
    head = smooth(1.405, 1.500, z)
    high = np.interp(
        z,
        [0, 0.074, 0.49, 0.924, 1.15, 1.34, 1.42, 1.47, 1.51],
        [0, 0.069, 0.454, 0.850, 1.055, 1.226, 1.297, 1.344, 1.395],
    )
    high += head * (z + EYE - eye[2] - high)
    wide = u * (0.94 + 0.06 * head - 0.027 * leg)
    wide += (
        0.010 * smooth(1.13, 0.98, z) * smooth(0.65, 0.80, z) * smooth(0.02, 0.16, u)
    )
    deep = y * (0.94 + 0.06 * head)
    # The shoulder-to-wrist path follows the measured joint lengths.
    wide += arm * (SHOULDER + (u - shoulder[0]) * 0.913 - wide)
    high += arm * (1.272 + (z - shoulder[2]) * 0.916 - high)
    deep += arm * (y * 0.890 - deep)
    return np.column_stack([np.sign(x) * wide, deep, high])


def fit(o, nails, groom, H, L, profile):
    """Fit the bones to the selected MHR identity before posing the arms."""
    _, _, joints, _, _ = bases.body(profile.BODY, joints="fitted")
    rest = swap(np.array(list(joints.values())))
    eye = L[36:48].mean(0)
    shoulder = rest[list(joints).index("l_uparm")]
    posed = proportions(rest, shoulder, eye)
    pivots = dict(zip(joints, posed))
    for item in [o, *nails]:
        p = np.array([v.co for v in item.data.vertices])
        p = proportions(p, shoulder, eye)
        for side in "lr":
            start, end = (pivots[side + k] for k in ("_uparm", "_lowarm"))
            axis = end - start
            t = (p - start) @ axis / (axis @ axis)
            radial = p - start - t[:, None] * axis
            amount = smooth(0.085, 0.050, np.linalg.norm(radial, axis=1))
            amount *= smooth(-0.20, 0.14, t) * smooth(1.18, 0.85, t)
            p -= 0.117 * radial * amount[:, None]
        item.data.vertices.foreach_set("co", p.astype("f").ravel())
        item.data.update()
    # The head, facial anchors and groom translate as one. The shared head
    # scale will be applied once, after reduction, to every expression.
    shift = EYE - eye[2]
    H[:, 2] += shift
    L[:, 2] += shift
    me = groom.data
    for data, prop in [(me.vertices, "co"), (me.attributes["HairRoot"].data, "vector")]:
        p = np.empty((len(data), 3), dtype="f")
        data.foreach_get(prop, p.ravel())
        p[np.any(p != 0, axis=1), 2] += shift
        data.foreach_set(prop, p.ravel())
    me.update()
    me.normals_split_custom_set_from_vertices(
        [d.vector[:] for d in me.attributes["FibreNormal"].data]
    )
    eye[2] = EYE
    for side, start in (("l", 21451), ("r", 23021)):
        globe = H[start : start + 770]
        centre = np.linalg.lstsq(
            np.c_[2 * globe, np.ones(len(globe))], (globe * globe).sum(1), rcond=None
        )[0][:3]
        pivots[side + "_eye"] = centre
    for key in ("l_eye", "r_eye", "c_jaw"):
        pivots[key] = eye + profile.HEAD_SCALE * (pivots[key] - eye)
    print(
        "Fitted shoulders",
        np.linalg.norm(pivots["l_uparm"] - pivots["r_uparm"]),
        flush=True,
    )
    return {key: point[[0, 2, 1]] * [1, 1, -1] for key, point in pivots.items()}
