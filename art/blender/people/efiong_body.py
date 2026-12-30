"""Efiong's whole body: the surface his cloth hangs on, and how he stands."""

import boy_game
import bpy
import numpy as np
from mathutils import Matrix, Vector
from model import swap
from mum_motion import point


def surface(body):
    """Points and triangles of the joined skin, in the bind pose."""
    mesh = body.data
    mesh.calc_loop_triangles()
    points = np.empty((len(mesh.vertices), 3), dtype="f")
    mesh.vertices.foreach_get("co", points.ravel())
    triangles = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", triangles.ravel())
    return points.astype(float), triangles


def pivots(joints):
    """The published joint centres, turned to Blender's axes."""
    return dict(zip(joints, swap(np.array(list(joints.values()))), strict=True))


def stand(sc, arm):
    """Arms down beside the cloth, and the feet a hand's width closer together."""
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 30
    bones = arm.pose.bones
    for side, sign in (("l", 1), ("r", -1)):
        for name, end, target in [
            ("upperarm", "lowerarm", (0.232 * sign, 0.058, 1.172)),
            ("lowerarm", "hand", (0.268 * sign, 0.004, 0.908)),
            ("hand", "middle_01", (0.268 * sign, -0.012, 0.82)),
        ]:
            bone = bones[f"{name}_{side}"]
            point(
                bone,
                bones[f"{end}_{side}"].head - bone.head,
                Vector(target) - bone.head,
            )
        boy_game.relax(bones, side, sign)
        # Turn each leg in from the hip and set the foot flat again.
        for name, angle in (("thigh", 0.075 * sign), ("foot", -0.075 * sign)):
            bone = bones[f"{name}_{side}"]
            pivot = bone.head.copy()
            bone.matrix = (
                Matrix.Translation(pivot)
                @ Matrix.Rotation(angle, 4, "Y")
                @ Matrix.Translation(-pivot)
                @ bone.matrix
            )
            bpy.context.view_layer.update()
    clip = bpy.data.actions.new("Stand")
    arm.animation_data_create().action = clip
    for frame in (0, 30):
        bones["pelvis"].keyframe_insert("location", frame=frame)
        for bone in bones:
            if (
                bone.name not in {"root", "eye_l", "eye_r", "jaw"}
                and "_twist_" not in bone.name
            ):
                bone.keyframe_insert("rotation_quaternion", frame=frame)
    sc.frame_set(0)
    return clip
