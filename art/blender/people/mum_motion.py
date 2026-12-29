"""Posture, relaxed fingers and a small expression on the travelling rig."""

import bpy
import mum
import numpy as np
from hands import FINGERS
from mathutils import Matrix, Quaternion, Vector


def point(bone, direction, target):
    pivot = bone.head.copy()
    q = direction.rotation_difference(target)
    bone.matrix = (
        Matrix.Translation(pivot)
        @ q.to_matrix().to_4x4()
        @ Matrix.Translation(-pivot)
        @ bone.matrix
    )
    bpy.context.view_layer.update()


def fingers(bones, side, sign):
    """Keep the fingers close together as they turn in toward the palm."""

    def joint(digit, n):
        return bones[f"{digit}_0{n}_{side}"]

    wrist = bones["hand_" + side].head
    along = (joint("middle", 1).head - wrist).normalized()
    across = joint("index", 1).head - joint("pinky", 1).head
    back = sign * across.cross(along).normalized()
    across = sign * along.cross(back)
    for j, digit in enumerate(("index", "middle", "ring", "pinky")):
        direction = (along + (1.5 - j) * 0.018 * across).normalized()
        bend = Quaternion(across, -sign * np.radians(10 + 4.9 * j))
        for k in (1, 2, 3):
            direction = bend @ direction
            bone = joint(digit, k)
            point(bone, bone.y_axis, direction)
    thumb = joint("thumb", 1)
    # Keep room for the thumb pad next to the first knuckle.
    goal = joint("index", 1).head + 0.019 * across - 0.017 * back
    point(thumb, joint("thumb", 3).head - thumb.head, goal - thumb.head)


def hands(arm, take):
    """Hold the relaxed local rotations through both steps and the longer take."""
    bag = take.layers[0].strips[0].channelbag(take.slots[0])
    curves = {(c.data_path, c.array_index): c.keyframe_points for c in bag.fcurves}
    for side, sign in (("l", 1), ("r", -1)):
        fingers(arm.pose.bones, side, sign)
        for digit in FINGERS:
            for k in (1, 2, 3):
                bone = arm.pose.bones[f"{digit}_0{k}_{side}"]
                path = bone.path_from_id("rotation_quaternion")
                for i, value in enumerate(bone.rotation_quaternion):
                    for key in curves[path, i]:
                        key.co.y = value


def stand(arm):
    """Let the hands hang outside the gathered cotton for the standing check."""
    arm.animation_data_clear()
    for key in bpy.data.shape_keys:
        key.animation_data_clear()
        for block in key.key_blocks:
            block.value = 0
    for b in arm.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    for s, sign in (("l", 1), ("r", -1)):

        def rotate(name, angle, s=s, sign=sign):
            joint = arm.pose.bones[name + "_" + s]
            pivot = joint.head.copy()
            joint.matrix = (
                Matrix.Translation(pivot)
                @ Matrix.Rotation(sign * angle, 4, "Y")
                @ Matrix.Translation(-pivot)
                @ joint.matrix
            )
            bpy.context.view_layer.update()

        rotate("clavicle", 0.053)
        rotate("thigh", 0.11)
        rotate("foot", -0.11)
        for start, end, goal in [
            ("upperarm", "lowerarm", (0.189 * sign, 0.034, 1.03)),
            ("lowerarm", "hand", (0.224 * sign, -0.028, 0.77)),
            ("hand", "middle_01", (0.232 * sign, -0.052, 0.67)),
        ]:
            joint = arm.pose.bones[start + "_" + s]
            next_bone = arm.pose.bones[end + "_" + s]
            point(joint, next_bone.head - joint.head, Vector(goal) - joint.head)
        # Turn the palm slightly towards the thigh, leaving the thumb forward.
        hand = arm.pose.bones["hand_" + s]
        along = arm.pose.bones["middle_01_" + s].head - hand.head
        hand.matrix = (
            Matrix.Translation(hand.head)
            @ Quaternion(along.normalized(), sign * 0.255).to_matrix().to_4x4()
            @ Matrix.Translation(-hand.head)
            @ hand.matrix
        )
        bpy.context.view_layer.update()
        fingers(arm.pose.bones, s, sign)


def finish_clips(doc, store, arm):
    """Append Stand and key the same expression on every face part after both walks."""
    stand(arm)
    still = {"name": "Stand", "channels": [], "samplers": []}
    walk = doc["animations"][0]
    # Distant hands have no finger tracks. Keep the same curl in the local
    # joint transforms so the fingers move rigidly with each wrist.
    animated = {channel["target"]["node"] for channel in walk["channels"]}
    for i, node in enumerate(doc["nodes"]):
        if i not in animated and node.get("name", "").partition("_")[0] in FINGERS:
            bone = arm.pose.bones[node["name"]]
            q = (bone.parent.matrix.inverted() @ bone.matrix).to_quaternion()
            node["rotation"] = [q.x, q.y, q.z, q.w]
    doc["animations"].append(still)
    for clip in doc["animations"]:
        duration = 1.0
        if clip is not still:
            timeline = clip["samplers"][0]["input"]
            duration = doc["accessors"][timeline]["max"][0]
        times = store([0.0, duration], "SCALAR")

        def constant(node, path, values, kind="SCALAR", times=times, clip=clip):
            if kind == "SCALAR":
                values = list(values) * 2
            else:
                values = [values, values]
            clip["channels"].append(
                {
                    "target": {"node": node, "path": path},
                    "sampler": len(clip["samplers"]),
                }
            )
            clip["samplers"].append(
                {
                    "input": times,
                    "output": store(values, kind),
                    "interpolation": "LINEAR",
                }
            )

        if clip is still:
            for c in walk["channels"]:
                target = c["target"]
                if target["path"] == "weights":
                    continue
                i = target["node"]
                bone = arm.pose.bones[doc["nodes"][i]["name"]]
                local = bone.parent.matrix.inverted() @ bone.matrix
                if target["path"] == "translation":
                    constant(i, "translation", list(local.translation), "VEC3")
                else:
                    q = local.to_quaternion()
                    constant(i, "rotation", [q.x, q.y, q.z, q.w], "VEC4")
        for i, node in enumerate(doc["nodes"]):
            if "mesh" not in node:
                continue
            mesh = doc["meshes"][node["mesh"]]
            names = mesh.get("extras", {}).get("targetNames", [])
            values = [mum.AT_EASE.get(name, 0.0) for name in names]
            if any(values):
                constant(i, "weights", values)
