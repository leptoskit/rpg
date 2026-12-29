"""Fit the village skeleton to the boy and transfer the cleaned walk."""

import json

import bake
import boy
import bpy
import model
import numpy as np
import rig
from mathutils import Matrix, Quaternion, Vector
from sculpt import smooth


def drape(o):
    for v in o.data.vertices:
        x, _, z = v.co
        if o.name.startswith("Palm fibre"):
            yield {"neck_01": 0.42, "spine_03": 0.58}
        elif z > 0.65:
            low = smooth(0.65, 0.78, z)
            high = smooth(0.78, 0.94, z)
            tie = smooth(0.888, 1.014, z) * smooth(0.025, 0.105, x)
            yield {
                "pelvis": 1 - low,
                "spine_01": low - high,
                "spine_03": high - tie,
                "clavicle_l": tie,
            }
        else:
            side = smooth(-0.062, 0.062, x)
            leg = smooth(0.645, 0.516, z)
            shin = smooth(0.443, 0.283, z)
            yield {
                "pelvis": 1 - leg,
                "thigh_l": leg * (1 - shin) * side,
                "thigh_r": leg * (1 - shin) * (1 - side),
                "calf_l": leg * shin * side,
                "calf_r": leg * shin * (1 - side),
            }


def stand(sc, out, o, joints, indices, weights, nails, clothes):
    """Aim both arms down for the turnaround without changing the walk's bind pose."""
    arm, _ = rig.create(sc, out, joints, boy, retarget=False)
    rig.attach(
        o,
        arm,
        rig.skin_weights(
            o, bake.source_indices(o.data), 14062, joints, indices, weights, boy
        ),
    )
    for nail in nails:
        rig.attach(nail, arm, nail["bone"])
    for obj in clothes:
        rig.attach(obj, arm, drape(obj))
    resting_pose(arm)
    return arm


def standing_clip(sc, arm):
    """Export the stand alone. The child's shared track is already in joint space."""
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 30
    resting_pose(arm)
    clip = bpy.data.actions.new("Stand")
    arm.animation_data.action = clip
    for frame in (0, 30):
        arm.pose.bones["pelvis"].keyframe_insert("location", frame=frame)
        for b in arm.pose.bones:
            if (
                b.name not in {"root", "jaw", "eye_l", "eye_r"}
                and "_twist_" not in b.name
            ):
                b.keyframe_insert("rotation_quaternion", frame=frame)
    sc.frame_set(0)
    return clip


def resting_pose(arm):
    for side, sign in (("l", 1), ("r", -1)):
        for src, end, target in [
            ("upperarm", "lowerarm", (0.165 * sign, 0.011, 0.817)),
            ("lowerarm", "hand", (0.192 * sign, -0.020, 0.61)),
            ("hand", "middle_01", (0.190 * sign, -0.023, 0.55)),
        ]:
            bone = arm.pose.bones[src + "_" + side]
            marker = arm.pose.bones[end + "_" + side]
            centre = bone.head.copy()
            rotation = (marker.head - centre).rotation_difference(
                Vector(target) - centre
            )
            bone.matrix = (
                Matrix.Translation(centre)
                @ rotation.to_matrix().to_4x4()
                @ Matrix.Translation(-centre)
                @ bone.matrix
            )
            bpy.context.view_layer.update()
        relax(arm.pose.bones, side, sign)


