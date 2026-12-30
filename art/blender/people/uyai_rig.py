"""Carry the child library's joint axes onto Uyai's new bone lengths."""

import hashlib

import boy_game
import bpy
import numpy as np
import rig
from close_hair import read
from hands import FINGERS
from mathutils import Matrix, Vector
from model import swap
from mum_motion import point

CHILD = "dc230c4f7742812876a34f2fd7f7b4c896b862e2f559d9fe956122193a5ac3f3"


def pivots(joints):
    positions = {
        key: Vector(p)
        for key, p in zip(joints, swap(np.array(list(joints.values()))), strict=True)
    }
    at = {
        "root": Vector(),
        "pelvis": positions["root"],
        "Head": positions["c_head"],
        "jaw": positions["c_jaw"],
        "neck_01": positions["c_neck"],
    }
    for n in range(1, 4):
        at[f"spine_0{n}"] = positions[f"c_spine{n}"]
    for side in "lr":
        for src, bone in {
            **rig.LIMBS,
            "wrist": "hand",
            "clavicle": "clavicle",
            "ball": "ball",
            "foot": "foot",
            "eye": "eye",
        }.items():
            at[f"{bone}_{side}"] = positions[f"{side}_{src}"]
        for finger in FINGERS:
            for n in range(1, 4):
                at[f"{finger}_0{n}_{side}"] = positions[f"{side}_{finger}{n}"]
        for start, end in rig.END.items():
            a, b = at[f"{start}_{side}"], at[f"{end}_{side}"]
            at[f"{start}_twist_01_{side}"] = (
                a if start in ("thigh", "upperarm") else (a + b) / 2
            )
    return at


def skeleton(sc, library, joints):
    with library.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != CHILD:
            raise ValueError(
                "Check the axes and source credits before changing child libraries"
            )
    _, doc, data = read(library)
    (skin,) = doc["skins"]
    acc = doc["accessors"][skin["inverseBindMatrices"]]
    view = doc["bufferViews"][acc["bufferView"]]
    offset = 8 + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    inverse = np.frombuffer(data, "<f4", offset=offset, count=16 * 64).reshape(64, 4, 4)
    names = {idx: doc["nodes"][idx]["name"] for idx in skin["joints"]}
    at = pivots(joints)
    if set(names.values()) != set(at):
        raise ValueError("Child skeleton differs from the village rig")
    arm = bpy.data.objects.new("Uyai", bpy.data.armatures.new("Uyai"))
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    bones = arm.data.edit_bones
    up = Matrix.Rotation(np.pi / 2, 4, "X")
    for name, bind in zip(names.values(), inverse, strict=True):
        bone = bones.new(name)
        bone.tail = (0, 0.024, 0)
        axes = up @ Matrix(bind.T).inverted()
        axes.translation = at[name]
        bone.matrix = axes
    for i, name in names.items():
        for child in doc["nodes"][i].get("children", []):
            bones[names[child]].parent = bones[name]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    return arm


def stand(sc, arm):
    """A small turn to her brother. Leave the feet planted and the fingers loose."""
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 30
    bones = arm.pose.bones
    for side, sign in (("l", 1), ("r", -1)):
        for name, end, target in [
            ("upperarm", "lowerarm", (0.149 * sign, 0.015, 0.602)),
            ("lowerarm", "hand", (0.154 * sign, -0.045, 0.465)),
            ("hand", "middle_01", (0.155 * sign, -0.055, 0.411)),
        ]:
            b = bones[f"{name}_{side}"]
            point(b, bones[f"{end}_{side}"].head - b.head, Vector(target) - b.head)
        boy_game.relax(bones, side, sign)
    head = bones["Head"]
    head.matrix = (
        head.matrix
        @ Matrix.Rotation(0.041, 4, "X")
        @ Matrix.Rotation(-0.125, 4, "Y")
        @ Matrix.Rotation(0.062, 4, "Z")
    )
    bpy.context.view_layer.update()
    clip = bpy.data.actions.new("Stand")
    arm.animation_data_create().action = clip
    for frame in (0, 30):
        bones["pelvis"].keyframe_insert("location", frame=frame)
        for b in bones:
            if (
                b.name not in {"root", "eye_l", "eye_r", "jaw"}
                and "_twist_" not in b.name
            ):
                b.keyframe_insert("rotation_quaternion", frame=frame)
    sc.frame_set(0)
    return clip
