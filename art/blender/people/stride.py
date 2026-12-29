"""Turn the straight part of the motion study into a travelling game loop."""

import tomllib
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from sculpt import smooth


def sample(sc, arm, take, wrist_clearance, toe_lift):
    """Strip the take's displacement and blend its last eight frames into the next step."""
    arm.animation_data.action = take
    arm.animation_data.action_slot = take.slots[0]
    bones = arm.pose.bones
    keys = [
        b.name
        for b in bones
        if b.name not in {"root", "jaw", "eye_l", "eye_r"} and "_twist_" not in b.name
    ]
    pelvis = bones["pelvis"]
    bind = pelvis.bone.matrix_local.inverted()
    turn = Matrix.Rotation(-np.pi / 2, 4, "Z")
    poses = {}
    for i in range(147, 192):
        sc.frame_set(i)
        pose = {key: bones[key].rotation_quaternion.copy() for key in keys}
        pose["pelvis"] = (bind @ turn @ pelvis.matrix).to_quaternion()
        # Let the fingers pass outside the gathered cloth on the backswing.
        for side, sign in (("l", 1), ("r", -1)) if wrist_clearance else ():
            arm_bone = bones["upperarm_" + side]
            wrist = turn @ (bones["hand_" + side].head - pelvis.head)
            clearance = (wrist_clearance - sign * wrist.x) * smooth(
                0.205, 0.085, abs(wrist.y)
            )
            angle = -sign * max(0.0, clearance) / 0.405
            space = turn @ arm_bone.matrix
            correction = space.inverted() @ Matrix.Rotation(angle, 4, "Y") @ space
            pose[arm_bone.name] @= correction.to_quaternion()
        if toe_lift:
            # The longer bare forefoot would scrape the ground on the
            # right swing. Ease off before the captured heel strike.
            foot = bones["foot_r"]
            pitch = -toe_lift * smooth(155, 159, i) * smooth(163, 161, i)
            pitch += 0.66 * toe_lift * smooth(163, 165, i) * smooth(169, 166, i)
            space = turn @ foot.matrix
            pose[foot.name] @= (
                space.inverted() @ Matrix.Rotation(pitch, 4, "X") @ space
            ).to_quaternion()
        poses[i] = pose
    arm.animation_data.action = None
    bpy.data.actions.remove(take)
    for b in bones:
        b.matrix_basis = Matrix.Identity(4)
    cycle = []
    for i in range(155, 192):
        pose = poses[i]
        if i >= 183:
            t = smooth(183, 191, i)
            pose = {k: q.slerp(poses[i - 36][k], t) for k, q in pose.items()}
        if cycle:
            for k, q in pose.items():
                q.make_compatible(cycle[-1][k])
        cycle.append(pose)
    return cycle


def contact_path(arm, cycle, skin):
    """Integrate the movement of the lowest part of each sole along the floor.
    Leave forward travel on the pelvis so the engine can drive phase by distance.
    """
    bones = arm.pose.bones
    sole = np.array([v.co[:] for v in skin.data.vertices if v.co.z < 0.022])
    pads = {}
    for side, sign in (("l", 1), ("r", -1)):
        foot = sole[sole[:, 0] * sign > 0]
        pivot = bones["ball_" + side].bone.head_local.y
        for name, points in [
            ("foot", foot[foot[:, 1] >= pivot]),
            ("ball", foot[foot[:, 1] < pivot]),
        ]:
            b = bones[name + "_" + side]
            pads[b] = (
                np.c_[points, np.ones(len(points))]
                @ np.array(b.bone.matrix_local.inverted()).T
            )
    path = []
    for pose in cycle:
        for k, q in pose.items():
            bones[k].rotation_quaternion = q
        bpy.context.view_layer.update()
        path.append(
            np.concatenate([p @ np.array(b.matrix).T for b, p in pads.items()])[:, :3]
        )
    p = np.array(path)
    lowest = p[:, :, 2].min(1)
    z = p[:, :, 2] - lowest[:, None]
    contact = np.exp(-(z[:-1] + z[1:]) / 0.0013)
    step = (
        np.sum(-np.diff(p[:, :, :2], axis=0) * contact[:, :, None], axis=1)
        / contact.sum(1)[:, None]
    )
    travel = np.vstack(([0, 0], np.cumsum(step, axis=0)))
    # Rotate out the small change in heading instead of adding lateral slip.
    stride = np.linalg.norm(travel[-1])
    angle = np.arctan2(-travel[-1, 0], -travel[-1, 1])
    turn = Matrix.Rotation(angle, 3, "Z")
    bind = bones["pelvis"].bone.matrix_local.to_3x3()
    rotation = (bind.inverted() @ turn @ bind).to_quaternion()
    for pose in cycle:
        pose["pelvis"] = rotation @ pose["pelvis"]
    travel = travel @ np.array(turn)[:2, :2].T
    travel[:, 0] -= travel[:-1, 0].mean()
    offset = np.column_stack((travel, -lowest))
    return offset, stride


def clips(
    sc, arm, take, skin, stand, actor, scale=1.0, *, wrist_clearance=None, toe_lift=0.0
):
    """Key only the animated joints. Eye aim and the jaw remain engine controls."""
    rules = Path(__file__).resolve().parents[3] / "content" / "cast.toml"
    speed = tomllib.loads(rules.read_text())[actor]["walk"]
    cycle = sample(sc, arm, take, wrist_clearance, toe_lift)
    offset, stride = contact_path(arm, cycle, skin)
    stride *= scale
    arm.scale = (scale,) * 3
    if not 0.5 < stride < 1.6:
        raise ValueError(f"Implausible stride of {stride:.4f} m")
    n = len(cycle) - 1
    sc.render.fps = 60
    spacing = stride * sc.render.fps / (speed * n)
    sc.frame_end = int(np.ceil(n * spacing))
    print(
        "Stride",
        stride,
        "m at",
        speed,
        "m/s, duration",
        stride / speed,
        "s",
        flush=True,
    )
    bones = arm.pose.bones
    for b in bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    if stand:
        stand(arm)
    pelvis = bones["pelvis"]
    bind = pelvis.bone.matrix_local.to_3x3().inverted()
    for name, frames in (("Stand", (0, n)), ("Walk", range(n + 1))):
        if name == "Stand" and not stand:
            continue
        clip = bpy.data.actions.new(name)
        arm.animation_data.action = clip
        for i in frames:
            if name == "Walk":
                pelvis.location = bind @ Vector(offset[i])
            pelvis.keyframe_insert("location", frame=i * spacing)
            for k, q in cycle[i].items():
                b = bones[k]
                if name == "Walk":
                    b.rotation_quaternion = q
                b.keyframe_insert("rotation_quaternion", frame=i * spacing)
        for c in clip.layers[0].strips[0].channelbag(clip.slots[0]).fcurves:
            for key in c.keyframe_points:
                key.interpolation = "LINEAR"
        clip.use_fake_user = True
    sc.frame_set(0)
    return clip