def relax(bones, side, sign):
    """Turn the knuckles outward, then curl each finger towards the palm."""

    def rotate(bone, axis, angle):
        pivot = bone.head.copy()
        rot = Quaternion(axis.normalized(), angle).to_matrix().to_4x4()
        bone.matrix = (
            Matrix.Translation(pivot) @ rot @ Matrix.Translation(-pivot) @ bone.matrix
        )
        bpy.context.view_layer.update()

    wrist = bones["hand_" + side]
    along = (bones["middle_01_" + side].head - wrist.head).normalized()
    across = bones["index_01_" + side].head - bones["pinky_01_" + side].head
    back = sign * across.cross(along).normalized()
    target = Vector((sign * 0.68, -0.73, 0))
    angle = np.arctan2(along.dot(back.cross(target)), back.dot(target))
    rotate(wrist, along, angle)
    thumb = bones["thumb_01_" + side]
    tip = bones["thumb_03_" + side].head
    thumb_dir = tip - thumb.head
    fold = thumb_dir.rotation_difference(Vector((-0.15 * sign, -0.31, -1.0)))
    rotate(thumb, fold.axis, fold.angle * 0.83)
    across = bones["index_01_" + side].head - bones["pinky_01_" + side].head
    for index, finger in enumerate(("index", "middle", "ring", "pinky")):
        for n, bend in enumerate((0.09, 0.24, 0.12), 1):
            rotate(
                bones[f"{finger}_0{n}_{side}"],
                across,
                -sign * bend * (1 + index * 0.32),
            )


def shapes(H, names, level, out):
    import boy
    import boy_body
    import boy_laugh
    import face

    deltas = {name: model.swap(face.delta(name)) / 1000 for name in names}
    # Project the final laugh correction onto its component channels. This keeps
    # the standard names, with no extra target to fire or double-count in game.
    weights = {k: v for k, v in boy_laugh.WEIGHTS.items() if k in names}
    neutral = boy_body.PIVOT + (H - boy_body.PIVOT) / boy_body.HEAD_SCALE
    residual = boy.laugh(neutral) - sum(deltas[k] * w for k, w in weights.items())
    energy = sum(w * w for w in weights.values())
    for key, w in weights.items():
        deltas[key] += residual * (w / energy)
    (out / f"laugh_L{level}.json").write_text(json.dumps(weights, indent=2))
    return {k: d * boy_body.HEAD_SCALE for k, d in deltas.items()}


def cloth_visibility(obj):
    """Sample the weave, fringe and knot together before attaching the rig."""
    import occlusion
    from mathutils.bvhtree import BVHTree

    me = obj.data
    tree = BVHTree.FromPolygons(
        [v.co for v in me.vertices], [p.vertices[:] for p in me.polygons]
    )
    phase = np.arange(16) + 0.5
    angle = phase * (np.pi * (3 - np.sqrt(5)))
    r = np.sqrt(phase / len(phase))
    rays = [
        Vector(p)
        for p in np.stack((r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - r * r)), 1)
    ]
    values = []
    for v in me.vertices:
        start = v.co + v.normal * 0.0001
        rot = v.normal.to_track_quat("Z", "Y")
        count = sum(tree.ray_cast(start, rot @ d, 0.038)[0] is not None for d in rays)
        values.append(1 - 0.85 * count / len(rays))
    occlusion.visibility(me, np.array(values))


def outfit(clothes, arm, level):
    """Keep the silhouette, shoulder knot and cord on the skeleton at every distance."""
    from game import join_parts, reduce

    for obj in clothes:
        obj.modifiers.clear()
        if level:
            budget = (0, 2250, 826, 282) if obj == clothes[0] else (0, 168, 76, 30)
            reduce(obj, budget[level])
    fabric, knot, fringe, cord = clothes
    pieces = [knot, fringe]
    if level:
        # On distant rigs, tint the cord in the cloth draw using a
        # sample from the plain flax between two stripes.
        for obj, color in [
            (fabric, (1, 1, 1)),
            (knot, (1, 1, 1)),
            (fringe, (1, 1, 1)),
            (cord, (0.036, 0.031, 0.028)),
        ]:
            attr = obj.data.color_attributes.new(
                name="Thread", type="FLOAT_COLOR", domain="POINT"
            )
            attr.data.foreach_set(
                "color", np.tile([*color, 1], len(obj.data.vertices)).astype("f")
            )
        cord.data.materials[0] = fabric.data.materials[0]
        layer = cord.data.uv_layers[0]
        layer.data.foreach_set("uv", np.tile([0.4, 0.36], len(layer.data)).astype("f"))
        pieces.append(cord)
    for obj in clothes:
        rig.attach(obj, arm, drape(obj))
    join_parts(fabric, pieces)
    cloth_visibility(fabric)
    return [fabric] if level else [fabric, cord]
